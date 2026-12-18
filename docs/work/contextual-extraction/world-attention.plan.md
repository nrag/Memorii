# World-conditioned attention comparison

- Work ID: world-attention
- Work type: testing
- Delivery fidelity: Level 1 direct pilot. Isolated synthetic trial only.
- Status: complete for local pilot and handoff
- Coordinator: primary agent, sole writer and timing owner
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: attention-timing.plan.md
- Related WorkPlans: grading-recovery.plan.md, monitor-recovery.plan.md
- Canonical inputs: memory-live.w4ue_rpn/comparison.json under /private/tmp/memorii-vineyard-replay, SHA256 2d8d04e80d27b19ef4c6e441ef5c9833aa766d1e0e04902d3c4be047ac2822f1
- Expected outputs: offline evidence and one direct command for the operator's live trial

## Objective and completion contract

Test world-generated expectations, reconciliation and subsequent outcome feedback cumulatively against the two saved controls. All 25 common records and two isolated endings must reach the correct writers. Evaluate intermediate stages and all eight final probes. Do not claim live gains from controlled results. No Hermes, production, other worlds, storage, CI or live operator work by agent.

## Sources, scope and decision log

AGENTS.md, .agents/PLANS.md, design-tests, world_interpretation, prompt_contracts, latent_graph_simulator and existing pilot. Preserve the direct pilot's exceptional local registered YAML ownership and local sources. Baselines reuse pinned outputs with matching input requests. Regrade sealed candidates together. Frozen views and shared clock ensure comparison. No scenario labels in generators. Current checkout bc2816c13d0e582e589efd4fb616e02b74f8dc76, pre-existing research files and unrelated work preserved.

## Test portfolio, equivalence and failure matrix

| Contract | Canonical direct path and owner | Failure signal |
| --- | --- | --- |
| Saved replay | local archive replay | changed digest, control wire, clock or source |
| Generation | direct writer and activity validator | lost world context, unsupported update, invalid attribution or forecast |
| Reconciliation | dependent work and evidence validation | missing prerequisite, erroneous closure, cross-branch leakage |
| Outcomes | feedback to next writer | self-grading, future, forwarded or unsupported feedback, lost branch |
| Measurement | controlled gateway through sealed grading | leaked references, unequal readers, collapsed stages or silent failures |

## Suite topology, asset inventory, retention and gate change log

Use the same opt-in run_vineyard_pilot.sh and registered local prompts. Local trial fixtures are outside packages. Existing passive, memory and recovery checks retained. No additions to PR jobs, unit collection, timing shards or workflow matrix. Read .github/workflows/pr-gates.yml for identity gate. New local --compare-worlds suite target 15 s. No migration, concurrency or production entrypoint. Rerun saved evidence and malformed-response cases. Independent correctness and test review after candidate freeze. No higher-level acceptance claim.

## Progress and evidence

Baseline --compare-memory passed in 5.53s. Reproduced 39 and 57 earlier requests, 27 sources, eight checkpoints, five readers, timing and interrupted monitor checks. Latest signed snapshot has completed release and empty staging prerequisite. The prior model judge credited incorrect time calculations. Preserve original grades, report clock and evidence checks separately.

## Review, blockers and limits

No external trials in scope. A model's semantic judgments remain provisional even with exact excerpts. The historical comparison has no responses for these new prompts.

## Candidate freeze and review packet

Root bc2816c13d0e582e589efd4fb616e02b74f8dc76. Dirty candidate digest 1a98deebe39002d98b571ba4f3a49c7f31295d9aec65ead3a9c96f55f40a0dd2 from shasum -a 256 over ordered decision_pilot/world_*.py, run.py, prompts/decision_{derive,inspect,outcome,reconcile}/v1.yaml, ../run_vineyard_pilot.sh and README.md using repo-relative paths then shasum -a 256 of that listing. Frozen for correctness and test review. Primary agent owns edits, timings, verification and evidence. Reviewers read only. Local prototype has no production entrypoint, migration or CI topology change. Unrelated files out of scope.

All listed new surfaces map to bash evals/source_extraction/run_vineyard_pilot.sh --compare-worlds. Initial controlled gate 1.89 s, Ruff, formatting, Pyright and shell syntax green. Replayed 24 matched requests. Rejected monitor twice and exercised its digest-bound continuation. Rejected reused feedback, unsupported closure, bad source and altered branch. Saved Combined misses trigger and signature propagation. Controlled corrections test the boundary only. A digest beginning with a field-reserved prefix first caused a report save failure. Store responses with receipts and retain hashes as values. Existing runner retains its old evaluation storage hook. Operator owns model calls, which remain outstanding by request.

## Review and delta freeze

Correction to the initial freeze record. The saved customer notification was valid. Record 11 is itself a customer text replying to record 9, with record 13 confirming the thread. The earlier rehearsal and trigger interpretation are superseded. Use world-offline.yj7paext/replay.json for the final candidate.

The independent spec and correctness reviews both identified missing prior perspective identity for feedback. Confirmed P2 runtime behavior on the outcome path, duplicate spec verification finding. Pass prior perspectives and scoped history into the outcome writer, prior names and attribution into the grader. Two additional confirmed P2 changes_required on the generated closure and quiet controls. Reject dependent closure without evidence in generation too. Verify customer thread and internal-message counterexample separately. Independent test review confirmed two changes_required verification findings (priority not applicable) on wire discrimination and inspection results. Compare request hashes to actual writer batches, feedback, projected records and clocks. Distinguish unsupported inspection votes and pre/post snapshots. Controlled feedback now changes a downstream forecast. The repeated-feedback test must use that arm’s own forecast.

Frozen delta b2c1792b0fe77c98dfedf9d0d623c42f63b54a16b111efd35ee14167b11fd8b8 using the same command. Local --compare-worlds 1.78 s, seven-file Ruff and Pyright clean. No production changes.

## Verification and outcome

Correctness and test delta reviews independently closed all findings, including the duplicate spec concern. New trial owner world_trial.py uses world_reference.py for pinned controls, world_contracts.py and local prompts for the four new requests, world_activities.py for state, world_measure.py for the isolated post-seal review, world_checks.py for controlled evidence. The opt-in shell route, README and run.py receipt hook are the only other pilot edits. No files removed. The pre-existing modified research and identity files remain separately owned.

At the reviewed delta, the controlled on-disk rerun round-tripped JSON and rendered Markdown in 5.50 s. It exercised 24 logical monitor reads, 18 generation, 12 reconciliation, four outcomes, ten intermediate inspections and eight alert batches. Repeated requests reused simulated responses. This does not measure live performance. The 16 saved control responses match their exact monitor requests. Combined passes 17/18 repeated evidence checks across the eight clocks. Its missed signature binding is corrected in the controlled linked update with staging still unconfirmed. The 18 checks are correlated and do not score prose or evidence recall.

Existing shell modes --compare-memory, --attention and default passed in 5.19, 1.18 and 1.14 s respectively. Shared Python 3.12 via the main checkout virtual environment. python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json passed in 6.31 s. python -m pytest -q -p no:cacheprovider memorii/tests/unit/tools/test_identity_hygiene.py -k vineyard passed 19 cases. Shell syntax and absolute-path --help passed. Ruff check and format --check, Pyright on world_*.py and run.py passed. No added jobs, changed packages, product storage, agent, PR or release tests. Time and authority ownership remain local.

```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: &freeze b2c1792b0fe77c98dfedf9d0d623c42f63b54a16b111efd35ee14167b11fd8b8
tested_revision: *freeze
tested_tree_digest: *freeze
tree_state: scoped local research worktree
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: &checks [world_comparison, report_round_trip, paired, passive, original, identity, vineyard_identity_19, lint, format, pyright, syntax]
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

## Next action

Operator runs bash evals/source_extraction/run_vineyard_pilot.sh --compare-worlds --live for the first model evidence.
