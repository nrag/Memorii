# Paired retrieval with contextual questions and high-confidence entities

- Work ID: projection-search
- Work type: implementation
- Delivery fidelity: Level 1, exploratory local pilot
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Related WorkPlans: entity-precision.plan.md, message-search.plan.md, postgres-search.plan.md
- Canonical inputs: saved A+B answers, frozen confidence decisions, pinned Postgres control
- Expected outputs: paired retrieval results, raw-only reader packets and per-question traces

## Objective

Check if adding typed mention hints to the generated Q&A index recovers more of the necessary original messages.

## Completion Contract

Run the four paired inputs on the 30 original open questions and 42 time probes. Reproduce the old controls and report changes at the same budgets. Keep the original graders.

## Scope

Local retrieval only. No calls to providers, answer grading, agent integration, persistent storage or design change.

## Constraints And Invariants

Only source-bound outputs enter optional retrieval channels. Omit corrected labels and manually resolved names. No answer keys, expected sources or extra context in search requests. Keep the full prefix and alternative endings isolated. Seal all rankings before scoring. Only original messages may become reader evidence.

## Identity And Coordinate Hygiene

Base c0d837c4 on codex/extraction-recovery plus pre-existing local prototypes. Positions 26 and 27 represent separate histories, each ending at local source 26. Input digests live in projection_search/prepare.py and selective_temporal/saved.py. Check all 730 cached Qwen inputs and verify the same model revisions, unmodified source histories and prior raw rankings.

## Change Impact And Verification Closure

Added projection_search and run_projection_search.sh. Shared the normal Postgres ranking stages after lexical and semantic retrieval, typed the feedback rows and checked metadata. The pre-existing raw rankings reproduced exactly on every stage. Tests cover eligibility, candidate confinement, empty channels and previous raw and Q&A rankings. Replay verified identical reports and packets.

## Production Entrypoint Bindings

None. Run bash evals/source_extraction/run_projection_search.sh from the extraction checkout. See projection_search/README.md for prerequisites and replay.

## Sources Of Truth

docs/design/memorii_spec.md, docs/design/contextual_extraction.md, message_search/assessment.py, selective_temporal/assessment.py, pg_search/grade.py and the frozen outputs.

## Current State

Executed using 27 observations, 130 A+B pairs and 136 typed mentions at joint confidence 72 or greater. Deduplication left 130 per-message entity search entries.

## Assumptions And Open Questions

Each extra channel has the previous normalized 0.4 weight. Adding a second channel also increases the possible boost. The question set and confidence cutoff come from repeated development on the same business. Transfer, answer quality and automatic pronoun resolution remain untested.

## Milestones Or Experiments

1. Compare raw, raw plus entities, raw plus Q&A and raw plus both on open questions. Check for complete evidence in six and measure mean evidence recall. Repeat with the Postgres pipeline in Docker.
2. Compare those inputs at each eligible time prefix using three results. Measure which source sets are lost during expansion and reranking.
3. Recheck the old rankings, seal, grade and replay. Preserve the separate reader packets for a future reasoning evaluation.

## Progress Log

2026-12-16. Completed all three steps on the frozen predictions. The existing search algorithms and strict proof sets were held fixed.

## Evidence Log

Trial /private/tmp/memorii-vineyard-replay/projected.ydqza2cg with rankings seal 9bcbc339c0d8f132e9ffbd3d304df2dfcb96b1bca4451af8b1a62f8a872c8d02. See comparison.md and comparison.json for evidence at depths 3, 6 and 12. The output/ranks.json file contains Postgres traces. A replay reproduced the byte digests of both reports, rankings and packets. 36 host tests and 6 isolated SQL tests passed. Ruff and Pyright passed on the changed Python modules with database types from the installed local image.

| Complete evidence in six of 30 questions | Raw | + Entities | + Q&A | + Both |
| --- | ---: | ---: | ---: | ---: |
| Text search | 23 | 23 | 24 | 24 |
| Follow pointers and shared terms | 24 | 23 | 24 | 24 |
| Iterative text search | 25 | 25 | 26 | 26 |
| Coverage reranker after iterative text search | 25 | 25 | 25 | 24 |
| Postgres BM25 | 23 | 23 | 24 | 24 |
| With ColBERTv2 | 23 | 24 | 23 | 24 |
| After Qwen3, expansion and retries | 23 | 23 | 23 | 23 |
| Reapply hint scores to admitted results | 23 | 24 | 23 | 23 |

Iterative text recall at six was 90.00%, 90.00%, 92.78% and 93.89% respectively. The combined arm found the supplier's repair instruction for the handoff. Compared with Q&A it added the ownership record for the billing question, which still lacked the payment terms. Both indexed approaches still missed complete evidence for four questions. In Postgres every expanded pool was complete at a mean size of 18 of 26 messages. Qwen placed required sources at ranks 8 through 14 on seven questions. In the time probes, all four arms recovered 42/42 after following links and shared terms, and 39/42 using iterative expansion instead.

## Decision Log

Keep this as a paired exploratory measurement. Publication or promotion of a new default is outside the pilot.

## Review Log

Checked source-level changes against the prior rankings and read the dropped records in both histories. No independent review was requested for this bounded trial.

## Blockers And Limits

No blocker to local retrieval. A fresh run requires the saved Luna outputs, Postgres model cache and local Docker images. No conclusions about production performance.

## Next Action

None for this pilot.

## Outcome And Retrospective

Q&A recovered one additional complete evidence set on iterative text search. Entity terms improved partial coverage there. The strongest observed effect on Postgres was loss of evidence at the final budget. Keep temporal retrieval, open-question retrieval and reader quality separate.
