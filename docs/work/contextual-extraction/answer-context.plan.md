# Direct answer context comparison

- Work ID: answer-context
- Work type: implementation
- Delivery fidelity: Level 1, local experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: question-selection.plan.md
- Related WorkPlans: question-extraction.plan.md
- Canonical inputs: user request, saved Luna and Apple generations and 27 scoped message windows
- Expected outputs: direct runner, offline evidence, independent live review command

## Objective

Test whether self-contained answers and explicit qualifications help without discarding the existing Luna questions. Grade both generators and treatments with the same independent model.

## Completion Contract

Replay the original questions, exercise three writing variants on all observations, preserve literal evidence and verify the direct Luna and independent review path with controlled transport. The user runs live calls separately.

## Scope

Evaluation only. No production ingestion, persistence, search changes or Hermes.

## Constraints And Invariants

No selection or label access in writing. Prior records may resolve references. An exact source span is necessary but insufficient for semantic credit.

## Identity And Coordinate Hygiene

The frozen source manifest tracks recent and relevant IDs per observation and isolates alternate endings. The experiment uses 1-based quote occurrences. Each variant starts with the same Luna generation. The original Apple generation is a comparator.

## Change Impact And Verification Closure

The shared direct trial now records its own endpoint model and accepts an optional experiment fingerprint. The original question generation and selection tests run alongside the new tests.

## Production Entrypoint Bindings

None. The entrypoint is evals/source_extraction/run_answer_context.sh.

## Sources Of Truth

Use docs/design/prompt_contracts.md for output handling and the previous question-selection experiment for source windows, checklist and six metrics.

## Current State

The local rehearsal and controlled checks are complete. Independent live grades are outstanding.

## Assumptions And Open Questions

A different model can still misjudge support. The acceptance of an exact quote does not imply an answer is trustworthy.

## Milestones Or Experiments

Freeze generation, rehearse local writing and verify blind scoring and resumption separately.

## Progress Log

2026-12-16. Bound 129 of 130 Luna candidates and 41 of 51 Apple candidates. Rehearsed 80 Apple requests on the Luna questions. Added live instructions for compound limits and unresolved requests after inspecting the rehearsal.

## Evidence Log

2026-12-16. The generation input came from selection-live.m7757pnk/generated.json. The package includes fingerprinted Luna and local Apple replies. Offline context, qualifications and combined changed 33, 28 and 44 original answers. Qualifications added seven pairs with literal quotes and combined added four. The controlled provider checks cover 429 recovery, invalid checklist keys and reuse.

## Decision Log

Use Gemini for independent grading under the existing six dimensions. Measure stricter supported coverage separately. Report improvements to original questions separately from additions.

## Review Log

Direct inspection of messages 7, 10 and 26 found a missing eligibility limit, a resolved timing reference and an unsupported status. This remains experimental evidence.

## Blockers And Limits

No paid calls in this task. No quality claim from offline edits or controlled grades. Production, generalization and certification are outside this pilot.

## Next Action

Run the live command in the package README for the paired comparison.

## Outcome And Retrospective

The saved generation is reusable, and source matching alone still permits unsupported statements.

## Design Baseline

Same ten recent and ten relevant windows and message-local checklist as question-selection.

## Requirement Coverage Ledger

Three variants retain original questions. Five dimensions plus coverage are scored independently in live mode. Replays verify the exact prior request digest.

## Change Map

The answer_context package owns the variants, local rehearsal, assessment, reports and tests. question_extraction/trial.py owns shared request bookkeeping.

## Migration, Rollout, And Rollback

No migrations. Previous runners remain available.

## Verification Commands

Run bash evals/source_extraction/run_answer_context.sh without credentials. Run the answer_context, question_extraction and question_selection test directories with warnings treated as errors in the evaluation environment.
