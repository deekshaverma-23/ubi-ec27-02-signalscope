# ADR-002 — PostgreSQL with pgvector for application serving and retrieval

## Context

SignalScope needs structured statistics, relationships, constraints, role-aware review transactions and a small searchable corpus of label excerpts.

## Decision

Use PostgreSQL 16 with pgvector, SQLAlchemy ORM and the vector extension initialized by Docker. Store users, drugs, events, `drug_event_stats`, signals, `signal_assessments`, approvals, `audit_log`, `signal_comments`, `pipeline_dq_results` and `label_chunks` in one serving database. The Gold natural key is drug, event and quarter; the signal natural key is drug and event. Labels store the source Set ID, section, chunk index, text and 384-dimensional MiniLM embedding. Retrieval uses drug-filtered cosine similarity, with section-aware scoring. Use constraints and transaction-level row locks for approval consistency.

## Alternatives and trade-offs

| Alternative                           | Trade-off                                                                                                      |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Separate relational and vector stores | Independent scale, but consistency and operational complexity.                                                 |
| File-based local vector index         | Lightweight, but not scalable.                                                                                 |
| PostgreSQL + pgvector (chosen)        | Single database and simpler local operation; vector searches at large scale require index and workload tuning. |

## Consequences and evidence

The verified synthetic load produced 1,152 Gold rows, 47 signals and 27 chunks. On the small benchmark corpus, semantic retrieval found the expected evidence for 14/14 answerable questions; mean end-to-end RAG latency was 607.16 ms, including first-query warm-up.

**Related:** `backend/app/db/models.py`, `infra/postgres/init.sql`, `ai/rag/retriever.py`, [evaluation report](../evaluation_report.md).
