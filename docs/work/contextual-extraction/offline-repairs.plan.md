# Offline occurrence, meaning, qualification and recovery trials

- Work ID: offline-extraction-repairs
- Work type: implementation
- Delivery fidelity: Level 1, offline direct-class experiments
- Status: complete
- Coordinator: Codex
- Created: 2026-12-13
- Last updated: 2026-12-13
- Parent WorkPlan: docs/work/contextual-extraction/diagnostics.plan.md
- Related WorkPlans: docs/work/contextual-extraction/offline-prototypes.plan.md
- Canonical inputs: retained E0, pinned situation comparison and direct diagnostic receipt
- Expected outputs: detached replay, deterministic tests and per-message comparison

## Objective
Test four repairs reproducibly before another provider run.

## Scope
The evaluated unit is a direct class. No live client, agent integration, storage, production authority, training label changes or scoring changes.

## Design Baseline
Use the retained discovery and look-back result as E0. Test overlapping mentions and contextual predicate selection against archived unassisted proposals. Check direction and support independently from screening. Recover provisional history by resuming only from an exact prefix and source.

## Sources Of Truth
docs/design/memorii_spec.md, docs/IMPLEMENTATION_RULES.md, docs/design/entity_extraction_pipeline.md, docs/design/relationship_discovery_trial.md, docs/design/contextual_extraction.md, docs/design/latent_graph_simulator.md.

## Completion Contract
Reproduce E0 on all 27 messages. Measure each intervention separately and together, report failures, preserve branch independence and verify restart, isolation and strict negative cases. Disclose any unavailable provider responses.

## Constraints And Invariants
No reviewed annotations or assisted diagnostic arms as producer inputs. No inferred equivalences as proof. Preserve original claims, source coordinates, force and attribution. No new write authority.

## Identity And Coordinate Hygiene
Bind archived bytes, cohort, source revisions, ordered prefix and algorithm. Reuse scoped local references and occurrence binding. Keep reports outside the checkout.

## Current State
All four experiments are runnable from the extraction checkout. The archived E6 gap remains on message 14.

## Assumptions And Open Questions
Offline retry can demonstrate replay recovery on saved complete inputs. It cannot predict missing live responses.

## Milestones Or Experiments
One bounded milestone covers all four direct-class prototypes and the paired report.

## Requirement Coverage Ledger
Check nested spans, directed contextual labels, independent evidence and exact restart separately. Preserve frozen baseline, prompts, scorer and both continuations.

## Change Map
Only evaluator helpers, focused tests, usage and evidence notes in the extraction checkout.

## Production Entrypoint Bindings
No production entrypoint changes. The opt-in runner reuses existing validators and graph.

## Change Impact And Verification Closure
Use deterministic offline replay, focused negative cases, adjacent regressions and static checks. Release, live quality and cross-world testing are deferred.

## Migration, Rollout, And Rollback
No migration. Omit the opt-in runner to disable.

## Progress Log
Inspected the retained comparator, source binder, provisional graph and existing diagnostic arms.

The first nested-span projection added 58 spans and recovered six strict mentions. Kept that arm and added a separate intersection of independent boundary and model signals. An initial reading suggested a different predicate on the same operands. Added a separate equivalence check rather than accepting a co-occurrence as a synonym. The source-only reader examines eight full clauses and records unresolved modifiers. Replayed actual history until the missing response and simulated interruption on an independent complete stream.

## Evidence Log
Saved direct diagnostic SHA-256 be22076166a64f40114d5babf8733de3585112db83bb8b8e19a31917c679b00f.

Implementation 56a674ea10b2a1cab1cacd52c49d4f51f718905d8ce3ea2862f5315df873ddb8 in the codex/extraction-recovery checkout at 3aac2c88 with existing dirty files. Report /private/tmp/memorii-vineyard-replay/offline-repairs.dtgk98nc/comparison.json. All 27 inputs reproduced E0 exactly. Six focused tests and scoped Pyright and Ruff passed.

Final implementation ada593a1f38ffa8b670dc46b99822f02461703e1a069ef1181b1064a34954107. Two independent executions produced byte-identical reports at /private/tmp/memorii-vineyard-replay/offline-repairs.xtollny5/comparison.json and /private/tmp/memorii-vineyard-replay/offline-repairs.ckjlh6ph/comparison.json. SHA-256 a5f7d4db8e32d69ee7bc6a6374d4405ae6328641b9fc3034b150611cc2881b0e. All five scored views contain all 27 source IDs and zero exclusions. The complete E0 score and case rows match the archived diagnostic. No dispatches.

| View | Exact spans | Correct types | Both endpoints | Directed matches | Exact citations | Qualified exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| E0 | 149/184 | 68 | 86/146 | 4/146 | 1 | 0 |
| Broad overlap | 155/184 | 69 | 93/146 | 4/146 | 1 | 0 |
| Exact corroboration | 150/184 | 68 | 87/146 | 4/146 | 1 | 0 |
| Predicate selection | 149/184 | 68 | 86/146 | 4/146 | 1 | 0 |
| Combined | 150/184 | 68 | 87/146 | 4/146 | 1 | 0 |

The broad trial added 58 spans. Six matched and 52 did not. The final selective version added two spans, including one correct untyped occurrence. Across 11 aligned relationship contexts, the model readings proposed two additional roles and no defensible label changes. Both new roles missed. The independent literal reader found eight clauses. One role pair and predicate bound to an existing proposal. Its remaining adjunct was unresolved and the ordinary qualifier returned unsupported_source_form. No authority was granted. A local Stanza control matched a simple past-tense assertion and withheld a reversal, negation, question, conditional, quotation and modal. It missed a present-tense assertion when the parser tagged the verb as a noun.

E6 reconstructed the original 13 successful sources with 145 nodes and 60 provisional claims. The retry digest matched the original missing input. The separate flat fault injection restarted after 13 messages, retried the 14th, restored all 25 opening deliveries and correctly isolated the two endings. Both branches and the opening matched their uninterrupted controls.

## Decision Log
Keep the generated history independent of reviewed history and retrospective E0.

No direct replay depends on E1 through E5. The comparison uses source-local outputs from the earlier unassisted flat and situation trials. A vote across formulations is never a source of fact authority. Keep E0.

## Review Log
One coordinator writer for the small shared evaluation path. Targeted read-only review of retry and scope boundaries at the frozen implementation. No repository-wide approval requested.

Targeted reviewer replay_review (inherited model, read only) found a P3 verification concern, tier 1, follow_up. Confirmed that normalization could be counted twice in corroboration. Recorded exact raw model votes and required one such vote for the selective arm. This removed eight unmatched predictions while retaining its one strict gain. Added a regression for shared determiner stripping. No oracle or qualification bypass was identified.

The initial focused and adjacent suite passed 261 tests. After the bounded vote change, 19 targeted tests passed including all seven repair tests. Scoped Ruff and Pyright, report identity checks and repository identity hygiene passed. Level 1 closure for the final implementation digest has remaining_validated_p1_p2: [].

## Blockers And Limits
No live responses beyond the first E6 gap are available.

## Verification Commands
Run the offline repair command in evals/source_extraction/README.md. Use the same Python environment and paths for these checks.

```sh
python -m pytest -p no:cacheprovider -q --tb=short evals/source_extraction/test_{offline_repairs,offline_comparison,provisional_graph,relationship_occurrences}.py
python -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
ruff check --no-cache evals/source_extraction/belief_worlds/{occurrence_trial,literal_qualification,prefix_recovery,repair_replay}.py evals/source_extraction/test_offline_repairs.py
pyright evals/source_extraction/belief_worlds/{occurrence_trial,literal_qualification,prefix_recovery,repair_replay}.py evals/source_extraction/test_offline_repairs.py
```

## Next Action
None. Offline implementation and measurement are complete.

## Outcome And Retrospective
Retain E0. The incremental retry worked under fault injection. The saved comparison yielded no improvement in strict relationship or qualification scores. No current experiment warrants promotion to a live or deployed default.
