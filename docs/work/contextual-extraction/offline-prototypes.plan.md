# Offline schema, alignment and evidence experiments

- Work ID: offline-extraction-prototypes
- Work type: implementation
- Delivery fidelity: Level 1, isolated saved-output experiments
- Status: complete
- Coordinator: Codex
- Created: 2026-12-13
- Last updated: 2026-12-13
- Parent WorkPlan: docs/work/contextual-extraction/situation-comparison.plan.md
- Related WorkPlans: docs/work/contextual-extraction/implementation.plan.md
- Canonical inputs: frozen relationship, typing and situation receipts, reviewed training history and local Stanza pack
- Expected outputs: repeatable offline command, tests and private report

## Objective

Measure what chronological concept discovery, semantic alignment and syntax-based citation construction can recover from saved proposals.

## Completion Contract

Reproduce the prior retrospective score and four direct arms, including verification exclusions. Run three offline comparisons with no calls, without changing validators or scorer. Capture losses alongside gains.

## Scope

English training history only. No live provider, agent, production configuration, storage, mutation of prior reports or held-out data.

## Constraints And Invariants

No label aliases or hand-written grammar. No proof transfer. Slots and advisory schema terms are never facts. Masked citation reconstruction cannot promote a rejected claim.

## Identity And Coordinate Hygiene

Bind input bytes, registrations, revisions and source spans. Use observed time, scope, language and independent origin. Fork the last two sources from the same history.

## Change Impact And Verification Closure

Add only detached analysis modules, tests, input receipt pins, identity scanning and operator documentation. Verify strict scoring parity and deterministic replay.

## Production Entrypoint Bindings

None. The approved boundary is an offline evaluation over local receipts.

## Sources Of Truth

docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/entity_extraction_pipeline.md, docs/design/contextual_extraction.md and docs/design/latent_graph_simulator.md.

## Current State

Two identical offline replays reproduced all 27 bound messages and the 25 paired screened messages. The original screened exclusions are fleet-count and fern-wash-requests-1400. Old baseline and scorer remain frozen.

## Assumptions And Open Questions

The rejected-link log retains participant coordinates and claim offsets, with no predicate or force. Only structural recovery can be measured on those rows.

## Milestones Or Experiments

Use earlier unguided proposals and Stanza analyses to induce reusable classes, fields and roles. Test open terminology alignment and inspect semantic neighbors without assigning credit. Reconstruct spans from participant paths and test against hidden citations.

## Progress Log

2026-12-13. Confirmed replay sources, available local syntax and pretrained word vectors, and the redacted rejection format.

2026-12-13. First offline trial matched the previous 68 typed mentions and four meanings. Earlier vocabulary covered 74 entity rows and two relationship rows. Of 397 rejected links, 282 had no single sentence covering all required spans. Added a second diagnostic that preserves the original quote across sentences without changing admission policy.

2026-12-13. The second diagnostic found 259 literal covering intervals. Four rows had reviewed endpoint, attribution and citation coordinates, covering three distinct reviewed pairs. The archived predicate and force remain unavailable. Added an isolated counterfactual to measure the risk of accepting vector neighbors.

2026-12-13. Both final runs reproduced the original projections and each other. The similarity counterfactual reduced the retained view from 68 to 67 correct types. No new relationship survived as an exact additional match in any projection.

## Evidence Log

The comparator is score_reviewed_extraction with the existing precision join in meaning_trial. Source-local evidence uses the original catalogue validator. The README records the receipt paths and command. Input digests are in belief_worlds/situation_archive.json and the original receipt manifests.

Both private reports, /private/tmp/memorii-vineyard-replay/offline-vineyard-results.json and offline-vineyard-repeat.json in the same folder, have SHA-256 f18433ae793eda889ae8b3f415b501472d81755668523d4faddd98c1747dae5b. Both report zero new dispatches.

| Saved view | Original types | History | Spelling | Both | Spelling plus vector suggestions | Directed meanings in every trial |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Retained retrospective | 68 | 68 | 68 | 68 | 67 | 4 |
| Direct control | 27 | 31 | 34 | 38 | 30 | 0 |
| Schema | 27 | 32 | 29 | 34 | 25 | 1 |
| Joint | 18 | 23 | 18 | 23 | 18 | 0 |
| Combined | 21 | 26 | 26 | 31 | 21 | 0 |

All counts are before screening, out of 184 typed mentions and 146 meanings. The combined history and spelling trial lost no exact matches. The earlier vocabulary contained a matching type or noun for 74 rows and a matching predicate for two. The syntax and continuous-interval methods reproduced 184 and 235 of 396 masked original citations respectively. On the 36 masked proposals with reviewed participants and attribution, exact reviewed offsets were 15 and 16 respectively.

## Decision Log

Deduplicate arms by origin. Separate expected-term audits from frozen predictions. Use withheld original evidence as a reconstruction test, with independent comparison to reviewed citations.

## Review Log

Checked chronology, cross-branch isolation, role orientation, source digests and counterfactual-only reporting with focused tests and repeated replays. remaining_validated_p1_p2: []

## Blockers And Limits

No withheld claim text or predicate will be guessed. Semantic similarity does not prove equivalence. Production rollout and cross-world testing are deferred.

## Next Action

None. The offline trial is complete.

## Outcome And Retrospective

Retain the previous baseline. A generic similarity threshold can equate an almost-completed action with a completed one. Only 18 rejected proposals had all reviewed participants in order with the required attribution. Future work should isolate selection of participants and retain predicate, polarity and modality for rejected-proposal analysis, under the same validation policy.

## Design Baseline

The previously retained discovery and look-back view is the strict control. Reconstruct it from the archived receipts, separately from the newer four direct views.

## Requirement Coverage Ledger

Schema witnesses, unseen terminology, alignment safeguards, repeated occurrences and rejected citation rows are covered in test_offline_comparison.py. The replay checks equality with both existing reports before emitting scores.

## Change Map

Evaluation-only algorithms, source enrollment and scoring live under evals/source_extraction.

## Migration, Rollout, And Rollback

No migration or rollout. The command writes only to a fresh report path.

## Verification Commands

Run the offline README command twice with fresh output directories and compare the files with cmp. Both matched. Ruff passed for the offline modules and tests. Pyright passed for the four modules with zero errors and warnings. The focused suite passed 237 tests.

```sh
python -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_{offline_comparison,relationship_candidates,semantic_typing,type_catalogue,type_history,candidate_replay}.py memorii/tests/unit/tools/test_identity_hygiene.py
```
