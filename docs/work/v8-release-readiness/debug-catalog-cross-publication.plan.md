# Managed catalog verification after another writer publishes

- Work ID: managed-catalog-cross-publication
- Work type: debugging
- Delivery fidelity: Level 3, first production release
- Status: active
- Coordinator: Codex
- Created: 2026-11-30
- Last updated: 2026-11-30
- Parent WorkPlan: [Bounded runtime](milestones/bounded-runtime.plan.md)
- Related WorkPlans: [Exact release qualification](milestones/release-qualification.plan.md)
- Canonical inputs: [Catalog bound](../../design/v8_release_readiness.md#catalog-inspection-and-recall), [evidence contract](../../design/v8_release_readiness.md#evidence-and-rollout), and [storage details](../../design/memorii_storage_details.md).
- Expected outputs: A reproduced causal boundary, an integrity-preserving correction, and measured installed browse and inspection behavior.

## Objective and completion contract

The managed SQLite browse and inspection paths must use the exact currently
verified publication and keep catalog work within the authorized closure after
another process publishes unrelated history. Show the bound on the installed
host surface and under contention. Preserve cold startup verification,
transaction pinning, release-time eligibility, and fail-closed behavior when
current integrity cannot be proved. Exact fact recall retains its prior scope.

## Incident, scope and reproduction

The qualification packet reported a possible outer verification scan outside
the scoped catalog counters. The candidate base is `27d22858`. Vary unrelated
transcript rows in a disposable fresh v8 installation. Keep one reader and its
catalog callback fixed. Advance the signed head from a separate Python process
through `StorageAdministrationService.publish_memory_plane_batch`. Instrument
`raw_memory_payloads._open_raw_body` around the same installed store owner's
`PublishedMemoryPlaneStore.read_catalog_metadata_linearized` operation. Read
again before the next publication as a warm negative control.

| Condition | Unrelated transcript rows | Raw bodies opened | Raw body bytes |
| --- | ---: | ---: | ---: |
| Initial warm head | 0 | 0 | 0 |
| First separate writer publication | 8 | 8 | 21720 |
| Same finalized head | 8 | 0 | 0 |
| Second separate writer publication | 128 | 128 | 347812 |
| Same finalized head | 128 | 0 | 0 |

Executed with the existing Python 3.12 environment, warnings as errors.
`/private/tmp/memorii-catalog-cross-publication-probe.py` has SHA-256
`7d08a027e88e119745d256d962200437d3eef5231b8aa1e1198b1bf8dfc38e1e`.
The synthetic owner-level reproduction isolates raw BLOB work. It supplies no
full installed host grid or catalog correctness claim.

The next experiment copied the existing installed catalog provider integration
fixture outside the repository and inserted independent writes immediately
before the stock registered browse and inspect tool calls. It imported the
integration wheel `0ac33ac1b1453449d0b6706578398131bebddbf1f900fe35260ba36e9b5ec5a0`.
Browse opened 755 raw bodies and read 79,741,751 bytes after eight unrelated
transcript rows were added. Inspection opened 875 bodies and read 80,067,843
bytes after 120 additional rows. The output for each request was unchanged
from its warm control, and all the original fixture assertions still passed.
The fixture exercises the installed first-party provider and catalog entry
points with the existing Hermes ABI stand-in. These totals measure body reads,
not model payload or per-hook latency. The disposable instrumented fixture is
`checks/tests/integration/test_catalog_cross_publication_probe.py` under the
[integrated checkpoint](milestones/release-qualification.plan.md#integrated-local-checkpoint),
SHA-256 `7e56a1fb94d2b1eeacea9e9f4cf1793c25ddfb383f74eafb427f1d2f8ec913c7`.

## Hypothesis, experiment and causal result

The scoped catalog reader may be visiting unrelated rows, or the outer verified
operation may verify the whole materialization before entering the scoped read.
Holding the exact reader constant across writer advancement showed proportional
BLOB reads only after the finalized head changed. The outer owner enters
`verified_operation_context` and `_verified_snapshot_locked` before invoking
`read_verified_catalog_metadata`. The changed signed publication misses the
retained verification tuple. Manifest rebuilding calls `verify_raw_payloads`,
which visits all current raw bodies and does this under the publication fence.
The scoped counters cannot report those prior reads. Source hashes are checked
without decoding content, so decoded-row counters alone do not detect this work.

`PartitionDataRepository.has_verified_manifest_base` requires the same
SQLite connection, verification cookie and signed manifest digest as the
retained in-memory forest. The installed catalog owner cannot consume that
forest from a separate publisher. The earlier [pinned verification
experiment](../pinned-verification/design.plan.md) kept the full scan and
could exhaust attempts under sustained publication. It does not prove a
bounded current catalog read. Evaluate a scoped authenticated publication
proof or a canonical serving owner that can retain the verified current
state before changing either eligibility or the cold verification contract.

## Fix and regression strategy

Determine which current narrow verified-publication mechanism can supply an
exact scope proof without whole-store work inside browse or inspection. A cache
hit, or simply skipping verification after publication advancement, cannot
establish the required integrity. Preserve the full path for existing startup,
recovery and exact recall. A new authority format or change to the timing of
integrity acceptance requires a linked reviewed design. Test the normal
installed provider route, stable-head and separately advanced-head callbacks,
bound and overflow, unrelated-history growth and active writer contention.

## Next action

The owner approved scoped first-service verification for browse and inspection
on 2026-11-30. Continue contract and publication feasibility in the linked
[catalog publication proof design](../catalog-publication-proof/design.plan.md).
The debug operation retains the installed regression and its measurements.
