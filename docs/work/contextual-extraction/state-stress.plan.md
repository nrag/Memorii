# Direct Vineyard stress comparison

- Work ID: state-stress
- Work type: implementation
- Delivery fidelity: Level 1, local comparative experiment
- Status: complete (offline prototype)
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: None
- Related WorkPlans: state-pilot.plan.md, iterative-search.plan.md
- Canonical inputs: state-live.1z8c406g and the current state_pilot sources
- Expected outputs: isolated stress fixtures, direct CLI, paired diagnostics and saved replay

## Objective

Identify whether the existing graph representations earn their extra cost when
evidence is old, work overlaps or competing explanations must be revisited.

## Completion Contract

Reproduce all prior scores. Check paired harder histories with identical final
handoffs and changed earlier evidence. Separate selecting six originals from
reasoning over identical evidence. Verify restarts and the live transport without
any paid request. Leave one direct Luna command.

## Scope

One synthetic business. No agent, database migration, graph retirement, model
writer, production activation or certification. Only the user runs paid inference.

## Constraints And Invariants

Reuse the exact state_pilot reader contract and strict check. Source eligibility,
question and clock are equal within an intervention. No gold labels in state or
ranking. Only originals can support citations. No fabricated responses for missing
calls. Preserve prior work and use a separate experimental namespace.

## Identity And Coordinate Hygiene

codex/extraction-recovery at c0d837c4 and pre-existing local prototypes.
Input /private/tmp/memorii-vineyard-replay/state-live.1z8c406g, seal
e2cc4b6eea2b9dc0c24fe9cd8299662b530b29f09106bc631bb95bdeeb477a29.
Local evidence IDs are scoped to one fork. No fork identifiers in reader inputs.

## Change Impact And Verification Closure

Only evals/source_extraction/state_stress, its launcher and this record.
Initial 275 modified or untracked files hashed before work.

## Design Baseline

Retain the state_pilot reader and scoring contracts. Reuse the archived
comparison and the eligible source records, then vary only the state view
in complete evidence or index features in search. Both forks share a clock,
background, query and identical last handoff. No claim of automated writing.

## Requirement Coverage Ledger

| Outcome | Implementation | Evidence |
| --- | --- | --- |
| Reproduce control | archive, prior.json | All 120 payloads and 264 grades replay |
| Harder decisions | stories, history, proofs.json | One changed record per pair, 42 claims |
| Compare state | graphs, retrieval, experiment | 18 fresh-process reloads and independent linked table |
| Keep contract | run, assessment | Original Luna contract, strict source removal tests |
| Bound live cost | run_state_stress.sh, run | Controlled interruption, reuse, stop and drift tests |

## Change Map

Add isolated state_stress module, evaluation data, launcher and this record.
No changes to state_pilot, original cases, answer keys or core classes.

## Migration, Rollout, And Rollback

Opt-in CLI only. No migration. Omit the launcher to return to the previous pilot.

## Verification Commands

From the extraction-recovery checkout use bash evals/source_extraction/run_state_stress.sh
without flags. Run pytest with PYTHONPATH=memorii:evals/source_extraction against
state_stress, state_pilot, selective_temporal, iterative_search, memory_decisions
and message_search under evals/source_extraction. Use Ruff check and format
with memorii/pyproject.toml and Pyright for the added package.

## Production Entrypoint Bindings

None. Use in-memory stores, synthetic snapshots and direct calls only.

## Sources Of Truth

docs/design/{memorii_spec,memorii_storage_details,event_model,retrieval_first_memory,
prompt_contracts}.md, docs/IMPLEMENTATION_RULES.md, state_pilot, message_search,
selective_temporal/assessment.py, core/persistence/resume.py.

## Current State

Replayed the archived comparison, measured offline retrieval, and exercised
all new reader paths with controlled responses. Live scores are unmeasured.

## Assumptions And Open Questions

Authored state is an optimistic input. Synthetic histories measure mechanism, not
production effect sizes. Transfer and automatic ingestion costs remain unmeasured.

## Milestones Or Experiments

1. Reproduce the sealed control and freeze paired histories.
2. Restart the state readers, measure selection and prepare the direct comparison.
3. Verify full controlled transport, cost accounting and handoff.

## Progress Log

2026-12-17. Verified 120 archived requests and regraded 264 judgments before
creating new fixture content.

2026-12-17. Built nine pairs with 2,048 messages each. Loaded typed snapshots
in a second Python process, checked restored state parity, and ran both conditions.
Exercised all 115 distinct requests with controlled responses and tested resumption.

## Evidence Log

Prior strict checkpoint passes in retrieval, simple, structured and graph order
were 19, 19, 20 and 18 out of 30.

Staged offline replay at /private/tmp/memorii-vineyard-replay/stress-offline.5mcvd9vl/comparison.json.
No new paid calls. Full evidence in search was 2, 5, 5 and 9 out of 18.
Evidence per claim was 24, 25, 27 and 33 out of 42 in the same order.
All original records matched between the graph search and a flat source-link
table across 18 histories. Handover and recurrence hid the decisive change
in both retrieval and graph search. 78 tests plus 58 subtests passed.
Ruff check and formatting passed. Pyright reported zero errors.

## Decision Log

Use two separate conditions. Report incomplete retrieval separately from verdict
and citation failures. Reuse replies only on exact request identity.
Add a table with identical source references as a mechanism check. Its
equivalence prevents attributing link benefits to a particular storage engine.

## Review Log

Checked per-fork change isolation, forward pointers, missing and invalid
citations, all archive hashes, checkpoint drift and charge accounting.
remaining_validated_p1_p2: []

## Blockers And Limits

No new live calls. Deferred product upgrades and independent businesses.

## Next Action

None for the offline prototype. The live run is user-operated.

## Outcome And Retrospective

The search gain is concentrated in knowledge. Simple task annotations
retrieved more complete work histories. The solver graph tied retrieval.
Whether supplying a typed representation helps decisions remains open.
