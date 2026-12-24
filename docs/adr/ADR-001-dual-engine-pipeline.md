# ADR-001 — Dual-engine data pipeline with a verified local execution path

**Status:** Accepted; local implementation verified, Databricks alternative not verified  
**Reviewed:** 25 December 2026

## Context
The challenge requires Bronze, Silver and Gold, lineage, data-quality checks and an idempotent pipeline. A reviewer should be able to run the project without cloud credentials. The intended upstream sources are openFDA adverse-event reports and structured drug labels; external availability is not guaranteed.

## Decision
Use pandas/delta-rs for the verified local Docker pipeline and retain a separate PySpark/Delta Databricks notebook as an alternative implementation. Keep raw Bronze files and a provenance manifest (`data/bronze/manifest.json`); normalize/deduplicate report–drug–reaction keys into Silver Delta; aggregate report-level contingency counts, PRR, ROR, confidence intervals and outcomes into Gold. Persist Gold statistics, candidate signals, five DQ results and SPL embeddings in PostgreSQL.

The default reviewer mode intentionally generates a reproducible synthetic cohort (seed 42). Forced synthetic ingestion makes no FDA calls; labels are seeded reference fixtures. When attempted live event ingestion fails a batch, fall back to a wholly synthetic event cohort rather than mixing sources. Track label provenance independently. Reuse the same parameters for rerun comparisons, and start a fresh data directory/database for a different cohort.

## Alternatives and trade-offs
| Alternative | Trade-off |
|---|---|
| Databricks only | Managed scale and orchestration, but reviewer credentials/cost and setup dependency. |
| Local pandas only | Simple portable implementation, limited distributed scale; no cloud engine option. |
| Dual engine (chosen) | Accessible demo plus a migration path; parallel implementations require parity work. |

## Consequences and evidence
The final local synthetic pipeline generated 51,040 Bronze records, 50,000 unique reports, 86,947 Silver rows, 1,152 Gold rows, 47 candidates and 27 label chunks across 10 drugs and 8 quarters; five DQ checks passed, 11.04 s elapsed. Same-parameter rerun preserved 1,152 Gold rows with no duplicate keys. Fatal reaction outcome consistency was corrected and verified: zero rows where fatal outcomes exceeded report death flags. Upsert idempotency does not guarantee removal of stale data across different cohorts.

The Databricks notebook is a partial alternative; quarterly/cloud DQ, label processing and PostgreSQL handoff parity were not verified. Live openFDA execution also remains unverified. Do not describe either path as fully deployed or equivalent.

**Related:** `pipelines/local/`, `pipelines/databricks/`, [evaluation report](../evaluation_report.md).
