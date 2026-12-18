# Local Postgres evidence retrieval

- Work ID: postgres-evidence-search
- Work type: implementation
- Delivery fidelity: Level 1, isolated experiment with real local inference
- Status: complete
- Coordinator: primary thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: None
- Related WorkPlans: message-search.plan.md
- Canonical inputs: decision_pilot.cases, message_search.trial, message_search.assessment
- Expected outputs: evals/source_extraction/pg_search, launcher, local graded report

## Objective
Measure evidence retrieval in Docker for 30 open questions across 27 messages. Grade complete proof, precision and recall as in the original comparison. Keep reader judgments separate.
## Completion Contract
Run pinned models and Postgres on the two isolated histories. Show complete proof at three, six and twelve, comparison to previous arms, weak-query retries, changes after each stage, example misses and actual model work. Demonstrate raw packet isolation and independent assessment. Record limitations.
## Scope
One direct research experiment. No Hermes, production schema, certification, hosted calls, model tuning or changes to the previous evaluation. No external writes to the product. Local scale, not a performance or production deployment claim.
## Constraints And Invariants
Postgres GIN text and pgvector token index. BM25 starts retrieval, ColBERTv2 MaxSim adds candidates. Qwen3-Reranker-0.6B for 8 GB CPU environment. Add cross-message candidates, score them and conditionally run bounded SQL inference predicates. No learned labels or reviewed facts during search. Keep current and alternative forks disjoint. Preserve the frozen reader prompt and proof measurement at six.
## Sources Of Truth
AGENTS.md, .agents/PLANS.md, .agents/skills/implement-design, docs/IMPLEMENTATION_RULES.md, docs/design/{memorii_spec,memorii_storage_details,semantic_temporal_retrieval,event_model,prompt_contracts,latent_graph_simulator}.md. Current caller is the new evaluation launcher. No production bindings.
## Current State
codex/extraction-recovery bc2816c1. Existing dirty worktree contains unrelated code and untracked frozen search prototype. Additive staging in /private/tmp/memorii-pg-search.18WfPHOz. Leave main checkout unchanged.
## Assumptions And Open Questions
CPU 0.6B for feasibility. No claim about 8B or transfer. Offline direct reviewer preferred over spending privately held provider credentials.
## Milestones Or Experiments
One experiment. Preflight the model files, exercise deterministic checks, run the real container path, then independently grade raw packets. Fail closed for missing inputs, retrieval crossover, invalid scores and stale caches.
## Progress Log
2026-12-16 Inspected saved baseline, read the canonical search and grading contracts. Pulled pgvector and started pinned checkpoint fetch.
## Evidence Log
No CI job names evals/source_extraction. Targeted gates are fixture integrity, Postgres and model integration, local runner tests, and checks on saved artifacts. Existing evaluation scripts and docs are inputs only.
## Decision Log
Separate retrieval, reasoning and citation scores. Executable names reflect behavior. Isolate grading and raw inputs. Use small CPU model with local reusable checkpoints.
## Review Log
Preflight by reader_integration (default inherited model, read-only mapping then sole writer for answer.py and test_answer.py) identified two existing assessment callers, pinned response transport and Apple reader. Coordinator owns separate search and integration files. No production API, registry, adapter, rollback or migration changes. Isolated database can be discarded after grading.
## Next Action
None. The bounded experiment and direct answer review are complete.

## Verification checkpoint
2026-12-16 Real Docker CPU torch 2.9.1, transformers 4.57.3 and Postgres pgvector were loaded. Checkpoint checksums and the actual safetensors projection were verified. Six SQL checks passed. A nested fixture blocked on DDL in a separate session. Changed fixtures to initialize just one writer and added a ten-second lock timeout. A host test identified three unqueried historical prefixes returned by transcripts(). Select only histories for which questions exist before indexing, and assert both branches in tests. Host 3.12.16 tests passed (17, including 4 reader tests), Ruff lint passed, Pyright checked host modules. A two-query database smoke test used 26 records and 1178 vectors. The worker completed the reader slice, its tests and a saved-receipt audit. The coordinator is verifying integration.

## Candidate checkpoint
2026-12-16 Frozen before reviewing retrieval accuracy. One optional host adapter for answers and a local mandatory retrieval grade. Grade only after sealing. Code paths are run_vineyard_postgres.sh -> pg_search.prepare -> pg_search.materialize -> pg_search.retrieve -> Index.search -> pg_search.grade -> assessment.assess. The query and evidence controls have separate authority. Postgres is a disposable tmpfs database on an internal network. The 730 pair Qwen control doubles as the source for the SQL score and predicate functions. No provider access in retrieval. Pinned snapshot checks pass. Models and checkpoint code reformatted after inference began. Source and formatted ASTs are identical. Preserve the original cache and record both signatures on verified reuse. Targeted independent read-only reviewer pg_evidence_review (default model) covers the isolated experiment, hash 2ca901f97e62a1ac25c546e64dc4de1adfbbb875874e3d9401e67efc525e5f8d before README addition. No edits to existing source files.

## Review follow-up
The independent reviewer reported no P1/P2. Confirmed P3 follow_up, metric clarity, tier 2. The SQL filter can consider unseen messages in addition to rows added to the candidate set. Renamed the trace field to admitted and the metric to mean_pool_size, and reported inference separately. Reran host checks. No ranking behavior changed.

## Outcome And Retrospective
2026-12-16 Complete for the Level 1 trial. Integrated the new files only in codex/extraction-recovery bc2816c1. Working tree experiment, no commit or CI qualification. The existing untracked message_search and decision_pilot files are required inputs. No Hermes or paid calls. No product change, migration, public types or release claim.

- Original inference in Docker on ARM64 via pg_search.materialize against input/raw.json yielded 730 checked pairs in 716.16 inference seconds. Retained original score log and unmodified cache in /private/tmp/memorii-pg-search.18WfPHOz. verify_format.py checked original hashes and identical Python AST before and after Ruff, retained original digest and both signature lineages and required exact equality of every score and timing.
- From the extraction checkout ran bash evals/source_extraction/run_vineyard_postgres.sh --reuse-scores /private/tmp/memorii-pg-search.18WfPHOz/verified. Exit 0. Container smoke tests and all 6 real Postgres checks passed. Each session indexed 26 records with 1178 and 1197 token vectors. Temporary database and network removed, Docker image and checkpoints retained.
- Report /private/tmp/memorii-vineyard-replay/postgres.hbJiprpa/comparison.md with rankings seal 54a670a3a12c87d951d260babeacb7b4dba6fa6478a43cf4a0d75a89eb19a508. Added reporting-only diagnostics after observing the difference between the expanded pool and final pruning. Regraded via --resume with the same seal. All 30 expanded pools of 18 contained a full accepted proof. The top 12 included 28, the top 6 included 23 versus the previous 25, and the exhaustive pointwise control also returned 23 at 6. Retry flagged 14 questions including only 3 of the 7 misses and admitted no new rows. The comparison does not establish the benefit of SQL inference in other settings.
- Local Apple reader via --apple /private/tmp/memorii-vineyard-replay/postgres.hbJiprpa produced 60 replies. Reused earlier judgments on 32 identical response, packet and rubric combinations. Reviewed the other 28 manually. Replayed grades from apple/judgments.json. 14/30 correct, 12/30 with full citations. 22/30 correct on required-only. --check confirmed 32 matching prior Luna responses and 28 calls remaining if the user opts in. Reader and retrieval seals match. No Luna estimate reported as a measurement.
- Exit 0 on final 18 local Python tests: PYTHONPATH=evals/source_extraction:memorii with shared .venv Python 3.12.16 -W error -m pytest -p no:cacheprovider -q evals/source_extraction/pg_search evals/source_extraction/message_search. Ruff check and format with memorii/pyproject.toml passed. Pyright checked host grade, answer, prepare, materialize, checkpoints and host tests. Container-only modules exercised in Docker. No external gates apply to this local trial.
- Complete evidence retrieval measures source selection separately from producing a supported answer. Results cover only a small synthetic English corpus, a CPU 0.6B reranker and one human-readable rubric assessed by one reviewer. Production costs, external validity, a larger reranker and live reader quality on new packets remain unmeasured.
