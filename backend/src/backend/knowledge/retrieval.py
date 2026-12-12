"""Embeddings + hybrid retrieval adapted from kotaemon (Apache-2.0).

Adapted from:
  Cinnamon/kotaemon @ 9ad3e4e49aa35b8acddd235918a5d9753c1cfdf9
  libs/kotaemon/kotaemon/indices/vectorindex.py — `VectorRetrieval.run`
  (retrieval_mode "hybrid": vector similarity + text/full-text search,
  results merged and deduplicated, then cut to top_k)

Key adaptations for EduMind:
  * no external vector store — embeddings live in `knowledge_chunks` (PG15,
    DOUBLE PRECISION[]), cosine similarity computed in Python over the
    course-scoped candidate set (pgvector unavailable in this environment);
  * both channels are restricted to the requesting user's course scope
    (course-level access control, spec §9);
  * a lexical (BM25-style) scorer replaces kotaemon's doc_store.query because
    we query PostgreSQL, not a dedicated full-text engine.

License: Apache License 2.0 — © Cinnamon. License text preserved in
docs/OPEN_SOURCE_ATTRIBUTIONS.md.
"""
import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np

from sqlalchemy.orm import Session

from backend.models_knowledge import KnowledgeChunk

_WORD_RE = re.compile(r"[\w]+", re.UNICODE)


def tokenize(text: str) -> List[str]:
    return [w.lower() for w in _WORD_RE.findall(text or "")]


# ---------------------------------------------------------------------------
# Deterministic hashing embedding (CPU-only, offline, no model download).
# ---------------------------------------------------------------------------
def embed_text(text: str, dims: int = 128, seed: int = 7) -> List[float]:
    """Deterministic "embedding" for offline mode.

    A stable token-hashing vector (bag-of-words hashed into `dims` slots,
    L2-normalized). It is NOT a semantic embedding — with a hosted provider
    configured the LLMClient adapter would call the provider's embedding
    endpoint instead; offline mode falls back to this so the whole RAG
    pipeline is runnable without keys (spec: offline demo must work).
    """
    vec = np.zeros(dims, dtype=np.float64)
    tokens = tokenize(text)
    for token in tokens:
        slot = hash(token) % dims if not token.isdigit() else (int(token) % dims)
        vec[slot] += 1.0
    if tokens:
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
    return vec.tolist()


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b:
        return 0.0
    va, vb = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


# ---------------------------------------------------------------------------
# Lexical channel: BM25 (replaces kotaemon's doc_store.query full-text path)
# ---------------------------------------------------------------------------
def bm25_scores(query: str, documents: List[str], k1: float = 1.5, b: float = 0.75) -> List[float]:
    """Standard BM25 ranking over the candidate set."""
    query_terms = set(tokenize(query))
    if not query_terms or not documents:
        return [0.0] * len(documents)

    doc_terms = [tokenize(d) for d in documents]
    avg_len = sum(len(t) for t in doc_terms) / len(doc_terms) or 1.0
    df: Dict[str, int] = {}
    for terms in doc_terms:
        for term in set(terms):
            df[term] = df.get(term, 0) + 1
    n = len(doc_terms)

    scores = []
    for terms in doc_terms:
        tf: Dict[str, int] = {}
        for t in terms:
            tf[t] = tf.get(t, 0) + 1
        score = 0.0
        for term in query_terms:
            if term not in tf:
                continue
            idf = math.log((n - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
            score += idf * (tf[term] * (k1 + 1)) / (
                tf[term] + k1 * (1 - b + b * len(terms) / avg_len)
            )
        scores.append(score)
    return scores


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    page: Optional[int]
    content: str
    score: float
    channel: str  # "vector" | "text" (kotaemon provenance)


def hybrid_retrieve(
    db: Session,
    course_id,
    query: str,
    top_k: int = 5,
    first_round_mult: int = 10,
    mode: str = "hybrid",  # vector | text | hybrid — kotaemon retrieval_mode
) -> List[RetrievedChunk]:
    """kotaemon VectorRetrieval.run("hybrid") ported onto SQLAlchemy/PG15.

    Both channels fetch the same first-round candidate set restricted to the
    course (access control), results are merged/deduplicated by chunk id,
    then cut to top_k — mirroring the original flow which queries the vector
    store and the doc store in parallel and merges.
    """
    candidates: List[KnowledgeChunk] = (
        db.query(KnowledgeChunk)
        .filter(KnowledgeChunk.course_id == course_id)
        .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
        .limit(1000)
        .all()
    )
    if not candidates:
        return []

    first_round_k = top_k * first_round_mult

    # --- vector channel -----------------------------------------------------
    vector_ranked: List[RetrievedChunk] = []
    if mode in ("vector", "hybrid"):
        query_vec = embed_text(query)
        scored = []
        for chunk in candidates:
            if not chunk.embedding:
                continue
            scored.append((cosine_similarity(query_vec, chunk.embedding), chunk))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        seen_ids = set()
        for score, chunk in scored[:first_round_k]:
            if chunk.id in seen_ids:
                continue
            seen_ids.add(chunk.id)
            vector_ranked.append(_to_retrieved(chunk, score, "vector"))

    # --- text channel (BM25 over the doc store) ------------------------------
    text_ranked: List[RetrievedChunk] = []
    if mode in ("text", "hybrid"):
        lexical = bm25_scores(query, [c.content for c in candidates])
        order = sorted(range(len(candidates)), key=lambda i: lexical[i], reverse=True)
        seen_ids = set()
        for idx in order[:first_round_k]:
            if lexical[idx] <= 0:
                continue
            chunk = candidates[idx]
            if chunk.id in seen_ids:
                continue
            seen_ids.add(chunk.id)
            text_ranked.append(_to_retrieved(chunk, float(lexical[idx]), "text"))

    # --- merge (kotaemon: text results first, then vector results) -----------
    merged: Dict[str, RetrievedChunk] = {}
    for item in text_ranked:
        merged[item.chunk_id] = item
    for item in vector_ranked:
        if item.chunk_id not in merged:
            merged[item.chunk_id] = item

    # Reciprocal-rank fusion over the two channels (stable hybrid order).
    if mode == "hybrid" and merged:
        k = 60
        rrf: Dict[str, float] = {}
        for channel_items in (text_ranked, vector_ranked):
            for rank, item in enumerate(channel_items):
                rrf[item.chunk_id] = rrf.get(item.chunk_id, 0.0) + 1.0 / (k + rank + 1)
        ranked = sorted(merged.values(), key=lambda r: rrf.get(r.chunk_id, 0.0), reverse=True)
        for item in ranked:
            item.score = round(rrf.get(item.chunk_id, 0.0), 6)
        return ranked[:top_k]

    # single-channel modes: keep each channel's own ordering
    combined = vector_ranked if mode == "vector" else text_ranked
    return combined[:top_k]


def _to_retrieved(chunk: KnowledgeChunk, score: float, channel: str) -> RetrievedChunk:
    document_title = ""
    if chunk.document is not None:
        document_title = chunk.document.title or ""
    return RetrievedChunk(
        chunk_id=str(chunk.id),
        document_id=str(chunk.document_id),
        document_title=document_title,
        page=chunk.page,
        content=chunk.content,
        score=round(float(score), 6),
        channel=channel,
    )
