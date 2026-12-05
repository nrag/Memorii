# Governed Luna recovery with Stanza

The user's later direction to use Stanza after three failed Luna calls
supersedes the earlier retryable-only distinction below for confirmed provider
HTTP errors. Completed 4xx and 5xx responses count toward the three real
dispatches; an unattempted request, local authorization denial, indeterminate
completion, and rejected model output remain distinct. See
`extraction-recovery-fixes.implementation.plan.md` for current evidence.

- Work ID: governed-luna-stanza-recovery
- Work type: design
- Delivery fidelity: Level 2 for an opt-in installed integration and real failure handling
- Status: complete
- Coordinator: Codex
- Created: 2026-12-03
- Last updated: 2026-12-03
- Parent WorkPlan: None
- Related WorkPlans: [Parser-backed extraction](parser-backed-extraction.plan.md), [offline Stanza comparison](stanza-source-fallback.investigation-001.plan.md)
- Canonical inputs: [Governed semantic ingestion](../../design/semantic_ingestion_architecture.md), the owner decision to save independently validated facts after three failed Luna calls, and bilingual branch base `592a0c26`.
- Expected outputs: A reviewed production authority delta and a linked implementation plan with installed-boundary proof.

## Objective

An installation explicitly authorized for this extraction capability tries Luna for an admitted source. Three confirmed retryable provider failures permit local Stanza recovery. Any independently verified facts use the same authorized catalog, normalization, reconciliation, compiler, and atomic writer as the primary path. Other candidates remain evidence or unresolved.

## Completion contract

The installed entrypoint must demonstrate three authorized SDK dispatches, an independently corroborated project assertion from real pinned Stanza assets, and one durable readback with local provenance. A successful Luna result or abstention must finish without running the recovery producer. Denied or lost authority, malformed proposals, capability mismatch, and indeterminate dispatch completion must fail closed. An unresolved dispatch can close the source without a fact but cannot be relabeled as a retryable failure. Replay and concurrent workers must share one dispatch budget and one writer fence.

## Scope

The first installed route covers a single-segment, self-contained English direct project ownership or absolute deadline assertion under the already admitted project-assertion catalog. Luna retains its current catalog semantics. A Stanza-only allowlist cannot authorize corrections, replacements, mixed assertions, or unclassified text. Broader graphs, Spanish production activation, native structured submissions, and release signing have their own qualification.

## Constraints and invariants

The semantic ingestion architecture currently permits one certified producer per attempt and mandates evidence-only behavior when that producer is unavailable. The owner has selected a targeted recovery exception for a new, explicitly authorized capability. Existing profiles retain their current semantics until that capability is implemented and qualified. An existing remote request or certificate cannot serve as the authority for local fact production.

The deployment identity binds the Luna model release, exact backup asset manifest, independent verifier, allowed predicates, and recovery policy. The installed selector must be an explicit successor to the installation-bound project-assertion authorization, with both producer identities included in the authorized profile digest. An already-activated project-assertion installation or an environment setting alone cannot select it. The source identity, captured catalog, writer fence, and applicable permission checks remain exact across both branches. A transport failure must never count as source evidence. A schema or semantic rejection, voluntary abstention, credential/configuration error, and egress denial are terminal for this policy. Loss of authorization during execution stops the route, including recovery.

## Authority and operation identity

The installed entrypoint is `build_provider_memory_service_from_env` via the authenticated host capability. The V3 recovery index binds source digest, preparation, operation fence, release evidence, and handoff request. The new durable wire journal is separate from the existing two logical proposal-run attempts and mutually excludes that legacy loop for a delivery. Its states are reserved, retryable failure, accepted, abstained, and rejected. There is at most one reservation at a time. Only a confirmed retryable result permits another reservation. Reserve before calling the SDK, recheck egress before each request, and finalize with the matching request and attempt ordinal. SDK retries are disabled. A request whose result is indeterminate leaves its reservation unresolved and cannot authorize local recovery or be resent after takeover.

Recovery uses its own package-bound producer and a typed artifact that identifies the Stanza manifest and the failed dispatch closure. The deterministic source-graph checker independently requires one affirmative assertion covering the whole admitted source. Agreement requires the same catalog predicate, endpoint kinds, ordered source spans, assertion interval, and exact ISO date for deadlines. The installed V3 lanes named Stanza and spaCy currently generate whole-segment placeholder tokens, and the interpreter creates empty stable assignments. Those outputs cannot substantiate fallback validation. The local artifact needs a separate proposal origin carried through normalization, publication, and replay. It cannot use the sealed remote-response encoding.

## Verification matrix

| Scenario | Required observation |
|---|---|
| Luna succeeds on call 1, 2, or 3 | Exact dispatch count and primary provenance, zero Stanza calls |
| Three retryable failures | Exactly one authorized local recovery with manifest and dispatch proof |
| Valid abstention, rejected schema, authorization or configuration denial | No local fact mutation, existing evidence remains |
| Stale lease, lost authorization, foreign receipt or manifest | No new dispatch or graph delta |
| Crash after reservation, provider result, local candidate, or commit | No extra Luna calls, fabricated failures, or duplicate graph writes |
| Unsupported predicate, ambiguous attachment, negation, quote, or stale source quote | No fallback graph fact |
| Legacy recovery record, typed native route, unsupported catalog or language | Existing behavior and wire compatibility |
| Valid local owner or ISO deadline | Exact endpoint/citation proof, normal scoped write, and scoped readback |

## Evidence and review

- The frozen 50-note Stanza trial reached 56 of 76 directed edges and 48 exact citations. It was candidate generation, with no governed write proof.
- The remote project-assertion adapter already exposes SDK dispatch accounting for an observed run. The active recovery index currently hard-caps two logical provider-run attempts. Its evidence producer runs only after receiving a sealed proposal.
- The installed materializer pins authority and catalog before the provider call; the legacy extractor factory has no installed governed caller.
- The targeted design review identified the missing dispatch state machine, the independent checker, the installed profile selector and local provenance, and the need to reject incomplete source coverage. The linked implementation records the selector, validation, sealed journal, and installed readback evidence.

## Outcome

The reviewed contract has an explicit opt-in, a source-bound Luna recipient,
and a writer-owned recovery receipt that keeps the existing V3 payload schema.
See the [implementation plan](governed-luna-stanza-recovery.implementation.plan.md)
for exact-candidate evidence and the scope of local verification.
