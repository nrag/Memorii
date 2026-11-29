# Diagnose the durable storage CI timeout

Work type is debugging at Level 3. The parent is the
[release qualification milestone](milestones/release-qualification.plan.md).

Durable Storage Integration must pass all existing cases with warnings
treated as errors. On the frozen candidate `e4810524`, [job
141283242613](https://github.com/nrag/Memorii/actions/runs/46242818316/job/141283242613)
collected 102 tests and hit its 20-minute deadline. The last completed
module was older restore generation. The subsequent managed replacement
module did not emit a complete progress line. On the same wheel, the
installed Mac rehearsal completed the managed replacement cases within a
60-test, 415-second run.

The two possibilities are a blocking operation specific to Linux or
accumulated runtime across the replacement cases on hosted hardware.
File-level progress cannot distinguish them. Keep the suite, timeout, and
warnings policy intact. Print each started test, stacks after 120 seconds,
and the slowest timings on the next hosted run. Run CPU-heavy reproduction
outside the two dedicated native qualification hosts.

Completion requires a specific cause, passing coverage for the affected
recovery path, and a green required hosted gate.

[The instrumented Linux job at `f48ae643`](https://github.com/nrag/Memorii/actions/runs/46244749723/job/141289243810)
passed all 102 tests in 873.89 seconds. Inert replacement cases completed
within a second together. The three historical proof and succession cases
took 247.66, 323.04, and 211.26 seconds. The timed stacks showed advancing
work in exact replay, contract encoding and digest verification. Each slow
case subsequently passed. This supports cumulative verification cost on
hosted hardware as the cause of the deadline pressure. No coverage or
runtime behavior changed.

The same [required suite on `164d16c2`](https://github.com/nrag/Memorii/actions/runs/46245313369/job/141291014686)
also passed. The only change between those two results is a typed fixture
in a separate unit suite.

The [`358a3a9a` hosted run](https://github.com/nrag/Memorii/actions/runs/46248346803/job/141300550447)
hit the 20-minute deadline again. All three slow recovery cases passed in
320, 413, and 314 seconds, respectively. The third completed just before
the cancellation. The aggregate recorded Durable Storage Integration's
cancellation as its failing dependency. This reproduces deadline pressure
after the test and workflow pin fixes.

Allocate 30 minutes to the hosted job to cover the measured 17.5 minutes
for the three cases, setup, and the other 99 cases. Retain the same
selection, warnings policy, per-operation limits, and exact product
verification. The installed-proof manifest pins the updated workflow.

[The first 30-minute job](https://github.com/nrag/Memorii/actions/runs/46252230431/job/141312828404)
passed in 21 minutes 36 seconds. A subsequent source-identical job ended
with SIGSEGV partway through emitting a timed stack in the last historical
succession case. Remove the temporary periodic stack dump now that it has
established the runtime distribution. Preserve pytest's normal fatal
exception reporting, per-test progress, and durations. The crash location
alone does not identify a cause.

[The `5a242dde` hosted run](https://github.com/nrag/Memorii/actions/runs/46255854128)
passed Durable Storage Integration, all unit shards and the required
Unit Tests aggregate. The investigation is complete. Any repeated native
crash warrants a new trace before changing runtime or coverage.
