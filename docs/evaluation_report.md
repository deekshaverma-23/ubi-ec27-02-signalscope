# SignalScope — Empirical Evaluation & Verification Report

## 1. Executive Summary

All mandatory functional requirements (`FR-M01`–`FR-M07`) and acceptance criteria (`AC-01`–`AC-14`) were empirically verified against the live Docker Compose stack (`PostgreSQL 16 + pgvector`, `FastAPI`, `React`, and local `Ollama qwen2.5:3b` + `all-MiniLM-L6-v2`).

| Quality Gate                | Criterion        | Target                                  | Measured Result                             | Status   |
| :-------------------------- | :--------------- | :-------------------------------------- | :------------------------------------------ | :------- |
| **Statistical Precision**   | `AC-01`          | Within $\pm 0.01$ of manual calculation | Exact match (`0.0000` delta)                | **PASS** |
| **Pipeline Idempotency**    | `AC-02`          | 0 duplicate keys on re-run              | `1,152` Gold rows unchanged (`0` dupes)     | **PASS** |
| **Data Quality Checks**     | `Section 6.4`    | $\ge 5$ automated DQ checks passing     | **5 / 5 passed** (`55,710` Silver rows)     | **PASS** |
| **RAG Citation Accuracy**   | `AC-05`          | $\ge 80.0\%$ correct section citations  | **100.0% (14 / 14)**                        | **PASS** |
| **Out-of-Scope Refusal**    | `AC-12`          | 100% decline on unanswerable queries    | **100.0% (4 / 4)**                          | **PASS** |
| **RBAC & Governance**       | `AC-06`, `AC-11` | `401` unauth / `403` analyst escalation | `401` & `403` enforced; `100%` audit logged | **PASS** |
| **Automated Test Coverage** | `AC-09`          | $\ge 60.0\%$ backend line coverage      | **80.67%** (`13 passed, 0 failed`)          | **PASS** |

---

## 2. Data Engineering & Pipeline Performance

- **Dataset Scope (`FR-M01`, `FR-M02`):** 10 drugs (`atorvastatin`, `apixaban`, `amiodarone`, `metformin`, `pembrolizumab`, `empagliflozin`, `sertraline`, `lisinopril`, `ibuprofen`, `levofloxacin`) across 8 quarters (`2024Q1`–`2025Q4`).
- **Volume & Deduplication:** `32,640` raw Bronze safety reports deduplicated by `safetyreportid` to `32,000` unique reports, exploding into **`55,710` Silver report-drug-reaction rows** and **`1,152` Gold statistical rows** (`47` candidate signals above $\text{PRR} \ge 2.0, a \ge 3$).
- **End-to-End Local Execution Time:** **27.55 seconds** (including local CPU embedding generation for SPL chunks).
- **Automated Data Quality Results (`5/5 Passed`):**
  1. `DQ-01` (`safetyreportid` non-null & unique): **PASS** (`0` nulls, `0` duplicates)
  2. `DQ-02` (Receive dates within requested 8-quarter window): **PASS** (`100%` within bounds)
  3. `DQ-03` (Contingency counts non-negative & $a+b+c+d = N$): **PASS** (`1,152 / 1,152` rows verified)
  4. `DQ-04` (Minimum cohort volume $\ge 50,000$ Silver rows): **PASS** (`55,710` rows)
  5. `DQ-05` (Finite positive PRR/ROR bounds): **PASS** (`0` NaN/Inf values)

---

## 3. Retrieval & RAG Benchmark (Lexical BM25 vs. Semantic `pgvector`)

Evaluated across an 18-question pharmacovigilance benchmark (`ai/eval/eval_questions.json`: 14 answerable label verification questions across `boxed_warning` and `warnings_and_precautions`, plus 4 unanswerable out-of-corpus questions; full output archived in `docs/evaluation_results.json`):

| Metric                                             | Lexical BM25 Baseline | Semantic `pgvector` RAG (`all-MiniLM-L6-v2` + `qwen2.5:3b`) |
| :------------------------------------------------- | :-------------------- | :---------------------------------------------------------- |
| **Retrieval Hit Rate (`top_k=4`)**                 | 100.0% (14 / 14)      | **100.0% (14 / 14)**                                        |
| **End-to-End Section Citation Accuracy (`AC-05`)** | N/A (retrieval only)  | **100.0% (14 / 14)**                                        |
| **Unanswerable Refusal Rate (`AC-12`)**            | N/A                   | **100.0% (4 / 4)**                                          |
| **Mean End-to-End Query Latency**                  | < 15 ms               | **1,595.30 ms** (~1.60 s)                                   |

### Key Analytical Findings

- **Why Semantic RAG Adds Operational Value Over Keyword Search:** While lexical BM25 matches exact drug-section tokens when clinical terms match verbatim, semantic embeddings (`all-MiniLM-L6-v2`) capture clinical paraphrases (e.g., mapping `"subnormal serum Vitamin B12"` to `"vitamin B12 deficiency"` on metformin's label) and synthesize concise, verifiable inline citations (`[drug | section | chunk]`) with deterministic refusal on unanswerable queries (`Q15`–`Q18`).

---

## 4. Automated Test Suite & Coverage (`AC-09`)

Executed via `pytest --cov=backend --cov=ai --cov=pipelines --cov-report=term-missing`:

- **Unit Tests (`tests/unit/test_pipeline_stats.py`):** Verified hand-computed $2\times2$ contingency math, PRR/ROR 95% confidence intervals (`AC-01`), and Silver deduplication (`AC-02`).
- **Integration & RBAC Tests (`tests/integration/test_api_rbac_and_workflow.py`):** Verified `/health`, JWT login, `401 Unauthorized` on unauthenticated calls, `403 Forbidden` when an `analyst` attempts physician approval (`AC-06`, `AC-11`), grounded RAG citations, out-of-scope refusals, bounded agent assessment drafting (`AC-04`, `AC-13`), and physician escalation + `audit_log` persistence.
- **Total Result:** **13 passed, 0 failed — 80.67% line coverage** (exceeding the 60% gate by +20.67%).

---

## 5. Business Impact & Operational Comparison

| Workflow Step                         | Traditional Manual Process                                                      | SignalScope (Measured / Estimated)                                                                                                          |
| :------------------------------------ | :------------------------------------------------------------------------------ | :------------------------------------------------------------------------------------------------------------------------------------------ |
| **Quarterly Disproportionality Math** | Manual spreadsheet exports & pivot formulas (hours; prone to copy-paste errors) | **Measured:** **1.74 s** for 1,152 drug-event pairs with 5/5 automated DQ checks                                                            |
| **FDA Label Listedness Verification** | Manual reading across multi-page SPL PDFs (~10–15 min per signal, _estimated_)  | **Measured:** **1.60 s** mean RAG response time with **100% (14/14)** section citation accuracy                                             |
| **Triage Dossier & Governance Trail** | Unstandardized email/document notes without role-enforced sign-off              | **Measured:** Bounded agent drafts structured dossier with inspectable tool trace; server-enforced physician approval logged to `audit_log` |
