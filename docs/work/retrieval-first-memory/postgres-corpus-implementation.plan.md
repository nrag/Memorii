# Persistent corpus before query evaluation

- Work ID: postgres-corpus-implementation
- Work type: implementation
- Delivery fidelity: 2, public direct evaluation
- Status: active
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: conversation-search-implementation.plan.md
- Related WorkPlans: indexed-context-implementation.plan.md
- Canonical inputs: ced4d309, retrieval_first_memory.md, user requires Docker and persistent PostgreSQL before queries
- Expected outputs: longmem_transfer corpus loader and restart evidence

## Boundaries and tests
Replace the temporary per-question workflow for this experiment. One
isolated Docker volume, no exposed ports. Store only public messages,
source coordinates and cutoffs. No labels or questions in the indexes.
Verify counts, clock isolation, chronology, no cross-history membership,
restart, immutable query access and absent-index rejection. Preserve
frozen controls, reader and scorer. Paid discovery and final query
grading need separate budget authorization. No Hermes or release work.

## Offline checkpoint
User requested offline only. Created isolated container memorii-longmem-ced4d309,
volume memorii-longmem-ced4d309-data, public dataset in
/private/tmp/memorii-evidence-review. See longmem_transfer/README.md for
reproduction. Do not reload an existing database. Source corpus and original
and window postings committed. 500 histories, 246738 nonblank occurrences,
231565 visible and 114874 windows, 27311188 postings. PostgreSQL warns
about lexemes longer than 2047 characters. Preserve the full body.

After restart, read-only BM25 returned hits in both channels for 498
questions. History 349 has zero eligible records and history 365 has no
keyword match. No answer accuracy claim. Scope 352 has four real originals
and two window vectors, read through SQL MaxSim with four Qwen3 reranks.
Separate fixture tested both hint indexes, attribution and literal search
and rolled back. No real generated hints or planner grading. Existing
temporary runner unchanged. 29 nearby tests and two new isolation tests
passed under Python 3.12. No live, Hermes, certification or CI evidence.

## Next action
Complete the remaining ColBERT populations under the chosen resource budget
before the separate paid discovery and grading work.
