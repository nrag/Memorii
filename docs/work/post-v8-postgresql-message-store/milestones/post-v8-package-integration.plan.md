# Post-v8 MessageStore Package Integration

- WorkPlan: [Post-v8 PostgreSQL MessageStore Implementation](../implementation.plan.md)
- Status: proposed
- Approved source: `107234e90745341d77718e01aacf4dfa2c39462b`
- Feature comparison base: `898b202c6228f132f039927a039395592075c7b7`
- Integration target: pending post-v8 base selection
- Depends on: [Repository-owned installed gate](installed-message-store-verification.plan.md)
- Start condition: verified SQLite v8 merge and completion of the installed-gate milestone

## Purpose And Scope

Prepare an isolated Memorii integration revision with the approved
MessageStore changes, a clean gate, and enough evidence to open a post-v8
PR. Use the ordinary package entry point and supported backend configs.

## Sequence And Owners

1. Record the post-v8 target ref, exact base and release dependency. Compare
   the 18 paths in `898b202c..107234e9` with the actual target. Resolve
   package-owned changes and equivalent prerequisites deliberately. Direct
   comparison with `origin/main` at `885c7db7` shows 447 files and includes
   unrelated v8 and other work. Keep that full diff out of the integration.
2. Reuse the MessageStore entry point in `memorii/pyproject.toml`, runtime
   owners in `memorii/memorii/message_store*.py`, and the reviewed storage
   administration, signing key and native authority integration points.
   Confirm the target supports registered writers, scoped SQL authority
   revalidation, verified SQLite operation contexts and exact-current
   restore. If a missing target contract requires a change to v8 or expands
   agreed scope, record the prerequisite and stop that integration step.
3. Carry the governing design and verification gate into the same tree.
   Document package backend selection, PostgreSQL driver extra and fresh
   v2 setup, Unicode 15.0.0 expectation, and independent data and control.
   The factory opens a provisioned PostgreSQL namespace. Base the Level 2
   operator recipe on canonical DDL and genesis, the scoped runtime role,
   and installed fresh-provisioning evidence.
   Preserve current package defaults and staged SQLite v8 behavior. This
   milestone has no deployed gateway or VirtualEmployee binding.
4. Reconcile the full base-to-head surface and authority chains. Run the
   combined installed gate on the new revision. A change in base, package
   source or dependencies requires a new wheel and new evidence, while
   `107234e9` remains the reviewed reference. Prepare the PR handoff after
   integration review. The approval of an eventual PR is a separate step.

## Production Entrypoint Bindings

The planning preflight searched `memorii/pyproject.toml` and runtime and
test references to the factory, backend constructors and operation methods
at `107234e9`. There is one installed package registration and no bundled
MessageStore host consumer. The package factory is the supported composition
root. The synthetic host invokes it through the installed entry point.
Refresh the counts and file references on the selected target.

| Requirement | Factory, authority and durable outcome | Frozen installed evidence |
| --- | --- | --- |
| Backend selection and ordinary SQLite behavior | `pyproject.toml:140` registers `build_message_store` at `message_store.py:2144`. The verified host and lexical runtime select SQLite native enrollment (`:748`) or PostgreSQL (`:931`). SQLite writes use the current signed owner fence and exact-current restore retains its registered owner. | Installed SQLite notice settlement and PostgreSQL namespace and restore cases. |
| PostgreSQL transcript, search and notices | `message_store.py:991` checks signing key, role, workspace coordinate and independent control. `write` (`:1685`) and `bind_alias` (`:1519`) enter signed publication. `lookup`, `history` and `search` (`:1504`, `:1552`, `:1555`) authorize scoped revisions and handle the lexical projection separately. | Real lexical relation lock, current transcript, notice recovery and retargeted grant rejection. |
| Native extraction and protected recall | `extract` (`:1794`) binds current source, profile and effect. `GovernedReferenceProducer` calls the native validator under verified host custody and publishes the complete signed terminal. `recall` and `recall_supported` (`:2096`, `:2120`) check current audience and revisions before bodies and support reduction. | Native claim set, abstention, receipt, private evidence, origin deduplication and withdrawal. |
| Signed publication and restore | `_publish` (`:1727`) binds typed members to independent control. `_replay` (`:1123`) verifies ordering and roots. `recover` and `activate_restored` (`:1409`, `:1423`) check exact current authority and body liveness before release and activation. | Registry vectors and installed exact-head, authenticated-tail and workspace-denial recovery. |

The observed `origin/main` lacks prerequisites used directly by the approved
implementation. Check `StorageAdministrationService` registered writers and
verified operation context, `publish_memory_plane_batch` authority revalidation,
the exact-current restore method on `BackupRestoreOperator`, and the signing
key owner's public-key bytes on the actual post-v8 target.

## Gate Ledger

Read the selected base's `.github/workflows/pr-gates.yml` and branch policy
before claiming required check status. The following checks are grounded in
the frozen workflow and must be reconciled against the selected target.

| Gate | Revision-bound evidence required |
| --- | --- |
| Installed MessageStore | Clean-checkout command from the [installed gate milestone](installed-message-store-verification.plan.md), all nine cases, new wheel identity, and exact Python and database versions. |
| Static Analysis | From `memorii/`, run the target workflow's `ruff check memorii tests`, behavioral identity checker and scoped Pyright with the workflow's Python and dependencies. Preserve general Python 3.11 package checks separately from the Python 3.12 MessageStore gate. |
| Package Smoke | Run the target job's wheel and installed-package commands, including entry-point metadata and packaged dependency review. Capture any newly required dependency or artifact and its owner. |
| Durable Storage Integration and unit aggregation | Run the target workflow's affected storage tests and unit shards, with warning mode and exact selection. Record additional scoped security or artifact checks if introduced by the live diff. Record CI-only checks on the final ref when available. |

The frozen workflow has no installed MessageStore job. If PR enforcement is
selected for this capability, use a dedicated Python 3.12 installed job and
the approved PR and merge-queue check topology. Keep the full run outside
PR-fast shards and update the workflow configuration checks with any gate
change. A separate testing WorkPlan owns substantial CI wiring.

```bash
cd memorii
ruff check memorii tests
python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json
pyright --pythonpath "$(python -c 'import sys; print(sys.executable)')"
```

## Compatibility And Completion

PostgreSQL trials start on an empty v2 history. SQLite remains on its own
native store. Keep a tested fresh-install and restore path for each supported
configuration. If any reconciliation changes persisted bytes, signing
purpose, authorization or retry semantics, return to the governing design
and review the exact delta before proceeding.

Completion requires the pinned base and head, reconciled 18-path seed and
any justified new paths, verified runtime and generated artifacts affected
by the diff, passing applicable gates, and independent review with no
remaining validated P1/P2 issues. Evidence currently exists for the frozen
source only. Neither milestone grants Level 3 release approval.
