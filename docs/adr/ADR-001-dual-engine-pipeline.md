# ADR-001: Dual-Engine Medallion Data Pipeline (Databricks PySpark + Local Pandas/Delta Fallback)

- **Status:** Accepted
- **Date:** December 2026
- **Context:** SignalScope (UBI-EC27-02)

## Context

SignalScope must ingest openFDA FAERS adverse event reports and SPL drug labels across 10 drugs and 8+ quarters ($\ge 50,000$ Silver report-reaction rows), execute idempotent Bronze $\rightarrow$ Silver $\rightarrow$ Gold transformations, enforce 5 automated data quality (DQ) checks, and load Gold outputs into PostgreSQL.

Two operational constraints govern execution:

1. **Databricks Free Edition** is the recommended cloud data platform, where serverless PySpark/Delta notebooks run under quota limits (single 2X-Small warehouse, restricted outbound internet access to public APIs).
2. **Local Docker Compose execution** is mandatory (`AC-07`) so reviewers can start and run the entire stack offline or on an 8 GB RAM laptop without cloud credentials.

## Decision

Implement a **dual-engine Medallion architecture** sharing identical schema contracts, normalization rules, disproportionality formulas, and DQ assertions:

- **Cloud Engine (`pipelines/databricks/signalscope_medallion.py`):** PySpark & Spark SQL notebook reading raw Bronze JSON from a Unity Catalog volume and writing Delta tables (`bronze`, `silver`, `gold`).
- **Local Fallback Engine (`pipelines/local/`):** Python pipeline (`ingest_openfda.py`, `bronze_to_silver.py`, `silver_to_gold.py`, `load_postgres.py`) using `pandas` and `deltalake` (`delta-rs`) to write local Delta Lake tables without requiring a JVM or Spark cluster, backed by a deterministic seeded fallback generator when `api.fda.gov` rate-limits or times out.

## Alternatives Considered

| Alternative                         | Why Rejected                                                                                                                                                                   |
| :---------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Databricks Notebooks Only**       | Fails local reviewer verification (`AC-07`) when reviewers do not attach a cloud workspace, and fails ingestion when Free Edition blocks outbound HTTP calls to `api.fda.gov`. |
| **Local PySpark in Docker**         | Installing OpenJDK + Spark inside a container adds ~1.5 GB to image size and pushes memory consumption past the 8 GB laptop budget alongside PostgreSQL, Ollama, and FastAPI.  |
| **Plain CSV/Parquet Without Delta** | Lacks ACID overwrite/partition semantics and schema enforcement required for repeatable, idempotent re-runs (`AC-02`).                                                         |

## Consequences & Trade-offs

- **Pros:** Runs cleanly inside a lightweight Python 3.11 container in ~27.5 seconds while preserving true Delta Lake storage format parity with Databricks Free Edition.
- **Cons:** Transformation logic is maintained across two files (`signalscope_medallion.py` and `bronze_to_silver.py`/`silver_to_gold.py`), mitigated by sharing exact column names, contingency formulas, and unit tests (`tests/unit/test_pipeline_stats.py`).
