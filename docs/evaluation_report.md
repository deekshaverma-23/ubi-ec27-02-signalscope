# SignalScope — Empirical Evaluation & Verification Report

**UBI-EC27-02 | Local Docker Compose and Databricks synthetic verification | 25 December 2026 IST**

## 1. Executive summary and scope

The final local demonstration used a seeded **synthetic** corpus, PostgreSQL 16 with pgvector, FastAPI, React, a local Ollama qwen2.5:3b model and MiniLM-L6-v2 embeddings. The final pipeline, API, frontend, RAG, assessment workflow and regression tests passed the checks described below.

The figures are from recorded terminal and browser demonstrations, not estimates or production measurements. Seeded labels are test fixtures, not independently verified FDA label text. These results do not establish real-world drug risk, causal relationships or clinical usefulness. The clean-clone startup, hosted CI and secret-scan evidence have since been recorded for the tested code commit `147f0fe`. Live openFDA execution remains unverified; the independent Databricks medallion notebook and Serverless Job have now passed synthetic verification. Secret scanning is not exhaustive proof of absence.

## 2. Acceptance criteria traceability

| ID | Evidence and result | Status |
|---|---|---|
| AC-01 | Five hand-calculated PRR/ROR pairs passed the automated checks within 0.01; zero-cell guard also passed. | PASS |
| AC-02 | Same-parameter local rerun: 1,152 Gold rows before and after, zero duplicate keys; automated test passed. Databricks Job also returned identical prior run = True. | PASS |
| AC-03 | API filter timing checks passed the under-2-second threshold. Chrome Network showed filter calls of 25–53 ms in the observed demo; selected filters and quarter changes displayed correct results. Full browser paint timing was not separately instrumented. | PASS — API + observed UI |
| AC-04 | Corrected assessment included Gold PRR/ROR, confidence intervals, case counts, two label citations, listedness and a screening recommendation. A pending draft was displayed in the frontend. | PASS |
| AC-05 | Final 18-question benchmark: 14/14 expected citation sections correctly selected and rendered, above 80%. | PASS |
| AC-06 | Analyst decision requests returned 403; physician approved a pending assessment. Earlier isolated DB check: one escalated signal and zero missing valid approvals. Final UI demonstrated escalation and final regression tested duplicate decision/draft rejection. | PASS — tested workflow |
| AC-07 | Independent clean clone, generated local credentials, fresh volumes, remapped ports, healthy backend/Postgres and successful pipeline; login and 47 candidates observed. Elapsed 73.42 s using cached dependency/image layers; hardware RAM not independently recorded. | PASS — observed environment; 8 GB not independently verified |
| AC-08 | [GitHub Actions run #10](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/actions/runs/51678451197) passed on push to main, tested code commit `147f0fe`; backend/pipeline test, frontend lint/build and Docker build all green (5m 17s). Workflow history includes pull-request runs. | PASS — tested code commit |
| AC-09 | Final backend coverage 92.53%; 13 tests passed, above required 60%. | PASS |
| AC-10 | Swagger `/docs` viewed; OpenAPI/health automated test passed; endpoints exercised with Swagger and schemas visible. | PASS |
| AC-11 | Unauthenticated request returned 401; wrong-role analyst approval returned 403; automated tests passed. | PASS |
| AC-12 | 18 documented questions, including four unanswerable; final benchmark declined all four, and unrelated frontend question was declined. | PASS |
| AC-13 | Pending assessment showed a five-step inspectable tool trace including statistics, case breakdown, label search and draft steps; persistence verified by workflow test. | PASS |
| AC-14 | `.env` ignored, untracked and absent from the recorded Git path history. Gitleaks scanned all refs (six prior commits) and the staged pre-commit diff: zero detected leaks in both. Demo and CI fixtures are not production secrets. | PASS — scanner evidence, not absolute proof |

All 14 criteria now have recorded supporting evidence for the synthetic prototype, with the AC-03 browser-paint, AC-07 hardware/cache, AC-08 tested-commit and AC-14 scanner qualifications shown above. This does not assert clinical validity or unconditional compliance in every environment.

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

### Databricks Free Edition verification

On 25 December 2026 IST, the same reproducibly generated synthetic cohort was exported with its manifest and ten seeded label files to a Unity Catalog managed volume. The PySpark notebook wrote managed Bronze, Silver, Gold, label-chunk, DQ and summary Delta tables. After the notebook passed, the on-demand **SignalScope Medallion Pipeline** Job (task `medallion_pipeline`, Serverless) completed successfully in **2m 12s**, with its final verification cell reporting `SIGNALSCOPE DATABRICKS VERIFICATION PASSED`.

| Check | Observed result |
|---|---|
| Bronze raw records / unique reports | 51,040 / 50,000 |
| Silver rows / Gold rows | 86,947 / 1,152 |
| Candidate signals / label chunks | 47 / 27 |
| Data-quality checks | 5/5 (asserted by successful final cell) |
| Duplicate Gold keys / inconsistent fatal outcomes | 0 / 0 |
| Native Gold exact hash match | False |
| Metric differences / maximum absolute difference | 1 / 0.0001 (floating-point display approximately 9.999999999998899e-05) |
| Full Gold parity within 0.01 | True |
| Normalized Gold reference SHA-256 match | True |
| Identical prior run | True |
| Job result | Succeeded, 2m 12s |

One native Spark PRR value rounded to 0.8212 instead of the local Python value 0.8213. The verification retains native Spark values in the output tables. It checks numerical differences before normalizing the six metrics to independently calculated Python values; the full normalized digest matches the local reference SHA-256 `81dffe3017f0168b9290984c0a54315c6d961f76ca17ac8c535174ba70c1243a`. Counts, keys, flags and outcomes are included in the digest. Same-cohort rerun identity compares the original Spark digest and row counts, not the normalized hash.

This is direct cloud execution and parity evidence for the fixed synthetic cohort, not a live FDA ingestion test. Cloud embedding generation and cloud-to-PostgreSQL delivery are not implemented. The local Docker serving path remains independent. Job duration includes cloud orchestration overhead and is not directly comparable to the 11.04 s local pipeline-only measurement. Evidence: Databricks Job output and verification logs reviewed in the demonstration; the reproducible summary is in `workspace.default.signalscope_run_summary`. See [Databricks instructions](../pipelines/databricks/README.md).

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

## 8. Final deployment, CI and security verification

### AC-07 — Clean-clone reproducibility
- Independent clone of commit `147f0fe` in a separate local directory, with newly generated local credentials and fresh PostgreSQL/pipeline named volumes.
- Temporary Compose override avoided conflicts with the running baseline: web 5174, API 8002, PostgreSQL 5433 and matching CORS configuration. No application source change was needed.
- Full stack startup measured **73.42 seconds** (well below 30 minutes in the observed environment). Cached image/dependency/model layers were available; this is not a cold-download benchmark. Build portion took about 23 seconds. Laptop RAM was not independently recorded.
- PostgreSQL and API healthy; one-shot pipeline exited with code 0; web reachable. Analyst login displayed synthetic disclosure, 5/5 data quality checks and 47 candidate signals.

### AC-08 — Hosted continuous integration
- Tested code commit: [147f0fe](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/commit/147f0fe), pushed to `main`.
- [SignalScope CI #10](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/actions/runs/51678451197): **Success**, 5m 17s total.
- Backend and pipeline test: success (2m 24s); frontend lint and build: success (15s); Docker build check: success (2m 31s). Jobs ran in parallel where permitted.
- Three non-blocking annotations concern deprecated Node.js 20 action runtimes. No job failures. Older failed runs are historical, not failures of this tested commit. This report was updated after that run; confirm green CI on the subsequent documentation commit.

### AC-14 — Recorded secret checks
- `git check-ignore .env` returned .env; `git ls-files -- .env` and `git log --all --format="%h" -- .env` returned no entries.
- Gitleaks history scan with `--log-opts="--all"`: six commits, 467,376 bytes, 6.31 seconds, no leaks found. Separate pre-commit staged scan: 71,840 bytes, 1.73 seconds, no leaks found. The final tested commit was created from that scanned staged diff.
- Known demo accounts, environment placeholders and CI test values are fixtures. Never use them in production. Secret detectors cannot guarantee absolute absence of every credential. Re-scan newly staged documentation before committing.

## 9. Submission handoff

- Keep local application code at the verified baseline; publish the verified Databricks notebook, its instructions and updated documentation. Retain selected safe application screenshots. Do not stage `.env`, generated data/volumes, dependency directories, or the unrelated untracked `.github.zip`.
- Ensure the final documentation commit is pushed, its CI is green, and assigned reviewers can access the repository.
- Submit the PowerPoint and Word runbook; distinguish synthetic evidence from real FDA findings in both.
- Keep roadmap items (live mode, cloud embeddings/PostgreSQL integration, production security and independent clinical evaluation) explicitly unverified.

Related files: [README](../README.md), [architecture](architecture.md), [ADRs](adr/), [benchmark JSON](evaluation_results.json), [test questions](../ai/eval/eval_questions.json).
