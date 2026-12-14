# Direct schema population

- Work ID: direct-schema-population
- Work type: implementation
- Delivery fidelity: Level 1, direct class learning loop
- Status: complete
- Coordinator: Codex
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: docs/work/contextual-extraction/model-comparison.plan.md
- Related WorkPlans: docs/work/contextual-extraction/diagnostics.plan.md
- Canonical inputs: reviewed schema, reviewed typed mentions, 25 opening sources and two continuations
- Expected outputs: private direct runner, source-bound graph and strict diagnostics

## Objective
Isolate filling known business schemas from discovering the schema and mentions. Measure field values and relationship assignment, evidence, incremental branch graphs and graph-only answers.

## Design Baseline
Operator-approved first experiment following the model comparison on codex/extraction-recovery at 3aac2c882690e04b842f3b8eb1b81429899b3f00 with the existing local direct diagnostic and model comparison changes. Prompt, schema, CLI and trial are additive. Preserve all prior work including unrelated edits. No assumption of branch or deployment readiness.

## Sources Of Truth
AGENTS.md, .agents/PLANS.md, docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/prompt_contracts.md, docs/design/entity_extraction_pipeline.md and docs/design/contextual_extraction.md. Existing prompt registry, strict binder, provisional graph and reviewed scorer are authoritative for their stages.

## Completion Contract
Demonstrate 27 independent direct-class requests with no instance answers, closed field selection, strict source binding, separate verification and scalar scores, graph reconstruction with fork isolation, measured graph-answer coverage, historical E0 identity and operator command. Paid results are separate. Provisional research targets are field and relationship precision 95%, recall 90%, graph answers 95%, zero false clearances. No production claim or threshold changes.

## Scope
One bounded opt-in trial. No prompt search, other worlds, storage, agents, deployed roots, memory writes or release gates. Later experiments, rollout and external qualification are excluded.

## Constraints And Invariants
Use only the message, timestamp, sorted typed occurrences and applicable field definitions. No current slot selections, example pairs, values, adjudications, IDs or answers. The schema is an explicit supervised input fixed across the cohort, never learned from the current answer at runtime. Keep model normalizations provisional. Never count supplied mentions as discoveries. Graph checks operate after extraction.

## Identity And Coordinate Hygiene
Use behavior-based names and prompt identity. Register the new YAML, conformance fixture and digest. Enroll trial Python files in the field-aware identity tool and mutation tests. Freeze inputs and source checksums, keep credentials and raw failures private.

## Current State
Level 1 implemented and locally verified at implementation digest 6ac3f17bb36cdaa3bc8fba310fb8f5013ae27ecd261b8d9a75312e4f0f0229ec. Offline preflight restored E0 and the prior Luna control. Full-cohort controlled transport tests exercise the real binder, graph and scores.

## Assumptions And Open Questions
Use the previous OpenRouter Luna extraction and separate advisory verification settings. Model accuracy, verifier losses and generalization remain open. Property descriptions can be normalized or task-linked and some reviewed citations omit the owner. Keep those cases visible in the denominators.

## Milestones Or Experiments
One direct prototype through a registry-owned transport, slot compiler, provisional graph and independent scoring. Do not promote from deterministic checks alone.

## Requirement Coverage Ledger
| Behavior | Focused failure signal | Evidence | Status |
| --- | --- | --- | --- |
| Isolated schema and stable indices | changing hidden fields changes inputs, invalid shapes accepted | render and mutation tests | locally verified |
| Correct owner, target and evidence | wrong roles, missing participants, invalid scalar values survive | compiler tests and source validators | locally verified |
| Strict restoration and graph questions | leakage across forks, wrong or unverified claims treated as committed | two controlled replays and negative mutations | locally verified |
| Run and account | mixed identity, missing dispatch or fabricated score | offline and controlled reports | locally verified |

## Change Map
Package owner for field selection, typed replies and prompt contract. Evaluation owner for the independent schema data, competency probes, CLI, graph replay and private reports. No changes to the strict scorer, historical archives, or the control prompt.

## Production Entrypoint Bindings
Preflight found three existing callers of diagnostic_runner._execute and no existing population callers. The new population_trial._run_requests calls it with the current source, frozen request and separate verifier. DirectDiagnostic.extract uses Session.client, ReviewClient.request and the registered renderer. Gateway enforces model identity, the population compiler selects typed slots and the original catalogue binder and validate_source preserve evidence. The original verifier, score and provisional graph execute on proposals. Deployment and persistence excluded by scope.

## Change Impact And Verification Closure
Gate with scoped prompt contracts, existing controls, private controlled HTTP cohort, malformed attempts, source tests, type checking and identity scans. E0 pin is mandatory. No external gates or compatibility rollout.

## Migration, Rollout, And Rollback
No persistence or default routing changes. Stop invoking the new command to roll back this trial.

## Progress Log
Mapped the 184 supplied occurrences, 146 reviewed links and 90 properties. Reviewed schema definitions can differ from the names of projected fields. Keep explicit type definitions and assessment separate.

Froze the union of reviewed type-to-field definitions, including alternative blank fields, as a standalone fixture. The model can see no individual record values outside the supplied source, no pair selections and no probe answers. Direct binder tests include an unrelated Spanish example, and exercised partial runs and independent branches. The checked-in schema is a supervised input to this experiment.

## Evidence Log
Prior direct live models comparison and archived diagnostics establish the cohort and control. No paid calls by coordinator.

Under /private/tmp/memorii-vineyard-replay the final population-offline.bx785kph comparison had zero calls. Two controlled comparisons each made 54 fake HTTP calls using the enrolled archives and the test-only controlled function. population-controlled.z3dmo7k7 used the existing reference quotes, resulting in 141/146 strict links, 54/90 exact values and 25/26 graph answers. Five relationship quotes lacked the speaker, 32 scalar quotes lacked the owner and two more lacked the speaker. population-controlled.6fnnlryu used full-message scalar proof and the supplied reference values, with 141/146 links, 88/90 values and 26/26 answers. Neither control recovered the two task ID lists. Verification deliberately returned insufficient on every candidate. These are projection and scoring checks only.

The initial combined suite passed 457 with three unrelated unstructured-input skips. After the guard change all five feature tests and 13 selected identity and contract cases passed. Ruff, scoped Pyright, git diff --check and repository identity hygiene passed. Ad hoc Pyright on test_prompt_contracts.py reproduced the same 18 pre-existing diagnostics on HEAD and the edited file, with no additions.

## Decision Log
Keep one schema independent of per-message answers, filtered only by owner type. Use typed literal proposals with the source quote preserved and no automatic qualification.

## Delegation And Cost Ledger
Level 1 bounded preflight by schema_path_mapper (read-only, complete). schema_prompt_writer completed the disjoint prompt contract files, conformance registration and digest. Coordinator owns compiler, evaluation, tests and documentation. Use one targeted correctness reviewer after the freeze.

## Review Log
Independent Level 1 review confirmed Tier 1 P2 changes_required verification on d9197c88. The original probes could miss a false opening signature, spurious signer or invented readiness. Marked the unsigned state as guarded and added eight separate negative checks. A regression injects all three errors. The independent delta reviewer reproduced all three detections alone and together and confirmed resolution at 6ac3f17b. No remaining required review changes. remaining_validated_p1_p2: []

## Blockers And Limits
The operator completed population-live.o96grky_ on the same implementation digest. The report SHA-256 is 9dc06e056cd3441d00e5723f59d7e47b94d7269623d44f73baff41808f53a4ca. The 27 population calls and 22 verifier calls produced 48 bound relationships from 95 proposals, 36 strict meaning matches and 19 exact citations across 146 expected relationships. Screening kept 28 matches and 13 exact citations. The bound view matched 11 of 90 values and answered 12 of 26 probes. Rejected link semantics and rejected scalar slots were not retained.

## Verification Commands
Run with the shared virtual environment and checkout-local PYTHONPATH for memorii and evals/source_extraction.

```sh
bash evals/source_extraction/run_schema_population.sh
python -m pytest -p no:cacheprovider -q --tb=short -rs evals/source_extraction/test_schema_population.py evals/source_extraction/test_{model_comparison,direct_diagnostics,syntax_comparison}.py memorii/tests/unit/tools/test_identity_hygiene.py memorii/tests/unit/core/test_prompt_contracts.py
python -m pytest -p no:cacheprovider -q --tb=short -rs evals/source_extraction/test_schema_population.py
ruff check --no-cache evals/source_extraction/belief_worlds/population_trial.py evals/source_extraction/belief_worlds/population_graph.py memorii/memorii/core/semantic_ingestion/schema_population.py evals/source_extraction/test_schema_population.py memorii/memorii/core/semantic_ingestion/relationship_prompts.py memorii/memorii/core/semantic_ingestion/context_dispatch.py memorii/memorii/core/prompts/runtime_manifest.py memorii/tests/prompt_contract_manifest.py evals/source_extraction/belief_worlds/discovery_session.py memorii/tests/unit/core/test_prompt_contracts.py
pyright evals/source_extraction/belief_worlds/population_trial.py evals/source_extraction/belief_worlds/population_graph.py memorii/memorii/core/semantic_ingestion/schema_population.py evals/source_extraction/test_schema_population.py memorii/memorii/core/semantic_ingestion/relationship_prompts.py memorii/memorii/core/semantic_ingestion/context_dispatch.py memorii/memorii/core/prompts/runtime_manifest.py memorii/tests/prompt_contract_manifest.py evals/source_extraction/belief_worlds/discovery_session.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
```

## Next Action
None. The operator has completed the direct comparison.

## Outcome And Retrospective
The prototype isolates field population on supplied typed occurrences. It does not measure autonomous mention discovery or cross-message identity resolution. The live accuracy targets were missed. No deployment decision follows from the controlled results.
