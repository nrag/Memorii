# Durable Storage PR shards

- Work type: testing
- Delivery fidelity: Level 3, first production rollout
- Coordinator: Codex
- Status: active
- Last updated: 2026-12-02
- Related work: [PR gate recovery](pr-gate-recovery.plan.md), [Durable Storage investigation](debug-durable-storage-gate.plan.md)
- Governing contracts: [storage](../../design/memorii_storage_details.md), [static tooling](../../development/static_tooling.md)

## Objective and boundaries

Keep all 107 Durable Storage cases required on each PR while reducing the
critical path after setup. Keep the existing warning policy, process
deadlines, Linux Python 3.11 environment, and `Unit Tests` dependency. Product,
fixture, and live benchmark semantics are outside the change.

## Test portfolio and retention

| Requirement | Owner | Failure signal | Status |
| --- | --- | --- | --- |
| Durable state, migrations, recovery, replay, rollback, replacement, and authorization | All existing 107 tests in the same 17 integration modules | Case-level assertions through the existing production and fixture entry points | Retain every test and case |
| Every selected case runs once in the required gate | Three node-balanced shards and `Durable Storage Integration` | Shard exits, missing timing artifact, duplicate or absent node, mismatched plan digest, underestimated timing budget | Migrate the one serial job |
| Workflow and timing ownership agree | Existing static tooling tests and one new workflow contract test | Missing required dependency, mismatch of timeouts, invalid collection or receipt assertions | Extend current unit owner |

The case suite retains its happy, negative, malformed, scope, replay,
interruption, migration, rollback, process, concurrency, and resource-limit
cases with the same canonical owners. Cross-shard coverage exercises missing,
duplicate, unsuccessful, and mismatched timing evidence through the existing
sharder unit tests. Existing test assets are consumed unchanged. The only
new data is a test-only timing inventory from 107 completed hosted cases and
the greater observed duration for locally measured slow cases. Refresh it
using accepted complete timing evidence when the collected nodes change.

## Gate change and budget

The previous green hosted job took about 58 minutes in pytest. On the later
cancelled hosted run, the job used its 75-minute outer limit without a pytest
summary. The complete offline Linux `a9fb31cd` serial run passed all 107 cases
in 65m05s. That workflow's 120-minute fallback disagrees with its 75-minute
timing ledger, a failure reproduced by the existing ownership test.

The replacement uses `python -m memorii.tools.test_shards` with
`tests/ci/durable-storage-shards.json` from `memorii/`. Each of indices 0, 1,
and 2 must verify and run using the same selector and upload its timing
receipt. The aggregate verifies the complete 107-node union before it can
satisfy `Unit Tests`. Baseline estimates are 23m25s, 20m45s, and 20m45s. The
per-shard test budget is 45 minutes with 15 minutes for setup and headroom.

## Milestones and evidence

| Milestone | Proof | Status |
| --- | --- | --- |
| Define the required topology | Same ordered module selectors, same 107 measured collected nodes, passing workflow and sharder tests | In progress |
| Verify the exact Linux candidate | Three shard logs, successful timing receipts, and one validated 107-node merged inventory | Pending |
| Hosted promotion | All required checks green on the exact PR head and merge reference | Pending |

2026-12-02. Verified the earlier timeout and reproduced the timing ledger
mismatch on the fallback revision. Computed the new shard assignments and
independently compared their node union with the prior complete Linux run.

## Next action

Run the three shards and receipt merge on the frozen Linux candidate before
pushing any sharding change to PR #126.
