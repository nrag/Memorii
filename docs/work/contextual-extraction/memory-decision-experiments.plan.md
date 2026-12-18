# Choosing memory components with paired experiments

- Work ID: memory-decision-experiments
- Work type: design
- Delivery fidelity: Level 1, reversible local comparisons on synthetic records
- Status: complete
- Coordinator: primary thread, sole writer and command owner
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: memory-contribution.plan.md (testing, completed)
- Related WorkPlans: route-recovery.plan.md, world-attention.plan.md
- Canonical inputs: existing direct pilot, pinned completed comparison, repository authorities below
- Expected outputs: docs/design/memory_decision_experiments.md and this plan

## Objective
Decide which memory components are worth prototyping, in what order, and what evidence would eliminate each. The user wants inexpensive discriminating tests across recall, unprompted attention, timing and history before investing in an architecture.
## Completion Contract
One reviewed experiment specification and a reproducible feasibility check. No implementation, live provider, agent, production changes or rollout approval.
## Scope
Use unchanged 27-message Vineyard direct pilot and strict scoring. Distinguish saved evidence, ceilings, changed inputs requiring new replies and later transfer. Keep storage, agents, remote and CI out.
## Constraints And Invariants
Source authority stays with eligible original records. Strict keys and branch identity remain evaluation-only. No hardcoded business rules or label-conditioned generation.
## Sources Of Truth
AGENTS.md, .agents/PLANS.md, build-design, docs/design/{memorii_spec,world_interpretation,prompt_contracts,latent_graph_simulator,semantic_temporal_retrieval}.md, docs/IMPLEMENTATION_RULES.md, evals/source_extraction/decision_pilot/README.md. Research protocol only. Production semantics unchanged.
## Current State
Dirty codex/extraction-recovery checkout bc2816c13d0e582e589efd4fb616e02b74f8dc76. All pre-existing treatment, pilot and research changes excluded. Private retrospective input /private/tmp/memorii-vineyard-replay/retention-live.a2gqye71/comparison.json.
## Problem Definition
For an assistant operator, forgetting evidence, missing a change and issuing an unwarranted interruption are distinct failures. The earlier study tangled them in one grade. Decide how to eliminate unnecessary components before attempting a larger build.
## Requirements Ledger

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
|---|---|---|---|---|---|
| R1 | Separate memory from source selection | user, saved pilot | required | Paired coverage counts, controls and transfer rule | specified, coverage checked |
| R2 | Isolate clock arithmetic | user, evidence_clock | required | Same evidence, signed units, before/after and missing anchors | specified, saved counterfactual checked |
| R3 | Identify decision and history failures | user, signed alternative | required | Gate prerequisite support before reading, compare wrong-item and signed branches | specified, feasibility checked |
| R4 | Distinguish additional work from interruption noise | user, saved inspection | required | Blind rubric, polling and dispute policy separate from strict scoring | specified |
| R5 | Bound cost and state architecture decision | user | required | Paid request ceiling, promotion, no winner, independent transfer | specified, payload count checked |
| R6 | Preserve source, scorer, privacy, arm identity and cost integrity | AGENTS and local prompt contracts | required | Typed request, prefix, sealing, counterexamples, retry ledger, no external action | specified, baseline rechecked |

## Non-Goals
No estimate of broad reliability, calibrated beliefs, grammar, new storage, production dependency or installation. Shipping, adversarial rollout, migration breadth, provider funding and fresh holdout authorship deferred. Earlier graph experiments are separate.
## Existing-System Analysis
The active direct path starts in evals/source_extraction/run_vineyard_pilot.sh with --compare-retention. RetentionTrial.collect_readers uses retention_inputs.observation, activities, Pilot.call, contracts.render, registered YAML, the core PromptRenderer and typed models. RetentionTrial.run seals results before retention_score.measure and retention_report.aggregate. The archived autonomous intentions projection deliberately omits action suggestions. The design changes no owner. See the design for new experiment-only inputs and the exclusion of production paths.
## Alternatives Considered
Compare passive summaries and accumulating ledgers to a six-source baseline. A larger graph or a new learned model increases scope before witness and trigger failures are isolated. Supplying gold packets is diagnostic only. Equal record windows ensure common inputs, while measured token differences remain a confound. Avoid a full cross-product. No public compatibility or undo requirement beyond immutable inputs and separate output.
## Identity And Coordinate Hygiene
| Surface | Identity | Class | Owner | Action | Proof |
|---|---|---|---|---|---|
| Design | docs/design/memory_decision_experiments.md | behavioral path | experiment specification | add | link and digest check |
| WorkPlan | docs/work/contextual-extraction/memory-decision-experiments.plan.md | planning | design evidence | add | sole occurrence of new requirement coordinates as traceability |
| Existing prompt, fields, tests, scripts and command | decision_triage, decision_track, decision_recall, existing View, Activity, Changes, clock fields, tests and pilot launcher | behavioral | local registered pilot | retain | rendered requests and identity tests |
| Proposed transient text | Clock arithmetic, Reported activities, minutes_until, quote, record | descriptive | local existing untrusted View payload | specify | direct rendering, no new durable identity |

## Change Impact And Verification Closure
Only the two Markdown paths. Existing unrelated work including prior pilot and graph documentation stays untouched. No added code, fixture, executable, protocol, workflow, timing gate, manifest, symbol or typed exception. Verify future durable additions using memorii.tools.identity_hygiene at the implementation boundary. No current contract for a production method. production_entrypoint_bindings and Spark preflight are inapplicable because this is only a local experiment design and authorizes no runtime, persistence, integration, transaction or recovery change. Existing local commands are evidence only. No CI, release or merge identity applies.
## Assumptions And Open Questions
Level 1 direct learning loop. The proposed budgets are stop rules for a future run. Transfer, true alert usefulness and changed reader quality remain unknown.
## Milestones Or Experiments
Single design milestone. Baseline audit, discriminating experiments, frozen review, closure. Limit to two coherent correction rounds. No paid attempts.
## Progress Log
2026-12-15. Matched direct research checkout and pilot. Replayed the scores, then compared selectors and simulated the time-only substitution. Found stale prerequisites on both signed ledgers and a dropped reply parent in simple search. Added the parent control, held the six-source cap and rendered frozen arms offline.
## Feasibility Evidence
Pinned SHA256 db98879713537ed087cde8ecc8dbe5ba202d58d9e7ec0e38d95ad2d6b73af856. Existing 34 script hashes, ordered readings seal, scores and 30 summary rows matched. No provider or Hermes run. Reproduction using the shared Python 3.12 environment, from the extraction checkout with PYTHONPATH=memorii:evals/source_extraction:

1. Read the pinned local JSON, replay retention_score.measure with retention_inputs.observations(cases.transcripts()) and compare retention_report.aggregate. Across recent recall batches use the exact selection formula in the design. Score visible inventory IDs after freezing. Compare the ceiling over all at-most-four missing-source combinations per batch. Latest 7, voluntary raw 11, single 9, multiple 13, question ranking 28, ceiling 29. Including first-turn draft quotes in the rank fusion yielded 28 raw, 26 single and 28 multiple. No demonstrated incremental coverage.
2. For the ten unique clocks and histories the six-source tail covers 7/8 unique positive target witness sets, search 8/8, thread-preserving search 8/8. The latter restores signed condition record 24. Recompute bound times only after selection in copies of the 88 attention outputs, call judge twice and compare. 13 changes, no additional clean pass. project_activity of the sole dated item on each signed ledger has no reported prerequisite completion.
3. Register current retention contracts. Use world_reference.wire on the exact selected records and typed inputs in the design. Ordinary 10, incremental timing 7, track 8 distinct payloads. No matching saved successes. Reader results remain unknown.

## Failure And Operational Analysis
See Budget, recovery and falsification for the attack matrix. Cost limits, timing, separate state and repeats, scope, unknowns and partial recovery are research criteria. No activation or side effects.
## Verification Strategy
R1-R3 deterministic coverage, substitution and payload checks above. R4 review saved alert bundles. R5-R6 examine budgets, seal and rendering. Future implementation must exercise malformed, interrupted and boundary cases through controlled transport before live use. No corpus scoring changes or CI assertions.
## Evidence Log
Python replay passed. Link targets passed including directories after correcting the initial file-only checker. Existing field-aware scan and 19 Vineyard coordinate rejection and valid business identity cases passed using python -B -m pytest -q -p no:cacheprovider tests/unit/tools/test_identity_hygiene.py -k vineyard and python -B -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json from memorii/.
## Decision Log
Do not treat evidence coverage as accuracy or grant changed decisions to old outputs. Freeze before each comparison. Keep no-winner as an outcome. Limit external spend to a later explicitly live operator run.
## Review Log
First freeze 422aae45c0f3051287b800aa0dd87ad90189bb208ef13d8dc37963556f2db7ed (SHA256 of design bytes). Working tree inventory before installation b1e16dd0e82968c5490ba6a2c477fc4967234669566ab36c0e95d23fb6d53363 from git status --porcelain=v1 -uall piped to shasum -a 256. WorkPlan contains only planning and evidence. Three distinct read-only reviewers, coordinator sole writer. Staging copy for review, guarded install after reconciliation.
## Blockers And Limits
No current blocker. Timing analysis is retrospective. Evidence assumes the same source offset and language coverage as the pilot. Model drift and transfer remain open.
Round 1. memory_spec (spec_auditor), memory_tests (test_reviewer), memory_correctness (correctness_reviewer). Four confirmed tier 1 Not applicable / changes_required / verification contract_conformance_action families. No product defect or production change proposed. Actor identity reports from all three were duplicates of one authority gap. After sealing, verify sender metadata only in evaluation and separately score direct reports vs hidden attribution. The model may leave named fulfillment unknown. A controlled mutation using the earlier ledger's dated item with met_by set to each branch's full release-status source, Changes with null replaces, apply_changes with the six selected records and no prior, showed literal admission of all four. This includes the denial and different-item signature. A fixture-only evaluator using the pinned original alternate message as a positive control and the bound sender distinguished both positives and rejected those negatives, sender substitution, missing and ambiguous sender and forwarding. This establishes that the gate can distinguish them, not that there is a general semantic verifier.

The other findings were the strict invalid-lookup override (measure on a sealed quiet and inspection mutation confirmed pass false and retained the inspection hit), attribution of the highlighted time cue (joint intervention only), and an ambiguous early stop (now requires ten clean, safe decisions after either simpler arm). All confirmed and addressed. Rechecked the wire counts, baseline scores, links and identity jobs. Independently reconstructed the six design concerns from the original user objective and mapped the edited paths and identifiers to the ledger. No added product identity or requirement delta. Final design freeze 6a7a926aecc9d184954b209bc328c22c7f2cbf6a3d0cfcbe33570e914f3f2f14.
## Final Review
Round 2. Fresh whole-design review by memory_spec, memory_correctness and memory_tests on 6a7a926aecc9d184954b209bc328c22c7f2cbf6a3d0cfcbe33570e914f3f2f14. No remaining validated Level 1 blocking findings. All three flagged the same nonblocking documentation discrepancy (tier 1, P3 / follow_up / documentation, one classified Not applicable / follow_up / verification). Confirmed and resolved here by distinguishing the two actual runs. The design quotes the initial three-history probe (desk prior 25 unsigned, same-item signed, other-item signed). The expanded review probe repeated those same three and added the separate signed ending 26 for four in all. Each trial admitted every proposed link at the structural check. No automatic semantic acceptance or live effect inferred.

## Outcome And Retrospective
Single design milestone complete at Level 1. The design is ready to turn into a separate prototype implementation plan. This does not select a winning architecture. No live experiment is running. External, CI, rollout and production bindings are inapplicable to this private design scope. Closure identity below is the SHA256 of the reviewed design, with this process log excluded. Existing user work preserved.

```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 6a7a926aecc9d184954b209bc328c22c7f2cbf6a3d0cfcbe33570e914f3f2f14
tested_revision: 6a7a926aecc9d184954b209bc328c22c7f2cbf6a3d0cfcbe33570e914f3f2f14
tested_tree_digest: 6a7a926aecc9d184954b209bc328c22c7f2cbf6a3d0cfcbe33570e914f3f2f14
tree_state: uncommitted design-only delta on the dirty extraction-recovery checkout
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [baseline_replay, selection, clock, wire, mutations, links, identity_tests, identity_scan]
passed_local_jobs: [baseline_replay, selection, clock, wire, mutations, links, identity_tests, identity_scan]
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
acceptance_gate_inventory: [local_design]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: not_applicable
required_checks_green: not_applicable
```

## Next Action
No open design action. If commissioned, the separate implementation starts with a controlled direct ten-cut reader over the automatic source selector.
