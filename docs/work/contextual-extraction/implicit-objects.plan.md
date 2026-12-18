# Implicit object interpretation and graph reconstruction

> Historical experiment. The runner, its tests and the related changes to shared files
> were archived locally after the trial. The commands below describe the original run.
> For the maintained retrieval comparison, see the [Vineyard replay](../../../evals/source_extraction/vineyard_replay/README.md).

- Work ID: implicit-objects
- Work type: implementation
- Delivery fidelity: Level 1, offline direct-class research
- Status: complete for offline Level 1
- Coordinator: main thread
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: relationship-review.plan.md
- Related WorkPlans: occurrence-population.plan.md, proposition-mapping.plan.md
- Canonical inputs: user-approved three hypotheses, docs/design/contextual_extraction.md, docs/design/memorii_spec.md, docs/design/latent_graph_simulator.md, docs/IMPLEMENTATION_RULES.md
- Expected outputs: opt-in offline comparison, graph measures, tests, operator notes and saved local evidence

## Objective and completion contract

Compare schema recognition, graph context and competing explanations independently against the frozen literal A+C direct-class treatment, on all 25 opening observations and each independent continuation. Measure strict extraction separately from reconstructed state. Implement, exercise and inspect even negative results. No quality promotion threshold. No live calls, Hermes, storage, production interface, held-out data or scorer edits. No domain constants or language rules. No reusing verification on altered claims.

## Design baseline, scope and constraints

codex/extraction-recovery at bc2816c13d0e582e589efd4fb616e02b74f8dc76. Preserve unrelated docs/design/statement_extraction_trial.md and the separate default checkout. Keep the same supervised business schema, frozen archive digests and strict source checks. Offline hypotheses use declared signatures, saved evidence and scoped prior predictions. Evaluate labels only downstream. Schema compatibility never proves an assertion. Preserve sources, modality, polarity, attribution and fork isolation. Distinguish opportunity, provisional output, screening and committed truth.

## Requirement coverage, change map and evidence maturity

One bounded implementation milestone. Add trial modules, focused tests, operator documentation and field-aware identity inventory under the existing source extraction evaluation. No persisted, deployment, public or provider changes. Roll back by omitting the new entrypoint. Production rollout, CI and certification outside this trial. Direct path only.

- Replay original pins through the existing archive and evidence binders. Compare all baseline scores and complete membership. Reject incomplete or stale inputs.
- Derive schema feature hints from object, value and directed field declarations. Test opaque names, competing types and source anchoring.
- Condition candidates on authorized past observations, verified reply metadata and independent continuations. Test scope, parent and branch isolation.
- Evaluate competing interpretations including abstention. Keep exact source operands and separately report uncertainty.
- Replay projected observations into the in-memory graph. Score snapshots, cross-message identity and graph answers apart from unmodified per-message scoring. Test merge errors, split objects and missing endpoints.

## Production entrypoint bindings, authority and gates

No production caller in scope. Offline entrypoint to pinned review archive, direct class calls, strict score and provisional graph. Identity ledger uses behavior names only. Existing registered prompts and assets remain frozen. No edits to workflows or normative authorities. Run focused Python 3.12 pytest, Ruff, Pyright, identity hygiene, offline CLI and diff checks. No PR gate claims.

## Progress, delegation, evidence and decisions

Coordinator owns replay, experiment logic and integration. Preflight mapper read-only on archive and scoring, inherited model because Spark unavailable. One worker for disjoint snapshot measurement. Targeted reviewer on frozen trial. Early prototype only, no paid experiments.

Preflight mapper confirmed the pinned archive chain, supported-claim replay and separation between the older qualified incident contract and the current provisional snapshots. Snapshot writer added post-hoc object, fact and identity measurement and 15 local tests. Coordinator added scoped history, schema recognition, competing alternatives and a replay driver. Preliminary pooled replay covered 27 observations, but availability of other batches raised match counts on its own. Keep a separate diagnostic with shared pool control. Use only literal A+C claims in the main comparison. Scope memory lookup to full typed anchors so embedded substrings cannot vote.

The first fixed-source replay reproduced the baseline on every strict row and graph question. Decision rows include rejected candidates and prior object choices. Reached 130, 118 and 118 typed matches respectively against 126. Added a diagnostic to measure the new directed questions that require actual semantic decisions separately from recovered claims.

## Frozen trial

Base bc2816c1 with evals/source_extraction/belief_worlds/{interpretation_archive,interpretation_history,interpretation_comparison,object_interpretation,snapshot_measurement,object_comparison}.py, evals/source_extraction/test_{snapshot_measurement,object_interpretation}.py, memorii/memorii/tools/identity_hygiene.py, evals/source_extraction/run_object_interpretation.sh and evals/source_extraction/README.md. SHA-256 of shasum -a 256 output for those paths in order is 78dc22eaeab71c54b2d9f64327048a2b61a9fc2abca0aacacbcfd0e76c3a4211. Report source fingerprint 3be6619655278ee565af25bade373eb7cdbcfdf78414065770d68d2612279293.

Offline CLI report /private/tmp/memorii-vineyard-replay/object-interpretation-offline.uj2rgrb2/comparison.json reproduced A+C digest 173cd53773db0b9a6315a91aeb56175a85bb15f8e383d88015ca6f19082eb1d3. Existing offline review still runs at /private/tmp/memorii-vineyard-replay/relationship-review-offline.p7l4wplp/comparison.json. No provider dispatches. Focused pytest passed 115 extraction tests including 22 new tests and 177 identity tests. Ruff, Pyright, identity hygiene, shell syntax and git diff checks passed.

## Results and closure

The frozen comparison ran via `bash evals/source_extraction/run_object_interpretation.sh`. The full per-message matrix and all three snapshot tables are in results.md beside the JSON. A+C, schema, history and competition matched 126/312, 130/397, 118/244 and 118/264 typed predictions against 184. Each matched 26/146 directed edges and 17/90 properties. The new typed anchors exposed 4/502, 2/89 and 2/122 matching directed questions. No credit was given for these questions. Pooling archived claims alone raised directed hits to 38/132 predictions. None beat that pool control.

The opening snapshots aligned 88, 89, 76 and 74 of 119 objects. History recovered 21 of 106 cross-source pairs from 55 proposals, with two explicit identity conflicts, 26 unmatched typed anchors and six pairs without a shared explicit reference. Competition recovered 18 of 106 from 36 with three explicit conflicts. A+C and schema proposed no joins. Both forks added zero correct directed edges or properties to each arm's opening totals. Existing graph questions remained incomplete. Keep A+C.

For the additional masked-history.json diagnostic, replay the same exact inputs with `unittest.mock.patch.object(Prefix, "query", return_value=Context())` around the primary compare call only. Then use the original _score and compare typed sets by source, offsets and type. History without graph reads matched 112/199. Enabling graph reads added six correct proposals of 46 additions and removed one incorrect proposal. Filtering accounts for the precision improvement over A+C.

Targeted read-only review verified the frozen slice, 27/27 coverage, independent continuation scopes, original typed claim and property subsets including citations, and oracle isolation. No findings. Coordinator verified baseline reproduction, checks, identity conflicts and evidence limits. No changes to the frozen implementation after review.

- remaining_validated_p1_p2: []
- Unresolved approval requirements: none for this offline evidence only
- Rollback: omit the optional offline runner

## Blockers and limits

Known scalar/checklist and exact citation limitations remain. New semantic decisions cannot be independently model-verified in offline replay. The schema is supplied. No claim of new-world generalization.

## Next action

None. The offline comparison is complete. Live model calls, rollout and host testing are out of scope.
