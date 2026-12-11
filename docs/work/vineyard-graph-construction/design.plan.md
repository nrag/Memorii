# Improve Vineyard graph construction

- Work ID: vineyard-graph-construction
- Work type: design
- Delivery fidelity: 1, direct-class Vineyard learning loop
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: none
- Related WorkPlans: [Conversation qualification design](../belief-world-evals/conversation-qualification.design.plan.md) and [implementation](../belief-world-evals/conversation-qualification.implementation.plan.md)
- Canonical inputs: `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`, the frozen Vineyard history, reference, and current Luna and Stanza reports
- Expected outputs: [design](../../design/vineyard_graph_construction.md), [failure inventory](failure-analysis.md), feasibility evidence, and revision-bound independent design reviews

## Objective and completion contract

Explain every opening miss, each unscored belief, each unknown boundary, and
each branch against the same release of the corpus and both producers. Compare
three viable designs for all failure families. Select and specify a Level 1
design with independently verifiable graph outputs, exact evidence, preserved
authority and unknowns, and no unresolved validated P1/P2 finding after review.
Run no live calls, product changes, alternate worlds, or deployments in this
operation. Release, storage migration, hostile-storage attacks, and harness
integration are deferred.

## Requirements ledger

| ID | Requirement | Source | Acceptance evidence |
| --- | --- | --- | --- |
| VG-01 | Explain every baseline row and separate missing, partly represented, already present semantically, and unscored. | User request and conversation qualification design | 24 nodes, 27 links, 38 facts, five beliefs, seven unknowns, and both branches accounted for against pinned inputs. |
| VG-02 | Compare three feasible designs covering each root cause and recommend one. | User request | Pros, cons, behavior and limitation mapping, and explicit choice. |
| VG-03 | Preserve source, identity, scope, as-of time, and authority boundaries. | Entity extraction and conversation qualification designs | Exact citations, scoped comparisons, causal and permission unknowns, deduplicated origins, no unsupported effects. |
| VG-04 | Define measurable direct replay and incremental acceptance with independent scoring. | World eval design and user-reviewed readiness bar | Deterministic and native evidence distinguished. Two branches and incident controls, full denominators and transparent scoring. |
| VG-05 | Review the frozen design and converge on validated product findings. | User request and workflow contract | Three independent lanes, reconciliation, fixes, final review outcome and immutable report. |

## Scope and invariants

Scope is read-only entity extraction and the authorized in-memory replay
consumer. Preserve the main working tree and experiment on a clean recovery
baseline. Source text, reference, split assignment, fixtures, and signed-record
effects are frozen for diagnosis. Governing documents retain precedence over
this prototype proposal. External credentials and access are unnecessary for
the design. The intended-scope gate is the present direct-class Vineyard
incident. No conclusion about production, language breadth, or release parity
follows from it.

## Existing system and feasibility

The native CLI selects the Vineyard composition, sets caller input permissions
and the proof pack, and uses one read-only extraction result per delivery.
Replay owns authorized graph admission. The final proposal will preserve those
entrypoints and the chain of authority. No provider arguments, persisted
schemas, CI jobs, generated registries, or workflow pins change in this design
operation. See the [design](../../design/vineyard_graph_construction.md) for the
proposed bindings and downstream changes and [failure inventory](failure-analysis.md)
for exact baseline and diagnostics.

## Delegation and evidence ledger

| Work | Role | Output | Status |
| --- | --- | --- | --- |
| Literal and belief misses | Read-only evidence audit | Fact and belief rows for failure inventory | Integrated |
| Identity and relationship misses | Read-only evidence audit | Entity and directed link rows, unknowns | Integrated |
| Architecture and alternatives | Read-only mapper | Existing and intended entrypoint trace and feasibility constraints | Integrated |
| Draft and reconciliation | Coordinator, sole writer | Canonical design, analysis and WorkPlans | Active |

## Identity and changed surfaces

The design, analysis, and review documents use behavioral names. VG identifiers
are traceability values in planning and review tables only. Runtime input and
output type/field names proposed for implementation will be classified in the
canonical document. The frozen candidate changes documentation only. Pinned
reports are local evidence with recorded digests and no new operational or CI
claim.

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
