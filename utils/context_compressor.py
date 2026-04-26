"""
Context Compressor: Keyword-filters, re-ranks, deduplicates, and budgets
retrieved chunks before sending them to the LLM for answer generation.

Only chunks with BOTH keyword relevance AND semantic relevance pass through.
"""

import re

try:
    import numpy as np
    NP_AVAILABLE = True
except ImportError:
    np = None
    NP_AVAILABLE = False


# ── Common stop words to ignore in keyword matching ──────────────────────────
_STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "through", "during",
    "before", "after", "above", "below", "between", "and", "but", "or",
    "not", "no", "nor", "so", "if", "then", "than", "that", "this",
    "these", "those", "it", "its", "we", "our", "they", "their", "you",
    "your", "he", "she", "his", "her", "all", "each", "any", "both",
    "more", "most", "other", "some", "such", "only", "also", "very",
    "what", "how", "why", "when", "where", "which", "who", "whom",
    "about", "there", "here", "many", "much",
}


def _extract_query_terms(question: str) -> set:
    """Extract meaningful terms from the user question (lowercase, no stop words)."""
    words = set(re.findall(r"[a-zA-Z]{3,}", question.lower()))
    return words - _STOP_WORDS


def _chunk_has_keyword_match(chunk, query_terms: set, min_matches: int = 1) -> bool:
    """
    Check if a chunk has at least `min_matches` keyword overlaps with the query.
    Looks at: chunk text, chunk keywords metadata, and section title.
    """
    if not query_terms:
        return True  # No query terms extracted, skip filtering

    text = chunk["text"] if isinstance(chunk, dict) else chunk
    chunk_words = set(re.findall(r"[a-zA-Z]{3,}", text.lower()))

    # Also check metadata keywords and section title
    if isinstance(chunk, dict):
        meta_keywords = chunk.get("keywords", [])
        if isinstance(meta_keywords, str):
            meta_keywords = meta_keywords.split(",")
        chunk_words.update(kw.strip().lower() for kw in meta_keywords if kw.strip())

        section = chunk.get("section", "")
        chunk_words.update(re.findall(r"[a-zA-Z]{3,}", section.lower()))

    overlap = query_terms & chunk_words
    return len(overlap) >= min_matches


def _text_overlap_ratio(a: str, b: str) -> float:
    """Compute word-level Jaccard overlap between two strings."""
    words_a = set(a.lower().split())
    words_b = set(b.lower().split())
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union)


def keyword_filter(chunks: list, question: str) -> list:
    """
    Remove chunks that have ZERO keyword overlap with the question.
    This is the first aggressive filter before semantic re-ranking.
    """
    query_terms = _extract_query_terms(question)
    if not query_terms:
        return chunks

    relevant = []
    for chunk in chunks:
        if _chunk_has_keyword_match(chunk, query_terms, min_matches=1):
            relevant.append(chunk)

    removed = len(chunks) - len(relevant)
    if removed > 0:
        print(f"[Compressor] Keyword filter removed {removed} unrelated chunks")
    return relevant


def deduplicate_chunks(chunks: list, threshold: float = 0.75) -> list:
    """
    Remove near-duplicate chunks (>threshold Jaccard overlap).
    Keeps the first occurrence (assumed higher relevance if pre-sorted by score).
    """
    kept = []
    for chunk in chunks:
        text = chunk["text"] if isinstance(chunk, dict) else chunk
        is_dup = False
        for existing in kept:
            existing_text = existing["text"] if isinstance(existing, dict) else existing
            if _text_overlap_ratio(text, existing_text) > threshold:
                is_dup = True
                break
        if not is_dup:
            kept.append(chunk)
    return kept


def rerank_by_question(chunks: list, question: str, embedder=None) -> list:
    """
    Re-rank chunks by cosine similarity to the question.
    Also drops chunks below a final strict threshold (0.35).
    """
    if not embedder or not NP_AVAILABLE or not chunks:
        return chunks

    try:
        texts = [c["text"] if isinstance(c, dict) else c for c in chunks]
        q_emb = embedder.encode(question)
        chunk_embs = embedder.encode(texts)

        if len(chunk_embs.shape) == 1:
            chunk_embs = np.expand_dims(chunk_embs, 0)

        q_norm = np.linalg.norm(q_emb)
        c_norms = np.linalg.norm(chunk_embs, axis=1)
        sims = (chunk_embs @ q_emb) / (c_norms * q_norm + 1e-12)

        # Strict re-rank threshold — drop anything below 0.35 after re-scoring
        RERANK_THRESHOLD = 0.35
        ranked_indices = np.argsort(sims)[::-1]
        result = []
        for idx in ranked_indices:
            if sims[idx] >= RERANK_THRESHOLD:
                chunk = chunks[idx] if isinstance(chunks[idx], dict) else {"text": chunks[idx]}
                chunk = chunk.copy() if isinstance(chunk, dict) else chunk
                if isinstance(chunk, dict):
                    chunk["rerank_score"] = float(sims[idx])
                result.append(chunk)

        dropped = len(chunks) - len(result)
        if dropped > 0:
            print(f"[Compressor] Re-rank dropped {dropped} low-relevance chunks (threshold={RERANK_THRESHOLD})")
        return result
    except Exception as e:
        print(f"[Compressor] Re-ranking failed: {e}")
        return chunks


def apply_budget(chunks: list, max_chars: int = 1500) -> list:
    """
    Trim the chunk list to fit within a character budget.
    Returns as many full chunks as possible.
    """
    selected = []
    total = 0
    for chunk in chunks:
        text = chunk["text"] if isinstance(chunk, dict) else chunk
        if total + len(text) > max_chars and selected:
            break
        selected.append(chunk)
        total += len(text)
    return selected


def format_context_for_llm(chunks: list) -> str:
    """
    Format chunks with source attribution labels for the LLM prompt.
    """
    formatted_parts = []
    for i, chunk in enumerate(chunks, 1):
        if isinstance(chunk, dict):
            source = chunk.get("source", "Unknown")
            section = chunk.get("section", "Unknown")
            topic = chunk.get("topic", "general")
            text = chunk["text"]
            header = f"[Chunk {i} | Source: {source} | Section: {section} | Topic: {topic}]"
            formatted_parts.append(f"{header}\n{text}")
        else:
            formatted_parts.append(f"[Chunk {i}]\n{chunk}")

    return "\n\n".join(formatted_parts)


def compress_context(chunks: list, question: str,
                     embedder=None, max_chars: int = 1500) -> str:
    """
    Full compression pipeline (strict):
    1. Keyword filter (drop chunks with zero keyword match to question)
    2. Deduplicate (>75% overlap)
    3. Re-rank by question relevance (drop below 0.35)
    4. Apply character budget (1500 chars)
    5. Format with source attribution

    Returns formatted context string, or empty string if nothing relevant.
    """
    if not chunks:
        return ""

    # Step 1: Keyword relevance gate
    keyword_matched = keyword_filter(chunks, question)
    if not keyword_matched:
        print("[Compressor] No chunks passed keyword filter")
        return ""

    # Step 2: Deduplicate
    unique_chunks = deduplicate_chunks(keyword_matched, threshold=0.75)
    if len(unique_chunks) < len(keyword_matched):
        print(f"[Compressor] Removed {len(keyword_matched) - len(unique_chunks)} duplicate chunks")

    # Step 3: Re-rank by relevance to question (with strict threshold)
    ranked = rerank_by_question(unique_chunks, question, embedder)
    if not ranked:
        print("[Compressor] No chunks survived re-ranking")
        return ""

    # Step 4: Apply budget
    budgeted = apply_budget(ranked, max_chars=max_chars)
    print(f"[Compressor] Final: {len(budgeted)} chunks within {max_chars}-char budget")

    # Step 5: Format with source labels
    return format_context_for_llm(budgeted)
