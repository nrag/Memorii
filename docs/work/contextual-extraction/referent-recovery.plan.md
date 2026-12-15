# Recover interrupted direct extraction comparisons

- Work ID: referent-recovery
- Work type: implementation
- Delivery fidelity: Level 1, isolated direct-class trial
- Status: complete
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: referent-field-comparison.plan.md
- Related WorkPlans: contextual-population.plan.md
- Canonical inputs: docs/design/contextual_extraction.md, user-approved five reliability changes
- Expected outputs: direct comparison, resumable receipts, focused tests and local command

## Objective, design baseline and completion contract

From codex/extraction-recovery 76105bf7 with inherited edits, recover the partial run under /private/tmp/memorii-vineyard-replay/referent-fields-live.wylj_8vd/comparison.json, SHA256 913aa89e23c57f81ac190e4c0619e948ee9254647e1d177fefca8ecb86fddaf5. Demonstrate unchanged strict results for saved decisions, no redispatch of 216 completed requests, 3-attempt ceiling, smaller missing pages, sanitized failure details and separate partial graphs. Exercise interruptions and downstream stages under controlled transport only.

## Scope, sources of truth and constraints

AGENTS.md, .agents/PLANS.md, docs/IMPLEMENTATION_RULES.md and docs/design/{contextual_extraction,prompt_contracts,memorii_spec,latent_graph_simulator}.md. Keep prompt registrations, owner and target binding, citations, approval rules, scoring and complete history required for official graph answers. No production storage, agent, live calls, other worlds or release gates. Preserve the inherited trial files and other worktrees. No unresolved semantic choices. Rollback by retaining the original immutable report and previous launcher. No migration.

## Requirement coverage, identity, change impact and production entrypoint bindings

Single bounded milestone. Existing run_referent_comparison.sh -> referent_comparison.run -> Trial.one -> DirectDiagnostic and source verifier. The shared population and verification owners remain authoritative. Planned localized additions are receipt replay with a private atomic checkpoint, typed field errors, page partitioning and separate diagnostic graph. No public or persisted memory type, registration or workflow changes. Use behavior names for all artifacts. Python 3.12 focused pytest with warnings as errors, script syntax, scoped Ruff, type checks and controlled saved replay. No new CI coverage claimed.

## Progress, delegation and decision log

Coordinator is sole writer. Default read-only mapper replay_mapping confirmed the consumers, bound claims and verifier archive limitation. Prior approvals contain verdicts only. Reuse only for identical, pinned, revalidated graphs. No fabricated evidence. Preserve successful large pages, split pending questions, count historical failures and include all new attempts. No widening of claims.

## Evidence, review, blockers and limits

Original 226 dispatches include ten failures. Controlled transport can verify wiring only. Later levels defer operational results, cross-world and release evidence.

The first real archive replay restored 216 successful requests with no dispatch. Full strict arm scores, costs and pair comparisons equalled the original. The verifier receipt covers the original consumer's exact graph, while shared approvals require the same bound claims. A controlled recovery split unfinished pages into groups of at most 12, injected a coverage failure and interrupted after three additional completions. Replay retained 219 calls. Repeating after completion dispatched zero and reproduced all scores. The controlled response quality is not live evidence.

The read-only trial_recovery_review at d7875f8d found two confirmed P2 changes_required runtime issues for Level 1 recovery. A process interrupted during transport could lose an attempt. A stop on the first gap could omit later receipts and an empty arm could fail reporting. One P3 follow_up diagnostic used the local question index as the attempt number. The coordinator confirmed each defect and added the reservation, continued replay on stop, an empty diagnostic and separate indices. Tests cover each. A broader check overlapped that edit and correctly rejected changed implementation bytes. Repeat on frozen 7532f45a.

## Verification and outcome

Frozen Level 1 candidate at 76105bf7 plus in-tree work, implementation digest 7532f45a83deba527a5fbad6fb2d893a35903a9c54219b4fa499927e0328d017. The read-only targeted reviewer confirmed both P2 items and the P3 were fixed. Python 3.12.16 from the common environment at the extraction worktree root, PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps. Exit 0 for all recorded final checks.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
files=($bw/referent_{recovery,comparison}.py $si/{referent_fields,context_dispatch}.py $bw/{jury_openrouter,extraction_openrouter,contextual_scores}.py)
python -BP -W error -m pytest -p no:cacheprovider -q --tb=short $ev/test_referent_comparison.py $ev/test_contextual_{population,archive}.py $ev/test_participant_typing.py $ev/test_schema_population.py $ev/test_population_{binding,pair,evidence,replay}.py $ev/test_model_comparison.py -rs
(cd memorii && python -BP -W error -m pytest -p no:cacheprovider -q --tb=short tests/unit/core/test_prompt_contracts.py -rs)
ruff check --no-cache "${files[@]}" $ev/test_referent_comparison.py
pyright --pythonpath "$(which python)" "${files[@]}"
python -BP -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
bash -n $ev/run_referent_comparison.sh
bash $ev/run_referent_comparison.sh --resume /private/tmp/memorii-vineyard-replay/referent-fields-live.wylj_8vd/comparison.json --sha256 913aa89e23c57f81ac190e4c0619e948ee9254647e1d177fefca8ecb86fddaf5
```

64 focused passes. 288 prompt contract passes, 3 existing unstructured skips. Final preview referent-fields-preview.q2eommaj/comparison.json under the same temporary root, no credentials or dispatch. Separate programmatic comparison of all original arm results, paired metrics, interactions and cost gave equality. The direct opener rehearsal in /private/tmp/vineyard-verify-9te74w1s/controlled used synthetic insufficient replies for missing decisions, rejected every repeated successful request digest, simulated interruption, recovered all 27 inputs in four arms and repeated with zero dispatches. It completed 41 field calls in batches of at most 12, 2 population calls and 2 verification calls. One deliberate malformed reply and one uncertain delivery were charged to the three-attempt ceiling. The independent first-gap HTTP 401 exercise in /private/tmp/vineyard-early-stop-d8328os4/controlled kept all original stage scores with one simulated dispatch and no further requests. Partial graph diagnostics are separate and never change the strict score. Provider reliability improvements and the former HTTP 400 await a user-run live continuation. No live, storage, agent or release acceptance.

remaining_validated_p1_p2: []

## Next action

None for this implementation. The user can add --live to the preview command.
