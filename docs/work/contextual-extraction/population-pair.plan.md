# Paired schema evidence comparison

- Work ID: population-pair
- Work type: implementation
- Delivery fidelity: Level 1, opt-in direct class experiment
- Status: complete
- Coordinator: Codex
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: docs/work/contextual-extraction/population-evidence.plan.md
- Related WorkPlans: docs/work/contextual-extraction/schema-population.plan.md
- Canonical inputs: frozen schema population request and original 27 source cohort
- Expected outputs: direct runner, private paired report, controlled verification

## Objective
Measure causal changes in strict binding for one complete validated extractor reply per source. Compare original and citation-expanded views before and after advisory screening.

## Design Baseline
User-approved comparison on codex/extraction-recovery b5ff9a260da3b1fabdbd3100cadf6b68ae884d11 plus existing local offline evidence helper, replay, tests, docs, archive pin and identity enrollment. Keep these local edits. Keep the schema trial, prompts, fixed inputs, validator, scorer and production code immutable. The full proposal must be available to both binders before rejection.

## Completion Contract
Demonstrate 27 unchanged requests on controlled transport, a single extraction per message, citation-only edits through the original binder, intact controls and separate screening where evidence differs. Measure scores and exclusions, branch graphs, scalar and relationship recovery and losses, tokens, latency, cost and dispatch counts. Verify the no-call command and provide the paid command to the operator.

## Scope
One bounded implementation. No operator credentials, paid execution, storage, additional worlds or Hermes. Early evaluation only. Production approval, broad compatibility, rollout, branch gates and release qualification are deferred.

## Constraints And Invariants
Use only the current observation, scoped typed occurrences and frozen schema. Never use the expected relationships, probe answers, scorer, verifier or future sources to repair. Keep guessed meanings out. Do not replace previously valid evidence by repairing an earlier duplicate. Only identical verifier inputs on the same source may share one result. Screened and bound claims remain unverified. Malformed and missing answers remain explicit gaps. Save the typed response and citation changes privately, exclude raw HTTP bodies, invalid outputs and credentials.

## Sources Of Truth
AGENTS.md, .agents/PLANS.md, docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md, docs/design/contextual_extraction_trial.md, docs/design/prompt_contracts.md, docs/development/static_tooling.md and parent evidence.

## Identity And Coordinate Hygiene
Use behavior-based module and command names. Register both new modules and their tests in the identity tool and mutation suite. Use existing private atomic report writer, source digests, renderer and input fingerprints. Preserve the original output directories and historical schema command.

## Current State
Implementation and controlled cohort complete. The paired entrypoint preserves both original and expanded evidence and retains the schema-valid model choices that the previous archive lacked.

## Assumptions And Open Questions
Identical complete verifier batches can share a check. Differing batches require their own decisions. Screening is stochastic and secondary to the paired binding result.

## Milestones Or Experiments
One matched direct trial through the existing OpenRouter gateway, request factory, source binder, strict scorer and branch graph probes. The operator owns live measurements.

## Requirement Coverage Ledger
| Requirement | Failure signal | Check |
| --- | --- | --- |
| Same extraction | More than one population call, changed input or altered non-citation field | Controlled captured requests and typed audit |
| Strict binding | Conflicting duplicate, ambiguous seed, invalid slot or altered force succeeds | Synthetic cases and independent original rebind |
| Independent screening | Changed links share decisions or fail silently | Controlled equal, differing, empty and malformed verifier inputs |
| Scoring and graph | Asymmetric denominators, missed gaps or mixed branches | Real scorer, paired intersections and split snapshots |
| Private operator command | Secrets, live fallback or inaccurate usage | CLI preflight, transport counters and private artifacts |

## Change Map
New evaluation binder, paired transport runner, shell launcher, feature tests, docs and identity registrations. No P1 edits.

## Production Entrypoint Bindings
Read-only preflight paired_mapping confirmed the sole P1 CLI invokes population_trial.run, _batch and _request, then DirectDiagnostic.extract and ReviewClient.request through Session.client and Gateway. SchemaPopulation.bind checks fields and delegates to Catalogue.bind and validate_source. The prior offline trial uses population_evidence.repair. No existing paired caller. The new caller must invoke extraction once and run both bindings with identical inputs. Reuse TrialOutput.verify_changes, population_trial._metrics and diagnostic_runner._paired. This evaluation has no production or persistence callers by design.

## Change Impact And Verification Closure
PR gates workflow applies identity hygiene. Run the relevant deterministic command, added mutation regressions, scoped Ruff and Pyright and direct tests. No CI or release claims.

## Migration, Rollout, And Rollback
Omit the paired script to use the existing baseline. No persisted state or deployment change.

## Progress Log
Mapped the existing path and identified an earlier duplicate displacing a valid scalar during repair.

The new run_population_pair.sh calls population_pair.run. The runner creates the original batch and records the implementation, assets, inputs and registrations. _extract replaces the single DirectDiagnostic bind callback with population_binding.bind_pair, which runs the untouched original request twice locally on the original answer and the detached edit respectively. One provider request feeds both arms. _screen uses TrialOutput.verify_changes and shares decisions only on identical bound views. _finish calls population_trial._metrics for each side, with billing outside the arm results. _paired compares completed intersections.

## Evidence Log
The controlled HTTP trial population-pair-controlled.c4isstyu used the original local archive tree. All 27 input digests, registrations, wire schemas, assets, historical controls and source checksums matched population-live.o96grky_. The implementation fingerprint is fea310d00e07dace0f2868f7a126441f746f446bd2621519c49536660c144e3f. One pair of different relationship batches required two verifier calls. The other 26 shared one each. There were 27 fake extraction calls and 28 fake verification calls. Both arms retained the same response checksum per source. Test fixtures supplied reviewed proposals and the controlled verifier always returned insufficient, so these results establish plumbing only.

## Decision Log
Retain evaluated typed proposals and a common digest. Charge each dispatched attempt once. A failed verification must leave bound metrics accessible.

Verified the final absolute launcher from /private/tmp without activation or live credentials. The preflight population-pair-offline.8fkooh71 had no calls and matched the controlled implementation, its assets and all P1 inputs. Python 3.12.16 with warnings as errors passed 204 tests in 69.15 seconds. Ruff 0.17.6, Pyright 1.1.414, shell syntax, identity and diff checks passed. The working tree adds the paired modules, launcher, two test files and this plan, extending existing local docs and identity enrollment. Source binders, prompts and score functions are unchanged from b5ff9a26.

## Delegation And Cost Ledger
Standard session tiers. Read-only paired_mapping completed binding inventory and identified the scalar collision. The sole binder writer pair_binder owns population_binding.py and its focused tests. Coordinator owns disjoint runner, CLI, integration tests, evidence and documentation. One bounded independent review after freeze.

The binder writer completed six synthetic tests and scoped lint and type checks. The coordinator checked the original and repaired paths independently against the unchanged request.bind and tested failures before and after binding.

## Review Log
Confirmed Tier 2 P2 changes_required runtime behavior for conflicting earlier scalar, because a repair could replace a correctly bound normalization on the main comparison path. Protect existing valid rows and prove by test.

Resolved by preserving accepted ordinals and testing an earlier conflicting value and a link collision. Independent read-only reviewer pair_review checked the coherent Level 1 candidate and verified all 27 wire request hashes, the shared replies, strict scoring and verifier grouping. The coordinator reproduced the matching observation checksums, original P1 binding and dispatch counts. No required changes. remaining_validated_p1_p2: []

## Blockers And Limits
The live comparison requires a separate operator run. Supplied typed mentions still do not measure discovery.

## Verification Commands
Run from the recovery checkout with the shared Python 3.12 environment.

```sh
bash evals/source_extraction/run_population_pair.sh
python -W error -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_population_{binding,pair,evidence,replay}.py evals/source_extraction/test_schema_population.py evals/source_extraction/test_model_comparison.py memorii/tests/unit/tools/test_identity_hygiene.py
ruff check --no-cache evals/source_extraction/belief_worlds/population_{binding,pair}.py evals/source_extraction/test_population_{binding,pair}.py memorii/memorii/tools/identity_hygiene.py memorii/tests/unit/tools/test_identity_hygiene.py
pyright evals/source_extraction/belief_worlds/population_{binding,pair}.py evals/source_extraction/test_population_{binding,pair}.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
```

## Next Action
None for implementation. Live evaluation is a separate operator action.

## Outcome And Retrospective
Complete at Level 1. The controlled fixture exercised gains on five relationship rows and 33 scalar rows with no strict row losses. This verifies the paired mechanism only. The live result is unknown. No paid execution, storage or host integration was performed.
