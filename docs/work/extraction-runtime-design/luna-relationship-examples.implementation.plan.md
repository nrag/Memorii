# Direct Luna bilingual relationship demonstrations

- Work ID: luna-relationship-examples
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt comparison
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-05
- Last updated: 2026-12-05
- Parent: [Target citation replay](stanza-target-citation-replay.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and boundaries

Compare the exact one-call event-span baseline with an examples-only treatment.
Append four new bilingual training pairs covering standing relationships,
shared targets, disambiguation of repeated verbs, and quoted denials. Preserve
the existing demonstrations, system rules, production adapter and binder,
Stanza settings, and exact scorer. Keep validation and test examples and
labels outside prompt construction. Do not run the test split or Hermes.

## Acceptance

- Bind each new example using the existing structured output adapter and source
  binder. Verify the materialized validation and test identities stay fixed and
  their source units remain disjoint from the new training demonstrations.
- Verify the controlled EN/ES requests preserve the exact baseline wire assets
  and differ only by the appended examples. Replay the controlled validation
  output with the shared Stanza scope and punctuation settings.
- Supply a live validation and offline replay command. Record whether any live
  results exist and preserve the untouched final test.

## Evidence and review

- The eight training demonstration graphs passed the existing transport
  decoder and source binder with zero rejections. Their raw asset SHA-256 is
  `c0ddd0b9f3611766dfefcb121a02e3b4ebb9353227509b9f8a7685d39cbb025c`.
  The deterministic materializer checked the new source units against both
  holdouts and reproduced their existing bytes. Independent review checked
  the demonstration semantics and the boundary between training and held-out
  data. The materializer check remains part of exact-candidate verification.
- Controlled requests reproduced the prior event-span system and demonstration
  fingerprints. Only the eight appended training examples differed. The
  installed-source suite passed 70 tests with warnings as errors, and the
  network-disabled shell launcher replayed 16 controlled validation notes per
  arm with zero provider calls. Artifacts are under
  `/private/tmp/memorii-relationship-examples-controlled.GIKe1O`.
  Ruff, shell syntax and diff checks passed.
- On the frozen validation split, `gpt-6-luna` made one attempt per note and
  arm. With the same Stanza scope and punctuation replay, complete graphs rose
  from 4/8 to 5/8 in English and 2/8 to 5/8 in Spanish. All six prior passes
  held. Exact relationship citations rose from 22/36 to 31/36. The replay made
  zero provider calls. The local A/B and replay are under
  `/private/tmp/memorii-relationship-examples-validation/`. The A/B SHA-256 is
  `919baa521807ff7baab17fb071959c228b06ed9a4d256a1b4de33bc51ee27985`.
  The replay SHA-256 is
  `082f15d1d0ce7cd40b846a51952821526b3d5f6dfd46841fbf8cca3c6c021fb6`.
- The `relationship-demonstrations` arm is the next direct comparison control.
  The test split stays reserved for the final selected candidate. No test split
  or Hermes run took place.

## Next action

When the next experiment is authorized, derive it from training examples and
compare against the frozen `relationship-demonstrations` arm on validation.
