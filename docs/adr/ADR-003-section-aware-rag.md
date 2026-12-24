# ADR-003: Section-Aware Semantic RAG with Local `all-MiniLM-L6-v2` and Deterministic Refusal

- **Status:** Accepted
- **Date:** December 2026
- **Context:** SignalScope (UBI-EC27-02)

## Context

Safety analysts verifying whether an adverse event is already listed on an FDA drug label must distinguish between high-severity regulatory sections (`boxed_warning`, `warnings_and_precautions`) and general postmarketing lists (`adverse_reactions`), while never receiving hallucinated answers for drugs or clinical claims absent from the ingested corpus (`FR-M05`, `AC-05`, `AC-12`).

## Decision

Implement a **metadata-filtered, section-aware semantic RAG pipeline** (`ai/rag/retriever.py` and `ai/rag/qa_chain.py`):

1. **Section-Preserving Ingestion:** Parse openFDA SPL labels separately by section (`boxed_warning`, `warnings_and_precautions`, `adverse_reactions`) and store `drug_name`, `set_id`, `section_name`, and `chunk_index` on every `LabelChunk`.
2. **Local Embeddings:** Encode chunks and queries locally using `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, normalized cosine similarity).
3. **Section-Intent Boosting & Deduplication:** Apply lightweight intent alignment (+0.12 cosine boost) when queries explicitly reference boxed warnings, contraindications, interactions, or adverse reactions, and deduplicate `(drug_name, section_name, chunk_index)` keys.
4. **Two-Stage Refusal Guardrail:** Enforce a deterministic pre-LLM similarity threshold (`min_similarity = 0.28`) plus strict prompt grounding so unanswerable or out-of-corpus queries return `"Not found in the available sources."` without invoking hallucination.

## Alternatives Considered

| Alternative                                 | Why Rejected                                                                                                                                     |
| :------------------------------------------ | :----------------------------------------------------------------------------------------------------------------------------------------------- |
| **Keyword-Only BM25 Retrieval**             | Fails when clinical queries use synonyms (e.g., `"muscle breakdown"` vs. `"rhabdomyolysis"` or `"low B12"` vs. `"subnormal serum Vitamin B12"`). |
| **Unfiltered Fixed-Size Document Chunking** | Mixes Boxed Warnings with routine adverse reaction tables and loses section-level regulatory provenance required for citations.                  |
| **Hosted Cloud Embedding / LLM APIs**       | Violates offline/zero-paid-key portability (`Section 6.8`) and introduces external rate-limit failures.                                          |

## Consequences & Trade-offs

- **Pros:** Achieved **100% (14/14)** retrieval hit rate, **100% (14/14)** section citation accuracy, and **100% (4/4)** unanswerable refusal rate on the 18-question benchmark (`AC-05`, `AC-12`), with zero API cost.
- **Cons:** Small local 3B instruct models (`qwen2.5:3b`) can occasionally over-refuse multi-chunk contexts, mitigated by a deterministic extractive grounding fallback when top-1 similarity is $\ge 0.45$.
