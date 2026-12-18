# Entity selection on frozen occurrences

- Work ID: entity-precision
- Work type: implementation
- Delivery fidelity: Level 1, direct synthetic pilot
- Status: complete for offline verification and operator handoff
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: historical-context.plan.md
- Canonical inputs: archived A+C typed occurrences and pinned source order
- Expected outputs: four entity comparisons on a complete live run

## Objective

Test whether entity worthiness and contrastive selection independently or jointly improve strict entity precision while preserving at least half the reviewed occurrences.

## Completion Contract

Match the original candidate pool exactly. Exercise both independent calls and their intersection across 27 messages under controlled transport. Use the unchanged scorer and provide a direct command for the operator.

## Scope

Entity precision and recall only. No additional extraction, question generation, other worlds, host integrations, storage or provider calls during implementation.

## Constraints And Invariants

Only select existing indices. Freeze every prediction before reading reviewed labels. Reject incomplete or duplicate votes. No entity vocabulary, grammar or scenario-specific selection rules. The target is strictly above 99% precision with at least 50% recall.

## Identity And Coordinate Hygiene

Base c0d837c4 on codex/extraction-recovery plus existing local experiments. Check ordered message digests, the pinned selective_temporal archive and exact literal occurrences. The two endings share no state. Compare local indices within the same source only. Checkpoint the mode, registration, input, request and reply digests.

## Change Impact And Verification Closure

Added a standalone runner and local prompt contracts. The original 312 typed occurrences match the full saved A+C run across 27 of 27 messages. Exercise empty selections, strict schema failures, simulated rate limiting and restart.

## Production Entrypoint Bindings

None. The direct command is bash evals/source_extraction/run_entity_precision.sh --live.

## Sources Of Truth

See docs/design/memorii_spec.md, docs/design/contextual_extraction.md, docs/design/prompt_contracts.md, the historical A+C occurrence trial, question_extraction.report.evaluate and selective_temporal.assessment.target.

## Current State

Offline baseline and controlled four-arm run verified. Live P1 and P2 scores are unknown.

## Assumptions And Open Questions

The frozen population is the historical A+C occurrences. Both readers see only current text and the candidate inventory. P2 also receives references to overlapping and repeated spans. Identical model errors may survive intersection.

## Milestones Or Experiments

1. Reproduce the immutable control. Completed.
2. Isolate each review and intersect the decisions offline. Completed with controlled responses.
3. Verify live serialization, failure recovery and strict reporting. Completed with controlled responses.

## Progress Log

2026-12-16. Bound the archive, implemented two versioned contracts and a direct reviewer, and tested the operator launcher.

## Evidence Log

2026-12-16. /private/tmp/memorii-vineyard-replay/entity-precision-replay.cb9w_tb1/comparison.json reproduces 126 matches from 312 predictions over 184 reviewed entities. Both prompts rendered for all messages. The new pilot and three adjacent suites passed 23 checks. The installed launcher and seven pilot checks passed again. Ruff, Pyright and bash syntax checks passed.

## Decision Log

Alternate the order of independent calls. Intersect only after both votes exist, with no paid third pass. Leave precision undefined for no predictions and count all missed labels against recall.

## Review Log

Local verification only. No release or external approval claim.

## Blockers And Limits

No implementation blocker. A filter cannot recover absent or mistyped proposals. The operator owns the live measurement.

## Next Action

Run the direct Luna command privately on the same checkout.

## Outcome And Retrospective

The direct experiment is ready. This previously studied world cannot establish generalization.

## Design Baseline

User-requested Level 1 pilot on the historical direct extractor. No production semantics change.

## Requirement Coverage Ledger

| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| Frozen inputs | catalogue.py | offline control and literal binding | original archive equality | verified |
| Independent and combined selection | review.py | exact index and controlled wire | 54 validated replies | verified |
| Unchanged strict metrics | report.py | strict counts and complete abstention | pinned labels | verified |
| Recovery | run.py | restart and invalid ballot | 56 attempts including two simulated failures | verified |

## Change Map

New evals/source_extraction/entity_precision package and run_entity_precision.sh script.

## Migration, Rollout, And Rollback

Opt in with the new script. No deployment or migration.

## Verification Commands

Run bash evals/source_extraction/run_entity_precision.sh. With memorii and evals/source_extraction on PYTHONPATH run python3 -BP -m pytest -p no:cacheprovider -W error -q evals/source_extraction/{entity_precision,historical_context,selective_temporal,question_extraction}.
