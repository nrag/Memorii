# Question-guided entity precision

- Work ID: question-extraction
- Work type: implementation
- Delivery fidelity: Level 1, isolated research
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: None
- Related WorkPlans: implicit-objects.plan.md, occurrence-population.plan.md
- Canonical inputs: requested reverse-question trial, reviewed Vineyard messages and labels
- Expected outputs: direct class, local comparison, optional Luna runner and checks

## Objective

Measure whether questions answered by a new message improve exact typed entity precision beyond history alone. Track recall, absolute matches, false positives and abstentions. Treat greater than 99% as an observed target only.

## Completion Contract

Reproduce the historical score where available. Compare all 27 messages locally. Exercise live transport with a controlled provider, preserve the scorer and expose failures and retries. Negative results count as completed experiments.

## Scope

An opt-in trial. No production changes, storage, Hermes, graph mutation, held-out worlds, relationship scoring or paid execution.

## Constraints And Invariants

Source text and reviewed labels stay fixed. Earlier messages only disambiguate. Literal occurrences must bind in the current source. Validation of a quote does not establish that the question is answered correctly.

## Identity And Coordinate Hygiene

The model sees branch-local ordinals, observed metadata and raw text. Both endings use ordinal 26 with independent windows over the first 25 messages. Expected IDs, types and verdicts enter only at evaluation. No domain rules or fixed type vocabulary.

## Change Impact And Verification Closure

Local additions on c0d837c4. SHA-256 over sorted path checksums of the nine evaluation files is b1c41976b7c52e6b850b6d12ba847621061d7854524012e69facadda253602db. The 144 pre-existing changed files remain intact.

## Production Entrypoint Bindings

None. The direct class uses detached production occurrence and catalogue binding, plus the existing strict evaluator.

## Sources Of Truth

Repository instructions, Memorii specification, prompt contracts, contextual extraction design, existing diagnostic archive scorer and frozen review.

## Current State

The local comparison finished. The question-guided variant missed the target. Live Luna is available separately.

## Assumptions And Open Questions

Single-world exploration cannot certify precision. Generalization, model dependence, operational latency and index cost remain open.

## Milestones Or Experiments

Compare current only, history and history with questions using a shared extraction prompt. Filter the last output by answer containment and agreement without further calls. Measure the ceiling imposed by literal answer coverage.

## Progress Log

Replayed A+C. Ran the first Mac reader. Revised the input presentation after observing whole-message quotes. Retested all messages with the target last and one unrelated astronomy example. Added recovery for incomplete structured local replies.

## Evidence Log

- Seven tests, Pyright, Ruff and shell syntax passed. Controlled HTTP exercised malformed output, 429, exact request reuse and partial-score suppression.
- The historical archive matched 126/312 predictions against 184 reviewed entities.
- First local report /private/tmp/memorii-vineyard-replay/questions-apple.ex8IHyFm/comparison.json had 34/132 usable excerpts and zero typed matches. One failed startup preceded the successful run.
- Revised report /private/tmp/memorii-vineyard-replay/questions-apple.Tx8NHDNV/comparison.json has SHA-256 8b1d6e3bfd2665bec3e180d6bb84f1b0f950585a6fc98a319164b111cc80512b. The 109 attempts include two invalid local completions at observation 22. A shorter retry recovered that history response. Replaying all 107 distinct successful requests added zero attempts.
- Revised results were 10/67 correct for current, 5/31 for history, 1/33 guided, 1/12 quoted and 0/0 with undefined precision for agreement. The 44/49 literal excerpts covered 92/184 expected spans. Only three covered spans were extracted exactly and one was typed correctly.

## Decision Log

Use prefix-local character TF-IDF cosine similarity with priority for replies and forwards. Keep the most recent ten plus up to ten disjoint older matches. No promotion of any variant based on these results.

## Review Log

Inspected message-level outputs, branch separation, empty output, partial responses, resume and evaluator isolation. The first protocol and revised presentation remain separate. No release or production review performed.

## Blockers And Limits

The local trial depends on the same checkout's existing pilot helpers and shared environment. Provider quality, release evidence and production readiness are outside Level 1.

## Next Action

Run the optional Luna comparison from the extraction checkout using the command in the evaluation README.

## Outcome And Retrospective

Questions improved neither typed precision nor recall over the paired local history control. Even a literal answer can reproduce the incoming question or a complete paragraph.

## Design Baseline

Direct experiment requested before implementing retrieval-first memory. Canonical architecture and business schema unchanged.

## Requirement Coverage Ledger

Context selection and question binding have focused tests. Controlled and local runs verify the direct class and strict counts. Recovery tests preserve successful calls and no generation occurs in default offline mode.

## Change Map

The runner is evals/source_extraction/run_question_extraction.sh. The adjacent question_extraction package owns prompts, selection, reader transport, reports, tests and instructions.

## Migration, Rollout, And Rollback

No persisted changes. The runner is opt-in. No deployment is involved.

## Verification Commands

From the extraction checkout with the shared environment, run bash evals/source_extraction/run_question_extraction.sh and PYTHONPATH=memorii:evals/source_extraction python3 -m pytest -W error -q evals/source_extraction/question_extraction. Use --apple for a new on-device run.
