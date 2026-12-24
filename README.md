# SignalScope — Pharmacovigilance Adverse Event Triage

**UsefulBI Engineering Challenge 2027 | UBI-EC27-02**

SignalScope helps safety analysts screen drug–event pairs, inspect reproducible disproportionality statistics and label evidence, and prepare an assessment for a safety physician. It reduces repetitive retrieval and calculation work while keeping escalation decisions under human control.

> **Verified demo mode:** The evaluation described here uses 50,000 reproducibly generated safety reports and seeded reference-label excerpts. These are artificial test fixtures, not verified FDA evidence or clinical findings. SignalScope is a decision-support prototype, not medical advice.

## 1. Features and business objectives

- Ingest and normalize safety reports across 10 drugs and eight quarters; deduplicate by safety report ID.
- Compute PRR, ROR, 95% confidence intervals, report counts and quarterly trends in a deterministic data pipeline.
- Filter candidate signals by drug, reaction, quarter, seriousness, PRR threshold and triage status; inspect traceable contingency counts.
- Retrieve relevant text from label sections, show source citations and decline unsupported questions.
- Draft a structured assessment using a bounded tool-using agent, with server-verified statistics and evidence.
- Enforce physician approval before escalation using role-based access control, persisted decisions and an inspectable audit trail.

Measured technical indicators: 5/5 data-quality checks, dashboard API requests in tens of milliseconds in the observed local demo, at least 80% correct citation sections in the benchmark, and no unauthorized escalation in the tested workflow. These tests do not measure clinical or organizational impact.

## 2. Architecture and source layout

```mermaid
flowchart TD
    UI[React / Vite / Tailwind / Recharts] -->|JWT REST JSON| API[FastAPI / Pydantic / SQLAlchemy]
    API --> DB[(PostgreSQL 16 + pgvector)]
    API --> RAG[Section-aware RAG]
    API --> AGENT[Bounded LangGraph assessment agent]
    RAG --> DB
    RAG --> LLM[Local Ollama qwen2.5:3b]
    AGENT --> DB
    AGENT --> RAG
    AGENT --> LLM
    SOURCE[openFDA APIs or seeded synthetic generator] --> B[Bronze JSON + source manifest]
    B --> S[Silver Delta: normalize and deduplicate]
    S --> G[Gold Delta: PRR / ROR / 95% CI / DQ]
    G --> DB
    B --> EMB[Section chunks / MiniLM embeddings]
    EMB --> DB
```

| Path | Responsibility |
|---|---|
| `frontend/` | React interface, role-aware screens, filters, charts, RAG citations and tool traces |
| `backend/app/` | FastAPI endpoints, auth/RBAC, validation, database models, audit and approval workflow |
| `pipelines/local/` | Local Bronze → Silver → Gold pipeline and PostgreSQL load using pandas and delta-rs |
| `pipelines/databricks/` | Verified synthetic PySpark/Delta notebook and Databricks Job; independent local Docker serving path |
| `ai/rag/` | Section-aware retrieval, BM25 baseline and evidence-constrained answers |
| `ai/agent/` | LangGraph workflow and signal-specific tools |
| `ai/eval/` | 18-question RAG benchmark |
| `tests/` | Unit and integration tests |
| `infra/postgres/` | PostgreSQL initialization, including vector extension |
| `docs/` | Architecture, ADRs, evaluation report and measured benchmark JSON |
| `.github/workflows/` | GitHub Actions lint, test and Docker build workflow |

### Databricks Free Edition (independent synthetic verification)

The managed Delta implementation ran successfully as notebook `signalscope_medallion` and as the **SignalScope Medallion Pipeline** Job, task `medallion_pipeline`, on 25 December 2026 IST. The Job completed in **2m 12s**. It processed the same seeded cohort, passed all five DQ checks, produced 1,152 Gold rows and 27 section-aware label chunks, and confirmed same-cohort rerun identity. All Gold numeric metrics agreed within 0.01; one PRR differed by 0.0001, so the native hashes differ while the normalized reference hash matches. See [Databricks reproduction instructions](pipelines/databricks/README.md) and [evaluation evidence](docs/evaluation_report.md#databricks-free-edition-verification).

The Databricks alternative reads exported synthetic files in Unity Catalog and writes managed Delta tables; it does not load the application's PostgreSQL or embeddings. The Docker pipeline remains the independent serving path and requires no cloud account.

## 3. Data sources, provenance and boundaries

- Intended live adverse-event source: [openFDA Drug Event API](https://api.fda.gov/drug/event.json).
- Intended live label source: [openFDA Drug Label API](https://api.fda.gov/drug/label.json).
- Source terms: [openFDA terms of service](https://open.fda.gov/terms/). FDA public-domain source material must be distinguished from the project-generated synthetic data; check applicable source terms before redistribution.
- Dates: 2024-01-01 to 2025-12-31 (2024Q1–2025Q4).
- Drugs: atorvastatin, apixaban, amiodarone, metformin, pembrolizumab, empagliflozin, sertraline, lisinopril, ibuprofen and levofloxacin.

The default reviewer setup intentionally selects seeded synthetic mode. The final synthetic cohort was generated on **24 December 2026 UTC / 25 December 2026 IST**. No live FDA download is claimed for this run. Bronze preserves a provenance manifest (`data/bronze/manifest.json` relative to the repository when using the default local data directory; inside Compose: `/app/data/bronze/manifest.json`) identifying ingestion time, source URLs, event cohort mode, seed, coverage and label sources. Forced synthetic mode uses seeded reference labels and does not call the FDA APIs. When attempting live ingestion, the pipeline avoids filling individual failed event batches with synthetic records; a fallback replaces the whole event cohort and records the fallback reason. Label provenance is tracked separately.

Do not combine modes in the same serving database or data directory: upserts do not remove every stale signal/statistic from a previously different cohort. Use separate fresh volume/database storage for a different mode. The UI synthetic banner reflects build configuration, not automatic verification of the database; inspect the actual manifest.

## 4. Quick start — local Docker Compose + Ollama

### Prerequisites

- Docker Desktop / Docker Engine with Compose v2, running Linux containers.
- Git and available ports 5432 (PostgreSQL), 8000 (API) and 5173 (web).
- Ollama installed locally and running; pull the configured model:

```bash
ollama pull qwen2.5:3b
```

Initial image/dependency and model downloads may require internet access and disk space. The embedding model is downloaded during the backend/pipeline image builds. On Docker Desktop, the backend reaches Ollama through `host.docker.internal:11434`. Check that Ollama is running before testing RAG. Do not expose this local demo to the public internet.

### Configure an independent local installation

From a fresh repository clone, create your own ignored `.env` from `.env.example`. Do not replace an existing configured environment unless you deliberately intend to create a separate database.

**Windows PowerShell:**

```powershell
if (Test-Path .env) {
    throw ".env already exists; keep the existing environment or use a fresh clone."
}
$dbPassword = [guid]::NewGuid().ToString("N")
$jwtSecret = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
$template = Get-Content .env.example -Raw
$template = $template.Replace("replace_with_local_db_password", $dbPassword)
$template = $template.Replace("replace_with_random_secret", $jwtSecret)
[System.IO.File]::WriteAllText(
    (Join-Path (Get-Location) ".env"),
    $template,
    [System.Text.UTF8Encoding]::new($false)
)
```

**Linux/macOS (with OpenSSL):**

```bash
test ! -e .env || { echo ".env already exists"; exit 1; }
umask 077
DB_PASSWORD="$(openssl rand -hex 16)"
JWT_SECRET="$(openssl rand -hex 32)"
sed -e "s/replace_with_local_db_password/$DB_PASSWORD/g" \
    -e "s/replace_with_random_secret/$JWT_SECRET/g" .env.example > .env
```

Important settings:

| Variable | Purpose |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL` | Consistent Postgres configuration; hostname inside Compose is `postgres` |
| `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` | Token signing settings; use a unique random secret |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`, `AGENT_MAX_STEPS` | Local Ollama and bounded agent configuration |
| `EMBEDDING_MODEL_NAME`, `EMBEDDING_DIMENSION` | MiniLM-L6-v2, 384-dimensional embeddings |
| `OPENFDA_START_DATE`, `OPENFDA_END_DATE`, `TARGET_DRUGS` (optional) | Cohort selection |
| `OPENFDA_API_KEY` | Optional live API key; blank in the synthetic demo |
| `USE_SYNTHETIC_FALLBACK` | In this implementation, `true` forces the seeded synthetic cohort; `false` attempts live ingestion |
| `DATA_DIR` | Pipeline data path (inside container: `/app/data`) |
| `VITE_API_BASE_URL`, `VITE_DATA_MODE` | Frontend build-time API URL and provenance notice; rebuild after changes |

### Start and verify

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
docker compose logs pipeline
```

PostgreSQL becomes healthy first; the one-shot pipeline completes and exits successfully; the backend initializes and becomes healthy; the frontend starts. An exited pipeline with exit code 0 is expected. The database and pipeline use named volumes.

Open:

- Web application: http://localhost:5173
- API health: http://localhost:8000/health
- Swagger API reference: http://localhost:8000/docs

The login screen includes **Safety Analyst** and **Safety Physician** demo autofill buttons for the two seeded test identities. These are deliberately public demo fixtures, not production user credentials. Do not deploy those accounts publicly.

### Pipeline reruns and shutdown

In the configured **synthetic demo** environment, the pipeline can be rerun with:

```bash
docker compose run --rm pipeline python -m pipelines.local.run_pipeline --synthetic
```

Use the same mode and cohort for idempotency comparisons. For a different cohort or live mode, use a separate installation and fresh database/data storage. Avoid overlapping writes or an active review while reloading evidence.

```bash
docker compose down
```

This stops the stack and retains its named volumes. Do not use `down -v` unless you explicitly intend to delete that installation's database and pipeline data.

## 5. Demo workflow

1. Sign in as the analyst and open the Signal Overview. Observe the seeded dataset banner, DQ status and candidate signals.
2. Filter for atorvastatin / Rhabdomyolysis, first cumulative and then 2024Q1. Inspect the 2×2 table, confidence intervals, outcome breakdown and trend chart.
3. Ask the agent to draft an assessment for a New signal. Inspect the rationale, label citations and tool-call trace. The draft is Pending Approval, not Escalated.
4. Sign out and sign in using the physician demo account. Review the assessment and explicitly approve the synthetic workflow escalation. Inspect the final status. Duplicate decisions/finalized draft requests are rejected.
5. In the RAG chat, select Metformin and ask about vitamin B12 deficiency; inspect the quoted fixture and citation. Ask an unrelated question such as “Who invented the telephone?”; verify that the assistant declines.

## 6. Statistical and AI design

For a drug–event pair, `a` is reports with the drug and event, `b` drug without event, `c` event without drug, and `d` neither within the selected report cohort.

- PRR = [a/(a+b)] / [c/(c+d)]
- ROR = (a×d)/(b×c)
- A 0.5 Haldane–Anscombe correction is applied where needed for zero cells, after the valid-count guard. Confidence intervals use deterministic calculations.
- Candidate screening defaults to PRR ≥ 2 and at least three target-pair reports. Threshold crossing is not a causal or clinical conclusion.
- Report-level death/seriousness flags are distinct from reaction-level outcomes. The synthetic generator prevents a fatal reaction outcome on a report without a death flag.

RAG chunks only the boxed warning, warnings and precautions, and adverse reactions sections into approximately 500-character windows with 80-character overlap, preserving label Set ID, drug, section and chunk index. Semantic retrieval uses MiniLM embeddings and pgvector cosine similarity with drug filters and section-aware scoring. The local model selects evidence; the server renders only verified retrieved excerpts and citations. Lack of evidence and failed evidence verification are handled separately.

The assessment agent selects among database and retrieval tools (`get_statistics`, `get_case_breakdown`, `search_label`, `save_assessment_draft`) with a bounded LangGraph loop. The server pins the signal arguments, verifies tool results and builds the final rationale and screening recommendation from Gold counts and retrieved label evidence. A deterministic fallback is available if the model fails. The draft does not grant approval; the backend enforces the physician role and transaction-level state checks.

## 7. API overview

| Endpoint | Purpose |
|---|---|
| `GET /health` | Service status |
| `POST /auth/login`, `GET /auth/me` | JWT authentication and current user |
| `GET /signals`, `GET /signals/{signal_id}` | Filtered and individual candidate signals |
| `GET /stats/{drug}/{event}` | Cumulative and quarterly statistics |
| `GET/POST /signals/{signal_id}/comments` | Triage discussion |
| `POST /chat` | Evidence-grounded label Q&A |
| `POST /assessments/{signal_id}/draft`, `GET /assessments` | Draft and review list |
| `POST /assessments/{assessment_id}/decision` | Physician decision |
| `GET /dq-results`, `GET /audit-log` | Data quality and audit records |

Swagger at `/docs` exposes the implemented routes and request/response schemas. Protected endpoints require a bearer token; unauthenticated requests return 401 and insufficient role permissions return 403. Request IDs and response times aid troubleshooting.

## 8. Automated tests, lint and evaluation

Run tests against a **dedicated, disposable test database**, never the seeded demonstration database. The following PowerShell example creates an independent database using the current Compose database administrator and executes the tests solely against it:

```powershell
@'
import os, sys, uuid, subprocess
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"])
test_db = "signalscope_tests_" + uuid.uuid4().hex[:8]
admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
with admin.connect() as conn:
    conn.execute(text(f'CREATE DATABASE "{test_db}"'))
admin.dispose()

env = os.environ.copy()
env["DATABASE_URL"] = url.set(database=test_db).render_as_string(hide_password=False)
subprocess.run([
    sys.executable, "-m", "pytest", "tests", "-v", "--tb=short",
    "--cov=backend/app", "--cov-report=term-missing", "--cov-fail-under=60"
], env=env, check=True)
'@ | docker compose run --rm --no-deps -T backend python -
```

From the repository root on a local Python environment with Ruff installed, run `ruff check backend pipelines ai tests`. The frontend uses `npm ci`, `npm run lint` and `npm run build` in `frontend/`.

With the demo dataset loaded and Ollama available, rerun the benchmark. Mount the local docs directory to preserve its results file (PowerShell):

```powershell
docker compose run --rm --no-deps -T -v "${PWD}/docs:/app/docs" backend python -m ai.eval.run_eval
```

The benchmark questions are in `ai/eval/eval_questions.json`; results are in `docs/evaluation_results.json`.

### Results recorded on 25 December 2026 IST

| Indicator | Observed result |
|---|---:|
| Raw Bronze records / unique safety reports | 51,040 / 50,000 |
| Silver report–drug–reaction rows | 86,947 |
| Gold statistics / candidate signals / label chunks | 1,152 / 47 / 27 |
| Data quality checks | 5/5 |
| Final end-to-end synthetic pipeline run | 11.04 s |
| Semantic retrieval hit rate | 14/14 (100%) |
| BM25 retrieval hit rate | 11/14 (78.57%) |
| Section citation accuracy | 14/14 (100%) |
| Unanswerable refusal | 4/4 (100%) |
| Evidence selection errors (final benchmark) | 0 |
| Mean RAG query latency (all 18 questions) | 607.16 ms |
| Final automated regression suite | 13 passed; 25.39 s |
| Backend line coverage | 92.53% |
| Combined backend/pipeline/AI coverage, without Ollama | 77.26%; 13 passed |
| Python and React lint | Passed |
| Frontend production build | Passed; 6.56 s |
| Isolated clean clone, fresh volumes | Passed; 73.42 s to running stack using cached build layers |
| Hosted CI (tested code commit `147f0fe`) | All three jobs passed; 5m 17s |
| Databricks Job (same synthetic cohort) | Succeeded; 2m 12s; Gold parity within 0.01; identical prior run |
| Gitleaks history and staged changes | No leaks detected in the recorded scans |

Results describe the tested local and separately verified Databricks synthetic setups and are not clinical validation. The final benchmark includes a 7.46-second first query; later queries were faster. Timing varies with model warm-up and system load.

See [evaluation report](docs/evaluation_report.md) for acceptance-criteria evidence and verification scope, [architecture](docs/architecture.md), and [ADRs](docs/adr/) for the design rationale.

## 9. Security and known limitations

- Keep the generated `.env`, API keys and real secrets out of Git. The known demo accounts and test-only fixture values must not be used in production. Rotate real credentials if ever exposed.
- This is a local prototype. Do not interpret a reporting ratio as incidence, probability of harm or a causal effect.
- The seeded dataset's intentionally sparse comparator event counts can produce very large ratios and wide confidence intervals. These are test artifacts, not actionable safety findings.
- Label excerpts are not comprehensive clinical evidence; absent text does not prove a reaction is absent from a complete label.
- The 18-question benchmark measures performance on a small, seeded corpus; a real-world evaluation and independent clinical review remain necessary.
- Live API ingestion remains unverified. Databricks synthetic medallion execution and same-cohort parity are verified; cloud-to-PostgreSQL handoff and cloud embedding generation are not implemented.
- The frontend may report a bundle-size warning; the production build and lint pass nevertheless.
- The clean-clone test and hosted CI passed for tested code commit `147f0fe`; the clean-clone time used cached dependencies/images and isolated ports. Hardware RAM was not independently recorded. Any later documentation commit should also receive a green CI run.
- Gitleaks detected no secrets in the scanned history and staged changes; the scan is not proof that every possible secret is absent.
- [Successful GitHub Actions run #10](https://github.com/deekshaverma-23/ubi-ec27-02-signalscope/actions/runs/51678451197) (three jobs, 5m 17s); non-blocking Node.js action-runtime deprecation warnings remain.
