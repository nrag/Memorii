# Direct extraction diagnostics E0 through E6

- Work ID: direct-stage-diagnostics
- Work type: implementation
- Delivery fidelity: Level 1, direct class prototype
- Coordinator: Codex
- Status: complete
- Created and last updated: 2026-12-13
- Parent: docs/work/contextual-extraction/offline-prototypes.plan.md
- Base: codex/extraction-recovery, tracked HEAD 3aac2c88 plus existing situation and offline prototypes. Preserve the dirty tree.
- Canonical inputs: frozen producer receipts, 25 reviewed English training messages and two isolated continuations.
- Expected outputs: offline report and private live runner.

## Objective

Separate errors in typing, pair discovery, meaning, citation selection, source qualification and history use on identical sources.

## Completion Contract

Reproduce retained E0 exactly. Exercise all 27 messages on all seven arms with controlled transport. Run the available saved-output and rule-only checks offline. Give the operator a direct Luna command. Never count supplied inputs or controlled replies as provider results.

## Scope

No changes to the prior baseline, scorer, review labels, authority, persistence or other worlds. No agent or live run by the implementer.

## Design Baseline

E1 supplies only exact occurrences. E2 adds reviewed types. E3 adds unique unordered pairs. E4 provides the directed semantics and withholds the citation, with an independent offline control supplying the reviewed quote. E5 reads reviewed prior graph observations. E6 reads its own generated history. Neither reads current targets or the other continuation.

## Constraints And Invariants

Keep the evaluator as the only owner of annotations. Reuse the prompt registry, production binding and source qualification. Keep evidence verification separate from qualification. Only current-message text can justify a citation.

## Identity And Coordinate Hygiene

Bind source digests, labels and saved producer manifests. Use one-based occurrence positions, translated local indices and branch-specific snapshots. Withhold private keys and review IDs.

## Sources Of Truth

docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md, docs/design/prompt_contracts.md, docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md and the existing evaluator.

## Current State

The two saved controls reproduced exactly. Offline measurements and controlled integration are complete. The operator owns the live run.

## Milestones Or Experiments

Build and check offline controls, then the direct stage requests, independent graph histories, controlled integration and operator entrypoint.

## Progress Log

Inspected receipts and contracts. Five reviewed quotes omit the attributed speaker. Keep these visible and fail closed.

Implemented direct interventions and prefix graphs. The first offline replay reproduced 68 typed mentions and four directed matches. With all reviewed citations supplied, 141 reached the local fact qualifier, all unsupported. Five failed binding. The registered prompt suite passed 247 tests with three skipped.

Controlled transport exercised 297 requests across all arms. The version guard rejected one test run while imports were being formatted. A stable rerun passed 496 tests with three skips. Added conditional counts on the retained and flat controls, vocabulary overlap and prefix egress checks before final replay.

## Decision Log

Structure the diagnostics as detached training interventions. Do not rewrite failed citations. A missing prior step invalidates subsequent dependent measurements.

## Assumptions And Open Questions

Graph history here covers reviewed entity and relationship observations. This is separate from committed belief authority.

## Change Map

The eval owns the experiment. Add opt-in prompt contracts where current prompts cannot express the intervention.

## Production Entrypoint Bindings

Direct class and existing SDK boundary only. No deployed extractor default changes.

## Requirement Coverage Ledger

All seven arms, role direction and attribution, leakage, chronology, fork isolation, partial failure, strict scores and attempts require focused checks.

## Change Impact And Verification Closure

Verify prompt manifests, unchanged strict controls and focused tests. No production rollout.

## Migration, Rollout, And Rollback

No migration. Omit the runner to disable this experiment.

## Evidence Log

Final offline report in /private/tmp/memorii-vineyard-replay/diagnostics-offline.itftnvmr/comparison.json with SHA-256 59ab6d85ad13306dacc26373eb0310f510533cbb1b1550cf5642e4dd90bb8197. No requests. E0 had 149/184 exact mentions and 68/149 typed. The relationship counts were 86/146 with endpoints, 31/86 directed candidates, 4/31 exact meanings, 1/4 correct citations and 0/1 qualified. The E4 supplied-quote control bound 141/146, with 141 unsupported by the local fact rules and five missing the attributed speaker. Prior reviewed terminology overlapped 144 types and 27 predicates by row. Saved flat history overlapped 90 and three. This measures term availability only.

The final controlled run with real archived inputs is /private/tmp/memorii-vineyard-replay/diagnostics-controlled.mibzs5vh/comparison.json. Its simulated responses exercised all 297 requests with no exclusions. Both reports use implementation digest 61e8d12341ee63b3e6b569e43afb970ade3068976ceaf16e34538cc7df238fca. No external requests were sent.

## Review Log

Ruff and Pyright passed for the new evaluation modules. Final focused regression run passed 496 tests with three skips. The controlled failure test excluded dependent E6 sources without skipping E5. The supplied-input and graph-fork tests checked intervention boundaries. remaining_validated_p1_p2: []

## Blockers And Limits

No live model quality claim can be made for a controlled run.

## Verification Commands

Run from the extraction checkout using the shared virtual environment.

```sh
bash evals/source_extraction/run_extraction_diagnostics.sh
python -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_{direct_diagnostics,situation_comparison,offline_comparison,relationship_candidates,semantic_typing,type_catalogue,type_history,candidate_replay}.py memorii/tests/unit/tools/test_identity_hygiene.py memorii/tests/unit/core/test_prompt_contracts.py
```

## Next Action

None. The requested operator command is in the extraction README.

## Outcome And Retrospective

The controls isolate source qualification as a separate bottleneck. No live quality change is inferred from simulated replies. The retained baseline, scorer and labels are unchanged.
