# MessageStore Formal Approval Remediation

- Work ID: virtualemployee-integration-approval
- Work type: design
- Delivery fidelity: Level 2 early real-world testing
- Status: complete
- Created: 2026-11-28
- Parent: archived `docs/work/virtualemployee-integration/design.plan.md`
- Review: archived `docs/reviews/virtualemployee-integration/memorii-message-store-formal-510a5ce.md`
- Baseline: `62b348dcc9b66491975aab2d1a3cd3f7f44530f4` with the targeted extraction corrections recorded in the archived review
- Frozen candidate: isolated branch `codex/message-store-metadata-replay`, `107234e90745341d77718e01aacf4dfa2c39462b`
- Earlier remediation candidate: `codex/message-store-approval-candidate`, `f3ebf0f14208431fdc72b1d7cae0f009613d79e9`
- Verified replay descendant: `66fd758c91780d2951e1f95134e3b51bfc4032d6`
- Generic-host descendant: `8d93d2d7aa27c31cae7ab2af0be918a8ff77cd08`
- Approved design: [PostgreSQL MessageStore](../../design/postgresql_message_store.md)
- Frozen evidence and review: [PostgreSQL Level 2 approval record](../../reviews/virtualemployee-integration/memorii-message-store-postgresql-approval-107234e9.md)
- Gate resolution: archived `docs/work/virtualemployee-integration-approval/postgresql-connection-debug.plan.md`
- Implementation handoff: [Post-v8 implementation WorkPlan](../post-v8-postgresql-message-store/implementation.plan.md)
- Exclusions: VE migration, ScyllaDB changes, staged SQLite v8, and the retention DCR

## Approved Design Baseline

The approved design is `docs/design/postgresql_message_store.md` at
`107234e90745341d77718e01aacf4dfa2c39462b`. The original Markdown has
SHA-256 `67ca59fc51d7a0fbf874d1de37ed37a1d85830dff4dc9efa8f49d95d126c8dad`.
The repository copy updates the references to the archived review and the
frozen registry path. The approved contract text is otherwise the same.

The following archived inputs retain the digests recorded for the frozen
candidate. They document the reviewed proposal and its source authority.

| Historical input | SHA-256 |
| --- | --- |
| `docs/work/virtualemployee-integration-approval/reference-and-replay-contract.md` | `6a2d36a3cd82b4302eca843ded553aee325df1ca3cf485cf4455cb98f8528c02` |
| `docs/work/virtualemployee-integration/package-message-store-contract.md` | `e5693cbdb614178a60250c8bab5f1042f45550f2c112048f0c87cdb13264c0a8` |
| `docs/reviews/virtualemployee-integration/memorii-message-store-formal-510a5ce.md` | `a9a441a013b78937c7b5a2a1215065a0a525150834035952bc28da9bbb8fb0a3` |

## Requirements

| Scope | Baseline evidence | Closure |
| --- | --- | --- |
| Lexical availability | Exact-current reads tolerated corrupt lexical content. The real blocked relation also halted the baseline's canonical operations. | Installed proof completed lookup, history, append, edit and dispatch while search was blocked by a real PostgreSQL lock. Search recovered current exact matches after release. |
| Recovery and reconciliation | Physical exact-head restore and a recorded gateway receipt passed. Revocation after the initial admin check and earlier acceptance cuts were open. | Installed proofs deny revoked restore and pre-disable data, recover owner-proven effects on both backends and keep ambiguous effects pending. |
| Claims and generic authority | One signed native assertion and separate queued and recall grants pass under a local custody fixture. | Native multi-assertion output and current authorized support. Install the real native validator behind a genuinely generic host authority. |
| Signed format and replay | The prototype has a narrower journal. Exact-head restore passes through the installed factory. | An explicit canonical version with scoped member grammar and policy, then installed exact-head and independently authorized tail reconstruction evidence. |

The previous targeted fixes are regression requirements. Keep the signing
format and trusted owner contracts explicit as revised in this work.

## Evidence And Remaining Order

The earlier feasibility sequence below records how the package reached the
frozen candidate. The candidate now uses signed v2 in both publication and
restore and exposes complete native claim sets through protected recall.
The unfiltered installed collector passed all nine cases in one invocation on
the frozen wheel using direct native PostgreSQL 15.20 data and control servers.
The independent requirements, correctness, and verification lanes found no
remaining validated P1/P2 defect for the selected Level 2 scope. The approval
record retains earlier failed Docker-based runs alongside the passing gate.

The three common failure paths are implemented in the isolated
candidate. Infrastructure and external owner bindings remain future
product integration work. The approved effect-status meaning is closed:
an accepted receipt settles the exact attempt; positive owner proof of
definitive closure allows one fresh fence under current authority; an
unknown or malformed result triggers no redispatch. Gateway settlement
and response recovery receive only attempt metadata. A reconstructed
lexical projection cannot certify source authorization or supply raw
bodies. The independent control deny remains separate from physical
activation and erasure.

The replay descendant verifies signed metadata separately from body
hydration, checks the authorized selected body before release, and checks
all live commitments during PostgreSQL restore. Its
archived `prove-current-body-replay.py` proof rejects missing
or changed current bytes, then activates an older backup advanced by
the original tail with just current bodies. Its real table-lock and
overlapping extraction regressions also passed. It still uses the
feasibility journal's version 1 envelope.

The archived `run-generic-host-proof.py` proof builds the exact
descendant and verifies a host-issued synthetic production authority.
The real native validator published a reference-only PostgreSQL claim
and a new instance recalled it. An altered presentation was refused
before gateway dispatch. The test uses no Hermes sidecar.

The archived `prototype-signed-registry.py` proof round-trips the
proposed member families through the canonical typed encoder, rejects
wrong version, scope, cardinality and ordering, and checks fixed
signature framing and the current head, root, and activation binding.
The combined vector digest is
`e6a7022345e9ac4029362da5c5d33cb1a10c8d0d93771c3228db48f96592232e`.
This earlier codec experiment preceded the installed PostgreSQL factory's
complete registry and verified materialization root.

The implementation followed the reference and replay contract through native
outcomes and host authority, then signed PostgreSQL publication and current
support, then installed exact-head and offline tail recovery. The frozen
candidate and the approval record retain the result.

## Completion Contract

Close DREV-432, DREV-433, and DREV-435 through DREV-438, along with any
confirmed same-boundary regressions. Show revision-bound evidence through
the registered installed package, freeze the source and design, and rerun
the three independent formal lanes.

## Closure Plan

| Finding | Required result | Evidence for formal review |
| --- | --- | --- |
| DREV-432 | Current administrative authority governs restore. Workspace disable survives an older data image. | Rerun queued revocation, both activation cuts, exact retry, and sibling-workspace availability on the final installed wheel. |
| DREV-433 | Interrupted work settles only on exact owner evidence. | Rerun accepted, closed, unresolved, malformed-receipt and overlapping acceptance cases through the installed owner methods. |
| DREV-435 | Canonical transcript stays available during a search outage. | Rerun real PostgreSQL lock and repair, authorized search and normal transcript, notice and edit checks on the final wheel. |
| DREV-436 | The installed generic host publishes an exact native result set and can recall all authorized current claims. | Test two distinct valid assertions in one message, native abstention, same-origin dedupe, private/public support, and two-to-one-to-zero transitions. Verify old evidence is withdrawn on edit and restore. |
| DREV-437 | A generic host and the publisher and replay owner use the same exact versioned contract. | Repeat generic installed success and refusal. Check workspace/history, signatures, receipt and member identities and deterministic materialization with the installed versioned PostgreSQL codec. |
| DREV-438 | The installed package verifies the complete promised signed history. | Collect one installed journey for exact head and older image with authenticated tail and current bodies. Cover absent or divergent tail, tombstone, alias, edit, exact retry, current authority and signed terminal members. |

The frozen candidate and an exact installed wheel carry the closed native
terminal, protected support read, and versioned publication and restore codec.
The independent reviews cover that freeze. The combined installed gate passed
with exit 0 in 414.701 seconds on Python 3.12.16, PostgreSQL 15.20, and SQLite
3.54.1. The fixture transport changed and the wheel, proof inputs, and tracked
collector remained byte-identical. PostgreSQL support is approved for the
selected Level 2 scope at `107234e90745341d77718e01aacf4dfa2c39462b`.

## Next Action

None. The installed gate and independent verification are complete for the
frozen Level 2 candidate. The separate implementation WorkPlan starts after
the SQLite v8 changes merge.
