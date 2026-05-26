"""
Q&A Agent: Retrieves relevant document chunks and generates accurate, grounded answers.
Uses Ollama 3 with topic-filtered retrieval, context compression, and strict prompt grounding.
"""

# --- Optional imports with graceful fallback ---
try:
    from pinecone import Pinecone
    PINECONE_MODULE_AVAILABLE = True
except Exception:
    PINECONE_MODULE_AVAILABLE = False
    Pinecone = None

try:
    from sentence_transformers import SentenceTransformer
    EMBEDDER_AVAILABLE = True
except ImportError:
    SentenceTransformer = None
    EMBEDDER_AVAILABLE = False

try:
    from docx import Document as DocxDocument
    DOCX_AVAILABLE = True
except ImportError:
    DocxDocument = None
    DOCX_AVAILABLE = False

try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    ollama = None
    OLLAMA_AVAILABLE = False

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OpenAI = None
    OPENAI_AVAILABLE = False

import os

try:
    from dotenv import load_dotenv
    DOTENV_AVAILABLE = True
except ImportError:
    load_dotenv = None
    DOTENV_AVAILABLE = False

from pathlib import Path
import json
import re
from typing import Optional

try:
    import numpy as np
except ImportError:
    np = None

from utils.context_compressor import compress_context

# --- Load environment variables ---
PROJECT_ROOT = Path(__file__).parent.parent
env_path = PROJECT_ROOT / ".env"

if DOTENV_AVAILABLE and load_dotenv is not None:
    try:
        load_dotenv(env_path)
    except Exception:
        pass

# Read API keys from environment
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY", "")

INDEX_NAME = "rfp-docs"

# Define the Ollama model to use
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")

# ── Topic keyword map (mirrors chunk_processor) ─────────────────────────────
_TOPIC_KEYWORDS = {
    "timeline":   ["timeline", "schedule", "milestone", "deadline", "phase", "duration", "delivery", "completion", "when"],
    "budget":     ["budget", "cost", "price", "pricing", "fee", "funding", "financial", "how much", "expenditure"],
    "staffing":   ["staff", "personnel", "team", "employee", "workforce", "hiring", "retention", "training", "who"],
    "compliance": ["compliance", "regulation", "regulatory", "legal", "license", "certification", "audit", "standard", "bid", "bidding", "bidder"],
    "legal":      ["terms", "conditions", "contract", "clause", "agreement", "bid", "bidding", "bidder", "tender", "proposal", "deviation", "eligibility", "disqualification", "penalty", "dispute", "arbitration", "indemnity", "warranty", "liability"],
    "technology": ["technology", "software", "hardware", "system", "platform", "infrastructure", "integration", "emr"],
    "scope":      ["scope", "objective", "goal", "deliverable", "requirement", "specification"],
    "reporting":  ["report", "reporting", "metric", "kpi", "dashboard", "tracking", "monitoring", "roi"],
    "transition": ["transition", "implementation", "onboarding", "migration", "handoff", "deployment"],
    "healthcare": ["health", "medical", "clinical", "patient", "hospital", "physician", "nurse", "hipaa"],
}

# --- Initialize OpenAI (fallback LLM) ---
client_openai = None
if OPENAI_API_KEY and OPENAI_AVAILABLE:
    try:
        client_openai = OpenAI(api_key=OPENAI_API_KEY)
        print("[OpenAI] [OK] Client initialized (fallback LLM)")
    except Exception as e:
        print(f"[OpenAI] Warning: failed to initialize: {e}")
        client_openai = None

if not OLLAMA_AVAILABLE and client_openai is None:
    print("[LLM] No LLM available -- will use mock answer generation")

# --- Initialize Pinecone client (optional) ---
PINECONE_AVAILABLE = False
index = None
if PINECONE_MODULE_AVAILABLE and PINECONE_API_KEY and not PINECONE_API_KEY.startswith("your"):
    try:
        pc = Pinecone(api_key=PINECONE_API_KEY)
        index = pc.Index(INDEX_NAME)
        PINECONE_AVAILABLE = True
        print("[Pinecone] [OK] Connected to Pinecone")
    except Exception as e:
        print(f"[Pinecone] Warning: could not connect: {e}")
        index = None
else:
    if not PINECONE_MODULE_AVAILABLE:
        print("[Pinecone] pinecone-client not installed -- will use local chunks fallback")
    else:
        print("[Pinecone] Credentials not configured -- will use local chunks fallback")

# --- Embedder (lazy-loaded) ---
embedder = None


def get_embedder():
    """Lazily load embedding model only when needed."""
    global embedder
    if embedder is not None:
        return embedder
    if not EMBEDDER_AVAILABLE:
        return None
    try:
        embedder = SentenceTransformer("all-MiniLM-L6-v2")
        return embedder
    except Exception as e:
        print(f"[Embedder] Warning: failed to load model: {e}")
        return None


# ── Query Understanding ──────────────────────────────────────────────────────

def _detect_query_topic(question: str) -> str:
    """Classify the user question into a topic for metadata filtering."""
    lower = question.lower()
    scores = {}
    for topic, keywords in _TOPIC_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in lower)
        if score > 0:
            scores[topic] = score
    if scores:
        return max(scores, key=scores.get)
    return ""


# ── Retrieval ────────────────────────────────────────────────────────────────

def query_pinecone(question: str, top_k: int = 15, topic_filter: str = "") -> list:
    """
    Query Pinecone with optional metadata topic filter.
    Returns list of enriched chunk dicts.
    """
    if not PINECONE_AVAILABLE or index is None:
        return []
    embedder_instance = get_embedder()
    if embedder_instance is None:
        print("[Pinecone] Embedder not available for vector search")
        return []
    try:
        question_vec = embedder_instance.encode(question).tolist()

        query_params = {
            "vector": question_vec,
            "top_k": top_k,
            "include_metadata": True,
        }

        # Apply topic filter if detected
        if topic_filter:
            query_params["filter"] = {"topic": {"$eq": topic_filter}}

        results = index.query(**query_params)
        matches = results.get("matches", [])

        # Filter by strict minimum similarity score
        MIN_SCORE = 0.35
        filtered = [m for m in matches if m.get("score", 0) >= MIN_SCORE]
        if len(matches) > len(filtered):
            print(f"[Pinecone] Score filter: kept {len(filtered)}/{len(matches)} (threshold={MIN_SCORE})")

        chunks = []
        for match in filtered:
            meta = match.get("metadata", {})
            chunks.append({
                "text": meta.get("text", ""),
                "section": meta.get("section", ""),
                "topic": meta.get("topic", "general"),
                "keywords": meta.get("keywords", "").split(",") if meta.get("keywords") else [],
                "source": meta.get("source", ""),
                "page": meta.get("page", 0),
                "score": match.get("score", 0),
            })
        return chunks
    except Exception as e:
        print(f"[Pinecone] Search failed: {e}")
        return []


def local_chunks_fallback(question: str, top_k: int = 10, topic_filter: str = "") -> list:
    """Retrieve relevant chunks from local JSON with optional topic filtering."""
    local_file = PROJECT_ROOT / "parsed" / "local_chunks.json"
    if not local_file.exists():
        print(f"[Fallback] No local chunks file found at {local_file}")
        return []

    try:
        with open(local_file, "r", encoding="utf-8") as f:
            all_chunks = json.load(f)
    except Exception as e:
        print(f"[Fallback] Failed to load local chunks: {e}")
        return []

    if not all_chunks:
        return []

    # Normalize: handle both old (string) and new (dict) formats
    chunks = []
    for c in all_chunks:
        if isinstance(c, str):
            chunks.append({"text": c, "section": "", "topic": "general", "keywords": [], "source": "", "page": 0})
        else:
            chunks.append(c)

    # Apply topic filter if specified
    if topic_filter:
        topic_matched = [c for c in chunks if c.get("topic", "") == topic_filter]
        if topic_matched:
            chunks = topic_matched
            print(f"[Fallback] Filtered to {len(chunks)} chunks with topic='{topic_filter}'")

    # Keyword pre-filter: drop chunks with zero keyword overlap to the question
    from utils.context_compressor import keyword_filter
    chunks = keyword_filter(chunks, question)
    if not chunks:
        print("[Fallback] No chunks passed keyword filter")
        return []

    # Semantic search if embedder is available
    embedder_instance = get_embedder()
    if embedder_instance is None or np is None:
        print("[Fallback] Using first chunks as fallback (embedder/numpy unavailable)")
        return chunks[:top_k]

    try:
        texts = [c["text"] for c in chunks]
        q_emb = embedder_instance.encode(question)
        chunk_embs = embedder_instance.encode(texts)
        if len(chunk_embs.shape) == 1:
            chunk_embs = np.expand_dims(chunk_embs, 0)

        # Cosine similarity
        q_norm = np.linalg.norm(q_emb)
        c_norms = np.linalg.norm(chunk_embs, axis=1)
        sims = (chunk_embs @ q_emb) / (c_norms * q_norm + 1e-12)

        # Filter by strict minimum threshold
        MIN_SCORE = 0.45
        top_indices = np.argsort(sims)[::-1]
        selected = []
        for idx in top_indices:
            if sims[idx] >= MIN_SCORE and len(selected) < top_k:
                chunk = chunks[idx].copy()
                chunk["score"] = float(sims[idx])
                selected.append(chunk)

        return selected
    except Exception as e:
        print(f"[Fallback] Semantic search failed: {e}")
        return chunks[:top_k]


# ── Answer Generation ────────────────────────────────────────────────────────

NOT_FOUND_RESPONSE = "Not found in document."

GROUNDED_SYSTEM_PROMPT = f"""You are an RFP Document Analyst. You answer questions STRICTLY and ONLY from the provided context.

RULES (NEVER BREAK THESE):
1. Use ONLY information explicitly stated in the context below. NEVER add external knowledge, assumptions, or generalizations.
2. If the answer is NOT found in the context, respond EXACTLY with: "{NOT_FOUND_RESPONSE}"
3. Quote or closely paraphrase specific passages. Do NOT rephrase into vague summaries.
4. Cite the source section for every claim (e.g., "According to [Section: Executive Summary]...").
5. If the context is only loosely related but does not directly answer the question, respond with: "{NOT_FOUND_RESPONSE}"
6. NEVER use filler phrases like "comprehensive", "our organization", "proven capabilities". Only state what the document says.
7. Keep answers concise. Do not pad with generic language."""


def _clean_context_for_display(context: str) -> str:
    """Strip internal chunk metadata headers so raw markup never leaks to users."""
    # Remove lines like [Chunk 1 | Source: ... | Section: ... | Topic: ...]
    cleaned = re.sub(r"\[Chunk\s*\d+[^\]]*\]\n?", "", context)
    # Collapse excess whitespace
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def get_llm_status() -> dict:
    """Report which LLM backend is available."""
    if OLLAMA_AVAILABLE:
        try:
            client = ollama.Client(host=OLLAMA_HOST)
            client.list()  # quick connectivity check
            return {"available": True, "backend": "ollama", "model": OLLAMA_MODEL}
        except Exception:
            pass
    if client_openai is not None:
        return {"available": True, "backend": "openai", "model": "gpt-3.5-turbo"}
    return {"available": False, "backend": "mock", "model": "none"}


def _build_grounded_prompt(question: str, context: str) -> str:
    """Build a strict grounded prompt for the LLM."""
    return f"""{GROUNDED_SYSTEM_PROMPT}

CONTEXT (ranked by relevance):
{context}

QUESTION: {question}

ANSWER (cite sources, be specific, only use context above):"""


def _ask_ollama(prompt: str) -> Optional[str]:
    """Generate an answer using Ollama with strict grounding."""
    if not OLLAMA_AVAILABLE:
        return None

    try:
        client = ollama.Client(host=OLLAMA_HOST)
        response = client.chat(model=OLLAMA_MODEL, messages=[
            {
                'role': 'system',
                'content': GROUNDED_SYSTEM_PROMPT
            },
            {
                'role': 'user',
                'content': prompt
            }
        ])
        return response['message']['content'].strip()
    except Exception as e:
        print(f"[Ollama] Generation failed: {e}. Ensure Ollama is running and model '{OLLAMA_MODEL}' is pulled.")
        return None


def _ask_openai(prompt: str) -> Optional[str]:
    """Generate an answer using OpenAI with strict grounding."""
    try:
        response = client_openai.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": GROUNDED_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            max_tokens=500,
            temperature=0.3,  # Lower temperature for more factual answers
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"[OpenAI] API request failed: {e}")
        return None


def generate_mock_answer(question: str, context: str) -> str:
    """Generate a context-grounded mock answer when no LLM is available."""
    # Strip internal chunk headers so users never see raw metadata
    clean = _clean_context_for_display(context)
    if not clean.strip():
        return NOT_FOUND_RESPONSE

    # Extract the most relevant sentences from the cleaned context
    sentences = [s.strip() for s in clean.split(".") if len(s.strip()) > 20][:4]
    if not sentences:
        return NOT_FOUND_RESPONSE

    context_summary = ". ".join(sentences) + "."
    return f"Based on the document context: {context_summary}"


def generate_answer(question: str) -> dict:
    """
    Full RAG pipeline:
    1. Detect question topic
    2. Retrieve chunks (with topic filter)
    3. Compress context (deduplicate, re-rank, budget, format)
    4. Generate grounded answer (Ollama > OpenAI > Mock)

    Returns dict: {"answer": str, "llm_used": str}
    """
    # Step 1: Understand the query
    topic = _detect_query_topic(question)
    if topic:
        print(f"[QA] Detected topic: '{topic}'")

    # Step 2: Retrieve relevant chunks
    context_chunks = query_pinecone(question, top_k=15, topic_filter=topic)

    # If topic filter returned nothing, retry without filter
    if not context_chunks and topic:
        print(f"[QA] No results with topic filter '{topic}', retrying without filter")
        context_chunks = query_pinecone(question, top_k=15, topic_filter="")

    if not context_chunks:
        context_chunks = local_chunks_fallback(question, top_k=10, topic_filter=topic)

    if not context_chunks and topic:
        context_chunks = local_chunks_fallback(question, top_k=10, topic_filter="")

    if not context_chunks:
        return {"answer": NOT_FOUND_RESPONSE, "llm_used": "none"}

    print(f"[QA] Retrieved {len(context_chunks)} chunks")

    # Step 3: Compress context
    embedder_instance = get_embedder()
    compressed_context = compress_context(
        context_chunks, question,
        embedder=embedder_instance,
        max_chars=2000
    )

    if not compressed_context.strip():
        return {"answer": NOT_FOUND_RESPONSE, "llm_used": "none"}

    # Step 4: Build grounded prompt and generate answer
    prompt = _build_grounded_prompt(question, compressed_context)

    # Try Ollama first (primary LLM)
    if OLLAMA_AVAILABLE:
        answer = _ask_ollama(prompt)
        if answer:
            return {"answer": answer, "llm_used": "ollama"}

    # Fallback to OpenAI
    if client_openai is not None:
        answer = _ask_openai(prompt)
        if answer:
            return {"answer": answer, "llm_used": "openai"}

    # Final fallback: mock answer (with cleaned context)
    return {"answer": generate_mock_answer(question, compressed_context), "llm_used": "mock"}


# ── DocX and Pipeline (kept for backward compat) ─────────────────────────────

def write_to_docx(doc, question, answer, txt_path=None):
    """Write a Q&A pair to a docx document or fallback text file."""
    if txt_path is None:
        txt_path = PROJECT_ROOT / "output.txt"

    if DOCX_AVAILABLE and doc is not None:
        doc.add_heading("Question", level=2)
        doc.add_paragraph(question)
        doc.add_heading("Answer", level=2)
        doc.add_paragraph(answer)
    else:
        with open(txt_path, "a", encoding="utf-8") as f:
            f.write("Question:\n")
            f.write(question + "\n\n")
            f.write("Answer:\n")
            f.write(answer + "\n\n")
            f.write("---\n\n")


def run_qa_pipeline(question_file=None, output_path=None):
    """
    Run the full Q&A pipeline: load questions -> retrieve context -> generate answers -> save output.
    """
    if question_file is None:
        question_file = PROJECT_ROOT / "data" / "questions.txt"
    if output_path is None:
        output_path = PROJECT_ROOT / "output.docx"

    question_file = Path(question_file)
    output_path = Path(output_path)
    txt_output = PROJECT_ROOT / "output.txt"

    if not question_file.exists():
        print(f"[QA] [ERROR] Questions file not found: {question_file}")
        return

    if DOCX_AVAILABLE:
        doc = DocxDocument()
        doc.add_heading("Q&A Output", level=1)
    else:
        doc = None
        open(txt_output, "w", encoding="utf-8").close()

    with open(question_file, "r", encoding="utf-8") as f:
        questions = [line.strip() for line in f if line.strip()]

    print(f"\n[QA] Processing {len(questions)} questions...")

    if OLLAMA_AVAILABLE:
        print(f"[QA] Using: Ollama ({OLLAMA_MODEL}) with strict grounding")
    elif client_openai is not None:
        print("[QA] Using: OpenAI GPT-3.5 with strict grounding")
    else:
        print("[QA] Using: Mock answer generator (no LLM available)")

    for i, question in enumerate(questions, 1):
        print(f"[QA] ({i}/{len(questions)}) Generating answer...")
        result = generate_answer(question)
        answer = result["answer"] if isinstance(result, dict) else result
        write_to_docx(doc, question, answer, txt_path=txt_output)

    if DOCX_AVAILABLE and doc is not None:
        doc.save(str(output_path))
        print(f"\n[QA] [OK] All answers saved to '{output_path}'")
    else:
        print(f"\n[QA] [OK] All answers saved to '{txt_output}'")


__all__ = ["run_qa_pipeline", "generate_answer", "get_llm_status"]