# Author incident-opening reference graphs

- Work ID: belief-world-incident-graphs
- Work type: design
- Delivery fidelity: 1, development fixtures for direct extraction and decision evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [World cold-start history](../belief-world-cold-start/design.plan.md)
- Related WorkPlans: [Connected business worlds](../belief-business-worlds/design.plan.md), [Opening graph review](design-review.plan.md)
- Canonical inputs: [World eval design](../../design/belief_extractor_world_evals.md), [authored worlds](../../design/belief_extractor_worlds.md), [source histories](../../design/belief_extractor_world_histories.md), [read-only extractor](../../design/entity_extraction_pipeline.md), [read-time decision prototype](../../design/memory_from_observations.md) and the user's replay/incident decision request
- Expected outputs: one source-bound opening graph per world, one separate decision case per world, and a reviewed projection and scoring contract

## Objective and scope

Freeze an independently authored, evidence-backed target graph at the
last pre-incident delivery in each existing world. Give cold replay a
concrete comparison target and let a separate read-only decision eval
compare a reviewed reference view with a view actually rebuilt from the
prefix. Both worlds' language realizations share the semantic target and
supply their own source ranges. The entire family stays in development.
The design does not extend product qualification, public endpoints,
persistence, execution authority, or agent integrations.

Base checkout `extraction_evals` at
`5397b2f49f72cfb5eec845d3c78bd3b5767834de` with existing local extractor
work. Previous world eval design was
`2d473a6b109c6b875e0c8def57e25c22a9db7f0f2f4cc6497d643362a0357a11`.
World catalog and history digests are
`1b4ac6bb40ccd5cdd6c04b4db1788e33884e8d874f27f73876e9fa7787344fc7`
and `b56eccfbdf1c8158afef33aa70ea59a5957123bc65c3e1696d068188858c11ca`.

## Requirements and proof

| ID | Source and requirement | Discriminating acceptance |
| --- | --- | --- |
| WIG-01 | User. Author the graph that should be known as each incident opens. | Three scoped graphs freeze before the first incident delivery. Cover employees and practice, project entities, applied current and earlier evidence and explicit withheld state. All evidence resolves within the language's delivered prefix. |
| WIG-02 | User and inherited cold replay. Compare replay to the independently authored graph. | Start empty. Align identities from visible keys and evidence, and compare typed directed facts, modality, history and source. Separate supported class expectations, richer reference target and raw context. Unknowns and extra relevant edges must fail independently. |
| WIG-03 | User. Use the graph to run incident decision making. | Give an unchanged new incident and question to a read-only evaluator twice with equivalent projections: reviewed reference state and actual replay state. Score the same expected decisions and cited premises, without transmitting rubrics or future bytes. |
| WIG-04 | Prior authorization and oracle invariants. Avoid scope leakage and invented authority. | Mutate withheld states, after-cut evidence, cross-scope nodes and missing prerequisites. The view only exposes eligible graph facts and scoped attributed context. A reference answer cannot become a product write or certify production behavior. |

## Boundaries and verification

The design follows the existing read-only typed extractor and the existing
read-time decision principle. A full-world replay runner and downstream
decision interpreter remain explicit implementation work. These assets are
evaluators' declarative inputs and never seed the primary replay. The
decision reference view is a development diagnostic with an allowlisted
projection, not a product retrieval result. Fixture IDs name business
worlds, entities, predicates, evidence occurrences and tasks, and never
WorkPlan IDs. Reuse the published source catalogs and date/speaker keys.
No generated runtime inputs, workflows, manifests or public endpoints
exist until their separate implementation.

Check every local graph source against the actual authored pre-incident
delivery and exact EN/ES text. Reject duplicate or dangling entity IDs,
foreign scopes, invalid literals/spans, references to the first or a
future incident, and unsupported unknown promotion. Audit decision
questions separately from private labels. Show representative structural
mutations and a reduced reference projection with no hidden data.

## Recorded evidence

The graph design and five JSON files cover 54 entities, 137 claims, 19
withheld assertions, 83 referenced deliveries and three bilingual
incident questions. The [preflight](graph-preflight.md) binds source
bytes to both language realizations, validates the typed fixture shape,
and tests eight failure mutations, closed ablations and private annotation invariance.
This is a design/authoring probe, not an extractor or decision run.

The first cohort identified gaps in effective time, qualification
versus admission, canonical negative matching, reachability of
ablated entity citations, and decision citation coverage. The revised
authoring resolves these in one batch. A compiled reader and real
decision runner remain future work.

## Outcome

Approved at Level 1 by all three independent reviewers after one
bounded authoring revision. The
[initial review](../../reviews/belief-extractor-world-evals/opening-graphs-readiness.md)
retains earlier findings. The [final approval](../../reviews/belief-extractor-world-evals/opening-graphs-approval.md)
pins the complete revised asset set and the pre-closeout WorkPlan.
The closure note changes no reviewed requirement.

All three worlds now have pre-incident reference snapshots and
separate request/rubric assets. The exact preflight passed for 54
entity nodes, 137 propositions, 19 withheld checks and 83 source
selectors. Eight invalid cases were rejected. No original narrative
message bytes or runtime code changed. Evidence covers fixture
authoring and a scoped projection demonstration. Full ordered
reconstruction, grant-bound read views, actual incident decisions and
decision scoring remain future implementation evidence.

## Next action

None. This WorkPlan is closed.
