# Review the numeric belief-world jury cases

- Work ID: belief-world-jury-case-quality
- Work type: investigation
- Delivery fidelity: 1, development assessment of jury cases
- Status: complete
- Coordinator: Codex
- Created: 2026-12-09
- Last updated: 2026-12-09
- Parent WorkPlan: [Numeric scoring implementation](numeric-scoring.implementation.plan.md)
- Related WorkPlans: [Jury design](design.plan.md)
- Canonical inputs: [Frozen input manifest](/tmp/world-jury-eval-review.QzzjRj/SHA256SUMS)
- Expected outputs: `docs/reviews/belief-world-jury/2026-12-09-numeric-case-quality.md`

## Objective

Review every active numeric jury case for grounded, discriminating,
bilingual grading. Verify how the new scenario families were split.

## Completion Contract

Account for all training and held-out rows, reconcile three independent
review passes, verify the split and reference matrix offline, and
publish a revision-bound report with findings and limitations.

## Scope

Full review of the case set at Level 1. Includes 16 single-dimension
training rows, 36 joint training rows, 36 joint held-out rows, their
reference labels, and the routes that consume them. Saved-world
integration is inspected only to determine what the cases measure.
Production rollout, judgment calibration, and fixture remediation are
outside this review.

## Constraints And Invariants

Read-only for canonical case data, prompts, code, and tests. Zero model
or eval runs. Keep held-out sources, exact examples, reference grades,
and identifying details out of the shared report and the training loop.

## Identity And Coordinate Hygiene

The frozen inputs use the case and dimension names already defined by
the jury. The review adds only documentation and review evidence.
Review and plan identifiers have no executable role.

## Change Impact And Verification Closure

No semantic changes. Review the training and held-out CLI selection,
reference loading, exact citation validation, and fixture overlap
checks against the declared dataset contract.

## Production Entrypoint Bindings

No production entrypoint changes. Numeric development selection starts
in `evals/source_extraction/run_belief_world_jury.py`. Production
extraction is outside the jury-only fixture path.

## Sources Of Truth

[Model jury design](../../design/belief_world_jury.md),
[world evaluation design](../../design/belief_extractor_world_evals.md),
the numeric scoring implementation WorkPlan, and the stored prompts,
fixtures, labels, and runner in the snapshot.

## Current State

Frozen worktree base is `51d6daeb74817d3cb762fec2a2aca74368eb96ab`.
The reviewed files include uncommitted data and are bound by manifest
SHA-256 `18ff7ea3b8abbadeb7002f97c0e47c8b6c0c38936fa07e10b98592959986ed7d`.
The review found that the cases support development diagnosis and
that reference adjudication is required before using agreement as a gate.

## Assumptions And Open Questions

Judge training inputs are authored history and candidate pairs.
Independently assess their suitability for grading and distinguish
that use from scoring real extraction or graph reconstruction.

## Milestones Or Experiments

Freeze the input snapshot, review training and held-out cases in
independent lanes, reconcile findings, and validate the report.

## Progress Log

- Recorded both datasets and froze the scope at 88 localized rows.
- Verified all 592 detached references, 15 new families per split,
  exact source separation, and evidence-blind grade controls.
- Reconciled all three independent passes and published the review.

## Evidence Log

- Snapshot evidence: 21 digest-bound files in the input manifest.
- [Training semantic receipt](/tmp/world-jury-eval-review.QzzjRj/training-semantic.md)
  accounts for all 52 rows, with specific confirmed reference errors.
- The sealed held-out semantic receipt accounts for all 36 rows.
  Eighteen rows across nine families warrant private adjudication.
- [Coverage receipt](/tmp/world-jury-eval-review.QzzjRj/coverage.md)
  covers both splits, pair counts, grade variation, and request boundaries.
- [Validated report](../../reviews/belief-world-jury/2026-12-09-numeric-case-quality.md)
  has SHA-256 `a282f579d8c3d843c1fb62dd48fd974a9017e095c69b0a078bf78a725d4fdce8`.

## Decision Log

- Review held-out cases in a separate lane and report only aggregate
  evidence and implications from that lane.

## Review Log

The completed cohort used three read-only reviewers at inherited
model capacity. The specification auditor reviewed the 52 training
rows, the correctness reviewer assessed 36 held-out rows in isolation,
and the test reviewer verified coverage and routes for the full
matrix. The coordinator verified key grade contradictions, reproduced
the citation relevance limitation, and reconciled the proposed findings.
The accepted dispositions and remaining limits are in the report.

## Blockers And Limits

One cohort and offline deterministic checks completed. No live
provider or evaluation mode ran. Empirical judge agreement and
generalization require separate evidence.

## Next Action

Review complete. Follow-up is documented in the
[proposed remediation design](case-quality-remediation.design.plan.md).

## Outcome And Retrospective

Changes required for dependable gate evidence. Preserve the useful
diagnostic cases and independent test split. Fix or adjudicate the
reference conflicts and identify the matched bilingual analysis subset
before relying on the affected claims. The working data, prompts,
tests, and runner stayed byte-identical.
