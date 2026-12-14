# Direct extraction model comparison

- Work ID: direct-extraction-models
- Work type: implementation
- Delivery fidelity: Level 1, direct-class prototype
- Status: complete
- Coordinator: Codex
- Created: 2026-12-13
- Last updated: 2026-12-13
- Parent WorkPlan: docs/work/contextual-extraction/syntax-comparison.plan.md
- Related WorkPlans: docs/work/contextual-extraction/diagnostics.plan.md
- Canonical inputs: frozen E0, current unannotated prompt and E2 on the same 27 sources
- Expected outputs: a single optional live command, private report and controlled evidence

## Objective
Measure model choice while holding each extraction task and the independent verifier fixed.

## Scope
Vineyard training only. The operator runs the live gateway. No agent, other worlds, writes to memory or release work.

## Design Baseline
Use the contextual extraction design at the completed syntax comparison (implementation 15944ec5bba554c43e8b02af4cd478b82b92ed70b2a21a2fe800ba8caf1e9e7e) and user-approved direct comparison. Reproduce historical E0. Each fresh model receives the same unannotated syntax prompt and, independently, E2 with reviewed mention positions and types and no pairs. Compare both stages.

## Sources Of Truth
docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/prompt_contracts.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md and the existing diagnostic and syntax runners.

## Completion Contract
Demonstrate identical inputs to the previous two tasks, all 162 treatments through direct classes, full controlled verification, exact E0 reproduction, safe failure handling and comparable scoring. Provide a private terminal command.

## Constraints And Invariants
No new label rules. Keep the scorer, prompt texts, strict reply contracts and source validation intact. Never send evaluation answers, prior predictions or other sources. E2 alone supplies the reviewed mentions and types.

## Identity And Coordinate Hygiene
Check scope and selected model on each call, validate model identities on return and retain prompt digests. No keys or raw network errors in reports. Keep reports private and separate by mode.

## Current State
Frozen implementation 2903002a30d7fa1562cc4b85cd7acfab33c2b2a54ea3a234c6761aa2adc9172c. Offline, controlled and targeted review checks complete.

## Assumptions And Open Questions
All three extraction models use low effort under the same output limit. A fixed Luna verifier preserves the prior verifier settings. Live results depend on provider availability.

## Milestones Or Experiments
One bounded comparison path from command through scoring.

## Requirement Coverage Ledger
| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| Same tasks on all models | Direct diagnostics | Full cohort | All 54 saved input digests | verified |
| Single gateway | OpenRouter | 324 controlled HTTP calls, malformed responses and 429 | Official model catalog | verified offline |
| Same scorer and baseline | Existing score and receipt | Paired coverage | Pinned E0 matches both archives | verified |

## Change Map
Evaluator only with source identity checks. The model comparison uses the extracted syntax control and existing guided inputs, diagnostic runner with optional separate verifier, private gateway transport and existing report writer. Added the comparison, adapter and tests to the identity checks.

## Production Entrypoint Bindings
No changes to deployed roots. Intended command invokes DirectDiagnostic.extract, ReviewClient and the existing binder and verifier through an injected evaluation-only SDK boundary.

## Change Impact And Verification Closure
Focused cohort, error and model isolation checks plus adjacent diagnostic, prompt and identity checks. Live and production proof excluded.

## Migration, Rollout, And Rollback
No migration. The new command is opt-in.

## Progress Log
Confirmed both sets of 27 input digests, all three prompt registrations and the complete historical E0 result against syntax-live.plzo7n68 and diagnostics-live.g7mkk8f0. Exercised the real binders, verifier and scorer through a fake HTTP opener.

## Evidence Log
OpenRouter public catalog listed openai/gpt-6-luna, openai/gpt-6-sol and anthropic/claude-sonnet-5 with structured outputs and low effort. No inference performed.

Under /private/tmp/memorii-vineyard-replay, models-offline.16krdkiy/comparison.json used zero dispatches. models-controlled.4kcp14m9/comparison.json processed 27 messages on each of the six arms before and after verification, with 162 synthetic extractions and 162 synthetic verifications. E0 was identical down to case rows at 68 typed and four directed matches. Synthetic scores and prices provide no model quality or cost evidence.

## Decision Log
Use a common portable wire schema, keeping original strict constraints in the local validators. Compare model scores only within each task.

## Review Log
Independent targeted Level 1 correctness review of the frozen path found no material issues. The coordinator verified task isolation and exclusions, strict evidence handling, fixed verification and the live limitations against the tests and controlled report.

## Blockers And Limits
No live results until the operator runs the command.

## Verification Commands
The following checks passed on the frozen implementation using the shared virtual environment and local source paths. The focused suite passed 201 tests. Offline preflight also succeeded from outside the checkout.

```sh
bash -n evals/source_extraction/run_model_comparison.sh
bash evals/source_extraction/run_model_comparison.sh
python -m pytest -p no:cacheprovider -q --tb=short -rs evals/source_extraction/test_{model_comparison,direct_diagnostics,syntax_comparison,situation_comparison}.py memorii/tests/unit/tools/test_identity_hygiene.py evals/source_extraction/test_belief_world_jury.py::test_transport_pins_model_and_does_not_retry
ruff check --no-cache evals/source_extraction/belief_worlds/extraction_openrouter.py evals/source_extraction/belief_worlds/model_comparison.py evals/source_extraction/belief_worlds/syntax_annotations.py evals/source_extraction/belief_worlds/diagnostic_runner.py evals/source_extraction/belief_worlds/jury_openrouter.py evals/source_extraction/test_model_comparison.py
pyright evals/source_extraction/belief_worlds/extraction_openrouter.py evals/source_extraction/belief_worlds/model_comparison.py evals/source_extraction/belief_worlds/syntax_annotations.py evals/source_extraction/belief_worlds/diagnostic_runner.py evals/source_extraction/belief_worlds/jury_openrouter.py evals/source_extraction/test_model_comparison.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
```

## Next Action
None. The operator can run the live comparison using `bash evals/source_extraction/run_model_comparison.sh --live`.

## Outcome And Retrospective
The direct comparison is ready for operator use. The historical E0 and both sets of prompts and observations reproduced. Controlled replies verified scoring, exclusion, input isolation and attempt accounting. Provider compatibility, performance, billed usage and actual extraction quality remain unmeasured until a live run.
