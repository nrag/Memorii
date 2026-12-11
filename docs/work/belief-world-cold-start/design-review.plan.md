# Review cold-start world reconstruction histories

- Work ID: belief-world-cold-start-review
- Work type: investigation
- Delivery fidelity: 1, direct class and in-memory eval design
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Cold-start histories design](design.plan.md)
- Related WorkPlans: [Earlier business-world review](../belief-business-worlds/design-review.plan.md)
- Canonical inputs: [Eval design](../../design/belief_extractor_world_evals.md), [catalog](../../design/belief_extractor_worlds.md), [histories](../../design/belief_extractor_world_histories.md), [controlled probe](controlled-probe.md)
- Expected outputs: immutable exact-revision report under `docs/reviews/belief-extractor-world-evals/`

## Completion, scope and budget

Independently review the changed cold-start reconstruction contract,
evidence sufficiency for the five staff profiles in each company, and
regressions in the inherited contrast/scope boundaries. Record exact
input hashes, confirmed findings, verification and approval limits.
Use one full review and one bounded remediation cycle if necessary;
run the fresh approval review on the final freeze. Production code,
storage, agents, release qualification and live model quality are out
of scope.

## Initial cohort

All three reviewers converged on conformance changes. This
[immutable initial report](../../reviews/belief-extractor-world-evals/cold-start-business-histories-readiness.md)
records the exact earlier freeze and reconciliation. Applied one
authoring and evidence clarification pass.

The fresh cohort closed the two initial findings and identified one
narrow conformance issue with paraphrased timing in the newly added
profile index. The
[immutable label review](../../reviews/belief-extractor-world-evals/cold-start-business-histories-label-review.md)
records that exact freeze. The index now points to literal source rows
without providing glosses or replacing first-source grading. Adjacent
inspection-log wording explicitly names the firm's own record.

## Outcome

Complete for Level 1 design. The spec, correctness and verification
reviewers approved the identified final freeze, including the bounded
source-locator verification. Their
[final report](../../reviews/belief-extractor-world-evals/cold-start-business-histories-approval.md)
has SHA-256 `203265535a027302f9c5e20ab8198bf7c5e8e889f6b4d44beaee8f70a27ce770`. The report records the
pre-closeout design, history, catalog, WorkPlan and probe hashes.

Each company has 31 new authored delivery pairs. All six controlled
cold-slice runs passed, all 124 existing direct-class tests passed,
and the original incident controls were reproduced. Verified that the
locator index resolves to 32 distinct date/speaker/subject sources.
No approved report, prior incident source or extractor implementation
changed. The compiled source offsets, whole-history replay, scorer,
scope enforcement, fixture admission and actual provider performance
remain later implementation evidence.

## Next action

None. A separate implementation WorkPlan can implement the evaluated
runner path against this approved evidence and the preserved parent design.
