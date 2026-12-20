# Standard planned retrieval

- Work ID: planned-follow-up-implementation
- Work type: implementation
- Delivery fidelity: 2, direct classes
- Status: complete
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: planned-follow-up-design.plan.md
- Related WorkPlans: indexed-context-implementation.plan.md
- Canonical inputs: design 593c966b, clean base 1c184fcf
- Expected outputs: indexed_search, transfer planning and registered message_follow_up prompt

## Implementation and evidence ledger
One milestone. map_lunagap77 read-only preflight (default model, Spark
unavailable) confirmed that search_synthetic skips planning on lexical
coverage and saturated pools. Keep historical implementation digests and
native behavior. Standard.run -> IndexedReader.retrieve -> search_indexed
owns one frozen pool and search. Journal binds Luna plan to authorized
originals. Terra writer writer_gap77 owns isolated YAML and prompt adapter,
coordinator owns core, composition and tests. No new switch, raw writes,
scoring changes, private access, paid run, Hermes, workflow or release.
Revert this change for rollback. Separate new manifest and replay directory.
Only behavioral identities and prompt version v1. No new registry or CI pins.

## Test matrix
R1 Check actual default Dispatch, full and empty pool, no need and retry.
R2 Check need, source, anchor, token scope, repetition and stale reuse.
R3 Check new unique admission, protected witnesses, original reranking,
unavailable and no new results. Run parent local Python 3.12 gates.
Static analysis and unit shards in pr-gates are distinct from offline
evidence. Full rollout and live quality are deferred.

## Candidate
Frozen bd271bd2c66620b2419f9e294bd181464de894b6c42f2447c5c90647a24595a7.
R1 standard Dispatch and planning.plan bind message_follow_up:v1 to
Luna and the existing receipt key. R2 indexed_search validates the
proposal before R3 same-snapshot ranking and bounded reselection.
No frozen dependency or scorer changed. Initial 47 tests plus 15 new
cases passed. Parent broad tests 192 passed, offline Docker gate separate.
Real local PostgreSQL/ColBERT/Qwen3 smoke with controlled HTTP calls
confirmed one planned query and replay of all three calls. Ruff and
core Pyright clean. No writer active.

## Final verification
Targeted review confirmed one P2 (runtime behavior, changes_required).
A semantic distractor could clear the planner's gap. Admission now retains
both shortfall flags pending independent reading. The new direct regression
has no identifier gap. Targeted re-review confirmed resolution.
Final SHA256 227710273da4dff5e2a8a4f970a3767af90d65b116cfec2fb6a6b2779036df54
over the core implementation and test, indexed, standard, planning,
test_indexed, test_planning, design, README and prompt in that order.
Python 3.12 with MEMORII_EVAL_POSTGRES=1 passed all 194 tests in the
message and indexed search modules, evidence_reading, grounded_reader,
longmem_transfer, reader_comparison and test_evidence_holdout. Ruff,
core Pyright and behavioral identity checks passed. Controlled offline
evidence only. No live quality claim.
remaining_validated_p1_p2: []

## Next action
None.
