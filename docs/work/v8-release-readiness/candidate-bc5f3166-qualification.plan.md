# Qualification evidence for v8 candidate bc5f3166

- Work type: PR review and candidate evidence index
- Delivery fidelity: Level 3, first production rollout
- Status: hosted scoped-context timeout; release qualification held
- Related work: [release acceptance](first-release.plan.md), [storage gate debugging](pr-gate-recovery.plan.md), [superseded candidate](candidate-32e50782-qualification.plan.md)

## Identity

- [PR #126](https://github.com/nrag/Memorii/pull/126), branch `codex/durable-delivery-implementation`.
- Commit `bc5f31664ff94631ddf6b22085f5ad234e3cc4ca`, tree `c080c20c4b69a61ff3dcb9bcde77251f30d58edb`, based on `32e50782fa35b0b9d9f5aad03703144851e3dafc`.
- PR base `885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d`. GitHub's reported synthetic merge is `818de77c742bac9a39ae1ca3fa0f86672829133c`; bind each hosted result to its executed identity from the checkout log.
- Clean detached build `/private/tmp/memorii-v8-candidate-bc5f3166.Kze32Ygv/source`. All 2,126 smoke input pins matched manifest SHA-256 `21cd711cf4c5285c7bcf6dc713231d5b326a4e90fc734db7e4887f78bfbeae00`.
- Unsigned wheel SHA-256 `8578ef1f076139a269ed35d4ddea1efd3026aee6315aa3061b90d5ece91e8456`.
  [Local artifact inventory](/private/tmp/memorii-v8-candidate-bc5f3166.Kze32Ygv/artifact-inputs.json) SHA-256
  `e1ab4e54ad859239a8bff5dd86f563dfd8ebd9f79d58cc832224d3d213bb3801`.
  All wheel member bytes, both native archive bytes, the SDK archive, and
  audited lock inputs are identical to the previous candidate. The wheel
  archive was rebuilt using this commit's timestamp.

## PR checks

The [prior hosted run](https://github.com/nrag/Memorii/actions/runs/46497208934)
completed the storage suite with 106 passing tests and one failing recovery
poll. The candidate corrects the fixture poll and allocates 75 minutes for
the full unchanged storage suite. The exact signed receipt and publication
acknowledgement assertions remain. Full Ruff and 21 workflow configuration
tests passed. A controlled test reproduced the previous polling failure and
confirmed the bounded retry and fail-closed outcomes with the correction.
The corrected automatic native recovery rehearsal and both protected-socket
release cases passed against the installed application bytes in 633.30 seconds.

[PR Gates run 46510159602](https://github.com/nrag/Memorii/actions/runs/46510159602)
is running on the exact new head. Static Analysis, Package Smoke, Benchmark
Contracts, and the two retained Hermes gates passed. Scoped Context
Integration was cancelled at its existing 15-minute limit. The previous
candidate passed the same selector. Durable Storage Integration was still
running when the scoped-context timeout was diagnosed. All 146 cases passed
locally from this frozen checkout in 273.99 seconds with warnings treated as
errors. The installed no-key catalog workflow took 270.48 seconds of that
run. The next candidate uses a 30-minute scoped-context job and retains the
entire selection.

The staged Pi and OpenClaw host archives and exact wheel passed the native
macOS functional journeys with the loopback model stub, including signed
capture, restart and model recall, scoped denial and revocation. OpenClaw
also passed the transcript projection-isolation check. The first concurrent
attempt collided on the two fixtures' fixed observation port, and Pi passed
when rerun separately with a fresh isolated profile. This provides installed
functional evidence. Native sustained capacity and live model qualification
require their own evidence.

## Release decision

Hold merge and signing. The supported Hermes memory provider still fails
to reopen after renewing the seven-day consent. The live certification CLI
still lacks the production writer composition needed for authorized provider
ingress. The exact installable code was preserved in this gate-only delta.
Both findings were reproduced on the exact frozen installed wheel without any
provider credentials. Native idle SSD capacity remains unavailable with zero registered
qualification runners. The retained long-running evaluation, same-wheel
host and capacity qualification and signed clean-consumer evidence are open.

## Next action

Capture the exact hosted storage and Unit Tests aggregate outcomes, then route
the independent retained Hermes and live composition blockers into their
own remediation and qualification work.
