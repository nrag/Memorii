# First release PR review

Work type is PR review at Level 3. The
[qualification milestone](milestones/release-qualification.plan.md)
owns candidate test results. This review owns approval for
[PR #126](https://github.com/nrag/Memorii/pull/126).

The base and merge base are `885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d`
on `main`. The current PR head is
`0c7de847133572dbaebb451492febd8153e1764f` with tree
`cd428e0405eb081d0e9866c600516e24e5590d0d`. The provisional PR merge is
`15ea21b3f712850b9b3b5b4525c2c54a7f8828d4`. The PR is draft and the
reviewed bytes are read from Git. The working checkout contains separate
uncommitted documentation. Maintainer branch protection requires both
Unit Tests and Benchmark Contracts with an up-to-date base. The only
existing review thread is resolved and outdated.

The wheel and native assets were frozen at `e4810524`. Later commits change
CI, its two manifests, unit fixtures and evidence files. Confirm package
input and artifact identity separately from PR merge check identity.
The tested source tree is `28576b071ec9855915d435aea08b28ad309718f6`.
The reviewed PR workflow SHA-256 is
`9130fadf5252ca0d1a7296495f1a7dfa72caf30e23a296188fd148864e37d0eb`.
[PR Gates run 46253948039](https://github.com/nrag/Memorii/actions/runs/46253948039)
reported a failure in the temporary timed stack diagnostic. The follow-up
head `5a242ddee8711b2976b905c83554f59507b507c9` removes that diagnostic
and refreshes its proof hash. It does not change runtime inputs. Its
provisional merge is `0fc50bdc5e81858037cc71e1154e9e1c81fa4f0e`.
[All 60 hosted gate jobs](https://github.com/nrag/Memorii/actions/runs/46255854128)
concluded without failures, including both protected aggregates.
[CodeQL](https://github.com/nrag/Memorii/runs/141324322500) passed on that
head.

Three independent reviewers examined requirements, runtime correctness and
test evidence. Confirmed findings under the full first-release design:

| Product priority | Approval disposition | Finding |
| --- | --- | --- |
| P1 | changes_required | The normal fresh install reports ready after custody registration and sealed activation, then refuses native startup because it has no replacement marker. Reproduced against the installed frozen wheel. The common ingress and release verifier has the same replacement-only requirement. |
| P1 | changes_required | The installed backup command refuses registered storage. Reproduced in read-only on the installed frozen wheel. This prevents routine backup of data written after custody setup or replacement activation. |
| P2 | changes_required | The installed recovery commands can consume a historical receipt, but expose neither issuer enrollment nor receipt issuance. Exact recovery tests call the Python APIs for both. The managed drain CLI refuses registered roots, leaving pending resumes dependent on a later native capture for that task and source. |
| P2 | changes_required | The documented fresh Hermes setup uses the validation image and can select JSONL. The protected installed callback rehearsal injects a host-supplied configuration that the stock distribution has no operator entrypoint to provision. |
| P2 | changes_required | Active native custody rechecks the entire signed journal suffix on each changed publication. The 4,096-entry ceiling allows about 2,048 publications per activation, with no headroom in operator status. A manual read-only and reseal transition can renew it. The direct native storage capacity driver uses an unregistered sidecar and does not measure this path. |
| Not applicable | blocks_approval | Applicable evidence still includes a successful live component report with the approved model, the project signer and clean-consumer verification, the native host and catalog runtime bounds, separately qualified recovery media, and passing exact PR and capacity gates. |

The first two failures reproduce with a freshly installed wheel and a
locally initialized primary. In read-only, register independent recovery
and attempt a new data backup. It fails before snapshot capture. Activate
with `change_mode_with_recovery`. The owner status reports ready, and
`LiveRecoveryAuthority.acquire` rejects the missing replacement activation.
These outcomes separate the product blockers from the passing installed
replacement and ordinary unregistered host journeys.

Decision is blocked. Resolve the release scope before refreezing a wheel.
The smallest complete correction for the full release is a single
operator journey covering fresh registered serving, protected backup and
seal refresh, issuer setup and receipt issuance, replacement and rollback,
and operator-driven drain after a restart. Attach the distributed Hermes
launch path and signed seal renewal to that journey. Use ordinary installed
entrypoints and prove revocation and suppression on both serving roots.

Native qualification finished. Both macOS distributions passed. Both
Linux distributions exceeded the startup target by under 54 ms, with
every other budgeted series passing. No exception was applied to the
measured candidate. The separate native host functional proofs passed on
macOS for Pi and OpenClaw and do not cover registered primary serving.

The next action is to reconcile the release owner's scope decision before
any new freeze.
