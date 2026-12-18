# Complete missing reader responses without replaying accepted answers
- Work type: debugging
- Work ID: reader-completion
- Parent: http-recovery.plan.md
- Level 1 direct pilot on 2026-12-15. Completed for offline recovery. Baseline bc2816c13d0e582e589efd4fb616e02b74f8dc76, dirty extraction-recovery surface 94efe68532296e789c9aa23cdb7c692ca236287a521de63e970d553f700b215f as defined by parent.

## Reproduction and diagnosis
In retention-live.q9_inweg/comparison.json under /private/tmp/memorii-vineyard-replay, digest 0296365cbe37f754f8fc6dcd731ce2649f250e281c9ae7c04bc8d8045a382e60, 217 accepted attempts, ten pending cells, 273 physical attempts and USD 0.08842813 spent. Last request matches raw recall at 25, second turn, previously 111, 112 and 113. Attempt 272 was a different deferred first turn. The prior resume guard accepted the file. A controlled opener producing a length finish on the first gap stopped the old runner at attempt 274 after replaying all 217 successes. With healthy replies it completed 198 cells after 18 simulated calls.
- Budget exhaustion disproved. 92 attempts remain. The last response reached 2400/2400, status incomplete. Its underlying finish reason was discarded, so length is likely and cannot be proved retrospectively. Explicit content filters must remain terminal.
- A higher token limit alone does not explain 45 invalid JSON responses. Maximum successful recall and triage lengths were 378 and 467. Repeated identical reads fail before scoring. The shared cross-model adapter strips real array bounds to prose. The provider cause is unobservable. Test native bounds as a separate opt-in recovery policy, with no change to original prompt text, provider, budget or local validity. No partial JSON recovery or invented answers.
- Source authority: AGENTS.md, debug-problem, .agents/PLANS.md, prompt_contracts, local README, pilot inputs, archive and parent recovery plans. OpenAI structured outputs docs at https://developers.openai.com/api/docs/guides/structured-outputs/ cover minItems and maxItems. Support on this exact route needs operator verification.
- Tier 1. Owner integrates the direct trial, shared diagnostic fields, documentation and proof. Worker length_checks owns length and filter regressions only. Preserve unrelated changes. No paid calls, key access, Hermes, storage or hosted CI. Two focused correction cycles.
## Candidate and results
- Frozen surface 6ec9741510699923546e9f41319c7d3b4bcfddb31f05b28f138babc3c24bcf8d per parent shasum command. Coordinator owns shared Endpoint payload method, finish reason, trial, README, bounds checks and acceptance. Disjoint worker length_checks wrote network-free length and filter regression checks. No scorer, YAML, archive, CLI launcher, production memory or prompt changes.
- Keep the 2400 token limit, cost and attempt ceilings. A newly reported length cutoff leaves a gap. A content filter or unknown cost stops. The CLI accepts --recover-readers only on pinned live resume. For previously missing reads use the original output schema with native array constraints and the number of questions already enforced in the validator, preserving the original prompt, source evidence and route. This is a mixed-format pilot. Mark the recovery strategy with separate original/physical request digests. Preserve strict scores and refuse to score missing cells. No provider messages in diagnostics.
- Real checkpoint and controlled replies with one simulated cutoff replayed 217 accepted attempts, preserved all 273 rows, sent 10 missing reads, 8 dependent lookups and one retry. It completed 198 cells and rendered both reports. Compared every changed wire to the matching original excluding response schema only. Three simulated length failures on one request produced no score, then 233 accepted results replayed for just two additional simulated sends. Explicit schema rejection stopped with a working ordinary format resume. No live accuracy or gateway support claim. Original partial file remains the rollback point.
- Installed script rehearsed 77 archived requests, 56 saved answers and 22 writes in retention-offline.heb9rnjg/replay.json. Rehearsal passed in 4.260 seconds. Launcher syntax, help, Pyright, Ruff, format and previous worlds checks passed.

## Verification and closure
On the same shared Mac venv as the previous plan, repeated the parent's acceptance commands with belief_worlds/extraction_openrouter.py in place of jury_openrouter.py for Ruff and Pyright. All passed including seven transport and direct comparison tests, 19 identity tests and the field-aware scan. git diff --check passed on the adapter. Surface digest and source checkpoint digest confirmed unchanged after tests. The original report has 188 filled cells and ten gaps (three recall, five attention, one diagnostic, one history). Eight of those may request a second turn. No summaries for the incomplete live run.
Frozen independent correctness_reviewer completion_correctness confirmed pending-only format selection and cache identity. Independent test_reviewer completion_proof confirmed delayed length recovery, strict stop conditions and alternate format replay. No blocking findings. The absent historic finish reason and actual live efficacy remain explicit limits. This scope does not include CI, release or live measurement.

```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 6ec9741510699923546e9f41319c7d3b4bcfddb31f05b28f138babc3c24bcf8d
tested_revision: 6ec9741510699923546e9f41319c7d3b4bcfddb31f05b28f138babc3c24bcf8d
tested_tree_digest: 6ec9741510699923546e9f41319c7d3b4bcfddb31f05b28f138babc3c24bcf8d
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
Operator may append --recover-readers to the pinned resume command for the q9_inweg partial file and enter a private key at the terminal.

Related follow-up in [Single structured reply](single-reply.plan.md).
