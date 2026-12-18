# Evidence completeness and context selection

- Work ID: context-and-completeness
- Work type: design
- Delivery fidelity: Level 1, synthetic comparison within the existing Level 2 trial design
- Status: complete
- Coordinator: main thread, sole writer
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: evidence-selection.plan.md
- Related WorkPlans: ../contextual-extraction/state-evidence.plan.md, ../contextual-extraction/state-focus.plan.md
- Canonical inputs: current retrieval-first contract and sealed focus-live.8a4o5hec
- Expected outputs: docs/design/retrieval_first_memory.md and this decision record

## Objective and problem definition

The user wants the harder Vineyard evidence captured before further experiments.
A question can match several jobs. The planner can drop the decisive update,
and a reader can still give a wrong decision with all required records visible.
Identify the candidate to carry forward without giving a reader or benchmark
authority over memory.

## Completion contract, scope and non-goals

Explain the comparison order, permissions, failure behavior, observed gains,
counterexamples, promotion checks and unresolved choices. Verify the original
run and require independent review of this amendment. No code, scorer, label,
prompt, service, indexed data, release, execution or held-out run changes.
Defer real-world transfer and production rollout. No implementation of the
next three experiments.

## Sources of truth, constraints and invariants

AGENTS precedence, docs/design/memorii_spec.md section 10.6,
memorii_storage_details.md section 1.4, event_model.md, docs/IMPLEMENTATION_RULES.md,
retrieval_first_memory.md, semantic_temporal_retrieval.md and prompt_contracts.md.
Keep originals, access, suppression, time, packet, closed failure, retry and
release rules unchanged. The approved comparison baseline comes from the user.
Production context size, final selection and follow-up triggers remain open.

## Requirements ledger and verification strategy

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| CT-01 | Carry forward the joint selector, completion and isolation with quoted citations | User, spec 10.6 | Core | Trace A, D, E before release and B after the reader draft. Preserve A+B as control and F as a separate comparison. | Verified by review |
| CT-02 | Respect scope and separate measurements | Trial and storage contracts | Core | No unlimited lookup, cross-cut joins, extra authority, hidden rubric or promotion from coverage alone. | Verified by review |
| CT-03 | Retain counterevidence and cost | Sealed focus trial | Core | Check all eight variants, the common subset, track changes, risks and distinct spend. | Verified locally |
| CT-04 | Bound further work | User, parent plan | Core | Keep three policy decisions open, separate earlier selector comparison and defer three reader experiments. | Verified by review |

## Existing-system analysis and production_entrypoint_bindings

The parent binding map is unchanged. Rechecked the planner calls in
core/memory_plane/service.py and core/execution/service.py, and
core/harness_state/native_sources.py calling native_recall_candidates.
Existing native recall cannot invoke the research reader. No new runtime,
integration, persistence or recovery requirement, entrypoint or caller.
No new binding preflight applies. The sole experiment entrypoint remains
evals/source_extraction/run_state_focus.sh. The direct runner builds from
state_stress histories and the saved state_evidence baseline, uses
state_focus/selection.py and verification.py and grades via state_pilot/score.py
after freezing predictions. See state_focus/test_focus.py for isolation,
replay, controlled failure and resume coverage.

## Alternatives considered

A+B is cheapest among the original and proposed baseline, but misses five
proofs. Adding isolation alone removes outside jobs and misses those same
proofs. Adding completion alone restores them and leaves two unrelated
messages. Together they recover all five and remove all six outside hits.
Keep the selective verifier independent because it changes reasoning and
provider cost with identical evidence. The best total verdict count comes
from A+B with verification alone. No single arm dominates.

## Identity and coordinate hygiene

Existing design filename and new planning record only. Letter names are
historical experimental coordinates in prose and evidence tables. No new
public, persisted, code, test, fixture, command, CI, registry, schema or
generated identity. Check the changed Markdown links and ensure no requirement
ID or experimental arm names enter protocol fields, release statuses or runtime
names. No executable authority is generated from the prose.

## Change impact and verification closure

One canonical design and this plan. Preserve all existing uncommitted work.
Checkout codex/extraction-recovery at c0d837c4f81973146e6bf2fc5422f73e6856c8c7.
Original design SHA-256 4c7ff9d84eb6c0754b87f7f3b1eed54e2e1418ced09c219214ca77dbd419cd77.
Pre-edit manifest of 316 modified or untracked files SHA-256
bd8ab4e9b87b61693dd795a3812cf7c3b2e119ad3afe112d15427308532e6644.
Frozen design digest and applicable evidence recorded below. Review records
and plan status remain outside the design digest.

## Failure and operational analysis

| Class | Invariant and check |
| --- | --- |
| Same name, number, two jobs, disagreement | Weak match cannot prove identity or delete a competing explanation. Keep alternatives and inspect displaced support. |
| Missing parent, cycle, ineligible endpoint, fork or stale hint | Check eligible closure before any use. Count traversal and follow-up work separately. No authority or budget reset. |
| Duplicate source or claim, wrong ID, missing quote, partial chain | Reject invalid support. Preserve the failed trial result and separate retrieval credit from reader credit. |
| Time, incomplete evidence, polarity | Compare both histories and inspect unsupported positives. No actuation or promoted truth from a reader. |
| Missing reply, interruption, cap or reuse | Seal before scoring, withhold partial rates, verify exact requests and report actual attempts once. No changes to concurrent reads or retry owner. |

No new parser, persistent state, transaction, schema migration, integration or
activation. Rollback is to retain the earlier comparison as control. Higher
fidelity work would require separate native proof, operational tests and authorization.

## Milestones, progress and evidence log

2026-12-17. Local Python 3.12 offline reconstruction of the live report in
/private/tmp/memorii-vineyard-replay/focus-live.8a4o5hec. Seal
d88d6dace4d6254420fa496f729eaf60b2f6c6a8928bf8029a2e60d4f71662ca.
Verify fingerprint of [experiment, predictions, requests, replies] against
seal.json and comparison.json. Match every request digest and reply hash to
an accepted receipt. Use state_focus.run.prepare and describe to reconstruct
packet and file identity. Replay collect using Cached offline plus strict
schema validation of the 29 saved new responses by wire digest. Require
equality of requests and predictions, then compare state_focus.report.assess
with every saved score and usage. All 144 cells and 336 decisions reproduced.
Same-implementation replay only. No provider call, agent or production run.

## Assumptions, open questions and limits

Results depend on authored source links, synthetic English data, known
statements and repeated development cases. No claim of independent transfer.
The original temporary report is a local input. The design records the
measures needed for this decision if it expires.

## Decision and review log

A+B+D+E is the next research baseline. Initial candidate freeze at SHA-256
f9167560c47d5e6239f103d38117697ec3d6429e4a801580599884d88a3a8b90.
No active writers. The implementation, profile, trial data contracts and
three open policy decisions are unchanged. Checked all eight rows, track
scores, standalone costs, Markdown references and separation of identities.
The original policy and authorization blocks compare byte for byte.
Three independent read-only reviewers examine this same design identity.

Initial review by focus_spec_auditor, focus_correctness_reviewer and
focus_test_reviewer. All approved. No P1/P2, conformance or external blocker.
Confirmed P3 follow_up evidence clarifications, consolidated duplicate
observations. The execution regression involved staging completion. A
different decision failed on the signature. The two incorrect affirmative
verdicts had correct review proposals excluded by different checks.
F omits pointers and checks the citation subset for verdict changes.
Confirmed by comparing handover and recurrence rows against the review
requests and responses and state_evidence/interventions.py. Clarified the
measurement text only. No product remediation.

Final freeze at SHA-256 8250a1f1ec83fd6442b6a634d15b64bdc293bf2b0e703dae863294ea500ad253.
No active writer. The independent requirement inventory covers the paired
control, scope and release boundary, fixed measures, reader separation and
open policies. The three policy rows and protocol block are unchanged.
Field comparison rejected four mutations to the request name while preserving
version 1. Verified links, scores and costs after the clarifications.
12 offline tests passed across state_evidence and state_focus using the shared
Python with -BP -m pytest -W error -p no:cacheprovider. No production proof.

Final review by focus_final_spec, focus_final_correct and focus_final_test
on the same final digest. All three independently approved at Level 1.
Coordinator confirmed evidence, unchanged authority and scope. No remaining
validated P1/P2, contract conformance gap or external blocker.

## Next action

None. Design amendment complete.

## Outcome and retrospective

The selector merits another synthetic comparison. The five recovered proofs
yielded one newly grounded answer. Correct verdicts fell from 35 to 34 and
incorrect affirmative decisions in risk categories increased from one to
three. Keep verification separate and measure the reader improvements on
identical inputs before considering wider use. No operational approval.
