# Governed checkpoint reads

- Work ID: governed-checkpoint-reads
- Work type: implementation
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Coordinator: Codex
- Last updated: 2026-12-01
- Parent WorkPlan: [governed live certification](governed-live-certification-design.plan.md)
- Canonical inputs: `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`, the installed scoped read contract, and the exact benchmark checkpoint clock

## Objective and scope

The installed protected semantic read must support a historical or future
checkpoint coordinate while issuing and expiring its short-lived host grant
against current real time. Current callers can continue to use one current
timestamp for both. Keep the existing rendering, authorization and custody
boundaries. Use the existing `ScopedContextRequest.reference_time` field.
This slice supplies time-correct protected reads. The broader live certificate
still requires directory authority, canonical entity binding, verified outcomes,
ranked evidence and real provider accounting.

## Evidence and ownership

- At `a3d18a5f`, `HermesCompletedTurnRuntime.prefetch` used one time for
  grant expiry and valid-time selection. Prior exact-wheel experiments
  reproduced that an old simulated checkpoint produces an expired grant.
- The single implementation writer owns the existing runtime and focused
  recall tests. The coordinator owns this plan and package input refresh.
- A regression must prove that the original source is invisible just before
  its authenticated interval and visible afterward using the same current
  grant clock. It must also preserve foreign-author denial and the default
  current-time behavior. Use a controlled transport or an already committed
  fixture and the normal authorized retrieval path.
- Preserve the user-owned accumulation-benchmark edits and prior release
  work. Local tests and release input verification precede any review.

## Implemented and verified on the local delta

- The existing runtime accepts an optional, timezone-aware `reference_time`
  and normalizes it to UTC for scoped retrieval. The stock Hermes bridge
  still calls the existing facade with the real date inside its
  custody-protected release. The runtime still derives the grant lifetime
  from that real date.
- The installed product regression held the grant clock constant across both
  checkpoint times. It verified invisibility before the assertion, visibility
  afterward, denial for a foreign author and an expired grant, rejection of
  naive timestamps, and no new extraction calls during reads. Five focused
  product, unit, consent, and custody tests passed with warnings as errors.
- Ruff, installed stock profile verification, and diff validation passed.
  The package input check covered all 2,127 paths and refreshed only the two
  changed source and test pins. The shipped profile and component identities
  still verify. This evidence covers the local delta before branch review.
- A focused independent review found no P1/P2 issue with the clock slice. It
  identified non-UTC timezone handling, corrected by normalizing the
  reference instant and adding an offset-aware regression. The benchmark
  contract and runtime tests passed 239 checks with warnings as errors. The
  modified regression passed against both workspace source (66.10 seconds)
  and an offline wheel containing only the intended delta over `a3d18a5f`
  (66.25 seconds). The wheel test verified the installed import and
  `memorii.hermes.provider_service` entry point first.

## Next action

Include the local clock delta in the exact source freeze for coherent
governed certification review.
