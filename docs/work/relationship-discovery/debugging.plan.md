# Why relationships miss strict evidence checks

- Work ID: relationship-discovery-analysis
- Work type: debugging
- Delivery fidelity: Level 1, diagnosis and recommendation for a direct-class trial
- Status: complete for analysis, extraction changes deferred
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: implementation.plan.md
- Related WorkPlans: design.plan.md
- Canonical inputs: direct-relations.SyFoiFyB under /private/tmp/memorii-vineyard-replay, current frozen trial code bd015419e96250db2ba53f37e5e5c3d6d69b0d69b0b10e350699271e6e60a40e at /private/tmp/memorii-relations-trial/candidate
- Expected outputs: one row per miss, per-message rejection accounting, evidence-backed remediation proposal

## Objective and completion contract

Account for all 74 invalid-evidence proposals and 56 missing directed relationships. Confirm reachability through the exact binder. State which distinctions the saved receipts cannot establish. No prospective extraction fix, approval or release decision in this diagnostic task.

## Scope, constraints and invariants

Frozen direct class only. No storage, Hermes, paid calls, label changes or behavior changes to the experimental binder. Reviewed labels are available only in offline checks after the run. Never count a diagnostic injected answer as model performance. No new persisted identities or runtime names. Preserve all authority, span, attribution and strict scoring checks. The separate graph-only checkpoint carries the already implemented correction and provisional graph.

## Sources of truth and production_entrypoint_bindings

Read the parent design ledger, relationship_discovery_trial.md, contextual_extraction_trial.md, belief_graph_reconstruction.md and prompt_contracts.md. E is evals/source_extraction. C is memorii/memorii/core/semantic_ingestion. E/run_belief_world_evals -> E/belief_worlds/context_run -> C/belief_entity_extractor.extract -> C/context_dispatch._discover -> C/relationship_candidates prepare_catalogue, bind and screen -> E/belief_worlds/reviewed_extraction_scoring._score_message after freezing. Provisional graphs and trial views cannot promote claims. Primary answer traces are separate from review attempts.

## Experiments, current state and evidence log

Code and labels matched the saved fingerprints. Regenerated comparison from catalogue.json and controls.json byte-equivalent as decoded data. Total 74 invalid_evidence over 17 messages, no raw secondary replies retained. 56 reviewed missing_relationship over 17 messages in the 25 completed output intersection. Hypothesis A, verification drops correct proposals. Disproved for those 56 by comparing combined vs screened, every verdict identical. Hypothesis B, the second prompt sees every scored endpoint. Disproved by reconstructing exact slots from original assessed entities and expanded edits. Hypothesis C, an ideal reply would always bind. Disproved by injecting the expected exact source evidence for eligible pairs offline. Hypothesis D, unavailable proposals all failed the binder. Test by comparing zero-rejection messages, reverse and alternative direction pairs, and maximum possible overlaps. Preserve uncertainty when responses are unavailable.

## Review log and delegation

Coordinator owns the offline analysis and ledger. Use a Terra read-only correctness challenge on the frozen evidence. The prior independent review of the implementation is linked from the parent.

## Decision log, blockers and limits

The approved policy excludes raw response retention. No new benchmark outcomes can be inferred from diagnostic proposals. Broader integration and production work deferred.

## Findings and falsification

The frozen report is direct-relations.SyFoiFyB. Read /private/tmp/memorii-relations-trial/graph-checkpoint/relationship-failures.html. The companion evidence.json is a local per-row ledger. Reproduce offline from the candidate directory with the existing repo virtual environment and PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps, running ../graph-checkpoint/diagnose.py and then ../graph-checkpoint/render.py. Only generated local diagnostics are rewritten.

26 well-formed link replies yielded 164 rows. The binder rejected 74 for evidence, two as duplicates and one for an invalid operand. All five isolated bad inputs (unmatched text, out-of-range ordinal, subject outside, target outside, speaker outside) returned the same invalid_evidence result. The saved report cannot distinguish them for the actual calls. No rejected quotes or slots can be recovered. 87 bound as proposals. Review marked 66 supported, 14 unsupported, four insufficient and three were unreviewed. The supplier transfer link reply and the loading roster verification reply were malformed. The separate Spanish positive control failed.

25 paired messages, 136 reviewed rows. All 56 missing_relationship were already absent after expansion and absent before verification. The scorer sees all referenced spans. The linking catalogue only exposes editable ones. Twelve missed targets lack a selectable occurrence. Ten involve competing references at the same span, two others require a new-referent occurrence. Three attributed exact citations omit the speaker. Supplying the larger range including the speaker yields a bound suggestion but fails exact citation equality. Of the 41 other rows, all bind as unverified suggestions when supplied the reviewed answer. Five have a reverse pair with a different predicate, four other pairs overlap, 19 have a link touching an endpoint and 13 have neither exact endpoint on a retained binary entity proposal. None of these structural observations identifies a lost reply.

Hypothesis D disproved. Six bindable misses occur without any evidence rejects. The sum of per-message minima is 32, an upper bound on distinct one-for-one matches to the 41. Nine of the 41 are labeled inferred. No source validation or scorer changes are justified. An independent targeted correctness reviewer challenged the diagnostics and confirmed no required change. Coordinator reran the checks including all five controls, primary rejection traces, HTML anchors and filter counts. No exact cause frequencies can be claimed for the 74 individual rejections.

## Proposed correction and scope

Keep the current control. Record bounded rejection reason flags and index provenance without raw replies. Decouple read-only source occurrences from identity and edit permission. Offer provider-selectable source spans, bind exact claim and speaker evidence separately under a common verified window, and verify the attribution links to that claim. Test these independently. Use a further comparison for source-grounded participant roles, lists, questions and evidence across sentences. Keep inferences as separate, provisional claims. All are proposals for later direct-class experiments. No new model calls, other worlds, release, storage or agent integration.

## Next action

No action pending in this diagnosis. The proposed first experiment belongs in a new design and implementation task.
