# Indexed message retrieval and direct reading

- Work ID: indexed-context-implementation
- Work type: implementation
- Delivery fidelity: 2, direct class
- Status: complete
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: indexed-context-design.plan.md
- Related WorkPlans: longmem-transfer.plan.md
- Canonical inputs: retrieval_first_memory.md 3192c576, specification 10.6, storage 1.4, registered discovery and reader contracts
- Expected outputs: core indexed search, direct transfer composition and focused tests

## Objective and scope
Single bounded milestone, requirements and test matrix from parent including
the final review additions. Preserve 8f057427 plus local work recorded there.
R1 Both discovery channels by construction. R2 Chronological bounded
expansion. R3 Model selection, authorization, verification and replay.
No private provider calls, storage migration, new grants, scorer changes,
CI, release or agent runs. Roll back by reverting composition, discard only
new derived results. Preserve old frozen comparisons as explicit controls.

## Entrypoint and authority ledger
Read-only preflight by preflight_qa_6481 (default model, Spark unavailable)
confirmed transfer rank bypassed projections and native enrollment forbids
learned processing. Direct transfer owns public history and positional
membership, passes eligible versions to registered generation, publish,
verified_hints, planner and ranked search. Core owns expansion. Adapter
reconstructs evidence for Reader and existing evaluate. Journal owns budget
and replay. No writes to memory. Coordinator owns adapter and work records,
Terra worker owns disjoint core module and focused tests. Versioned control
hash must remain reproducible. No new runtime registry, generated pin or
persisted product identity. Behavioral module, command and test names only.

## Evidence and gates
Python 3.12.16, root PYTHONPATH=memorii:evals/source_extraction. Baseline
pytest with warnings as errors on test_message_search and test_transfer
36 passed. Diff check clean. Local feature gates plus Ruff and type checks.
PR workflow static and unit shards are later rollout evidence. No hosting,
CI equivalence, live accuracy or release claims.

## Candidate review
Frozen 3f586829ad19fdc2a4e43d8362ce7bce52b9502b88372909807524dbebca668c
over design, indexed_search.py, test_indexed_search.py, longmem_transfer
Python files and README. Terra context_core_6481 delivered core and tests.
Coordinator integrated via standard.run -> collect_one -> IndexedReader,
which calls search_indexed once per public snapshot. No changes to old
projection or reader implementation bytes. Standard CLI and retrieve CLI
call standard.main, transcript_control is separate. measure accepts two exact
previous control digests. No new boolean settings. Historical 500-ranking
digest checked. Raw replay preserved all seeds and budgets across 500 and
increased annotated turn completeness 352 to 394 out of 470. One empty cut
now yields explicit incomplete support. No paid or Hermes run.
45 focused tests passed including direct controlled transport. New module
Ruff and core Pyright clean. No active writer.

## Closure and review
Read-only direct_review_6481 found a confirmed Tier 2 P2, changes_required,
replay identity. A canonical version change under an unchanged slug could
reuse prior receipts. Bind each role to both fields and hash gateway sources.
The targeted reviewer cleared final 71214e029bbeb7188e1e352a874e514e25f8b97e984e73841022c82e920aec33.
Version drift tests cover both reader and discovery/grader. No scoring changes.
remaining_validated_p1_p2: []

Root Python 3.12.16, same PYTHONPATH as above. Successful local checks:

```sh
python -W error -m pytest -p no:cacheprovider -q memorii/tests/unit/core/test_{message,indexed}_search.py evals/source_extraction/{evidence_reading,grounded_reader,longmem_transfer,reader_comparison,test_evidence_holdout.py}
MEMORII_EVAL_POSTGRES=1 python -B -W error -m pytest -q -p no:cacheprovider evals/source_extraction/evidence_reading/test_postgres.py::test_offline_postgres_search
ruff check --no-cache memorii/memorii/core/retrieval/indexed_search.py memorii/tests/unit/core/test_indexed_search.py evals/source_extraction/longmem_transfer/{indexed,standard,transcript_control,__main__,test_indexed}.py
(cd memorii && pyright --pythonpath "$(which python)" memorii/core/retrieval/indexed_search.py tests/unit/core/test_indexed_search.py)
```

177 passed, one skipped Docker test passed separately. Docker smoke on the
pre-version-fix candidate used real Postgres, ColBERT and Qwen3 with mocked
OpenRouter replies on sample(). Both reader choices selected identical
originals with two Q&A and two entity sources. All four calls per run reused
on resume. Final offline replay of saved chronological controls checked 500
source packets against reader_comparison.study.RANKING, no lost evidence,
231565 eligible turns. Local report /private/tmp/indexed-replay-86a8fc6f/coverage.csv.
AST scan of seven new modules checked 117 module, symbol, option and literal
key occurrences. No planning names. Rejected test_R1_path, phase-2, task3
and review_4 while keeping model numerals. Existing tracked diff outside
design unchanged. No independent quality, CI or release qualification claim.

## Next action
None. Complete for Level 2 direct class only.
