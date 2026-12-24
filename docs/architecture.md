# SignalScope — Architecture

**Verified baseline:** tested code commit `147f0fe`; local synthetic mode, 25 December 2026 IST; separate Databricks synthetic Job verification on the same date. See [evaluation report](evaluation_report.md) for actual results and limitations.

## High-level design

```mermaid
flowchart LR
  Src["Source: openFDA intended or seeded synthetic fixtures"] --> B["Bronze raw files + manifest"]
  B --> S["Silver Delta: normalized report–drug–reaction rows"]
  S --> G["Gold: contingency counts, PRR/ROR, CI, DQ"]
  G --> DB[("PostgreSQL + pgvector")]
  B --> Labels["Selected label sections, chunk + MiniLM"]
  Labels --> DB
  User["Analyst / physician"] --> React["React / Vite UI"]
  React --> API["FastAPI / JWT / RBAC"]
  API --> DB
  API --> RAG["Section-aware retrieval"]
  RAG --> DB
  RAG --> Ollama["Local Ollama model"]
  API --> Agent["Bounded LangGraph agent"]
  Agent --> RAG
  Agent --> DB
  API --> Gate["Physician decision transaction"]
  Gate --> DB
```

The local pandas/delta-rs pipeline is the verified serving path. The PySpark/Databricks notebook and Job are separately verified on the same synthetic cohort. The cloud engine writes managed Delta tables and compares Gold to the local reference; it does not feed PostgreSQL or generate embeddings. In synthetic mode, the labels and reports are test fixtures. The banner reflects configuration; inspect the provenance manifest.

## Databricks medallion alternative

```mermaid
flowchart LR
  Export["Local seeded export + manifest"] --> Volume["Unity Catalog managed volume"]
  Volume --> Bronze["Managed Bronze Delta"]
  Bronze --> Silver["Managed Silver Delta"]
  Silver --> Gold["Managed Gold Delta"]
  Bronze --> Chunks["Seeded section chunks"]
  Gold --> Verify["Five DQ checks, reference comparison, same-cohort rerun"]
  Chunks --> Verify
  Verify --> Summary["Managed Delta run summary"]
```

Run the workspace notebook directly or through the on-demand SignalScope Medallion Pipeline Job on Serverless compute. The successful Job (2m 12s) matched the reference within 0.01; one PRR rounding difference of 0.0001 prevents native exact hash parity. The normalized digest matches exactly, and the actual Spark output digest and row counts matched the prior run. See [reproduction instructions](../pipelines/databricks/README.md).

## Low-level design: one assessment

```mermaid
sequenceDiagram
  participant A as Analyst UI
  participant F as FastAPI
  participant L as LangGraph + tools
  participant D as PostgreSQL
  participant P as Physician UI
  A->>F: POST /assessments/{signal_id}/draft
  F->>D: Lock and check signal state
  F->>L: Gather evidence for selected signal
  L->>D: Gold stats, case counts, label retrieval
  L-->>F: Validated draft and tool trace
  F->>D: Save Pending Approval
  F-->>A: 201 pending
  P->>F: POST /assessments/{assessment_id}/decision
  F->>F: Require physician role
  F->>D: Lock, validate, persist approval/status/audit
  F-->>P: Updated assessment
```

The model never computes authoritative statistics or performs approval. Missing or invalid evidence is handled explicitly. The decision transaction prevents repeated decisions; nonphysicians receive 403 and unauthenticated requests 401.

## Relational model (selected foreign keys)

```mermaid
erDiagram
  DRUGS ||--o{ DRUG_EVENT_STATS : generic_name
  EVENTS ||--o{ DRUG_EVENT_STATS : meddra_pt
  DRUGS ||--o{ SIGNALS : generic_name
  EVENTS ||--o{ SIGNALS : meddra_pt
  SIGNALS ||--o{ SIGNAL_ASSESSMENTS : signal_id
  SIGNALS ||--o{ SIGNAL_COMMENTS : signal_id
  SIGNAL_ASSESSMENTS ||--o| APPROVALS : assessment_id
  SIGNALS ||--o{ APPROVALS : signal_id
  USERS ||--o{ APPROVALS : physician_username
```

`label_chunks` holds drug name, Set ID, section, chunk and vector (logical drug link; no declared FK). `audit_log` records actor and entity by value. `pipeline_dq_results` stores latest check results; these are not FK-linked to each ingestion.

## Component map

| Component | Interface / responsibility |
|---|---|
| React | Signal overview, pair details, notes, label chat, role-aware assessments |
| FastAPI | `/auth/login`, `/auth/me`, `/signals`, `/stats/{drug}/{event}`, `/chat`, `/assessments`, `/dq-results`, `/audit-log`, `/health`, `/docs` |
| Data pipeline | `pipelines/local/run_pipeline.py`; synthetic or attempted live mode, deterministic Gold |
| Databricks alternative | `pipelines/databricks/signalscope_medallion.py`; Unity Catalog volume, PySpark, managed Delta, Job and verification summary |
| RAG | MiniLM embeddings, drug/section-filtered retrieval, validated JSON evidence selection and deterministic excerpts |
| Agent | Pinned inputs, bounded tool orchestration, deterministic evidence/rationale and pending draft |
| Database | SQLAlchemy, natural-key upserts, constraints, row locks; pgvector for retrieval |

## Deployment
Compose starts PostgreSQL, then the one-shot pipeline, then the backend and frontend. Local Ollama is reached via the configured host URL. Use independent storage for different cohorts. The Databricks Job is independent of Compose. No clinical deployment, production SLA, live ingestion, exact native floating-point equality or cloud-to-PostgreSQL delivery is claimed.

**Related:** [README](../README.md), [ADRs](adr/), [evaluation report](evaluation_report.md).
