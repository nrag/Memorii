# Memory contribution in a constrained transcript
- Work ID: memory-contribution
- Work type: testing
- Delivery fidelity: Level 1 local direct pilot, synthetic observations only
- Status: completed for the Level 1 prototype
- Coordinator: primary agent, sole writer and timing owner
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: world-attention.plan.md
- Related WorkPlans: attention-timing.plan.md, memory-comparison.plan.md
- Canonical inputs: world-live.y0picv41, attention-live.99l3uee7 and memory-live.w4ue_rpn under /private/tmp/memorii-vineyard-replay, plus the two pinned source files
- Expected outputs: private saved audit, controlled tests, live operator command and report

## Objective and completion contract
Reproduce evaluation failures first, replace subjective aggregate grades with deterministic scoped evidence and action decisions. Isolate raw versus one and three perspectives, independently generated versus world-generated intentions, a content / timing factorial, and the same request after contrasting histories. Preserve all 27 source messages. Evidence for new reader behavior requires the operator's live run.

## Scope, constraints and sources
AGENTS.md, .agents/PLANS.md, design-tests, world_interpretation, memorii_spec, prompt_contracts, latent_graph_simulator, semantic_temporal_retrieval, local YAML owners. Base bc2816c13d0e582e589efd4fb616e02b74f8dc76 in extraction-recovery. Preserve dirty research, production and all prior controls. No unrelated edits, writes to product memory, CI, Hermes, keys, remote or paid execution. Separate diagnostic inputs from hidden scoring, use only prefix-visible records. No production entrypoint or deployment. Production gates and multi-world inference are out of scope.

## Test portfolio, equivalence and failure matrix
The only new opt-in gate is bash evals/source_extraction/run_vineyard_pilot.sh --compare-retention. No automated job, collected unit or timing inventory change. Budget 30 s on the shared Python 3.12 venv. Existing --compare-worlds retains all its tests. CLI and report contract exercise through controlled OpenRouter transport. Read .github/workflows/pr-gates.yml for the repository identity check.
- Timing, eligibility, content and attribution use fixed answer keys after sealing. Reject wrong sign, false completion, ungrounded values, unsupported or unavailable quotes, repeated and stale decisions. Compare old clock claims to source datetimes and identical control votes.
- Input identity and archive checks require matching original scripts, sealed responses and registered wire digests for reused requests. Never substitute a baseline answer for a new request.
- Retrieval and intentions use shared windows and independent reader calls. Measure before/after exact source lookup. Counterfactual histories cannot reuse the original snapshot after divergence.
- Factorial varies evidence and scheduling independently. Keep diagnostic timing out of ordinary inputs. Cover withheld and restored sources, wrong branch, negative controls, abstentions, duplicate evidence, retry and digest-bound resume.
- Timing, counts, identity and local artifact ownership remain with coordinator. Single author for all overlapping changes. Targeted independent correctness and test review after freeze.

## Progress, evidence, delegation, scope and decisions
The original pilot and all untracked experiment files predate this change. Saved control analysis found 10/21 verdict changes. Affected boundaries are local prompt contracts, source projection, direct runner, deterministic measurement, launcher, docs and offline checks. The new protocol requires fresh typed replies. No historical prompt is changed. No public/persisted schemas, generated package, production write/read, or release identity is involved. Existing live trial is never a synthetic fixture pass.

## Offline milestones
- Replayed 77 prior operations from 56 saved responses. Exact payload checks and scripted, pinned control comparisons confirmed six and four changed judgments and three credited clock failures. New key controls reject label, subject, state, hidden source, branch, duplicate, timing and literal mutations.
- Freeze the source windows, 30 recall opportunities, four intervention families and 22 archived writes. Variable supplemental token counts are reported. Full transcript controls cover recall, unsolicited attention and the identical question. No claim of equal token spend or one independent trial per check.
- The offline launcher exercised the full 198 cells and a resume through local serialized responses. Actual quality requires the separate operator run.

## Review, blockers and limits
Fresh accuracy is unknown. Do not infer significance from correlated checkpoints. The controlled saved audit is /private/tmp/memorii-vineyard-replay/retention-offline.ygcjoasp/replay.json. No provider calls. Source coverage independent of response quality was 28/30 ranked, 7/30 recent and 30/30 full. No total-token equality claim.

Review of the frozen c06e5e0e candidate and bounded delta on 0c7f877f by independent correctness and test reviewers, with the coordinator as sole writer. Confirmed tier 1 P2 / changes_required / verification. An E-42 subject could pass an E-41 question. Reproduced with correct supporting evidence. The scope check and regression now require E-41. Two tier 1 Not applicable / changes_required / verification gaps were confirmed. Removing all supplemental data still passed, and the former checks derived their own answer keys. Added serialized projection, independent option controls and a successful recovered answer with paired win. Mutations to remove notes and change a key failed on the final candidate. Both reviewers verified their deltas. No unresolved findings.

## Revision-bound closure
The digest uses shasum -a 256 on the sorted retention Python files, recall and triage YAML, pilot README and launcher, piped to shasum -a 256 in evals/source_extraction. The local plan is excluded. No PR or CI topology change is in scope for this opt-in research pilot.
```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 0c7f877f87bf74b7489d0af32db48cd5e314932e3288256f292ab57a8e55237c
tested_revision: 0c7f877f87bf74b7489d0af32db48cd5e314932e3288256f292ab57a8e55237c
tested_tree_digest: 0c7f877f87bf74b7489d0af32db48cd5e314932e3288256f292ab57a8e55237c
tree_state: local uncommitted pilot on extraction-recovery
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [launcher, retention, previous_worlds, ruff, pyright, vineyard_identity_tests, identity_scan]
passed_local_jobs: [launcher, retention, previous_worlds, ruff, pyright, vineyard_identity_tests, identity_scan]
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
acceptance_gate_inventory: [local_offline_only]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: not_applicable
required_checks_green: not_applicable
```
Runtime on the shared Python venv was 2.096 seconds, within the 30 second offline budget. All seven new files passed Ruff, formatter and Pyright. The 19 Vineyard identity tests and repository scan passed. The existing comparison also passed offline. The local controlled pilot is the only owner of this new evidence. There is no new CI budget or required job. Live quality and agent behavior are outside this closure.

## Next action
Operator may run the direct --compare-retention --live comparison. No further work is required for the offline prototype.

See [retention recovery](retention-recovery.plan.md) for the subsequent interrupted-run fix and offline evidence.
