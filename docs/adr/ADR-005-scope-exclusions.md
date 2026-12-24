# ADR-005: Deliberate Scope Exclusions & Complexity Boundaries

- **Status:** Accepted
- **Date:** December 2026
- **Context:** SignalScope (UBI-EC27-02)

## Context

To deliver a reliable, deterministic-first pharmacovigilance platform within a 4-week timeline that boots cleanly via `docker compose up` on an 8 GB RAM machine (`AC-07`), deliberate architectural boundaries were established to prevent over-engineering and compliance risks.

## Decision: What We Deliberately Chose NOT to Build

1. **No Autonomous Signal Escalation or Regulatory Submission:**
   - _Exclusion:_ The AI agent is strictly prohibited from changing a signal's status to `Escalated` or `Closed` or generating automated FDA MedWatch filings.
   - _Rationale:_ Statistical disproportionality in spontaneous FAERS reports indicates a hypothesis, not proven drug-event causality. Human physician sign-off (`FR-M07`) is non-negotiable for patient safety.
2. **No Paid Cloud LLM or Proprietary API Dependencies:**
   - _Exclusion:_ Mandatory workflows do not depend on OpenAI, Anthropic, or Databricks Agent Bricks.
   - _Rationale:_ Ensures zero cost risk (`Appendix B`), deterministic offline reproducibility, and zero leakage of queries to external third-party endpoints.
3. **No Bayesian EBGM / MGPS Shrinkage Estimator (Stretch Goal `FR-S01`):**
   - _Exclusion:_ Focused on exact 2x2 contingency PRR, ROR, and 95% Wald confidence intervals rather than Empirical Bayes Geometric Mean (EBGM) multi-item gamma-Poisson shrinkage.
   - _Rationale:_ PRR ($\ge 2.0$, $\chi^2 / \text{case count} \ge 3$) and ROR 95% lower bound ($> 1.0$) are standard FDA/EMA screening thresholds that can be hand-verified to $\pm 0.01$ (`AC-01`) without complex iterative maximum-likelihood solvers.
4. **No Real-Time Kafka/Streaming Ingestion (Stretch Goal `FR-S02`):**
   - _Exclusion:_ Implemented parameterized batch/quarterly pipeline execution (`run_pipeline.py --synthetic` / date-windowed ingestion) rather than continuous streaming.
   - _Rationale:_ FAERS public updates are released quarterly; idempotent batch Delta partitions (`AC-02`) align naturally with quarterly pharmacovigilance review cycles without broker overhead.
5. **No Multi-Tenant SSO / OAuth2 External Identity Provider:**
   - _Exclusion:_ Implemented self-contained JWT OAuth2 password flow with bcrypt hashing and server-side RBAC (`analyst` vs. `physician`).
   - _Rationale:_ Avoids external IdP setup for reviewers while enforcing real HTTP `401`/`403` access control and immutable `audit_log` tracking.
