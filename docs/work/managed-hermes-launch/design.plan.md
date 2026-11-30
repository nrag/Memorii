# Managed Hermes launch and task binding

- Work ID: managed-hermes-launch
- Work type: design
- Delivery fidelity: Level 3, first production release
- Status: proposed
- Coordinator: Codex
- Created: 2026-11-29
- Last updated: 2026-11-29
- Parent WorkPlan: [v8 release delivery](../v8-release-readiness/implementation.plan.md)
- Related WorkPlans: [release remediation](../v8-release-readiness/remediation.plan.md), [installed operator](../v8-release-readiness/milestones/installed-operator.plan.md), [managed recovery](../v8-release-readiness/milestones/managed-recovery.plan.md)
- Canonical inputs: [v8 release readiness](../../design/v8_release_readiness.md), [durable runtime](../../design/durable_execution_and_solver_runtime.md), [Hermes trial](../../design/hermes_conversation_memory_trial.md)
- Expected outputs: a reviewed contract for the installed managed Hermes launch, enrollment, callback authority, and exact-artifact verification

## Objective and problem definition

An installation owner can install the exact wheel into the pinned Hermes profile,
explicitly enroll one primary CLI session against a durable task, and verify the
same authorized state, checkpoint and next step after restart and an independently
sealed replacement. Today's documented setup can create a legacy store. Its
registered replacement proof injects authority through Python. The registered
primary has no equivalent Hermes writer composition. The task tools and state
ports have no installed Hermes caller.

## Completion contract

Freeze the design only after the pinned callback probe and the primary and
replacement authority experiments resolve the open boundaries. Completion
requires a revision-bound candidate digest, explicit ownership and closed
inputs for each path, an exact-artifact acceptance plan, and independent spec,
correctness and test review with every approval finding dispositioned.

## Scope and non-goals

Cover explicit owner provisioning, first-party launch and recovery inputs, task
binding, checkpoint and next-step callbacks, and the protected semantic and
catalog read and model-profile regressions. First production release is the
parent delivery target, so the design must support exact artifacts, interruption,
recovery and rollback. This packet excludes runtime sizing, custody renewal,
changes to Pi or OpenClaw, shared or delegated managed Hermes sessions, and new
prompt, catalog or model-approval semantics. Packaging qualification, live
certification and distribution signing remain with the parent release operation.

## Sources of truth and constraints

Apply [AGENTS.md](../../../AGENTS.md) precedence. Relevant contract anchors are
the [core spec](../../design/memorii_spec.md), [storage details](../../design/memorii_storage_details.md),
[event model](../../design/event_model.md), [implementation rules](../../IMPLEMENTATION_RULES.md),
the [v8 installed journey and recovery](../../design/v8_release_readiness.md#installed-operator-journey-and-distribution),
and [durable API and concrete host bindings](../../design/durable_execution_and_solver_runtime.md#api-and-tools).
The [Hermes trial](../../design/hermes_conversation_memory_trial.md) governs the
existing local profile's consent and egress, and the [deployment runbook](../../development/observation_activation_deployment.md#replacement-operator)
documents current recovery. Preserve v8, signed publication, distinct semantic
and runtime revisions, candidate/committed labels, and independent custody and
suppression. Model-visible output is a bounded view. A suggestion supplies no
permission to execute an action. Governed model certification and local egress
consent remain distinct.

## Requirements ledger and verification strategy

| ID | Requirement and source | Priority | Acceptance evidence | Status |
| --- | --- | --- | --- | --- |
| HML-01 | Public owner enrollment and exact launch from the wheel. V8 installed journey. | Required | New private v8 root, one exact task/credential/session grant. Retry returns the same enrollment or refuses a changed request. Crash cuts around handoff yield no serving partial enrollment. No legacy file creation. | Specified, composition open |
| HML-02 | Current registered primary and semantic replacement both serve the same supported host. V8 host matrix and recovery. | Required | Run the same documented launcher on fresh registered primary, restarted primary and sealed replacement. Independent media, writer/profile, current control and publication all match. Missing or stale authority denies before any callback effect. | Specified, primary bootstrap and historical replay feasibility open |
| HML-03 | Exact task binding and checkpoint-backed continuation through actual Hermes callbacks. Durable host bindings and next-step composition. | Required | State and next-step identify the selected task and verified revision. Pre-compress commits an idempotent signed checkpoint, resume verifies its signed tail after process death, and session switch cancels old release eligibility. Missing binding, wrong session, stale or withdrawn grant, suppression or unavailable custody returns zero task-derived content. | Specified, pinned callback provenance open |
| HML-04 | Existing protected memory/catalog and approved profile behavior under managed serving. V8 host matrix and Hermes trial. | Required | Same-process callback tests followed by a fresh process observe protected recall and catalog access within scope. Denial and revocation yield no protected data. No-key mode makes no model calls. A deterministic Responses witness checks the existing `gpt-4.1-nano` profile, separate from live release certification. | Specified, managed exact-wheel witness pending |

## Existing system and production entrypoint bindings

Revision inspected is `27d22858ccfcb5d6adc88a0431d2cd9904912fdc`. Mapping searches
covered the installed entry points in `memorii/pyproject.toml`, Hermes factory,
provider and recovery modules, runtime ports, enrollment and operator CLI, and
callers of `configure_hermes_recovery`, `RuntimeTaskBinding`, and `RuntimeModelTools`.

| Requirement | Trigger and composition root | Arguments and owner chain | Caller count and evidence | Status |
| --- | --- | --- | --- | --- |
| HML-01 | `memorii-operator init` and `memorii-hermes authorize-local-level2` | The former takes exact root, owner principal and private capability destination, and initializes managed state and spool. The latter takes canonical home and egress acknowledgment, and writes the profile-local identity and authorization. | One installed initializer and one installed local authority console script. `runtime_operator.py` initialization and `hermes_local_authority.py` CLI. | No installed Hermes enrollment or managed launcher caller. `enroll-native` accepts only Pi/OpenClaw scope. |
| HML-02 | Hermes provider discovery via wheel metadata, then `MemoryManager.initialize_all` invokes `MemoriiHermesMemoryProvider.initialize` | Provider passes root `<hermes_home>/memorii`, session, raw user, agent, platform, agent context/workspace and parent evidence. Provider factory discovery uses the first-party entry point. `hermes_recovery.open_hermes_recovery` requires exact root, custody, trust, private control key, owner capability and historical replay if applicable. | One installed provider and one factory. Zero installed configuration callers. The replacement test supplies `configure_hermes_recovery` and historical replay directly. | Registered primary semantic fence currently requires recovered semantics. Installed archive inputs currently reconstruct native history only. |
| HML-03 | `prefetch`, `handle_tool_call`, `on_session_switch`, `on_pre_compress` | Current wrapper has no typed runtime port. The bridge routes completed-turn/catalog tools, updates session locally on switch, and waits on pre-compress. Embedded state ports accept an in-memory principal binding and issue their own short read grant. | Zero stock managed authority or runtime dispatcher consumers. `test_runtime_checkpoint_tail.py` exercises embedded ports. Compatibility wrappers construct them in test fixtures. | Proposed exact owner grant, checkpoint and next-step wiring below. |
| HML-04 | Pinned host completed-turn, prefetch and catalog callbacks | `hermes_factory` validates profile material and local authority. Existing `protected_release` rechecks recovered semantic custody for supported reads. | One first-party callback bridge. Pinned `MemoryManager` test exercises actual semantic manager methods on legacy storage. | Existing managed replacement has injected proof. Fresh and replacement public entrypoints remain unproven. |

## Proposed contract and authority boundaries

**Enrollment.** Keep one owner-managed installation. Use `memorii-operator` for
the owner-authorized task creation or explicit selection and private credential
handoff. Reuse the `ManagedRuntimeCommandService` prepare/dispatch receipt path
and exact principal check used by `ManagedHostEnrollment._task_for`. A proposed
`enroll-hermes` command takes an explicit operation ID, canonical Hermes home,
one already-known native session ID, expected primary subject, finite expiry,
private credential destination, and exactly one of task ID or typed goal.
Selecting an existing task requires the same principal. Retry binds every
selection input and destination and returns the same committed task/binding.
Changed inputs conflict. An interrupted handoff is inert until the canonical
owner completes it or rotates its unusable credential. The grant owner persists
installation, repository, generation, credential ID, principal, task, exact
source, epoch, expiry and permitted operations under the existing publication
and custody barriers. Read, checkpoint and semantic permissions are checked
separately. Prior-generation credentials are never reactivated by restore.

**Source and subject.** Propose a distinct `HermesSessionScope` variant in the
field that carries an authenticated host source. Its sole accepted form is the
Hermes discriminator, the verified profile-local installation ID and one exact
opaque native session ID. Preserve host identity and case without aliases,
wildcards, prefix matches or coercion. Deny empty, control-containing and
over-limit identifiers before lookup. Reuse the existing canonical agent and
local operator derivations. The enrollment subject binds that operator, the
primary agent and the verified raw-user consistency digest. The profile, agent
and raw-user consistency fields remain separate from the managed installation
and task identities. Validate canonical home, `cli`, `primary`, `hermes`
workspace and absent parent using actual callback evidence. If the pinned host
has a canonical primary context with no user value, a distinct explicitly
enrolled absent-user subject can be considered only after the host witness.
Conflicting user aliases, delegation, rewound or forked sessions, and caller-
supplied identifiers that differ from the active bound session deny managed use.
An exact enrolled session ID is a selector and requires independent subject
and credential verification.

**Launch and sealing.** The installed `memorii-hermes` launcher loads a closed
owner-only launch configuration into the stock provider lifecycle. The record
selects the canonical home, exact managed root, private capability and host
credential file references, independent custody and trust/key file references,
and an optional reviewed historical profile reference for replacement. File
paths are locators. Existing authority owners validate their contents, scope,
permissions and selected generation. The provider authenticates the local
profile, independent seal, current publication, spool and Hermes writer witness
before releasing or admitting callbacks. First primary activation requires a
Hermes-specific writer witness provisioned while serving is fenced. The owner
must seal the exact witness and active state before public launch. How the
existing owner creates that initial witness without protected serving is an
open feasibility boundary. Replacement uses the existing reviewed plan, stage,
seal and activation gate. An immutable historical Hermes deployment witness must
bind archive identity, original registry/decoder, local activation and package
digests to independently verified historical authority. It reconstructs the
old verifier solely for replay. Live authorization still needs current local
profile, sealed successor writer and new-generation enrollment. The proposed
supported replacement uses the same canonical Hermes home path and the three
retained private Hermes identity files described in the recovery runbook.

**Callbacks and eligibility.** The factory adds typed optional ports to
`HermesProviderRuntimeBinding` over the selected durable partition and shared
authorities. Install the binding at startup. On session switch, invalidate the
previous callback scope before resolving the new exact enrollment. Re-resolve
current scope under the publication/release barrier on every protected read or
mutation. In-flight work carries its original binding and loses release
eligibility when the active context changes. Prefetch appends the bounded typed
state rendering beside independently authorized semantic recall. Model tools use
the binding's principal and task and reject attempts to override scope through
arguments. Next-step uses the existing engine with scoped repository-backed
solver and overlay inputs from the same verified runtime revision. Missing
eligibility or an unverifiable checkpoint yields content-free denial. The
ordinary read remains available with a valid read grant before a checkpoint.
Pre-compress uses the canonical `checkpoint_task` command with separate write
permission, current expected revision, and an exact stable callback delivery
coordinate. Durable retry retains its prepared request and revision. Resume
uses the verified checkpoint and tail. When the pinned host supplies no stable
compaction coordinate, the callback cannot promise durable retry or derive one
from text, process-local counters or wall clock. An explicit authorized
checkpoint operation remains distinct and cannot satisfy this host callback gate.

## Alternatives, failure behavior and rollout

| Option | Tradeoff and disposition |
| --- | --- |
| First-party launcher with exact embedded authority | Proposed. It keeps the real Hermes callback surface and existing publication owners. Prove configuration handoff across the pinned host's initialization thread before fixing the transport or CLI syntax. A `ContextVar` alone may miss a worker thread. |
| Use native enrollment unchanged or trust the local sidecar alone | Rejected. Existing native grammar and provider profile are for Pi/OpenClaw. A home-bound Hermes consent record supplies neither task authorization nor independent current custody. |
| Proxy Hermes through the native sidecar | Rejected for this slice. It would need a new host transport and callback bridge and change who releases the existing semantic/catalog operations. |
| Infer task identity from all chats or hash pre-compress text | Rejected. Both lose explicit scope or stable delivery provenance. Prove original host coordinates or define the missing behavior through an approved host or scope change. |

Input decoders reject unknown fields, versions, source kinds, duplicate names,
ambiguous user aliases and unsafe file indirection. Wrong mode, publication,
seal, writer, task, source, expiry or grant epoch denies without scope-derived
data. Hold ambiguous or undelivered operations for owner reconciliation and
never silently repeat a command against an advanced revision. Emit only safe
status and reason codes. A legacy store uses the existing reviewed migration
path. A managed launch never writes to legacy data. Rollback requires a
verified compatible reader and the same monotonic custody. Otherwise keep the
profile offline.

## Identity and change impact

| Surface | Identity and owner | Impact and verification |
| --- | --- | --- |
| This packet | Work ID, requirement IDs and baseline SHA are planning or evidence identities only. | Sole change in this draft. Check repository diff, links and requirement coverage before freeze. |
| Installed commands and config | `memorii-operator` and `memorii-hermes` are existing behavioral identities. `enroll-hermes`, launcher and witness names are proposed. A Hermes source discriminator is behavioral. The config record, persisted scope and signed witness carry explicit protocol versions. | Source owner and grant/custody owners must define exact schema, membership, signature purpose and registry entries before freeze. Test rejected planning-like discriminator values in closed fields, legitimate protocol versions and opaque host identifiers separately. |
| Callback and command identities | `HermesProviderRuntimeBinding`, `checkpoint_task`, `memorii_resume_task`, state/next-step tool identities and signed task receipts are existing behavioral or protocol interfaces. | Reuse owners and original event/delivery coordinates. No storage-format change is proposed. |
| Test, artifact and gate identities | Pinned Hermes lifecycle, managed enrollment/recovery and package gates describe behaviors. Exact wheel digest, host image digest, dependency lock and CI revision identify artifacts. | The implementation changes will require current Package Smoke source/installed inventory, lifecycle/job selection and coverage assertions. No generated output changed in this packet. |

## Feasibility, progress and evidence

- 2026-11-29. Mapped the installed entry points and drafted the proposed
  authority flow. Existing package-smoke and Hermes workflow gates are at
  [PR Gates](../../../.github/workflows/pr-gates.yml). They do not currently
  establish installed managed task callbacks.
- Existing pinned-manager witness uses actual `initialize_all`, `sync_all`,
  `commit_session_boundary_async`, `prefetch_all`, and `shutdown_all` inside
  [the installed image probe](../../../memorii/tests/unit/tools/test_prepare_memorii_docker_context.py#L292).
  Its editable, legacy-store run proves callback ABI coverage only. The
  [stock interactive journey](../../../memorii/tests/integration/hostcompat/hermes_certification_journey.py#L107)
  records zero witnessed per-turn provider callbacks. The [replacement rehearsal](../../../memorii/tests/integration/test_hermes_bootstrap_v3_product.py#L250)
  uses Python injection. Exact wheel, pre-compress, case-complete grant denial
  and true stock CLI coverage are pending.
- Local deterministic dispatcher regressions exercised a missing signed
  checkpoint and a signed checkpoint with verified tail. They are local code
  evidence for dispatch and replay, not managed Hermes composition evidence.

## Assumptions, decisions and limits

The supported profile is the existing pinned local primary CLI profile, with an
operator-known session identifier. Owner control over private local execution
and custody is a governing assumption. The source format and launcher handoff
remain proposed. The open technical questions are whether the pinned host
exposes stable pre-compress/turn evidence and a production-facing session
selection, and whether the existing maintenance owner can provision and seal
the initial Hermes writer witness with serving fenced. Historical Hermes witness
format and verifier ownership also require proof before freeze. If the pinned
host cannot deliver the required hooks, the release owner must choose between
a separately verified supported host/profile change and an explicit release
scope change. The draft does not authorize an emulated callback substitute or
relax the current home-path binding for replacement.

The network-disabled container probe used the local pinned Hermes rehearsal
image `bbec12181ab0`. The host compression owner advertises a v2 checkpoint
callback. It passes normalized user and assistant evidence and the required
checkpoint flag, without an explicit compaction operation identifier. The
actual Hermes `SessionDB` and `MemoryManager` callback preserved persisted
row IDs 1 and 2 after reopening. A later same-text user event had row ID 3.
This proves the stable stored-row input when the caller passes persisted
rows. It does not establish that the stock CLI always passes those rows or
that an incoming row ID by itself proves membership of the enrolled session.
The synthetic probe SHA-256 is
`0d19f0f7f5f76839f0b6f9940dd691cc4cfd4315fe33259ee45b4f8a67872b05`
at `/private/tmp/memorii-hermes-checkpoint-capability-probe.py`.

The first-writer feasibility rehearsal on `27d22858` confirmed that the
stock factory refuses both exclusive lease contention and a writer bootstrap
against read-only mode. Headless owner composition under the existing
exclusive serving lease verified the configured local profile, activated and
verified the no-key ledger through the canonical published owner, and pinned
the first Hermes writer. A competing stock provider could not open under that
lease. Public registration and activation retained the same writer witness.
Stock managed primary startup still refused active semantic custody and did
not advance the signed head. The rehearsal left no JSONL store and made zero
model calls. Its script SHA-256 is
`afa05cf1af73106b75a525e0976bae830538d13f0d1074f31d4e1aa09f348c0a`
at `/private/tmp/memorii-hermes-first-writer.OcTeHI/rehearse_exclusive.py`.
The probe released the exclusive lease before calling registration. The
installed owner needs a shared exclusive sequence and a durable restart gate
across those operations before this can serve as production evidence.

## Review log

No candidate digest or independent review exists. Design status is proposed.

## Next action

Resolve the durable restart gate across the first-writer-to-registration
handoff and trace the independently authenticated historical Hermes witness.
Keep the pinned interactive callback witness as a separate prerequisite for
freezing the enrolled checkpoint contract. A stable original coordinate and all
required hooks permit freezing the proposed callback boundary. A missing or
unstable coordinate keeps the boundary open and triggers the host/profile scope
decision above. Keep intermediate identifiers hashed and record the exact host
and fixture digest, command and result in this packet.
