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

## Live Booking Replay Evidence

The live report `/private/tmp/memorii-vineyard-replay/live-booking-revision.json`
matches the native Stanza and controlled committed graphs at the opening and
in both branches. It uses the same evaluator/extractor and gold reference
digests. The provider trace records 25 confirmed and at most 27 live attempts.
Two completions were indeterminate and Stanza was not invoked in the live arm.
The B-22 revision and both branches passed. The opening still matched 6 of 24
nodes, 1 of 27 relationships, and 3 of 38 facts. B-23's booking was not reconstructed.

## Organization-Affiliation Slice

Implement the approved single-message subject binding for exact staffing counts
through the read-only extraction class and its replay consumer. A pre-enrolled,
versioned host record can resolve the speaker's first-person plural subject at
the source observation cut. Source text supplies the typed count, unit, and
exact evidence. Authenticated actor and organization, scoped namespace,
effective and known time, grounded source interval, and admission recheck are
required. Unresolved or competing affiliation holds the claim; no Vineyard
identifiers or expected data enter production extraction.

The Level 1 target is local, direct-class proof on a second organization as
well as Vineyard. Freeze existing source and reference bytes, preserve booking
history and both branch outcomes, and retain exact company/quantity citations.
Keep live-provider outcomes on a separate evidence row. Storage, Hermes,
other-world runs, and deployment remain outside this slice. The work is based
on clean recovery checkpoint `2dab86db`. The coordinator delegated runtime,
eval composition, and direct class regressions to one writer in an isolated
checkout and owns artifact verification, review, and integration.

## First Affiliation Verification And Review

The first candidate passed 298 focused tests with warning errors treated as
failures, including real pinned English and Spanish Stanza and grant controls.
Native Vineyard committed two staffing facts with source and roster
provenance. A targeted independent review reproduced an admitted count even
when a later sentence corrected it and when the preceding text explicitly
spoke for a subgroup. These are P2 source-scope defects within the approved
design. Require native contrasts that hold repudiated and subgroup claims
while admitting the genuine Vineyard counts.

## Verified Organization-Affiliation Result

The reviewed candidate requires a closing staffing assertion and holds
hypothetical, repudiated, competing, and recognized subgroup discourse.
Language data declares supported count and framing forms. The replay checks
the effective, scoped host receipt at the original statement and carries
the same company identity forward after an individual speaker's enrollment
ends. Neither a general pronoun resolver nor arbitrary discourse
qualification is available.

Local direct-class verification on Python 3.12.16 passed 298 focused
extraction, qualification, replay, scorer, booking, and Stanza tests
with `-W error -p no:cacheprovider`. Native EN/ES contrasts used the pinned
bilingual Stanza configuration. Ruff and `git diff --check` passed.
Targeted independent delta review reproduced both native locale tests
and closed both source-scope findings. `remaining_validated_p1_p2: []`
for this slice.

The native report is
`/private/tmp/memorii-vineyard-replay/stanza-vineyard-affiliation-reviewed.json`.
Its evaluator/extractor digest is
`6c47a70f6e37d245c8ae7b3985458fdaa5bdb891950a68ba9cfe5ac1c5447eee`.
The source-prefix, reference, and Stanza profile digests match the earlier
native baseline. The separate public roster record is bound to the report
by SHA-256. Each graph had precisely one new entity and two new effects
compared with its corresponding baseline. Both North Spur staffing
counts cite Rosa's orientation, with the season's calendar interval left
unknown. Opening coverage is 7/24 nodes, 1/27 relationships, and 5/38 facts,
with five beliefs still awaiting adjudication. The B-22 transition and
both branches passed unchanged. The exploratory CLI still reports the
incomplete opening graph with exit 1 after writing the report. The native
run used 81 simulated transport attempts and zero live provider calls.
No fresh Luna capture was made for this slice.

## Readiness To Extend World Coverage

Use the incident graph as the gate for expanding this prototype. Vineyard
should reconstruct both B-22 and the unrelated B-23 reservation, distinguish
the two Linh Vales with cited identity evidence, and retain source-attributed
observations about the oily patch without deciding its cause. The question
must leave the graph unchanged and the signed release must affect only
E-41. The wider business graph stays useful as a coverage diagnostic.

Harborlight Home Retrofit is a candidate transfer world because a different
business and job flow exercise a grounded identity, a same-name outsider,
independent access and inspection authorities, and neighboring work scopes.
Before its replay, author a richer public work history and an independent
incident graph with exact support for each material edge and explicit
unknowns. Keep author-only facts separate and map both directions between
message evidence and expected graph.

## Next Action

Verify B-23's independent reservation in the Vineyard direct class and
replay it alongside B-22's correction without changing the original corpus.
