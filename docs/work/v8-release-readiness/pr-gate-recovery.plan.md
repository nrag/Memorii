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

Run the complete local Linux Durable Storage gate on the next frozen revision
before pushing the follow-up to PR #126.

## Local pre-push gate

The release owner requires a full local Durable Storage Integration pass
before any update to PR #126 or dispatch of a PR check. Reuse the complete
workflow selector, `-W error`, and the strict recovery assertions. Record the
executed revision, environment, collected cases, exit status, and log. Use
local Linux x64/Python 3.11 for the Linux regression and full gate where
available. Native macOS is supplementary evidence for the Linux defect.

The macOS corrected fixture passed in both source and installed-wheel runs.
The hosted exact candidate `a351d418` still failed at the later strict read
of the corrected claim, with 106 of 107 storage cases passing. The local
Linux x64 trace for the comparative fixture put assembly at 2,062.1 ms and
showed a protected 503 at the two-second boundary. The hosted 503 does not
identify its internal phase. [Candidate evidence](candidate-a351d418-qualification.plan.md)

The affected workflow is a supported Linux replacement after a missed signed
correction acknowledgement. The regression demonstrates an important
recovery workflow failure. It is P2, changes required, runtime operability.
The remedy must preserve the exact accepted replacement fact, lifecycle,
scope, provenance, suppression, and the release deadline. The broad browse
and inspection proof cannot discharge those fact proofs.

Measure the exact cold corrected read and sample authority, primary
verification, catalog validation and total socket time. Prefer using existing
byte-equivalent bounded canonical emission if digest assembly dominates.
Retain the exact primary, grant, lifecycle and suppression inputs. Budget one
profile and matched before/after targeted runs before deciding whether larger
read proof design is necessary. Use the complete local gate for any candidate
advanced to the PR.

Local diagnostics run on the saved Linux x64 image with Python 3.11.18 and
pytest 9.2.0. Initial protected reads spent 702–756 ms decoding and verifying
group primaries in the 713–769 ms recall core. Snapshot, catalog, lifecycle
and label work combined took under 13 ms in those samples. The read-only
mapper identified existing `canonical_emission_scope()` as the earliest
measurable candidate. Its byte-equivalence, scope purge, and negative digest
checks passed locally in a six-test focused suite. The isolated writer
prepared a one-path change for the A/B comparison. The full gate still
executes the strict corrected recall assertion.

The complete instrumented baseline recovery journey passed in 958.52 seconds
on the current local Linux x64 image. The cold corrected recall assembled at
1,671.1 ms, with 1,516.87 ms spent on group-primary verification. A later
authorized recall reached 1,883.0 ms. This local reproduction shows limited
headroom and does not reproduce the earlier hosted failure on every run.
The isolated A/B check on the same four retained synthetic primaries produced
equal verified outputs, with medians of 1,830.57 ms and 1,093.26 ms with the
existing bounded emission scope enabled. This is diagnostic speed evidence.

Local candidate `c0c3cc460e90d0d5b64ff361bc38841c9cd215a9` has tree
`4908b39198a931a349c8e246f8a13e21b700a4d7` and contains the bounded scope
in native group-primary validation and the refreshed source pin. The complete
frozen Git manifest verifies 2,127 entries with digest
`1cbb603da968d360032c22d7547f2035c43d2af0e27c51f3810c684db61ac948`.
The offline locked builder produced a [local unsigned wheel](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/recall-build-wheel/memorii-0.1.0-py3-none-any.whl)
with SHA-256
`b8fbefa85d9c9282482f27712a66cb0402dde672f07b67f19be02120f2b24b86`.
Its member inventory matches the reconstructed exact baseline wheel. The
only changed member payloads are the native recall module and its `RECORD`.
Native macOS canonical evidence and protected socket checks passed 76 tests.
The two deterministic Benchmark Contracts test selections passed 303 and 9
tests on the same local candidate. The full benchmark artifact matrix and
live certification have their own evidence lanes.
Independent specification, correctness and test reviews of the exact scope
found no new P1/P2 or weakened verification. The strict Linux x64 pre-push
run uses Python 3.11.18 and pytest 9.2.0, parses the original workflow
selector, and collected all 107 tests. The previously failing native
automatic replacement case passed on the reviewed local candidate. Preserve
the exact commit on local branch `codex/v8-durable-storage-local`.

The complete local gate exited zero with 107 passed in 2,593.41 seconds.
The two benchmark-contract test selections and all 76 focused checks
passed on the same code. The complete local result preceded any hosted
PR trigger. The [local test log](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/durable-storage-c0c3cc46.log)
SHA-256 is
`5528af917dfeb59a4f8b595a46677e6da1cd0c4a12369aa3ec69a304ecc0d04f`.
The local success covers the exact storage revision. The Hermes renewal,
live certification, native capacity and long-running release evidence
remain separate dependencies for release approval.

After the local exit-zero result, the same commit was pushed to the existing
[draft PR #126](https://github.com/nrag/Memorii/pull/126). GitHub reports the
same head and synthetic merge `6be9453d924f6265dc3c1283e85ca52f5e5498a0`.
[PR Gates run 46567917634](https://github.com/nrag/Memorii/actions/runs/46567917634)
was queued on a `pull_request` event for that head. The GitHub merge tree
exactly matches `4908b39198a931a349c8e246f8a13e21b700a4d7`; its parents are
the reviewed base and the locally verified commit. The local result is
recorded separately from the required hosted outcome.

## Hosted result on c0c3cc46

Run 46567917634 finished with 60 jobs. Durable Storage Integration
failed with 106 passed and one failure in 3,713.89 seconds. The
corrected claim in the strict native automatic replacement case
returned a retryable 503 at `recovered_native_capture.py:661`.
The aggregate Unit Tests job failed solely because its Durable Storage
dependency failed. Package Smoke, Host Container Certification,
Benchmark Contracts, Static Analysis, and all unit shards passed.
The separate exact-head CodeQL workflow passed. The hosted log
records the external response but no internal phase. The local 107
pass and synthetic four-primary speedup did not remove the hosted
failure. Do not repeat the same optimization or weaken the correction
assertion without discriminating evidence.
[Hosted run](https://github.com/nrag/Memorii/actions/runs/46567917634)
[Failure excerpt](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/hosted-durable-c0c3cc46-excerpt.log)

The same complete 503 envelope can follow assembly exceeding the
deadline, failed verification during an authority sample, a detected
publication advance, or failed authority before the first byte.
Backpressure ordinarily produces an incomplete frame. After correction
the listener must verify the new signed journal suffix and provider
inventory before reusing its warm publication path. A content-free
diagnostic separates that work from primary decoding and records
only fixed timings and outcomes at the lost-acknowledgement cut. Five
real-loopback synthetic cases verified the diagnostic classifications.
[Diagnostic](/private/tmp/memorii-native-recall-diag.VSJhexPB/native_recall_diagnostic.py)

Sharing a bounded digest scope across retained primaries produced
equal verification, with 775.16 ms and 753.68 ms native medians and
overlapping samples. A separate codec variant accelerated the final
normalized typed emission while keeping lexical validation and the
full raw comparison. It gained 6.3% in the implemented A/B, changed
184 generated authority files, and changed retained registry
coordinates. Leave it in scratch. The existing catalog point proof
also cannot attest complete native group inventory, lifecycle
closure or the request-backed endpoint labels.

A separate [startup read proof design](native-recall-startup-proof.plan.md)
records the alternative and the bounded immutable-evidence experiment.
It changes no production code in the Hermes candidate.

## Hosted result on a3d18a5f

After the full fresh local pass, the reviewed Hermes delta advanced
draft PR #126 to `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`.
The next hosted workflow succeeded, including 107 of 107 Durable
Storage cases in 3,725.57 seconds. The strict correction recall
passed. All 60 PR Gates jobs completed with no failures, and CodeQL
passed separately. The prior hosted 503 remains an intermittent
observation on `c0c3cc46`.
[Hosted PR Gates](https://github.com/nrag/Memorii/actions/runs/46583950302)

The single-case Linux x64 diagnostic ran against the exact earlier
`c0c3cc46` source and passed. The strict corrected recall returned
200 in 1,110.74 ms, of which 947.93 ms was group decoding and
verification. The pre-assembly authority sample took 118.46 ms,
including about 105 ms of verified materialization. Post-assembly
authority and the first protected write each took under 6 ms.
The content-free trace separates the measured local success from
the uninstrumented prior hosted failure.
[Linux trace](/private/tmp/memorii-native-recall-diag.VSJhexPB/c0c3cc46-linux.jsonl)

## Hosted collection pins on 2aedda05

The frozen Luna candidate passed all 107 Linux Durable Storage cases before
push. Hosted PR Gates run `46800937056` used the same source tree. Semantic
Projection History and Hermes Level 2 Product stopped in collection guards
before running their tests. Local collection reproduced 92 projection cases
against a pin of 90 and seven Hermes cases against a pin of six. The semantic
integration and terminal persistence pins still match at 10 and 224.

Update the two counts and their static workflow assertions. Preserve the
selectors, warning settings and aggregate requirements. The installed
package and Durable Storage workload are byte-identical to `2aedda05`.
The follow-up revision still requires a fresh full Linux pass before push.
[Projection History job](https://github.com/nrag/Memorii/actions/runs/46800937056/job/143186896683)
[Hermes Level 2 Product job](https://github.com/nrag/Memorii/actions/runs/46800937056/job/143186897108)

Frozen `11a0ba07` passed 113 projection and workflow tests, plus the
installed controlled directory proof. A four-worker Linux run collected all
107 Durable Storage cases but ended with 103 passed and four failed. Two
workers exited during managed-restore tests and one operator subprocess
returned `-9`. The serial workflow invocation remains the qualification
path for the next publishable candidate. `11a0ba07` was not pushed.
[Parallel Linux run](/private/tmp/memorii-governed-v8-durable-11a0ba07.log)

## Publisher candidate pre-push diagnosis

Draft PR #126 remains open at `2aedda05` against `main` at `885c7db7`.
GitHub run `46800937056` also failed four packaged-catalog tests across
unit shards 2, 3, and 5. All four reproduce on frozen `60ebb7c2`. The two
updated project assertion seed resources changed the packaged catalog's
computed inventory digest. Its release decision still names the old
digest. The existing generator refreshed the release manifest and its
compiled trust root with the same inert defaults. The package manifest
refreshed the two changed pins. The frozen correction passed 72
catalog, capture, and workflow configuration tests with warnings as errors.

The serial Linux x64 Python 3.11 gate on publisher freeze `60ebb7c2`
finished with 106 passes and one failure. The managed drain, assertion,
correction, and both subsequent owner recalls completed. The later capture
immediately before source revocation returned a protected, retryable 503,
and its exact receipt had already been durably committed. The tentative
drain-timeout and negative-read explanations are excluded. A single-case
rerun on the same Linux image traces authority, assembly, and release
timings without altering the two-second budget or strict assertions. The
independent benchmark suite passed all 773 tests on this freeze.
[Serial Linux gate](/private/tmp/memorii-governed-v8-durable-60ebb7c2-py311.log)
[Capture timing investigation](/private/tmp/memorii-durable-capture-trace-60ebb7c2.log)
[Benchmark suite](/private/tmp/memorii-publisher-benchmark-60ebb7c2.log)

The isolated rerun hit the same two-second budget at a different point:
post-replay recall assembled the authorized result in 2,491 ms. Sharing the
digest scope across the four retained group primaries produced equal results
but did not improve time. Keeping strict parsing and one complete typed
byte-equality check removed a redundant full JSON re-encoding. The exact
retained primaries produced equal proof outputs and took 621 ms versus 762 ms
at the median on native macOS. All 121 focused codec and group-recovery tests
passed with warnings as errors. The isolated reference comparison matched
4,400 accepted or rejected inputs and decoded values. The full Linux proof
still owns the socket timing claim. The capture and recall assertions and
budget remain unchanged.

The preserved pre-fix fixture gave the original capture's exact committed
receipt on replay in 0.53 seconds. A fresh capture on a disposable copy
assembled a successful receipt in 2.14 seconds and exhausted the deadline
before the second authority sample. It returned a retryable 503. The exact
retry returned that committed receipt in 0.74 seconds. This confirms the
failure mode on a causal slice without changing the durable effect.
[Retained fixture probe](/private/tmp/memorii-v8-retained-capture-60ebb7c2.log)

The Linux run on `4ad59ab97433d9981e9cf000089d4c3174e8ce25` passed 103
and failed four before timed recovery, because the separate protected
decoder registry still measured the old implementation file. The official
source generator refreshed 181 decoder declarations and their three
manifests for the unissued v8 candidate. The same profile and all 181
schema bindings stayed byte-identical. Independent compilation matched and
all 58 independent vectors stayed unchanged. The focused registry and
runtime checks passed 258 tests with one opt-in Docker build skip. The
complete local Linux run must still verify the actual two-second budget.
[Linux registry pin failure](/private/tmp/memorii-governed-v8-durable-4ad59ab9-py311.log)

Frozen `6cc5c6911f86f87e55eda7cbf7a2f8fec2ceacfa` verified all 2,200 release
inputs and 6,516 decoder-source measurements. The exact candidate passed the
protected activation and signed writer startup regressions. Serial Linux
x64 with Python 3.11.18 finished with 106 passes and one failure in 39:39.
The first response to the strict Starling capture returned a retryable 503 at
`tests/support/recovered_native_capture.py:673`. The intake had committed and
an exact retry returned the stored receipt.
[Regenerated candidate Linux gate](/private/tmp/memorii-governed-v8-durable-6cc5c691-py311.log)

A disposable copy of the same recovery fixture showed that provider-grant
lookups accounted for 1,135 ms of a 1,735 ms capture assembly. The three
authority samples each checked the exact rows through a new generic store,
replaying the immutable batch history on each sample. The correction reads
the same three rows from one signed partition view per sample and retains
the current deployment, seal, scope, epoch, grant content, and suppression
checks. The two-second response bound and full Linux selector are unchanged.
[Retained-fixture phase timings](/private/tmp/memorii-v8-retained-binding-phases-6cc5c691.log)

The indexed lookup and existing scope and epoch denials passed 26 focused
tests. Independent review confirmed that grant issuance and each capture
sample use the already-fenced signed tuple and verify the three canonical
current rows. The in-transaction structured callback retains its existing
control-only check. The v8 runbook correction produced `9560602b` after the
initial `60d4304d` freeze. That first run was stopped so the complete selector
could run on the exact proposed PR head. The package and workflows have
identical bytes on the two freezes.
[Current full Linux run](/private/tmp/memorii-governed-v8-durable-9560602b-py311.log)

The complete `9560602b` Linux x64 gate passed all 107 tests in 46:32 with
Python 3.11.18 and exit status zero. It passed the strict recovered capture,
corrected-owner replay, exact receipt, and revocation assertions under the
existing two-second response bound. The same candidate passed 324 benchmark
contract and source-fingerprint tests, three installed Hermes tests and the
live policy preflight. The candidate was then pushed to PR #126.

Hosted run `46914203268` reproduced an import-order failure in the new codec
regression. Full Ruff passes after sorting that import. Static identity
hygiene and Pyright passed locally. Semantic Projection History verified
the 92-test count but was cancelled at its 15-minute job limit. Cache restore
logged an account egress limit. The cold install and collection consumed
approximately 13 minutes and 30 seconds, leaving about 87 seconds for
tests. The earlier hosted projection selector completed in about two minutes.
The current 92-case selector passed locally in 70.82 seconds. Budget 25
minutes for Static Analysis and Projection History, which share the same
dependency install. The dedicated projection ledger retains its ten-minute
runtime budget and assigns the additional time to setup headroom. Test
selection, warning policy and aggregate success checks are unchanged.
[Hosted run](https://github.com/nrag/Memorii/actions/runs/46914203268)
[Projection timeout](https://github.com/nrag/Memorii/actions/runs/46914203268/job/143577539964)
[Local projection result](/private/tmp/memorii-v8-projection-9560602b.log)
