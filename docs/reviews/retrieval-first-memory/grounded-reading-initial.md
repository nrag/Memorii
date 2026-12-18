# Design Review: Retrieved message evidence and judgments

## Review Metadata

- Review ID: grounded-reading-initial
- Review mode: full
- Review outcome: Changes required
- Design path: docs/design/retrieval_first_memory.md
- Design baseline: e1e84a5e5e12cdf3e74853814bcc3beeec2374852560f62e39fc6a8c079d32bb
- Implementation baseline: c0d837c4f81973146e6bf2fc5422f73e6856c8c7, dirty inventory e964849735094f443789c8439a80aa267e980a2044a0e748912afc7de5d01854
- Review date: 2026-12-17
- Reviewers: grounded_spec_auditor, grounded_correctness_reviewer, grounded_test_reviewer and coordinator
- Included scope: Level 2 retrieval-first design and direct synthetic reader through C+R
- Excluded scope: implementation, host calls, calibration, release and held-out evaluation

## Executive Assessment

The evidence reader is missing a rule needed to reproduce the chosen
subject-continuity check. All three independent passes found the same
boundary. Exactly one bounded conformance correction is required. No
validated P1 or P2 product defect was found.

## Governing Sources

AGENTS.md precedence, .agents/PLANS.md review, production binding and
identity rules, docs/design/memorii_spec.md 10.6, memorii_storage_details.md
1.4, event_model.md, docs/IMPLEMENTATION_RULES.md, semantic_temporal_retrieval.md,
prompt_contracts.md, latent_graph_simulator.md and the owner's decision
to keep the high-confidence index and adopt improvements through selective
routing with evidence precedence. Experiment labels never grant authority.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| Source admission, eligible context and index availability (GR-01) | Spec 10.6, storage 1.4, owner decision | First binding, secondary indexes, selection | Original text survives empty extraction. Both authorized indexes participate. Preserve competing evidence without extra access | Trace operator receipt and selector, omit or suppress one dependency | Specified |
| Evidence fidelity and review (GR-02) | Prompt contracts, multiple passage and selective review trials | Reader inputs and draft review | Exact disjoint ranges, one reference per original, no unauthorized sibling changes | Check passage and disagreement tests plus partial support | Specified |
| Temporal validity (GR-03) | Semantic temporal retrieval, clock trial | Time before escalation | Pair event and limit for same occurrence. Distinguish equality and missing facts | Arithmetic and roles, two clock histories | Specified |
| Claim-specific escalation (GR-04) | Owner, routing and decisions archives | Continuity and opposing checks | Precompute eligibility, keep current subject, test both polarities | Check selected predecessor links, critical transitions and proof boundaries | Partial, DREV-101 |
| Conservative resolution (GR-05) | Candidate invariant, evidence precedence | Decision table and support check | No evidence pooling, no unsupported action, unknown stays possible | Trace conflicting and retained judgments, drop unrelated checks | Specified, depends on GR-04 |
| Failure, recovery and cost (GR-06) | Trial limits, prompt authority | Reader recovery and release | Incomplete work recorded, strict reuse, no charge hidden | Controlled recovery tests, unavailable stages, direct call path | Specified |
| Honest comparison (GR-07) | Owner, evaluation isolation | Evidence tables and cross-world comparison | Fixed packets and scorer, hidden keys, completeness and paired risks | Verify seals and matched rows independently of published summary | Specified |

## Contract And Evidence Boundaries

The operator proposal terminates at an eligible packet. Only the isolated
evaluation adapter receives synthetic histories. Original messages are the
sole citable material. Generated hints may change ranking. The evaluator
alone joins private labels after sealing. Conditional graph decisions,
suggested actions and reader votes have no mutation authority. Reader
registration, scope, literal evidence and domain judgment remain separate.
No executable parser, committed value, release event, command, new prompt,
test name, job, generated manifest or migration was added. Identity
reconstruction found the retained design path, evidence-only trial letters,
behavioral policy descriptions and existing protocol version 1. No new
exception or allowed planning coordinate in durable fields.

## Confirmed Findings

### DREV-101: Continuity needs a distinct step for a new fact about the same subject

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: architecture, tier 1 usability
- Affected scenario and prevalence evidence: an identity change followed by a current assignment. The only knowledge gain from routing depends on this transition. Eight of ten accepted continuity proposals use the further-fact step. Seven eligible proposals in the saved run were rejected for lacking an identity step.
- Design location: Which claims get another check, subject continuity
- Governing source or requirement: GR-04, approved continuity check through C+R
- Expected behavior: preserve the distinction between adding a fact and establishing continuity or a revision.
- Design behavior: the draft enumerates origin, continuation, distinction, replacement and revision but omits the fact-only step. Applying that list strictly prevents the accepted assignment, while reading a fact as continuity admits an unsupported identity path.
- Evidence: decision_checks/requests.py Transition, decision_checks/proposals.py continuity and subject_continuity/v1.yaml. The accepted contact/0 chain ends with source 1571 establishing an assignment after 1143 replaces the earlier badge. Both branches/1 proposals use only fact steps after the origin.
- Impact: the described reader cannot reproduce a supported continuity gain reliably or reject fact-only paths for the right reason.
- Root invariant or contract boundary: transition kind governs parent eligibility and whether the source carries a new state or proves a relationship.
- Equivalence class and adjacent bypasses inspected: origin only, fact-only, distinguished subject, continuation, replacement, retired branch, repeated passages, wrong terminal, uncertain and irrelevant results.
- Positive behavior that must remain valid: a supported assignment following a verified change of identifier.
- Recommended invariant-level resolution: define the complete transition algebra, active parents, minimum connecting step, terminal and rejection outcomes.
- Verification needed: replay a current assignment, then replace its linking steps with facts. The former remains valid and the latter must supply no continuity vote.
- Evidence maturity affected: design contract compared with an existing prototype. No installed product failure asserted.

### DREV-302: Qualify the transfer prerequisite loss as a rubric result

- Product priority: P3
- Approval disposition: follow_up
- Remediation eligibility: record_only
- Confidence: high
- Finding type: evidence interpretation, tier 2 quality
- Affected scenario and prevalence evidence: the one lost match for routing alone relative to the clock control.
- Design location: What changed after selection, interpretation of the prerequisite judgment
- Governing source or requirement: GR-05 and GR-07 distinguish rubric scores from support.
- Expected behavior: distinguish a match to the historical key from proof of release scope.
- Design behavior: calls the judgment valid while the earlier caveat limits scores to the frozen rubric.
- Evidence: revocation/1, sources 788, 955, 960, 1028 and 1091. One message releases the Saturday run and another identifies the transfer. Their equivalence is unstated. The opposing check explicitly questions this.
- Impact: a defensible abstention could be read as a reasoning error.
- Root invariant or contract boundary: source-ID coverage and semantic entailment are separate.
- Equivalence class and adjacent bypasses inspected: both forks, both slips, the release, routing and precedence results.
- Positive behavior that must remain valid: a revoked required slip rules out readiness even if release remains unclear.
- Recommended invariant-level resolution: qualify the evidence and include scope in blind review. Preserve labels and scores.
- Verification needed: retain 39 and 40 grounded decisions respectively and the original question.
- Evidence maturity affected: terminology around development measurements only.

## Requirements Coverage

GR-04 is partial. The missing rule affects the offers available to GR-05.
All remaining trial requirements have a specification, with implementation
and fresh measurement deferred. No runtime governance change is required.

## Architecture And Feasibility

Checked tools/runtime_operator.py, core/harness_state/{sidecar,native_sources}.py,
the SQLite receipt query, the candidate and overlay invariants, and the
selected-original handoff in the direct pilots. The installed recall
path reads at most four records. The proposed operator search and a
fresh cross-world reader are absent. Neither is assumed by this design
review. Keep all existing domain owners, native no-model restrictions
and the three open policy comparisons.

## Failure, Security, And Operations

Checked same snapshot, current suppression, source versions, stale jobs,
mixed cuts, duplicates, temporal uncertainty, eligibility, full response
validation, interrupted and concurrent work, disabled profiles and rollback.
A production egress change requires separate authority. No old client's
read scope, admission limits, event replay or stored state changes.
The parent release fence applies to the proposed local binding only.

## Verification And Evidence Maturity

The [verification record](../../work/grounded-message-reading/verification.md)
contains the binding preflight, exact test selection, three seals and
equivalence matrix. Recomputed the comparison from archived replies,
including 198 paired cells and 462 decisions. The routing candidate
has 41 correct and 40 grounded decisions, 37 exact sets and no scored
risky affirmative across 42 claims. The selector-only reader had 32
grounded. Reviewed false approvals, rejection reasons and chronology.
These are reference observations, not performance of a new implementation.
The prior 525 passing tests and three conditional skips include archived
and controlled replies. The field-aware identity command passed. No design
source generates code or changes CI inputs here. The report validator
checks structure only.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Development bias | Reused histories and manually supplied claims | Inflated accuracy | Freeze paired open-question and fixed-packet trials outside Vineyard | Generalization unknown | Follow-up |
| Literal but wrong | Correct source IDs with a misleading explanation | Unsupported confidence | Separate semantic assessment and compare counterfactuals | Model mistakes remain possible | Follow-up |
| Resource cost | Additional checks and oversized histories | Slow or partial results | Account for fresh attempts and shared work separately, enforce limits | No native timing result | Follow-up |

## Rejected Or Consolidated Findings

DREV-201 (correctness) and DREV-301 (test) duplicate DREV-101 (spec).
Coordinator reproduced the counts from the live request IDs, accepted
assignment and rejected fact-only, retired-parent, contrast-parent and
stale-terminal variants in the reference validator. The rejected proposals
must leave the other proof reader free to contribute. DREV-302 is confirmed
as a nonblocking interpretation caution.

## Required Changes Before Approval

Hand off DREV-101 to [the design owner](../../work/grounded-message-reading/design.plan.md).
Close the transition family and paired checks. Freeze a new candidate.
Reinspect the material contract and all five lanes before approval.

## Non-Blocking Follow-Ups

Inspect the scope of the ambiguous release separately from literal citation
matching. Keep the original blinded review requirement and scores.

## Final Outcome

Changes required. The integrated trial design awaits the conformance change.
No production engineering is part of this operation.

## Review Limitations

A bounded design review cannot establish installed behavior, cross-language
transfer, independent replication, CI success, agent behavior or release
qualification. Coverage is limited to the recorded sources and trial scope.
