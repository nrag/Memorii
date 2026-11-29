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
in a separate unit suite. This investigation is complete. Future changes
to the recovery timing budget belong in a separate performance effort.
