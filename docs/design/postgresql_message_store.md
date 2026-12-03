# PostgreSQL MessageStore

This design adopts the post-v8 Memorii MessageStore support envelope for
Level 2 early real-world testing. The supported PostgreSQL operations are
canonical attributed transcript append, edit, delete, lookup and history,
lexical message and thread search, stored-notification delivery, governed
reference extraction and protected recall, and signed publication recovery
and restore. A host selects this capability through the registered package
factory. This adoption applies to that package capability. The staged
SQLite v8 release, VirtualEmployee deployment and cutover, production
backup and WAL operations, and physical erasure qualification have separate
acceptance. VirtualEmployee continues to use ScyllaDB. PostgreSQL
MessageStore starts with empty version 2 history. The formal version 1
feasibility format remains readable through its pinned candidate. Local
version 2 review drafts were never supported stores and carry no migration
contract.

This document adopts the scoped parts of the MessageStore Reference And
Replay Contract for the formal package review of `510a5ce9`. That proposal,
the formal review, and the Memorii MessageStore Package Contract are
content-pinned in the [approved design baseline](../work/virtualemployee-integration-approval/design.plan.md#approved-design-baseline).
This governing design defines the retained PostgreSQL signed record families
and the Level 2 gate.

## Composition And Authority

The entry point is `memorii.message_store:build_message_store` in
`memorii.message_store`. It selects an explicitly configured backend.
SQLite retains its native partition coordinator and authenticated transcript
owner. PostgreSQL owns the same logical transcript behind a non-owner,
non-bypass row security role. A transaction-local coordinate represents the
canonical pair of authority namespace and workspace key. Every signed
record binds that typed pair and the immutable history identifier.

The PostgreSQL factory requires configured signing and commitment-key
references and a verifier for the current signing key. Verify the exact key
identifier and public key at composition and before scoped publication,
reads, effects, and recovery. Missing, unavailable, or negative verification
refuses the operation. The signed head binds the trust registry digest.
The independent control database owns the current head, active physical
incarnation, publication fence, and any workspace denial. A data image
cannot replace current control or key authority.

An operational connection failure without a server SQLSTATE allows one
fresh connection attempt before any application statement or external
effect. Query errors, open transactions and dispatched effects follow
their own recovery contracts.

The host owns opaque operation grants, live source policy, and the complete
requester and destination audience. Each PostgreSQL grant carries the
verified authority namespace alongside its workspace key. Resolve and
recheck the exact grant
before protected access and at its release or effect boundary. The host's
current decision enforces individual grant revocation, including after
restore. The package records one-way workspace disable as a signed
`workspace_denial` in independent control. It validates the exact workspace,
history, decision, and monotonic control coordinate before denying reads,
workers, or activation. Physical erasure has a separate outcome.

## Transcript And Lexical Search

The canonical transcript owns verbatim human and assistant messages.
Append establishes one stable scoped message identity, immutable attributed
metadata, the original stored-at time, and one stored-notification intent.
Edit retains origin, author, role, and original stored-at time. Delete
withdraws the exact source. A verified delete that arrives before the
original append reserves the origin and message as a tombstone. Stale or
withdrawn deliveries preserve their terminal receipts and order reservations
without adding work. An exact retry returns the original receipt. A distinct
operation at an already reserved source order conflicts. Verify command
scope, expected origin, caller, and exact write digest before opening the
workspace transaction. Admit strict UTF-8 bodies up to 1 MiB with no NUL.

Lookup, history, and search release only exact authorized current
revisions. The shared lexical grammar is literal terms, phrases, and
identifiers in interactive mode, and terms in reply mode. Normalize using
Unicode 15.0.0 NFKC, full case fold, and NFKC again. Interactive search
requires every distinct normalized clause. Reply mode requires at least
one. Index projections identify possible candidates; exact verification
uses the authorized current canonical body. Rank eligible hits by matching
identifier and phrase clause count, distinct matched word count, original
stored-at time (all descending), then message identifier UTF-8 bytes
ascending. Count only tokens from satisfied clauses. Return null
similarity. A missing, blocked, or invalid lexical projection can make
search unavailable while canonical lookup, history, mutation, and stored
notice handling remain available. Rebuild the projection from current
canonical bodies.

## Native Work And Reference Recall

The extraction worker binds an immutable work intent, exact current human
revision, approved profile, verified generic host authority, and verified
capability monitoring authority. Refuse a missing monitoring authority
before gateway dispatch. The worker
verifies source, provider transport, and current effect authority before
passing transient bytes to the configured gateway. Gateway status and
response recovery receive only attempt identity and receipt metadata.
Ambiguous or malformed settlement keeps the attempt pending. A fresh
fence requires positive owner proof that the previous attempt closed
without acceptance and a new current authorization decision.

The native owner verifies the normalization, graph terminal, recovered
operation members, exact retained-source spans, owned segment ranges, and
accepted segment receipts. A completed attempt publishes one terminal
for the immutable effect. `accepted` carries the complete ordered typed
claim set. `no_claim` carries complete accepted segment receipts and
requires explicit abstention and a verified graph with no claim operations.
Negative work authorization denies before publication. Pending gateway
outcomes remain in independent operational progress.

Authorize exact live single-message derivations for the requester and full
destination audience before checking body bytes, grouping, counting, or
ranking. The fact key includes the approved predicate and profile
semantics, verified stable subject and typed value, normalized qualifiers,
and effective temporal coordinates. Only configured source authorities
issue stable identifiers for verified references. Ephemeral graph
allocations and display text carry no cross-source identity authority.

Count one contribution per verified origin. Assistant repetitions
contribute zero. Equivalent assertions from one verified upstream origin
contribute once, including a transformed delivery or quote. An otherwise
eligible assertion with unresolved cross-source identity can be returned
as single-source evidence. When original and transformed origin
coordinates cannot be compared, count independent corroboration only
among origins proved distinct. Preserve the evidence the audience may
see.

For a single-valued predicate, recognize competing values of the same
stable slot when their effective intervals and signed live histories overlap.
Evaluate disagreement within the
authorized evidence view and keep conflict disposition separate from
current support and immutable assertion validation. Preserve recorded
contradiction through withdrawal, so deleting opposing evidence cannot
promote a previously contradicted claim to affirmative recall. Release
historical conflict only within its authorized evidence view. Evidence
outside the current audience cannot alter visible presence, order, conflict
disposition, or support counts. A source edit or deletion withdraws its old
revision from all current support; retain the signed history and omit a
claim when no authorized current support remains.

The host issues an exact revision inventory for the complete authorized
evidence view. A refreshed grant for the same audience includes still-authorized
withdrawn coordinates needed to evaluate historical disagreement. Those
coordinates permit conflict evaluation. Current signed liveness governs
body verification and current support. A genuine audience revocation removes
the coordinate from that audience's inventory.

## PostgreSQL Version 2 Publication

The package signed registry at `memorii/memorii/message_store_registry.py`
in the frozen candidate defines the closed positional field schemas,
validation, signature purposes,
and canonical materialized family order. Canonical typed bytes encode
`(kind, 2, payload)`. Decoding checks the exact kind, version, field types,
arity, membership, and re-encoded bytes. Signed kinds authenticate the
ASCII purpose, a NUL separator, and lowercase hexadecimal canonical bytes.
The PostgreSQL v2 purpose identifies each independently signed
`transcript_revision`, `publication_batch`, `publication_head`,
`pending_publication`, and `workspace_denial`. Claim assertions use the
existing closed semantic assertion schema inside the typed encoding.

The body commitment is HMAC-SHA256 over the canonical typed tuple
`("message-store.postgresql.body.v2", scope, history_id, commitment_key_id,
origin, message_id, revision, exact_body)` with the configured commitment
key. The body is the exact admitted UTF-8 transcript string with no
normalization. The distinct command digest binds the immutable mutation
request for retry before assigning a revision.

| Publication | Exact ordered member inventory |
| --- | --- |
| Applied transcript mutation | `mutation_reservation`, `operation_receipt`, then `transcript_revision` or `origin_tombstone`. A live append adds one stored-notification `work_intent`. Eligible live append and edit add one reference-extraction `work_intent` after any stored notification. |
| Stale or withdrawn mutation | `mutation_reservation` and `operation_receipt`. No new revision or work. |
| Alias | One `origin_alias` binding an authenticated posted-delivery receipt to its canonical origin and message. |
| Native result | One `extraction_terminal`, followed for `accepted` by all `reference_claim` members sorted by normalized operation coordinate. `no_claim` has zero claim members. |

An edit and a delete sign the exact successor at the reserved order. The
reducer binds the withdrawal dependency to the signed prior revision and
the successor. A tombstone records the prior live revision digest when one
exists. Reject standalone `authority_transition` batches. Workspace
denial is an independent signed control record. The current host grant
decision and the retained signed history have distinct owners.

The batch signs the exact ordered member digests and complete logical
materialization root. The stored batch carries its encoded members and the
detached live-revision signature when present. Publication verifies the
same memberships and transition rules as normal replay. The head binds the
workspace and history, last batch position and digest, root, eligibility and
control coordinates, and signing-key registry. The signed pending envelope
binds exact old and proposed heads, command, batch, active physical
identity, and fence. Retries and overlapping workers settle exactly one
logical outcome.

The root covers current pointers, origins and aliases, order reservations,
immutable revision and claim metadata, support and eligibility dependencies,
work intents, receipts, and the replay index in canonical family and key
order. Lexical indexes are rebuildable. Effect attempts and receipt
reconciliation belong to independently current operational state; replay
does not restart accepted or ambiguous effects.

## Restore And Level 2 Acceptance

The registered restore path verifies the entire signed chain and its
ordered members. Recompute and verify each anchored materialization root.
For an older physical snapshot, verify its signed prefix root and logical
membership using that snapshot's history before staging the authenticated,
contiguous suffix. Verify the combined head and complete logical inventory
against independent current control before switching physical activation.
Both restore paths verify all and only the required current live body
references and their source commitments. Older raw bodies are unnecessary
for tail reconstruction. Reject a divergent or incomplete tail, incorrect
membership or body, unresolved pending publication, revoked administrative
authority, or independent workspace denial. Decoding and activation call
neither the signer nor the gateway.

The Level 2 gate is the tracked, collected local
`test_installed_message_store_journey`. It builds a clean wheel, imports its
registered package from the installation, exercises the managed SQLite
and local PostgreSQL backends, and uses the real native validator with a
synthetic host and gateway. Record the exact source, wheel digest, Python
and database versions, and collected outcomes. The gate covers canonical
work during a real lexical lock, restore authorization and independent
denial, interrupted and overlapping effects, distinct native assertions
and abstention, audience and support changes, and conflict after replay.
It also verifies exact-head and tail reconstruction with early tombstones,
aliases, stale orders, fresh equal-order conflict after restore, exact
retries, withdrawn claims, and accepted and unknown segment siblings.
Golden vectors and rejection cases cover the retained signed member,
batch, and control variants.

The local gate establishes installed behavior for this approval. CI
integration for production, deployed gateway and host qualification, and
production recovery capacity have separate acceptance.
