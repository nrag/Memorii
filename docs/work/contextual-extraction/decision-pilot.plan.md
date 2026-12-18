# Vineyard decisions with evolving context

- Work ID: decision-pilot
- Work type: testing
- Delivery fidelity: Level 1, opt-in synthetic research
- Status: complete
- Coordinator: main thread, sole writer
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: None
- Related WorkPlans: world-interpretation.plan.md
- Canonical inputs: reviewed training transcript, alternate job card and the manual decision pilot
- Expected outputs: local runner, paired evidence, private comparison report and offline checks

## Objective and completion contract

Compare raw messages, one evolving model and several evolving models on reconstruction, prediction, surprise detection, belief revision, counterfactual reasoning and proactivity. Hold evidence and decision prompts fixed. Ship one local command after transport and scoring checks without paid requests. No product changes, graph scoring changes, other worlds, held-out data, CI, agents, training or deployment.

## Sources, inventory and scope

Read the repository guide, plans, design-tests, memorii_spec, world_interpretation, prompt_contracts and latent_graph_simulator. The existing manual pilot uses static notes and four cuts. Retain its prompts and human scorecard. The new isolated comparison reuses the direct extraction gateway, registered prompt rendering, immutable training messages and separate alternate ending. Production entrypoint bindings are out of scope. Baseline bc2816c1, pre-existing edits and untracked research files left outside this operation.

## Portfolio and failure matrix

| Contract | Owner | Failure signal |
| --- | --- | --- |
| Prefix, conditional forks and independent update history | Offline pilot checks | Future leak, self-grading, foreign notes, cross-branch contamination |
| Paired behavior | Local scoring checks | Wrong or unsupported choices, unjustified alerts and stale beliefs receive credit |
| Direct Luna | Controlled gateway exercise | Wrong model, invalid response, budget overrun, incomplete run shown as complete |

## Topology, cost and gate changes

Opt-in local research only, no existing CI owner or suite replaced. No production tests, fixtures, timers, workflows or packaged registries change. One writer. Controlled checks before review. Explicit live opt-in belongs to the user.

## Progress and evidence

Located the four manual prompts and two preparation prompts, the two source files and the shared OpenRouter client. No network calls required for development.

## Decision, change and evidence ledger

The opt-in launcher and decision_pilot package belong only to this testing operation. The temporary manual guide now links to the launcher. All old comparisons and user edits are retained. Existing workflows have no job for this personal pilot. No new CI job, gate, deployment surface, production schema, prompt registration or data authority is introduced. The separate pilot YAML is registered locally with the canonical renderer. The immutable training hashes in cases.py bind the source. The provenance chain is records, rendered requests, isolated receipts, scores and comparison documents.

Baseline had zero automated pilot requests. One offline command now exercises 21 simulated requests through the direct client, four failure controls and six score families. The single owner is bash evals/source_extraction/run_vineyard_pilot.sh, with a ten-second local target. Result 1.30 seconds, isolated fake HTTP, no paid calls. Ruff passed. The live run is separate, 21 calls maximum, timeout 80 s per request, no retry. No production callers in scope. High-risk mutations exercise incorrect ordering, cross-ending evidence, missing forecasts, duplicate reminders, missing costs and wrong model routes. The training scenario and local timestamp fork define the evidence. Relocation, durable migration, production authorization, CI shards, provider success and held-out transfer are deferred.

## Review record

Freeze at bc2816c1 plus the new launcher, six Python files and three prompt YAML files, sorted by shell pattern and hashed with shasum -a 256 twice, aggregate 84b4c2aa220d28b21a5fff5950c13e636b3b12e8bef3de75856bc6eebc1f3edc. Existing modified files statement_extraction_trial.md, extraction README, object_comparison.py, identity_hygiene.py and untracked prior work explicitly excluded. Main writer owns implementation and local timings. Independent read-only reviewers check the frozen contract and evidence.

Read-only review found three confirmed defects. Live abbreviations were accepted (P2, changes_required, runtime). The checks derived the expected view count from the observed payload, and the danger flag missed two ungrounded clearance responses (both Not applicable, changes_required, verification). Corrected all three. Also took the follow-up to prove cumulative stopping at exactly fifty cents, per-arm charges and a missing forecast. No product path affected.

## Closure

2026-12-15. The corrected aggregate on bc2816c13d0e582e589efd4fb616e02b74f8dc76 is c6fb86037d6e7ec2167935e5521c8ed663dfa55974ababf5995743951b30342b. Both review delegates used the inherited model read-only. The test reviewer verified explicit flags, independently expected context history and cumulative cost accounting. The correctness reviewer verified all five premature-clearance choices. Both delta reviews closed without residuals. Main thread verified the complete offline check in 1.34 s, including 21 controlled requests and four separate negative scenarios, cross-directory execution, rejection of abbreviated flags, Ruff, Pyright, the repository identity gate and six negative plus three positive stage identity probes. An additional injected 429 on attempt nine preserved partial receipts without a score. No new CI owner, workflow, shipped component or public contract. No live execution or provider claim. The user runs the optional paid comparison. All pre-existing work remains separate.

- remaining_validated_p1_p2: []
- production_entrypoint_bindings: []
- Next action: None. Local research kit delivered.

Subsequent live incident tracked separately in [note recovery](decision-pilot-recovery.plan.md).
