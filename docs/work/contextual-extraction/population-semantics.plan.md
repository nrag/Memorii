# Offline semantics on paired population replies

- Work ID: population-semantics
- Work type: implementation
- Delivery fidelity: Level 1, one exploratory direct-class replay with three independent treatments
- Status: complete
- Coordinator: Codex
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: docs/work/contextual-extraction/population-pair.plan.md
- Related WorkPlans: docs/work/contextual-extraction/schema-population.plan.md
- Canonical inputs: pinned complete paired extraction rows and original controls
- Expected outputs: offline-only CLI, private score report, focused tests and usage notes

## Objective
Find out whether verification can be isolated, speaker and assertion scope can be recovered, and schema values can be normalized without teaching the extractor reviewed answers.

## Design Baseline
User-authorized extensions to docs/design/contextual_extraction.md at 7c21940a3b7c4a6ee9b389b8303d9553e01671c6, codex/extraction-recovery. Original schema population b5ff9a26 and deterministic citation repair are frozen. Producer fea310d00e07dace0f2868f7a126441f746f446bd2621519c49536660c144e3f. Input population-pair-live.nfpapzo5/comparison.json SHA-256 351a3969dd23c31c402687204300fb4e8e3d59f87432190c80fd4efec8b16c07. Private material remains outside Git.

## Completion Contract
Reproduce both bound controls, saved decisions on available sources, strict properties and graph probes. Compare each treatment with the expanded baseline on the same 27 messages. Never synthesize new verifier scores. Trace changes, errors and exclusions with exact tests and offline evidence. No accuracy threshold assumed.

## Scope
Research diagnostic only. Excludes live providers, other worlds, held-out cases, storage, release, agent integration, shipped parser changes and prompt/scorer changes. Higher fidelity operational rollout and whole branch gates deferred. Exclude pre-existing docs/design/statement_extraction_trial.md and all other worktrees.

## Constraints And Invariants
No outcome-conditioned transformation, vocabulary or domain grammar. Retain explicit polarity, immutable slot bindings, exact source proof, scoped participant identities and unverified status. Never elevate a request, report or attributed statement to a fact. Only the saved sources with complete verdicts can contribute screened measurements. Typed occurrences and the value-free schema are supplied. No claims on autonomous discovery.

## Sources Of Truth
AGENTS.md, .agents/PLANS.md, docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md, docs/design/contextual_extraction_trial.md, docs/design/latent_graph_simulator.md, docs/design/prompt_contracts.md, docs/development/static_tooling.md.

## Current State
Saved unverified expanded control has 60/146 links and 18/90 values. Three verifier replies are malformed. Only final verdicts were retained for successful messages, so the original model's reasoning is unavailable.

## Assumptions And Open Questions
Replaying a classifier on changed inputs requires fresh decisions. Measure routing and strict response handling offline, with no projection from edited verification requests. Normalizations are tentative display proposals and clocks use the supplied local zone only where justified.

## Milestones Or Experiments
One bounded replay through original binders, separate interventions, combined view, standard direct scoring and scoped graph probes. Validate on unseen synthetic cases as well as the saved inputs.

## Production Entrypoint Bindings
Read-only preflight offline_mapping traced trial._batch through SchemaPopulation.prepare, DirectDiagnostic.bind, catalogue and source checks. Existing direct roots are population_trial and population_pair. No production callers intended. New research entrypoint must compose these existing contracts with population_replay._measure. Independent screening stays advisory.

## Identity And Coordinate Hygiene
Use behavioral names for modules, reports and commands. Only plan and receipt metadata carry historical coordinates. Enroll new modules and tests in the current identity gate and its mutation test.

## Change Impact And Verification Closure
Changed surface limited to evaluator, tests, hygiene enrollment and documentation. No package, wire, authority, parser registration or fixture changes. PR gates static job uses Python 3.11, Ruff, identity and Pyright. Check identity, scoped static tools and tests locally on shared Python 3.12. No hosted check claims.

## Migration, Rollout, And Rollback
Opt in by running a separate offline command. Omit it to roll back. No persisted schema change.

## Progress Log
Confirmed remote branch and local baseline at 7c21940a after 204 focused tests passed. Chose separate relationship and property interventions and a detached verification experiment.

## Decision Log
Treat the three incomplete verifier responses as missing evidence. Use the registered contract for isolated independent reviews. Preserve baseline member identity and never borrow old decisions for changed inputs.

## Delegation And Cost Ledger
Session-default model tiers. Read-only offline_mapping confirmed the source-to-score path. isolate_verification is the sole writer for verification and its tests. Coordinator owns independent transformation, runner and supporting files. No paid execution.

## Requirement Coverage Ledger
| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| Rebind and compare | population_diagnostics | paired control checks | archived score and graph digests | verified |
| Independent review and abstention | population_verification and _audit | response routing, strict evidence, withheld claims | saved decisions and request preparation only | verified |
| Attribution and modality | population_semantics.reframe | Spanish narration, prior origin and force | strict relationship rows | verified |
| Display normalization | population_semantics.normalize | clocks, scalar types, names, immutable quotes | field and graph checks | verified |

## Change Map
Three evaluator modules, two tests, private report pin, direct command documentation, identity path registration and mutation test. _controls restores both paired outputs before _variants rebuilds surviving evidence via _restore and request.bind. The runner applies scoped history only to speech framing, using the same original prefix for each fork. It then calls _measure. _audit only withholds disputed original supported rows in a separate view.

## Evidence Log
First control reproduced all 27. Initial broad phrase casing lost an already correct job title. Restricted display casing to individual descriptive words with parser support. Message actor and attested origin diverge on a forwarded copy. Require same-origin complete earlier text and byline for that case. Initial combined replay gained nine links and seven scalar matches. Verify final candidate separately.

## Review Log
Independent semantics_review checked the frozen 051568b7 implementation after targeted checks. Confirmed Tier 2 P2 changes_required validation. A model-supplied offset on an otherwise matching local clock could receive a second zone. Reproduced with 8:17 and 08:17+02:00. Reject aware clock values in the display edit and add offset regressions. No change to the accepted baseline or saved input.

Resolved. Coordinator and independent read-only reviewer verified the offset guard. Reviewer found no other required change. Session-default review and implementation delegates complete. remaining_validated_p1_p2: []

## Verification Commands
From the recovery checkout with the shared Python 3.12.16 environment, local native dependencies and PYTHONPATH including memorii and evals/source_extraction.

```sh
python -W error -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_population_{semantics,verification,evidence,binding,pair,replay}.py evals/source_extraction/test_schema_population.py evals/source_extraction/test_model_comparison.py memorii/tests/unit/tools/test_identity_hygiene.py
python -W error -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_population_{verification,semantics}.py memorii/tests/unit/tools/test_identity_hygiene.py
ruff check --no-cache evals/source_extraction/belief_worlds/population_{verification,diagnostics,semantics}.py evals/source_extraction/test_population_{semantics,verification}.py memorii/memorii/tools/identity_hygiene.py memorii/tests/unit/tools/test_identity_hygiene.py
pyright --pythonpath "$(which python)" evals/source_extraction/belief_worlds/population_{verification,diagnostics,semantics}.py evals/source_extraction/test_population_{semantics,verification}.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
python -B -P -W error -m belief_worlds.population_diagnostics
```

The first command passed 255 tests in 68.57 seconds before the review fix. On the final candidate the second passed 230 tests in 9.32 seconds including both offset cases. These sets overlap. Ruff 0.17.6, Pyright 1.1.414, identity, diff and replay passed. No scorer, prompt or schema binder changes relative to b5ff9a26.

## Blockers And Limits
No blocker for offline testing. New votes are unmeasured. The verifier retained 40 matches out of 64 on 24 messages. Holding original votes with disputed speech frames retained 40 of 53. The three gaps still prevent a complete screened graph. The single-claim contract uses external routing metadata. Responses must remain paired with that metadata by their caller. A score change from formatting is not evidence of new knowledge.

## Next Action
None for this bounded offline prototype.

## Outcome And Retrospective
Complete at Level 1 on local changes over 7c21940a, implementation digest 85d49d59f2d26faa00ed8e795e933f211cef66c9d48b08b0ab4ddba49e20c131. Private /private/tmp/memorii-vineyard-replay/population-semantics.rdvsiyz5/comparison.json SHA-256 41f997bc7c4de9fba88bfa442a88f4f8865289bd97ffe03f68dcb625022efcdb. All report fields except implementation identity matched the pre-fix replay. Full rows in adjacent review.md.

Control, voice, display and combined yielded 60, 69, 60 and 69 of 146 strict links and 18, 18, 24 and 25 of 90 properties. Exact relationship citations moved from 29 to 30 and exact scalar citations stayed at three. No strict row losses. Only the casing of an existing answer raised the provisional graph from 13 to 14 of 26. Branch answers were unchanged. Of 13 previously rejected matches, seven involved repeated predicates and six of those appeared together in one message. No causal claim about batch effects. No external calls, production or qualification changes.
