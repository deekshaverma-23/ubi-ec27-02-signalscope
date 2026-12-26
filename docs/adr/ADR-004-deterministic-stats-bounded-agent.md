# ADR-004 — Deterministic statistics and a bounded, physician-governed agent

## Context

Pharmacovigilance triage needs reproducible statistics and human accountability. A language model must not invent counts, approve a signal, or autonomously escalate it.

## Decision

Calculate PRR, ROR and confidence intervals deterministically in Gold from report-level 2×2 counts; apply a 0.5 Haldane–Anscombe correction for zero cells where appropriate. Candidate screening defaults to PRR ≥ 2 and a ≥ 3. The LangGraph agent may request `get_statistics`, `get_case_breakdown`, `search_label` and `save_assessment_draft`. Pin the tool arguments to the selected signal. Bound the agent loop to six node invocations with elapsed-time checks before model calls and a configured 45-second model timeout; this is not a strict end-to-end wall-clock ceiling.

Treat proposed draft fields as untrusted; validate required evidence, derive rationale, listedness and recommendation server-side, and persist exactly one pending assessment and tool trace. Exact term match in retrieved excerpts means Listed; related text may be Partially Listed; no match means Unlisted within the retrieved evidence, not proof about a complete label. A deterministic fallback gathers required evidence if the model fails.

Require physician-role authorization for a decision. Lock the signal, refresh/lock the assessment and check state; reject duplicates and illegal transitions. Save the decision, approval link, audit record and status transactionally. An analyst cannot approve or escalate.

## Alternatives and trade-offs

| Alternative                                               | Trade-off                                                              |
| --------------------------------------------------------- | ---------------------------------------------------------------------- |
| Model computes statistics and decides                     | Flexible but untraceable and unsafe.                                   |
| Rules only                                                | Predictable but less flexible for evidence-gathering orchestration.    |
| Bounded agent plus deterministic server controls (chosen) | Clear separation and traceability; more validation and fallback logic. |

## Consequences and evidence

Five hand-computed pairs and zero-cell guard passed. Demo produced a five-step trace, two label citations, exact Gold counts and pending status; a physician approved escalation. Integration tests enforce 401/403 and duplicate draft/decision 409. The demo used synthetic labels and reports; the recommendation is a screening proposal, not a clinical finding.

**Related:** `ai/agent/`, `backend/app/api/assessments.py`, [evaluation report](../evaluation_report.md).
