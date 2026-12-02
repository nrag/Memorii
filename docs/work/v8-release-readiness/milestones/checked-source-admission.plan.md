# Checked source admission

- Milestone packet for [governed directory admission](../governed-directory-admission.plan.md)
- Status: implemented and locally verified at the canonical writer boundary
- Delivery fidelity: Level 3 within this admission boundary
- Baseline: `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`, design SHA-256 `0c41e36921cffc4bb8ecc55eb0e65593906e761580be1c2fa5b08b0ee1a5a5f1`
- Local product diff before work: `cd311056dffd5be69f202c00797d0d857b76ab3bc77846dc56121c4708a61ac5`
- User benchmark document blob before work: `02682bc142a6342d589a5a622cb61e0d5394d2ba`

## Scope and binding preflight

Apply GDA-02 and DREV-010 to the existing Step-1 atomic writer. The durable
admission result can return after a fresh compare-and-set, an exact existing
record read or an exact concurrent winner. A caller-supplied current-authority
check must govern all three outcomes. For checked replay, verify all
admission members and the applicable retention seal in one protected
snapshot, with no replay writes. Existing unguarded callers retain their
historical behavior and wire and persisted schemas remain unchanged.

The Spark-equivalent read-only mapper traced these owners against the product
baseline. Queries searched `publish_admitted_source\(`,
`_admit_with_writer_retry\(`, `activate_observation_ledger\(`, and
`verify_release_gate\(` in the wheel package, fixture owners and workflows.

| Requirement | Trigger and owner chain | Current path proof and caller count | Status |
| --- | --- | --- | --- |
| GDA-02 checked source write and replay | `ProviderIngestionCoordinator._admit_with_writer_retry` or native source admission → `SemanticIngestionAtomicStore.publish_admitted_source` → writer authority, Step-1 CAS or exact protected replay → `SourceAdmissionAccepted`. | Two installed direct callers. The coordinator drops the optional current check, and the writer uses it only for a fresh CAS. | This slice will close the absence of the check on exact retries and expose it to a checked coordinator intake. |
| GDA-01 installed activation | Separate trust provisioning → `verify_release_gate` and signed runtime deployment check → `ProviderMemoryService._from_scenario_test_host` → predecessor initialization and `activate_observation_ledger`. | Zero installed directory callers. Existing private scenario caller is fixture-only. Twelve focused release, registry activation and authorization component tests passed locally. | The first exact installed binding still needs a startup-only feasibility proof. |
| GDA-02 exact invocation | Directory connector return → typed authenticated intake → immutable invocation member and source seal in the Step-1 CAS. | Zero installed callers. The public event operation cannot express a standalone directory result. | Future slice. No public event alias or modality shim. |
| GDA-03 through GDA-05 | Versioned alias CAS, ranked protected release, actual owned SDK dispatch. | No directory callers. | Outside this packet. |

The checked atomic path is implemented. Existing and lost-CAS retries
reauthorize inside the exact snapshot before checking closure content. The
managed branch selects the verified publication snapshot and the scratch
JSONL branch uses its protected store lock. The coordinator can forward the
check, but no installed directory caller supplies it yet. A host using this
port must verify authority independently of the locked record store and
preserve lock ordering. Ordinary managed publication without semantic
custody already refuses a transaction callback. The reviewed proof uses
scratch JSONL, and the future live composition must show its managed writer
custody or an existing supported independent authorization fence.

## Verification

Use the existing source retention seal tests with a real JSONL store and the
canonical writer. A denied fresh build publishes no members. An accepted
fresh build yields the exact closure. A later denied exact redelivery and
denial after a concurrent exact winner both propagate denial and keep the
existing records unchanged. An incomplete or altered closure must remain
unavailable. Exact replay under current authority returns the same closure.
Preserve the stock no-check coverage and existing JSONL lost-ack replay.

From `memorii/`, run
`../.venv/bin/python -W error -m pytest -p no:cacheprovider -q tests/unit/core/semantic_ingestion/test_ingestion_time_seal_minting.py tests/unit/core/semantic_ingestion/test_bootstrap_source_admission.py`.
Run targeted Ruff, pyright and identity-hygiene checks over the changed
owners. Refresh the observation preparation candidate manifest if any owned
source pin changes. Local interpreter is Python 3.12 on Darwin arm64.
The workflow Package Smoke and Durable Storage jobs use Linux Python 3.11.

No new wire identities, persisted discriminants or generated registry
entries are introduced by this slice. Admission tests retain the existing
seal schema and record names. Rollback restores the writer implementation
without a data migration. Whole-checkpoint and release closure need
separate verified evidence.

## Evidence and disposition

- Worktree product diff SHA-256 `35921746d10aecea478e602cae4d9a1dfbd51ec585aa61474a5f1f5383e9514e`.
  The workspace was already dirty at the historical HEAD. The benchmark
  design document's original blob still matches the recorded hash.
- The two source-admission suites passed all 42 tests with warnings as errors.
  Targeted Ruff and Pyright passed. The repository identity gate passed.
  `memorii.tools.test_shards verify --config tests/ci/unit-shards.json`
  passed with 5,540 tests assigned.
- Built a fresh wheel without dependency changes and ran from outside the
  checkout with its installed modules. The 44 selected tests passed with
  warnings as errors in 17.33 seconds, including the existing Hermes V3
  terminal lookup and the directory fixture preservation regression.
  Wheel SHA-256 `6d451ce231c0272ecdc3450d675dac9f892ec350f97d2243d8bcb37620535590`.
  [Installed test log](/private/tmp/memorii-checked-admission-Em1Fbd/installed-tests.log)
- The observation preparation manifest now pins the exact two changed
  production source files. The candidate SHA-256 is
  `7908473a2d508d863eb222bf7bb9047cc83df6b7b0e13d477bdc82de65c314d4`.
  All 2,128 declared source hashes matched. No generated registry or
  workflow changed. The Linux Package Smoke and release gates did not run.
- Independent targeted review covered both canonical replay paths and
  identified the inherited managed publication restriction above. The
  coordinator also required the existing verified snapshot accessor for
  managed replay and verified its JSONL fallback in the final wheel.
  The full reviewer cohort remains guarded by the installed caller and
  authority proof. No product-priority issue was established in the
  exercised scratch JSONL boundary.

## Delegation ledger

The read-only low-effort mapper traced release authority and admission
bindings and ran 12 prerequisite checks. The Terra test lane reviewed the
installed startup, SDK and denial matrix before coding. One Terra writer
owned the admission and regression hunks. A separate read-only Terra
correctness lane inspected the changed boundary. The coordinator verified
the final diff, refreshed pins and owned the wheel proof.
