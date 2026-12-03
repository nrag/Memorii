# Qualification evidence for v8 candidate ff882ca8

- Work type: PR review and candidate evidence index
- Delivery fidelity: Level 3, first production rollout
- Status: hosted PR Gates completed with a failed required check; release held
- Related work: [release acceptance](first-release.plan.md), [storage debugging](pr-gate-recovery.plan.md), [previous qualification](candidate-bc5f3166-qualification.plan.md)

## Exact candidate

- [PR #126](https://github.com/nrag/Memorii/pull/126), branch `codex/durable-delivery-implementation`.
- Commit `ff882ca8177937a8d294d2591f6d50729bd67c4d`, tree `5f0c3f3be6953f2429440b1ab3c071ddb6d57953`, base `885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d`. GitHub reported synthetic merge `b1cb1af2495b3ac134ed732078c8df01d394da56`.
- Clean detached source and unsigned artifacts `/private/tmp/memorii-v8-candidate-ff882ca8.holgJFNB`. Verified all 2,127 committed pins. Their manifest SHA-256 is `a48ee954968e44a34e393fba99be0246623c00e962aa9df4224a288d3900f857`.
- Wheel SHA-256 `178ab1389e680a21a0379386e9e05f27c75b33c11b13fddfe38e544442031700`.
  [Artifact inventory](/private/tmp/memorii-v8-candidate-ff882ca8.holgJFNB/artifact-inputs.json) SHA-256
  `adf4e537c56c75150543f6c1e24765edbae2b6d872e92f8afc1249e642c56abb`.
  Application payloads, dependency locks, both native host archives and the SDK
  archive match the preceding inventory. The head-built wheel archive uses the
  new commit timestamp.

## Verification status

- [PR Gates 46516857521](https://github.com/nrag/Memorii/actions/runs/46516857521)
  is the hosted run for this exact head. The scoped-context job now has a
  30-minute operational limit, verbose progress, and slow-case durations.
  The 146 selected cases, warnings-as-errors and strict aggregate stay in
  force. Ruff and all 21 workflow configuration tests passed locally. The
  exact same scoped tests passed all 146 cases in the preceding detached
  checkout with identical application and selected test sources. Hosted
  Scoped Context Integration, Static Analysis, Package Smoke, Host Container
  Certification and Benchmark Contracts passed on the tested merge. The two
  retained Hermes jobs and [CodeQL](https://github.com/nrag/Memorii/runs/142195032459)
  also passed.
- The preceding candidate's [storage job](https://github.com/nrag/Memorii/actions/runs/46510159602/job/142171006634)
  finished within its 75-minute budget with 106 passed, one failed. The
  automatic recovery case reached the 90-second deadline without observing
  the first signed assertion. The same fixture passed on macOS with the
  installed wheel and both focused protected socket cases. The candidate's
  independent [storage job](https://github.com/nrag/Memorii/actions/runs/46516857521/job/142194676924)
  reproduced the same failure after collecting all 107 cases. It passed 106
  and failed one in 3,311.57 seconds. The exact [Unit Tests aggregate](https://github.com/nrag/Memorii/actions/runs/46516857521/job/142230180289)
  failed. The other 58 jobs in PR Gates succeeded.
- The staged Pi and OpenClaw archives passed the macOS installed functional
  journeys on the preceding frozen application payloads with a loopback
  stub. The locked Python, Pi, OpenClaw and SDK audits reported no High or
  Critical findings, and the audit and SBOM bytes are in the inventory.

## Qualification blockers

The retained Hermes provider has a confirmed P2 on renewal of its seven-day
consent. The reproduced failure affects stock JSONL and unregistered v8
SQLite and is independent of the deferred managed Hermes task path. The
live certification CLI still lacks a production provider composition using
governed writer and ingress authority. Exact-wheel keyless reproductions
confirm both findings. The live run was cancelled before the provider matrix
executed. Native idle SSD capacity has no registered repository runners.
The approved long-running host evaluation, complete exact-artifact and
security qualification, and eventual signing and clean consumer proof are open.

## Next action

Discriminate the hosted automatic recovery failure in the linked debugging
WorkPlan. Keep the release held for the required gate, the retained Hermes
and live benchmark fixes, and the remaining qualification evidence.
