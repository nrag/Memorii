# Direct candidate graph design
- Work ID: grounded-candidates-design
- Work type: design
- Delivery fidelity: Level 1 direct class prototype
- Status: complete
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: None
- Related WorkPlans: ../independent-extraction/implementation.plan.md
- Canonical inputs: codex/extraction-recovery at 4f50b2de, direct-relations.wUkCzQyd
- Expected outputs: docs/design/grounded_candidates.md and direct entrypoint map

## Objective and completion contract
The user needs a queryable candidate graph, dynamically normalized vocabulary and explicit pair discovery. Keep the original catalogue plus eligible recovery as control. Require a reviewed, offline-first direct path with strict scoring. No remote calls during our work (future user opt-in profile only), host, writes, curated labels, grammar, changed authority or scorer.

## Evidence and current state
Clean extraction checkout. Main checkout including memory_accumulation_benchmark.md is unrelated. Under /private/tmp/memorii-vineyard-replay/direct-relations.wUkCzQyd the unmodified compare_relationships(experiments,controls) reproduced comparison.json exactly before edits. SHA256 in order 3388dc2496d8356d997c1a479bf8f87bdd941ae95fde15cb08d54fa70d02df35, c077aa215aa2eefac8da739af3cedd5bad1f592559dfd8d6a1add79f5298a3c9, dd485455c9659a6277f494b1a6e3765b671d85ef2ce0c65e7467350d239ab2ee. 26 screens, 1 recovery, 3 directed semantic matches, 1 exact citation, 0 exact qualified and 21/89 admitted. No claim of complete primary review.

## Next action
Implement the approved design in implementation.plan.md, frozen design 28289bd41f95fffca58dfcccda279c540fc2a5a8805053d8b7f8d185e1e00934 on 4f50b2de. Only this plan and docs/design/grounded_candidates.md are new.

## Design scope, assumptions, evidence and verification
Canonical design owns requirements Vocabulary, Pairs, Pair review, Beliefs and Integrity, expected behavior, alternatives, attack/acceptance matrix and operational boundaries. Sources are user request, AGENTS, PLANS, spec 16.8, storage and event separation, IMPLEMENTATION_RULES, prompt contracts, simulator isolation and linked trial designs. Level 1 only. Prototype feasibility verified via direct typed JSON reparse and prepare_refinement on 27 messages. Role-bearing statements, literal coordinates and control decisions are available. Rejected binding traces lack predicates by design. No reconstruction from those traces. No unknown external decisions. Two remediation rounds per boundary. Local Darwin Python 3.12, repository Linux 3.11 CI and rollout deferred.

## Changed surface, identity and production_entrypoint_bindings
Read-only inherited code mapper candidate_read_map (Spark unavailable) completed preflight on 4f50b2de, confirmed against source. One direct run_belief_world_evals._vineyard_extraction_report:526 calls context_run.run_context:176 -> BeliefAwareEntityExtractor.extract:645 -> ContextTrial.review:300 via ReviewClient(current) at extractor:681. DiscoverySession.begin_trial:133 and discovery.statement_selection:82 pin profile and processing, extractor:227 and :253 recheck egress over authorized prefix and snapshot. context_dispatch:365 -> experiment_review:59 screens or recovers only. context_run:185 advances original history. Old provisional:75 takes combined, not safe as screened control. New replay caller required, offline zero existing. load_vineyard:94 -> direct source envelopes. context_run:64 records detached fields, experiment_comparison:77 and guidance_comparison:82 validate receipts. DiscoverySession.freeze precedes scoring run_belief_world_evals:533-548. No production host binding. Prior independent-extraction/entrypoints.md gate inventory unchanged at pr-gates 081ebf27. No generated or workflow pins.
Behavioral IDs grounded, grounded_candidates, candidate_replay, relationship_pairs, grounded_comparison and corresponding test names. CLI and report roles limited to direct prototype. Register eval paths and core protocol in identity_hygiene and mutate field names against existing policy, leave quoted content alone. No new prompt, schema or fixture registrations. Review against scoped candidate only. Coordinator sole design writer.

## Review and decision log
Initial design 2c1deb18 inspected by three independent Terra reviewers. Correctness found no defect. Confirmed spec and duplicate test governance ambiguity, and test verification gap (both Not applicable, changes_required). Clarified fresh opt-in versus zero live calls now and added isolated pair and normalization scoring with explicit unavailable cohorts. Defined prefix agreement, orientation and alias rules. No new authority. Feasibility probe on all controls showed exact reconstructed catalogue coordinates and all 587 direct member evidence references matched their messages. 49 business and 21 other interpreted observations. No leakage from missing or unverified claims into truth. Final design freeze 28289bd41f95fffca58dfcccda279c540fc2a5a8805053d8b7f8d185e1e00934.

## Outcome
All three final Terra reviews on 28289bd4 found no remaining required changes. Coordinator reconstruction confirms three user objectives plus baseline and isolation matched by five matrix entries. Only local direct prototype approved. Historical pair responses unmeasured. remaining_validated_p1_p2: [].
