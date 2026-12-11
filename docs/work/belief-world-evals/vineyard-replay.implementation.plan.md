# Replay Vineyard through the direct belief extractor

- Work ID: vineyard-replay
- Work type: implementation
- Delivery fidelity: 1, local development evidence
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [World eval design](design.plan.md)
- Related WorkPlans: None
- Canonical inputs: Vineyard English author history and incident graph in the world drafts directory
- Expected outputs: a Vineyard-only runner path and source-stage, graph and branch results

## Objective

Replay the authored English history from empty through the direct
extractor. Fork the question and signed-release branches from the
same learned opening. Report matches, omissions, and wrong output.

## Completion Contract

Prove delivery order, source binding, and branch isolation. Run the
direct class on the Mac with a real enrolled producer. Report model
route, prefix counts and both observed mutations, including when
the actual graph does not meet the expected graph.

## Scope

Only the English Vineyard draft and two one-message branches. Use
the local Stanza fallback for the actual run if Luna credentials
are unavailable. The other worlds, production semantics, prompts,
storage, and Hermes are outside this slice.

## Constraints And Invariants

Keep the author-only dossier and graph out of extraction inputs.
Copy delivery preserves Mo's original source identity. Treat the
question as no-op and the signed note as E-41-only. Preserve
proposal, qualification and admitted-state distinctions.

## Design Baseline

[World eval design](../../design/belief_extractor_world_evals.md)
and [incident reference design](../../design/belief_extractor_incident_graphs.md).
Worktree base `51d6daeb74817d3cb762fec2a2aca74368eb96ab` with the
current uncommitted Vineyard drafts and direct extractor code.

## Production Entrypoint Bindings

The direct world runner creates the existing `make_session` binding
and calls `belief_worlds.replay.replay`, which calls source extraction,
graph resolution, and assessment on `BeliefAwareEntityExtractor`.
The replay consumer, not the provider, applies qualified effects
to the immutable in-memory fixture graph.

## Change Impact And Verification Closure

No product change or migration. Verify exact envelope order and origin
and compare every branch with its actual prefix. The final evidence
uses the local Python class and pinned Stanza assets on the Mac.

## Sources Of Truth

The Vineyard dialogue and independent graph define the review target.
The extractor and replay consumer own actual behavior.

## Current State

The authoring inputs have 25 pre-incident deliveries and a 09:00
question. The authored history includes true evidence and observations
with unresolved causes. The existing narrow qualification rules and
scope policy remain in force.

## Milestones Or Experiments

Wire the Vineyard runner and compare its real replay traces and two
incremental results against the reference cut and effects.

## Evidence Log

- The current shell has no OpenAI API key. The local Stanza image and
  previously enrolled assets are present.
- [Direct Mac class trace](/private/tmp/memorii-vineyard-replay/direct-class.json)
  records 27 calls to `BeliefAwareEntityExtractor.extract`. The first
  25 deliveries produced 107 entity proposals and six relationships,
  all unverified. Real Stanza ran with a simulated failed Luna SDK.
- [Mac replay comparison](/private/tmp/memorii-vineyard-replay/native-replay.json)
  reproduces the direct proposals on all 27 inputs and verifies both
  branches fork the same opening. The learned graph is empty. The
  question is a no-op. The signed release produces no relationship
  proposal and no graph update. The unmet reference comparison exits 1
  after saving results.

## Decision Log

- Reuse the world runner's immutable replay cache for the learned prefix.
- Separate missed capability from an unsupported state mutation.

## Progress Log

- Located the installed direct-class launcher and source references.
- Captured initial replay evidence in Docker. On user steering, ran
  the direct Python class and repeated the graph comparison on the
  Mac using temporary Stanza dependencies.

## Review Log

- The read-only preflight verified branch reuse, forecast zero
  qualification under the existing clause rules and identified the
  untyped author graph comparison boundary. The host run confirmed
  zero retained state and the signed note's missing relationship.
- Real result evidence includes false completion on the near-send
  line, truncation of E-40, and an unverified organization type for
  JC-411 on the clearance-status note.

## Assumptions And Open Questions

Both branch messages are alternatives at the same knowledge cut.
The signed note is an authored alternative, independent of the question.

## Blockers And Limits

No live Luna credential is available in the current process. The
local result measures Stanza fallback and the current graph policy.
The comparison proves absence in the empty learned state and would
require an agreed alignment contract for nonempty draft graph output.

## Next Action

Run complete. Further extraction or qualification changes are a
separate operation after review of the Vineyard findings.

## Outcome And Retrospective

Vineyard alone was run and compared on the Mac. None of the 24 nodes,
27 relationships, 38 facts, or five belief records were retained.
No relations were proposed by either incremental input. Proposal and
graph files are linked in the evidence log.
