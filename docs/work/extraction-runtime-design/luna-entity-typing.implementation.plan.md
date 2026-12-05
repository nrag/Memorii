# Luna entity typing comparison

- Work ID: luna-entity-typing
- Work type: implementation
- Delivery fidelity: Level 1, direct class experiment
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent WorkPlan: [Luna prompt ordering comparison](luna-prompt-order.implementation.plan.md)
- Related WorkPlans: [Luna and Stanza prototype](luna-stanza-grounding.implementation.plan.md)
- Canonical inputs: original one-call prompts, existing production transport and binder, unchanged graph scorer
- Expected outputs: open entity-typing prompt variant, frozen bilingual corpus, direct comparison report, controlled evidence

## Objective and completion contract

Measure whether explicit source-grounded type specificity helps the one-call
extractor. Keep the existing prompt section order and add one general typing
paragraph. The two arms must use the same examples, output schema, source,
model settings, transport, source validation, and scorer. Record prompt assets,
actual attempts, typed-entity metrics, and exact graph results by language.

Use eight fresh English and eight fresh Spanish notes authored from expected
graphs, with explicit open types and broader or ambiguous controls. The prompt
cannot contain the new corpus, its labels, or fitted examples. Freeze the
corpus before live operator evaluation. Verify request parity with a controlled
provider and provide a command that selects the workflow explicitly.

## Ownership and scope

Work in `codex/bilingual-source-extraction` at `592a0c26` with pre-existing
local extraction changes. One writer owns the runner, prompt variant, and
tests. A separate writer independently authors the corpus. The coordinator
owns the docs and installed entrypoint verification. Preserve the previous
A/B modes, scorer, production prompt assets, and memory behavior. The new
identifiers are eval workflow and fixture names. Production integration and
persisted memory are outside the experiment. Hermes is deferred.

## Verification and results

- The corpus resolved to 16 notes, 32 typed mentions, and 14 relationships.
  `entity-typing-v1/materialize.py --check` verifies exact spans and protects
  source/sentence freshness against prior corpora and demonstrations. The
  frozen labels hash to
  `fbd792ab4438d33edffff05d0e0edd78a631e92d0f74ce3644ea4064127de3cd`.
- The source-tree suite passed 57 tests with warnings treated as errors.
  Ruff, shell syntax, and diff checks passed. The five graph-scoring functions
  retained their combined AST digest `6b96f334...`. The local shell probe set
  a stale `MEMORII_EXTRACTION_WORKFLOW=compare` and confirmed that the final
  positional argument selected `compare-entity-typing` and the new corpus.
- The installed-package rehearsal in network-disabled Docker ran the 16
  paired notes via the normal direct Python entrypoint. The SDK saw 32
  controlled dispatches with identical requests except for the added system
  paragraph. Both arms matched all gold graphs, including all 32 typed
  mentions and 14 directed citations, using fixture-derived controlled
  responses. This verifies the data and runner. Provider quality is unmeasured.
- Offline report
  `/private/tmp/memorii-luna-entity-typing.vcKjSs/direct-entity-typing.json`
  hashes to `826a9fe0c0919559b16c7b95ea72ce71648ed56d4fcfcb1e960162411e44499c`.
  Implementation fingerprint prefixes are `5d6d61ad` (variant), `9cc452ed`
  (direct runner), and `df70c5e9` (shell wrapper).
- Independent focused review found no actionable P1 or P2 issue.
  `remaining_validated_p1_p2: []`. The exploratory report records that the
  original arm runs before the variant. It distinguishes exact spans that
  were mistyped from spans that were missing.

## Follow-up prompt replacement

The first live comparison under `/private/tmp/memorii-entity-typing-live/`
tied at 6/32 typed mentions and 2/16 exact graphs. The candidate widened two
Spanish mention spans. A follow-up keeps the same control and corpus, then
replaces the conflicting type preference and mention-quote rules in place.
The candidate derives the type from source descriptions and quotes the exact
identifying span. Relationship and state label guidance retain their previous
meaning. No new demonstrations, schema fields, or scorer changes enter the
comparison. The persona follow-up prompt has SHA-256
`1bcf738f1fc20cf7518f7bdf6cdd90c97acc763c64fa33ea24f380b3b8450bb2`.

All 57 focused tests, Ruff, and diff checks passed. The installed-package
rehearsal in `/private/tmp/memorii-luna-source-first-typing.m12Z4J/` verified
request parity and the direct scorer across all 16 pairs with controlled SDK
responses. The follow-up live report uses a separate results directory so
the first live comparison remains available.

## Next action

Run the follow-up comparison from the operator's credentialed shell and
check whether per-language exact typed matches increase without new boundary
errors. Use `/private/tmp/memorii-entity-typing-source-first-live/`.
