# Independent review of retrieval-first memory

- Work ID: retrieval-first-memory-review
- Work type: investigation
- Delivery fidelity: Level 2, bounded real-world trial architecture
- Status: complete
- Coordinator: Codex, sole report writer
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: design.plan.md
- Related WorkPlans: ../contextual-extraction/postgres-search.plan.md
- Canonical inputs: design.plan.md and its four frozen design files, repository sources and current production paths
- Expected outputs: immutable full reports under docs/reviews/retrieval-first-memory/

## Objective

Independently challenge the opt-in architecture, including separation from the current implementation.

## Completion Contract

Full reviews on immutable candidate identities. Independently reconstruct requirements and identity inventory. Inspect every review lane, reconcile all proposals against evidence, publish validated reports and determine scope-specific outcome. No policy selection, runtime or release approval.

## Scope

docs/design/retrieval_first_memory.md and changes in memorii_spec.md, memorii_storage_details.md and semantic_temporal_retrieval.md. Level 2 requires actual plausible owners, admission and authorization, restart, bounded local failure and meaningful comparisons. Keep context sizing, collective evidence selection and follow-up policy explicitly undecided.

## Constraints And Invariants

Read-only canonical design. Refer eligible changes to the design writer. No implementation, provider, harness, broad adversarial or Level 3/4 release work.

## Sources Of Truth

AGENTS.md order, .agents/PLANS.md and review-design references and template. Review current native, provider, planner, temporal and suppression code, nearby tests, saved pilot and root documentation.

## Current State

Initial full baseline 57e9312259ed4ef250fcdd7a72c7acbf719d0c659706172e24e82f8b92003106 in parent plan on bc2816c13d0e582e589efd4fb616e02b74f8dc76. Full source preflight, surface, identity, gate and attack ledgers in parent are inputs to challenge.

## Assumptions And Open Questions

No selection of production algorithms requested. Can the recorded contract support comparable trials without inventing hidden authority?

## Milestones Or Experiments

First cohort, evidence reconciliation, fresh whole-design cohort. Limit two justified correction batches under parent. Stop for external semantics or nonconvergence.

## Progress Log

2026-12-16. Full review opened after document freeze and focused checks.

## Evidence Log

Parent records candidate manifest algorithm, direct path counts, pilot receipts, dirty scope and passing checks. Use .agents/skills/review-design/scripts/validate_review_report.py for each report. Report format cannot validate findings.

## Decision Log

Explicit defaults deferred by the stakeholder do not constitute design approval of any policy. No comparison result is live deployment evidence.

## Review Log

Three concurrent independent readers per full cohort. Separate scope, correctness and verification mandates. Results private to coordinator until reconciliation.

## Blockers And Limits

No authority to enable a production path. Single-world data and incomplete native metadata limit generalization.

## First outcome and final baseline

2026-12-16. Initial report docs/reviews/retrieval-first-memory/initial-architecture.md validated. Changes required, with five consolidated corrections. Review paused and the parent design writer handled the batch. Reopened full review on revised digest b58a03d250ec419ce01cf4c531b665ac8f54f59a42b0f5ae29fd395accb27a74. The fresh cohort checks the entire Level 2 design and independently challenges the changed authority and evidence boundaries. No canonical edits during review.

## Outcome And Retrospective

2026-12-16. Full final review approved on b58a03d250ec419ce01cf4c531b665ac8f54f59a42b0f5ae29fd395accb27a74, with no unresolved validated finding in scope. The three fresh readers retrieval_spec_final, retrieval_correct_final and retrieval_test_final independently confirmed the authority, integration, acceptance, identity and evidence corrections. The coordinator accepted the unmeasured cold-start and lock-contention risk as an implementation verification obligation. No additional remediation loop. No production or policy approval.

Reports docs/reviews/retrieval-first-memory/initial-architecture.md and docs/reviews/retrieval-first-memory/reviewed-architecture.md passed the repository report-structure validator. The initial report is immutable. Their design hashes differ because the parent workflow revised the covered contract between reviews. The final report retains the initial issues and disposition links. The shared surface, entrypoint, gate, identity and evidence ledgers remain in design.plan.md. Two full reviews and one correction batch used. No review blockers remain.

## Next Action

None. Review closed at Level 2.
