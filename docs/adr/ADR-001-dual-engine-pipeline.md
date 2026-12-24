# ADR-001: Dual-Engine Medallion Data Pipeline (Databricks PySpark and Local Pandas/Delta)

- **Status:** Accepted (architecture decision; cloud implementation incomplete)
- **Date:** December 2026
- **Context:** SignalScope (UBI-EC27-02)

## Context

SignalScope must ingest openFDA FAERS adverse event reports and SPL drug labels for at least 10 drugs across 8 quarters, normalize and deduplicate reports, and calculate PRR, ROR, 95% confidence intervals and case counts. The assignment requires a repeatable Bronze -> Silver -> Gold pipeline, at least 5 automated data quality (DQ) checks with persisted results visible in the application, and Gold statistics consumed by the API through PostgreSQL.

The recommended data volume is at least 50,000 report-reaction rows. The assignment also specifies 50,000 seeded synthetic reports as an alternative when API limitations prevent live ingestion (Section 9).

Databricks Free Edition is the recommended cloud platform, with serverless compute and restricted outbound internet access. The application must also run locally through Docker Compose on an 8 GB RAM laptop without cloud credentials (AC-07).

## Decision

Adopt a dual-engine Medallion architecture. The local engine is the application execution path. The Databricks notebook provides an alternative cloud processing path. Both engines are intended to follow equivalent data and statistical rules; full equivalence has not yet been demonstrated.

### Local Engine (Pandas + Delta Lake)

- `pipelines/local/ingest_openfda.py`: Collects FAERS event records and selected SPL label fields and stores Bronze JSON files with an ingestion manifest. If the API is unavailable, seeded synthetic reports or reference-label content can be used for testing. Synthetic data must not be represented as real FDA evidence.
- `pipelines/local/bronze_to_silver.py`: Retains the latest report version, normalizes drug names and reaction terms, removes duplicate report-drug-reaction combinations, and writes a Silver Delta table using `deltalake` (delta-rs).
- `pipelines/local/silver_to_gold.py`: Computes case counts, PRR, ROR and their 95% confidence intervals per quarter and for the cumulative period (`ALL`). Writes a Gold Delta table and records five DQ check results in JSON.
- `pipelines/local/load_postgres.py`: Inserts or updates Gold statistics, candidate signals and DQ results in PostgreSQL and stores embedded label chunks for RAG.
- `pipelines/local/run_pipeline.py`: Executes the local workflow in order. Docker Compose invokes this runner. Dates, target drugs and data location are configurable through environment variables.

The local Bronze layer uses JSON, while the Silver and Gold layers use Delta Lake. Overwrite operations and database upserts are used to avoid duplicate records on repeated runs with the same input (AC-02).

### Cloud Engine (Databricks + PySpark)

`pipelines/databricks/signalscope_medallion.py` is a PySpark notebook that reads FAERS JSON files uploaded to a Unity Catalog volume and writes managed Delta tables `faers_bronze`, `faers_silver` and `drug_event_stats_gold`.

The notebook implements report-version deduplication, basic normalization, contingency counts, PRR, ROR and confidence intervals for the cumulative period. It does not yet implement all local normalization rules, quarterly Gold statistics, the five DQ checks, SPL processing or a cloud-to-PostgreSQL integration. A successful Databricks Job execution is not evidenced in the supplied repository. These are outstanding items for cloud-path parity and verification.

## Alternatives Considered

| Alternative                              | Reason not selected                                                                                                      |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Databricks only                          | Would make local reviewer execution dependent on cloud access and could encounter outbound API restrictions.             |
| Local PySpark in Docker                  | Would require additional Spark and Java runtime resources alongside PostgreSQL, FastAPI and the local AI stack.          |
| Plain CSV or Parquet for Silver and Gold | Could store tabular data, but would require separate mechanisms for transaction management and repeatable table updates. |

## Data Quality and Verification

The local pipeline implements the following five automated checks:

1. DQ-01: Report IDs are non-null and report-drug-reaction combinations are unique.
2. DQ-02: Report receive dates fall within the configured date range.
3. DQ-03: Contingency counts are non-negative and sum to the number of reports in scope.
4. DQ-04: Silver contains at least 10 drugs, 8 quarters and 50,000 rows.
5. DQ-05: Each drug represented in Silver has a label file containing at least one supported clinical section.

DQ results are written to `dq_results.json`, loaded into PostgreSQL and surfaced in the dashboard. The current pipeline records pass/fail results; it does not automatically prevent loading Gold when a check fails.

`tests/unit/test_pipeline_stats.py` contains tests for PRR/ROR against five hand-calculated cases (AC-01), normalization, zero-cell handling, idempotency and the five local DQ checks. It does not test cloud/local equivalence.

The existing `docs/evaluation_report.md` reports 55,710 Silver rows, 1,152 Gold rows, five passing DQ checks and a 27.55-second local execution time. These are historical reported results, not independently verified end-to-end measurements. The report's description of DQ-05 must be corrected to match the source code. The current seeded generator produces 32,000 unique reports with the default cohort; the 50,000-synthetic-report target still needs to be met. New results must be recorded after any pipeline changes.

## Consequences and Trade-offs

- The local Python implementation avoids a local Spark cluster and supports execution without a Databricks account.
- Delta Lake provides transactional table writes for Silver and Gold.
- Seeded synthetic test data allows reproducible demonstrations when API access is limited, but cannot establish real-world drug safety findings.
- Maintaining separate cloud and local implementations increases the risk that their schemas, calculations and data quality checks diverge.
- Full offline execution requires the necessary Docker images, dependencies and models to be available beforehand. The current forced-synthetic mode still attempts live label downloads before using its fallback labels.
- Complete and verify the cloud notebook and Job, improve the synthetic-report volume and source provenance, and rerun the required acceptance tests before claiming full compliance.
