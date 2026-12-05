# Luna dispatch and Stanza recovery integration

- Work ID: governed-luna-stanza-recovery-runtime
- Work type: implementation
- Delivery fidelity: Level 2 for the opt-in installed route and common failures
- Status: complete
- Coordinator: Codex
- Created: 2026-12-03
- Last updated: 2026-12-03
- Parent WorkPlan: [Governed recovery design](governed-luna-stanza-recovery.design.plan.md)
- Related WorkPlans: [Stanza source comparison](stanza-source-fallback.investigation-001.plan.md)
- Canonical inputs: Bilingual extraction base `592a0c26`, current governed catalog contracts, and the frozen extraction labels.
- Expected outputs: Exact Luna wire-attempt accounting, locally validated Stanza candidates, frozen-corpus evaluation, and an installed normalized write proof.

## Objective

Allow an installation with an explicitly selected recovery capability to reuse independently validated local project facts after three confirmed retryable Luna calls.

## Completion contract

The final candidate needs one production entrypoint readback with exactly three recorded Luna failures and a locally attributed Stanza fact committed under the captured catalog and writer fence. The frozen extraction evaluation must run all 50 labeled notes and record unsupported inputs, dispatches, independent validation decisions, and local candidate quality.

## Changed surfaces and proof

| Surface | Behavior | Verification |
|---|---|---|
| Luna project-assertion transport | SDK retries disabled, rechecked egress and one permit per outgoing call | SDK-boundary controlled tests |
| Recovery journal and writer | One pending dispatch, three-attempt maximum, exact profile/request and claim binding, CAS guards on the recovery row and operation-control row, lease check at write | Durable recovery-index tests including stale control and expired claim |
| Stanza project-assertion recovery | Pinned local model and independent full-source agreement for one affirmative English project owner or ISO deadline | Real Stanza asset tests, catalog quote-adapter and deny fixtures |
| Proposal recovery controller | Primary success or abstention terminates, unresolved reservation cannot retry, three confirmed failures can select a local candidate | Typed controller and combined frozen-corpus eval |
| Installed profile and proposal origin | Private opt-in, exact Luna egress, pinned backup assets, and a typed journal receipt joined to the atomic proposal | Four installed-wheel Docker cases passed |

## Current state and limits

The production selector, dispatch journal, sealed proposal, and existing
writer are connected in the bilingual extraction worktree. The initial
installed fixture exposed that the observation registry is pinned to
`contracts.py`. The typed recovery provenance now lives in the protected
recovery index and the persisted V3 proposal schema stays byte-compatible.
Independent review also identified the need to bind the actual Luna model
into admission, distinguish unknown completion from confirmed failure, and
retain a successful validated response for normalization retry. Those changes
are in the candidate. Later review identified startup handling for unresolved
dispatches and old-profile sources, expired operation leases, and provider
egress from the administrative revocation command. An unresolved dispatch
now closes as source-only while retaining its reservation. Startup will not
redeploy another profile for retained sources. Only the matching authorized
profile can reclaim a concluded journal after lease expiry. Administrative
revocation leaves pending extraction alone.

The frozen 50-note controlled evaluation recorded 75 scripted dispatches,
two accepted edges with exact labels and citations, English in-scope recall
of 2/3, and Spanish 0/38 with zero dispatches. The report records candidate
quality. The installed integration separately exercises durable publication.

The frozen corpus SHA-256 is
`37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5`.
The final network-disabled eval was reproduced from wheel
`df86763a98ed77008bdb21af6a31da1d26e75f515b66bc40d20169e27cc1ae77`.
The per-note report SHA-256 is
`fefb96b556b353ba0892605eb685aba4511490cbd48a31c39ec781d8cfad16bf`.

## Completion evidence

The focused installed-wheel regression passed 132 tests with warnings as
errors. The parallel installed integration process was killed by Docker.
The serial retry passed all four installed Hermes integration cases from
wheel `558d08c853a2c0d99c20401263ff1ac6440533f44988754743c51130fc42492b`
built from the same source. The test drives the installed entrypoint against
the frozen Saffron Quay note with real pinned Stanza assets and controlled
Luna responses. It verifies three retryable SDK calls, the retained Stanza
receipt, one durable ownership claim, the exact labeled source span, and
scoped retrieval after reopen. Luna success, authentication rejection, and
indeterminate completion also pass with their expected attempt counts and
publication outcomes.

The implementation closes the opt-in Level 2 scope. Live-provider quality,
additional production languages and predicates, rollout to the user's Hermes
installation, and release qualification remain separate follow-up work.
