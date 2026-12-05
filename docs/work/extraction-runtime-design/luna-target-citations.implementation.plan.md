# Direct Luna target citations on the span baseline

- Work ID: luna-target-citations
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt comparison
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Event completion and evidence](luna-event-evidence.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and boundaries

Use the prior live `event-span-refinement` request as the A/B control and add
only one target-citation instruction. Use `event-integrity-v1/training.labels.jsonl`
for prompt drafting. Seven of eight target citations per language equal their
event mentions. The shared-target case uses a wider contiguous quote. Preserve
earlier requests, all other prompt instructions, demonstrations, source
validation, and the exact scorer and Stanza settings. Do not run the test split
or Hermes.

## Acceptance

- Verify the control has the prior span system and example fingerprints and
  the candidate is identical once its one additional instruction is removed.
- Run the controlled EN/ES validation A/B and replay its saved arms with the
  same offline Stanza passes and no provider calls.
- Provide the live validation and offline replay commands. Live quality is a
  later observation on the frozen validation run.

## Evidence and review

- Training SHA-256 is
  `32bae7f157db115bc748e91099664507ec636ae59161636d441c7c936e40c06e`.
  The control system matches the prior span SHA-256
  `59c9ff6e327334c1b21a2d68d772f9276b2edc24ffc31a0a670a8deb12fea0aa`.
  Controlled SDK requests showed that removing the one new rule yields the
  exact control system. Independent review confirmed the prior prompts, shared
  examples and settings, and replay/scorer boundaries. No actionable finding
  remains in this slice.
- The installed-source suite passed 53 tests with warnings as errors. The
  network-disabled launcher replayed all 16 controlled validation notes per
  arm with zero provider calls. Artifacts are under
  `/private/tmp/memorii-target-citations-controlled.Ui23d5`. Ruff, shell syntax,
  and diff checks passed. No live, test-split, or Hermes run took place.

## Next action

Run the documented live A/B on validation, then replay both arms with the same
Stanza settings as the prior comparison.
