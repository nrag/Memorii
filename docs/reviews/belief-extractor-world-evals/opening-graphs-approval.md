# Design Review: Incident-opening graphs and decisions

## Review Metadata

- Review ID: opening-graphs-approval
- Review mode: full, Level 1
- Review outcome: Approved
- Design and world eval SHA-256: 6d8fdfd584eeb8ab5b5e879695b045e5c07f97d05dec51ac9c7045e924ca1d3c, 75a21eb8aec6942430ebac65fa85fc8edff1fa76ad50eaf4a4d35e7f6dfcd478
- Meridian, Larkspur and Harborlight open graph SHA-256: 47eee78b628fa2dfae86f623ad5bbafe1e6032812dd15f0ff3fbfc95f2f35bc7, 0a230dfd7d2074685ad7f92affb6c5ba65a21a2c480a085046be02b611e71ada, 3f3b8314e2b42205f33d44c5f20072dde7d9d683a0300c4a64a953f9319493e6
- Requests and rubrics SHA-256: c43044c705e60a815d2a4775aeadf9fb0a2a1be04d8946ad23c8d74701ca13c6, 4eaef149e5e7dc979699cde3453d8edfc3631f3504aa9dad3f85ff3ee7febe64
- Design WorkPlan and preflight SHA-256: 79278cd6f3e60fb32e5bff8d22654294ba0e2276e369fce3f09f7e50dc76e351, f0845a7ffff7583815e9443f03843687390c6b9aa11bfe34f37e2d7d393323cd
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de, with inherited local extractor work
- Review date: 2026-12-06 Pacific
- Reviewers: spec, correctness and verification reviewers
- Scope: reference graph authoring, provenance, replay comparison, independent incident decision diagnostic

## Executive Assessment

All three independent reviewers approved the revised Level 1 graph and decision contract. Each dataset now has a pre-incident, bilingual-source-aligned graph, a fixed incoming request and a separate private decision rubric.

## Governing Sources

[Opening graph design](../../design/belief_extractor_incident_graphs.md),
[world eval contract](../../design/belief_extractor_world_evals.md),
[extractor contract](../../design/entity_extraction_pipeline.md),
[read-time decision design](../../design/memory_from_observations.md),
[event model](../../design/event_model.md),
[oracle boundary](../../design/latent_graph_simulator.md) and
[WorkPlan](../../work/belief-world-incident-graphs/design.plan.md).

## Independently Reconstructed Requirements

| Requirement | Verification contract |
| --- | --- |
| WIG-01 | Three independent reference graphs at pre-incident cut, source-backed in both languages. |
| WIG-02 | Score actual cold graph separately by identity, fact, qualification, admission, time and scope. |
| WIG-03 | Same scenario intake, recommendation and score on reference and actual replay projections; remove the support in a controlled arm. |
| WIG-04 | Never seed replay, expose withheld state, infer authority, transfer scope or execute work from a decision. |

## Contract And Evidence Boundaries

Graph authoring fixtures and decision rubrics are evaluator data.
Projection is a separate read-only diagnostic and product storage,
execution and solver ownership remain untouched. Preserve exact
message envelopes, ordered visibility and effective time.

## Confirmed Findings

The [initial review](opening-graphs-readiness.md) retains its exact baseline.

| Finding | Verified resolution |
| --- | --- |
| DREV-001 | Complete source-group deletion removes dependent claims, citations, nodes and stable keys from the sample projection. Harborlight's independently sourced Alex profile and incoming T-43 message survive. |
| DREV-002 | Explicit half-open calendar-day and receipt-bound intervals, with unknown precision where appropriate. Larkspur planned work state, qualified review and booking are separate. |
| DREV-003 | Normalized typed patterns reject early T-43 leadership and false L-8 completion. Valid-hash post-cut bytes still fail visibility. |
| DREV-004 | The rubrics point to customer acceptance and access channel evidence. The Thursday report stays unbound and is attributed to Brooks; T-32 naming is source-grounded. |

No open conformance findings at Level 1.

## Requirements Coverage

The starter worlds include a graph, fixed decision request and
decision rubric each. The evidence distinguishes authored scope and
static preflight from an implemented runner.

## Architecture And Feasibility

Typed fixture artifacts can be validated against delivered source
bytes with the standard library. Controlled underlying extractor
cases inform the expected qualification and temporal forms. Full
world replay and decision projection remain future implementations.

## Failure, Security, And Operations

Isolation includes authorization, incident visibility, copied sources,
held prior inputs, structural claims and independent decision scoring.
No runtime permission or product write is added.

## Verification And Evidence Maturity

The exact preflight independently reproduced 54 entity nodes, 137 propositions, 19 withheld checks, 83 source selectors, and three aligned bilingual decision cases. Eight mutations were rejected. The sample projection retained eligible literals and proved the absence of withheld sources through both entity and claim citations. Full typed replay, grant-bound projection, decision execution and decision quality were not tested.

## Risk Register

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Prior evidence survives ablation through another path | Invalid decision dependency | Prune complete dependent source graph and verify entity and claim citations. |
| Evidence is visible but current trial cannot admit it | Integrated decision loses useful context | Score evidence, qualification, admission and justified abstention separately. |
| Comparison is mistakenly presented as production quality | Invalid readiness claim | Disclose authored and preflight evidence limits. |

## Rejected Or Consolidated Findings

The timing, qualification and negative checks are fixture and
scoring issues at Level 1. The review established no P1/P2 product
defect and does not invent a production release requirement.

## Required Changes Before Approval

None for the exact final freeze.

## Non-Blocking Follow-Ups

Compile the full corpus and verify actual replay, projection and
decision scoring as separate implementation work.

## Final Outcome

Approved for this Level 1 freeze.

## Review Limitations

Static fixture checks and controlled existing class observations
are local evidence. Full cold replay, integrated authorization,
real decision execution and model quality are unverified.
