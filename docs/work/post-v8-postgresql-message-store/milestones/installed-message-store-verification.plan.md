# Repository-Owned Installed MessageStore Gate

- WorkPlan: [Post-v8 PostgreSQL MessageStore Implementation](../implementation.plan.md)
- Status: proposed
- Source baseline: `107234e90745341d77718e01aacf4dfa2c39462b`
- Depends on: [Frozen Level 2 acceptance](../../../reviews/virtualemployee-integration/memorii-message-store-postgresql-approval-107234e9.md)
- Start condition: verified SQLite v8 merge and a pinned post-v8 implementation base

## Purpose And Scope

Run the existing combined installed suite using only tracked Memorii inputs
and documented development dependencies. Preserve the existing proof
semantics, nine cases, Python warnings policy and production call paths.
Treat the temporary native adapter as evidence for fixture behavior.

## Sequence And Owners

1. Map `run_installed.py` and its fixture, five scenario proofs, hash pins,
   wheel acquisition inputs and auxiliary files. Compare the exact input
   digests to the reviewed run. Bring the minimum synthetic proof code into
   the owner under `memorii/tests/message_store_acceptance/`. Preserve input
   bytes where practical. For any needed adaptation, record the old and new
   input and verify the same assertion and failure signals. Remove dynamic
   loading and text rewrites of files in adjacent WorkPlans once tracked
   helpers express the reviewed test inputs directly.
2. Give the acceptance fixture an explicit native PostgreSQL 15.20 path.
   Use existing package build and dependency tooling where compatible.
   Keep cluster startup, endpoint allocation, native backup commands and
   teardown within the test fixture. The two servers must remain distinct
   and loopback-only. Application connections use ordinary PostgreSQL
   SCRAM and the runtime row-security role. No product fallback, external
   gateway traffic or weakening of the connect deadline belongs in this
   change. Install the fresh wheel with the declared
   `message-store-postgresql` extra and the recorded dependency inputs.
3. Reproduce the complete run from a clean checkout with no sibling design
   workspace, temporary approval scripts or prebuilt candidate wheel on
   the import path. Preserve the tested failure scenarios and the collected
   case inventory across the fixture refactor. Keep
   unresolved Docker repeatability outside this native gate.

## Verification

The milestone starts from the archived proof invocation identified in the
[Level 2 approval record](../../../reviews/virtualemployee-integration/memorii-message-store-postgresql-approval-107234e9.md#combined-gate-closure).
That invocation uses inputs outside the candidate and is historical evidence.
The intended clean-checkout command uses repository-owned fixture defaults
and explicitly supplied development tools. Confirm these options in the
implementation and record the resolved paths and final command in the proof.

```bash
MEMORII_POSTGRES_BIN_DIR="$POSTGRESQL_15_BIN_DIR" \
  python3.12 -IB -W error memorii/tests/message_store_acceptance/run_installed.py \
  --cache "$MEMORII_WHEEL_CACHE" \
  --driver "$MEMORII_POSTGRES_DRIVER_WHEEL" \
  --evidence-dir "$MEMORII_MESSAGE_STORE_EVIDENCE"
```

| Check | Required observation |
| --- | --- |
| Clean build and package | Fresh Git export, installed wheel hash and verified entry-point import from the installation. Record the Python 3.12 Unicode runtime, SQLite and both PostgreSQL version reports. Both MessageStore backends require Unicode 15.0.0 in the frozen implementation. |
| Signed registry | Three existing cases check exact bytes, fixed framing, retained variants and invalid siblings. |
| Restore, effects and transcript | Four existing cases exercise current restore authority, interrupted settlement, overlapping extraction and availability under a real lexical lock. |
| Native support and replay | Two existing cases exercise governed native terminals and audience support, and exact-head and authenticated-tail restore through the installed factory. |
| Fixture boundary | Separate native data and control clusters, ordinary SCRAM, wrong password refusal, real `pg_dump` and `pg_restore`, and teardown. Catalog and wheel proofs reach the existing canonical owners. |

After implementation run applicable focused Ruff and identity checks from
`memorii/`. Inventory affected branch checks in the integration milestone.
Record exact source revision, tree, command and exit status, and retain all
nine results in one log. Obtain a targeted verification review of proof
mapping and fixture trust boundaries before carrying the gate forward.

## Compatibility And Completion

The planned delta belongs to test infrastructure and its documentation.
Runtime packages, persisted schemas, SQL authorities, SQLite compatibility
and signed formats remain governed by the approved source. Current evidence
is local to the frozen wheel with a temporary fixture. This milestone ends
with a locally verified tracked gate on its own clean revision. Final
post-v8 integration and branch checks are part of the next milestone.
