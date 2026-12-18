# Keep independent memory comparisons running after a malformed answer
- Work type: debugging
- Work ID: reader-recovery
- Parent: retention-recovery.plan.md
- Status: completed for direct local recovery
- Level 1 direct local prototype, 2026-12-15
- Base bc2816c13d0e582e589efd4fb616e02b74f8dc76 in extraction-recovery, local pilot digest 23ce198c. Two focused correction cycles, no provider execution, no credential access, no Hermes, no change to prompts, budgets, validation, scoring, storage or CI.

## Incident, scope, reproduction and timeline
The second operator run in retention-live.cjjmhx1o (SHA256 692c21b00bdeefb83fdf56509ca4636e57bfb698135482c3b40b9a5166a7caea under /private/tmp/memorii-vineyard-replay) recovered the previous 15 successes then stopped at recall, recent raw, prefix 18. 46 attempts, 41 successes, four invalid JSON responses, one earlier failed envelope. All costs available, USD 0.013617695 in total. Expected independent cells to complete and every scored result to be valid. See AGENTS.md, .agents/PLANS.md, debug-problem, prompt_contracts, previous local plan, pilot README, retention_trial, world_trial, run and transport. Local Mac Python 3.12.
## Hypotheses and discriminating observations
- Budget, authentication, model or envelope failure would occur before parsing. The last two were successful provider completions followed by structured decoding failures. Disproved as the local stop mechanism.
- A schema or output ceiling problem would produce field errors or truncation. 153 and 146 tokens out of 2400. Both were root JSON failures. No body was saved so the provider cause cannot be established.
- The collector used one immediate retry and let the second parse failure cancel unrelated work. Confirmed. The original launcher path replayed 41 successes to an offline HTTP opener, passed the identical request c3bfbe... twice, then stopped at 36 cells with invalid structured recall, JSON invalid. The synthetic invalid content reproduces the observed class, not the provider's exact bytes.
## Scope and owners
Coordinator owns recovery logic in retention_trial.py, README, WorkPlan, end to end evidence, installation and validation. One disjoint worker owns only offline regression checks in retention_checks.py. Preserve both archived collector manifests. No unvalidated answers enter the scorer. Tier 1 correction. Separate bounded correctness and verification reviews after freeze. No release or CI claim.
## Resolution and results
After a second invalid priced reader response, save the exact missing turn and continue independent readers. Attempt the same request with its original wire and validation once more after collection. A lookup may follow a recovered first turn. Keep all attempt receipts. Refuse to score a missing answer or lookup. A later resume reconstructs the missing positions while checking every previously saved success. Both historical manifests are pinned. Only the collector and its checks differ. The current manifest belongs to the new report. No data migration. Restore the original scripts and input report for rollback.
- Exact original report replayed 41 successes with zero repeated paid requests on an offline opener. Two controlled malformed responses on digest c3bfbe... were followed by other cells and the same request at simulated send 278. Completed 198 cells and 30 summary groups. All previous 46 receipts were preserved. The original report checksum stayed unchanged.
- Repeated with three malformed responses. One gap persisted after 198 cells, no score was emitted and a second controlled resume dispatched only the missing answer and its requested lookup. No previous success was sent again. A multi-gap mutation caught a single-interruption ordering assumption. The new regression with two unresolved lookups validated both resumes.
- Independent worker deferred_checks wrote the isolated reader regression in staging. Coordinator owned integration, multiple-gap extension, resume and acceptance. Independent correctness and test reviewers deferred_audit and deferred_proof inspected the frozen delta, validated the failure mechanism and found no blocking findings. All roles used the inherited model. No provider interaction, no changes to benchmark truths, storage or Hermes.
- Direct offline launcher passed in 4.177 seconds. Audit /private/tmp/memorii-vineyard-replay/retention-offline.b0mz6vsk/replay.json. Prior worlds launcher, formatter, Ruff, Pyright and identity hygiene including 19 focused tests passed from the checkout. Known limit: the original invalid body was not retained and provider output can remain malformed. Do not infer live quality from controlled responses.

## Closure
Surface digest is shasum -a 256 of the retention_trial.py and retention_checks.py files, unchanged evaluation adapter and README in the same order as the parent recovery plan, piped to shasum -a 256. No CI, PR or release requested.
```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 085328f52d679f77c041329f749aa55b3cfcd0f93bd6957262a62930fa48c3c4
tested_revision: 085328f52d679f77c041329f749aa55b3cfcd0f93bd6957262a62930fa48c3c4
tested_tree_digest: 085328f52d679f77c041329f749aa55b3cfcd0f93bd6957262a62930fa48c3c4
tree_state: uncommitted local extraction-recovery pilot
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [partial, retention, worlds, lint, types, identity_tests, identity_scan]
passed_local_jobs: [partial, retention, worlds, lint, types, identity_tests, identity_scan]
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
Operator may resume the latest saved comparison from a terminal with a private replacement credential.

Related follow-up in [HTTP rejection recovery](http-recovery.plan.md).
