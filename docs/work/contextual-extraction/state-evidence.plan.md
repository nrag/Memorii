# Independent evidence and decision interventions

- Work ID: state-evidence
- Work type: implementation
- Delivery fidelity: Level 1, local synthetic experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: None
- Related WorkPlans: state-stress.plan.md
- Canonical inputs: sealed stress-live.9ejyx8xa and the pinned state_stress comparison
- Expected outputs: isolated direct experiment, tests, replay and one paid entrypoint

## Objective

Test evidence selection, citation construction and decision consistency
individually and in combination on the harder paired Vineyard histories.

## Completion Contract

Recover all prior judgments and exact inputs. Keep the Luna reader, price stop,
source budget and strict scorer fixed. Check controlled live path, failed request
recovery and offline coverage. Supply the command for the user to collect
new responses. No real calls by the implementer.

## Scope

Reuse the 18 hypothetical histories, each with 2,048 messages, in the evaluation
workspace. No agent, persistent graph changes, other worlds or production rollout.

## Constraints And Invariants

The trial cannot see proof sets, answer labels or future records. State is
navigation only. Report incomplete cells as pending. Reuse only exact requests.
No updates to prior run files, prompts, scenarios or scoring.

## Identity And Coordinate Hygiene

codex/extraction-recovery at c0d837c4 with 291 pre-existing local files hashed.
Source seal e87a470d081d1eb1abebcbcd626fd42bc147b4b537ec9cfb5855e83732a68797.
Source numbers are scoped to a history. Never send fork identifiers to Luna.

## Change Impact And Verification Closure

New files exclusively in evals/source_extraction/state_evidence, its launcher,
and this WorkPlan. Test with the same shared Python 3.12 environment.

## Design Baseline

Use the strongest saved search view, reproduced via source pointers in tables.
Use the old graph reader on complete evidence separately to isolate reader losses.

## Requirement Coverage Ledger

| Requirement | Approach | Verification |
| --- | --- | --- |
| A | Complementary evidence for different parts of a question | Six visible records, archive equality |
| B | Construct citations from literal support in selected originals | Preserve verdict and reason, reject invalid references |
| C | Independently verify the verdict | Preserve citation IDs, flag inconsistencies |
| Joint | Paired intervention combinations | Equal inputs, separate receipts and strict grading |

## Change Map

Separate source recovery, read-only interventions, trial collection and scoring.
No production edits.

## Migration, Rollout, And Rollback

Opt in via the direct script. No migration. Use state_stress for the prior trial.

## Verification Commands

Run bash evals/source_extraction/run_state_evidence.sh offline.
Use pytest, Ruff and Pyright on the new evaluation code.

## Production Entrypoint Bindings

None. Synthetic direct-class runner using the existing OpenRouter transport.

## Sources Of Truth

docs/design/retrieval_first_memory.md, docs/design/memorii_spec.md section 10,
docs/design/prompt_contracts.md, state_pilot, state_stress, question_extraction/trial.py,
selective_temporal/assessment.py.

## Current State

Level 1 prototype complete. All archived inputs reproduced and all combinations
exercised with the controlled transport. Live reviews are user-operated.

## Assumptions And Open Questions

Manually authored state is optimistic. No automatic writer or production latency
claims. The local search control uses SQLite FTS5.

## Milestones Or Experiments

1. Restore and verify all archived requests and grades.
2. Implement independent, matched interventions.
3. Verify response validation, effects, costs, resume and offline launcher.

## Progress Log

2026-12-17. Reproduced 144 cells with 115 accepted requests. All 18 linked
tables yielded the exact graph search records.

2026-12-17. Implemented A, B and C, paired and combined arms. Verified
both search and complete-evidence conditions and recovered from a simulated
provider failure without repeating accepted calls.

## Evidence Log

The saved search cohort grounded 23/42 with 33/42 proofs retrieved.
The saved complete cohort grounded 28/42 with all originals.
Staged offline report /private/tmp/memorii-vineyard-replay/evidence-offline.wc3uilsb/comparison.json.
A retained all prior covered claims and recovered four more, reaching 37/42
and 13/18 complete histories. Retrieved both retry policies and both first
inspection reports. Both handover and recurrence pairs remain indistinguishable.
48/216 cells and 112/504 judgments could be reused before new requests.
No paid requests. Controlled checks verified 216 cells with 504 judgments.
83 tests and 58 subtests passed. Ruff and Pyright passed.

## Decision Log

Keep both controls separate. Only A can change selected evidence. Protect
against padding source lists by reporting citation precision separately.
An additional preference for newer linked observations displaced prerequisites
without increasing coverage. Retain the simpler per-claim ranking with bounded
expansion. Keep B and C independent so their outputs compose without coupling.

## Review Log

Checked that the search, source budget, quotes and decision fields remain
isolated. Confirmed malformed or unverifiable review output cannot supply
credit via unsupported IDs. Rejections keep the draft fields and are counted.
remaining_validated_p1_p2: []

## Blockers And Limits

Only the user collects new live outputs. No real-world, certification or
agent-system claims at this level.

## Next Action

None for Level 1. The live provider run is user-operated.

## Outcome And Retrospective

Offline evidence coverage improved in work and investigation. Knowledge
coverage was unchanged. Live reasoning and citation effects remain unmeasured.
