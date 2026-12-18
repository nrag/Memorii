# Design Review: Grounded reading after retrieval

## Review Metadata

- Review ID: grounded-reading-final
- Review mode: full, fresh final review
- Review outcome: Approved
- Design path: docs/design/retrieval_first_memory.md
- Design baseline: 73752fce2ce7b9b4b2c8a72c4fb54fa69acc65da32ea98febdd94e54dcdc6852
- Implementation baseline: c0d837c4f81973146e6bf2fc5422f73e6856c8c7, dirty inventory a1a9b7e40f0c9142e4ba5bbfcc3ac059ea9ca3c0aaaef5ce86c37db5fd8476a7
- Review date: 2026-12-17
- Reviewers: reader_spec_final, reader_correctness_final, reader_test_final, coordinator
- Included scope: Level 2 retrieval-first design, including the corrected reader and the seven requirements of the [design plan](../../work/grounded-message-reading/design.plan.md)
- Excluded scope: runtime implementation, native model access, agent integration, held-out labels, CI and release

## Executive Assessment

All three fresh reviewers approved the frozen design for the bounded
trial. No unresolved validated P1/P2, conformance or external authority
gap remains under these sources, scope and review method. This outcome
permits implementation planning. It does not authorize a native model,
data export, operational deployment or release.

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
| Claim-specific escalation (GR-04) | Owner, routing and decisions archives | Continuity and opposing checks | Precompute eligibility, keep current subject, test both polarities | Check selected predecessor links, critical transitions and proof boundaries | Specified, correction checked |
| Conservative resolution (GR-05) | Candidate invariant, evidence precedence | Decision table and support check | No evidence pooling, no unsupported action, unknown stays possible | Trace conflicting and retained judgments, drop unrelated checks | Specified |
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

No new validated finding. The initial correction is closed.

## Requirements Coverage

The evidence owner starts with ordinary eligible messages and searches
both authorized indexes. It can retrieve a source even when annotation
fails. The planner remains independent of the reader. A separate reader
checks literal support, claim-level eligibility, times, identity and both
sides of a claim, and preserves a single proof. Blinded evaluation of
semantic support and the final cross-world comparison are prospective.
All seven requirements have falsifiable checks. No durable operation or
protocol takes its name from this review.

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

The [initial review](grounded-reading-initial.md) combined three observations
about the same transition contract. The corrected design permits a new
fact to advance the current source while requiring a distinct linking
effect somewhere in the proof. An explicit continuation can satisfy both
conditions. A distinction cannot be a parent or advance the current state.
The saved contact assignment is accepted. Seven fact-only paths remain
ineligible. Rejecting those proposals leaves a separately valid opposing
proof available. This closes DREV-101 and duplicates DREV-201 and DREV-301.

DREV-302 is addressed in the evidence discussion. An affirmative prerequisite
verdict matched the rubric, while transfer scope remains a question for
semantic review. The historical labels and reported scores are unchanged.

The specification reviewer reconstructed the seven trial requirements,
compared all accepted and rejected continuity outcomes, and confirmed
both indexes are standard wherever authorized. The correctness reviewer
checked receipt ownership, replay, failure boundaries and all 150
three-source transition combinations. The coordinator independently
enumerated two five-effect choices, two possible parents for the third
source and three candidate terminals. The active-parent, advancement
and linking rules agreed with the prototype for all 150, with 32 accepted.
The test reviewer checked the three archive seals, 198 cells, 462 graded
decisions, frozen fixture constraints and the failure matrix. All three
reached approval independently.

## Required Changes Before Approval

None under this scope. No external production policy is being settled.

## Non-Blocking Follow-Ups

Before any promotion, compare development worlds with independently
reviewed evidence in both languages, including competing versions,
unknowns and shared identifiers. Measure context budgets, final selection
and follow-up triggers. Require implementation-specific tests for the
installed path, semantic support and operational recovery. No further
tuning of this development set is an approval condition.

## Final Outcome

Approved for the Level 2 design. Runtime implementation and verification
belong to a separate operation.

## Review Limitations

A bounded design review cannot establish installed behavior, cross-language
transfer, independent replication, CI success, agent behavior or release
qualification. Coverage is limited to the recorded sources and trial scope.
