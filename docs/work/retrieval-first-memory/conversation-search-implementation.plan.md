# Independent conversation discovery in direct search

- Work ID: conversation-search-implementation
- Work type: implementation
- Delivery fidelity: 2, offline direct integration
- Status: complete
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: conversation-search-design.plan.md
- Related WorkPlans: planned-follow-up-implementation.plan.md
- Canonical inputs: codex/extraction-recovery f45d6db4 clean, retrieval_first_memory ac87af0e
- Expected outputs: core conversation_search, longmem_transfer indexed, standard, README and local tests

## Single milestone
Direct question to validated originals. R1 validated turns to isolated
temporary windows. R2 independent rank fusion for every search before
Qwen3. R3 replay verification, grade suppression and diagnostics.
Use the design plan matrix including short ranks and disjoint histories.
Level 2 gate is deterministic Python 3.12 direct tests plus Docker smoke,
Ruff, identity hygiene and targeted Pyright. No live calls, Hermes, CI,
release, storage, reader, prompt or frozen control changes. Static-analysis
and unit-test-shards 0-5 with unit-tests aggregate on Ubuntu Python 3.11
remain distinct rollout evidence. Revert and start fresh run to roll back.

## Ownership and surface
cs_map read-only mapper (default, Spark unavailable). Coordinator owns
core and adapter wiring. One worker owns disjoint direct regression file.
Behavioral module and keys conversation_search, conversation, windows,
rankings. No planning coordinates, new registry identities or workflow pins.
The manifest must bind core and adapter sources and channel membership.
Base direct gate 194 tests in 28 seconds. No unrelated edits here.

## Entrypoint and review ledger
Preflight cs_map completed and verified. One standard.run constructs
IndexedReader with two models sessions outside the question loop.
retrieve captures turns before builds. Conversation windows own local
population, membership and fusion. search_indexed invokes the bound
scorer initially, for parts and for any accepted plan. Retrieval.verify
rebuilds membership before reading and grading. Standard manifest includes
core code, adapter and window policy. No read of old sealed outputs.
cs_writer completed direct test file only, coordinator integrated it.
Single writer per surface. No writer active. Candidate 105b428f3f0aba72834a5903ad4f9f0d81f877216a4945272678739676eb385e.
34 focused passes before final short build test. Real dual Docker smoke
used a controlled plan and reused all four HTTP fixtures on replay.

## Closure
The candidate digest covers core conversation_search and indexed_search,
test_indexed_search, transfer indexed, standard, test_indexed, test_planning,
test_conversation_search, the governing design and transfer README, in that
order (SHA256 over shasum -a 256 output). cs_final read-only implementation
review found no P1/P2. Mapper, test writer and reviewer used inherited model.
Two planner tests now separate sessions so independent discovery cannot
invalidate their missing-evidence premise. No scoring or control change.

Root Python 3.12.16, PYTHONPATH=memorii:evals/source_extraction, exit 0:

    MEMORII_EVAL_POSTGRES=1 python -B -W error -m pytest -p no:cacheprovider -q memorii/tests/unit/core/test_{message,indexed}_search.py evals/source_extraction/{evidence_reading,grounded_reader,longmem_transfer,reader_comparison,test_evidence_holdout.py}

202 passed in 27.37s. R1 interleaving and replacement, R2 overlap and
window-only recovery, parts and follow-up, R3 short or malformed rankings,
build failure and replay all passed. Real worker smoke used one two-turn
window, two queries, controlled responses and same-history reuse. No live
provider, cost, benchmark accuracy, full release or CI claim.

From memorii, canonical identity_hygiene with root .. and repository
allowlist passed, as did 108 fixed_coordinate_corpus mutations. Targeted
pyright on two core modules and unit file and ruff check on all changed
Python passed. Full ruff check memorii tests exited 1 with exactly the same
47 findings as git archive f45d6db4 by relative file, rule and message.
No new identity exceptions. No workflow changes.

remaining_validated_p1_p2: []

## Next action
None.
