"""
Vector storage utilities: Pinecone upload with local JSON fallback.
Stores enriched chunks with metadata (section, topic, keywords, source, page).
"""

import json
import os
import uuid
from pathlib import Path

# --- Optional imports ---
try:
    from pinecone import Pinecone, ServerlessSpec
    PINECONE_AVAILABLE = True
except Exception:
    PINECONE_AVAILABLE = False
    Pinecone = None

try:
    from sentence_transformers import SentenceTransformer
    EMBEDDER_AVAILABLE = True
except ImportError:
    EMBEDDER_AVAILABLE = False
    SentenceTransformer = None

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / ".env")
except ImportError:
    pass

INDEX_NAME = "rfp-docs"
EMBEDDING_DIM = 384  # all-MiniLM-L6-v2 produces 384-dim vectors

# Lazy-loaded embedder
_embedder = None


def _get_embedder():
    """Lazy-load the sentence-transformers model."""
    global _embedder
    if _embedder is not None:
        return _embedder
    if not EMBEDDER_AVAILABLE:
        return None
    try:
        _embedder = SentenceTransformer("all-MiniLM-L6-v2")
        return _embedder
    except Exception as e:
        print(f"[Embedder] Failed to load model: {e}")
        return None


def _get_pinecone_client():
    """Initialize Pinecone client from environment variables."""
    if not PINECONE_AVAILABLE:
        return None
    api_key = os.getenv("PINECONE_API_KEY", "")
    if not api_key or api_key.startswith("your_") or api_key.startswith("your-"):
        print("[Pinecone] PINECONE_API_KEY not set -- skipping cloud upload")
        return None
    try:
        pc = Pinecone(api_key=api_key)
        return pc
    except Exception as e:
        print(f"[Pinecone] Failed to connect: {e}")
        return None


def _ensure_index(pc):
    """Create index if it doesn't exist."""
    try:
        existing_indexes = [index_info["name"] for index_info in pc.list_indexes()]
        if INDEX_NAME not in existing_indexes:
            print(f"[Pinecone] Creating index: {INDEX_NAME} (this may take a moment)")
            pc.create_index(
                name=INDEX_NAME,
                dimension=EMBEDDING_DIM,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud="aws",
                    region="us-east-1"
                )
            )
            print(f"[Pinecone] Created index: {INDEX_NAME}")
        else:
            print(f"[Pinecone] Using existing index: {INDEX_NAME}")

        return pc.Index(INDEX_NAME)
    except Exception as e:
        print(f"[Pinecone] Failed to ensure index: {e}")
        raise


def _save_local_fallback(enriched_chunks: list):
    """
    Save enriched chunks locally as JSON when Pinecone is unavailable.
    Accepts list of dicts: [{"text": ..., "section": ..., "topic": ..., ...}, ...]
    """
    parsed_dir = Path(__file__).parent.parent / "parsed"
    parsed_dir.mkdir(parents=True, exist_ok=True)

    local_file = parsed_dir / "local_chunks.json"

    # Append to existing chunks if file exists
    existing = []
    if local_file.exists():
        try:
            with open(local_file, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    existing.extend(enriched_chunks)

    with open(local_file, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    print(f"[Fallback] Saved {len(enriched_chunks)} chunks locally -> {local_file}")
    print(f"[Fallback] Total local chunks: {len(existing)}")


def upload_chunks_to_pinecone(enriched_chunks: list):
    """
    Upload enriched chunks to Pinecone with full metadata.
    
    Args:
        enriched_chunks: list of dicts with keys:
            text, section, topic, keywords, source, page
    Falls back to saving locally as JSON if Pinecone or embeddings are unavailable.
    """
    if not enriched_chunks:
        print("[Upload] No chunks to upload.")
        return

    # Extract text for embedding
    chunk_texts = [c["text"] if isinstance(c, dict) else c for c in enriched_chunks]

    # Try to get embedder
    embedder = _get_embedder()
    if embedder is None:
        print("[Upload] Embedder unavailable -- saving chunks locally")
        _save_local_fallback(enriched_chunks)
        return

    # Try to get Pinecone client
    pc = _get_pinecone_client()
    if pc is None:
        print("[Upload] Pinecone unavailable -- saving chunks locally")
        _save_local_fallback(enriched_chunks)
        return

    # Generate embeddings
    try:
        embeddings = embedder.encode(chunk_texts)
    except Exception as e:
        print(f"[Upload] Embedding generation failed: {e}")
        _save_local_fallback(enriched_chunks)
        return

    # Ensure index exists and get index object
    try:
        index = _ensure_index(pc)
    except Exception:
        _save_local_fallback(enriched_chunks)
        return

    # Upload vectors with metadata to Pinecone
    try:
        vectors = []
        for chunk, embedding in zip(enriched_chunks, embeddings):
            if isinstance(chunk, dict):
                metadata = {
                    "text": chunk["text"],
                    "section": chunk.get("section", ""),
                    "topic": chunk.get("topic", "general"),
                    "keywords": ",".join(chunk.get("keywords", [])),
                    "source": chunk.get("source", ""),
                    "page": chunk.get("page", 0),
                }
            else:
                metadata = {"text": chunk}

            vectors.append({
                "id": str(uuid.uuid4()),
                "values": embedding.tolist(),
                "metadata": metadata,
            })

        # Upload in batches of 100
        batch_size = 100
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i : i + batch_size]
            index.upsert(vectors=batch)

        print(f"[Pinecone] [OK] Uploaded {len(vectors)} vectors with metadata to index '{INDEX_NAME}'")
        # Also save locally so answers work when LLM is unavailable
        _save_local_fallback(enriched_chunks)

    except Exception as e:
        print(f"[Pinecone] Upload failed: {e}")
        _save_local_fallback(enriched_chunks)
