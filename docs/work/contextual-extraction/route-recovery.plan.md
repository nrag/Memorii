# Recover the retention reader after the HTTP 404
- Work type: debugging
- Work ID: route-recovery
- Parent: single-reply.plan.md
- Completed for offline recovery 2026-12-15. Level 1 local direct research, tier 1 restore resume and tier 2 retain strictness and accounting. Base bc2816c13d0e582e589efd4fb616e02b74f8dc76, initial dirty pilot surface 779b46542b101ba25a66ff3233b5c03dc2d440f6a8052f655456aaca75428166 under the parent digest command.
## Evidence
The pinned /private/tmp/memorii-vineyard-replay/retention-live.9ka2icgh/comparison.json SHA256 f8280b89580f10231ec0a43a2503f5ed24c3981e00fc13ce04c7dc13aa663b57 preserves the 299 parent rows and adds the failed first ledger near triage recovery, attempt 300. Rebuilt the request using observation, request and SingleReplyReader.payload from the pending base hash and the pinned replay. SHA256 cd900808ea7c7ed71ddf3b8c97d91c7a8425e05a3b6094d718ba4a5c28087359 matches. HTTP 404 with no usage, completion or price. The prior dispatcher rejects resume because the charge is unknown. Five of 198 cells still pending. No score.
[Published Luna routes](https://openrouter.ai/api/v1/models/openai/gpt-6-luna/endpoints) inspected on 2026-12-15 list tools and tool_choice but none lists parallel_tool_calls. With [strict parameter matching](https://openrouter.ai/docs/guides/routing/provider-selection) the special request matches zero of six declared parameter lists. Dropping only that optional flag matches five. This is a likely cause, not confirmed gateway internals. The body was not retained. Unavailable routes or account preferences are still possible. [Pricing](https://openrouter.ai/pricing) excludes model charges on failed requests without auxiliary services. No tools run here.
## Scope and verification
Follow AGENTS.md, .agents/PLANS.md, debug-problem, prompt_contracts and parent plan. Coordinator owns retention_trial.py, README, checkpoint simulations, local shortcut and plan. route_checks owns focused regression changes in retention_checks.py. Two targeted review cycles maximum. Remove the optional parameter only, preserve all other routing, model, parser, source inputs, limits, evidence and scoring. Preserve old accepted hashes. Migrate only the eligible final failed attempt in memory after provenance and totals checks. Future route failure must stop immediately. Rehearse the pinned file via injected transport including bad replies, lookups and repeat resumes, verify generated reports, run parent local jobs and review frozen candidate. No live provider, credentials, Hermes, product storage or release changes. Rollback uses the prior surface and original checkpoint.
## Frozen candidate
Surface c1b09a100d17b9e23964beca3ce205e0fe4a035a49359f44eb124d723e4c4fad under the parent digest command. The opt-in named function keeps its strict schema and forced choice, excludes the optional parallelism flag and retains the existing local single-reply checks. Legacy success hashes use the original payload solely for cache matching. An unpriced final named-reader HTTP 404 with no completion or usage is accounted as a derived zero on resume. New ones stop immediately. No change to thresholds or prompts.
The focused direct rehearsal passed 198 decisions with controlled transport and pyright passed. The earlier staged run of the 300-attempt checkpoint replayed 225 responses before attempt 301, and filled five gaps with five valid replies. The CLI produced both Markdown files and comparison JSON offline. An extra legacy replay test initially compared against the new hash in the reading, corrected the expected wire to the legacy one, passed. The staged ruff import order warning is specific to different directory layout. Run it from the actual checkout. The shortcut passed syntax and interpreter-substitution checks.
## Review and correction
The first frozen candidate above passed installed parent jobs. route_test_review found no P1/P2 issue. route_correctness raised a tier 2 P2, changes_required, runtime recovery issue on a new follow-up lookup. Confirmed. One accepted first turn followed by a 404 lost the pending second turn. On the pinned file with controlled lookup responses this left four pending entries and tried the ordinary reader on a manual resume. Such lookups are an expected part of this recovery.
Second frozen candidate 02821ba5aa70a6bf0f50c3a7bf82c56f2a691c47b3f2476c0e9de4d3952da49a saves the pending lookup before stopping. A focused replay of the same injected failure now retains all five pending entries, reuses 226 successes and completes with nine controlled sends, the one failed lookup and four pairs. A small regression verifies the retry has the identical named request hash, with no repeat of the accepted first turn. The initial controlled command and type checks pass.
## Verification and closure
Confirmed the corrected issue with route_correctness on the second frozen surface. No remaining confirmed P1/P2 or approval findings. Examined all five failed first turns in the pinned checkpoint. Replayed all 225 successful hashes without duplication using a controlled opener before the first new request at 301. Confirmed the old wire hash and parameter match change from zero to five on the installed code. With no lookup, attempts 301 through 305 complete the grid. With five lookups and one invalid answer, 11 sends suffice. Fifteen malformed attempts leave five unscored gaps. With one persistent gap a further resume reuses 233 successes and sends only the missing turn and its lookup. A simulated 404 on the second turn was retried only after a new manual resume under the exact requested format. Source file byte comparison passed. CLI with controlled transport writes both Markdown reports and comparison JSON in a temporary directory.
The installed local command `bash evals/source_extraction/run_vineyard_pilot.sh --compare-retention` passed the 27-message, 198-decision rehearsal, audit retention-offline.rqjl_9xp/replay.json. Reran the parent's local jobs in the shared Mac venv. Shell syntax, CLI help, prior worlds checks, Ruff, formatting, Pyright, 7 adapter and comparison tests, 19 identity tests and the identity scan passed. The private shortcut was checked with bash -n and an echo interpreter substitute. Verify the surface in evals/source_extraction with `shasum -a 256 decision_pilot/retention_{trial,checks}.py belief_worlds/{extraction,jury}_openrouter.py decision_pilot/README.md | shasum -a 256`. This is a mixed-format pilot, with a real provider reply still unverified. No live run or score claimed.
```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 02821ba5aa70a6bf0f50c3a7bf82c56f2a691c47b3f2476c0e9de4d3952da49a
tested_revision: 02821ba5aa70a6bf0f50c3a7bf82c56f2a691c47b3f2476c0e9de4d3952da49a
tested_tree_digest: 02821ba5aa70a6bf0f50c3a7bf82c56f2a691c47b3f2476c0e9de4d3952da49a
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
Operator runs `bash /private/tmp/memorii-vineyard-replay/retention-live.9ka2icgh/resume.sh` privately for the five pending live replies.
