# Fixed evidence reader comparison
- Work ID: reader-comparison-implementation
- Work type: implementation
- Delivery fidelity: Level 1 direct study
- Status: completed
- Coordinator: Codex
- Created: 2026-12-19
- Last updated: 2026-12-19
- Parent WorkPlan: reader-comparison-design.plan.md
- Related WorkPlans: reader-evidence-trials.plan.md
- Canonical inputs: reader-comparison.md and its pinned artifacts
- Expected outputs: opt-in module and direct checks

### Objective
Preserve the selected control and isolate grading and reader effects.
### Completion Contract
Cover each numbered obligation and the negative matrix at the selected fidelity.
### Scope
One direct evaluation slice. No core edits, CI, release or paid dispatch.
### Constraints And Invariants
No answers or annotations enter reading. Keep original scores immutable.
### Identity And Coordinate Hygiene
Reader comparison, control, pair and grade identities describe behavior. Legacy NC is an input key only. Reject unknown arm names.
### Change Impact And Verification Closure
New study only. No workflow in .github/workflows targets this opt-in directory. Frozen hashes unchanged. Production matrix deferred.
### Production Entrypoint Bindings
No product root. Mapper verified compare.pair to Reader.read, compare.inputs and retrieve.dataset at 8f057427. Reader and evaluator packages are fingerprinted. New sibling only.
### Sources Of Truth
AGENTS, PLANS, spec 10.6, retrieval_first_memory, prompt_contracts and the upstream evaluation script.
### Current State
Dirty extraction-recovery 8f057427. All previous changes excluded. Saved inputs under /private/tmp/longmem-transfer.zibGgTll and /private/tmp/memorii-evidence-review.
### Assumptions And Open Questions
Supplied external labels cannot establish an authentic provider run. No external decision needed.
### Milestones Or Experiments
One local comparison with historical replay and pair isolation.
### Progress Log
Mapped call boundaries and pinned historical output before edits.
Terra reader_worker owns sibling package. Coordinator independently checked ranking entries, corpus order and stored scores. Historical export and paired fixture both exercised through Python 3.12.16.
### Evidence Log
500 distinct questions. 300 accepted and 208 complete proofs. See local verification entries.
Historical control and diagnostics in /Users/nandaraghunathan/.codex/visualizations/2026/12/01/01a23267-e914-7e23-b1d6-a3ebb9a02f57/evidence-en-es-rttrqbnf/reader-study. Raw turn coverage 352/470, all required sessions represented 399/470. Excluded timestamps preserved.
Fixture directory /private/tmp/reader-fixture.U2R0Fo0L. Two journals of 1000 accepted fixture requests each. All-positive artificial labels credited no blank answers operationally. Reversed-ID historical grade fixture recovered 300 accepted with no flips. These are plumbing checks only.
### Decision Log
Separate controlled reader comparison from historical pipeline. Preserve blank predictions.
### Review Log
Default model in assigned roles. Reader mapping read-only. Coordinator owns evidence and gates.
### Blockers And Limits
Live model comparison outside this implementation request.
### Next Action
None. Closed.
### Outcome And Retrospective
Level 1 implementation complete. Uncommitted sibling module only at 8f057427, study.py e7177976a1b72d6a1fb68809f70691f2c77403c80bd511716bf6fdf3670b1497. Independent reader_verify found no blockers. Existing tracked diff retained at 4096e9c1440cfadbe85f8aaf3c52bae65fe781c3fc6d00995c18ec8194c1a6d6.
From extraction-recovery use PYTHONPATH=memorii:evals/source_extraction and Python 3.12.16. Run -B -W error -m pytest -p no:cacheprovider evals/source_extraction/reader_comparison evals/source_extraction/longmem_transfer/test_transfer.py (23 passed). Worker Ruff clean. CLI in package README. Repeated historical export byte-identical, final fixture matched all 1000 stage and prompt hashes per arm with zero provider calls. No claim of live performance, independent grader origin or production readiness. Operator supplies transports and external labels. Fresh directories only.
remaining_validated_p1_p2: []
