# Design Review: Constructing a graph from cited conversation

## Review Metadata

- Review ID: revised
- Review mode: full
- Review outcome: Changes required, limited to replay conformance
- Design path: [Vineyard graph construction](../../design/vineyard_graph_construction.md)
- Design baseline: `54286e3b6fd84223eac4b3615e7d34f2e822dc6304b0f52c84ee9fb2a372cbaa` (SHA-256)
- Failure inventory baseline: `08f6ed03c1183cc9492b48940d0cb7a325935900ac0783af3842d5b0a29aa25f` (SHA-256)
- Implementation baseline: `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`
- Review date: 2026-12-10
- Reviewers: vineyard_spec_auditor, vineyard_correctness_reviewer, vineyard_test_reviewer
- Included scope: Full Level 1 design and first revision
- Excluded scope: Production implementation, release, other worlds

## Executive Assessment

The fresh cohort verified closure of all initial P2 findings. One bounded
replay conformance action remains. The draft prevents exact duplicate
delivery from moving the watermark and needs to specify how a distinct,
authorized fresh-view reassessment can still recover a previously withheld
effect.

## Governing Sources

Root AGENTS.md, .agents/PLANS.md, conversation qualification, entity extraction
pipeline, and belief extractor world evals. The latter's replay contract
requires immutable source receipts and permits fresh-view re-extraction of
previously withheld effects under the same source receipt.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| Current and historical replay | World evals replay contract | Monotone watermark and duplicates specified, reassessment incomplete | Keep initial and accepted effects stable. Recover only newly eligible withheld effects under current view. | Scope and retry contrasts | Changes required |
| All original reviewed requirements | Initial report | Initial findings addressed | Exact authority, version, evidence and grader contracts | Independent specification, correctness and test reviews | Covered |

## Contract And Evidence Boundaries

The source receipt, delivery cursor and graph versions remain separate from
the provider dispatch and evidence origin. The authorization and replay
boundaries should let eligible work recover without treating duplicate ingress
as a new delivery. Do not backdate the recovered effect to receipt time.

## Confirmed Findings

### DREV-008: Distinguish duplicate ingress from fresh-view reassessment

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: replay-conformance
- Affected scenario and prevalence evidence: The supported direct replay records an authorized immutable envelope with dependent groups withheld because its scoped prior read is stale, absent, or unavailable.
- Design location: Replay clock, identity and failure, and the rule requiring fresh extraction before admitting stale results.
- Governing source or requirement: belief_extractor_world_evals.md lines 308–323 and entity_extraction_pipeline.md lines 194–210.
- Expected behavior: Exact duplicate ingress is idempotent. An explicit new authorization and fresh view can consider the same source for previously withheld work, while accepted effects remain idempotent.
- Design behavior: Returns the accepted receipt's original outcome for every exact retry without defining a separate fresh-view reassessment operation.
- Evidence: The revised design admits first receipt even if a dependent view is unavailable. It does not specify which route may recover that group without an appended source delivery.
- Impact: An implementer could never recover eligible withheld groups, or could reintroduce receipt duplication while trying.
- Root invariant or contract boundary: Deduplication of source receipts is independent from effect admission under the current proof and graph view.
- Equivalence class and adjacent bypasses inspected: Exact accepted retry, already admitted sibling effect, stale/incomplete context, restored or revoked grants, superseded target, unknown provider completion and originally missing transport.
- Positive behavior that must remain valid: Original B-22 retry does not change current view. Independent effect identities deduplicate evidence and repeated admissions.
- Recommended invariant-level resolution: Use explicit scoped reassessment of only pending effects, with replay-visible current knowledge and original unchanged source and initial outcome.
- Verification needed: First-withheld and then restored context, before/after reads, unchanged initial outcome and delivery cursor, no duplicate admissions/corroborators/provider attempts, and stale or superseded target still withheld.
- Evidence maturity affected: Design conformance. No claim of implementation or deployed recovery.

## Requirements Coverage

The 101 opening rows and two branches remain analyzed. Three alternatives and
the detailed source/claim authority, branch scoring, and all seven unknown
floors remain covered. The sole remaining issue is the separate eligibility
and visibility for previously withheld effect reassessment.

## Architecture And Feasibility

The same read-only extractor and authorized replay consumer can re-run local
binding against a fresh snapshot from the immutable envelope. Existing
effect-save receipts provide the duplicate guard. Keep prior visibility and
an independent future cut for the recovered outcome.

## Failure, Security, And Operations

Reassessment must recheck source and context authorization and its scoped
target. It cannot fill gaps in old cuts. It adds neither a new historical
message nor a second observation source.

## Verification And Evidence Maturity

Initial replay evidence and exact baseline counterexamples are verified.
The revised design and bounded conformance action are specification only.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Duplicated receipts or permanently withheld evidence | Concatenating ingress and reassessment | Obsolete view or missing otherwise admissible graph effects | Separate operation, identity and known cut | Fresh-view implementation tests pending | Changes required |

## Rejected Or Consolidated Findings

Initial findings are in [initial.md](initial.md). All validated initial P2s
and associated authority and scoring changes are addressed in this revision.
The reassessment question is a determinate repository conformance action.

## Required Changes Before Approval

Define the separate explicit reassessment trigger, previously withheld group
selection, identity and current authorization, visibility and proof controls.
Verify the result through a bounded delta review.

## Non-Blocking Follow-Ups

Forward production durability, broad-world coverage and deployment to their
own work once the Level 1 implementation is proven.

## Final Outcome

Changes required for one bounded replay conformance action. No unresolved
validated P1 or P2 finding in this revision.

## Review Limitations

Design and repository evidence only. Proposed behavior remains unimplemented.
