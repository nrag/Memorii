# Recover sealed comparisons after interrupted grading

Work type: debugging. Level 1 local diagnosis. Status complete for local recovery. 2026-12-15.
Base bc2816c13d0e582e589efd4fb616e02b74f8dc76 plus local b01ff62f pilot.
Parent monitor-recovery.plan.md. Coordinator owns grading, recovery, timing and CLI.
One isolated regression worker. Budget three focused experiment families and one bounded review.
AGENTS, PLANS, debug-problem, prompt contracts and original pilot isolation apply.

## Incident and hypotheses

First observed resumed five-way Mac run with 60 receipts, 0.0375401 USD reported.
Source /private/tmp/memorii-vineyard-replay/memory-live.gy81v98a/comparison.json
SHA256 1f80b9be269a96f15907d93cd7bcab7c55c39b9a77f5034e8947c6356a483846.
The monitor retry succeeded. Every reader result is present and sealed. The two signed
evaluation responses were lost before saving. Only the six earlier checkpoints have grades.
No other research, runtime, workflow, prompt or scoring threshold changes. No new provider
calls by the agent. Only the operator runs live.

| Cause | Support | Contrary | Probe and result | Status |
| --- | --- | --- | --- | --- |
| Failed reader or transport | Earlier invalid monitor | Retry ok, 40/40 replies, 11 successful evaluation calls | Verify receipts and seal, match all eleven grader wire hashes | disproved |
| Impossible target on a negative control aborts the run | Judge has a target flag even on controls | Original votes unavailable | Replay nine saved batches and two controlled positive votes. Exact exception after second signed batch | confirmed root cause |
| Missing checkpoint | No signed assessment data | Two receipts exist | Save occurs after whole checkpoint and after assertion. Completed batches cannot be recovered from the old receipts | confirmed root cause |

The grader should determine quality. The benchmark owns target availability. Keep literal
source checks, stale precedence, all five quality dimensions, criteria, denominators,
deduplication, prompt, branch, archived charges and spend ceiling intact. Record conflicting
target votes for audit. Preserve every completed grading batch and verify continuity before
any new dispatch. Reuse all saved replies and votes. No release implications or migration.
Fallback is to keep the untouched partial report.

## Progress

Negative-control target votes are retained in the assessor audit, but no longer create
eligible targets. Only independently supported useful interruptions can be other.
The isolated inherited-model worker wrote control_checks.py. The coordinator owns all other
changes. Added a sealed-prefix recovery branch and saved validated batches by wire digest.
Original attention collector digest allowed for migration with exact wire checks.

Offline reproduction reused 57 saved results (48 reads and writes, 9 judge calls).
It requires four grader requests only. A new controlled interruption after one such
request reused the tenth batch and needed only three on retry. Changed seal, votes,
batch keys and wires failed before dispatch. Strict invalid response and duplicate ID
handling retained under the existing budget. Personal launcher resume-grading.sh pins
the original report. No unrelated tracked changes.

## Closure

Scoped local freeze via the parent aggregate command over pilot Python, YAML and launcher.
Changes limited to attention, run, monitor_recovery, grading_recovery, memory_trial,
control_checks, monitor_checks, local README, the pinned personal launcher and this record.
The prior collector script hash is an explicit compatibility input. Rebuild the visible
read inputs and blind evaluator requests and verify their receipts before new dispatch.
No production bindings. No PR or workflows changed. Original SHA verified unchanged.
The independent read-only correctness and test reviewers on the inherited model closed
with no findings. Prior outputs matched all completed grades. Forcing eight impossible
target votes on the signed control yielded zero hits, audit retained. A simulated
interruption after one accepted batch required only three more. A fully populated
controlled replay with two invalid responses finished on the 66th receipt.

Shared interpreter via bash /private/tmp/memorii-decision-pilot.KuMHtw/resume-grading.sh
without live ran in 2.40 s. Adjacent resume-memory.sh 2.39 s. Adjacent run.sh with
--compare-memory 5.77 s, --attention 1.48 s and ordinary 1.42 s. The personal wrapper
digest is 684075f063b9f848c3b745b1eeb4bf83dd8992a75ae5395dc68ab7b39eea39c5.
No live calls made. The exact lost votes cannot be reconstructed. Rollback by retaining
the original report and omitting the opt-in continuation.

```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: &freeze 4e25c436bcd79ec136066841c4547d190dfbbda8c010ad84ed4ac0f1f44f3d96
tested_revision: *freeze
tested_tree_digest: *freeze
tree_state: scoped pilot in existing research worktree
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: &checks [grading_resume, monitor_resume, paired, passive, original, ruff, pyright, format, shell_syntax, identity, vineyard_identity_19]
passed_local_jobs: *checks
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: &local not_applicable_personal_pilot
ci_executed_sha: *local
ci_executed_ref: *local
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: *local
acceptance_gate_inventory: []
github_run_urls: []
pr_head_sha: *local
pr_base_sha: *local
merge_base_sha: *local
required_checks_green: *local
```

Next action: None for local recovery. Paid grading belongs to the operator.
