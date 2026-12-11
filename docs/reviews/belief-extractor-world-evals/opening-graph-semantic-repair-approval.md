# Design Review: Opening graph semantic repairs

## Review Metadata

- Review ID: opening-graph-semantic-repair-approval
- Review mode: full, Level 1 restored source semantics
- Review outcome: Approved
- Opening design SHA-256: d71ed7cbc455517612b18a646de8e3a8b9edce1cad133a49057ca5d6e9f3f1c4
- Meridian fixture SHA-256: 942ef69811bb7371cdda9bc41d152a5ce502aee3a395a42a61633a12cc99ccbc
- Larkspur fixture SHA-256: ce989d1a5b2ef9087b67abaaa0529f1e7626fe781480ff894de2f65d4807ac5a
- Harborlight fixture SHA-256: 4e66d55ad2e6217bdb4ffb7a16dce1fc5a03c7a64ee72fb4601616ab7c0db43e
- Incident rubric SHA-256: 02174aa766f6422cb411dc3b02bb833ef1efd0da499f04e38291119a02ada446
- Preflight SHA-256: 07c041494819fc95be359a52c4fbfd459ea42c81c6366461c984343bf8640006
- Design WorkPlan pre-closure SHA-256: 39c82f353b205175f9abe98a912a81b5088fcce87829a306e8505335ea5037d4
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de
- Review date: 2026-12-06 Pacific
- Reviewers: spec, correctness and verification lanes, all read-only
- Included scope: data and authoring semantics, bounded projection, rubric and local witnesses
- Excluded scope: product runtime, full replay, provider quality, incident execution and release

## Executive Assessment

Three independent lanes approved the semantic repair at Level 1. They rechecked the final bounded wording corrections, including the distinction between W-9's need for confirmation and an actual approved visit.

## Governing Sources

[Original semantic audit](opening-graph-source-coverage.md),
[opening graph contract](../../design/belief_extractor_incident_graphs.md),
[design WorkPlan](../../work/belief-world-graph-semantics/design.plan.md),
[entity extractor](../../design/entity_extraction_pipeline.md),
[bilingual history](../../design/belief_extractor_world_histories.md),
and [world catalog](../../design/belief_extractor_worlds.md).

## Independently Reconstructed Requirements

| Requirement | Review proof | Disposition |
| --- | --- | --- |
| GSC-01 Source force and provenance | Both languages, actor vs authority, exact time, observed versus inferred scope | Approved |
| GSC-02 Decision coverage | Actual typed access/approval/dispatch and explicit negative facts | Approved |
| GSC-03 Earlier history and organization | Prior outcomes, intervening requests, holds, and direct ownership versus inferred team links | Approved |
| GSC-04 Verification and projection | Exact source/request identity, fail-closed fixtures, dependent sources and exact decision evidence | Deterministically verified within authoring scope |

## Contract And Evidence Boundaries

The expressive fixture marks conditional, reported, historical and
unqualified assertions separately. Declared evidence uses in-prefix
bilingual deliveries. Projection checks are fixture diagnostics and
confer no product state or external authority.

## Confirmed Findings

The [targeted semantic audit](opening-graph-source-coverage.md) and the
[initial re-review](opening-graph-semantic-repair-readiness.md) remain
bound to their earlier freezes. Confirmed final resolution:

| Prior finding | Verified resolution |
| --- | --- |
| Source grounding | Scope and authority reflect their actors and exact evidence. C-6 remains Thursday at nine. L-5 signs the setup check. Source reports preserve who made and documented them. |
| Missing decision gates | The graph and rubric now carry fresh written access and test requirements, artwork/availability and pickup prerequisites, and the separate Harborlight dispatch, permit and access checks. Date-specific evidence remains date-specific. |
| Historical states and relationships | Each graph retains early workflow states and actual handoffs, covers the prior uncited source pairs, and distinguishes explicit ownership from team membership. |
| Initial re-review source-force cluster | Inez's instruction and Rio's approval authority are separate, the historical Adler confirmation is from Samir, Larkspur's option and allocation match their evidence, W-9's list is planned, and each claim contains each exact source/span once. |

No changes-required findings remain under the stated Level 1 review.

## Requirements Coverage

Coverage refers to semantic repair of this development slice. All
111 pre-incident bilingual pairs have evidence references. A
reference count is a custody check, with semantic coverage reviewed
against source clauses. The original histories and decision prompts
retain their exact identities.

## Architecture And Feasibility

The authored snapshots use the existing open graph shape, explicit
provenance and a conditional fixture modality. Local verification
awaits no new runtime component. The actual scorer, admission and
decision evaluator are separate implementation work.

## Failure, Security, And Operations

The exact prior hidden-source ablations, scope/cursor guards and
withheld effects remain documented. Related story events, copied
sources and reports cannot manufacture qualifying authority.

## Verification And Evidence Maturity

Exact preflight verified 111 pre-cut bilingual delivery pairs, 62 nodes, 251 claims, and 19 withheld effects. It rejected all 23 deliberate mutations and retained all three dependency ablations. All 124 existing direct-class tests passed. Original histories, catalog and decision requests match their former hashes.

## Risk Register

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Statement is stronger than its evidence | False replay or decision credit | Preserve modality, speaker and scope. Review exact clauses. |
| Citation inflation | Evidence is counted twice | Reject same-record exact duplicate references and retain source origin binding. |
| Structural verification is confused with live evaluation | Incorrect quality claim | Disclose full runtime evidence as separate and outstanding. |

## Rejected Or Consolidated Findings

Related occurrence, action, source and modality issues are grouped.
The audit has no demonstrated P1/P2 defect in a running product path.

## Required Changes Before Approval

None for the exact final Level 1 authored freeze.

## Non-Blocking Follow-Ups

Implement and verify the actual source compiler, replay and decision
eval separately against the frozen authored targets.

## Final Outcome

Approved on the identified Level 1 freeze.

## Review Limitations

Authoring semantics, inherited local direct-class behavior and projection witness are verified in this scope. Full graph replay, fixture admission, scorer behavior, and incident decision execution remain unverified.
