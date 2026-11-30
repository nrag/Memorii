# v8 PR gate recovery

- Work type: debugging
- Delivery fidelity: Level 3, first production rollout
- Coordinator: Codex
- Status: active
- Baseline: `facc83c4f62f2ad5ba6a2e47918b52f40c938dbc` on PR #126
- Related work: [first release](first-release.plan.md), [qualification](milestones/release-qualification.plan.md), [drain delta](pr-review-installed-drain.plan.md)
- Prior timing investigation: [Durable Storage CI timeout](debug-durable-storage-gate.plan.md)

## Observed behavior

[PR Gates run 46478510844](https://github.com/nrag/Memorii/actions/runs/46478510844)
finished with one Ruff import-sort finding. The required Durable Storage
Integration job was cancelled after approximately 30 minutes and the Unit
Tests aggregate failed on those dependency results. Benchmark Contracts and
the two retained Hermes provider jobs passed. The worktree includes the
approved v8 support scope, the previously verified drain fix, and the import
correction. Preserve the unrelated memory accumulation benchmark edit and
unrelated untracked work when assembling the candidate.

## Hypotheses and evidence

| Hypothesis | Discriminating evidence | Status |
| --- | --- | --- |
| Static Analysis failed because one test import violates Ruff sorting. | Run the exact Ruff command, compare its finding to the hosted log, and re-run after sorting. | Exact finding reproduced and fixed locally during release-scope preparation. |
| Durable Storage was interrupted by the job-wide timeout. | Compare job and step timing with the configured timeout. Look for the runner cancellation message and inspect whether a normal pytest traceback or summary precedes it. Compare completed slow cases and the focused native replacement proof on the prior local wheel. | Cancellation is confirmed. Need to distinguish a genuine test error before cancellation and choose an operational fix. |
| The replacement case exposed a product or fixture failure on Linux. | Look for a completed assertion traceback or a repeatable causal failure with sufficient time. Preserve the case and warning policy on the next exact-candidate run. | Open until the exact candidate finishes the complete suite. |

The debugging scope is the required static and storage jobs plus their
aggregate. The release qualification WorkPlan owns exact artifacts, host
matrices, security, capacity, live evidence, and the signing gate. The prior
component and host results remain revision-bound.

## Operational correction

The hosted job collected 107 tests. Setup took about 4.5 minutes. Three
historical replay and succession cases passed in adjacent log intervals of
203, 282, and 179 seconds, followed by 391 seconds for the native structured
recall case. The next test printed `FAILED` 2.7 seconds before the Actions
cancellation message. Pytest emitted neither a traceback nor a summary and
cleanup killed the orphaned process. This leaves that case indeterminate on
Linux. The [prior installed-wheel rehearsal](pr-review-installed-drain.plan.md#verification)
completed the same native replacement case locally.

Budget 48 minutes of operational job time plus 12 minutes of headroom. Keep
the same test command, per-operation limits, warning policy, required job
name and strict Unit Tests aggregate. The updated budget covers setup, the
observed verification and replay work, the remainder of the replacement
family and remaining fixtures. A completed hosted run is still required.

## Next action

Verify the workflow and manifest invariants, then start exact-candidate
hosted and local qualification.
