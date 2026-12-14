# Direct syntax comparison

- Work ID: syntax-comparison
- Work type: implementation
- Delivery fidelity: Level 1, direct-class prototype
- Status: complete
- Coordinator: Codex
- Created: 2026-12-13
- Last updated: 2026-12-13
- Parent WorkPlan: docs/work/contextual-extraction/diagnostics.plan.md
- Related WorkPlans: docs/work/contextual-extraction/offline-repairs.plan.md
- Canonical inputs: pinned diagnostic cohort, local parser pack and approved four-arm comparison
- Expected outputs: direct command, offline preflight and deterministic controlled evidence

## Objective
Isolate the effect of grammatical hints on source-local extraction for 25 opening messages and two independent endings.

## Scope
One opt-in comparison. The operator owns the live run. No agent, storage, other worlds or release activity.

## Design Baseline
Replay E0 unchanged. Run an independent fresh control with no syntax, E7 token annotations, E8 compact predicate and argument groupings, E9 both with clause membership and force cues. All four use one registered extraction prompt, one domain, identical decoding, flat output, binder, verifier and scorer.

## Sources Of Truth
docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/prompt_contracts.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md and the user-approved prototype.

## Completion Contract
Reproduce frozen E0, prepare all 108 requests with real local parses, check the complete controlled path and negative cases, and give the operator one command. Live accuracy requires new responses.

## Constraints And Invariants
No label-derived input, dictionary, language-specific grammar or invented argument. Source text alone supplies evidence. No changes to scoring or authority.

## Identity And Coordinate Hygiene
Keep arm labels local. Bind input digests, source versions, parser identity, prompt registrations, code and archives. Keep private reports outside the repository.

## Current State
Candidate frozen at 3aac2c88 plus local changes, implementation 15944ec5bba554c43e8b02af4cd478b82b92ed70b2a21a2fe800ba8caf1e9e7e. Direct path and controlled run verified.

## Assumptions And Open Questions
Local assets and retained archives are present. A parser can misclassify a proper name. Hints remain optional.

## Milestones Or Experiments
One bounded change from isolated rendering through paired scoring and cost reporting.

## Requirement Coverage Ledger
Verify prompt isolation at the transport, original evidence binding, both stages of scoring, pairing with missing cases, pinned E0 and real parse coverage.

## Change Map
The syntax_flat_graph YAML, runtime manifest, relationship_prompts and context_dispatch register the shared input. The registry fixtures and identity scanner cover these surfaces. discovery_session includes the new contract in the implementation digest. syntax_annotations and syntax_comparison in evals/source_extraction/belief_worlds own projection and orchestration. The bash entrypoint, test_syntax_comparison.py, README and contextual extraction design cover use and evidence. All pre-existing unrelated changes remain outside this scope.

## Production Entrypoint Bindings
The direct runner uses the existing DirectDiagnostic, ReviewClient, SituationExtractor binding and independent verifier. No deployed entrypoint changes.

## Change Impact And Verification Closure
Check prompt contracts, identity hygiene, local diagnostics and direct tests. Certification and broader transfer remain outside this prototype.

## Migration, Rollout, And Rollback
No migration. Omit the opt-in command to disable.

## Progress Log
Located the retained inputs and verified all parse offsets cover the original non-space text.
The renderer accepts all four interventions. Source wording stays unchanged. The comparison records views before and after independent screening and excludes missing cases from paired comparisons.
The final offline command worked from outside the checkout. A separate comparison of preflight and controlled reports confirmed identical input digests, parser hints and E0 scores.

## Evidence Log
Extraction checkout at 3aac2c88 with existing uncommitted diagnostics. E0 reproduced 149/184 spans, 68 typed, 4/146 directed and one exact citation.
First preflight at /private/tmp/memorii-vineyard-replay/syntax-offline.3_3rpuwk/comparison.json rendered 108 requests with zero dispatches. Prompt and identity suites passed 429 tests with three skips. Type analysis called out nullable source language. Added an explicit preflight check.
Frozen implementation ran /private/tmp/memorii-vineyard-replay/syntax-controlled.l414afmc/comparison.json. Real local Stanza processed 95 sentences and 1,239 words. All 108 source requests and 108 verification calls used a controlled SDK with no paid traffic, exclusions or write authority. The six focused tests passed. Scoped Ruff, Pyright, git diff --check and identity hygiene passed.
Final preflight /private/tmp/memorii-vineyard-replay/syntax-offline.mav9cx0s/comparison.json reproduced 108/108 controlled request hashes, with 149 possible predicate groups and scope readings. All 27 E0 case rows and metrics matched the pinned receipt. Adjacent suite passed 480 tests with three existing skips for prompts without structured inputs. There were no syntax-related skips or failures.

## Decision Log
Use a separate historical comparator and a concurrent unannotated control. Parse each source once.

## Review Log
Single coordinator writer. One targeted independent read-only reviewer (syntax_comparison_review, inherited model) checked the frozen Level 1 prompt, input isolation, binding and comparison. No findings. Coordinator confirmed no edits to scorer or reviewed fixtures and no syntax in verifier calls. Level 1 closure for 15944ec5bba554c43e8b02af4cd478b82b92ed70b2a21a2fe800ba8caf1e9e7e has remaining_validated_p1_p2: [].

## Blockers And Limits
No provider measurements in the offline run.

## Verification Commands
Run bash evals/source_extraction/run_syntax_comparison.sh without --live, then the focused deterministic tests.

```sh
python -m pytest -p no:cacheprovider -q --tb=short -rs evals/source_extraction/test_{syntax_comparison,direct_diagnostics,situation_comparison,offline_repairs,relationship_prompts,graph_score_diagnostics,offline_comparison}.py memorii/tests/unit/core/test_prompt_contracts.py memorii/tests/unit/tools/test_identity_hygiene.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
ruff check --no-cache evals/source_extraction/belief_worlds/syntax_annotations.py evals/source_extraction/belief_worlds/syntax_comparison.py evals/source_extraction/test_syntax_comparison.py
pyright evals/source_extraction/belief_worlds/syntax_annotations.py evals/source_extraction/belief_worlds/syntax_comparison.py evals/source_extraction/test_syntax_comparison.py
```

## Next Action
None. The prototype and offline checks are complete.

## Outcome And Retrospective
The live command is ready for the operator. Real syntax and controlled replies validate the comparison mechanics. They provide no estimate of Luna accuracy, cost or latency. Retain E0.
