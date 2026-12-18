# Require a single structured reader reply on recovery
- Work type: debugging
- Work ID: single-reply
- Parent: reader-completion.plan.md
- Completed for offline recovery, 2026-12-15, Level 1 local direct research. Base bc2816c13d0e582e589efd4fb616e02b74f8dc76, dirty pilot surface 6ec9741510699923546e9f41319c7d3b4bcfddb31f05b28f138babc3c24bcf8d under the parent digest command.
## Incident and cause
Pinned /private/tmp/memorii-vineyard-replay/retention-live.3uajrcdl/comparison.json SHA256 8f82e057f62fc9be5c7f87493c781e7da6bb0d52e25f7c8da43bd2809ef32cd6. Prior native-bounds run accepted 217 saved and 8 new requests. 193 of 198 cells filled. Attempt 299 succeeded. All recall gaps closed. Five first-turn triage gaps (near, past and signed in ledger, asked in raw, other_load in multiple). Fourteen of fifteen attempts on these gaps reported trailing data and one a provider error. All sixteen invalid replies across all 26 new attempts reported trailing data. The reader recorded no private body so the second value or other suffix is unknown. Spent 0.094152365 USD. No score.
Budget, output length and question count are insufficient explanations. Bounds constrained the array contents without guaranteeing a single serialized reply. A controlled transport replaying 225 accepted hashes returned a JSON object followed by an extra object. It reproduced all five gaps in 15 tries, no scores. Returning one valid object for each same request closed them in ten sends including lookups. This establishes the parser failure class only.
## Scope
AGENTS.md, .agents/PLANS.md, debug-problem, prompt_contracts, prior local plans, pilot README, local run.py, retention_trial.py, retention_checks.py and extraction_openrouter.py. OpenRouter parameters https://openrouter.ai/docs/api_reference/parameters and OpenAI function calling https://developers.openai.com/api/docs/guides/function-calling/ describe forced single named output. Use a transport-only schema with no executable function or tool dispatch. Do not accept concatenation, truncate, merge or pick a candidate. Preserve scorer, prompt messages, route, replay hashes, strict validation, caps and charge accounting. No provider, credential, Hermes, storage, CI, release or git activity required.
Coordinator owns opt-in transport, original-checkpoint rehearsal, CLI, README and plan. single_reply_checks owns only the focused regression module. Freeze and independently check once after focused validation. Two focused correction cycles.
## Frozen candidate
The frozen digest is 779b46542b101ba25a66ff3233b5c03dc2d440f6a8052f655456aaca75428166 under the parent digest command. Baseline and earlier manifests explicitly pinned. Coordinator installed verified staging copies of the transport adapter, collector, checks and README after checking both digests. Worker single_reply_checks provided isolated transport checks. Coordinator added mixed-format resume coverage and fixed test stub typing. No changes to scoring or prompt YAML. The optional --single-reply flag selects one named, strict output with parallel calls disabled. Every received argument string passes intact through the local parser. Ambiguous calls, unexpected names, malformed or duplicate JSON and trailing data are rejected. Previous accepted wires retain their original identity. The new variant and its dependent lookups identify both hashes and their format. This is a mixed-format experiment with an unverified provider route.
- Direct-class simulations using the actual 299-receipt checkpoint kept the parent byte identical, reused all 225 successes and had no overlap between accepted requests and new sends. Five successful no-lookup sends filled all 198 cells. With lookups plus one extra invalid answer, 11 sends sufficed. Fifteen rejected attempts left five gaps with no score. A single persistent gap followed by another resume reused 233 successful attempts and sent only the gap and its lookup. The CLI with injected opener and no credentials rendered both Markdown reports and the comparison JSON under temporary storage. The new private launcher next to the source file passed bash -n and argv verification using /bin/echo as the interpreter substitute.
- Shell rehearsal 4.311 seconds at retention-offline.b5ai6v_m/replay.json. Previously accepted controls, prior worlds replay, strict checks, ruff and typing passed. Restore the prior pilot files to roll back and reuse only the matching original report.
## Verification and closure
Repeated the parent plan's local commands on the Mac shared venv, all exit 0. Seven adapter and model comparison tests and 19 identity tests passed, field-aware identity scan passed, shell syntax and help verified. Corrected a synthetic test stub timeout type and message annotation before freeze. Confirmed identical tested and installed surface hashes and unchanged parent report. Independent frozen read-only correctness_reviewer single_correctness and test_reviewer single_test_review confirmed the error category, transport boundary, strict rejection cases, spend limits and cache reuse without blocking findings. The gateway cause and live impact of forcing one named reply are unknown. No provider interaction, CI, merge or release in scope.

```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 779b46542b101ba25a66ff3233b5c03dc2d440f6a8052f655456aaca75428166
tested_revision: 779b46542b101ba25a66ff3233b5c03dc2d440f6a8052f655456aaca75428166
tested_tree_digest: 779b46542b101ba25a66ff3233b5c03dc2d440f6a8052f655456aaca75428166
tree_state: uncommitted local extraction-recovery pilot
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [partial, retention, worlds, lint, types, transport, identity_tests, identity_scan]
passed_local_jobs: [partial, retention, worlds, lint, types, transport, identity_tests, identity_scan]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable
acceptance_gate_inventory: [local_direct]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: not_applicable
required_checks_green: not_applicable
```

## Next action
Operator can use bash /private/tmp/memorii-vineyard-replay/retention-live.3uajrcdl/resume.sh in a terminal to exercise the single-reply format on the five gaps.

The run above stopped at attempt 300. Use [Reader routing recovery](route-recovery.plan.md) for the current checkpoint and command.
