# Implement conversation qualification for world replay

- Work ID: implement-conversation-graph-qualification
- Work type: implementation
- Delivery fidelity: 1, direct-class Mac world prototype
- Status: active
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Conversation qualification design](conversation-qualification.design.plan.md)
- Related WorkPlans: [Opening fact diagnosis](conversation-qualification.debugging.plan.md)
- Canonical inputs: [Approved conversation qualification design](../../design/conversation_graph_qualification.md), `755fbf9211a0042ddac5eea283a342555946d20e4c8214c81e92a1fb51f3c392`, unchanged Vineyard reference and original native reports.
- Expected outputs: checkpointed stage scorer, scoped direct proof, threaded-claim controls, and native direct replay evidence.

## Objective And Completion

Make every Vineyard opening fact diagnosable by stage. Implement the
approved single-message proofs before expanding to threaded claims.
Require original references and provider reports, separate positive and
negative English/Spanish contrast data, and both native direct arms
before reporting completed replay. Runtime authority and storage remain
outside the scorer milestone.

## Current State And Recovery

The previous worktree reported 3,464 tracked-file deletions, none in the
index. Its HEAD remains `51d6daeb74817d3cb762fec2a2aca74368eb96ab`.
The user confirmed the deletions were unintended. A new worktree was
created at that exact commit. All 15 modified and 219 untracked,
repository-owned non-ignored files were hashed and copied. The new
checkpoint `2f4a6f62` preserves both reviewed docs and exploratory work.
The manifest is `/private/tmp/memorii-vineyard-replay/worktree-recovery.json`.
This checkpoint is preservation evidence, not a tested feature change.

## Scope And Constraints

Keep the damaged and main worktrees untouched. Local commits at meaningful
checkpoints. No remote, release, storage, Hermes or additional-world work.
Use unchanged fixtures and keep examination of expected state outside
the extractor. Fresh live execution requires the owner's authenticated
environment. Local inference can be tested without private credentials.

## Requirements And Entry Points

| Requirement | Boundary | Needed proof |
| --- | --- | --- |
| CQ-01 and CQ-05 | Saved JSON into offline opening fact scorer | All 38 rows per arm; binding/coverage/qualification/admission recorded independently; strict score mutations. |
| CQ-01 to CQ-03 | `BeliefAwareEntityExtractor.extract_source` and scoped `resolve`/`assess` | Explicit supported attributes, exact integers with units and scoped denials under honest provider and local provenance. Correct, wrong and absent hints plus context, badge and namespace negatives. |
| CQ-04 | Scoped direct-class reader and replay updater | Separate observing a revision from changing the active revision; carry-forward with same later message, stale previous revision and copied-origin cases. |
| CQ-05 | Native direct runner for Vineyard | Same opening delivery cut and both branches in each arm. Report typed matches and unknowns, exact selected artifact and live attempt bounds. |

## Milestones And Evidence Maturity

The first milestone is standalone scoring. The existing native and live
reports are observed baseline evidence. The code rescued in the recovery
checkpoint remains exploratory. Follow-on verification must prove each
proof authority and range independently before any native arm is labeled
current. A new report cannot overwrite the baseline.

## Identity And Impact

The scorer is `belief_worlds.opening_fact_evidence`, an eval-only owner
with behavioral status fields. Existing historical report identities
and runtime code stay unchanged in this milestone. The `cq` requirement
coordinates belong only in this WorkPlan. No new generated, persisted,
workflow or release source is introduced.

## Progress, Delegation And Decisions

- Created and attached a clean recovery worktree and committed verified
  source copies after comparing every file hash to the salvage source.
- A separate writer owns the isolated scorer files. The coordinator
  owns integration, running and checkpointing. A read-only core mapper
  is checking the next milestone entrypoint and proof chain.

## Verification And Limits

Used the primary checkout's Python 3.12 virtualenv. The offline scorer
requires only archived inputs and an optional independent archive manifest.
The frozen original source, reference and both received report digests were
checked using `/private/tmp/memorii-vineyard-replay/opening-fact-baseline-manifest.json`.
The reports `luna-opening-fact-evidence.json` and
`stanza-opening-fact-evidence.json` in the same directory each retain all
38 diagnostic rows, one supported typed expectation observed missing and
37 explicitly unscored effects. The older trace lacks original raw
provider envelopes. An absent bound candidate never proves a raw miss.

The scorer separates citation overlap from exact-effect evidence and
flags wrong-target effects even when a correct effect coexists. Focused
tests include a coordinated archive mutation, source/time/value/polarity
mutations and unknown raw candidate attribution. No GitHub gates or live
provider calls ran for this milestone.

## Local Checkpoints

- `2f4a6f62` preserves 234 verified recovery files without deletions.
- `cd644041` reconciles the recovered legacy test with the exploratory
  booking trust and removes a stale badge-test import. 152 focused tests
  passed on the aligned baseline before adding the scorer.
- Offline scoring is ready on the same recovered branch. Live scoring and
  runtime evidence are independent. `875b927e` checkpoints the offline
  scorer. The recovered branch passed 165 focused tests at that point.

## Direct Proof Evidence

The additive direct qualifier is opt-in through `QualificationPack` and
static host `BeliefPolicy` issuer grants. The direct class shares a
pinned Stanza analysis with fallback and reports validation independently
after a successful primary. It emits only source-bound explicit current
attributes, declared-unit exact integers and proved denials within this
profile. Identifiers carry their issuer through scoped query, audit and
adoption. Replay recomputes current proof bindings. Existing legacy ID
serialization is still supported and does not implicitly join a new issuer.

Reviewer findings were reproduced before remediation. Provider-authored
ID collisions cannot suppress independent proof. A supposed declaration
with modal, noncurrent or unproved adverbial commitment cannot become a
current fact. The retained tests exercise a colliding positive transport
reply, wrong or withheld evidence, namespaced identity, changed profile,
and exact source/qualification replay checks.

From the recovery checkout, 200 focused tests passed with warnings
treated as errors, including 14 real bilingual Stanza cases and two
same-later-message comparisons among those cases. Ruff passed for the
changed modules under `memorii/pyproject.toml`. The native tests used
`MEMORII_STANZA_CANDIDATE_CONFIG` with the pinned bilingual inventory and
`MEMORII_STANZA_ASSETS` pointing at the local verified model directory.

The Vineyard-only native smoke preserved the question as a no-op and
admitted the two release effects. Its evaluator/extractor digest is
`190977d403a1b433b60d21acce3f0a531aa642debe5689ce6e9d693b1500d5fa`.
Its report is `/private/tmp/memorii-vineyard-replay/recovered-vineyard-stanza.json`.
The two signed booking messages use the exploratory source-class
enrollment preserved in the recovery commit. The raw text and graph
reference are unchanged, but the input envelope digest differs from the
archived Luna comparison. The three legacy scorer value matches do not
establish booking pointer or full opening-graph parity. The smoke used
zero live provider calls and remains exploratory.

## Remaining Dependencies

The versioned timestamp slot is opt-in. The trusted host chooses its
issuer, actor policy, and complete source-form declarations. Exact source
offsets bind the subject, predecessor ordinal and stated old time, and
successor ordinal and time. An amendment can refer to a relative ordinal
within the same recognized declaration. The rechecker joins it to the
exact active version under the already-audited, issuer-scoped booking key.
It never treats an assembled phrase as a literal span. If a complete
read has no unique applicable predecessor, retain the active state.
Effective-time history and the original source remain visible. A delayed
initial declaration cannot overlap an already-published current head.

Controlled proofs are family-neutral and include unrelated studio
schedules, a different issuer and an unrelated booking with the same
prior clock. They exercise different dates, bad old values, absent peers,
stale predecessors, untrusted receipts, a replayed immutable correction,
and order violations. The scorer independently checks the admitted
predecessor ID, exact retired row and single current revision. Wrong-issuer
and mutated-history controls fail the matching proof. Vineyard fixture
text and reference stayed byte-for-byte unchanged.
The complete focused run in the recovered checkout passed 228 tests,
including 28 new versioned-slot and booking integration cases. Ruff and
`git diff --check` passed.

Versioned actor and organization enrollment, demonstrated reconstruction
of the other booking's independent time, broader reported beliefs, and
fresh live qualification remain open. The current shell has no OpenAI API
credential. Native and live evidence remain separate.

## Native Booking Replay Evidence

Runtime checkpoint `44acb057` produced identical B-22 effects under
native Stanza and controlled transport. Its evaluator/extractor digest
is `2319b1af036bb47db334c127897c69c45a7c6b4ade2e162189c3366613c09033`.
Both arms processed the same 25-message prefix and two Vineyard branches.
The append is revision 1 at 10:00. The later correction cites that exact
predecessor, preserves its historical effective interval and source, and
activates revision 2 at 14:00. No unrelated booking was corrected. The
question left the graph unchanged and the signed branch admitted the two
existing release facts. The Stanza arm ran 81 simulated provider dispatches
and zero live provider calls. The full opening graph remains incomplete.
Reports are `/private/tmp/memorii-vineyard-replay/stanza-booking-revision.json`
and `/private/tmp/memorii-vineyard-replay/controlled-booking-revision.json`.

## Next Action

Run only Vineyard's opening replay and both branches through authenticated
Luna. The checked-in native entrypoint is
`evals/source_extraction/run_belief_world_evals_native.sh`. It forwards
runner options, uses `MEMORII_PYTHON` when set and accepts local Stanza
configuration and assets through the runner flags. The Mac shortcut at
`/private/tmp/memorii-vineyard-replay/run-live-booking-revision.sh` supplies
the current Vineyard options and machine paths. Compare the report to the
native evidence before closing this slice.
