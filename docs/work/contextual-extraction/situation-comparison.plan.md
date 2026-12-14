# Schema guidance and joint situation extraction

- Work ID: situation-comparison
- Work type: implementation
- Delivery fidelity: Level 1, offline proof of the direct experiment
- Status: complete
- Coordinator: Codex
- Created: 2026-12-13
- Last updated: 2026-12-13
- Parent WorkPlan: None
- Related WorkPlans: docs/work/contextual-extraction/
- Canonical inputs: docs/design/contextual_extraction.md and approved independent and combined experiments
- Expected outputs: opt-in direct runner, prompt contracts and paired report

## Objective

Isolate schema guidance and joint extraction across the same 27 messages.

## Completion Contract

Run the real prompt registration, binding, verification and scoring path with controlled transport, including bad responses. Leave paid execution to the operator.

## Scope

Four fresh direct arms and one independent schema preparation. No agent, storage, qualification policy, held-out split or label changes.

## Constraints And Invariants

Keep statements unverified. No domain vocabulary in prompts or logic. Grade frozen outputs only. Never use a sibling response or another branch as input.

## Identity And Coordinate Hygiene

Record message digests, model, prompt and code digests, local ordinals, bound evidence and actual attempts. No protocol identities in semantic labels.

## Change Impact And Verification Closure

Add opt-in stages only. Check existing prompt and direct extraction paths, isolation, strict evidence and error handling.

## Production Entrypoint Bindings

None. This is a detached direct-class prototype.

## Sources Of Truth

docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/prompt_contracts.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md.

## Current State

The direct runner and three contracts are registered. The previous retrospective view at 3aac2c88 located 149 mentions and matched 68 types and four directed meanings. It is a historical reference.

## Assumptions And Open Questions

A short general business description can supply an independent schema without using reviewed labels. Measure actual quality separately.

## Milestones Or Experiments

Register a schema proposal, flat graph and joint situation contract. Bind and compare four arms. Verify with controlled transport.

## Progress Log

2026-12-13. Traced the existing registry, single-use client, source catalogue, independent verifier and strict scorer.

2026-12-13. Implemented the four arms. Offline CLI preflight enrolled 27 messages. Prompt contracts, identity hygiene and neighboring runner checks passed (448 passed, three skipped).

2026-12-13. Completed 217 controlled calls through the direct SDK boundary, including independent verification and the strict scorer (six tests). Added a post-run coverage join to separate missing terminology from incorrect use.

## Evidence Log

The pre-existing graph scorer operates on local mentions and binary proposals. No changes required.

2026-12-13. The CLI preflight passed with the shared virtual environment. Final targeted regression run passed 656 tests in 421.40 seconds. Three existing prompt tests skip prompts with no structured input. Ruff, targeted Pyright and git diff --check passed. No paid calls, agents or held-out cases were run.

## Decision Log

Share one schema across both guided arms. Expose the same short domain description to all arms. Rotate order and isolate all requests.

## Review Log

Coordinator checked the four observation variants, duplicate and nested positions, evidence containment, unavailable results, pairing and source isolation. The report serializes typed verdicts with model_dump. No independent release approval is claimed. Revision base 3aac2c88 plus the local comparison changes. Each run captures the implementation and prompt digests. remaining_validated_p1_p2: []

## Blockers And Limits

This experiment measures detached proposals. Production integration and certification are outside Level 1.

## Next Action

None. The prototype is complete at Level 1.

## Outcome And Retrospective

Controlled transport verified 27 paired deliveries at both stages with unchanged denominators. Live quality and cost remain unmeasured. The operator can run the direct command in evals/source_extraction/README.md.

## Design Baseline

A supplies definitions and directed roles from independent preparation. B describes evidence-bound situations with participants and scalar properties. Both use the same local catalogue and evidence contract.

## Requirement Coverage Ledger

test_situation_comparison.py checks four-way isolation, unrelated Spanish examples, both endings, exact reference binding, comparison and partial-run accounting. Prompt contract tests check the registration and schema boundary. The direct scorer and training labels have no diff.

## Change Map

Core semantic ingestion owns the direct class and strict output types. The eval runner owns enrollment, dispatch accounting, reports and scoring.

## Migration, Rollout, And Rollback

Opt in by script only. No migration or persisted state.

## Verification Commands

Run the script with --check as documented in evals/source_extraction/README.md. With the checkout's memorii and evals/source_extraction directories on PYTHONPATH, run the following from the root with the shared virtual environment.

```sh
python -m pytest -p no:cacheprovider -q --tb=short memorii/tests/unit/core/test_prompt_contracts.py memorii/tests/unit/tools/test_identity_hygiene.py evals/source_extraction/test_{situation_comparison,context_prompts,context_review,context_trial,contextual_extraction,direct_meaning_trial,experiment_candidates,experiment_comparison,experiment_dispatch,guidance_comparison,guidance_dispatch,relationship_candidates,relationship_guidance,relationship_occurrences,relationship_prompts,relationship_trial,type_catalogue,type_comparison,type_history,semantic_typing,candidate_replay}.py -rs
```
