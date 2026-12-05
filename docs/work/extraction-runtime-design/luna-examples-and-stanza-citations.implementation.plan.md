# Luna demonstration comparison and Stanza citation replay

- Work ID: luna-examples-and-stanza-citations
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiments
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent WorkPlan: [Luna entity typing comparison](luna-entity-typing.implementation.plan.md)
- Related WorkPlans: [Luna and Stanza source grounding](luna-stanza-grounding.implementation.plan.md)
- Canonical inputs: source-first typing prompt, frozen example baseline, existing source binder and exact scorer, saved live Luna proposals, cached English and Spanish Stanza packs
- Expected outputs: isolated Luna few-shot comparison, fresh bilingual corpus, offline Stanza comparison over the saved proposals

## Objective and completion contract

The paired Luna experiment gives both arms the same source-first system
prompt, strict schema, source text, model settings, and scorer. The candidate
replaces a balanced subset of examples. The cases demonstrate evidence for
open entity types and language-native mention boundaries. Independently
authored English and Spanish notes are fixed before the operator runs a live
comparison. Verify the exact provider requests and example spans offline.

The Stanza experiment replays both arms of the latest live typing comparison.
When a source-exact, accepted quote begins with a removable definite article,
the normalization may remove that token and preserve all grounded arguments,
predicate anchor, attribution, qualifiers, and scope. Require a unique quote
and the existing source binder. The normalizer cannot read gold spans. Score
exact and covering citations separately and preserve a trace of each repair.
Run the experiment with real cached models in network-disabled Docker.

## Scope and ownership

Work in `codex/bilingual-source-extraction` at `592a0c26` with pre-existing
local work. Separate writers own the Luna runner and examples, the bilingual
holdout, and the Stanza experiment. The coordinator owns verification and
documentation, including the operator command. The exact scorer and prior
experiment reports remain baselines. The scope covers direct candidates and
evaluation only. Language detection changes, relation prompt tuning, mixed
language routing, Hermes, and production changes are outside this comparison.

## Verification and results

- Eight fresh English and eight fresh Spanish notes are frozen under SHA-256
  `2de932960031c9c0f3d6adfa6456af80135ec49a264b3782ab4a82b2a02fc6c1`.
  The corpus materializer verifies the disjoint sources and sentences and
  checks exact gold spans. Its gold graphs contain 34 typed mentions, 18
  directed citations, and two event states.
- The installed direct runner sent 32 controlled requests to the SDK seam.
  The paired requests differed only in four demonstrations, two per language.
  The shared persona system hash is `1bcf738f...`. Demonstration digests are
  `9b2268f8...` and `15aa3adc...`. The fixture-derived responses matched all
  gold graphs through the production binder and existing scorer. This check
  establishes mechanics; live model quality remains unmeasured.
- Real English and Spanish Stanza replay in network-disabled Docker recovered
  exact citations on both saved Luna arms. The original moved from 2/14 to
  4/14. The source-first variant moved from 2/14 to 6/14, from 1/7 to 3/7 in
  each language. Covering citations, typed spans, directed relationships, and
  complete graphs remained identical in each replay. Both made zero provider
  attempts. Each arm has eight audited quote trims, including trims on cases
  whose independent relationship discrepancies still block exact matches.
- Offline artifacts are under `/private/tmp/memorii-few-shot-citation.WObQZj/`.
  `final-citation-replay-original.json` hashes to `968965c2...` and
  `final-citation-replay-candidate.json` to `05467232...`.
  `direct-few-shot.json` is a controlled artifact at `41aae4f9...`.
- The source-tree suite passed 64 tests with warnings as errors. Ruff, shell
  syntax, identity hygiene, and diff checks passed. Independent focused review
  found no actionable P1 or P2 issue. `remaining_validated_p1_p2: []`.

## Next action

Run the few-shot A/B on the frozen bilingual holdout from the operator's
credentialed shell and inspect typing, span, and complete-graph outcomes.
