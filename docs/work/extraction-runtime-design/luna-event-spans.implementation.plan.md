# Direct Luna event mention boundaries

- Work ID: luna-event-spans
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt comparison
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Event integrity and frozen eval splits](luna-event-integrity.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and boundaries

Keep the `coordinated-events-and-types` request as control. Preserve the
prior `event-state-and-evidence` candidate, and add one variant with its
exact denial and duplicate completion rules plus refined event mention
boundaries. Use the previous definition of the frozen bilingual validation
split and the same source binder, scorer, and Stanza passes. No test split,
production, or Hermes execution is part of this change.

Prompt drafting uses only `event-integrity-v1/training.labels.jsonl` at SHA-256
`32bae7f157db115bc748e91099664507ec636ae59161636d441c7c936e40c06e`.
The training annotations distinguish an action with an adjacent object from
the first action in a shared-target coordination, whose verb-only mention has
a wider supporting relationship quote. They also separate adjacent clauses
with different modality. Keep the original eight demonstration pairs. Add no
source-note examples to the candidate.

## Acceptance

- Compare the previous live system and demonstration fingerprints against
  the controlled control requests. Retain the prior candidate fingerprint and
  its exact denial and completion instructions in the new variant.
- Bind the live launcher and offline replay to validation, record per-arm
  artifacts, and run the existing scorer and Stanza passes without altering
  either. Record the operator commands and report any missing live evidence.

## Evidence and review

- Controlled validation reproduced the exact prior baseline system and
  demonstration fingerprints. The previous event-integrity treatment also
  matched its live system fingerprint. The new arm retained the same
  demonstration messages and unchanged denial and completion instructions.
- Independent review found no actionable issue in the prompt, split routing,
  report separation, or shared Stanza and scorer. The reviewer examined no
  validation or test source notes.
- The installed-source suite passed 51 tests with warnings as errors. In
  network-disabled Docker, the launcher replayed 16 controlled validation
  notes per arm with the prior Stanza settings and zero provider calls.
  Artifacts are under `/private/tmp/memorii-event-spans-controlled.Xr1DYS`.
  Ruff, shell syntax, and diff checks passed. No live model call, test-split
  execution, or Hermes run took place.

## Next action

Run the documented live A/B on validation, then replay its saved arms with the
unchanged Stanza passes.
