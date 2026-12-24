# ADR-004: Deterministic Disproportionality Statistics & Bounded Human-in-the-Loop Assessment Agent

- **Status:** Accepted
- **Date:** December 2026
- **Context:** SignalScope (UBI-EC27-02)

## Context

Pharmacovigilance signal detection involves two fundamentally different tasks:

1. **Quantitative Disproportionality Analysis:** Computing 2x2 contingency tables ($a, b, c, d$), Proportional Reporting Ratio (PRR), Reporting Odds Ratio (ROR), and 95% confidence intervals (`FR-M03`, `AC-01`).
2. **Qualitative Triage Synthesis:** Combining quantitative metrics, case seriousness/outcome breakdowns, and FDA label listedness into a structured narrative recommendation (`FR-M06`), followed by regulatory escalation (`FR-M07`, `AC-06`).

## Decision

Enforce a strict separation between **deterministic computation** and **bounded agentic synthesis**:

1. **100% Deterministic Statistics (`silver_to_gold.py`):** All contingency counts ($a, b, c, d$), PRR, ROR, and 95% CI bounds are computed deterministically in Python/PySpark—never by an LLM.
2. **Bounded LangGraph Tool-Calling Agent (`ai/agent/graph.py`):** Orchestrates 4 typed tools (`get_statistics`, `get_case_breakdown`, `search_label`, `save_assessment_draft`) with a hard step ceiling (`max_steps = 6`), wall-clock timeout, full tool-call trace persistence (`AC-13`), and deterministic fallback if the local LLM times out.
3. **Server-Enforced Physician Approval Gate (`backend/app/api/assessments.py`):** The agent can only persist `Pending Approval` drafts. Transitioning a signal to `Escalated` or `Closed` requires `POST /assessments/{id}/decision` authenticated with `role == "physician"` (`403 Forbidden` for analysts, `AC-06`, `AC-11`) and writes an immutable `audit_log` entry.

## Alternatives Considered

| Alternative                                                 | Why Rejected                                                                                                                                                                              |
| :---------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **LLM-Computed Ratios or End-to-End Autonomous Escalation** | LLMs hallucinate floating-point math (`AC-01` requires $\pm 0.01$ accuracy) and autonomous signal escalation violates pharmaceutical GxP/regulatory human-oversight standards (`FR-M07`). |
| **Single Prompt Chain Without Tool Calling**                | Fails `Section 6.6` ("A single LLM call or a plain chatbot does not satisfy this requirement") and lacks inspectable tool-call audit traces (`AC-13`).                                    |
| **Frontend-Only Role Hiding**                               | Easily bypassed via direct API calls (`curl`/Swagger); server-side FastAPI dependency injection enforces RBAC at the API boundary (`AC-11`).                                              |

## Consequences & Trade-offs

- **Pros:** Guarantees mathematical reproducibility (`AC-01`), complete tool-call auditability (`AC-13`), and 100% RBAC compliance (`AC-06`, `AC-11`).
- **Cons:** Requires a two-persona workflow (Analyst drafts $\rightarrow$ Physician approves/rejects), which directly mirrors real-world pharmacovigilance governance.
