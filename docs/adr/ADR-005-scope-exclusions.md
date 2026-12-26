# ADR-005 — Prototype scope and exclusions

## Context

The engineering challenge prioritizes a reproducible decision-support prototype. External services, production clinical assurance and enterprise operations are distinct from the demonstrated local workflow.

## Decision

Deliver a local batch pipeline, cohort-based signal triage, deterministic PRR/ROR and confidence intervals, section-aware label evidence, bounded assessment drafting, physician gate, persistent audit and discussion, tests and CI. Candidate screening defaults to PRR ≥ 2 and at least three target-pair reports; ROR, confidence intervals and counts provide context, not an additional enforced lower-bound criterion.

Exclude automatic weekly delta ingestion (FR-S02) and streaming, enterprise case management, clinical causal assessment, regulatory filing, autonomous escalation, production SSO, production-scale SLAs, and tamper-proof audit infrastructure. Verify the independent Databricks medallion notebook and Job using the seeded cohort; require same-cohort idempotency and numeric parity within 0.01. Exclude cloud embedding generation, cloud-to-PostgreSQL delivery and scheduled live ingestion. Synthetic mode is the verified path; live-source validation and clinical validation remain future work. Local execution without network access requires pre-cached dependencies/images and models.

## Alternatives and trade-offs

| Alternative                         | Trade-off                                                                                                                       |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| Full enterprise deployment          | Beyond the time, access and validation scope of the challenge.                                                                  |
| Fully automated clinical escalation | Unacceptable reduction of human accountability.                                                                                 |
| Scoped decision support (chosen)    | Reproducible reviewer demo and explicit limitations; not suitable for production clinical decisions without further validation. |

## Consequences

No actual patient-level clinical benefit, incidence estimate, financial saving, or production throughput is claimed. High synthetic ratios can arise from zero comparator cells. Persisted audit history is reviewable rather than immutable. Seeded labels are test fixtures. Secret scans and test coverage are evidence, not guarantees of security or correctness.

**Related:** [README](../../README.md), [evaluation report](../evaluation_report.md).
