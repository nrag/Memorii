# Review the business-world belief extractor eval design

- Work ID: belief-business-worlds-review
- Work type: investigation
- Delivery fidelity: 1, direct class and in-memory eval fixtures
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Business-world design](design.plan.md)
- Related WorkPlans: [Previous discriminator review](../belief-world-eval-discriminators/design-review.plan.md)
- Canonical inputs: [World eval contract](../../design/belief_extractor_world_evals.md), [authored worlds](../../design/belief_extractor_worlds.md), [controlled evidence](controlled-probe.md)
- Expected outputs: immutable full reports under `docs/reviews/belief-extractor-world-evals/`

## Scope and completion

Use a full three-role review under AGENTS.md and review-design.
Independently reconstruct the new requirements and preserve the prior
discriminator contract. Verify stated narratives, controls, exact SHA-256
identity, visible versus private evidence and the downstream scorer
boundary. Reconcile findings and validate an immutable report with the
repository validator. Use a new immutable freeze after a conformance
change. Budget one initial full round, one bounded remediation if needed,
and a fresh full approval review. Product storage, approval of runtime
quality, CI and Hermes are excluded.

The prior approved contract was
`1dcfb70974bf284d734e758cc69775887c39d80a0330b57853a2d457bac76aa0`.
The code base is `5397b2f49f72cfb5eec845d3c78bd3b5767834de` plus exact
local source digests in the feasibility note. A preceding design
approval and this new authoring review apply to different freezes.

## Review evidence

The first read-only full cohort returned Changes required and its
[immutable report](../../reviews/belief-extractor-world-evals/connected-business-worlds-readiness.md)
records four conformance findings against the initial freeze. One
bounded design revision addressed the language, independent identity,
inherited successor and temporal controls, and passive-episode issues.

## Outcome

Complete at Level 1. The spec, correctness and verification reviewers
approved one identical revised freeze. The
[final approval](../../reviews/belief-extractor-world-evals/connected-business-worlds-approval.md)
has SHA-256 `1ed7f33d7d1f531b76c75a94236dbd27d48985f150dfc7645c500558126c2a87`. The reviewed design, world
document, pre-closure WorkPlan and evidence hashes are pinned in that
report. This closure note changes no reviewed requirement.

Four bundled findings were resolved in one bounded conformance cycle.
Independent reviewers reran exact source and typed local comparisons.
Controlled evidence covered all four planned/completed work rows, three
bootstrap anchors and all three later attachment effects in both
languages. Both languages' delayed same-slot report returned
`unverified/review` on the existing rules. The existing direct-class
suite passed 124 tests. These results do not prove end-to-end replay,
admission, scorer operation, tenant isolation in the future runner, or
live model quality.

## Next action

None. Implement the typed corpus and world runner under a separate
implementation WorkPlan when that work is requested.
