# Selective annotation and temporal resilience pilot

- Work ID: selective-temporal
- Work type: implementation
- Delivery fidelity: Level 1, synthetic direct-class experiments
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: answer-context.plan.md
- Related WorkPlans: message-search.plan.md and question-extraction.plan.md
- Canonical inputs: the user precision and recall objectives, saved A+B output, reviewed message annotations and scoped record history
- Expected outputs: offline diagnostics and a resumable direct Luna command

## Objective

Check a selective entity and relationship index and the effect of older messages on answers. Identify separately what was retrieved, what was answered and which sources were cited.

## Completion Contract

Run saved-output trials on every observation, preserve the strict extraction comparator, use isolated historical cuts, check the live command with controlled replies and leave the paid run to the user. A negative pilot is a valid result. Each extraction channel must independently exceed 99% precision and reach 50% recall to meet the experimental target.

## Scope

Synthetic Vineyard observations and two endings. No Hermes, release work, production changes, calls with private sources or amendments to the governing design.

## Constraints And Invariants

Use verbatim spans and scoped source records. Abstain on missing operands. Distinguish generated hints from original evidence. No reviewed keys or assessment output may enter discovery, ranking or the reader. Labels are used for measurement after predictions freeze.

## Identity And Coordinate Hygiene

Pin the source manifest, raw proposals, question and answer files, local request and response fixtures and the reviewed label digest. Use separate branch ordinals 26 and 27 for the two versions of record 26. Use one-based occurrences and original character spans.

## Change Impact And Verification Closure

Only the new selective_temporal evaluation package and launcher consume these changes. The prior scorer, retrieval tools and direct experiment files stay unchanged. Controlled wire tests check serialization, source and branch isolation, and reuse after a simulated rate limit.

## Production Entrypoint Bindings

None. The direct shell entrypoint is evals/source_extraction/run_selective_temporal.sh.

## Sources Of Truth

The earlier direct extraction and retrieval trials define measurement. See docs/design/retrieval_first_memory.md, docs/design/semantic_temporal_retrieval.md, docs/design/prompt_contracts.md and the existing reviewed_extraction_scoring and meaning_trial comparators.

## Current State

The credential-free pilot and controlled transport tests are complete. The desired precision and recall have not been achieved. The new paid comparison has no results yet.

## Assumptions And Open Questions

Author-defined temporal labels express state at the recorded cut. Five paired cases remove an earlier conflicting record from the retrieved evidence. Four distinct additional reads suffice due to overlap. These are diagnostics on one business. Their effects cannot establish long-term stale-answer frequency.

## Milestones Or Experiments

1. Rebind both frozen graph proposal sets. Compare quote containment, repeated wording and independent local review.
2. Compare raw, enriched and expanded evidence. Measure temporal states and supporting IDs separately. Include earlier cuts, both endings and open-question retrieval controls.
3. Support fresh discovery from source, original Q&A and combined Q&A, blind verification, agreement and a shared Luna time reader.

## Progress Log

2026-12-16. Frozen inputs verified. Bound and scored all 27 messages. Ran local assessments on 74 candidate batches and 67 unique time packets. One time packet was unavailable and retained as a failed check. Exercised the live wire with controlled responses including interruption recovery.

## Evidence Log

The replay package includes synthetic projections of occurrence-population-live.lhxeltxw and answer-context-live.hzn9_msg, source digests, Swift reader definitions and pinned local responses. The broader graph recovered 126/184 entity mentions and 44/146 links before filtering. The local verifier retained 90 and 22 correct respectively. Complete temporal evidence rose from 41/42 to 42/42. Correct cited decisions rose from 15/42 to 19/42. One signed decision improved after omitting the earlier unsigned record.

## Decision Log

Separate filtering from discovery because filtering the archived graph cannot reach the relationship recall target. Preserve failures and both denominator sets. Reuse shared retrieval and assessment contracts without changing qualification.

## Review Log

Manually inspected the change in the signed branch. One verdict conflated the scope of the release with a broader authorization even with the signed message present.

## Blockers And Limits

The real Luna comparison requires the user's OpenRouter invocation. No production or generalization claims. Historical candidate agreement and same-model verification are correlated.

## Next Action

Run bash evals/source_extraction/run_selective_temporal.sh --live from the extraction worktree.

## Outcome And Retrospective

Literal overlap is too restrictive for edge discovery. Complete retrieval still permits incorrect decisions. The direct pilot preserves both failures for inspection.

## Design Baseline

The existing retrieval-first trial and previously saved combined Q&A. New evidence does not amend the approved architecture.

## Requirement Coverage Ledger

Separate gates, exact semantics and endpoints, near misses, historical cuts, paired older-record interventions, stage-level usage, deterministic scores and retry accounting are all represented in the comparison or its companion files.

## Change Map

The package README explains the frozen inputs, direct classes, controls, reader protocol, scoring and outputs.

## Migration, Rollout, And Rollback

No migrations or active services. Omit the new command to use the previous trials.

## Verification Commands

Run the launcher without flags. Run pytest with warnings as errors on selective_temporal, answer_context, question_extraction and question_selection. Check the new package with Ruff and Pyright.
