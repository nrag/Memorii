# Resume a direct retention trial after a rejected request
- Work type: debugging
- Work ID: http-recovery
- Parent: reader-recovery.plan.md
- Status: completed for offline recovery, 2026-12-15, Level 1 local direct comparison
- Base bc2816c13d0e582e589efd4fb616e02b74f8dc76, extraction-recovery, pre-change surface digest 085328f52d679f77c041329f749aa55b3cfcd0f93bd6957262a62930fa48c3c4 as defined by parent.

## Evidence and limits
Run retention-live.jky49m9w/comparison.json under /private/tmp/memorii-vineyard-replay has SHA256 b96a215193d1b995d29da194dc360888923d334e51bfd9731f9523f60db4004c. It contains 96 accepted calls, 13 invalid and two failed attempts. The last error is HTTP 400 on raw recall after message 25, second turn. Three earlier gaps are deferred. Reproduction before edits in the user's checkout failed with "Resume requires priced attempts and remaining budget" with a controlled opener before any call.
- Hypothesis of an exhausted budget disproved. 110 priced attempts sum to USD 0.033395415. Attempt 111 has no price so usage returns an unknown aggregate. Both resume and the printed command depend on that aggregate.
- Prior diagnosis of malformed answer does not apply. No provider completion or usage arrived. The reconstructed payload of 5387 bytes has digest ba0687d297ac3b369a474ab3fa9372c040cb7865b18d5cc3f747c11259a1f630 and the same strict response format as successful attempt 110. Both have six questions. The second includes four extra requested records. The cause inside the provider is unknown.
- Source authority: AGENTS.md, .agents/PLANS.md, debug-problem, prompt_contracts, local pilot README and pinned archive, OpenRouter pricing FAQ https://openrouter.ai/pricing (failed attempt model tokens and auxiliary fees). Pilot sends text only, no tools, streaming or paid plugins. Keep unknown costs blocking for ambiguous failures. Preserve actual receipts, strict validation, scorer, prompts, effort, request identity and limits.
- Scope: tier 1 recovery in retention_trial.py, diagnostic categories in jury_openrouter.py, README, plan and isolated regression worker http_checks for retention_checks.py. No provider calls, credential reads, Hermes, production storage, CI or release. Two correction rounds at most. Coordinator owns integration, original-report simulation, local verification and review.

## Integration evidence and scope
- Kept the parent validator unchanged. Verify SHA, original totals and pinned collector, derive only the final confirmed rejection on a private copy and retain the original parent digest. The new report identifies the basis and token subtotals separately. The earlier report remains byte identical. A lone anonymous 400 on a reader waits for one delayed request, repeated rejections without intervening success stop the invocation. Known error diagnostics stop collection. No score for any gap.
- Coordinator integrated the isolated http_checks regression and installed matching files after checking the previous digests. Frozen surface 94efe68532296e789c9aa23cdb7c692ca236287a521de63e970d553f700b215f. Reproduce with shasum -a 256 decision_pilot/retention_{trial,checks}.py belief_worlds/{extraction,jury}_openrouter.py decision_pilot/README.md | shasum -a 256 in evals/source_extraction. Same small scope, no migration of source reports. Rollback restores the earlier collector and shared diagnostic parser.
- Controlled HTTP opener with the actual user checkpoint and prior hashes reused all 96 successes with no repeat sends. Attempt 112 exactly matched 111. All three previous pending reads were dispatched and 198 cells completed after 306 attempts under the fake transport. Two simulated further rejections left exactly one gap with no score, and just one new send on the following controlled resume closed it. All 111 original receipts preserved with explicit basis and zero charge added only on 111. Original SHA verified again. Provider behavior is untested.
- Rehearsal via shell launcher passed in 4.315 seconds with audit retention-offline.0aka9j9m/replay.json. Frozen revision passed Ruff, formatting on pilot modules, type checks and offline worlds smoke.

## Verification and independent review
Mac shared venv from the checkout, bytecode disabled. All scoped commands returned exit code 0. No hosted run or change to production memory. The initial staged check lacked the sibling jury import and flagged a branch-local variable. Moved the digest assignment outside the branch and verified imports, lint and types in the actual worktree.
- bash -n evals/source_extraction/run_vineyard_pilot.sh and bash evals/source_extraction/run_vineyard_pilot.sh with --compare-retention and --compare-worlds. The first replay verified 77 requests, 56 responses and 22 reusable writes before the 198 simulated cells. Controlled faults include a timeout, an unpriced success, nested provider errors and rejected parameters. No free-form response text is logged.
- Ruff check and Pyright over evals/source_extraction/decision_pilot/retention*.py and evals/source_extraction/belief_worlds/jury_openrouter.py, Ruff format --check over retention*.py.
- python -B -m pytest -p no:cacheprovider -q with evals/source_extraction/test_referent_comparison.py::test_http_diagnostics_are_limited_to_known_codes_and_fields evals/source_extraction/test_belief_world_jury.py::test_transport_pins_model_and_does_not_retry evals/source_extraction/test_model_comparison.py. Seven passed. In memorii, pytest tests/unit/tools/test_identity_hygiene.py -k vineyard passed 19, then python -B -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json passed.
- With RetentionTrial.resume on the exact checkpoint, a Controlled opener recorded no overlap with successful request digests and the 30 summary groups and blind review rendered in temporary storage. With the main entry point, an injected offline opener that rejected every request stopped on attempt 113 with no scores, a valid digest-bound new resume line and 0.033395415 USD known spend. No live requests.
- Frozen digest reconfirmed after installation. Targeted read-only correctness_reviewer (http_correctness) and test_reviewer (http_proof) found no material issues. The automated fixture covers the first turn. The exact report experiment exercises the second turn plus the three earlier gaps. Accepted limit: upstream reason for the first HTTP failure was not stored. The recovery fix does not guarantee provider acceptance.

## Closure
```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 94efe68532296e789c9aa23cdb7c692ca236287a521de63e970d553f700b215f
tested_revision: 94efe68532296e789c9aa23cdb7c692ca236287a521de63e970d553f700b215f
tested_tree_digest: 94efe68532296e789c9aa23cdb7c692ca236287a521de63e970d553f700b215f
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
Operator can resume the original comparison using the pinned digest and a private replacement credential.

Related follow-up in [Reader completion recovery](reader-completion.plan.md).
