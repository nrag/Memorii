# Qualification evidence for v8 candidate 32e50782

- Work type: PR review and candidate evidence index
- Delivery fidelity: Level 3, first production rollout
- Status: changes required
- Related work: [current acceptance gates](first-release.plan.md), [PR gate debugging](pr-gate-recovery.plan.md), [prior drain review](pr-review-installed-drain.plan.md)

## Exact identity

- PR [#126](https://github.com/nrag/Memorii/pull/126), draft. Branch `codex/durable-delivery-implementation`.
- Source commit `32e50782fa35b0b9d9f5aad03703144851e3dafc`, tree `2f4f3e173231ae64d766641bfee4e76c48a6f8db`. Clean detached build at `/private/tmp/memorii-v8-qualification.gLXfb6zI/source`.
- PR base `885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d`. The hosted static job checkout log confirms `refs/pull/126/merge` at synthetic merge `96cd1d96356592b8180f3202daee05adc481e95b`. GitHub's Git API confirmed that merge commit has the same tree as the head. Local and live workflow evidence bind to the head. The independent branch protection read confirmed strict `Unit Tests` and `Benchmark Contracts` contexts.
- All 2,126 committed package-smoke pins matched. The detached build verified all 2,012 wheel payloads against these pins. Unrelated local changes were excluded from the commit.

## Results and findings

| Gate | State | Evidence |
| --- | --- | --- |
| Static, package and security checks | Passed on hosted PR attempt | [PR Gates 46497208934](https://github.com/nrag/Memorii/actions/runs/46497208934) reported Static Analysis, Package Smoke, Benchmark Contracts and Hermes Installed Image Lifecycle successful. [CodeQL](https://github.com/nrag/Memorii/runs/142125576953) passed. The 41 local warning-error tooling tests passed and the parsed workflow changed only its storage job timeout. |
| Required storage and aggregate checks | Failed | The longer hosted budget let all 107 cases finish. [Durable Storage Integration](https://github.com/nrag/Memorii/actions/runs/46497208934/job/142125182431) passed 106 and failed the native automatic replacement rehearsal after a content-free connection close during its read-only publication poll. The required Unit Tests aggregate failed. The [debugging record](pr-gate-recovery.plan.md) owns the bounded polling correction. |
| Retained Hermes renewal | **P2, changes required** | Independent keyless reproduction on exact source. Unchanged seven-day authorization reopens in stock JSONL and unregistered v8 SQLite. Same-profile consent reissue validates the sidecar and then fails provider startup. `capability_monitoring.py:842–884` checks the immutable evidence-window and checkpoint coordinates. The consent also contributes to the historical writer, schema and codec identities in `observation_activation_configuration.py:469–497`. Keep replay and custody checks when repairing this retained provider workflow. The earlier stock managed-task P2 remains deferred. |
| Live component certification | Blocked by the current producer | [Live run 46497550638](https://github.com/nrag/Memorii/actions/runs/46497550638) was dispatched on the exact head and cancelled after a keyless reproducer confirmed the standard CLI has no writer-safe provider composition. It exits before provider access at `core/benchmark/memory_evolution_runtime/runner.py:166`. Deterministic Benchmark Contracts uses a test-only harness. No live certificate is available. |
| Native capacity | Blocked by runner availability | The authorized runner inventory returned zero registered runners. `reference-capacity.yml` has no default-branch dispatch registration. Exact native Linux and macOS idle SSD runs and installed host and catalog load evidence remain required. |
| Long-running release evaluation | Incomplete | The retained paths still require the approved three-host, 13-persona evidence. There is no executable complete release driver, sealed held-out corpus, or calibrated judge set for this candidate. |
| Release approval and signing | Held | Independent scope, correctness and test tracks reviewed the frozen delta, including workflow and package pins. Final whole-PR approval, remaining qualification and signing are open. |

## Locally staged artifacts

Location `/private/tmp/memorii-v8-qualification.gLXfb6zI/artifacts`.

| Artifact | SHA-256 |
| --- | --- |
| `memorii-0.1.0-py3-none-any.whl` | `81adbb2d18c89fe6a008f50a2d99f7bd731c7055238ca61af8a3710fda0bef60` |
| `memorii-pi-host-1.7.0.tar.gz` | `67fc8658b8ab32c34980d4755cc916122d199c8c72394844aa8e7cb9cec05615` |
| `memorii-openclaw-host-2026.11.10.tar.gz` | `ded5d598b846cdcb70cc73f64e575a562186dab2ff4c42ce56bf4dcfa9ad40bd` |
| `memorii-runtime-client-1.0.0.tgz` | `be657eb9fe0b9ea5eb95f53909d4eb5c13f7da52222934f18dc596c6daf0046f` |

The wheel used the hash-locked builder and the commit timestamp as
`SOURCE_DATE_EPOCH`. The [host container job](https://github.com/nrag/Memorii/actions/runs/46497208934/job/142125182341)
passed. The downloaded hosted wheel is
`daa61d75012a99af3f3f775a3e69148695199037cfcb5bc7ac5a2b23f56abb98` and the
host manifest identifies synthetic merge `96cd1d96356592b8180f3202daee05adc481e95b`.
Every wheel member has the same digest as in the staged head-built wheel.
The two native host archives match byte for byte. The hosted and staged
wheel archives have different digests. A binary comparison showed that all
4,034 differing bytes are ZIP timestamp fields, from the distinct head and
synthetic merge `SOURCE_DATE_EPOCH` values. The hosted exact-wheel result
binds to its tested archive. Use one common build epoch and artifact digest
in the final release qualification. This index does not authorize signing
or distribution.

The SDK schema comparison, build and 26 Node tests passed. The installed
authorized and denied loopback smoke repacked and used the exact staged SDK
archive digest. Locked Python
runtime, Pi and SDK audits reported no findings. OpenClaw reported 13 Moderate
findings and no High or Critical findings. All four CycloneDX reports were
generated. Model asset, validation environment and full distribution
provenance qualification remain open.
The artifact input inventory for the detached source and these 13 files is
`/private/tmp/memorii-v8-qualification.gLXfb6zI/artifact-inputs.json`, SHA-256
`9d27a301ce1bd983de68b5ff8e56de99de93d7508b4ed6c17f6bbc82ef0af8c0`.

The coordinator confirmed the seven-day renewal startup failure and the
keyless live CLI failure through the exact installed wheel. All 20 reference
capacity driver tests passed on the detached tree. Driver tests do not
constitute native workload measurements.

The exact installed live policy produced 80 matrix rows and passed its
offline design preflight. This validates the statistical setup and carries
no live provider result or certificate.

The production provider factory is source-only. Its governed semantic runtime
does not expose the legacy service the benchmark expects, and the benchmark
currently provides no authenticated host ingress for synthetic observations.
The test harness supplies the legacy slot by discarding ingress and canonical
evidence. A valid successor needs an installed benchmark adapter for the
governed source and writer, authorized reads and provider telemetry while
retaining oracle isolation and the approved certificate policy.

The first supplemental macOS installed storage run passed 103 cases. Four
fixtures load the registry from a path adjacent to `tests`. The installed
package had the registry but the first test-only checkout lacked the
adjacent path. The four failures were missing fixture directories. Reruns
using the adjacent exact installed registry passed the three historical
replay variants and the affected governance case. The Hermes sealed semantic
replacement test also passed on the exact wheel. Hosted testing uses the
full source tree.

## Next action

Complete the current hosted attempt and reuse its diagnostics to scope the
retained Hermes renewal and the live certification composition fixes before
producing the next release candidate.
