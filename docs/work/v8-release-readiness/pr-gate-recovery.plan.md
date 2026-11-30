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

The 60-minute run at `32e50782` Merged checkout `96cd1d963565` completed
in 3,170.10 seconds of pytest time. [Durable Storage Integration](https://github.com/nrag/Memorii/actions/runs/46497208934/job/142125182431)
passed 106 cases and failed the automatic replacement case with
`http.client.RemoteDisconnected` on the read-only poll for a concurrently
published assertion. The source and drain checks in that case had completed.
The traceback identifies the first failed poll but does not identify the exact
reason the socket closed. The sidecar's protected release contract permits a
content-free close when it cannot complete a response under current authority.
The ordinary client-side poll already accepts a typed retryable unavailable
response. Its raw HTTP fixture treated a content-free close as terminal.

The corrected fixture retries only `RemoteDisconnected` on the read-only
eventual-publication poll, while the installed operator is still alive and
before the shared 90-second deadline. Assertions on the exact published fact,
signed receipt, and spool acknowledgement remain. Non-polling reads, writes
and explicit denials remain strict. No production transport or authority
behavior changed. Allow 63 minutes of job work and 12 minutes of headroom so
the restored test tail can finish on the hosted runner. Preserve all 107
selected cases and the required aggregate.

A controlled keyless fixture probe reproduced the old failure on an empty
connection close. The new poll retried to the exact expected fact. The same
probe rejected explicit denial, EOF outside the eventual-publication poll,
socket timeout, elapsed deadline, and operator exit. Workflow comparison
verified unchanged selectors and aggregate success conditions against the
original run, and the installable package did not change.

On the corrected `bc5f3166` candidate, [Scoped Context Integration](https://github.com/nrag/Memorii/actions/runs/46510159602/job/142171006564)
was independently cancelled at its 15-minute job limit. Its 146-case suite
started after 151 seconds of setup and had about 762 seconds of test time
before cancellation. The unchanged selection passed on `32e50782` with 603
seconds of test time and 762 seconds total. Allocate 24 minutes of job work
and six minutes of headroom. Per-test progress and slow-case durations make
future interruption diagnosable. Preserve the complete selection, warning
policy and required aggregate.

The longer scoped-context job passed on [ff882ca8](https://github.com/nrag/Memorii/actions/runs/46516857521/job/142194677096).
The preceding [bc5f3166 storage job](https://github.com/nrag/Memorii/actions/runs/46510159602/job/142171006634)
finished its full test selection in 4,183 seconds. It passed 106 cases and
failed the automatic replacement case at the end of the existing 90-second
wait for the first signed assertion. The expected fact and the later spool
acknowledgement were unverified. The worker's state before listener cleanup
was absent from the logs. The job completed within its 75-minute budget.
The exact frozen `ff882ca8` [storage job](https://github.com/nrag/Memorii/actions/runs/46516857521/job/142194676924)
reproduced the same 90-second failure. Its full selection passed 106 cases
and failed one in 3,311.57 seconds. The required Unit Tests aggregate failed.

| Remaining hypothesis | Discriminating observation |
| --- | --- |
| Recovered writer initialization or replay takes the publication fence long enough to exhaust protected recall. | Trace recall assembly and release timing alongside the worker phase and exact queued outcome. |
| Repeated recall acquires the publication fence often enough to delay the worker. | Compare worker progress under the existing polling sequence with one quiet interval on a renewed reproduction. |
| The worker holds, abstains, retries, or exits before publication. | Capture worker stderr/phase and due-row outcome before listener cleanup. |
| The worker commits and acknowledges, and recall cannot release the fact. | Correlate the exact committed outcome with the recall response and authority phases. |

Reviewers independently traced the shared custody leases and the exclusive
publication fence. The recovered writer can replay retained semantic state
inside the fence. The socket has a two-second protected release deadline.
Either path can explain a content-free close. The hosted traceback cannot
distinguish the causal paths. An offline Linux ARM64 differential uses the
exact frozen wheel and test source, the existing 90-second poll, and
`MEMORII_RECALL_TIMING=1`. This is diagnostic evidence and uses a different
architecture, Python version and installed dependencies from the hosted job.
The ARM64 run stopped at an earlier drain check. Its installed child returned
`denied` on the retained-media drain while the parent test loaded application
modules from the checkout. That mixed-layout result does not reproduce the
hosted publication failure. The x64 diagnostic sets the same frozen checkout
on both process import paths, matching the hosted editable-install layout.
The offline Linux x64 run used Python 3.11.18 and pytest 9.2.0. It reached the
same first-assertion boundary and failed with a content-free close at the
poll's deadline. Periodic installed-operator stacks showed the worker
progressing from registry verification through semantic replay, projection
evidence, and terminal ledger replay. Recall concurrently decoded historical
bootstrap primaries, and multiple unsuccessful recall attempts took two to
6.8 seconds. The stopped fixture's selected spool showed the intake committed
and its sole due outcome still pending. No worker exit, hold, abstention, or
stable authorized recall of the expected fact was observed. The runner and
system dependencies differ from the hosted job.

One controlled comparison used the same x64 image and fixture. It read
the exact signed row through short read-only spool snapshots before requiring
a strict socket recall. It retains the 90-second acknowledgement deadline and
the prior authorization, correction, replay, and revocation assertions. The
worker acknowledged the exact row in 67.89 seconds and the real protected
socket returned the expected fact, with assembly in 1,356.4 ms. The fixture
then reached the later, strict recall of the corrected assertion and failed
with a retryable 503. Assembly took 2,062.1 ms, exhausting the production
two-second bound. The correction read had no concurrent worker. Another
local test began running during that later stage, and the emulator is not
the dedicated capacity environment.

The tracked fixture now waits for an explicit committed outcome on the same
signed spool row and requires a strict real-socket read immediately afterward.
It keeps the acknowledgement deadline, rejects invalid terminal outcomes and
operator exit, and preserves the correction, replay, and revocation assertions.
The four deterministic publication-change and partial socket-release cases
passed on native macOS with loopback enabled. Scoped Ruff passed, and the
single changed fixture pin was refreshed among all 2,127 committed smoke
inputs. The later Linux recall remains a release qualification issue. Leave
the socket deadline and the later strict test assertion in force.

## Next action

Verify the complete corrected fixture on native macOS and on the hosted
Linux gate before determining whether the later recall needs a product fix.
