"""
Smart Chunk Processor: Section-aware splitting with auto-metadata extraction.

Produces small, topic-focused chunks (≤400 chars) that never break mid-sentence,
with metadata tags (section, topic, keywords, source, page) for filtered retrieval.
"""

import re
from pathlib import Path

# ── Section header detection patterns ────────────────────────────────────────
_SECTION_PATTERNS = [
    # Numbered sections: "1.", "1.1", "1.1.1", "Section 1"
    re.compile(r"^(?:Section\s+)?\d+(?:\.\d+)*[\.\)]\s+\S", re.IGNORECASE),
    # ALL-CAPS headings (≥3 words, no lowercase)
    re.compile(r"^[A-Z][A-Z\s\-&:,/]{8,}$"),
    # Title-case headings preceded by blank context (heuristic)
    re.compile(r"^[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,8}\s*:?\s*$"),
    # Markdown-style headings
    re.compile(r"^#{1,4}\s+\S"),
]

# ── Topic keyword maps ──────────────────────────────────────────────────────
_TOPIC_KEYWORDS = {
    "timeline":    ["timeline", "schedule", "milestone", "deadline", "phase", "duration", "start date", "end date", "delivery", "completion"],
    "budget":      ["budget", "cost", "price", "pricing", "fee", "funding", "financial", "expenditure", "invoice", "payment"],
    "staffing":    ["staff", "personnel", "team", "employee", "workforce", "hiring", "retention", "training", "qualification", "experience"],
    "compliance":  ["compliance", "regulation", "regulatory", "legal", "license", "certification", "audit", "standard", "requirement", "policy", "bid", "bidding", "bidder"],
    "legal":       ["terms", "conditions", "contract", "clause", "agreement", "bid", "bidding", "bidder", "tender", "proposal", "deviation", "eligibility", "disqualification", "penalty", "dispute", "arbitration", "indemnity", "warranty", "liability"],
    "technology":  ["technology", "software", "hardware", "system", "platform", "infrastructure", "integration", "database", "network", "cloud"],
    "scope":       ["scope", "objective", "goal", "deliverable", "requirement", "specification", "expectation", "outcome", "performance"],
    "reporting":   ["report", "reporting", "metric", "kpi", "dashboard", "tracking", "monitoring", "measurement", "analytics", "data"],
    "transition":  ["transition", "implementation", "onboarding", "migration", "handoff", "cutover", "go-live", "deployment"],
    "healthcare":  ["health", "medical", "clinical", "patient", "hospital", "physician", "nurse", "emr", "ehr", "hipaa"],
}


def _is_section_header(line: str) -> bool:
    """Check if a line looks like a section/heading."""
    stripped = line.strip()
    if not stripped or len(stripped) < 3:
        return False
    for pattern in _SECTION_PATTERNS:
        if pattern.match(stripped):
            return True
    return False


def _detect_topic(text: str) -> str:
    """Classify a chunk into a topic based on keyword density."""
    lower = text.lower()
    scores = {}
    for topic, keywords in _TOPIC_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in lower)
        if score > 0:
            scores[topic] = score
    if scores:
        return max(scores, key=scores.get)
    return "general"


def _extract_keywords(text: str, max_keywords: int = 5) -> list:
    """Extract the most distinctive keywords from a chunk."""
    # Common stop words to ignore
    stop = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "shall", "can", "to", "of", "in", "for",
        "on", "with", "at", "by", "from", "as", "into", "through", "during",
        "before", "after", "above", "below", "between", "and", "but", "or",
        "not", "no", "nor", "so", "if", "then", "than", "that", "this",
        "these", "those", "it", "its", "we", "our", "they", "their", "you",
        "your", "he", "she", "his", "her", "all", "each", "any", "both",
        "more", "most", "other", "some", "such", "only", "also", "very",
    }
    words = re.findall(r"[a-zA-Z]{3,}", text.lower())
    freq = {}
    for w in words:
        if w not in stop:
            freq[w] = freq.get(w, 0) + 1
    sorted_words = sorted(freq, key=freq.get, reverse=True)
    return sorted_words[:max_keywords]


def _extract_page_number(text: str) -> int:
    """Try to find the page number from --- Page N --- markers."""
    match = re.search(r"---\s*Page\s+(\d+)", text)
    return int(match.group(1)) if match else 0


def _split_into_sentences(text: str) -> list:
    """Split text into sentences, keeping sentence boundaries intact."""
    # Split on sentence-ending punctuation followed by space or newline
    parts = re.split(r'(?<=[.!?])\s+', text)
    return [p.strip() for p in parts if p.strip()]


def process_chunks(docs: list, source_filename: str,
                   max_chunk_chars: int = 400, overlap_chars: int = 80) -> list:
    """
    Convert parsed Document objects into metadata-enriched chunks.

    Args:
        docs: list of Document objects with .page_content
        source_filename: original PDF filename
        max_chunk_chars: target maximum chunk size
        overlap_chars: overlap between consecutive chunks

    Returns:
        list of dicts: [{"text": ..., "section": ..., "topic": ...,
                         "keywords": [...], "source": ..., "page": N}, ...]
    """
    # Step 1: Combine all document text
    full_text = "\n\n".join(d.page_content for d in docs if d.page_content)
    if not full_text.strip():
        return []

    # Step 2: Split into sections based on detected headers
    lines = full_text.split("\n")
    sections = []
    current_section_title = "Introduction"
    current_lines = []

    for line in lines:
        if _is_section_header(line):
            # Save previous section
            if current_lines:
                section_text = "\n".join(current_lines).strip()
                if section_text:
                    sections.append((current_section_title, section_text))
            current_section_title = line.strip()
            current_lines = []
        else:
            current_lines.append(line)

    # Don't forget the last section
    if current_lines:
        section_text = "\n".join(current_lines).strip()
        if section_text:
            sections.append((current_section_title, section_text))

    # Step 3: Sub-split each section into sentence-aware chunks
    enriched_chunks = []

    for section_title, section_text in sections:
        # Clean up page markers but remember the page number
        page_num = _extract_page_number(section_text)
        clean_text = re.sub(r"---\s*Page\s+\d+\s*(?:\(OCR\))?\s*---", "", section_text).strip()

        if not clean_text:
            continue

        sentences = _split_into_sentences(clean_text)
        if not sentences:
            continue

        # Build chunks by accumulating sentences until we hit the budget
        current_chunk_sentences = []
        current_len = 0

        for sentence in sentences:
            sentence_len = len(sentence)

            if current_len + sentence_len > max_chunk_chars and current_chunk_sentences:
                # Emit current chunk
                chunk_text = " ".join(current_chunk_sentences)
                enriched_chunks.append({
                    "text": chunk_text,
                    "section": section_title,
                    "topic": _detect_topic(chunk_text),
                    "keywords": _extract_keywords(chunk_text),
                    "source": source_filename,
                    "page": page_num,
                })

                # Overlap: keep last sentence(s) that fit within overlap budget
                overlap_sentences = []
                overlap_len = 0
                for s in reversed(current_chunk_sentences):
                    if overlap_len + len(s) <= overlap_chars:
                        overlap_sentences.insert(0, s)
                        overlap_len += len(s)
                    else:
                        break
                current_chunk_sentences = overlap_sentences
                current_len = overlap_len

            current_chunk_sentences.append(sentence)
            current_len += sentence_len

        # Emit the final chunk for this section
        if current_chunk_sentences:
            chunk_text = " ".join(current_chunk_sentences)
            enriched_chunks.append({
                "text": chunk_text,
                "section": section_title,
                "topic": _detect_topic(chunk_text),
                "keywords": _extract_keywords(chunk_text),
                "source": source_filename,
                "page": page_num,
            })

    print(f"[ChunkProcessor] Created {len(enriched_chunks)} enriched chunks from {source_filename}")
    return enriched_chunks
