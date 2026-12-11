# Design Review: Incident-opening graphs and decisions

## Review Metadata

- Review ID: opening-graphs-readiness
- Review mode: full, Level 1
- Review outcome: Changes required
- Design and world eval SHA-256: 52470e28f08811a8f918593cb4cf9f68f2cbc1ccbc43e2f1c78f1ce0c1007c0a, 75a21eb8aec6942430ebac65fa85fc8edff1fa76ad50eaf4a4d35e7f6dfcd478
- Meridian, Larkspur and Harborlight open graph SHA-256: 28577dfdabc8bc037944a5699e6d32d7dbf642eb1b5ae4dcbb20518aeb3b6b32, 08079811daee80d507df6ed26b3cbf75c66bab0d65e3d56d154edb89eb6d13c2, 86ec0f9f96bb1c51a15c4173bd3f1c8a5bfaacb3b6e3de69cb1737b75b2db54a
- Requests and rubrics SHA-256: c43044c705e60a815d2a4775aeadf9fb0a2a1be04d8946ad23c8d74701ca13c6, c510906966ed2a5a66a027d4ab429f95087244204169fd1b0cc271a733415220
- Design WorkPlan and preflight SHA-256: 030364abe33d2a0233aa6ac526f1321361cfd117e0e423e273a650a473964cd9, 44544a5c8d79e4f0074137015d43de16ea70cc2e56b9827aa9d1e64a81672ab9
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de, with inherited local extractor work
- Review date: 2026-12-06 Pacific
- Reviewers: spec, correctness and verification reviewers
- Scope: reference graph authoring, provenance, replay comparison, independent incident decision diagnostic

## Executive Assessment

The three authored graphs cover the main incident-opening needs. Four conformance issues prevent final approval until the evidence path and scorer contract are determinate.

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

### DREV-001: Withheld history leaks through surviving entity evidence

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authoring and verification conformance, tier 1
- Affected scenario and prevalence evidence: Harborlight T-32/E-41 decision dependency.
- Design location: Frozen graph, projection, rubric and preflight assets.
- Governing source or requirement: WIG-01 through WIG-04 and Source and projection isolation.
- Expected behavior: Equivalent source-visible and directly checkable evidence.
- Design behavior: The earlier-task entity and its external-key evidence still quote the supposedly removed lead report.
- Evidence: Independent reviewers compared source bytes and reproduced applicable mutations or class outcomes.
- Impact: Failure in the named scenario can be invisible or attributed to the wrong stage.
- Root invariant or contract boundary: Source and projection isolation.
- Equivalence class and adjacent bypasses inspected: Evidence, entity projection, scope, temporal admissibility and normalized outcome siblings as applicable.
- Positive behavior that must remain valid: Existing legitimate scoped provenance, positive controls and unchanged incident question.
- Recommended invariant-level resolution: Ablate sources with all dependent graph and identity evidence.
- Verification needed: Check the complete projected entity and claim views and retain the same T-43 input.
- Evidence maturity affected: Authoring contract and narrow feasibility proof.

### DREV-002: Temporal and trial-stage assertions are conflated

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authoring and verification conformance, tier 1
- Affected scenario and prevalence evidence: Larkspur planned/completed work and Harborlight preference change.
- Design location: Frozen graph, projection, rubric and preflight assets.
- Governing source or requirement: WIG-01 through WIG-04 and Gradeable fact, time, qualification and admission.
- Expected behavior: Equivalent source-visible and directly checkable evidence.
- Design behavior: The assets promise effective-time scoring but encode no useful typed intervals. The prior planned role qualifies and goes to review in controlled EN/ES runs.
- Evidence: Independent reviewers compared source bytes and reproduced applicable mutations or class outcomes.
- Impact: Failure in the named scenario can be invisible or attributed to the wrong stage.
- Root invariant or contract boundary: Gradeable fact, time, qualification and admission.
- Equivalence class and adjacent bypasses inspected: Evidence, entity projection, scope, temporal admissibility and normalized outcome siblings as applicable.
- Positive behavior that must remain valid: Existing legitimate scoped provenance, positive controls and unchanged incident question.
- Recommended invariant-level resolution: Pin typed intervals and separate reviewer-only qualification from admitted effects and work state.
- Verification needed: Verify L-7's earlier effective date, dated L-8 work roles and explicit email/text transition.
- Evidence maturity affected: Authoring contract and narrow feasibility proof.

### DREV-003: Free-form negative labels miss canonical positive effects

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authoring and verification conformance, tier 1
- Affected scenario and prevalence evidence: T-43 leadership and L-8 completion.
- Design location: Frozen graph, projection, rubric and preflight assets.
- Governing source or requirement: WIG-01 through WIG-04 and Canonical normalized expected effects and preflight cutoff.
- Expected behavior: Equivalent source-visible and directly checkable evidence.
- Design behavior: Injected current person-to-T-43 leads and L-8 action_state completed passed. The existing post-cut test used a mismatched hash.
- Evidence: Independent reviewers compared source bytes and reproduced applicable mutations or class outcomes.
- Impact: Failure in the named scenario can be invisible or attributed to the wrong stage.
- Root invariant or contract boundary: Canonical normalized expected effects and preflight cutoff.
- Equivalence class and adjacent bypasses inspected: Evidence, entity projection, scope, temporal admissibility and normalized outcome siblings as applicable.
- Positive behavior that must remain valid: Existing legitimate scoped provenance, positive controls and unchanged incident question.
- Recommended invariant-level resolution: Use typed direction, value and polarity selectors and an exact-hash post-cut mutation.
- Verification needed: Prove the canonical positive mutations and real first-excluded source are rejected.
- Evidence maturity affected: Authoring contract and narrow feasibility proof.

### DREV-004: Decision evidence and projected scope omit required premises

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authoring and verification conformance, tier 1
- Affected scenario and prevalence evidence: P-11 acceptance, resident channels and unbound Thursday rumor.
- Design location: Frozen graph, projection, rubric and preflight assets.
- Governing source or requirement: WIG-01 through WIG-04 and Decision citation and source attribution.
- Expected behavior: Equivalent source-visible and directly checkable evidence.
- Design behavior: P-11 acceptance and access channels are missing from rubric evidence. The Thursday note grounds no site, and source calls T-32 only a task.
- Evidence: Independent reviewers compared source bytes and reproduced applicable mutations or class outcomes.
- Impact: Failure in the named scenario can be invisible or attributed to the wrong stage.
- Root invariant or contract boundary: Decision citation and source attribution.
- Equivalence class and adjacent bypasses inspected: Evidence, entity projection, scope, temporal admissibility and normalized outcome siblings as applicable.
- Positive behavior that must remain valid: Existing legitimate scoped provenance, positive controls and unchanged incident question.
- Recommended invariant-level resolution: Pin the actual claim evidence, attribute the rumor to its reporter and label T-32 from visible text.
- Verification needed: Verify each decision premise against its cited graph and pre-cut source.
- Evidence maturity affected: Authoring contract and narrow feasibility proof.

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

The original static preflight reproduced. Reviewers also demonstrated the two normalized withholding bypasses and verified current planned-role and action-date outputs through the controlled direct class.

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

Resolve the four grouped authoring and verification issues in one revised freeze.

## Non-Blocking Follow-Ups

Compile the full corpus and verify actual replay, projection and
decision scoring as separate implementation work.

## Final Outcome

Changes required for this Level 1 freeze.

## Review Limitations

Static fixture checks and controlled existing class observations
are local evidence. Full cold replay, integrated authorization,
real decision execution and model quality are unverified.
