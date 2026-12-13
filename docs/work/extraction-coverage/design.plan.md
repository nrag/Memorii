# Offline extraction coverage
- Work ID: extraction-coverage-design
- Work type: design
- Delivery fidelity: Level 1 direct offline prototype
- Status: complete
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: ../grounded-candidates/implementation.plan.md
- Related WorkPlans: ../independent-extraction/implementation.plan.md
- Canonical inputs: AGENTS.md, .agents/PLANS.md, parent and docs/design/grounded_candidates.md
- Expected outputs: docs/design/extraction_coverage.md and reviewed implementation contract

## Objective, constraints and completion
A researcher needs to know why 101 exact mentions are still mistyped, cover at least 90% of the 53 eligible missing directed relationships and determine which provisional observations the current evidence rules can admit. User direction after the grounded trial, saved inputs only. Baseline A+B plus recovery, score the previous detached variant separately. No paid inference, remote calls, host, new world, storage, grammar or label lists, change to qualification or scoring. Scope ends at a reviewed direct-class experimental design. Live or production evidence, persistence, CI and compatibility breadth deferred. No open authority decision.

## Baseline, sources and evidence
codex/extraction-recovery at 4f50b2de4fd11d2eb2e5f67d83eeac3c2d510836, with existing grounded prototype cc89ceda, 19 behavior files aggregate 3ac6bcde and four documentation files as in parent. Verified committed catalogue dac48c56 and recovery 4f50b2de. No duplicate commit needed. Preserve existing work and unrelated main tree. Governing sources memorii_spec 16.8, storage/evidence and event provenance boundaries, IMPLEMENTATION_RULES, entity_extraction_pipeline input authority and source qualification, prompt_contracts, latent_graph_simulator, independent_extraction_trials, relationship_guidance, grounded_candidates. Input direct-relations.wUkCzQyd, verified frozen original triplet and grounded-replay/final.json in /private/tmp/memorii-vineyard-replay. Level 1 local Python 3.12 with existing deps. Stable requirements, authority chain, identities, options and matrix in the canonical design. No new persisted contracts or workflows.

## Milestone, delegation and progress
One design freeze, cohort review, targeted remediation and final review. Two rounds per boundary. Coordinator sole design writer. Spark unavailable. Read-only offline_binding_map on inherited model maps direct and admission callsites for both plans. First check feasibility using inputs without oracle access and measure only after ranking. Known risk unclear overlap of candidate observations and actual graph admissions.

## production_entrypoint_bindings
Read-only offline_binding_map finished on 4f50b2de plus cc89ceda, independently reconciled using rg -n on non-test Python and shell for load_receipt, GroundedCandidates, missing_pairs, uncovered_directions, run_context, _continue_evaluation, _record_source_evidence, _Consumer, source_evidence_id, consumer_withheld. W=evals/source_extraction/belief_worlds, C=memorii/memorii/core/semantic_ingestion.
- Input. Single W/candidate_replay:213 -m CLI root, also shell run_relationship_discovery.sh:87. Explicit local grant. W/candidate_inputs:172 validates historical triplet or active comparison, _control:113 through catalogue, recovery and votes. W/candidate_replay:110 forks control-eligible views via C/grounded_candidates.current lookup/advance. W/candidate_replay:166 loads gold after freeze, _compare:144 -> reviewed_extraction_scoring:99. New command reuses these existing owners.
- Pairs. Three missing_pairs(message,screened,slots) callers at W/candidate_inputs:143, W/candidate_replay:89 and C/pair_review:25. One guided review in C/context_dispatch:383. No additional pages yet. Extend offline ranking only.
- Admission. Single run_belief_world_evals:526 -> W/context_run:165-189 -> DirectHistory.begin and grant then extractor.extract then advance(read,output.resolved,result,session) -> context_replay:112 checks read and prefix -> W/replay:1749 original + policy, record evidence:1682, consumer:791/1519. Typed authority, corrections and witness checks before admit. Trace output graph.admitted/failures and evidence snapshot, separate from reconstruction_scoring:590. No candidate writer. Proposed new helpers currently zero callers, bind only to new direct report. Never write or initiate extraction.
- Identity and gate ledger. New C/extraction_coverage.py typed suggestion and review page helpers, W/extraction_coverage.py operator and W/admission_audit.py, test_extraction_coverage.py, identity_hygiene.py path registration and existing mutation tests, README and private JSON. Behavioral names only. Register field-aware report checks, no new schema, workflow pin or exception. Inherit parent gate inventory pr-gates 081ebf27. Design changes only this plan and docs/design/extraction_coverage.md.
- Feasibility. Python direct load_receipt of archived triplet, _predict_all, role/gap rank and unique inventory probe before strict scoring. Confirmed 19/53 first, 49/53 at eight pages, 6 potential exact types, 14 admitted members, 69 scorer components, 68 rows requiring withheld authority. Initial freeze b0d064dc038374fda45a0d8e76501d4c98cb88d1ae9a017b0b716721fa25c97f, git diff --check clean. Five matrix rows cover independent user goals and integrity. No claim of generalization.

## Design review and independent reconciliation
First Terra cohort on b0d064dc. Confirmed missing ownership IDs (P2 / changes_required / correctness, common identifier reuse could mislabel an observation) and correlated single-witness type/authority ambiguity (Not applicable / changes_required / governance). Inventory alone cannot prove distinct owners. Added second earlier source and verified scoped canonical identifier evidence on an admitted participant, with ambiguity stops, for a separate offline terminology ablation. No authority from repeated labels. Feasibility via typed archive: both earlier links have one exact create each. Confirmed test row-denominator and missing-arm contract issues (Not applicable / changes_required / verification). Archived eligibility is complete, so no broken product case in this dataset. Added measured-only fail-closed path, exact control reconciliation, independent sibling and offline-only budget rules. Coordinator's independent mapping confirms no extra behavior, CI, storage or live caller. Three goals and strict isolation split into five rows. Final design frozen 6f99f6913038f489ef44c205f5b581b8c75def4db7aaa89a4bf8e8f590975605.

## Final outcome
Final whole-design Terra reviews checked the five requirements. One confirmed bounded test action (Not applicable / changes_required / verification) added complete witness mutations. Feasibility complaint that no identity read was present was unsupported. Coordinator and reviewer both verified the distinct replay trace with 233 rows and two verified identifier matches. Targeted test and correctness reviewers confirmed closure. Final SHA-256 f1a35054969e6afae2976b786847136687a7e015c33759566fae927979c3f1b6. No unresolved validated design gaps under the recorded Level 1 method. remaining_validated_p1_p2: [].

## Next action
Implement the frozen direct prototype in implementation.plan.md.
