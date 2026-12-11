# Reconstruct each business from a cold message history

- Work ID: belief-world-cold-start
- Work type: design
- Delivery fidelity: 1, direct class and in-memory eval design
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Connected business worlds](../belief-business-worlds/design.plan.md)
- Related WorkPlans: [Review](design-review.plan.md)
- Canonical inputs: [World eval contract](../../design/belief_extractor_world_evals.md), [world catalog](../../design/belief_extractor_worlds.md), [cold-start messages](../../design/belief_extractor_world_histories.md), [extractor](../../design/entity_extraction_pipeline.md) and the user's cold-start feedback
- Expected outputs: grounded prior histories, pre-incident checkpoints, direct-class feasibility witness, and independent design disposition

## Objective and scope

The frozen business worlds had 38 bilingual mainline delivery pairs and
one companion pair. They described the companies but offered little
source evidence before the incidents. Create visible histories for
the company, people and working practices, then reconstruct them from
empty. Supersede the sparse-prefix design in these documents while
preserving the exact original incident messages and targets. The
three businesses and all descendants stay in development. No new
runtime predicates, benchmark scoring code, provider usage, storage,
agent integration or CI changes.

Base checkout is `extraction_evals` at
`5397b2f49f72cfb5eec845d3c78bd3b5767834de` with existing local extractor
work. The previous contract/design digest was
`624979ffc0003629863e7d4e6012b5f81cdd750c9e398c2c213b27cda3c029df`, and the
previous world catalog digest was
`c37cf08a1c67f1b8bab14cc7e898c5f3ea7627855464dafc9018d250a8b8f8aa`.
Their earlier approval applies to its exact prior freeze.

## Requirements and verification

| ID | Source and requirement | Proof at design fidelity and later contract |
| --- | --- | --- |
| BWH-01 | User. Supply enough genuine source history to reconstruct world parameters before emerging work. | 31 Meridian, 31 Larkspur, 31 Harborlight pre-incident delivery pairs. Each has dated role statements, scoped preferences and quality criteria, explicit business/customer constraints, observable earlier work and recurring collaboration. Audit checkpoint evidence and residual unknowns rather than accepting note count as proof. |
| BWH-02 | User and prior eval contract. Grade actual cold reconstruction and subsequent scoped use without seeding hidden profiles. | Company/team, working practices, and previous-work checkpoints per language. Controlled T-11, L-5 and T-29 add/attach/omitted-add witness carries actual proposal evidence into a tiny scoped reader. Future runner checks richer candidate, qualification, admitted graph and intended miss separately. |
| BWH-03 | Prior reviewed design. Preserve the same-message controls and family holdouts as the histories expand. | Every exact original paired message is unchanged. New prelude has no T-14 or E-28, L-8, T-43 or E-41 authored runtime assertions. Recurring related objects are allowed. Review raw source and exact discriminator data. Suppress or report genuinely confounded branch histories. |
| BWH-04 | Extractor, event and oracle contracts. Keep source authority, actual observed collaboration, current and earlier beliefs, commitments and scope distinct. | Trace operational proof states through separate authority and arrival time. Aim for a preference change with a bounded prior and successor. Entity linking, source-bound candidate, qualified assessment and admission remain separate. Exercise hidden profile, copied evidence, wrong same-name scope and old-occurrence leakage mutations in implementation. |

## Authority, trigger and feasibility

| Surface | Owner and evidence |
| --- | --- |
| Authoring documents | World catalog, cold histories and design are human-readable. Dated rows specify the source sequence and literal content. Private expected columns, checkpoint prose and cast profiles never become source inputs or roles. |
| Runtime composition | Existing direct read-only extractor and typed reader boundary are unchanged. Fixture compiler and consumer remain future evaluator implementations. The read-only probe uses existing test SDK/scope and a narrowly projected accepted ADD to simulate a reader for one later source. No production trigger or durable write is added. |
| Dataset identity | Family, language, story/source identities and behavioral occurrence refs inherited from the parent. Artifacts retain one split per family. Requirement IDs, evidence notes and SHA digests are test metadata. No package manifest, generated data, parser, workflow pin or aggregate is changed. |
| Exact evidence | [Cold-start controlled witness](controlled-probe.md) reruns the selected older messages with real class and a small reader. Separate future executable proofs cover full history, scope, compiled fixtures and nontrivial belief updates. Earlier scenario witness is rerun separately against preserved incident text. |

Alternatives considered: adding more isolated incidents would test
breadth with no cold prior, while seeding role/preferences from the
cast would make early recall circular. Authored prior messages expose
the real first sighting, authority, lifecycle, revision and source.
Richer observed facts may remain candidates until the qualifier
supports them. Do not broaden product policy to satisfy a fixture.

## Failure and evidence limits

Check full literal incident corpus preservation, no early crossover of
withheld keys, chapter chronological ordering per company, source-row
uniqueness, EN/ES alignment and explicit model-visible versus private
fields. Check that disabling the later read cannot satisfy the qualified
bootstraps, and that transferring the old proof, access or assignment
would fail its scoped checkpoint. Evidence is local controlled class
feasibility. Exact source offsets and structured label review, episode
duration and live accuracy remain implementation evidence. No migration,
production cutover, release gate or rollback is introduced.

## Review evidence

The initial [immutable full review](../../reviews/belief-extractor-world-evals/cold-start-business-histories-readiness.md)
confirmed two conformance findings. One bounded revision aligns
actionable bilingual claims, publishes a buyer's prior direct approval
and exact sourced copy with explicit fallback conditions, adds a
per-employee evidence crosswalk, and clarifies the stable E-28 absence
check. The previous incident message bytes are unchanged. The
cold-start and original incident controlled probes reproduced. All
124 existing direct extractor tests passed.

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
