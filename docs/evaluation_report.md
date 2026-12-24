# SignalScope — Empirical Evaluation & Verification Report

**UBI-EC27-02 | Local Docker Compose verification | 25 December 2026 IST**

## 1. Executive summary and scope

The final local demonstration used a seeded **synthetic** corpus, PostgreSQL 16 with pgvector, FastAPI, React, a local Ollama qwen2.5:3b model and MiniLM-L6-v2 embeddings. The final pipeline, API, frontend, RAG, assessment workflow and regression tests passed the checks described below.

The figures are from recorded terminal and browser demonstrations, not estimates or production measurements. Seeded labels are test fixtures, not independently verified FDA label text. These results do not establish real-world drug risk, causal relationships or clinical usefulness. The full live openFDA and Databricks paths, clean-clone end-to-end deployment, hosted final-commit GitHub Actions results and exhaustive Git history secret audit are not established by these local tests alone.

## 2. Acceptance criteria traceability

| ID | Evidence and result | Status |
|---|---|---|
| AC-01 | Five hand-calculated PRR/ROR pairs passed the automated checks within 0.01; zero-cell guard also passed. | PASS |
| AC-02 | Same-parameter rerun: 1,152 Gold rows before and after, zero duplicate keys. Automated idempotency and DQ test passed. | PASS |
| AC-03 | API filter timing checks passed the under-2-second threshold. Chrome Network showed filter calls of 25–53 ms in the observed demo; selected filters and quarter changes displayed correct results. Full browser paint timing was not separately instrumented. | PASS — API + observed UI |
| AC-04 | Corrected assessment included Gold PRR/ROR, confidence intervals, case counts, two label citations, listedness and a screening recommendation. A pending draft was displayed in the frontend. | PASS |
| AC-05 | Final 18-question benchmark: 14/14 expected citation sections correctly selected and rendered, above 80%. | PASS |
| AC-06 | Analyst decision requests returned 403; physician approved a pending assessment. Earlier isolated DB check: one escalated signal and zero missing valid approvals. Final UI demonstrated escalation and final regression tested duplicate decision/draft rejection. | PASS — tested workflow |
| AC-07 | Updated environment template, pipeline-start dependency, Docker build ignore files and Compose configuration validation passed. Fresh-clone startup with new volumes and measured startup time still to be demonstrated. | PENDING |
| AC-08 | Ruff clean; ESLint clean; npm clean install and production build passed; CI-like tests with Ollama unavailable passed (77.26% combined coverage). CI build preparation updated. Hosted GitHub Actions final-commit result not yet evidenced. | PENDING — hosted verification |
| AC-09 | Final backend coverage 92.53%; 13 tests passed, above required 60%. | PASS |
| AC-10 | Swagger `/docs` viewed; OpenAPI/health automated test passed; endpoints exercised with Swagger and schemas visible. | PASS |
| AC-11 | Unauthenticated request returned 401; wrong-role analyst approval returned 403; automated tests passed. | PASS |
| AC-12 | 18 documented questions, including four unanswerable; final benchmark declined all four, and unrelated frontend question was declined. | PASS |
| AC-13 | Pending assessment showed a five-step inspectable tool trace including statistics, case breakdown, label search and draft steps; persistence verified by workflow test. | PASS |
| AC-14 | `.env` is ignored and not currently tracked. History-wide secret audit has not yet been completed. Demo and CI fixtures are not production secrets. | PENDING |

The remaining deployment/security checks must be independently evidenced before reporting all 14 criteria as passed. The acceptance decisions above are scoped to the local synthetic workflow.

## 3. Data engineering evidence (FR-M01–FR-M03)

Final isolated verification database: `signalscope_final_7034e307`. Pipeline executed on 24 December 2026 UTC (25 December IST). It ran in `synthetic_seeded` mode, with seeded reference labels for every target drug.

| Measure | Final observed value |
|---|---:|
| Target drugs | 10 |
| Quarters | 8 (2024Q1–2025Q4) |
| Bronze raw report records | 51,040 |
| Unique safety reports after deduplication | 50,000 |
| Raw Bronze cohort files reported by transformation | 80 |
| Silver report–drug–reaction rows | 86,947 |
| Gold statistical rows written/upserted | 1,152 |
| Events upserted | 48 |
| Candidate signals | 47 |
| Label chunks indexed | 27 |
| End-to-end pipeline duration | 11.04 s |
| DQ checks passed | 5/5 |

The corrected synthetic generator uses a fixed seed of 42 and 625 primary reports per drug-quarter. The whole seeded cohort is separate from live FAERS records. Provenance and label sources are recorded in the Bronze manifest.

### Data quality checks

| ID | Implemented check | Result |
|---|---|---|
| DQ-01 | Non-null safety report IDs and unique report–drug–event keys in Silver | PASS |
| DQ-02 | Receive date in configured ingestion window | PASS |
| DQ-03 | All Gold contingency cells non-negative; a+b+c+d = reference report count | PASS |
| DQ-04 | At least 10 drugs, eight quarters and 50,000 Silver rows | PASS: 10, 8, 86,947 |
| DQ-05 | Each target drug has at least one ingested clinical label section | PASS |

DQ-05 measures section completeness, not authenticity or correctness of FDA labels. The synthetic outcome consistency verification additionally queried every Gold row and confirmed **zero rows** with a fatal reaction outcome count greater than the report-level death count.

### AC-01: Statistical precision

PRR = [a/(a+b)]/[c/(c+d)] and ROR = (a×d)/(b×c). The following hand-computed test inputs all passed the automated tolerance:

| a | b | c | d | Expected PRR | Expected ROR |
|---:|---:|---:|---:|---:|---:|
| 40 | 160 | 60 | 1,740 | 6.00 | 7.25 |
| 15 | 285 | 30 | 2,670 | 4.50 | 4.6842105263 |
| 80 | 420 | 120 | 4,380 | 6.00 | 6.9523809524 |
| 5 | 95 | 20 | 1,880 | 4.75 | 4.9473684211 |
| 120 | 880 | 200 | 8,800 | 5.40 | 6.00 |

The zero-cell Haldane–Anscombe guard also passed.

### Demonstrated synthetic pair: atorvastatin / Rhabdomyolysis

Cumulative contingency counts: a=760, b=4,240, c=0, d=45,000, N=50,000.

| Metric | Verified cumulative value |
|---|---:|
| PRR | 13,686.5669 |
| PRR 95% CI | 855.3873–218,990.9804 |
| ROR | 16,140.9646 |
| ROR 95% CI | 1,008.4475–258,348.3340 |
| Target pair reports | 760 |
| Serious reports | 760 |
| Hospitalization flag | 334 |
| Report-level death flag | 53 |
| Reaction-level fatal outcome | 8 |
| Reaction-level unknown outcomes | 147 |

The synthetic comparator cell c=0 requires the 0.5 correction and explains the extremely large ratios and very wide confidence intervals. They are not estimates of incidence, risk or causation. The final outcome breakdown sums to 760: fatal 8, not recovered 158, recovered with sequelae 126, recovered 147, recovering 174 and unknown 147.

2024Q1 filter displayed 104 cases, PRR 1,878.33 and ROR 2,254.51 (rounded). The detail page shows cumulative statistics and a separate quarterly trend.

### AC-02: Idempotency

An earlier isolated rerun of the corrected synthetic pipeline preserved 1,152 Gold rows across identical parameters with zero duplicate compound keys. The final regression suite also passed the pipeline idempotency and data quality test. Do not interpret same-cohort idempotency as a guarantee that reusing a database for a different dataset removes all stale rows.

## 4. Retrieval and answer benchmark (FR-M05, AC-05, AC-12)

Evaluation source: `ai/eval/eval_questions.json`. Exact latest machine-readable output: `docs/evaluation_results.json`, generated on the final verification database using the corrected evidence-selection implementation.

| Metric | Final measured value |
|---|---:|
| Total questions | 18 |
| Answerable | 14 |
| Unanswerable | 4 |
| Lexical BM25 top-4 retrieval hit rate | 11/14 = 78.57% |
| Semantic pgvector top-4 retrieval hit rate | 14/14 = 100% |
| Answer section citation accuracy | 14/14 = 100% |
| Unanswerable refusal rate | 4/4 = 100% |
| Evidence-selection errors | 0 |
| Mean query latency, all 18 questions | 607.16 ms |
| First query latency (Q01) | 7,458.97 ms |

Semantic retrieval found the expected section on the three answerable questions missed by BM25 (Q01, Q08 and Q09), a 21.43 percentage-point improvement on this specific benchmark. The evaluator counts an answer citation as correct only when the expected section and drug occur in selected citations, the cited excerpt is present in the answer, and the inline source identifier matches. For unsupported questions, it requires the explicit not-found response with no citations.

An earlier run recorded a malformed evidence-selection JSON response for Q11; that run achieved 13/14 citation accuracy with one verification error. The corrected JSON-mode selector was then rerun successfully; both the later 211.14 ms run and the final saved 607.16 ms run had zero evidence-selection errors and 100% citation/refusal accuracy. These are separate runs; the headline metrics above use the final persisted run. The slower first query is consistent with a possible model warm-up cost; the cause was not separately instrumented.

The benchmark is limited in size and uses seeded label excerpts. It measures expected section recall, citation correctness and explicit refusal, not independent clinical correctness of a complete answer. The first-query latency shows why warm-up and measured response time should be reported separately where possible.

Manual frontend checks: Metformin vitamin B12 question returned a matching seeded warnings-and-precautions excerpt with Set ID and chunk index; an unrelated telephone question was declined without citations.

## 5. Agent and human-in-the-loop governance (FR-M06–FR-M07)

The final draft example for the synthetic atorvastatin / Rhabdomyolysis signal contained the exact Gold counts and ratios above, two retrieved reference citations (`adverse_reactions` and `warnings_and_precautions`), a listedness finding tied to the retrieved text and a screening recommendation. The analyst-facing UI displayed Pending Approval and explicitly prohibited analyst approval/escalation.

The displayed tool trace for that run included:

1. `get_statistics`: 3.95 ms.
2. `get_case_breakdown`: 3.08 ms.
3. `search_label`: 3,575.5 ms.
4. `agent_draft_proposal`: 0 ms recorded for receipt of the untrusted proposal.
5. `save_assessment_draft`: 0.07 ms recorded for the tool action.

The server verifies tool-derived fields and constructs the saved draft independently of unsupported model-generated numbers or claims. The trace times are individual recorded tool times, not an end-to-end agent latency sum.

Verified state transitions and safeguards:

| Operation | Observed evidence |
|---|---|
| Analyst creates a draft | HTTP 201; Pending Approval |
| Analyst attempts approval | HTTP 403 in integration/API test |
| Physician approves | Approved assessment and Escalated signal |
| Repeated finalized decision | HTTP 409 |
| Duplicate pending draft / finalized signal redraft | HTTP 409 in final regression tests |
| Approval linkage | Earlier independent SQL check: 1 escalated signal, 0 without matching valid physician approval |
| Audit record | Physician approval audit entry asserted by integration test |

The final UI showed Escalated and replaced the draft action with View assessments. This demonstrates the synthetic review workflow, not a clinical decision.

## 6. Automated tests and code quality

Final regression run on a fresh independent database: `signalscope_tests_2d018891`.

| Check | Result |
|---|---:|
| Unit and integration tests | 13 passed, 0 failed |
| Backend line coverage | 92.53% (570/616 statements) |
| Required backend coverage | 60% |
| Final regression duration | 25.39 s |
| Warnings | 4 deprecation warnings |
| CI-like run with local Ollama unreachable | 13 passed in 21.65 s |
| Combined coverage (backend/app, pipelines/local, ai) | 77.26% (1,199/1,552 statements) |
| Python Ruff check | All checks passed after seven safe import/newline fixes |
| Frontend ESLint | Passed with zero warnings |
| npm audit at test time | 0 vulnerabilities reported |
| Vite production build | Passed in 6.56 s |

The combined-coverage run exercised the deterministic agent fallback with an unreachable LLM endpoint. The separate successful live-model RAG and assessment demonstrations provide evidence of the normal LLM path. Not every code branch is covered, and the pytest suite is not a substitute for the full RAG benchmark.

The frontend build reported a non-blocking large-chunk warning (JavaScript bundle 707.25 kB minified / 208.30 kB gzip), and npm reported deprecated dependency versions. Python warnings concerned deprecated AnyIO, crypt and DeltaTable PyArrow interfaces. These are known maintenance items; no test or lint failures were observed.

## 7. Business outcomes and limitations

| Workflow | Demonstrated improvement opportunity | Evidence |
|---|---|---|
| Quarterly screening | Reproducible counts and automated PRR/ROR rather than manually recalculating | 1,152 Gold rows, 5/5 DQ, 11.04 s pipeline |
| Label lookup | Traceable section-level excerpt retrieval | 14/14 citation accuracy, 607.16 ms mean query latency on small seeded corpus |
| Triage dossier | Structured evidence and review workflow | Draft, tool trace, physician approval, audit record |
| Governance | Server prevents unauthorized escalation in tested path | 401/403 tests, approval linkage and 409 duplicate guards |

No manual-workflow timing study, clinical validation, patient outcome improvement, production performance benchmark or monetary savings has been measured. Potential operational benefits above are opportunities supported by technical prototype results.

## 8. Before final submission

- Demonstrate a fresh clone using the README, generated local credentials and new Postgres/pipeline volumes; record startup result and elapsed time (AC-07).
- Push the final reviewed commit and obtain a successful GitHub Actions run for the required workflow (AC-08).
- Inspect all Git history for real credentials or token leaks; ensure the ignored environment and unnecessary archives are excluded; remediate and rotate any discovered real secrets (AC-14).
- Retain screenshots of the dashboard, filters, detail/trend, RAG response and refusal, tool trace, analyst/physician workflow and Swagger as supporting evidence.
- Incorporate this report into the required technical runbook and presentation; distinguish test fixtures from verified live FDA sources.

Related files: [README](../README.md), [architecture](architecture.md), [ADRs](adr/), [benchmark JSON](evaluation_results.json), [test questions](../ai/eval/eval_questions.json).
