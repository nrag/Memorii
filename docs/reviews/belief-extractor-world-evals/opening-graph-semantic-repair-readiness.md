# Design Review: Opening graph semantic repairs

## Review Metadata

- Review ID: opening-graph-semantic-repair-readiness
- Review mode: full, Level 1 restored source semantics
- Review outcome: Changes required
- Opening design SHA-256: 6411fbec850cb1e167edbed612999b9a31aa3553c829d8086e6b0273adeebe99
- Meridian fixture SHA-256: b721b7bdf37f3da68b1f654aa3bef7e3ad4be0bc1c2b4528d284bc9ef7b554db
- Larkspur fixture SHA-256: 952c650a71f6ed75a582d247dc193b8737791d456f62a9eb2c35864704f23687
- Harborlight fixture SHA-256: ff8626ffc1a62a52873f6a2639876ab18ef4b47a3db4a7115c7d671eaa701718
- Incident rubric SHA-256: 686b82000c8992c83c532cffcdb5582e4d6283e3c0152c5f5efe11e699752bbe
- Preflight SHA-256: b029378e7bd9f01bbb458eb81e2c4c0710928742440e5e669fb4a970a5dc4025
- Design WorkPlan pre-closure SHA-256: add1d5db9643f49ce0a3f53421c84311ea280c8b4fa8932f60271e4ba82d5ca3
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de
- Review date: 2026-12-06 Pacific
- Reviewers: spec, correctness and verification lanes, all read-only
- Included scope: data and authoring semantics, bounded projection, rubric and local witnesses
- Excluded scope: product runtime, full replay, provider quality, incident execution and release

## Executive Assessment

All three prior coverage families are now populated. A bounded clause-force and citation issue remains in the newly introduced examples.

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
| GSC-01 Source force and provenance | Both languages, actor vs authority, exact time, observed versus inferred scope | One bounded conformance change |
| GSC-02 Decision coverage | Actual typed access/approval/dispatch and explicit negative facts | Substantive coverage present; precise gate attribution required |
| GSC-03 Earlier history and organization | Prior outcomes, intervening requests, holds, and direct ownership versus inferred team links | Present; some original observation vs action details need narrowing |
| GSC-04 Verification and projection | Exact source/request identity, fail-closed fixtures, dependent sources and exact decision evidence | Deterministic witness reproduced |

## Contract And Evidence Boundaries

The expressive fixture marks conditional, reported, historical and
unqualified assertions separately. Declared evidence uses in-prefix
bilingual deliveries. Projection checks are fixture diagnostics and
confer no product state or external authority.

## Confirmed Findings

### DREV-001: Authored scope and modality still exceed some repaired source clauses

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Source evidence and lifecycle conformance, tier 1
- Affected scenario and prevalence evidence: Each of the three newly repaired opening snapshots and two incident-critical authority gates.
- Design location: Revised team, access, setup, revision, and work evidence in the opening fixture data.
- Governing source or requirement: GSC-01 and GSC-02, exact source force, scope and time.
- Expected behavior: Preserve actor, scoped circumstance, stage, suggestion versus action, and exact origin.
- Design behavior: Rio was credited with Inez's policy. Earlier Adler reports appeared current. Larkspur used an English-specific retailer qualifier and an optional traceability action as an instruction. Harborlight claimed Alex uploaded photos, treated office capacity as action, treated a planned list as present, and made a date denial broader than its source. Team-owner rows copied identical citations.
- Evidence: The independent cohort matched the initial freeze and read the cited EN/ES source phrases. Exact preflight ran successfully, confirming its structural limitations.
- Impact: A scorer or recommendation can select a stronger statement or stale authorization despite correct source extraction.
- Root invariant or contract boundary: Decision-visible semantic fields must express neither more force nor broader scope than the delivered source.
- Equivalence class and adjacent bypasses inspected: Actual access versus capacity and policy, current versus elapsed visit, option versus instruction, report versus act, planned document versus existing artifact, date refusal versus assignment refusal, same-origin duplicate citations.
- Positive behavior that must remain valid: Preserve sourced work gates, historical record values, stable local identity, source cut and unknown checks.
- Recommended invariant-level resolution: Narrow semantic relation wording, hard facts, time view and independent citations at one authoring boundary. Extend the existing deterministic witness over the exact repaired families.
- Verification needed: Revised source-force fields peer-checked and regression assertions executed; both inherited closure/withholding and new negative mutations pass.
- Evidence maturity affected: Authored fixture and deterministic stage; product runtime quality unmeasured.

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

111 source pairs, 62 nodes, 251 claims, 19 withheld rules and 15 mutations. The existing direct extractor suite returned 124 passes. These checks are not a full world replay.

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

Resolve the one grouped source-force finding in a single bounded authoring round and re-review the exact revised freeze.

## Non-Blocking Follow-Ups

Implement and verify the actual source compiler, replay and decision
eval separately against the frozen authored targets.

## Final Outcome

Changes required on the identified Level 1 freeze.

## Review Limitations

Read-only authored semantic review and local witnesses. Actual extractor-to-decision execution and product authority enforcement remain unverified.
