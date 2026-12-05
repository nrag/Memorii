# Memorii

Memorii is a framework-neutral memory plane for agent systems. It turns
provider events and explicit memory writes into typed, auditable memory state
while preserving raw observations, provenance, lifecycle history, execution
state, and task-local reasoning state.

> Memorii is designed for agents that must remember ongoing work, not only
> retrieve similar conversation fragments.

> [!IMPORTANT]
> Memorii is under active development. The repository currently provides
> production-shaped memory components, deterministic contract tests, runtime
> memory-evolution benchmarks, and a Hermes-facing integration. It has not yet
> established agent-level task improvement, production-scale operation, or
> readiness for unguarded durable writes from ordinary chat.

## Why Memorii

Most memory systems flatten state into a collection of documents to retrieve.
Memorii keeps different kinds of memory and reasoning state explicit so that
an agent can answer questions such as:

- What did the user actually say, and where is the evidence?
- Which facts are current, historical, superseded, or uncertain?
- What work remains, what is blocked, and what has already been verified?
- Which hypotheses are candidates rather than committed conclusions?
- Can this task be resumed deterministically after a process restart?

Memorii is not a vector database, a chat-history wrapper, a generic RAG
library, a single unified memory graph, or a system that writes model guesses
directly into long-term memory.

## Architecture

The production-facing memory-evolution path is:

```mermaid
flowchart LR
    A["Provider event or explicit memory write"] --> B["Durable raw observation"]
    B --> C["Typed extraction"]
    C --> D["Schema, semantic, provenance, and evidence validation"]
    D --> E{"Eligible to affect memory?"}
    E -- "No" --> F["Audit evidence, abstention, or classified failure"]
    E -- "Yes" --> G["Entity resolution and claim lifecycle"]
    G --> H["Conflict and temporal resolution"]
    H --> I["Transactional memory-graph projection"]
    I --> J["Scoped retrieval, recall, and next-step state"]
```

Three graph/state boundaries are deliberately separate:

- **Execution graph:** persistent work, dependencies, invariants, artifacts,
  tests, decisions, and statuses.
- **Solver graph:** task-local hypotheses, observations, actions, assumptions,
  justifications, belief overlays, and unresolved questions.
- **Memory-evolution graph:** derived entities, claims, evidence, relations,
  lifecycle state, contradictions, and temporal retrieval views.

Raw observations remain the source of truth. Derived graph state is a validated,
replayable projection; it does not replace the raw event history.

### Conceptual Overview

<img width="1536" height="1024" alt="Memorii memory plane with separate execution and solver graphs" src="https://github.com/user-attachments/assets/44d7b3ee-1559-49d9-87e3-b070bb8185aa" />

## Implemented Capabilities

The current codebase includes:

- typed transcript, semantic, episodic, user-context, execution, and solver
  memory contracts
- explicit candidate-versus-committed state and conservative promotion
- persistent execution graphs and task-local solver graphs
- provider ingestion and retrieval through `ProviderMemoryService`
- Hermes-facing lifecycle hooks through `HermesMemoryProvider`
- default-on runtime memory evolution in normal provider composition
- rule, LLM, and hybrid extraction modes with classified outcomes
- entity resolution, claim lifecycle, contradiction handling, temporal
  semantics, and deterministic graph projection
- scoped, lifecycle-aware retrieval with explicit abstention for ambiguous
  entity, graph, scope, or temporal constraints
- caller-supplied delivery IDs and idempotent replay across partial-turn and
  process-restart recovery
- transactional memory-plane commits, crash-atomic filesystem persistence, and
  fenced evolution-operation leases
- work-state, decision-state, prefetch, recall, and next-step tools
- typed benchmark artifacts, calibration reports, reproducibility
  fingerprints, and revision-bound live-gate contracts

Runtime memory evolution is part of the standard provider composition. Durable
recovery across process restarts requires a persistent memory-plane store; the
standalone default composition remains in memory.

## Quick Start

Memorii requires Python 3.11 or newer. From the repository root:

```bash
cd memorii
python -m pip install -e '.[dev]'
```

Run the deterministic unit suite:

```bash
python -W error -m pytest tests/unit -p no:cacheprovider
```

Run a credential-free runtime memory-evolution smoke evaluation:

```bash
python -m memorii.tools.run_eval \
  --suite memory_evolution_runtime_v1 \
  --mode all \
  --dry-run \
  --storage-root .memorii \
  --sim-profile smoke \
  --seed 7
```

Dry-run LLM and hybrid modes use deterministic fake extraction to validate
composition, artifacts, alignment, judges, and calibration. They do not make
provider calls and do not measure live model quality.

For provider configuration and live execution, see
[Environment Configuration](docs/design/environment_config.md). Live gates
consume credentials and are meaningful only when intentionally bound to an
exact clean revision.

For an initialized managed installation, use the operator CLI to inspect its
mode and revisions and check its health. Pass the installation root that
contains `control/`, rather than the SQLite file or the legacy JSONL directory.

```bash
memorii-operator --installation-root /path/to/installation status
memorii-operator --installation-root /path/to/installation doctor
```

Review the `status` of each finding in the `doctor` output. The command can
print warnings or errors and still exit successfully. Pending outbox entries
indicate that the runtime has queued work; check for a target receipt before
treating the work as delivered.

Managed storage is private to the account that runs Memorii. Create new roots
under an operator-controlled path whose ancestors other accounts cannot
replace. Keep host credentials separate from the installation. On macOS, use
a location without inherited extended ACLs on the managed directories or
files. Memorii refuses those ACLs because they can grant access beyond the
POSIX mode.
If an existing installation reports unsafe permissions, stop its sidecar and
other writers. As the storage owner, run
`memorii-operator --installation-root /path/to/installation repair-permissions`,
then run `status` before restarting. Repair checks ownership and file types.
It does not follow links or repair backups stored outside the installation.
Use permission repair for a mode error in a root that has stayed under the
owner's control. Another account can retain an already-open file descriptor
after a mode change. For a root exposed to other accounts, recover to a fresh
private root before resuming writes.

Owner-authorized commands take `--owner-principal` and `--capability-file`
before the subcommand. Store the issued capability as exactly 64 lowercase hex
characters in a regular file readable only by the operator. Use
`--recovery-key-file` on both `backup create` and `backup restore-stage`.
It accepts exactly 32 raw bytes in a regular owner-only file. Keep that key
independently from the backup archive.

For a restore on the same installation, switch to `read_only` and run
`backup restore-plan` against the archive. Use `backup restore-stage` with
that plan and an owner-only recovery key file. Then use
`backup restore-preview-stage` to review inventory changes and obtain the
preview digest. All three steps leave the live SQLite data in place.

- Use `backup restore-activate-current` for a staged backup at the exact live watermark.
- For an older backup, acknowledge data loss in the plan and pass the reviewed preview digest to `backup restore-activate-older`. The installation stays in `read_only`, with prior-generation deliveries held.
- Use `backup upgrade-runtime` with an exact-current preview to upgrade a signed v4, v5, or v6 runtime to v7. The upgrade retains the original batches and holds prior-generation deliveries. Host authorization must be renewed for the selected generation.

After selection, reopen the installation and inspect its status before
changing its mode. Owners can use `reconcile-delivery plan-reject` and
`reconcile-delivery reject` to decline a specific held delivery with a
reviewed plan. The decision leaves the original delivery and any historical
receipt in the signed history.

## Provider Integration Surface

`ProviderMemoryService` is the production-facing composition boundary.
`build_provider_memory_service_from_env(...)` creates the environment-aware
runtime and reconciles recoverable evolution operations at startup. Direct
`ProviderMemoryService(...)` construction is deterministic and does not read
process configuration implicitly.

The current provider surface includes:

- `sync_event(..., operation_id=...)`
- `apply_memory_write(..., operation_id=...)`
- `prefetch(...)`
- `retrieve_evolution_decision(...)`
- `handle_tool_call(...)`
- `reconcile_memory_evolution()`

The Hermes integration exposes turn synchronization, session-end,
pre-compression, explicit memory-write, and delegation hooks. Every mutating
hook requires a stable caller-supplied `operation_id`; retries must reuse that
ID so replay remains idempotent.

### Hermes External Memory Provider

The v8 Hermes support scope covers completed-turn memory, authorized semantic
and catalog recall, and recall after restarting the same local profile.
Managed task enrollment, checkpoints, and task resume in stock
Hermes are deferred. Use an enrolled Pi or OpenClaw session for managed task
continuity. [V8 support scope](docs/design/v8_release_readiness.md#scope-and-sequence)

Use the first-party Docker image with a persistent Hermes home:

```bash
docker build -f Dockerfile.memorii -t hermes-memorii .
docker volume create hermes-memorii-data
docker run -d --name hermes-memorii -e HERMES_HOME=/opt/data \
  -v hermes-memorii-data:/opt/data hermes-memorii tail -f /dev/null
docker exec hermes-memorii /opt/hermes/.venv/bin/memorii-hermes authorize-local-level2 \
  --hermes-home /opt/data --acknowledge-openai-egress
docker exec hermes-memorii /opt/hermes/.venv/bin/hermes config set memory.provider memorii
docker exec hermes-memorii /opt/hermes/.venv/bin/hermes memory status
docker exec hermes-memorii /opt/hermes/.venv/bin/memorii-hermes inspect --hermes-home /opt/data
docker restart hermes-memorii
```

Authorization creates the profile-local Level 2 sidecar and explicitly
acknowledges model egress. `inspect` reports persisted sources, terminal
outcomes, graph changes, and retrieval projections. Restart reopens the same
`/opt/data/memorii` store.

Hermes passes the active profile's `hermes_home` to the provider. A configured
factory receives `<hermes_home>/memorii` as its storage root; the Hermes home
is supplied at initialization and does not need to exist before Hermes starts.

Restart Hermes after selecting the provider. The same profile reopens its
existing Memorii state on restart. To disable the integration, select another
`memory.provider` (or remove that configuration) and restart; this leaves the
local `<hermes_home>/memorii` directory untouched.

After authorization, `hermes memory status` should report the `memorii`
provider as available.
Hermes normally supplies completed transcript messages, which makes replay IDs
stable and distinguishes equal text at different transcript positions. If a
host omits messages, Memorii deterministically hashes the session and turn
contents: retries remain idempotent, but identical consecutive turns cannot be
distinguished until transcript messages are supplied.

A configured Hermes host uses `build_started_hermes_memory_provider(service=...)`.
The builder activates or reloads the observation ledger, then runs pending-work
recovery and one bounded monitoring pass before returning the provider. Plain
`HermesMemoryProvider(...)` construction does not activate storage. Graph
observation and ingestion-time attestations remain on-demand authenticated
calls.

An ordinary Level 2 Hermes installation can opt into Luna with local Stanza
recovery. Install the `luna-stanza` package extra and stage the pinned English
assets under `<hermes_home>/memorii/luna-stanza-assets`. The profile verifies
the assets against its bundled checksums before authorizing the installation.
Use the reviewed Luna release SHA-256 for that deployment.

```bash
memorii-hermes authorize-local-luna-stanza \
  --hermes-home "$hermes_home" \
  --model-release-sha256 "$luna_release_sha256" \
  --acknowledge-luna-egress-and-stanza-memory
```

Restart Hermes after authorization. If three Luna calls fail with confirmed
retryable errors, Stanza can propose one affirmative English project owner or
absolute ISO deadline for independent validation. The
[extraction eval](evals/source_extraction/README.md#governed-luna-and-stanza-recovery)
exercises the same recovery logic with controlled failures and the frozen
English and Spanish notes.

The semantic-ingestion component is ready for early real-world Hermes testing.
This does not certify full agent behavior or a production release. See the
[Agent Integration Readiness Plan](docs/plans/agent_integration_readiness.md)
for the remaining evaluation and operational requirements.

### Managed Task Resume And Memory In Pi And OpenClaw

The installed operator can create a task and enroll one native source from a
new private installation. These commands assume the operator and local host
can securely access their respective private credential files.

```bash
mkdir -m 700 "$HOME/memorii-local"
root="$HOME/memorii-local"
memorii-operator --installation-root "$root/installation" --owner-principal owner:local \
  init --capability-output "$root/owner.cap"

# Choose a future ISO-8601 time and the exact native session in your host.
expires_at="2030-01-01T00:00:00+00:00"
memorii-operator --installation-root "$root/installation" --owner-principal owner:local \
  --capability-file "$root/owner.cap" runtime-grant enroll-native \
  --operation-id provision-personal-pi --principal local:pi \
  --native-source '{"kind":"pi","session_id":"personal-pi"}' \
  --expires-at "$expires_at" --goal "Retain context for this task" \
  --credential-output "$root/pi.credential"

memorii-operator --installation-root "$root/installation" --owner-principal owner:local \
  --capability-file "$root/owner.cap" serve
```

Use a short expiry appropriate for the session. The enrollment receipt gives
the task ID and command grant ID. Set the host's credential path to the private
file and use the task ID in the host environment. For OpenClaw, enroll a
separate exact gateway session with `"kind":"openclaw"` and its own credential
output. Use the ready loopback URL printed by `serve`. Run the foreground
command under a local supervisor for restart.

Repeat the same enrollment arguments after an interrupted setup. The stored
operation ID rejects changed arguments. If an active credential file is
lost or needs rotation, issue a new operation with the same task and source
and `--replaces-grant-id`, using a new private file. The prior namespace stays
revoked, and its native recall and pending proofs require separate owner
reconciliation. The task itself remains the same. Stop and restart the local
sidecar without recreating its grant or task state.

The installed initializer registers a private SQLite intake spool on a new
installation. For an existing installation using the old intake files, stop
all sidecars, drains and older readers, enter `read_only` mode, and run
`memorii-operator runtime-spool register` with the same owner credentials.
Verify the registration before resuming. The supported backup command
includes the registered spool and its exact admitted sequence.

Use `memorii-operator status` to inspect readiness, effective mode, verified
generation and queue counts. Add `--backup-archive PATH` to verify the selected
archive and see its age. A root awaiting publication recovery reports offline.
`custody_state: registered` authenticates local registration. Use the
recovery commands with the independently retained media to verify custody.

#### Renew The Ordinary Publication Budget

On an active registered installation, `status` reports
`ordinary_publication_budget` with entries used, the entry limit and the
number of ordinary publication attempts remaining. A committed or aborted
attempt uses two entries, and a native turn can use several attempts. The
allowance starts at the latest signed mode activation. Use
`recovery verify-ordinary` with the independent media to verify the suffix
from the current custody seal separately.

Schedule renewal while ordinary publication attempts remain. Stop the host,
sidecar and managed drains. With the existing owner capability and independent
media, run `recovery change-mode` with `--target-mode read_only`, the
`--expected-control-revision` from `status`, a unique `--operation-id` and a
`--reason`. After it succeeds, get the new revision from `status` and use a
different operation ID to change back to `active`. If a transition is
interrupted, retry its exact arguments. The new active mode restores the
publication allowance and retains existing denials. Confirm the allowance in
`status` before restarting the sidecar and host.

#### Rehearse Backup And Restore

For a same-installation rehearsal before custody registration, stop the
host, sidecar and drains. Enter `read_only` using the current control
revision from `status`. Use a fresh archive path, an empty staging path,
and an owner-only 32-byte data recovery key file retained separately from
the archive.

```bash
umask 077
operator=(memorii-operator --installation-root "$root/installation" \
  --owner-principal owner:local --capability-file "$root/owner.cap")
"${operator[@]}" backup create --archive-root "$root/backup" \
  --reason "restore rehearsal" --recovery-key-file "$root/data-recovery.key"
"${operator[@]}" backup verify --archive-root "$root/backup"
"${operator[@]}" backup restore-plan --archive-root "$root/backup" > "$root/restore-plan.json"
"${operator[@]}" backup restore-stage --plan-file "$root/restore-plan.json" \
  --staging-root "$root/restore-stage" --recovery-key-file "$root/data-recovery.key"
"${operator[@]}" backup restore-verify-stage --plan-file "$root/restore-plan.json" \
  --staging-root "$root/restore-stage"
```

Review the plan and verify the staged copy before deciding whether to select
it. For an unregistered installation and an exact-current backup, use
`backup restore-activate-current` with the same plan and staging paths. Reopen
the installation and check `status`. Verify recall through a freshly enrolled
exact task/source credential where the installation requires re-enrollment.
An older archive requires a separate reviewed preview and explicit data-loss
acknowledgment. Keep prior-generation deliveries held until the owner
reconciles them.

For a lost host, use `backup replacement-plan`, `replacement-stage`,
`replacement-seal` and `replacement-activate` with the independent custody
media and documented original-host isolation. The stage is inert. Use
`replacement-abort` only before publication, and complete recovery forward
once publication is visible. Activation opens the replacement read-only.
Native serving requires fresh authority. Provider serving on a
custody-registered replacement remains unavailable while writer and
semantic suppression verification are pending.

If a development v8 installation predates the bounded native and catalog
selectors, take an exact-current backup in `read_only` mode. Stage it and use
`backup restore-preview-stage --raw-payloads` to review the backfill, then
`backup upgrade-runtime --raw-payloads` with the reviewed preview digest.
Reopen the installation and re-enroll eligible clients against the new
generation. The selected generation remains v8 and retains the signed history.
Exact ontology recall verifies the full snapshot and its latency can grow with
the retained graph.

The v8 distribution pairs the Python wheel with separate Pi and OpenClaw
asset archives. Verify the wheel and archive digests in the release manifest,
unpack each archive in its own directory, and run
`npm ci --omit=dev --ignore-scripts` there with Node 24.22.3 and npm 12.2.3.
Use the pinned host executable
from that directory's `node_modules/.bin`. Load `memorii-extension.ts` for
Pi or add the unpacked plugin directory to `plugins.load.paths` for OpenClaw.
The repository Docker recipes are validation targets.

For embedded deployments using the Python composition root:

Provision a task, an installation-issued host credential, a task-scoped read
grant, and a finite `resume_task` grant for that credential. Run
`RuntimeSidecar.for_managed_installation` on loopback under the storage owner.
Set `MEMORII_SIDECAR_URL`, `MEMORII_CREDENTIAL_PATH`, and `MEMORII_TASK_ID` in the
host process. The credential file belongs to the host account and requires
owner-only permissions.

- For Pi 1.7.0, select the session with `pi --session-id <id>` and set
  `MEMORII_PI_SESSION_ID` to that exact ID before loading the extension. The
  extension checks the native session ID again after a restart or fork.
  For headless Pi diagnostics, set `NODE_DEBUG=memorii`.
- For OpenClaw 2026.11.10, set `MEMORII_OPENCLAW_SESSION_KEY` in the gateway
  environment and target that same key with `openclaw agent --session-key
  agent:<agent-id>:<session-key>`. Restart the gateway after changing the pin.

The host submits a signed resume to the managed spool. Run
`memorii-consume --installation-root <root> --managed --drain` as the storage
owner to commit pending commands. The task can be read from the authenticated
state endpoint after a restart.

To enable user-message capture and recall, issue a finite
`memorii-operator runtime-grant issue` grant with `--kind resume_task`,
`--kind record_observation`, exactly one `--task-id`, and
`--native-source '{"kind":"pi","session_id":"<native-id>"}'`. For OpenClaw,
use `"kind":"openclaw"` and the exact gateway session key, then set
`plugins.entries.memorii.hooks.allowConversationAccess` and select `memorii`
in `plugins.slots.contextEngine` in that gateway. Use a dedicated
operator-controlled local profile for this exclusive context-engine slot.
Recall is assembled as quoted user data for the current request. Forwarded
or shared-channel sender identity is outside this binding.

Capture retains user text through governed admission, then commits a signed
observation. The owner drain can recover a staged observation after a sidecar
interruption. The enrolled session can recall up to four committed messages
after restart. `memorii-operator runtime-grant revoke --grant-id <id>`
withdraws future capture and recall under that enrollment.
Source-level suppression uses the existing forget controls. To include a
captured message in a task lifecycle archive, the owner explicitly issues its
exact runtime source release with
`memorii-operator runtime-source-grant issue-native --entry-file <committed-spool-entry>`.

## Correctness And Safety Contracts

Memorii is designed around fail-closed boundaries:

- model output is candidate data until schema, semantic, provenance, evidence,
  and lifecycle policy checks pass
- failed extraction does not commit memory
- deferred or ineligible modalities may remain audit evidence but cannot become
  active truth
- unknown persisted lifecycle values are rejected rather than coerced
- public provider mutations require stable, non-empty delivery IDs
- filesystem commits expose the old or new complete snapshot, not a partial
  intermediate state
- evolution operations use renewable fenced leases, bounded stale recovery,
  and terminal exhaustion
- expired workers cannot commit after losing lease ownership
- production extraction and retrieval cannot consume benchmark oracle state
- ambiguous retrieval constraints abstain or fail closed rather than silently
  broadening the query

Unknown, ambiguous, insufficient-evidence, and needs-test outcomes are valid
system states.

## Benchmarks And Evidence

Memorii keeps code-level, plumbing, live-component, and agent-level evidence
separate:

```mermaid
flowchart TB
    A["Unit and contract tests"] -->|"Code invariants"| B["Credential-free simulator and runtime dry runs"]
    B -->|"Plumbing, artifacts, alignment, and judges"| C["Revision-bound live runtime statistical gate"]
    C -->|"Memory-component quality"| D["Future agent-system evaluation"]
    D -->|"Agent policy and task outcomes"| E["Production-readiness decision"]

    style A fill:#e9f5db,stroke:#4f772d,color:#132a13
    style B fill:#fff3bf,stroke:#d4a017,color:#3d3000
    style C fill:#ffe8cc,stroke:#d9480f,color:#4a1600
    style D fill:#dbeafe,stroke:#2563eb,color:#102a56
    style E fill:#e5e7eb,stroke:#4b5563,color:#111827
```

| Suite | Primary evidence |
| --- | --- |
| `memory_lifecycle_v1` | Lifecycle decision contracts and semantic lifecycle traps |
| `memory_evolution_v1` | Hand-authored memory-evolution scenarios |
| `memory_evolution_sim_v1` | Reconstruction and judge behavior over visible latent-simulator inputs |
| `memory_evolution_runtime_v1` | Production-shaped extraction, validation, projection, retrieval, and artifact plumbing |
| `retrieval_corruption_v1` | Retrieval behavior under noisy or corrupted state |
| `execution_graph_v1` | Execution-state and resume behavior |
| `hotpotqa_v1` | Deterministic external-task adaptation |

Important interpretation rules:

- fake-oracle execution validates plumbing and is never provider success
- runtime dry runs do not prove semantic quality from a live model
- live evidence is valid only for the exact clean revision and declared run
  identity that produced it
- a passing component gate does not establish agent policy quality, recovery
  behavior, tool-use strategy, or end-to-end task improvement

Example deterministic HotpotQA artifacts are available as a
[canonical JSON report](docs/examples/benchmarks/hotpotqa_sample_report.json)
and a [Markdown summary](docs/examples/benchmarks/hotpotqa_sample_report.md).

## Current Limitations

Memorii is not yet ready for:

- controlled or broad agent-system deployment without a separately approved
  agent-level evaluation
- unguarded durable fact or preference writes from ordinary chat
- claims of production-scale throughput, distributed operation, or operational
  maturity
- claims that benchmark performance implies improved agent task outcomes
- automatic confidence caps, learned calibration, or broad
  reference-augmented retrieval

Graph-derived current truth is not yet fully integrated into every next-step
selection path. The current default-on memory-evolution component also has no
runtime disable flag; an operational rollback mechanism is required before an
agent integration pilot.

## Documentation

- [Memorii Specification](docs/design/memorii_spec.md)
- [Storage Details](docs/design/memorii_storage_details.md)
- [Event Model](docs/design/event_model.md)
- [Implementation Rules](docs/IMPLEMENTATION_RULES.md)
- [Runtime Memory Evolution](docs/design/memory_evolution_runtime.md)
- [Semantic Temporal Retrieval](docs/design/semantic_temporal_retrieval.md)
- [Prompt Contracts](docs/design/prompt_contracts.md)
- [Latent Graph Simulator](docs/design/latent_graph_simulator.md)
- [Runtime Benchmark](docs/design/memory_evolution_runtime_benchmark.md)
- [Benchmark Certification](docs/development/benchmark_certification.md)
- [Agent Integration Readiness](docs/plans/agent_integration_readiness.md)
- [Engineering Hardening Closure Matrix](docs/plans/engineering_hardening_closure_matrix.md)
- [Contributor And Agent Guide](agents.md)

## Development

Run the normal local checks from `memorii/`:

```bash
python -W error -m pytest tests/unit -p no:cacheprovider
python -m ruff check memorii tests
pyright --pythonpath "$(python -c 'import sys; print(sys.executable)')"
```

Follow [Static Tooling](docs/development/static_tooling.md) for wheel/package
verification and deterministic benchmark smoke commands. Normal pull requests
run the `Unit Tests` and `Benchmark Contracts` checks. The live runtime
statistical gate is a separate candidate-acceptance check bound to an exact PR
head, not a substitute for deterministic pull-request checks.

## License

See [LICENSE](LICENSE).
