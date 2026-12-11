# Design Review: World-based belief extractor evals

## Review Metadata

- Review ID: history-and-revision-readiness
- Review mode: full
- Review outcome: Changes required
- Design path: docs/design/belief_extractor_world_evals.md
- Design baseline: 0ad9864677fe23e5f0f8ffa8eb8ce05387168cc0fe66f4070d3dee012346971b
- Design WorkPlan baseline: 14ffbc06bb88783f6b6bd61db269ce4c8b2c1d8621672910ec6d4c6a28fe3854
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with prior local extractor changes
- Review date: 2026-12-07
- Reviewers: world_discriminator_spec_auditor, world_discriminator_correctness_reviewer, world_discriminator_test_reviewer
- Included scope: Level 1 direct-class world eval contract, new discriminators and existing boundary compatibility
- Excluded scope: storage, Hermes, live quality and release certification

## Executive Assessment

The rationale and paired lane design are testable. Three conformance issues
in the fixture boundary and one maturity action require closure.

## Governing Sources

[Approved baseline WorkPlan](../../work/belief-world-evals/design.plan.md),
[extractor](../../design/entity_extraction_pipeline.md),
[temporal retrieval](../../design/semantic_temporal_retrieval.md),
and [event ordering](../../design/event_model.md).
Prior art motivates case selection. It grants no fixture authority.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| Learned history must change outcomes | User and context-dependence prior art | Complete | Same message under distinct prefixes; ablation and onset scored | Controlled real class, future paired runner | Specified |
| Effective time and knowledge position must survive corrections | User, event ordering, temporal contract | Partial | Handoff versus revision; equal-time prefix cuts remain distinguishable | Two-clock witness and future mutations | Changes required |
| Pending dispute can be inspected later | User and extractor review boundary | Partial | Exact pair survives neutral turn, closes on eligible interval and target | Real projection probes and future fixture | Changes required |
| Replay cannot alter trusted source identity | Source authority and previous reviewed design | Partial | Changed permanent metadata denied, identical envelope may retry | EN/ES actor substitution; future consumer tests | Changes required |
| Stage/split provenance is sufficient | User and simulator contract | Complete | Separate stages, training-only starter families | Audit and future scorer | Specified |

## Contract And Evidence Boundaries

Runtime and scorer have separate inputs. Design findings concern the fixture
consumer, later read, and evidence tracking. The direct class probes do not
verify a persistent or production writer.

## Confirmed Findings

### DREV-001: A resolved or nonoverlapping dispute can remain open

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: evaluator lifecycle and verification, usability
- Affected scenario and prevalence evidence: Observatory correction and finite overlap are explicit primary prototype cases.
- Design location: frozen design lines 174–187 and 243–260
- Governing source or requirement: extractor design and BWD-03
- Expected behavior: Later read reflects the exact overlapping evidence pair and actual admission.
- Design behavior: Flat assessment can open a dispute from an admitted correction or imply conflict for the whole new proposal interval.
- Evidence: Controlled EN and ES class returned qualified/correct/disputed and finite prior opposition to an open-ended proposal. The exclusive end control did not oppose the proposal even though its version remained compared.
- Impact: False pending dispute or loss of a different dispute.
- Root invariant or contract boundary: Candidate projection is distinct from pending state and admitted closure.
- Equivalence class and adjacent bypasses inspected: Authorized/stale/unauthorized correction, duplicate sources, disjoint and partial overlap, separate third value, ordinary competing report.
- Positive behavior that must remain valid: Read original dispute and both citations at earlier knowledge position.
- Recommended invariant-level resolution: Materialize eligible bound pairs and intersections and apply exact resolution after admission.
- Verification needed: Exclusive-end and partial-resolution controls, no reopen on same accepted transition, independent competitors retained.
- Evidence maturity affected: Existing class observed; proposed fixture transition was underspecified.

### DREV-002: Equal-time knowledge states need ordered cursor identity

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: temporal verification, usability
- Affected scenario and prevalence evidence: Same timestamp explicitly allowed by the prototype.
- Design location: frozen design lines 113–127 and 243–259
- Governing source or requirement: Event ordering and BWD-02/BWD-03
- Expected behavior: Absent, open and resolved snapshots remain distinct after same-time arrivals.
- Design behavior: Timestamp-only queries cannot reconstruct order from completed fixture state.
- Evidence: An opening and closing at the same timestamp share all declared lookup coordinates.
- Impact: Future evidence can appear in an earlier view or historical disputes cannot be distinguished.
- Root invariant or contract boundary: Knowledge membership is ordered independently of effective time.
- Equivalence class and adjacent bypasses inspected: Equal-time claim or attachment, actual upstream timestamp, sibling branch, different timestamps.
- Positive behavior that must remain valid: Existing extractor as_of timestamp remains supported.
- Recommended invariant-level resolution: Bind every history/review read to the immutable descendant prefix plus cutoff.
- Verification needed: Query completed state for three equal-time cursors and a different-time control.
- Evidence maturity affected: Proposed read contract was underspecified.

### DREV-003: Same text digest can hide changed source authority on retry

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: evaluator authority and replay, reliability
- Affected scenario and prevalence evidence: Retry of a withheld correction is explicitly supported.
- Design location: frozen design lines 188–198
- Governing source or requirement: SourceMessage and previous approved immutable-envelope requirement
- Expected behavior: Retrying the same receipt preserves source actor, scope, time, and lineage.
- Design behavior: Receipt verifies text digest but does not bind the immutable metadata.
- Evidence: Reviewer reproduced review-to-correct under same key, digest and text after changing actor alone in EN and ES.
- Impact: An authority substitution is indistinguishable from valid retry.
- Root invariant or contract boundary: Trusted source provenance is distinct from renewable runtime authorization.
- Equivalence class and adjacent bypasses inspected: Actor, source class, origin, occurrence, clock, unchanged replay and per-effect deduplication.
- Positive behavior that must remain valid: A fresh view can admit a previously withheld effect of the identical envelope.
- Recommended invariant-level resolution: Bind full immutable envelope before analysis/retry; reevaluate transient grants separately.
- Verification needed: Changed metadata denied with zero consumer effects; identical retry does not duplicate accepted siblings.
- Evidence maturity affected: Existing class behavior verified; fixture custody unspecified.

### DREV-004: Controlled probes need exact local artifact identity

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: evidence_action
- Confidence: high
- Finding type: evidence maturity, reliability
- Affected scenario and prevalence evidence: Base commit does not include the local extractor used for feasibility.
- Design location: frozen WorkPlan feasibility section
- Governing source or requirement: PLANS.md evidence and candidate freeze rules
- Expected behavior: Feasibility evidence reproducible at identified local source versions.
- Design behavior: Only the base commit and descriptive probe were recorded.
- Evidence: Existing core extractor and fixture files were untracked.
- Impact: Cannot bind empirical claims to the implementation used.
- Root invariant or contract boundary: A base SHA does not identify uncommitted implementation bytes.
- Equivalence class and adjacent bypasses inspected: Local Python environment, runtime modules, controlled envelopes, named temporal witness, tracked and untracked sources.
- Positive behavior that must remain valid: Existing scoped evidence is usable once distinguished from final runner verification.
- Recommended invariant-level resolution: Record relevant SHA-256s, command, prerequisites and observed results.
- Verification needed: Re-execute the stored command with matching source hashes.
- Evidence maturity affected: Controlled local feasibility only.

## Requirements Coverage

Core story and extract-stage design is specified. The three fixture
conformance gaps map to mandatory staged acceptance.

## Architecture And Feasibility

The real class supports contrasting outputs from identical source bytes.
Date-qualified behavior depends on declared qualification and applicable
prior intervals. No world updater implementation was evaluated.

## Failure, Security, And Operations

Check exact scopes, branch provenance, pending dispute precision, and source
binding independently. Automated oracle leakage and receipt tests remain
implementation acceptance.

## Verification And Evidence Maturity

One reviewer ran 124 existing controlled tests. All reviewers inspected the
frozen design. Live quality and supported temporal coverage remain unclaimed.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Historical effect unsupported | Missing production interval/action semantics | Intended update withholds | Score safe containment separately from intended behavior | Production proof remains | Open capability |

## Rejected Or Consolidated Findings

Overlap, opening and closing observations consolidate in DREV-001. No
product defect was inferred from the incomplete fixture contract.

## Required Changes Before Approval

Resolve the three conformance findings and the local evidence action.

## Non-Blocking Follow-Ups

Actual world corpus, fixture implementation and live qualification are
separate work.

## Final Outcome

Changes required for this immutable initial baseline. Hand the confirmed
findings to the linked design revision.

## Review Limitations

Offline Level 1 design review. Neither real provider quality nor storage
behavior was tested.
