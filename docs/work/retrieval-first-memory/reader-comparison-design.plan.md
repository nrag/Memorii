# Fixed evidence reader comparison
- Work ID: reader-comparison-design
- Work type: design
- Delivery fidelity: Level 1 direct study
- Status: completed
- Coordinator: Codex
- Created: 2026-12-19
- Last updated: 2026-12-19
- Parent WorkPlan: longmem-transfer.plan.md
- Related WorkPlans: reader-evidence-trials.plan.md
- Canonical inputs: reader-comparison.md and its pinned artifacts
- Expected outputs: reviewed evaluation contract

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
### Evidence Log
500 distinct questions. 300 accepted and 208 complete proofs. See local verification entries.
### Decision Log
Separate controlled reader comparison from historical pipeline. Preserve blank predictions.
### Review Log
Default model in assigned roles. Reader mapping read-only. Coordinator owns evidence and gates.
### Blockers And Limits
Live model comparison outside this implementation request.
### Next Action
None. Closed.
### Outcome And Retrospective
Frozen dea4c07aa9ae86f2009566fd7732336164ec34d285aae19ab4ca2d31edc58637 approved. Spec, correctness and test reviewers found no required changes. Upstream format verified separately by coordinator. Incomplete arms are diagnostic only.
remaining_validated_p1_p2: []
