# Evidence-backed state comparison

- Work ID: state-pilot
- Work type: implementation
- Delivery fidelity: Level 1, reversible single-world experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: None
- Related WorkPlans: iterative-search.plan.md, ../retrieval-first-memory/evidence-selection.plan.md
- Canonical inputs: decision_pilot.cases, selective-live.uxwu1ek0, iterative-live.tykd_ljt
- Expected outputs: state_pilot, run_state_pilot.sh, offline diagnostics and one direct live command

## Objective

Test whether manually organized evidence helps answer durable knowledge, execution
and investigation questions before paying to generate state or changing the product.

## Completion Contract

Verify all 120 reader cells offline, replay exact old responses, demonstrate the
live transport with a controlled endpoint and verify interruption and resume.
Use the existing temporal scorer unchanged. Paid inference is user-operated.

## Scope

Twelve knowledge, ten work and eight investigation checkpoints, four representations
each. Include independent hypothetical forks. No production updates, Hermes, storage
migration, learned state creation, certification or automatic work execution.

## Constraints And Invariants

Same original records, clock, propositions, reader and evaluation within a comparison.
Only cited state from visible evidence may differ. Separate branch histories and
structural state from hypotheses. Score after freezing outputs. Missing calls are
unknown. Keep historical, controlled and new usage separate.

## Identity And Coordinate Hygiene

Base c0d837c4 in codex/extraction-recovery, including the uncommitted retrieval pilots.
Saved experiments live under /private/tmp/memorii-vineyard-replay. Retain locally
numbered alternate endings. Bind saved replies to exact provider requests.

## Change Impact And Verification Closure

Added an isolated evaluation package, launcher and this record. The initial
262 modified/untracked files retained their hashes. No production file changed.

## Design Baseline

docs/design/retrieval_first_memory.md at SHA-256
4c7ff9d84eb6c0754b87f7f3b1eed54e2e1418ced09c219214ca77dbd419cd77 governs
the separation of evidence, state and reasoning. The three local comparisons
are experimental only. No public design choice, production deviation or
migration is approved by a pilot result.

## Requirement Coverage Ledger

| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| Knowledge views | views.facts and knowledge_graph | correction, conflict, identity and historic fork | 12 cases | verified |
| Work views | views.execution | dependencies, deadline, cancel, duplicate and restart | 10 cases | verified |
| Solver views | views.solver | reopen, unresolved original and alternate dry run | 8 cases | verified |
| Fixed comparison | run.prepare and score.score | all proof sets, missing citations and common inputs | 264 checks through controlled transport | verified |
| Cheap user-run pilot | run.collect and __main__ | resume, drift, price stop, offline | exact saved replay and launcher | verified |

## Change Map

Under evals/source_extraction, run_state_pilot.sh invokes state_pilot/__main__.py.
cases.py and saved.json own windows and exact prior reader receipts. authored.py
and views.py own state. run.py orchestrates model calls and seals packets.
score.py and keys.json own evaluation. test_pilot.py covers this local path.
README.md records usage. The command uses the existing environment and gateway.
No deployment, host adapter, CI, database, persistent schema or prompt registry
change. No runtime binding or external certification applies.

## Migration, Rollout, And Rollback

Opt-in local CLI only. Existing scripts and saved reports remain independent.
Each run uses a new folder and refuses incompatible resumes. Stop using the
command to roll back. No persistent product state needs conversion.

## Verification Commands

From this checkout, run bash evals/source_extraction/run_state_pilot.sh.
With the shared Python 3.12 environment and memorii and evals/source_extraction
on PYTHONPATH run python -BP -m pytest -p no:cacheprovider -W error -q
on state_pilot, selective_temporal, iterative_search, memory_decisions and
message_search under evals/source_extraction. Check the new package with
Ruff, Ruff format --check, Pyright and the launcher with bash -n.

## Production Entrypoint Bindings

None. Direct Python only.

## Sources Of Truth

docs/design/{memorii_spec,memorii_storage_details,event_model,retrieval_first_memory,
prompt_contracts,memory_evolution_runtime}.md, docs/IMPLEMENTATION_RULES.md,
selective_temporal/{temporal,assessment}.py, memory_decisions/windows.py,
core/persistence/resume.py and core/memory_evolution/graph_persistence.py.

## Current State

Level 1 offline delivery complete. No live comparison or agent claim.

## Assumptions And Open Questions

This measures reading manually authored representations under equal visibility.
A benefit would justify a later construction test. Neither durable storage nor
unprompted attention can be inferred from this pilot.

## Milestones Or Experiments

1. Freeze eligible original inputs, authored state and separate scoring keys.
2. Compare four views per track using one reader and strict proof scoring.
3. Replay, check controlled transport, failures, isolation and handoff.

## Progress Log

2026-12-17. Reconstructed saved temporal requests with the original field order.
Re-serializing sorted JSON changes request hashes. Use the original order.
2026-12-17. Replayed nine exact Luna controls. Added a separate synthetic signer,
two load-test outcomes and a conflict. Verified restart and receipt handling.

## Evidence Log

Saved focused ranks c322ebeb6d1f830bcac0cd3405886181bb9400d9f47e38fd7a986668d263ebde.
Temporal retrieval bc8faaed08586654488e72053d9f1ec5e2aa6a37f5624d0a285937b14940f994.
Portable subset fedbc1e43aebc92fbd8706ddfaaca1b58497eee1fc8c8d20b78aa660cb52ebd6.
On 2026-12-17 the checkout launcher ran from /private/tmp. Report at
/private/tmp/memorii-vineyard-replay/state-offline.y259awyy/comparison.json.
No provider requests. Nine saved cases, eight grounded. The controlled test
exercised the other 111 requests, a forced failure and resume, and budget stop.
72 tests and 58 subtests passed. Ruff, formatting, Pyright and bash syntax passed.
The sorted state_pilot files followed by run_state_pilot.sh, hashed with
shasum -a 256, relative to evals/source_extraction and hashed again, produced
f370519eb7029214db00e6d6b626fb3c745ef894dcd6928b0180a0441736d276.

## Decision Log

Keep all scenario-specific content in fixtures. Compare graph reads with simpler
lists and logs, retaining identical original evidence.

## Review Log

Reviewed all 30 packets and the scope of the original signed card. Preserve
an unresolved named signer until there is a name in visible evidence. The
dye test resolves only the fresh patch. A forward contributes no extra witness.
All required proofs passed a removal check. remaining_validated_p1_p2: []

## Blockers And Limits

No live results for new packets. No transfer or production claims.

## Next Action

None for the offline prototype. The live comparison is user-operated.

## Outcome And Retrospective

The only saved miss was probe 6. The reader described absent confirmation
but selected contradiction. No live evidence yet for any richer representation.
The experiment is bounded to prompted decisions using manually supplied state.
