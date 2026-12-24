# ADR-001 — Dual-engine medallion pipeline

**Status:** Accepted; local and Databricks synthetic implementations verified  
**Reviewed:** 25 December 2026

## Context
The challenge requires Bronze, Silver and Gold, lineage, data-quality checks and an idempotent pipeline. A reviewer should be able to run the project without cloud credentials. The intended upstream sources are openFDA adverse-event reports and structured drug labels; external availability is not guaranteed.

## Decision
Use pandas/delta-rs for the verified local Docker pipeline and execute a separate PySpark/Delta Databricks notebook and Job as an alternative. Keep raw Bronze files and a provenance manifest (`data/bronze/manifest.json`); normalize/deduplicate report–drug–reaction keys into Silver Delta; aggregate report-level contingency counts, PRR, ROR, confidence intervals and outcomes into Gold. Persist Gold statistics, candidate signals, five DQ results and SPL embeddings in PostgreSQL.

The default reviewer mode intentionally generates a reproducible synthetic cohort (seed 42). Forced synthetic ingestion makes no FDA calls; labels are seeded reference fixtures. When attempted live event ingestion fails a batch, fall back to a wholly synthetic event cohort rather than mixing sources. Track label provenance independently. Reuse the same parameters for rerun comparisons, and start a fresh data directory/database for a different cohort.

## Alternatives and trade-offs
| Alternative | Trade-off |
|---|---|
| Databricks only | Managed scale and orchestration, but reviewer credentials/cost and setup dependency. |
| Local pandas only | Simple portable implementation, limited distributed scale; no cloud engine option. |
| Dual engine (chosen) | Accessible demo plus verified managed Delta processing; parallel implementations require explicit numerical parity checks. |

## Consequences and evidence
The final local synthetic pipeline generated 51,040 Bronze records, 50,000 unique reports, 86,947 Silver rows, 1,152 Gold rows, 47 candidates and 27 label chunks across 10 drugs and 8 quarters; five DQ checks passed, 11.04 s elapsed. Same-parameter rerun preserved 1,152 Gold rows with no duplicate keys. Fatal reaction outcome consistency was corrected and verified: zero rows where fatal outcomes exceeded report death flags. Upsert idempotency does not guarantee removal of stale data across different cohorts.

On 25 December 2026 IST, the Databricks notebook and manually triggered Serverless Job completed on the same exported seeded cohort. The Job succeeded in 2m 12s with the same Bronze, Silver, Gold, candidate and label-chunk counts; all five DQ checks passed, no duplicate Gold keys or inconsistent fatal outcomes, and the prior-run Spark digest and counts matched. Comparing every Gold metric with the local deterministic reference found one PRR rounding difference (0.8212 vs 0.8213). The native digest is not an exact match; after tolerance checking (maximum absolute deviation 0.0001, limit 0.01) the normalized full Gold digest matched exactly.

The cloud path produces managed Delta and section chunks, not cloud embeddings or a PostgreSQL handoff. PostgreSQL and RAG serving remain the verified local path. Live openFDA ingestion and production clinical validation remain unverified. The two engines agree for the tested synthetic cohort within the declared tolerance; this does not establish equality for every dataset.

**Related:** `pipelines/local/`, `pipelines/databricks/`, [evaluation report](../evaluation_report.md).
