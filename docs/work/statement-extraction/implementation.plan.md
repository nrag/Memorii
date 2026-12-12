# Statement extraction implementation

- Work ID: statement-extraction-implementation
- Work type: implementation
- Delivery fidelity: Level 1 direct-class experiment
- Status: complete
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: [Trial design record](design.plan.md)
- Related WorkPlans: [Previous implementation](../source-discovery/implementation.plan.md)
- Canonical inputs: [Frozen design](../../design/statement_extraction_trial.md) SHA256 acd2fba00e1dabfb08d4ce5b5c98a75e343397b96d049fccf3afd285a232dc61
- Expected outputs: optional direct profiles, trace, tests, comparison and one operator command

## Acceptance and boundaries

One bounded vertical milestone. Inherit parent scope, changed and excluded surfaces, snapshot, code-mapper preflight, toolchain, design attack matrix, identity ledger and exact production_entrypoint_bindings. The final two independent design cohorts and implementation test consultation confirmed suitability. Reviewed source, governing docs, tests and workflow. No external decisions, migrations, changes of authority or dependency. Preserve default and earlier modes. Experimental direct path only, no paid calls, CI, deployment, storage, other worlds, held-out materials or Hermes. Disable by omitting --discovery. Development output is local and uncommitted.

## Delivery matrix and delegation

- ST-01 and ST-04, coordinator owns direct CLI and factory, session, extractor, observer, adapter integration, SDK and test_statement_trial.py. Verify authorization, retry, schema and physical native-call count, strict proof and full offline rehearsal.
- ST-02 and ST-03, sole Terra codec writer owns statement_extraction.py, the two YAML contracts, both manifests, test_prompt_contracts.py registration and E/test_statement_extraction.py. Verify controlled round trip, rendering and catalogue binding. Original examples and response shape fixed.
- ST-05, sole Terra comparison writer owns E/belief_worlds/statement_comparison.py, E/test_statement_comparison.py. Test frozen report pairs, proof custody and incomplete arms. No overlap with coordinator.

- ST-06, coordinator owns wrapper, README, identity verification and audit. Include interruption, no missing reports and completed failed evidence checks. Exact commands and scoped gate disposition at closure. No grant to models or pressure to promote. No public API extension. Existing static failures per parent discovery ledger verified separately on initial checkout. No other writer on these files.

Use C=memorii/memorii/core/semantic_ingestion and E=evals/source_extraction. Core C/statement_extraction.py exposes build_suggestions(batch: StanzaCandidateBatch, source: str) -> tuple[MentionSuggestion,...], typed frozen MentionSuggestion(id:int, quote:str, occurrence:int), statement_contract(mode:str)->RegisteredPromptContract for suggested/events only, render_statement_prompt(mode:str,source:str,suggestions:tuple[MentionSuggestion,...])->RenderedPrompt, validate_suggestions(response_text:str,suggestions:tuple[MentionSuggestion,...])->None (ValueError/ValidationError). Transport invokes this before original fewshot_graph_candidate. No other new interface. Caller verifies source/language/fingerprint. SDK double and metrics use original _Graph and original examples. Coordinator owns C/belief_entity_discovery.py function statement_selection(original:str,mode:str,registration:str,examples:str)->str, statement_budget(mode:str)->tuple[int,int] (max_output_tokens,timeout_seconds) including observe, statement_ref(mode:str)->str; existing Mode and DiscoveryProfile extended. E/belief_worlds/discovery_session.py prompt_identities() returns all five actual registrations and example hashes including observe/indexed, identical shared pins format. Per receipt discovery.budget = {max_output_tokens:int, timeout_seconds:int}. discovery.traces[key] adds native_hint_calls:int, suggestion_count:int, attempts[*].incomplete_reason (null or max_output_tokens/content_filter/other), with existing native_calls total physical calls. CLI unchanged except new --discovery literal choices for --backend live only. C and E tests in E/test_statement_{extraction,comparison,trial}.py. E/belief_worlds/statement_comparison.py exposes compare_statements(observe:dict, expanded:dict, suggested:dict, events:dict)->dict and python -m belief_worlds.statement_comparison DIRECTORY reads named profile.json in this exact order and prints JSON with decision, arms, comparisons; no writes or side effects.

## Integrated candidate

ST-01 through ST-06 implemented. The two implementation handoffs passed codec, prompt conformance and comparison tests. Coordinator checked prompt registration, source spans, protected IDs, augmentation, exact copy of example order and observed input, recovery, receipt attribution, comparison and executable operator command. Corrected union type narrowing in the candidate, removed repeated proof inventory projection, and added tests for unknown, truncated and filtered responses, source mismatches, fingerprint drift, mixed origins, missing credentials or permission and fallback reuse. No approval or scope changes.

Candidate freeze at /private/tmp/memorii-statement-trial. Source and test inventory frozen.json SHA256 0c4dc22290a2d55428e27ef40a7d9d553152a59b21c5936652640f28bd219881 over 18 code, prompt, operator and test files. Direct code identity 4ade1548a0a213e402dfc32be04d9f8cce3eebf52e4ec0ece97141479b8b1f0a. Other changes are README, design and two WorkPlans. Same inherited tree and preflight ledger as design. No changes during review. Code mapping remains exact by symbol. Destination verification is recorded in the closure section.

Focused pytest including unchanged direct and two reviewed extraction regressions with warnings as errors passed 256 (stfocus.log). Prompt contracts and identity tests passed 339 with three existing skips (stfull.log). Scoped Ruff, Pyright and repository identity check passed. Whole package Ruff 48 errors and Pyright two errors and one warning exactly reproduced before edits after normalizing absolute paths. See stc.log, checkpr.log, final.ruff and final.pyright. No new static failure. No claim of CI parity.

Real Stanza fallback produced 154/184 exact spans, 48 typed and 0/146 strict relationships, 69/69 proof, zero live attempts. Native offline rehearsal with an SDK double, 108 synthetic completions across four profiles, 27 physical analyses per profile, 302 hints in each assisted arm, 69/69 independent checks each, all three paired reports comparable and control retained. See stsealed.log, sdk-double-*.json and fallback.json. These exercise wiring only. A shell double verified preflight, normal and evidence exits, interrupt, missing report, key removal before analysis and private modes. No API access or Hermes. Further live evaluation belongs to the operator.

## Targeted implementation review

One independent Terra reviewer traced the frozen direct entry, source and egress permission, catalogue binding, fallback, proof isolation and comparative grading. No material finding. Coordinator verified the original system prompt is a prefix of both assisted prompts, the suggested prompt is a prefix of the event prompt, the 12 demonstration pairs remain fixed and the schemas are identical. No edits to labels, strict scorer or original prompt. Offline CLI comparison matched the in-process report and protocol identity mutations were rejected. Existing static diagnostics are accepted baseline exclusions. Release, deployment, compatibility and agent gates deferred beyond this Level 1 work.

## Verification and closure

Applied only the 22 paths listed in paths.json to codex/extraction-recovery after matching the starting inventory. The working tree retained all unrelated user work. Verified all staged file digests, the 18-file frozen manifest, shared code identity, git diff --check and original unrelated file digests in the actual checkout. The tested tree digest covers the original HEAD and sorted dirty path SHA256s excluding this self-referential plan. Re-ran all 33 statement tests from the destination and the exact helper with --check. Both passed. The changes remain local. No paid calls, no running jobs, no default switched.

Reproduction uses the Python 3.12 virtual environment at /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python and the native dependency path in the operator wrapper. Local commands follow. Two specific reconstruction tests in the direct selection guard the isolation and unchanged scorer. The local SDK double exercises four modes in test_statement_trial.py. The additional real-native rehearsal used the same CLI with an in-process SDK replacement returning one first-word mention per source, never a live API.

```bash
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps; /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -W error -m pytest -q -p no:cacheprovider evals/source_extraction/test_direct_meaning_trial.py evals/source_extraction/test_meaning_probe.py evals/source_extraction/test_belief_entity_mentions.py evals/source_extraction/test_belief_aware_extractor.py evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_vineyard_isolation_scores_the_extractor_without_the_replay_consumer evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_reviewed_score_accepts_unseen_labels_and_checks_qualification_on_the_exact_citation --tb=short evals/source_extraction/test_source_discovery.py evals/source_extraction/test_discovery_metrics.py evals/source_extraction/test_source_position_graph.py evals/source_extraction/test_statement_trial.py evals/source_extraction/test_statement_extraction.py evals/source_extraction/test_statement_comparison.py
(cd memorii && export PYTHONDONTWRITEBYTECODE=1 && /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -W error -m pytest -q -rs -p no:cacheprovider tests/unit/core/test_prompt_contracts.py tests/unit/tools/test_identity_hygiene.py --tb=short)
bash /private/tmp/memorii-statement-trial/run-live.sh --check
```

Operator live command is the same wrapper with no arguments. It accepts a privately exported key or a hidden prompt. Expected 108 calls, upper bound 324. No quality conclusion from an SDK double. This completes the requested Level 1 implementation. Fallback quality and strict qualification limitations still apply.


```yaml
base_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
reviewed_revision: 0c4dc22290a2d55428e27ef40a7d9d553152a59b21c5936652640f28bd219881
tested_revision: 0c4dc22290a2d55428e27ef40a7d9d553152a59b21c5936652640f28bd219881
tested_tree_digest: 5bf109a478a118c1ac6fe64bf89b0ca823f3f4d04978197531b50bfbd88953ca
tree_state: local_uncommitted
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [direct_regressions, prompt_contracts, identity, scoped_ruff, scoped_pyright, native_fallback, offline_rehearsal, comparison, shell_control, preflight]
passed_local_jobs: [direct_regressions, prompt_contracts, identity, scoped_ruff, scoped_pyright, native_fallback, offline_rehearsal, comparison, shell_control, preflight]
known_local_failures: [inherited_ruff_48, inherited_pyright_two_errors_one_warning]
failure_exclusions: [baseline_only_untouched_files]
workflow_identities: [pr-gates.yml]
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: false
acceptance_gate_inventory: [direct_statement_extraction]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: 2dab86dbfb1b828ddcedda2edf24bc895ac9de99
required_checks_green: not_applicable
```

## Next action

None. Implementation complete for this trial. Live evaluation is a separate operator activity.
