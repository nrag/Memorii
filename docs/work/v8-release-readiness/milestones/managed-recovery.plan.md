# Managed replacement-host recovery

State partial. Requirement REL-02.

## Installed continuation

Level 3 first production rollout. Resume on
`codex/durable-delivery-implementation` at `3370cdd4`, using the approved
[recovery design](../../../design/v8_release_readiness.md#recovery-authority-and-cutover)
and [authority mutation matrix](../validation.md#authority-mutations-and-durable-contracts).
Existing untracked work belongs to other operations. Keep the fresh v8 default.

| Required path | Existing owner | Verification |
| --- | --- | --- |
| Retain independently current authority | Recovery custody, control export, read-grant, mode and suppression owners | Registration and postbackup mutations through installed commands. Missing or inconsistent custody stops before protected effect. |
| Recover without the source host | Backup owner and staged replacement | Install a wheel in a fresh environment. Receiver has only archive, independent custody and separate key media. Verify the fresh owner handoff and check that prior bearer and grant authority and suppressed records remain denied. |
| Failed cutover | Replacement quarantine, signed pending head and seal | Abort only before durable effect, or retry forward at the exact pending coordinate. Pending root denies ordinary access. Reopen with an actual prior installed package to check compatible rollback or offline refusal. |

The code mapper and test reviewer are read-only. The recovery writer owns
production and regression changes. The coordinator owns this packet, clean
installed evidence, candidate review and branch publication.

The first recovery-only probe wheel passed the installed rehearsal in two
separate network-disabled Linux containers. The source root existed only
on the first container's disposable tmpfs. The receiver mounted the
data archive, independent custody and key media without access to the old
root. After a process kill before the destination rename, an explicit
abort kept the exact prior authority seal and left no destination. A new
reviewed plan reached sealed, read-only v8. The prior installed wheel
refused activation. The restored grant rejected its pre-revocation epoch,
the old bearer was absent and the runtime query excluded the suppressed
record while returning a control record. This probe precedes candidate
freeze and final checks.

The installed slice is a stopped read-only maintenance workflow. Create the
data archive before registering maintenance custody. Keep the data archive,
the control custodian and separate decryption/signing media available. Run
`memorii-operator recovery register` with the stopped source and retain the
trust descriptor independently. Use the custody-aware commands
`recovery revoke-read-grant` and `recovery apply-forget` to seal postarchive
denials.

On the receiver, `backup replacement-plan` previews the archived watermark
and binds the retained authority, destination and prior-host fencing
evidence. Review its plan and digest, then use `replacement-stage`,
`replacement-seal` and `replacement-activate`. After a pre-publication
failure, `replacement-abort` verifies that the target remains absent and
re-seals the unchanged authority. Repeat the same abort to finish an
interrupted cleanup. Custody blocks further transitions until the
authenticated private staging clone has been discarded. After destination
publication, resume the exact staged generation through its seal. Activation
opens the replacement read-only. The operator must select and retain a trusted
separate storage failure domain. Physical custody redundancy remains
unqualified by the local container rehearsal.

The frozen `f7123a58` wheel reproduced that probe and reconciled forward
after a second process kill after the replacement rename. The independent
specification, correctness and test reviews found release-relevant gaps in
the owner fencing attestation, loss preview, unpublished staging copy
cleanup, activation retry readiness, and legacy backup and forget
acknowledgment under concurrent custody registration. The remediation binds
the fencing attestation to the trusted installation and previews the
independently anchored data watermark. It rechecks backup and forget
acknowledgment under the publication fence and verifies the complete
protected snapshot on activation retry. Abort cleanup binds the nonce and
directory identity in a signed claim. Tests interrupt nonce and claim
publication, substitute an unrelated private directory, and exercise retry
after partial deletion and refusal to advance custody from another target.

## Committed installed rehearsal

On November 28, 2026 the isolated recovery rehearsal passed with the wheel
built from clean revision `19fa0924fbd1574e9f96385bac52a0629dc701c6`.
Wheel SHA-256
`ee3adfbb40a46c3e2970645f926ed2ed66e0ab59fb2ddf1590eeebfa946bb698`.
The prior installed wheel was built from `3370cdd4`, digest
`eae1072c4766cc2589031231c35f7b92cc9dc31335ee31f6dc919b38739157de`.
Linux ARM64 ran Python 3.12.16 in disposable containers with networking
disabled. Each installed the wheel into a fresh environment and used its
actual console entrypoint. The receiver mounted only retained test media,
custody and its new destination. The source filesystem was unavailable.

The receiver rejected mismatched fencing evidence and previewed the gap
between the archive and current anchored data. A kill before publication
allowed explicit abort without changing the prior anchor. The abort
discarded the clone. A kill after publication kept ordinary verified
openers on both wheels offline until the exact forward seal. The candidate
then verified fresh-default v8 and returned the unaffected memory through
the runtime query. The forgotten record was filtered even though present
in the archived data. The old bearer was absent and the pre-revocation grant
epoch was stale. Retry refused current readiness while the restored partition file was
unavailable. The preceding package refused reopening live mode.
The measured receiver sequence took 28.0 seconds, including both injected
failures and the negative checks. This is a small functional fixture.

The exact Durable Storage Integration selection passed 86 tests on native
macOS under Python 3.12.16 with warnings treated as errors. Twenty-four
focused recovery, mode, suppression, authority and backup tests also
passed. Scoped Ruff and repository identity hygiene passed.

## Live replacement continuation

Level 3. Start from `e154eb81` on
`codex/durable-delivery-implementation`. The established read-only
maintenance route and v8 default are the baseline. Ontology and its
in-progress package manifest updates are a separate operation.

Before live activation, bind all five authority families in the
[mutation table](../validation.md#authority-mutations-and-durable-contracts)
to independently retained pending and sealed operations. The command
registry requires a terminal deny-only representation. Provider source
release, writer enrollment and structured/catalog grants require their own
signed proof and inventory. The signed generic publication suffix alone
cannot establish that intervening writes left authority unchanged. Active
mode, fresh native enrollment and live release require complete installed
composition and denial after an older restore.

The code mapper and test reviewer inspect independent boundaries. The
recovery writer owns the command denial slice. The coordinator owns the
work-plan update, exact candidate checks and branch publication.

The first checkpoint `5a3a6f92` connects the canonical command registry to
the signed custody bundle. The new participant retains only ID digests and
effective epochs. Replacement installs authenticated tombstones bound to
the reviewed generation and exact inventory. Prior scopes and credential
material stay out of the bundle. The integrated tests carry an issued ID and
a separately revoked ID across an older restore, and refuse activation when
the restored inventory is missing or replaced by an older signed snapshot.

The signed generic publication journal can establish a lineage continuation.
Live authority recovery also needs an authenticated owner classification
of those publications and a verified inventory delta. Activation must
account for the suppression enforcement that consumes queued epochs when
leaving read-only. The command snapshot work preserves the installed
activation and enrollment guards.

The second checkpoint `fc35e0e1` adds installed
`recovery revoke-command-grant`. The owner independently prepares one
immutable grant scope and epoch effect, applies it under the command
registry lease, and seals the resulting complete denial inventory. An
exact retry validates scope and the expected epoch before acknowledging.
Focused regressions interrupt both the intent and epoch directory-sync
boundaries and verify one durable effect after retry.

A clean native macOS install of the `fc35e0e1` wheel, SHA-256
`6bf26dcd653a9de11f1de99d7100c3e6425aad2bbc54f379b0a2f3dc163a90fb`,
passed the installed rehearsal under Python 3.12.16 on November 28.
The synthetic original root was removed before the receiver process.
A real operator process was killed after the local command revocation
and before independent seal. Exact retry sealed once. The replacement
verified epoch 2 for read and command denials, rejected the old bearer,
maintained suppression while returning the unaffected record, and
retained the pre-publication abort and forward recovery behavior. New
storage used v8. Docker was unresponsive, so this candidate's installed
rehearsal used separately installed native environments on the same Mac.
The exact local Durable Storage Integration selection passed 87 tests,
with scoped Ruff and identity hygiene also passing.

Checkpoint `a31d0447` retains opaque source-release grant and immutable scope
digests, generation and terminal revocation. The installer verifies that
those authorities cover the historical archive's source-release rows and
that the new generation has no usable source-release grant. Historical
bundles without this member can restore only an empty source-release
catalog. Tests revoke after an older archive, restore without the original
root, verify the terminal denial and refuse a tampered retained inventory.
The bounded scan keeps the existing private mode-recovery view behind the
verified offline selector. The committed provider and recovery set passed
20 tests with warnings as errors and scoped Ruff.

Checkpoint `273576c3` adds installed `recovery enroll-native` for an
existing current task and one exact native source on an independently
sealed replacement. The canonical owners stage the credential and finite
grant effects under signed pending authority. They hand off a private
bearer after the exact successor seal. An interrupted handoff blocks
unrelated custody advancement. An expired pending operation reconciles and
discards the staged bearer even when the handoff directory is unavailable.

The wheel built from `273576c35d370e2b2450b17c722e28c6252f424e` had
SHA-256 `fe668950620bb5b9666d645ffaee2a055c01428d220f2ebab8a605af52fcdfb6`.
In a clean macOS virtual environment outside the checkout, 12 selected
installed-wheel tests passed with warnings as errors. They cover custody
cuts before and after seal, expiry reconciliation, exact fresh grant
authority, refusal of the old bearer and a crossed source, and
replacement-host revalidation of older archive denials and suppression.
All 1,971 committed package-preparation input hashes matched. The
installed sidecar still refuses live serving on the replacement.

Checkpoints `0ea24231`, `3fb32810` and `898b202c` add exact credential
rotation on stopped replacements, retain opaque provider authority and
seal source-release revocation in read-only maintenance. Rotation retires
the old bearer and advances its command and read epochs before private
handoff. Source-release tests cover cuts on both sides of the SQLite commit
and verify terminal denial after an older restore. The restored provider
inventory retains a postarchive structured grant revocation even while
the historical SQLite row remains active. Managed provider startup refuses
that state. Catalog selection and writer activation are also protected
authority records. A bundle that omits provider authority can restore only
an archive without those protected records.

The clean, out-of-checkout macOS install from `898b202c` passed 12
selected warning-as-error tests. Its wheel SHA-256 was
`a8cbe635500ee452d1fc1b7ab4a00e0b22e31ee5af9a570f3687f967dd3121ac`.
All 1,973 committed package-preparation input hashes matched. Checkpoint
`3cedfbd5` passed 50 focused tests and 12 clean installed-wheel tests with
warnings as errors. Its wheel SHA-256 was
`31a8c222601e29a2a7f7b43e9436638d56928c93728d7f747ba1e7270f30fd12`.

Mode custody now refuses activation while a queued epoch or an unenforced
suppression would make the post-activation data diverge from the seal.
Its verified view checks the active and archived suppression tiers.
Retention creates the archive directory with owner-only permissions so
older archived suppressions can participate in subsequent custody export.
The clean macOS wheel from `58538325` passed 16 installed tests against
SHA-256 `d5d776a5dde68ce7c75eea88bae1866496fb78bda79b1da2c35bce356dd66cb3`.
The publication guard compares the stored type of each replaced record as
well as its incoming type, so a batch cannot remove protected authority by
changing the kind of an existing identifier. It reads only the touched IDs.

The next slice signs ordinary prepare and terminal entries on the canonical
v8 publication paths. Recovery checks a bounded suffix from the independently
retained tuple and journal digest using the retained signer's key. Runtime
SQL mutations are confined to the admitted ordinary tables. Governed native
admission is append-only under its existing writer and source CAS checks.
Unclassified history and changes to control, live trust, source-release
denials, read denials, command denials, provider coordinates, spool selection
or suppression refuse verification. `recovery verify-ordinary` reports only
coordinates. `recovery change-mode` can adopt a proven suffix into its signed
return to maintenance, including an interruption after the local effect.

The installed `recovery enforce-suppression` route seals a canonical directive
for a retained transcript or legacy task without semantic dependencies.
It reconciles either side of SQLite commit and advances pending eligibility
only through the signed publication. Semantic suppressions still need the
governed graph writer. Replacements stage the exact built-in writer registry
and bind it to the signed activation effect. The operator's task export
uses the same active and archived suppression sources as the runtime.
Both direct managed sidecar startup and managed consume reject registered
roots while live custody composition is absent.

The installed operator rehearsals restore the replacement, rotate its
credential, enter active storage mode, and exercise the same native capture
and recall service for Pi and OpenClaw. The retained seal verifies the
capture's ordinary suffix, and reentering maintenance adopts it before read
revocation. After storage reactivation the prior credential and revoked
read grant cannot recall the committed message. A separate older-archive
rehearsal confirms revocation and transcript filtering in active storage
mode after the real suppression directive seals. These are native service
and storage proofs. Socket startup and drain still refuse the registered
installation. The combined durable runtime and storage selections passed
201 tests across the current integration slice.
The clean installed macOS wheel built from `632f5c8f` passed 29 selected
tests with warnings as errors, including both replacement native sources.
Its SHA-256 was `1a86d46e86dcdeb64ebf644dabda9c8073cf7eb07de6d378796e58466a25154f`.
All 1,973 committed package pins matched. The ordinary publisher now refuses
a new transaction before the 4,096-entry proof budget is exhausted and
preserves enough history capacity to return to maintenance at the limit.

Registered native serving can now open with explicit independent custody
media on a sealed active v8 replacement. Startup verifies the replacement
activation, signed ordinary suffix, spool selection, exact live writer and
credential commitments, and denial and suppression watermarks. The listener
checks custody before native request handling and each protected socket
write. Pi and OpenClaw use signed resume prepare and intake, and capture
drains the exact pending resume before recording the observation. Generic
command intake, consolidation and provider composition keep their guards.

Active read-grant revocation can advance custody while the native listener
is running. The old listener refuses further release and exits after an
authenticated seal change, including while it is idle. The supervisor can
restart the listener against the new seal before accepting more traffic. Fresh
source-release issuance uses an exact committed observation in the current
generation and remains unusable until the independent seal and its signed
local receipt exist. Credential rotation and transcript suppression use
sealed stopped maintenance. The native socket fixture exercises restored
capture, restart recall, unavailable custody, suppressed text and an active
revocation followed by a new listener.
The combined durable storage and runtime selections passed 211 tests on
macOS, including private loopback tests for both enrolled source kinds.
Independent review confirmed signed-scope and lock ordering, and reproduced
the restart requirement after a seal change. Scoped Ruff and Pyright passed.
The wheel from `1afdd737` passed 30 selected clean-install tests. Its SHA-256
was `7d0e7d0dea1cb1cdfe07ff589a3d31d48d4aaf7643636cc6a62a378495212b02`.
The `dbfc856e` wheel passed 13 selected installed tests, including idle
listener retirement following an online revocation. Its SHA-256 was
`47f603229cdf071ef7740746968f9e699ef4516e2a26435c30acd4447bb6ee4e`.

`recovery revoke-structured-grant` seals an exact existing provider grant
denial using the canonical semantic writer CAS. On an older replacement,
the latest retained terminal denial wins over the archived row, and the
owner can add a verified terminal denial without changing other provider
authority. The installed rehearsal interrupts both sides of the partition
commit, verifies exact retry and conflicting-operation denial, and preserves
the queued suppression epoch. The provider gate stays closed. Native
admission and structured revocation prepare without provisioning an unrelated
checkpoint signing key. The existing backend authority initializes only on
first checkpoint use.

The replacement owner now stages authenticated standing local catalog
policies and the verified packaged selection from independent custody. The
older-archive rehearsal verifies that the retained pause and new consent
survive activation, and the archived writer and structured grants do not
authorize provider serving. A provider lifetime lease excludes initial
custody registration until already-open providers close.

Installed macOS verification used product revision `4e8bebc7`, including the
committed ontology changes at `4e12a302`. Wheel SHA-256 was
`7e76406dc7603f5422330ff02667749c5fb6d4eb28ff4e9418389ab654af3086`.
Fresh installation selected schema v8. Both durable PR suites passed (216
distinct tests). The focused installed suite passed 104 tests, including
Hermes host custody ordering and the no-key learned subtype authoring,
selection and protected recall witness. A real older backup containing an
activated graph restored its exact authority record. The original verifier
validated its retained checkpoint, and the replacement refused to verify
without that key and did not provision a new one. Scoped Pyright, Ruff and
all 1,980 committed observation candidate pins passed.

This rehearsal left the durable receipt, writer succession and canonical
graph suppression open. The later batch below records receipt evidence.

## First-release implementation preflight

Baseline `30bf19f8`. The first-release plan and implementation index were
existing local planning edits. Other untracked work remains outside scope.
The v8 default, archived journal bytes, and serving gate are preserved.

| Production entrypoint and owner | Local proof and remaining dependency |
| --- | --- |
| `stage_replacement_restore` verifies the signed archive, custody ancestry and inert generation. `ProviderMemoryService.verify_retained_observation_ledger` invokes the semantic writer's exact activated replay and verifies embedded native group checkpoints. | The aggregate and native ledger readers use retained checkpoint authority. The real older-archive case verifies graph reconstruction and refusal when the key is missing, with no newly created key. An offline verification receipt and explicit writer transition remain unimplemented. |
| `forget --recovery ... enforce` calls the installed suppression recovery owner. Its currently authorized enforcement is limited to task and committed transcript targets. `GovernanceOperator` and the canonical atomic writer own graph directives and projection publication. | The existing activated-projection test proves refusal, with unchanged publication and projections. Exact native graph target resolution, a registered governance ledger entry and a custody-backed commit remain required. |
| `memorii-operator status` calls the operator's pinned local view and verifies registration through the control database's signed journal record. | Installed CLI tests cover absent, registered, pending and tampered registration with content-free responses. Registration is local evidence. The external seal remains a distinct verification. |
| `stage_recovered_base_catalog` stages catalog selection through the canonical catalog owner and governed CAS. | The canonical pointer record constructor is an exported owner interface shared with recovery. Record bytes and authorization are unchanged. The hosted Benchmark Contracts architecture check reproduced before the correction. |

The existing observation activation permits a higher writer epoch under an
activated historical binding only in the evidence-only path. The sealed
provider inventory holds opaque coordinates and cannot supply current writer
mode, epoch, or policy by reconstruction. The active [provider-custody design](../../provider-custody/design.plan.md)
owns the receipt and succession contract. It must pin the authorized historical
verifier and prove the staged archive's complete semantic ledger separately
from the runtime journal. It must also define compatible typed governance
publication and replay before changing the registered observation grammar.
The exact product hold remains in the [first-release gate ledger](../first-release.plan.md).

Read-only mapping and independent review covered the recovery verifier,
registered governance boundary and operator status. The installed status
command opens an authenticated journal. Registration describes the indexed
local view and conveys no independent-seal verdict. The activated-projection
refusal, older restore with a missing historical verifier, and compatible
fresh-process reopen passed together. The complete local selection of the
Benchmark Contracts and source-fingerprint steps passed 312 tests following
the catalog owner export. The baseline hosted failure ran on merge
`1688bd398f79e2c6091a0a5c875527ebccd8b25c` in
[job 141187715690](https://github.com/nrag/Memorii/actions/runs/46212049463/job/141187715690).
Local results do not close the final candidate gates.

## Writer and suppression closure batch

Implementation baseline `69dc3c39`. Storage retains the current typed
activated writer record in its own encrypted custody member and binds it to
the provider inventory and the replacement activation journal. Replacement
keeps the witness separately from its archived writer row. That witness is
an antirollback floor for maintenance. Advancing the live writer requires a
new independently sealed witness and an authorized continuity transition.
Existing catalogs, native serving, ontology and v8 selection stay in scope.

The semantic checkpoint owner's retained read paths validate with the
existing backend fingerprint and signature authority through a verifier
that refuses signing. Ordinary checkpoint creation continues to use the
writing owner. Focused tests cover positive reopen and tail replay, rejected
signing and forged signatures, and a real older replacement without the
historical key. Recovery tests cover the encrypted witness and carry into
successor custody. These fixtures exercise the preserved writer record and
archive integrity. They do not certify writer succession or suppression.

The proposed [integrated recovery contract](../../provider-custody/design.plan.md#proposed-integrated-recovery-contract)
retains historical checkpoint verification, one observation ordering, and
frozen legacy decoder identities. The existing activation fingerprints
reject additions to their selected registry. The receipt issuer's trust,
writer succession and governance registration must be resolved together
before provider serving can be safely composed. The existing hosted
[Benchmark Contracts repair](https://github.com/nrag/Memorii/actions/runs/46213766583/job/141193053360)
passed on predecessor `69dc3c39`.

The related [Unit Test Shard 5 rerun](https://github.com/nrag/Memorii/actions/runs/46213766583/job/141193053078)
also passed on `69dc3c39`. Both earlier failures exercised the private
catalog import fixed in `d581b0c7`. The next run exposed a separate
[semantic terminal suite collection failure](https://github.com/nrag/Memorii/actions/runs/46215448149/job/141198388607)
after a checkpoint regression added a node to the frozen 224-test suite.
The existing public checkpoint contract test now exercises a real signed
checkpoint and retained verification after reopen. It validates replay and
rejects signing and forged signatures. It retains its established node ID.
The corrected local shard plan retains all 224 nodes and seven measured
shards within the existing 600-second budget.
Observation-ledger installations need a typed governance commit that binds
the graph event, projection successor and ledger receipt together.
Until that contract exists, the canonical governance owner refuses projected
revocation before writing an inconsistent successor. An activated native
graph fixture confirms the signed tuple, replay authority and active
temporal and trust projections stay unchanged after refusal.
The native release checks reread bounded authority metadata on each socket
write. Representative live custody latency and unattended listener restart
after a seal change remain open.

## Signed historical receipt

The Level 3 recovery batch starts from `b98c3009`. Backup owner issuance
checks the stage attestation, rehashes the exact SQLite copy, replays the
activated observation ledger and graph, verifies the aggregate checkpoint
with the original retained verifier, and signs while the independent seal
still selects the enrolled issuer. Plaintext scratch lives in the partition
tree under the backup lifetime guard. Receipt issuance takes an independently
verified registry history and activation target. Issuer enrollment and
issuance currently use the owner API. The replacement CLI consumes the
receipt when planning and staging. Existing plans and markers without an
issuer or receipt retain their signed payloads.

Replacement staging checks the receipt against the archived publication and
canonical writer. The signed inert marker retains the proof, and the
independently sealed successor retains the issuer. In the older active-graph
fixture the original installation is unavailable after issuance. Reopening
retains the portable proof and the archive's writer; installed serving still
requires the original verifier or a registered authenticated successor
capable of historical replay.

Independent specification review recomputed 6,516 existing Profile 3
source manifest checks with zero mismatches. The accepted receipt
implementation covers archived graphs with a retained checkpoint. Receipt
issuer rotation, existing-custody issuer enrollment, and an installed
issuance command still need operator coverage. The ledger model trial did not
establish a production append or an activated writer transition.

An isolated macOS wheel built from `87206a3e` has SHA-256
`8ff137456f4486aa45b9c17d2f80e57e992d4cf564cc6fa2bc195cb57b7e58ef`.
Fresh install selected SQLite v8. All 18 focused installed checks passed
with warnings treated as errors, including the signed receipt through
replacement reopen, malformed or mismatched proof, interruption around
replacement publication, and the activated graph suppression refusal.
Ruff and scoped Pyright passed. All 1,982 package input pins matched.
The generic unit shard planner collected 5,428 tests within its configured
budget. The combined live rehearsal and release qualification remain
pending.

## Keyless archived replay

Implementation baseline is `4e49ae16`. Level 3 fidelity remains selected.
Receipt v2 binds the ordered and bounded original checkpoint signature
inventory. The replacement stage replays the exact archive in a private
read-only view before publishing a plan that requires historical replay.
The verification-only authority is scoped to that detached read and
consumes the full signed set. It creates no signing key or cache entry
for a live provider. Existing receipt v1 and maintenance plan encodings
stay compatible.

The canonical admission preparation experiment derived the next epoch
above the archived and independently retained writers and preserved the
stricter runtime mode. A standalone codec experiment derived the next
governance sequence and exact prior-head binding. No published target or
production dispatch recognizes these experimental forms. The current
activated writer guard and projection publication continue to deny such
a transition rather than publishing a detached graph authority.

The isolated macOS wheel at `5327c1e0` had SHA-256
`0f5247064c8243b710302f671d77692c7b46e6e1009e608659794e58094327cf`.
Fresh installation selected SQLite v8. All 19 installed checks passed
with warnings treated as errors. The older-archive rehearsal replayed
multiple native checkpoint signatures after isolating the original root
and forbidding any backend checkpoint-key access during replacement
stage. It reopened the signed receipt after the maintenance seal.
All 1,983 candidate pins matched and the independent source audit found
zero mismatches across 6,516 Profile 3 decoder pin rows. Ruff and scoped
Pyright passed. The combined serving rehearsal and release gates remain
pending.

## Sealed writer and semantic suppression

Implementation baseline is `0fe742f2`. Recovery uses a distinct
deployment-key pin for the Profile 4 target and retains Profile 3 wire
artifacts and installed source commitments. The reviewed plan binds the
target and exact suppression from independent custody. The writer owner
checks the current seal, archived inventory, successor epoch, registered
entry/result/head and full governance effects before committing the private
SQLite batch. The signed replacement activation binds the resulting
semantic proof and writer witness, and the seal owner replays the archive
and successor before activating it in read-only mode.

The installed macOS wheel built from the isolated rehearsal snapshot
(`9869ae095677afd26bd2e76c2e2ef82abfcc400adda2655633959cddc4900b45`)
passed 9 focused checks. Its replacement case used an older archive and
a real postarchive suppression, verified exact keyless replay, created a
fresh signer in a separate slot, cut over one writer and governance append,
and checked the revocation index and denial view after activation. The
wheel selected SQLite v8 on fresh install. This isolated snapshot was
built before the later provider-release changes.

The absence rehearsal used a claim introduced after the selected archive.
The sealed successor retained its denial, preserved the archived event
watermark, graph, references and projections, and signed a fresh checkpoint
at the same watermark. Missing source and runtime dependency coordinates
still fail closed when the archive cannot prove their absence.

Independent release review found that handing out a full provider object
would expose sibling reads outside the custody fence, and that a generic
published adapter could be paired with the wrong SQLite store. The narrow
scoped composition now creates its own view from the custody owner's
partition. It uses the verified historical prefix and verification-only
successor key binding, yields the exact suppression records sampled under
the seal, and keeps the freshly issued scope locked through handoff.

The independent review also found two defects in the supported path.
Historical native reads now carry the historical conflict-verification
mode into the receipt-bound verifier. Exact source suppression now excludes
the raw evidence record as well as its native projections.

Both isolated successor rehearsals passed after the Profile 4 evidence
codec was added. The applied case cut over and then wrote and reopened a
normal native group and source on a separate private copy. The absent
case recalled an unaffected native projection at its valid time. Fresh
scope succeeded on the authenticated read-only root, while the suppressed
projection, old handle and revoked fresh handle were denied. The
predecessor wheel refused a Profile 4 activation while preserving control
state. The protected active harness opening and semantic writes under
independent custody still need production composition.

The clean wheel from product commit `a9a6efda` had SHA-256
`882a1833ddcf37bd035834f65d90c62d17095c6d1d0019f8b1cc487f310b874a`.
Fresh installation selected SQLite v8 and all 58 installed checks passed
with warnings as errors. The package verification matched 1,990 pins.
Local checks also passed for the benchmark contract/source fingerprint
selection (312), scoped context production binding (146), native socket
release (8), and forget parity and source suppression (11). Ruff and
scoped Pyright passed. [Hosted PR gates for the code revision](https://github.com/nrag/Memorii/actions/runs/46225006447)
passed Benchmark Contracts, Unit Test Shard 5 and CodeQL. Unit shards 1,
3 and 4 used partially constructed atomic stores. Durable Storage
Integration used wall time to evaluate a grant with a fixed five-minute
expiry. `c6fd5481` corrects those fixtures. All six affected focused cases
passed locally with warnings as errors.

Active harness verification uses the same installation after cutover.
The signed Pi and OpenClaw endpoints exercise each enrolled source, a retry,
restart recall, exact-source isolation, suppression and a later revocation.
The provider writer runs an ordinary extraction terminal between these
steps so reopening checks both source-only appends and a native graph group.
The first combined rehearsal reached mode activation and exposed the
pending epoch left behind by an already committed suppression. The mode
owner continues to require settled suppression before activation. The
replacement prepares the exact settlement in the same sealed generation.
The frozen native socket rehearsal passed through capture, retry,
restart, scope denial, selective suppression and grant revocation for both
harnesses. It exercised the installed Python custody boundary and synthetic
Pi and OpenClaw source requests. The pinned upstream callback qualification
is a separate release lane. The protected launcher also measured 1,967
files from the real predecessor wheel and matched 6,516 historical decoder
pins against the running package without importing the predecessor.
Both combined present-claim and absent-claim rehearsals also appended a
native semantic group and a source finalization to the live successor,
reopened the ledger, and preserved the independent seal. Exercising the
Hermes bridge revealed a different recovery coordinate for captured turns.
The ordinary completion creates a derived operation on the retained source.
The handoff now verifies the exact captured-turn coordination, completion,
derived operation fence and original admitted source before resuming it.
The public Hermes callback rehearsal committed a new status fact, restarted,
recalled it, and withheld the previously visible archived owner fact in the
same scope. Its model response was scripted. Release-model and pinned host
certification have separate evidence.

The active native boundary now takes the graph revision from one indexed,
authenticated event-batch read after startup verifies the archive and tail.
The combined rehearsal passed with full memory snapshots and semantic replay
forbidden on native source dispatch. Semantic restore also applies retained
structured-grant denials in the candidate before signing its publication.
Startup refuses an active serving grant that disagrees with a retained
terminal denial. Learned catalog selection must match the current seal to
serve; a differing archived selection remains available for maintenance.

Next action is to pass the combined active-harness rehearsal for registered
provider writes and release. The installed operator must carry the verified
historical configuration through stage, seal and activate. The runtime must
keep ordinary semantic publication bound to current independent custody and
preserve the cutover proof when replay advances beyond the first governance
entry. Qualify those paths on the exact supported host artifacts.

Use the [authority table](../validation.md#authority-mutations-and-durable-contracts)
and existing signed backup, restore and generation owners. Persist independent
pending and sealed authority, verify the archive history prefix and stage the
new root inert. Prove normal and older readers refuse before the independent
seal. Current suppression and holds survive. Require fresh issued authority.

Run older restore, backup fence, governance, installed loss-of-host,
interruptions, unavailable custody and rollback proof. Record exact caller
and evidence families before freezing the milestone.

## Local implementation evidence

Typed independent custody now verifies signed pending/complete authority,
checks exact predecessor and participant effects and refuses stale or
unsealed input. The control bundle format binds signed member inventory to
the anchor and reuses encrypted snapshot custody. This lower-level mechanism
supports a tested replacement from an older archive after moving the old root
away. The integration proof independently holds the latest signed state,
interrupts at pending publication, retries the exact transition, rejects
opening the inert root, retains suppressions and activates only after seal.
The focused recovery suite passed 18 tests. Managed backup manifests bind
the selected spool identity and high-water in the same snapshot barrier.

The maintenance composition now exports current signed control, finalized
tuple, suppression and terminal read-grant denial state under independent
custody. An unavailable custodian prevents the prepared read-grant
transition. The integration test interrupts after the epoch write and after
the audit write, then retries the exact operation and verifies one effect in
the sealed bundle. A replacement after loss of the live root preserves
actual postarchive suppression and grant denial. Reusable bearer material
and owner capability are absent from the bundle. The 56 focused recovery,
operator and backup tests passed.

The next maintenance slice registers an exact signed mode owner. It retains
pending custody before writing the local quarantined mode effect, seals the
exact successor, and releases the root only after local activation. Tests
interrupt both after local effect and after sealing, prove idempotent retry,
and verify that ordinary mode changes and held partition openers deny.
The 57-test focused suite passed. This slice requires the exact retained
publication and has an internal entrypoint. Ordinary data-head drift and
other production authority writers still need closed composition.

The maintenance forget owner retains independent pending authority before
its suppression write and seals the exact suppression and signed epoch
effect. The focused proof restarts after the file-only and local control
cuts, then reconciles one suppression and one journal effect. Legacy direct
forget and retention deny after custody selection. Nineteen related focused
tests passed. Active-mode custody composition and erasure remain open.

Full production replacement recovery still needs the complete authoritative
live deny-state writers and codecs, physical custody failure-domain
qualification, historical signer rotation, a bounded streaming journal
reader, and process cuts across every public opener and delivery worker.
The offline reader fails closed above its 16 MiB metadata bound. The
installed maintenance route cannot activate live serving.
