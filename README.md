# SignalScope: Pharmacovigilance Adverse Event Triage (UBI-EC27-02)

SignalScope ingests public FDA Adverse Event Reporting System (FAERS) records and Structured Product Labeling (SPL) sections via openFDA, computes deterministic disproportionality statistics (**PRR**, **ROR**, and **95% confidence intervals**) across a Bronze $\rightarrow$ Silver $\rightarrow$ Gold Medallion pipeline, and enables safety analysts and physicians to triage candidate signals with label-grounded RAG and a bounded LangGraph assessment agent.

---

## 1. Architecture Overview

- **Tier 1 — Presentation (`frontend/`):** React (Vite + JavaScript + Tailwind CSS + Recharts) SPA with role-aware routing (`analyst` vs. `physician`), responsive layouts (`375px` & `1280px`), multi-field filtering, quarter-over-quarter trend charts, cited RAG chat, and an inspectable agent tool-call trace viewer.
- **Tier 2 — Application (`backend/`):** Python FastAPI REST API with OAuth2/JWT authentication, server-side RBAC (`401`/`403` enforcement), Pydantic v2 schemas, structured JSON request-ID logging, and OpenAPI docs at `/docs`.
- **Tier 3 — Data & AI (`pipelines/` & `ai/`):**
  - **Data Engineering:** Parameterized Bronze $\rightarrow$ Silver $\rightarrow$ Gold Delta pipeline (PySpark notebook for Databricks Free Edition + local `pandas`/`delta-rs` runner for Docker Compose) with 5 persisted Data Quality checks.
  - **RAG:** Section-aware FDA SPL chunking (`boxed_warning`, `warnings_and_precautions`, `adverse_reactions`) embedded locally via `sentence-transformers/all-MiniLM-L6-v2` into PostgreSQL `pgvector` with local Ollama synthesis.
  - **Agentic AI:** Bounded LangGraph `Signal Assessment Agent` (`get_statistics`, `search_label`, `get_case_breakdown`, `save_assessment_draft`) with a hard step ceiling (`6`), timeout guard, and mandatory human physician approval gate before signal escalation.

---

## 2. Dataset Provenance & License

- **Sources:**
  - openFDA Drug Adverse Event API: `https://api.fda.gov/drug/event.json`
  - openFDA Drug Product Labeling API: `https://api.fda.gov/drug/label.json`
- **Target Cohort (10 Drugs, 8 Quarters `2024Q1–2025Q4`, $\ge 50,000$ Silver report-reaction rows):** `atorvastatin`, `apixaban`, `amiodarone`, `metformin`, `pembrolizumab`, `empagliflozin`, `sertraline`, `lisinopril`, `ibuprofen`, `levofloxacin`.
- **License:** U.S. FDA Public Domain (openFDA Terms of Service). All records are de-identified spontaneous reports; statistical disproportionality does not establish causality and is not medical advice.

---

## 3. Quick Start (Local Docker Compose + Ollama)

### Prerequisites

1. Docker & Docker Compose
2. [Ollama](https://ollama.com/) installed locally with the default model pulled:
   ```bash
   ollama pull qwen2.5:3b
   ```
