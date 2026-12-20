# Discover conversations before selecting evidence

- Work ID: conversation-search-design
- Work type: design
- Delivery fidelity: 2, direct trial
- Status: complete
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: planned-follow-up-design.plan.md
- Related WorkPlans: planned-follow-up-implementation.plan.md
- Canonical inputs: clean codex/extraction-recovery f45d6db4, user request for independent conversation discovery
- Expected outputs: docs/design/retrieval_first_memory.md, independent reviews

## Objective and decision
Existing expansion depends on a single-message seed. Rank windows instead
of whole sessions to localize evidence. Separate populations avoid competing
for the worker's top twelve before fusion. Extra local model memory is a
trial cost. Keep historical controls frozen. No new live, native, graph,
storage, schema, provider, scorer, CI or Hermes authority. Release gates and
performance tuning deferred. Roll back by reverting and using fresh run roots.

## Verification and identity ledger
R1 visibility: interleaving, future, duplicate positions, singletons, final
pair and boundary overlap. R2 independent discovery: no original hit,
overlap dedup, ties, planner search, Qwen originals only. R3 bad count,
missing, foreign or invalid scores, stale replay, direct Docker smoke.
Python 3.12 offline, specification only. No autonomous worker active.
Behavioral identities conversation_search, conversation, windows and
member IDs. Existing run manifest binds code and settings. No new CLI,
CI or registry. Reject plan coordinates in names, fields and filenames.

## Review and verification closure
Spec, correctness and test reviewers (cs_spec, cs_correct, cs_test, default
model, read only) reviewed e2604825. No product defects. Two confirmed
verification actions. Require exact ID and reciprocal rank cardinality for
0/1/12/13 windows including truncated nonempty returns in either round.
Test full replacement across disjoint, singleton and changed histories
on one reader, same snapshot reuse and valid multi-chunk counts. The worker
checks document count and returns chunk count. No grading on degradation.

## Next action
None. All three reviewers cleared ac87af0ef5b8c32c7e19c8331a36f4fe5c3a7d15302277b4c59f60ba32f885d7.
Reconstructed scope, visibility, ranking, original-only evidence and replay
agree with R1-R3. No unresolved validated gaps under the Level 2 review.
