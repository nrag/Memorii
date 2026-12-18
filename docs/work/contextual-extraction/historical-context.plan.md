# Paired historical extraction with contextual Q&A

- Work ID: historical-context
- Work type: implementation
- Delivery fidelity: Level 1, direct synthetic pilot
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: selective-temporal.plan.md
- Related WorkPlans: occurrence-population.plan.md and answer-context.plan.md
- Canonical inputs: original A+C occurrence population, supplied business schema and frozen A+B answers
- Expected outputs: offline reproduction and a resumable direct Luna experiment

## Objective

Measure the effect of contextual Q&A under the historical schema and extraction contracts. Distinguish fixed inventory, reclassification and strictly additive coverage.

## Completion Contract

Reproduce the saved 27-message controls. Exercise all paired conditions through a controlled transport, verify retry accounting and retain the original grading rules. Provide the operator command. Live quality is an open experimental question.

## Scope

Only the Vineyard direct experiment. Exclude hosts, durable writes, release gates, prompt promotion, additional worlds and new paid requests by the implementer.

## Constraints And Invariants

All claims must use literal current source evidence. Only previously grounded scoped pairs enter the extraction treatment. The verifier receives the original source and bound proposals. Keep annotations outside inference. A different claim fingerprint requires an independent check.

## Identity And Coordinate Hygiene

Base c0d837c4 on codex/extraction-recovery plus existing local direct experiments. Keep messages 26 and 27 separate. Transfer ordinals only on exact typed occurrences within one message. Pin the source, archive projection, original predictions, schema, prompts, Q&A and effective request digests.

## Change Impact And Verification Closure

The new package and launcher are additive. Check strict rebind, conflicting types, shifted positions, literal evidence, controlled HTTP, interruption and cached replies.

## Production Entrypoint Bindings

None. Run evals/source_extraction/run_historical_context.sh.

## Sources Of Truth

See docs/design/memorii_spec.md, docs/design/contextual_extraction.md, docs/design/retrieval_first_memory.md, docs/design/prompt_contracts.md, the historical occurrence trial and selective_temporal.assessment.

## Current State

Historical controls and paired live wiring reproduced locally. No new live measurement.

## Assumptions And Open Questions

A+C occurrences is the historical baseline. The constrained supplemental arm is a separate reference. All examples are from one studied domain. Whether Q&A changes fresh predictions is unknown.

## Milestones Or Experiments

1. Recover the frozen grouped and full catalogues and exact validation outputs.
2. Compare paired prompts and additive projections with isolated grading.
3. Check offline scores, provider serialization and resumption.

## Progress Log

2026-12-16. Traced the previous comparison to open vocabulary extraction and a separate quote-containment filter. Built the direct comparisons and exercised them with archived and controlled responses.

## Evidence Log

2026-12-16. Offline historical-context-replay.zylvti10 under /private/tmp/memorii-vineyard-replay matched 126/312 typed, 29/75 directed before verification and 26/53 after. The broader reference matched 44/195 and 29/95. The independent posthoc.json diagnostic added compatible saved predictions from selective-live.uxwu1ek0 before verification. Raw additions reached 128/319 and 30/76. A+B additions reached 128/325 and 29/76. This measures merging existing outputs only. The test suite passed 60 checks. Ruff, Pyright and shell syntax passed. No paid calls.

## Decision Log

Use the historical business schema without extending its vocabulary. Alternate which condition runs first. The additive merge preserves earlier errors and is a recall diagnostic. The reconsideration pair permits abstentions and corrections.

## Review Log

Local evidence and interval checks only. No external approval or production claim.

## Blockers And Limits

No implementation blocker. The user runs paid calls privately. Prior Q&A generation cost is outside this trial. No generalization claim.

## Next Action

Run the paired launcher with --live when authorized by the operator.

## Outcome And Retrospective

The previous filtered archive could never add a missed proposal. The new paired arms can generate missing candidates and measure independent gains and losses.

## Design Baseline

Retrieval-first design d50512cf4ab761639dafc81960074029df8a9b0646a35c3c2de7146856a4ef57. The user requested a direct augmentation experiment. Production behavior remains unchanged.

## Requirement Coverage Ledger

| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| Historical reproduction | pipeline.py | test_reference_and_strict_scoring | replay | verified |
| Paired Q&A and recovery | reader.py and run.py | test_paired_all_messages_restart_and_isolation | controlled receipts | verified |
| Literal and typed transfer | pipeline.py | test_incremental_mentions_keep_references_and_conflicts_local | merge replay | verified |
| Strict measurement | report.py | test_reference_and_strict_scoring | prior denominators | verified |

## Change Map

New evaluation package historical_context, compact control projection and shell launcher. No persisted or public schemas change.

## Migration, Rollout, And Rollback

No migrations or deployment. Omit the new command to return to the earlier experiments.

## Verification Commands

Run bash evals/source_extraction/run_historical_context.sh. With memorii and evals/source_extraction on PYTHONPATH run pytest -p no:cacheprovider -W error from evals/source_extraction on historical_context, selective_temporal and test_{occurrence_population,participant_typing,population_binding,object_population,mention_grouping}.py. Check historical_context with Ruff and Pyright.
