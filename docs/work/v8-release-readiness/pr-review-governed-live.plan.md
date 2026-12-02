# Governed v8 PR review

- Work type: PR review
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Coordinator: Codex
- Parent: [Governed live implementation](governed-live-certification-implementation.plan.md)
- Related: [Original first-release review](pr-review.plan.md), [Durable Storage investigation](pr-gate-recovery.plan.md), [Release qualification](milestones/release-qualification.plan.md)

## Scope

Review PR #126 as an integration change. The release owner directed live
qualification from the exact merged `main` commit and release signing after
qualification. The [benchmark runbook](../../development/benchmark_certification.md)
records the v8 sequence. The release outcome remains open until the exact
merged revision passes its live and other applicable release gates.

## Identity and CI evidence

GitHub reported base and merge base `885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d`
and open draft head `2aedda05eb68d21f3506113664a7c46a0de50f1b` on
`codex/durable-delivery-implementation`. Main requires up-to-date `Unit Tests`
and `Benchmark Contracts`. Protection has no required approving-review count.
The one inline thread is outdated and resolved. The prior hosted run
`46800937056` finished with failures on that PR head. The current checkout
requires its own hosted evidence.
[PR #126](https://github.com/nrag/Memorii/pull/126)
[Resolved thread](https://github.com/nrag/Memorii/pull/126#discussion_r4724257491)
[Previous PR gates](https://github.com/nrag/Memorii/actions/runs/46800937056)

The initial local review freeze `60d4304d1930aa43bd6c02977cc054ebdb7bf66c`
contains 909 changed paths against the merge base. The benchmark design
document edited by the owner is absent. The review scope includes current and
historical ingestion and registry publication, durable SQLite and sealed
recovery, native SDK and operator paths, scoped read and directory admission,
benchmark evaluation and publisher, plus tests, workflows and release plans.
The related implementation and qualification WorkPlans own those behavior and
artifact ledgers. The independent scope review covered the major owners.
Complete path-level reconciliation and current-hosted revision verification
remain open.

The test review confirmed that the Unit Tests aggregate requires all 17
dependencies, including complete unit and terminal shard inventories.
Benchmark Contracts requires the suite and all eight report matrix entries.
The separate semantic-ingestion aggregate requires all eight dependencies
and verifies the exact 384-tuple transaction receipt set. Local Durable
Storage uses all 107 cases, Python 3.11 and `-W error`. No confirmed gate
bypass or exact-grant correctness finding arose from the reviewed delta.

The older runbook required pre-merge live certification for a designated
candidate. The approved v8 sequence designates the exact merged `main` commit.
This documentation correction preserves the same runtime contract and policy
matrix. It must be included in the exact candidate before the branch is pushed.

## Decision and next action

The tested `9560602b` head passed all 107 local Linux storage tests, 324
benchmark contract and source-fingerprint tests, three installed Hermes tests,
and the exact controlled directory checkpoint. It is on PR #126 and ready for
review. GitHub created synthetic merge `d61d982fa859b2f792bf782138c16443f43563e4`
and started PR Gates run `46914203268`. Static import order and the cold
projection job timeout require correction. The [gate investigation](pr-gate-recovery.plan.md)
owns both results. The [continuation scope investigation](debug-live-continuation-scope.plan.md)
owns the controlled runtime correction.

Approval remains open. Complete the full local Linux run on the follow-up
candidate before updating the PR. Verify the GitHub merge ref, all required
jobs and current review state on that exact head before merging.
