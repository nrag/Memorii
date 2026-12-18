# Direct comparison of automatic evidence searches

- Work ID: iterative-search
- Work type: implementation
- Delivery fidelity: Level 1, local retrieval experiment on one synthetic business
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: None
- Related WorkPlans: projection-search.plan.md, postgres-search.plan.md
- Canonical inputs: projected.ydqza2cg, message_search/questions.json and pinned histories
- Expected outputs: direct runner, stage receipts, paired retrieval grades and Luna command

## Objective

Measure whether decomposing a question and doing another search with facts from
the first results recovers a complete evidence set more often within six originals.

## Completion Contract

Run the saved Postgres control, one focused search and up to two searches on all
30 questions with identical Qwen3 and scorer. Report the iterative text reference
separately. Verify the direct live path with controlled transport and leave paid
Luna requests to the user.

## Scope

Local prototype. No agent, answer generation, storage integration, production
changes, certification, independent business trial or release claims.

## Constraints And Invariants

Use each question's own ending. All inputs to the planner are question text,
previous search strings and the visible original texts and local IDs. Suppress
repeats and require an exact anchor. Serve original sources only. Load proof sets
after sealing ranks. Never omit abstentions from the denominator.

## Identity And Coordinate Hygiene

Base c0d837c4 on codex/extraction-recovery plus pre-existing uncommitted pilots.
The saved control at /private/tmp/memorii-vineyard-replay/projected.ydqza2cg has
seal 9bcbc339c0d8f132e9ffbd3d304df2dfcb96b1bca4451af8b1a62f8a872c8d02. Verify
source and projection hashes, all questions and branches, pair score signatures,
model revisions and the Qwen ordering. Each ending has its own local message 26.

## Change Impact And Verification Closure

Added evals/source_extraction/iterative_search and run_iterative_search.sh.
Kept the earlier search, model and grading files unchanged. Reused the original
combined hint index, BM25, ColBERTv2, pointwise relevance scoring, expansion and
conditional retries on every follow-up.

## Production Entrypoint Bindings

None. Use bash evals/source_extraction/run_iterative_search.sh --live for the
direct Luna pilot. See iterative_search/README.md for input and resume details.

## Sources Of Truth

docs/design/memorii_spec.md, docs/design/retrieval_first_memory.md,
docs/design/semantic_temporal_retrieval.md, docs/design/prompt_contracts.md,
message_search/assessment.py, projection_search/postgres.py and pg_search/grade.py.

## Current State

Local comparison and controlled transport tests complete. Live planning remains
unmeasured. The user will run it separately.

## Assumptions And Open Questions

The fixed budget tests the combined effect of query planning and rank interleaving.
A literal anchor does not guarantee a relevant search. A source outside the
previous six can be irrelevant. The full-text reference has a different ranking
policy from the paired Postgres arms.

## Milestones Or Experiments

1. Verify baseline identity and collect a decomposition and one search proposal
   per question. Reject unsupported, repeated and invalid searches.
2. If new messages are found, replan against the union of visible results, with
   at most one additional search. Interleave by rank and deduplicate.
3. Seal, assess all arms, compare every question and replay from saved receipts.

## Progress Log

- 2026-12-16. Bound shorter shared phrases within literal source quotes. All
  accepted queries require a complete token match. Cached Qwen3 batches in the
  writable run output before mounting the scores read-only for Postgres.
- 2026-12-16. The first local planner startup was interrupted before generation.
  Resumed locally and retained the pending receipt. Controlled transport tests
  verified both endings, six-slot selection, rejection, resume and drift detection.

## Evidence Log

- Local Apple planning and Docker search in /private/tmp/memorii-vineyard-replay/iterative-apple.imlFcrFr.
  The final checkout replayed those exact replies and validated scores in
  /private/tmp/memorii-vineyard-replay/iterative-replay.jBFPTWsG. Its seal is
  30aa2db14e717d7e26a31380d582d893a49334cdddd1fcd17ab247ee0ba74a26.
  The reporting code changed between collection and replay. The planner replies
  and reader packets were byte identical, and all scores and case results agreed.
- 48 accepted plans and one pending local startup. First round ran 20 searches,
  18 added top-six sources. Second round ran seven, five added sources. Local
  Qwen3 scored 520 plus 182 pairs in 871.625 seconds. No paid calls.
- 49 tests passed across iterative_search, projection_search, pg_search,
  message_search, selective_temporal and entity_precision. The new package passed
  Ruff, formatting and Pyright. Both shell scripts passed bash syntax checks.
  All 245 pre-existing modified and untracked inputs retained their hashes.

| Policy | Complete at 3 | At 6 | At 12 | Mean precision at 6 | Mean recall at 6 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Iterative full-text reference | 18 | 26 | 28 | 25.00% | 93.89% |
| Postgres control | 20 | 23 | 28 | 23.33% | 88.89% |
| One follow-up | 20 | 24 | 28 | 23.89% | 90.56% |
| Up to two follow-ups | 20 | 24 | 28 | 23.89% | 90.56% |

## Decision Log

Keep the same rank interleaving and anchor rules for Luna. Compare the extra
round against the shared first round. Preserve rejected proposals for diagnosis.

## Review Log

Verified all 30 original and reference rankings against the saved control.
The handoff gained source 16 at rank three from rank twelve. No previously
complete question was lost. Billing already had terms and the walkaround but
missed ownership. The first follow-up chased the oily patch and the second
used a paraphrased anchor. The strict binding check rejected it.

## Blockers And Limits

No blocker to this pilot. The original experiment and model cache are local.
Luna effectiveness, answer correctness and transfer remain unmeasured.

## Next Action

None for offline implementation. The live comparison is user-operated.

## Outcome And Retrospective

One additional complete set at six. A second round changed three ordered lists
at six without improving recall on any question. The separate full-text reference
remained ahead on stage/desk and cause.
