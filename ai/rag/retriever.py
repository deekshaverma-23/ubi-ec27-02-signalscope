"""
Label Corpus Retriever:
- Primary: Metadata-filtered pgvector cosine similarity search over FDA SPL sections
- Baseline: BM25 lexical retrieval for controlled evaluation comparison (Keyword vs. Semantic RAG)
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Any

from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.db.models import LabelChunk

logger = logging.getLogger(__name__)

_SECTION_HINTS: list[tuple[str, tuple[str, ...]]] = [
    ("boxed_warning", ("boxed warning", "black box", "box warning")),
    ("contraindications", ("contraindicat", "must not be used", "do not use with", "prohibited")),
    ("drug_interactions", ("interact", "coadminister", "concomitant", "cyp3a4", "p-gp", "inhibitor", "inducer")),
    ("adverse_reactions", ("adverse reaction", "side effect", "clinical trial", "incidence", "postmarketing")),
]


def _infer_section_hint(query: str) -> str | None:
    q_low = query.lower()
    for sec, patterns in _SECTION_HINTS:
        if any(p in q_low for p in patterns):
            return sec
    return None


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    logger.info(f"Loading local embedding model: {settings.EMBEDDING_MODEL_NAME}")
    return SentenceTransformer(settings.EMBEDDING_MODEL_NAME)


def retrieve_semantic_chunks(
    db: Session,
    query: str,
    drug_name: str | None = None,
    section_name: str | None = None,
    top_k: int = 4,
    min_similarity: float = 0.25,
) -> list[dict[str, Any]]:
    """
    Retrieves top-k distinct label chunks from pgvector with optional drug_name and section_name filters.
    """
    model = get_embedding_model()
    query_vec = model.encode([query], normalize_embeddings=True)[0]
    vec_literal = "[" + ",".join(f"{float(x):.6f}" for x in query_vec) + "]"

    where_clauses = ["1=1"]
    params: dict[str, Any] = {"qvec": vec_literal, "fetch_k": max(top_k * 4, 16)}

    if drug_name:
        where_clauses.append("drug_name = :drug_name")
        params["drug_name"] = drug_name.strip().lower()

    if section_name:
        where_clauses.append("section_name = :section_name")
        params["section_name"] = section_name.strip().lower()

    sql = text(
        f"""
        SELECT
            id,
            drug_name,
            set_id,
            section_name,
            chunk_index,
            content,
            1 - (embedding <=> CAST(:qvec AS vector)) AS similarity
        FROM label_chunks
        WHERE {' AND '.join(where_clauses)}
        ORDER BY embedding <=> CAST(:qvec AS vector) ASC
        LIMIT :fetch_k
        """
    )

    hinted_section = section_name or _infer_section_hint(query)
    rows = db.execute(sql, params).mappings().all()

    seen_keys: set[tuple[str, str, int]] = set()
    scored_results: list[tuple[float, dict[str, Any]]] = []
    for r in rows:
        sim = float(r["similarity"])
        if sim < min_similarity:
            continue
        key = (r["drug_name"], r["section_name"], int(r["chunk_index"]))
        if key in seen_keys:
            continue
        seen_keys.add(key)

        boost = 0.12 if (hinted_section and r["section_name"] == hinted_section) else 0.0
        scored_results.append(
            (
                sim + boost,
                {
                    "chunk_id": int(r["id"]),
                    "drug_name": r["drug_name"],
                    "set_id": r["set_id"],
                    "section_name": r["section_name"],
                    "chunk_index": int(r["chunk_index"]),
                    "content": r["content"],
                    "score": round(sim, 4),
                    "retrieval_mode": "semantic_pgvector",
                },
            )
        )

    scored_results.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored_results[:top_k]]


def retrieve_bm25_chunks(
    db: Session,
    query: str,
    drug_name: str | None = None,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    """
    Lexical BM25 baseline retriever over the same SPL label chunks for empirical benchmarking.
    """
    stmt = select(LabelChunk)
    if drug_name:
        stmt = stmt.where(LabelChunk.drug_name == drug_name.strip().lower())

    chunks = db.scalars(stmt).all()
    if not chunks:
        return []

    def tokenize(txt: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", txt.lower())

    corpus_tokens = [tokenize(c.content) for c in chunks]
    bm25 = BM25Okapi(corpus_tokens)
    scores = bm25.get_scores(tokenize(query))

    ranked = sorted(zip(chunks, scores), key=lambda pair: pair[1], reverse=True)
    seen_keys: set[tuple[str, str, int]] = set()
    results: list[dict[str, Any]] = []
    for chunk, score in ranked:
        if score <= 0.0:
            continue
        key = (chunk.drug_name, chunk.section_name, chunk.chunk_index)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        results.append(
            {
                "chunk_id": chunk.id,
                "drug_name": chunk.drug_name,
                "set_id": chunk.set_id,
                "section_name": chunk.section_name,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "score": round(float(score), 4),
                "retrieval_mode": "keyword_bm25",
            }
        )
        if len(results) >= top_k:
            break
    return results
