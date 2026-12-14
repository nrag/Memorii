# Offline source evidence construction

- Work ID: population-evidence
- Work type: implementation
- Delivery fidelity: Level 1, bounded offline test of a direct-class hypothesis
- Status: complete
- Coordinator: Codex
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: docs/work/contextual-extraction/schema-population.plan.md
- Related WorkPlans: docs/work/contextual-extraction/offline-prototypes.plan.md
- Canonical inputs: pinned operator comparison and matching 27 source revisions
- Expected outputs: offline report with unchanged strict scores, citation diagnostics and controlled rebind

## Objective
Measure how far literal evidence expansion can go on the saved direct schema trial without guessing redacted semantics. Keep accepted evidence and meaning unchanged.

## Design Baseline
The operator approved deterministic construction on the saved schema population proposals. Literal evidence, involved exact occurrences and any attributed speaker determine the smallest enclosing source slice. Retain the whole original phrase as the anchor. Do not infer a predicate or assertion force from proximity. Preserve the existing ambiguity guard and exact occurrence binding.

## Completion Contract
Reproduce the pinned bound, screened, property and graph metrics on every source and both forks with the original scorer. Account for all proposal dispositions. Measure candidate coordinate recovery on redacted rows, separately exercise real binding by deliberately shortening copies of complete proposals. Fail on incomplete or mismatched sources. Stop after one offline experiment and record unavailable evidence explicitly.

## Scope
One experiment in evals/source_extraction. No paid calls, other worlds, Hermes, runtime changes, inference from expected answers or storage. Live trial, integration, rollout, CI certification and higher-level review are deferred.

## Constraints And Invariants
No edits to model prompts, schema, source annotations, evidence policy, strict scorer or original artifacts. No verifier reuse on changed evidence. A candidate with missing meaning, polarity or modality stays out of every graph. Separate intervention on copies from actual results. Freeze predictions before joining annotations for evaluation.

## Identity And Coordinate Hygiene
Base codex/extraction-recovery b5ff9a260da3b1fabdbd3100cadf6b68ae884d11 was clean after committing the fingerprinted dependencies and direct trial and verifying the remote. Frozen input population-live.o96grky_/comparison.json under /private/tmp/memorii-vineyard-replay with SHA-256 9dc06e056cd3441d00e5723f59d7e47b94d7269623d44f73baff41808f53a4ca. Behavior-based module and report names, enroll new paths in identity check and mutation test. Keep outputs private.

## Sources Of Truth
AGENTS.md, .agents/PLANS.md, docs/IMPLEMENTATION_RULES.md, docs/design/memorii_spec.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md, docs/development/static_tooling.md and frozen schema trial evidence.

## Current State
Level 1 offline comparison complete. Original archive records 95 references, including 48 bound relationships, 45 rejected receipts with positions only and two rejected before binding. Of 66 scalars only 23 survived with complete records.

## Assumptions And Open Questions
No independent predicate anchor exists. Use the model's complete surviving literal seed where possible. Strict semantic effects on discarded proposals are unknowable from this archive.

## Milestones Or Experiments
One bounded replay of saved receipts and separate paired control with deliberate partial quotes on retained typed proposals.

## Requirement Coverage Ledger
| Requirement | Failure signal | Verification |
| --- | --- | --- |
| Frozen inputs and scores | Wrong source, skipped rows, stage drift | Pinned archive and all-source replay |
| Minimal literal proof | Wrong occurrence, role, nonliteral or changed semantics | Focused synthetic examples and rebind |
| Separation of estimates | Redacted rows enter graphs or use expected predicates | Isolated diagnostic outputs and no-gold checks |
| Functional intervention | No strict paths exercised | Corrupt complete copies, then compare using same binder and scorer |

## Change Map
Evaluation-local construction helper, archived comparison runner, tests, documentation and identity registry. No runtime contract changes.

## Production Entrypoint Bindings
Preflight by evidence_preflight confirmed the original run_schema_population.sh to population_trial.run, _batch, _request, SchemaPopulation.bind, Catalogue.bind, validate_source, diagnostic_requests.evidence and population_trial._metrics. The archive has one receipt per schema-valid reference with compressed ordinals. Only successful rows retain semantics. The new offline entrypoint must use the existing source binder and diagnostic_archive.score, population_graph.field_scores and graph_report. No production ingestion or deployment caller is in scope.

## Change Impact And Verification Closure
.github/workflows/pr-gates.yml covers pull requests and merge groups. Identity hygiene applies to the added evaluator files. Scope local tests, source replay, lint, type checks and identity gate. No changes to persisted data, prompts or public types.

## Migration, Rollout, And Rollback
No migration. Omit the offline command to return to the original workflow.

## Progress Log
Approved comparison. Scoped the recovery limits and preserved the operator baseline on origin before coding. Added population_replay.run to verify the pinned input, then compare invokes _replay for every source. _restore reconstructs typed replies only from complete saved rows. _trace builds coordinates via population_evidence.expand for redacted links. The same expand helper powers repair on intact and clipped replies. _bind calls SchemaPopulation.bind before scoring through _measure. The _diagnose join occurs after every prediction freezes. Archived screening applies only to unchanged saved rows.

## Evidence Log
Original schema suite passed 5 tests on Python 3.12.16. The historical prerequisite prompts retain whitespace on two blank lines to preserve their exact implementation digest. The schema population commit passed git diff --check.

Frozen evaluator dd7a1041024b411de53da4248346e311e6a309ab98448ad8e6c8cf3b0367f99f on b5ff9a26 plus two modules, two tests, archive pin, identity enrollment, docs and this plan. All commands below passed on Python 3.12.16 with 196 tests. Report /private/tmp/memorii-vineyard-replay/population-evidence.znjcrtog/comparison.json SHA-256 0e5113cf601c28e1890409b2d8277e1116d1e3f21235fa58a19e72326433644d. All 27 bound and screened cases, scalar scores and graph snapshots reproduced. The 37 constructed windows on 17 messages have 33 matching pairs, 28 with matching attribution, 15 also exact. No new strict match can be inferred. Positive controls clipped 42 relationships and nine values across 22 messages and returned all original typed replies, including errors. No dispatches.

## Decision Log
Use the existing source-envelope constructor with the literal seed. A stricter guard may make recoverable counts lower than an unconstrained min/max interval. A redacted row is never a new semantic match.

## Delegation And Cost Ledger
Standard session roles. Read-only mapper evidence_preflight completed the archive and binding inventory. One bounded writer evidence_builder completed population_evidence.py and five synthetic tests. Coordinator owns the separate CLI, archive diagnostics, evidence and docs and aligned the size guard for both calls after writer completion. One targeted review after freeze.

## Review Log
Read-only reviewer evidence_review checked the frozen offline path and independently reproduced the 37 intervals, 33 pairs, 28 attributed pairs and 15 exact quotes. No required changes. Coordinator verified the attribution and interval counts from the separate original labels after freezing outputs. Of the 28, eight intervals were short, four long and one shifted. Reviewed the ten changed files and confirmed no scorer, production code, retained archive or schema changes. The two tooling edits enroll the evaluator and test paths. remaining_validated_p1_p2: []

## Blockers And Limits
Historical redaction prevents reconstruction of rejected meanings. No scalar offsets survived rejection.

## Verification Commands
Use the repository virtual environment with checkout-local memorii and evals/source_extraction on PYTHONPATH.

```sh
python -B -P -m belief_worlds.population_replay
python -W error -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_population_{evidence,replay}.py evals/source_extraction/test_schema_population.py evals/source_extraction/test_offline_comparison.py memorii/tests/unit/tools/test_identity_hygiene.py
ruff check --no-cache evals/source_extraction/belief_worlds/population_{evidence,replay}.py evals/source_extraction/test_population_{evidence,replay}.py memorii/memorii/tools/identity_hygiene.py memorii/tests/unit/tools/test_identity_hygiene.py
pyright evals/source_extraction/belief_worlds/population_{evidence,replay}.py evals/source_extraction/test_population_{evidence,replay}.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
```

## Next Action
None for the offline experiment.

## Outcome And Retrospective
The strict relationship score stayed at 36 of 146 on retained records. The 28 possible additional relationships are an upper bound before meaning checks. On the controlled intervention, restoring 42 clipped links recovered 31 correct and 11 incorrect links. Geometry repairs missing participants without resolving semantic errors. An actual paired accuracy estimate would require applying both binders to the same complete typed model reply before redaction. No live test was authorized or run. The private report directory includes evidence-review.html with each source and the proposed intervals.
