# Installed drain delta review

- Work type: PR review
- Delivery fidelity: Level 3, first production rollout
- Coordinator: Codex
- Date: 2026-11-30
- Scope: local remediation delta for [PR #126](https://github.com/nrag/Memorii/pull/126)
- Related work: [remediation](installed-host-recovery-remediation.plan.md), [previous cohort](pr-review-facc83c4.plan.md), [managed Hermes design](../managed-hermes-launch/design.plan.md)

## Review identity

The local delta is based on `facc83c4f62f2ad5ba6a2e47918b52f40c938dbc`.
The previous cohort recorded PR base and merge base
`885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d`. The remediation remains a working
tree delta with no hosted check run of its own. The unrelated workspace edit
and untracked work are excluded. The cohort reviewed all six changed code and
test paths and the deployment instructions. The reviewed source-pin manifest
was `cd2a70ab227b27b6885b5a59c31f1397e10238e74eae915bac92f27408dade69`.
The final manifest `f53dc3152f668944fc6b2479473e57579010a4c9da20a019976620aa76d4fc55`
adds the omitted pin for the existing `native_processing_prospect.py` payload,
which matches its baseline Git blob. It also pins the two native test files
after their receipt lookup correction. The application bytes in the reviewed
candidate and installed wheel are identical across these updates.

## Findings

| Product priority | Approval disposition | Finding type | Coordinator disposition |
| --- | --- | --- | --- |
| P2 | changes_required | Installed host integration | Confirmed and still open. The pinned stock Hermes host has no fail-closed provider startup, and its checkpoint callback omits an authenticated session identifier and a stable compaction operation identifier. The existing exact registered task enrollment and checkpoint resume requirement remains. |
| P2 | changes_required | Recovery operability | Prior finding corrected in this delta. The drain accepts either retained historical configuration and authenticates the owner, selected replacement, and historical replay before opening the spool. Existing generation, dispatch, and receipt rules still govern consuming a pending delivery. |
| Not applicable | changes_required | Release evidence | Existing exact-candidate hosted, workload, artifact, and signing gates remain applicable. The Hermes replacement drain regression verifies an empty spool and provides historical-profile authentication evidence. |

Spec, correctness, and test reviewers found no new P1/P2 in the bounded
remediation. The test reviewer collected 28 tests across the three selected
integration suites and confirmed that the existing workflow selects them.
The protected workflow checklist and full PR approval were outside this delta.

## Verification

- `test_recovered_hermes_completed_turn_uses_the_sealed_writer` passed both
  from the working source and from the isolated installed wheel. Its
  installed `memorii-consume` processes reject missing and incorrect historical
  profiles, accept the exact retained profile against an empty spool, and
  preserve the custody seal. It does not exercise stock managed Hermes launch.
- Ruff, Pyright, and `git diff --check` passed for the changed tooling.
- All 69 focused checkpoint, local host authority and storage operator checks
  passed with warnings treated as errors. Three needed an authorized rerun
  after the sandbox blocked their loopback test listeners.
- The first native installed-wheel run committed all three queued deliveries.
  Receipt assertions used the ordinary client namespace and returned no result.
  The tests now use the managed operation namespace and still assert the exact
  persisted receipt status, origin coordinate and proof digest. The installed
  runtime independently re-read all three matching committed receipts from the
  preserved fixture roots. A second installed drain on the preserved native
  semantic replacement reported zero commits and zero refusals. The test
  reviewer independently rechecked both corrected receipt assertions.
- The corrected installed-wheel run passed all three warning-error native
  regressions in 608.47 seconds. It covered both registered primary hosts and
  the full recovered native automatic-processing rehearsal, including the
  negative drain inputs, preserved pending delivery, exact signed receipt,
  and idempotent drain retry.
- Built the wheel offline from an archived Git baseline with the explicit
  remediation overlay. All 2,012 wheel payloads match the source snapshot and
  the 2,125-pin final manifest. Wheel SHA-256 is
  `6f93a7e771ff0fea9adb218afc8ed3e65f0b2e51d7a9a8de7ff3e337cbaf9ddf`.
  Its separately installed console script exposes both historical options and
  rejects missing custody inputs before creating an installation path.
- Read the local pinned Hermes 0.21.4 image `bbec12181ab0` with networking
  disabled. `agent/memory_manager.py` SHA-256
  `bd688b6ceecaf63e737516d9a65d2e0db3c3a8c12d5d7ede26c415b609a2898a`
  catches provider initialization failures. `agent/conversation_compression.py`
  SHA-256 `04461a37d2742d305d2bb6efa1a61d9043208de1014aef37e44bb6a6c1fb1535`
  forwards messages, normalized evidence, the required flag, and API version.
  The pinned callback lacks an operation ID and session argument. The launcher
  experiment was withdrawn after the host's startup behavior was verified.

**Decision** `changes_required` for the recorded stock Hermes P2. This local
delta review provides no merge or signing approval.

The release owner subsequently deferred that workflow from v8. The P2
finding remains open for future managed Hermes support. Use the
[first-release gate ledger](first-release.plan.md#gate-ledger) for the
current v8 readiness decision.

## Next action

Carry the verified drain into the scoped v8 candidate and obtain the
remaining release evidence for that candidate.
