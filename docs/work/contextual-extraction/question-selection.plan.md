# Independent question generation and selection

- Work ID: question-selection
- Work type: implementation
- Delivery fidelity: Level 1, local experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: question-extraction.plan.md
- Related WorkPlans: None
- Canonical inputs: user request for six dimensions, the existing synthetic observations and direct prompt trial
- Expected outputs: uncapped direct classes, separate generation, selection and evaluation files, Apple pilot and Luna command

## Objective

Measure the quality of generated questions and the effect of selecting from exactly those questions before any entity extraction.

## Completion Contract

Cover 25 shared records and two independent endings with a real on-device run. Check all six dimensions and preserve empty outcomes. Verify an uncapped pool and a resumable direct Luna comparison with controlled responses. Live Luna execution belongs to the operator.

## Scope

Evaluation only. No other worlds, Hermes, storage, database indexing, paid requests, production extraction or entity scoring changes.

## Constraints And Invariants

Keep the original text, current-only literal occurrence checks, isolated prefixes and existing metadata. No label or checklist access during generation and selection. Frozen pairs are never edited. Reuse a single blind assessment of each pair for all stages.

## Identity And Coordinate Hygiene

Questions have local ordinal keys assigned before filtering. Separate branches share ordinal 26 but use separate observations and only the first 25 as history. Checklist keys and source excerpts are evaluator-only. Reference IDs cannot bind outside their source.

## Change Impact And Verification Closure

The shared question trial no longer caps generation by count in the prompt, schema, local decoder or retry. Existing archives remain unchanged. The new experiment is opt-in. New prompts require a fresh checkpoint. Code and fixtures based on c0d837c4 have combined path checksum aa6576bf52b75c8f6d9a56fd7e49c7a1553dd8a4d7e42fd897a701141d113d12 for both question packages and the selection launcher. All 149 unrelated dirty files matched starting hashes.

## Production Entrypoint Bindings

None. Direct Python classes call the experimental provider adapter or independent Mac sessions. No product writes.

## Sources Of Truth

Repository instructions, prompt contracts, contextual extraction design, parent trial and fixture transcript hashes.

## Current State

Offline run and replay complete. Selection improved per-question grades but lost 14 covered items. No live model claim.

## Assumptions And Open Questions

The 120-item checklist and Codex grades are provisional. Each item is grounded by a current-message quote. Selection effects depend on how material details are grouped. The five individual dimensions use 0 to 5. Coverage counts distinct items with answerability at least 4 and separately reports strict literal support.

## Milestones Or Experiments

Generate once per message. Verify literal answers. Select once per eligible set. Grade all original questions without revealing choices. Compare each stage using fixed grades.

## Progress Log

Removed the count cap and ran two independent Apple stages. Wrote the provisional grades without inspecting the keep decisions. Bound the review to the stored Apple questions, checked quotation losses, added controlled transport recovery and reran from the installed checkout.

## Evidence Log

The Apple trial made 27 generation and 26 selection calls. One message had no eligible pairs. It produced 51 pairs, of which 41 bound and 23 were retained. Coverage by meaning was 51/120, strict coverage was 44/120, selected coverage was 30/120. Saved replay /private/tmp/memorii-vineyard-replay/selection-replay.wt3dpvsv/comparison.json has SHA-256 d067f984d9dddb8a2fc506812fc86a1a1c7e8950369c169ac687034acb7fcc37. Both packages passed ten tests, Pyright and Ruff. Shell syntax and both Swift readers passed.

## Decision Log

Treat reference coverage as a set measure and preserve the original denominator. Grade all pairs, including rejected questions, once. Split long grading requests without truncation. Model token budgets still apply.

## Review Log

Inspected the source-bound audit, representative decisions and lost details. Controlled tests verified 11 candidates on a single message, empty output, exact-stage reuse, no checklist leakage, out-of-range coverage rejection, interruption and recovery. No production promotion.

## Blockers And Limits

No blocker to local use. The same Luna model will assess the original questions in separate blind calls. This is neither external calibration nor proof of production precision. Broader validation and production rollout are deferred.

## Next Action

Run bash evals/source_extraction/run_question_selection.sh --live for the independent Luna comparison.

## Outcome And Retrospective

Every retained Apple pair earned answerability of four or five in the provisional review. Seven answerable grounded pairs were dropped. The missing details include the release cutoff and unsigned status. More coverage is necessary before using this as an index.

## Design Baseline

Independent stages on the earlier ten-recent plus ten-relevant message windows.

## Requirement Coverage Ledger

The selector votes on every eligible candidate. All five scores and distinct coverage are in the aggregate table. Per-message reports link outcomes to the original source, questions and checklist.

## Change Map

The launcher is evals/source_extraction/run_question_selection.sh. The question_selection package owns the stage logic, review, local fixture, reports and tests. The question_extraction package retains shared generation and transport.

## Migration, Rollout, And Rollback

No persistent migration. Use a new experiment directory. Existing historical snapshots stay readable as files.

## Verification Commands

Run bash evals/source_extraction/run_question_selection.sh for the credential-free replay. Run PYTHONPATH=memorii:evals/source_extraction python3 -m pytest -q -W error evals/source_extraction/question_selection evals/source_extraction/question_extraction in the evaluation environment.
