# ADR-002: Unified PostgreSQL + `pgvector` Storage for Relational and Vector Workloads

- **Status:** Accepted
- **Date:** December 2026
- **Context:** SignalScope (UBI-EC27-02)

## Context

SignalScope requires:

1. ACID-compliant relational storage for 8 core tables (`drugs`, `events`, `drug_event_stats`, `signals`, `signal_assessments`, `approvals`, `users`, `audit_log`) plus `pipeline_dq_runs`.
2. Vector similarity search over 384-dimensional dense embeddings generated from FDA Structured Product Labeling (SPL) sections (`boxed_warning`, `warnings_and_precautions`, `adverse_reactions`).
3. Low memory overhead to run reliably alongside FastAPI, React/Nginx, and Ollama on an 8 GB RAM host (`AC-07`).

## Decision

Use **PostgreSQL 16 with the `pgvector` extension** (`pgvector/pgvector:pg16`) as the single operational datastore for both transactional pharmacovigilance records and SPL label embeddings (`label_chunks.embedding VECTOR(384)`).

## Alternatives Considered

| Alternative                                                | Why Rejected                                                                                                                                                  |
| :--------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Dedicated Vector Database (Qdrant / Milvus / Weaviate)** | Adds a separate container, memory footprint, backup target, and cross-service consistency boundary for a corpus of <1,000 label chunks.                       |
| **Local Embedded Chroma / FAISS Files**                    | Creates local filesystem state shared across containers (`backend` and `pipeline`), complicating concurrent Docker volume locks and SQL-level metadata joins. |
| **Managed Cloud Vector Store (Pinecone)**                  | Introduces external API keys, network dependency, and potential cost-safety violations.                                                                       |

## Consequences & Trade-offs

- **Pros:** Single container, single database connection pool, native SQL `WHERE drug_name = :drug` metadata pre-filtering combined with cosine distance (`<=>`), and transactional consistency during pipeline upserts.
- **Cons:** At multi-million-vector scale, a dedicated vector engine would offer superior horizontal sharding; for tens of thousands of regulatory label chunks, `pgvector` achieves sub-50 ms retrieval latency with zero extra infrastructure.
