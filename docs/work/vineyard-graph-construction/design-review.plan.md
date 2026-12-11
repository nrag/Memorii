# Review Vineyard graph construction

- Work ID: vineyard-graph-construction-review
- Work type: investigation
- Delivery fidelity: 1, direct-class Vineyard
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Vineyard graph construction design](design.plan.md)
- Related WorkPlans: [Conversation qualification design](../belief-world-evals/conversation-qualification.design.plan.md)
- Canonical inputs: [canonical design](../../design/vineyard_graph_construction.md), [failure inventory](failure-analysis.md), applicable governing designs, baseline `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`
- Expected outputs: immutable, validated reports under `docs/reviews/vineyard-graph-construction/`

## Review Scope and Completion

Full design review of the three alternatives and selected owner's contract,
baseline evidence, scope and origin, exact typed promotion, stage failures,
both branches, verification, scoring and transfer readiness. Exclude
implementation, CI/release approval, full product migration, and running
other worlds. Reviewers read the same frozen design and inventory independently.
The review completes when reconciliation and any required remediation/scope
review leaves no validated P1 or P2 gap or unmet review obligation, and the
report validator passes. Target initial, one coherent remediation if needed,
and fresh full final approval. Escalate a recurring invariant to the design
boundary rather than iterating examples.

## Frozen candidate

- `docs/design/vineyard_graph_construction.md` SHA-256 `3ccba17b29810be7349f7077a758374e0a619979cef8c2a6175a3c50072451e5`.
- `docs/work/vineyard-graph-construction/failure-analysis.md` SHA-256 `efa3a8fbd92dfdf49fe473fcc2f21bdb384be7241b212398f5e28f8a24343fcf`.
- `docs/work/vineyard-graph-construction/entrypoint-analysis.md` SHA-256 `7d2358864648c5d11b92b18ccbc7aaa9845b6a5a48a905c6a13c5d80bbf21c66`.

The content-addressed original is preserved in the local initial review evidence directory.

## Initial review and remediation

The [initial immutable report](../../reviews/vineyard-graph-construction/initial.md)
records three P2 findings and four changes-required conformance findings.
The coordinator independently reproduced the initial signed scope and retry
defects through the pinned controlled CLI composition. One design revision
specified the readiness package, exact signed-delivery applicability,
monotone branch knowledge, role and date proof, current prior-source grant,
independent grader axes, unknown floors, and eval identity-scan binding.

## Revised frozen candidate

- `docs/design/vineyard_graph_construction.md` SHA-256 `54286e3b6fd84223eac4b3615e7d34f2e822dc6304b0f52c84ee9fb2a372cbaa`.
- `docs/work/vineyard-graph-construction/failure-analysis.md` SHA-256 `08f6ed03c1183cc9492b48940d0cb7a325935900ac0783af3842d5b0a29aa25f`.
- `docs/work/vineyard-graph-construction/entrypoint-analysis.md` SHA-256 `52a36342167ae8cbb6d784356cb1ad46998b6419a5ce4509a9549f99ba4ae0e3`.

## Recovery conformance delta

The [revised full review](../../reviews/vineyard-graph-construction/revised.md)
closed the three P2 defects. It found one determinate remaining contract gap.
The design now specifies a separate host reassessment of withheld work under
the same immutable receipt and a verified fresh view. Exact duplicate
ingress, the initial outcome, and the delivery cursor remain stable. The
change is scoped to the existing replay recovery boundary.

- Revised design SHA-256 `132d6131209ebf8d48d42d414e066841a755e84007b2635c33e9d54a1a012c99`. The failure inventory and entrypoint evidence remain as frozen above.

## Completion

The [final report](../../reviews/vineyard-graph-construction/final.md)
records approval by specification, correctness and test reviewers for design
SHA-256 `132d6131209ebf8d48d42d414e066841a755e84007b2635c33e9d54a1a012c99`.
The full revised review found no remaining P1/P2 and the bounded delta
closed the final conformance action. The canonical review report validator,
identity hygiene, pin and exact row-coverage checks, and Git diff check
passed. The three committed graph comparisons and two standalone baseline
counterexamples are evidence for the old implementation. The proposed
runtime and scorer behavior remains specified only.

`remaining_validated_p1_p2: []`

## Next Action

None in this design operation. The next implementation WorkPlan can take
the approved first Vineyard slice and its explicit proof matrix as input.
