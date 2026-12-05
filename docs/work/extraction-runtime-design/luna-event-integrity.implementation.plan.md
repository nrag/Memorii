# Direct Luna event integrity and eval splits

- Work ID: luna-event-integrity
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt eval
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Coordinated extraction](luna-coordinated-extraction.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and evidence boundary

The control is the prior live `coordinated-events-and-types` request. Add one
one-call prompt variant that represents each evidenced completion once, grounds
shared-target event mentions without stitching source fragments, and retains
explicit denials when coordinated with other actions. Preserve the old prompts,
demonstrations, response schema, source binder, exact graph scorer, and Stanza
citation passes. No production or agent integration changes are in scope.

Freeze three grouped EN/ES splits. Training is the previously exposed
coordinated corpus. Only it informs the new prompt. An independent writer
authors fresh validation and final test without disclosing individual examples
to the prompt writer. Validation compares frozen variants. Test is reserved for
a confirmation run after selection. Inference sees a source note and the frozen
prompt assets. Gold annotations remain with the scorer. Use the prior run only
as development evidence under this policy.

Sources are `docs/design/prompt_contracts.md`,
`docs/design/semantic_ingestion_architecture.md`, and the coordinated live and
offline reports in `/private/tmp/memorii-coordinated-extraction-live`.

## Acceptance

- Verify each split's frozen identity, balanced languages, disjoint scenario
  assignments, and exact labeled evidence spans.
- Reproduce the previous candidate's provider request as the baseline. Check
  that only the treatment system instructions change and the scorer receives
  the same typed proposals through the same source-binding contract.
- Verify the direct runner's split identity and both arm hashes. Run the
  unchanged Stanza replay offline on controlled validation results and leave
  the fresh test unused for live scoring.
- Document the validation command, then the final-test usage with frozen
  selection and no further tuning on validation or test notes.

## Evidence and review

- The independent corpus writer froze 48 notes, 16 per split and eight per
  language in each split. Training is a deterministic reclassification of the
  prior exposed corpus. The validation and test pair sets share no scenario
  group or source sentence with training or each other. The materializer and
  an independent span audit passed without exposing individual holdout cases
  to the prompt writer.
- Independent and controlled request checks matched the prior live candidate
  system and demonstration fingerprints. Only the treatment system changed.
  The comparison also reports exact-span repeated completions separately from
  the graph scorer, and the replay validates split labels against pinned
  digests. Targeted tests cover duplicate and distinct records, previously
  viewed corpora, and mislabeled replay data. Independent delta review closed
  both findings with no open validated defect.
- Offline Docker on the installed code passed 59 focused tests. The operator
  replay command read 16 controlled validation notes per arm, used the same
  Stanza passes as the prior experiment, and made zero provider calls.
  Artifacts are under `/private/tmp/memorii-event-integrity-final.6jcfxj`.
  Ruff, shell syntax, and diff checks passed. No paid live run or Hermes run
  took place, and the final test has not been scored.

## Next action

Run the recorded direct A/B and unchanged Stanza replay on validation. Use the
frozen test only after selecting the prompt.
