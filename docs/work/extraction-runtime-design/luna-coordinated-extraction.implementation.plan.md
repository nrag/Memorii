# Direct Luna coordinated events, types, and citation punctuation

- Work ID: luna-coordinated-extraction
- Work type: implementation
- Delivery fidelity: Level 1, direct eval experiment
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Luna relationship closure](luna-relationship-closure.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and acceptance

Use the exact live `grounded-relationships` prompt and demonstration set as the
control for one one-call variant over a fresh eight-note EN/ES pair set. Improve
per-action event and target grounding and type selection from explicit source
descriptions. Preserve open labels, negated and conditional scope, the response
schema, the source binder, the exact scorer, and the prior Stanza replay default.

As a separate offline experiment, permit conservative trimming of terminal
punctuation after the existing Stanza pass. Use the identical saved live
relationship-closure candidates for before/after proof. Require unchanged
types, endpoints, attribution, polarity, commitment, and other bound evidence.

## Sources and ownership

`docs/design/prompt_contracts.md` and
`docs/design/semantic_ingestion_architecture.md` govern the shared runtime. The
control fingerprints and failure evidence are in
`/private/tmp/memorii-relationship-closure-live/direct-relationship-closure.json`
and `direct-relationship-closure-stanza.json` in the same directory. No
production changes or agent integration runs are in scope.

The coordinator owns the direct A/B, result binding, CLI, and verification.
Independent writers own the graph-first holdout and the optional Stanza trim
in separate files. The live path uses the installed Luna transport with one
attempt per note per arm. The offline path uses verified report hashes and
cached local Stanza models inside a network-disabled container.

## Evidence and review

- The fresh corpus is frozen at
  `c62b4aafe9307293ca882d14f385a3575ae753f55d645c01728f11fda1493002`.
  Each language has eight notes, 29 annotated mentions, 20 directed
  relationships, and eight completed events. Materialization and independent
  span and source-disjointness checks passed.
- Installed-source Docker verification passed 56 tests with warnings as errors.
  Controlled requests reproduced the last live refined system and example
  fingerprints. The 32 requests shared the same schema and examples, and only
  the treatment system message changed. The offline launcher replayed all 16
  controlled proposals in both arms. Evidence is in
  `/private/tmp/memorii-coordinated-extraction-controlled.6vMCBv`.
- On both prior saved live arms, real cached Stanza trimmed the two anchored
  denial quotes without changing types, edge matches, or states. The prior
  refined arm gained two exact citations (21/30 to 23/30) and one exact English
  graph (4/8 to 5/8). Spanish stayed at 4/8 because the permit is still typed as
  a document. The prior original arm stayed at 4/16. Evidence is in
  `/private/tmp/memorii-relationship-closure-live/direct-relationship-closure-stanza-punctuation.json`.
  Both offline executions made zero provider calls.
- Focused review verified control and treatment asset isolation, the previous
  replay default, and preservation of source evidence. Ruff, shell syntax, and
  diff checks passed. The new prompt's live quality remains unmeasured.

## Next action

Run the documented direct A/B from the operator's credentialed shell and replay
the resulting saved proposals with the same Stanza setting for both arms.
