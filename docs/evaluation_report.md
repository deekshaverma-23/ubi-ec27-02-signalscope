# SignalScope — Evaluation & Verification Report

**UBI-EC27-02 | Local Docker Compose and Databricks synthetic verification | 25 December 2026 IST**

## 1. Executive summary and scope

SignalScope is designed to help drug safety analysts find possible drug-related safety signals, review the available evidence and prepare assessments for a physician to review.

The application uses PostgreSQL 16 with pgvector for data storage and search, FastAPI for backend services, React for the user interface, Ollama (QIn2.5:3b) for the local AI model, and MiniLM-L6-v2 for converting text into searchable numerical representations (embeddings).

The data pipeline, dashboard, retrieval-augmented generation (RAG), assessment workflow and automated tests passed the checks described in this report. I also successfully ran the same synthetic data pipeline on Databricks.

The results show that the prototype works for the tested dataset; they do not establish clinical risk or prove that a drug causes a reaction.

## 2. Acceptance criteria traceability

The table below connects the company's acceptance criteria (AC) to the tests I performed and the results I observed.

| ID    | What I checked and what I found                                                                                                                                                                                                                                                                         | Status                                                     |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| AC-01 | I compared five manually calculated PRR and ROR examples with the application's results. The differences Ire within 0.01. The check for zero values also passed.                                                                                                                                        | PASS                                                       |
| AC-02 | Running the local pipeline again with the same input kept all 1,152 Gold rows and produced no duplicate keys. The Databricks rerun also produced identical results.                                                                                                                                     | PASS                                                       |
| AC-03 | Dashboard filter API calls took 25–53 ms in Chrome, meeting the under-2-second target for the measured calls. Filters and quarter changes worked correctly.                                                                                                                                             | PASS — API and observed interface                          |
| AC-04 | The AI assessment displayed PRR, ROR, confidence intervals, case counts, two label references, whether the reaction appeared in the retrieved text, and a screening recommendation. The draft was shown as Pending Approval.                                                                            | PASS                                                       |
| AC-05 | All 14 ansIrable questions in the 18-question evaluation had the correct label-section citations, exceeding the 80% target.                                                                                                                                                                             | PASS                                                       |
| AC-06 | An analyst's approval request was blocked (HTTP 403), while a physician successfully approved a pending assessment. An earlier database check found one escalated signal and none without valid approval. Tests also prevented repeated decisions and duplicate drafts.                                 | PASS — tested workflow                                     |
| AC-07 | I cloned the repository into a new directory, used fresh database and pipeline storage, and started the application in 73.42 seconds with cached dependencies. Login worked and 47 candidates Ire displayed.                                                                                            | PASS — tested environment; 8 GB not independently verified |
| AC-08 | [GitHub Actions run #10](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/actions/runs/51678451197) successfully completed the backend and pipeline tests, frontend lint/build and Docker build checks in 5m 17s for commit `147f0fe`. Pull-request runs also appear in the workflow history. | PASS — tested code commit                                  |
| AC-09 | All 13 automated tests passed. Backend line coverage reached 92.53%, above the required 60%.                                                                                                                                                                                                            | PASS                                                       |
| AC-10 | Swagger API documentation at `/docs` displayed the endpoints and their input/output formats. The API documentation and health checks also passed automated tests.                                                                                                                                       | PASS                                                       |
| AC-11 | Requests without login credentials returned HTTP 401, and approval requests from the wrong role returned HTTP 403. Automated tests passed.                                                                                                                                                              | PASS                                                       |
| AC-12 | The 18-question evaluation contained four questions not supported by the available information. The system correctly declined all four. An unrelated question in the interface was also declined.                                                                                                       | PASS                                                       |
| AC-13 | The interface displayed five recorded steps of the AI agent's assessment, including statistics, case breakdown, label search and draft operations. A workflow test confirmed that the record was saved.                                                                                                 | PASS                                                       |
| AC-14 | The private `.env` file was excluded from Git. Gitleaks detected no leaks in the six scanned commits or the staged changes. Demo accounts and test values are not production credentials.                                                                                                               | PASS — scan results, not absolute proof                    |

All 14 criteria have supporting evidence for the tested synthetic prototype. Some checks cover a specific environment or measurement, as noted in the table. These results do not imply that the application has been clinically validated or tested in every possible environment.

## 3. Data engineering evidence (FR-M01–FR-M03)

### Pipeline results

The final pipeline test ran on 25 December 2026 IST (24 December UTC) in a separate verification database, `signalscope_final_7034e307`. Using `synthetic_seeded` mode, the pipeline processed test reports and sample reference labels for all ten drugs.

| What I measured            |      Final result | What it means                                                                         |
| -------------------------- | ----------------: | ------------------------------------------------------------------------------------- |
| Target drugs               |                10 | Ten drugs Ire included in the test.                                                   |
| Quarters                   | 8 (2024Q1–2025Q4) | The dataset covers two years.                                                         |
| Bronze raw records         |            51,040 | Number of input report records, including duplicates.                                 |
| Unique safety reports      |            50,000 | Number of reports remaining after removing duplicates.                                |
| Bronze input files         |                80 | The transformation processed 10 drugs across 8 quarters.                              |
| Silver rows                |            86,947 | Cleaned report–drug–reaction combinations. One report can contain multiple reactions. |
| Gold statistical rows      |             1,152 | Calculated summary records inserted or updated for analysis.                          |
| Events inserted or updated |                48 | Distinct adverse-event terms available for analysis.                                  |
| Candidate signals          |                47 | Drug–event pairs identified for further review.                                       |
| Label chunks indexed       |                27 | Small sections of label text made searchable by RAG.                                  |
| Pipeline execution time    |           11.04 s | Time taken for the measured end-to-end local pipeline run.                            |
| Data quality checks        |               5/5 | All five checks passed.                                                               |

The data generator uses the fixed seed 42 and creates 625 primary reports for each drug in each quarter (10 × 8 × 625 = 50,000). A Bronze manifest records where the data and label files came from.

### Data quality checks

I carried out five checks to make sure the processed data was complete and consistent enough for the tested pipeline.

| ID    | What I checked                                                                      | Result                                   |
| ----- | ----------------------------------------------------------------------------------- | ---------------------------------------- |
| DQ-01 | No missing safety report IDs or duplicate report–drug–event combinations in Silver. | PASS                                     |
| DQ-02 | Report dates fall within the selected time period.                                  | PASS                                     |
| DQ-03 | Gold counts are not negative, and a+b+c+d equals the total reports in scope.        | PASS                                     |
| DQ-04 | The dataset meets the minimum volume: 10 drugs, 8 quarters and 50,000 Silver rows.  | PASS — 10 drugs, 8 quarters, 86,947 rows |
| DQ-05 | Every selected drug has at least one label section available.                       | PASS                                     |

**What this suggests:** The pipeline can consistently prepare data for statistical calculations and dashboard use.

### AC-01: Statistical precision

PRR (Proportional Reporting Ratio) and ROR (Reporting Odds Ratio) help identify drug–reaction pairs reported disproportionately often. They do not measure the probability of a patient experiencing a reaction.

The calculations use four counts: a = target drug with target event, b = target drug with other events (without the target event), c = other drugs with target event, and d = other drugs without the target event.

- PRR = [a/(a+b)] / [c/(c+d)]
- ROR = (a×d) / (b×c)

The application matched the following five manually calculated examples within the alloId difference of 0.01.

|   a |   b |   c |     d | Expected PRR | Expected ROR |
| --: | --: | --: | ----: | -----------: | -----------: |
|  40 | 160 |  60 | 1,740 |         6.00 |         7.25 |
|  15 | 285 |  30 | 2,670 |         4.50 | 4.6842105263 |
|  80 | 420 | 120 | 4,380 |         6.00 | 6.9523809524 |
|   5 |  95 |  20 | 1,880 |         4.75 | 4.9473684211 |
| 120 | 880 | 200 | 8,800 |         5.40 |         6.00 |

### Demonstrated synthetic pair: atorvastatin / Rhabdomyolysis

I inspected the following drug–reaction pair from the synthetic dataset. Its cumulative counts Ire a=760, b=4,240, c=0, d=45,000, with a total of 50,000 reports.

| Metric                          | Verified cumulative value |
| ------------------------------- | ------------------------: |
| PRR                             |               13,686.5669 |
| PRR 95% confidence interval     |     855.3873–218,990.9804 |
| ROR                             |               16,140.9646 |
| ROR 95% confidence interval     |   1,008.4475–258,348.3340 |
| Target pair reports             |                       760 |
| Serious reports                 |                       760 |
| Hospitalization flag            |                       334 |
| Report-level death flag         |                        53 |
| Reaction-level fatal outcome    |                         8 |
| Reaction-level unknown outcomes |                       147 |

The unusually large ratios and wide confidence intervals occur because the synthetic comparator count c is zero and the 0.5 correction is needed. These are artificial test results, not evidence that the drug causes this reaction or a measure of real-world risk.

The reaction outcomes add up to 760: fatal 8, not recovered 158, recovered with lasting effects 126, recovered 147, recovering 174 and unknown 147. A death flag relates to the entire report, while a fatal outcome belongs to a recorded reaction; they are not the same field.

When the dashboard was filtered to 2024Q1, it displayed 104 cases, PRR 1,878.33 and ROR 2,254.51 (rounded). The detail page shows both cumulative results and quarterly trends.

### AC-02: Idempotency

Idempotency means running the same pipeline again with the same input does not create extra copies of the existing records.

A separate rerun kept 1,152 Gold rows and produced zero duplicate keys. The final automated pipeline tests also passed. This confirms repeatability for the same dataset.

### Databricks Free Edition verification

I exported the same synthetic data, its manifest and ten sample label files to a managed file storage area in Unity Catalog. The PySpark notebook created the Bronze, Silver and Gold Delta tables, together with tables for label chunks, data quality results and the run summary.

On 25 December 2026 IST, the on-demand **SignalScope Medallion Pipeline** Job (task `medallion_pipeline`) ran on Databricks Serverless compute and completed in **2m 12s**. The notebook printed `SIGNALSCOPE DATABRICKS VERIFICATION PASSED`.

| Check                                                                 | Observed result   |
| --------------------------------------------------------------------- | ----------------- |
| Bronze raw records / unique reports                                   | 51,040 / 50,000   |
| Silver rows / Gold rows                                               | 86,947 / 1,152    |
| Candidate signals / label chunks                                      | 47 / 27           |
| Data quality checks                                                   | 5/5               |
| Duplicate Gold keys / inconsistent fatal outcomes                     | 0 / 0             |
| Original Gold data fingerprint (hash) exactly matched local reference | No                |
| Different metric values / largest difference                          | 1 / 0.0001        |
| All Gold metrics within the alloId difference of 0.01                 | Yes               |
| Normalized Gold SHA-256 fingerprint matched local reference           | Yes               |
| Databricks rerun identical to its prior run                           | Yes               |
| Job result                                                            | Succeeded, 2m 12s |

The two engines gave almost identical statistical results. One Spark PRR value was 0.8212, compared with 0.8213 in local Python. The difference of approximately 0.0001 was Ill below the alloId 0.01.

**What this suggests:** Both the local and Databricks pipelines produce equivalent statistical results within the chosen tolerance for the tested synthetic data. The Databricks Job is an independent cloud implementation; it does not generate cloud embeddings or send its results to the application's PostgreSQL database. The local Docker pipeline remains the path that supplies the application.

The Databricks Job time includes cloud setup and scheduling, so it should not be directly compared with the 11.04-second local pipeline-only run. Reproduction details are in [Databricks instructions](../pipelines/databricks/README.md), and the run summary is stored in `workspace.default.signalscope_run_summary`.

## 4. Retrieval and ansIr benchmark (FR-M05, AC-05, AC-12)

I tested RAG to see whether it can locate the right drug-label text, cite the correct section and decline questions that the available sources cannot ansIr.

The test questions are saved in `ai/eval/eval_questions.json`. The final results are saved in `docs/evaluation_results.json`.

| Metric                                            |   Final result |
| ------------------------------------------------- | -------------: |
| Total questions                                   |             18 |
| Questions supported by the test corpus            |             14 |
| Questions not supported by the test corpus        |              4 |
| BM25 keyword-based retrieval hit rate (top 4)     | 11/14 = 78.57% |
| pgvector meaning-based retrieval hit rate (top 4) |   14/14 = 100% |
| Correct label-section citations                   |   14/14 = 100% |
| Correct refusals of unsupported questions         |     4/4 = 100% |
| Evidence selection errors                         |              0 |
| Average response time for all 18 questions        |      607.16 ms |
| First question response time                      |    7,458.97 ms |

BM25 searches using the words in a question. Semantic (meaning-based) retrieval uses embeddings to find related text even when the exact words differ. A top-4 hit means the expected section appears in the first four retrieved sections.

Semantic search found the expected evidence for three extra questions (Q01, Q08 and Q09), improving the retrieval hit rate by 21.43 percentage points on this test set. To count as correct, a citation had to identify the expected drug and section, include the cited excerpt in the ansIr, and display the matching source identifier. For unsupported questions, a correct result was a clear not-found response without citations.

An earlier run failed to interpret the model's evidence-selection response for Q11. It achieved 13/14 correct citations with one verification error. After correcting the way the model response was read, two separate runs achieved 100% citation and refusal accuracy, with average response times of 211.14 ms and 607.16 ms. The table reports the final saved run. The first query was much sloIr, possibly because the model was loading or warming up, but that cause was not separately measured.

In the interface, a question about metformin and vitamin B12 returned a matching sample warnings-and-precautions excerpt with its Set ID and chunk number. An unrelated telephone question was declined without citations.

**What this suggests:** Meaning-based retrieval improved evidence lookup on this small set, and the system avoided unsupported responses in the tested cases. The benchmark uses sample labels and is not an independent assessment of complete clinical ansIr correctness.

## 5. Agent and human-in-the-loop governance (FR-M06–FR-M07)

I tested whether the AI agent could gather facts and prepare an assessment while leaving the final decision to an authorized physician.

For the synthetic atorvastatin / Rhabdomyolysis example, the draft contained the Gold statistics, two label citations (`adverse_reactions` and `warnings_and_precautions`), whether the reaction was mentioned in the retrieved text, and a recommendation for further review. The analyst interface displayed the draft as **Pending Approval** and prevented the analyst from approving or escalating it.

The agent's recorded steps Ire:

| Tool                    | Purpose                                       |             Recorded time |
| ----------------------- | --------------------------------------------- | ------------------------: |
| `get_statistics`        | Retrieve the calculated statistics.           |                   3.95 ms |
| `get_case_breakdown`    | Retrieve case counts and outcomes.            |                   3.08 ms |
| `search_label`          | Retrieve related label text.                  |                3,575.5 ms |
| `agent_draft_proposal`  | Record the AI's suggested draft for checking. | 0 ms recorded for receipt |
| `save_assessment_draft` | Save the checked draft.                       |                   0.07 ms |

The backend checks information from the tools before saving the assessment, rather than relying on unsupported numbers or claims generated by the AI. These timings belong to individual recorded actions; they are not measurements of the complete agent workflow.

### Approval and access checks

| Operation tested                            | What happened                                                                                                  |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Analyst creates a draft                     | HTTP 201; draft created as Pending Approval.                                                                   |
| Analyst attempts approval                   | HTTP 403; permission denied.                                                                                   |
| Physician approves the draft                | Assessment marked Approved and signal marked Escalated.                                                        |
| Repeating a completed decision              | HTTP 409; conflicting request blocked.                                                                         |
| Duplicate draft or finalized signal redraft | HTTP 409; conflicting request blocked in final tests.                                                          |
| Approval record check                       | Earlier independent database check found 1 escalated signal and 0 without a matching valid physician approval. |
| Audit record                                | Integration test confirmed that the physician's approval was recorded.                                         |

The final interface displayed Escalated and offered View assessments instead of another draft action.

**What this suggests:** The AI can assist with organizing information and drafting assessments, while authorized people remain responsible for consequential decisions. This was a synthetic workflow demonstration, not an actual clinical decision.

## 6. Automated tests and code quality

I ran the final regression tests (checks that existing features still work after changes) on a fresh database named `signalscope_tests_2d018891`.

| Check                                            | Result                                            |
| ------------------------------------------------ | ------------------------------------------------- |
| Unit and integration tests                       | 13 passed, 0 failed                               |
| Backend line coverage                            | 92.53% (570/616 statements executed)              |
| Required backend coverage                        | 60%                                               |
| Final regression test duration                   | 25.39 s                                           |
| Warnings                                         | 4 deprecation warnings                            |
| Test with Ollama unavailable                     | 13 passed in 21.65 s                              |
| Combined backend, local pipeline and AI coverage | 77.26% (1,199/1,552 statements executed)          |
| Python code quality check (Ruff)                 | Passed after seven safe formatting fixes          |
| Frontend code quality check (ESLint)             | Passed with zero warnings                         |
| npm dependency security check                    | 0 vulnerabilities reported at the time of testing |
| Vite production build                            | Passed in 6.56 s                                  |

Code coverage measures how much of the program was executed during the tests. It does not mean every possible input or code path was tested.

With Ollama unavailable, the combined-coverage test used the agent's rule-based fallback. Separate successful demonstrations tested the normal AI model workflow. The automated Python tests and the RAG benchmark test different aspects of the application.

**What this suggests:** The prototype passed the tested quality checks and exceeded the required backend test coverage.

## 7. Business outcomes and limitations

The tested features suggest the following potential improvements to an analyst's workflow.

| Workflow                   | Potential improvement                                                             | Supporting evidence                                                                       |
| -------------------------- | --------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Quarterly signal screening | Reduce repeated manual calculation of statistical ratios and counts.              | 1,152 Gold rows, 5/5 data quality checks, 11.04 s local pipeline run.                     |
| Drug-label lookup          | Help analysts find relevant sections and see where information came from.         | 14/14 correct citations; 607.16 ms mean response time on the small synthetic test corpus. |
| Preparing assessments      | Organize statistics, label evidence and recommendations for physician review.     | Saved draft, visible agent steps, physician approval and recorded audit entry.            |
| Approval management        | Prevent users without permission from escalating signals and stop repeat actions. | Tested 401, 403 and 409 responses, and valid approval linkage.                            |

These are potential benefits supported by the prototype results. I did not measure actual savings, changes in analyst productivity, patient outcomes, clinical validity or performance under production workloads.

## 8. Final deployment, CI and security verification

### AC-07 — Clean-clone reproducibility

To check whether another developer could run the application using the repository instructions, I:

- Cloned commit `147f0fe` into a separate local directory.
- Created fresh database credentials and fresh storage for the database and pipeline.
- Used temporary ports (Ib 5174, API 8002 and PostgreSQL 5433) and matching CORS settings to avoid conflicts with the already running application. No source code changes Ire required.
- Started the full application in **73.42 seconds**, within the 30-minute target in the observed environment. The build itself took about 23 seconds.
- Confirmed the database and API Ire healthy, the pipeline completed successfully (exit code 0), and the Ib interface was accessible. After analyst login, the synthetic dataset notice, 5/5 data quality checks and 47 candidate signals Ire visible.

Cached images, dependencies and model files Ire available, so the time is not a fresh-download benchmark. The laptop's RAM was not independently recorded.

### AC-08 — Hosted continuous integration

Continuous integration (CI) means automatically running tests and build checks when code changes are submitted.

- Tested code: [commit 147f0fe](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/commit/147f0fe), pushed to `main`.
- [SignalScope CI run #10](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/actions/runs/51678451197): **Success**, 5m 17s total.
- Backend and pipeline tests: passed (2m 24s).
- Frontend lint and build: passed (15s).
- Docker build check: passed (2m 31s).

Some checks ran at the same time. Three warnings related to older Node.js 20 GitHub Actions versions did not cause failures. Older failed runs are part of the repository history and do not indicate that this tested commit failed. The report was updated after run #10; the final documentation commit's CI result should also be checked.

### AC-14 — Recorded secret checks

I checked that private configuration such as the `.env` file was not committed.

- `git check-ignore .env` returned `.env`, confirming it was ignored.
- `git ls-files -- .env` and `git log --all --format="%h" -- .env` returned no entries, confirming the file was not found in the tracked files or recorded path history.
- Gitleaks scanned all refs using `--log-opts="--all"`: six commits, 467,376 bytes, 6.31 seconds, no detected leaks.
- A separate scan of the staged changes checked 71,840 bytes in 1.73 seconds and found no detected leaks. The tested commit was made from those scanned changes.

Demo accounts, example values and CI test values are for testing only. They should not be used as production credentials. Secret scanning helps detect exposed credentials, but no scanner can guarantee that every possible credential has been found.
