# Direct relationship completion

- Work ID: relationship-completion
- Work type: implementation
- Delivery fidelity: Level 1, bounded evaluator prototype
- Status: complete
- Coordinator: Codex
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: docs/work/contextual-extraction/population-pair.plan.md
- Related WorkPlans: docs/work/contextual-extraction/population-semantics.plan.md
- Canonical inputs: user-approved relationship completion, contextual_extraction.md and pinned paired replies
- Expected outputs: opt-in direct Luna runner, offline comparison, focused tests and report

## Objective
Compare a missing-pair pass with archived schema population plus deterministic repair. Use every opening message and fork, with the same supplied typed occurrences and supervised value-free schema.

## Completion Contract
Reproduce the control. Offer compatible uncovered ordered pairs without answers. Keep exact refusal and per-pair support explicit. Rebind with original validators. Run the real scorer and provisional questions on a separately named saved-response proxy. Prove fresh request and screening wiring locally and leave live spend to the operator.

## Scope
One evaluator milestone. Exclude inference from prior messages, display and voice treatments, agent integration, storage, live dispatch by the implementer, CI and release. No change to the baseline, thresholds or scores.

## Design Baseline
Branch codex/extraction-recovery at 7c21940a3b7c4a6ee9b389b8303d9553e01671c6 with prior local semantics diagnostic. Archive SHA 351a3969dd23c31c402687204300fb4e8e3d59f87432190c80fd4efec8b16c07, expanded arm. Previous independent population replay is only a proxy. Approved second request can see generated alternatives, never reviewed relationship assignments.

## Constraints And Invariants
No business constants, grammar, gold-conditioned routing, scalar or existing proposal edits. Preserve candidates as unverified. No historical votes for changed batches. Isolate complete and partial source evidence. Prompt registry, permit, transport, source and relationship validations remain enforced.

## Sources Of Truth
AGENTS.md, .agents/PLANS.md, implement-design skill, docs/design/{memorii_spec,contextual_extraction,prompt_contracts,latent_graph_simulator}.md, docs/IMPLEMENTATION_RULES.md and docs/development/static_tooling.md.

## Current State
Baseline 60 of 146 bound with 61 missing pairs, distinct from later 69. Prior local changes to semantics files, README, design, identity and unrelated statement trial are preserved.

## Assumptions And Open Questions
One decision per uncovered direction. Exact earlier supported proposals demonstrate available evidence, never predict new model votes. The live effect remains unmeasured.

## Milestones Or Experiments
One direct comparison. Check arbitrary schema and offsets, nested spans, wrong direction, unsupported fields and abstention, missing evidence, malformed batches, partial calls, branch isolation, live input separation, summary and costs. Focused tests plus dry runs for new prompt registration.

## Requirement Coverage Ledger
Locally verified candidate generation on typed spans, syntax order, schema and repaired control. Source-local DirectDiagnostic.extract uses the existing permit and client. Verified exact single decision, abstention, nonliteral rejection, wrong occurrence, unknown slot, duplicate, partial source, catalogue and existing proposal preservation. Original score and graph_report remain the only measures. No qualification or autonomous discovery claim.

## Production Entrypoint Bindings
Read-only mapper located population_pair and population_diagnostics. Trial uses SchemaPopulation.prepare, DirectDiagnostic, request.bind, validate_source, TrialOutput.verify_changes and graph forks. No production call sites, persistent writes or qualification changes intended.

## Identity And Coordinate Hygiene
Behavioral names only. Extend registry, conformance tests, digest, hygiene path coverage and mutation proof. No change to existing prompt IDs.

## Change Impact And Verification Closure
New eval files, read-only prompt stage, test and usage docs. PR static and prompt gates use hosted Python 3.11. Local focused checks use shared 3.12.16. No hosted evidence claimed.

## Change Map
Wire relationship_completion through the manifest, strict models, renderer and context dispatch. Extend the evaluator with schema-directed grouping, strict response admission and offline and live comparison. Keep unrelated work untouched.

## Migration, Rollout, And Rollback
Opt-in only. No migration. Use existing paired runner to roll back.

## Delegation And Cost Ledger
Session-default mapper read-only preflight complete. Terra prompt writer completed isolated contract and package tests. Coordinator completed evaluator, usage, hygiene and evidence. Terra read-only reviewer checked the frozen direct path. No overlap or paid provider calls.

## Progress Log
Confirmed paired archive and binder chain.
Implemented persona-independent schema pair routing, native renderer and typed response contract. Paired syntax orders groups only. A complete dry run exercised both archived inputs and the original strict scorer. Next verify live routing with a controlled transport.
Nine local tests passed, including controlled malformed-page exclusion. Updated the test annotations for type narrowing. Candidate comparison counts abstentions, rejections and incomplete pages separately. Final focused suite and both offline and controlled comparisons finished.

## Evidence Log
Original paired reply includes all 27 extractions with three historical verification gaps.
Initial dry run offered 330 directions with 521 fields across 34 pages. Source fixture and control have identical graph answer counts. Earlier surviving proposals added five links of which three match. Initial Ruff import layout and one Pyright narrowing issue addressed.
Controlled HTTP with the archived proxy inputs exercised all 27 sources and 34 completion plus 30 review calls, without network. The partial-transport test fixture omitted pairs after tallying was added. Reproduced and switched to the actual page builder. Static checks passed after type fixes.
Final implementation fd13177bb623eb252d0bfd9f2eeae64bbb5502decf50aa6406785affbe707c87. Completion registration 161d1ea4d3f6d047ed44b7d515ad81fda39d52f7d52b6c4ea141b08600c2f04a. Private comparison.json under /private/tmp/memorii-vineyard-replay/relationship-completion-offline.1ovg6n2k SHA-256 acbb61fe10f89f485f7ecfe6b231ea9843ccce82dc6b6be7036973875be84fd6 and relationship-completion-controlled.q7tbobva SHA-256 9aed4fa4322387cca898519e0f1cd180742c51a6e11ae34c7030bb10dde57820. All 27 paired, graph 13/26, twelve guards measured, zero false clearances. Identical controls and fixture proposal scores. Controlled opener returned insufficient for all verification votes by construction. No conclusions about model screening.

## Verification Commands
From extraction-recovery with the shared Python 3.12.16 virtual environment. All commands exited zero on the final candidate. Ruff, Pyright, identity and diff checks passed. Pytest passed 526 in 49.75 seconds with three existing non-structured-input skips. Both deterministic benchmark smokes from docs/development/static_tooling.md used /private/tmp/memorii-vineyard-replay/completion-dryrun. Each reproduced the previously documented rule 0/10 and simulated LLM and hybrid 10/10 in docs/work/independent-extraction/implementation.plan.md. These are unrelated simulated benchmark results.

```bash
export PYTHONPATH="$PWD/memorii:$PWD/evals/source_extraction"
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
python -B -P -W error -m pytest -p no:cacheprovider -q --tb=short "$ev/test_relationship_completion.py" "$ev/test_schema_population.py" "$ev"/test_population_{pair,binding,verification,semantics,evidence,replay}.py memorii/tests/unit/tools/test_identity_hygiene.py memorii/tests/unit/core/test_prompt_contracts.py -rs
ruff check --no-cache "$bw/relationship_completion.py" "$bw/completion_comparison.py" "$bw/population_pair.py" "$bw/discovery_session.py" "$si/relationship_prompts.py" "$si/context_dispatch.py" memorii/memorii/core/prompts/runtime_manifest.py memorii/memorii/tools/identity_hygiene.py "$ev/test_relationship_completion.py" memorii/tests/{prompt_contract_manifest,unit/core/test_prompt_contracts,unit/tools/test_identity_hygiene}.py --output-format concise && pyright --pythonpath "$(which python)" "$bw/relationship_completion.py" "$bw/completion_comparison.py" "$bw/population_pair.py" "$bw/discovery_session.py" "$si/relationship_prompts.py" "$si/context_dispatch.py" memorii/memorii/core/prompts/runtime_manifest.py memorii/memorii/tools/identity_hygiene.py "$ev/test_relationship_completion.py" && python -B -P -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json && git diff --check
bash evals/source_extraction/run_relationship_completion.sh
```

## Decision Log
Freeze the expanded control. Use fresh independent screens for live batches. Serve all eligible pairs, retaining nonlocal options.

## Review Log
Read-only targeted review covered decision and source integrity, partial batches, screened comparison, scoring and controlled transport. No confirmed changes required. Coordinator verified the exact archive comparisons, untouched binder and scorer, full trial counts and failure tests. remaining_validated_p1_p2: []

## Blockers And Limits
No live results in scope. No autonomous mention or schema discovery measurement.

## Next Action
None within this offline prototype.

## Outcome And Retrospective
Complete at Level 1. All 61 reviewed omissions were represented among 330 schema-compatible pairs, covering 26 sources with one unchanged source. The proxy improved correct meaning from 60 to 63 of 146 and exact citations from 29 to 31 while extras rose from 34 to 36. Coverage is not accuracy. A user-run live comparison is needed to measure actual completion decisions.
