# Consolidate message retrieval and preserve durable state

- Work ID: message-retrieval-ownership-design
- Work type: design
- Delivery fidelity: Level 2 early real-world testing of the opt-in interface and direct classes
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: [Initial integration](../grounded-message-reading/implementation.plan.md)
- Related WorkPlans: [Reader checks](../grounded-message-reading/verification.md)
- Canonical inputs: memorii_spec 10.6, storage 1.4, event model, implementation rules, retrieval_first_memory, memory_evolution_runtime, semantic_temporal_retrieval and scoped_memory_context
- Expected outputs: [Ownership contract](../../design/message_retrieval_ownership.md)

## Objective and scope

Implementer's design for the user's eight requested dispositions after b557ebe263d78b54e27315459a8ff8ef51613940. Baseline codex/extraction-recovery, 339 pre-existing dirty paths, SHA256 c156261f98a4b4b3bb455fba0746f9902029712bea2eddfe8742115d3ab76115
(sorted sha256, two spaces, path, LF). Six tracked edits protected. Prior implementation is additive. Users need one plan for finding originals, graph-free discovery, recovery continuity and recoverable prototype retirement. No host, paid models, other-world grading, schema migration, operational qualification or rollout. No active feature may be removed as a shortcut. Current decisions about automatic deployment, production budgets, retries and selection remain open. Defer packaging, CI matrix, platform and adversarial breadth to Level 3.

## Completion contract and milestones

One design milestone. Trace production callers, inventory experiments, freeze a contract with proof for each disposition, reconcile all three reviews and independently verify final coverage. No implementation changes in this operation. Require no confirmed P1/P2 or unresolved approval issues.
2026-12-17 preflight. Main coordinator owns this document and sole design edit. Read-only mapper supplies the binding ledger. Prototype inventory and rollback must preserve all recoverable work. Reader comparison at /private/tmp/vineyard-retrieval.gpltl41a/comparison.json is baseline evidence only.

## Binding inventory, alternatives and verification

Mapper ownership_mapper (inherited model, Spark unavailable) read only, finished.
Coordinator confirmed paths on disk. Candidate design fixes the stale default
evolution assertion in the prior design after checking provider factory and
test harness. Keep the standalone service and harness. Old description conflicts
with governed source-only admission and SIA-R19. No change to public semantics.

| User requirement | Current binding and proposed owner | Focused proof including failures |
| --- | --- | --- |
| MR-01 originals | tools/runtime_operator.py:1554,1583 one owner command, sidecar.py:440, native_sources.py:400, native_search.py:118,210 one capture and search. Same owner command and enrolled grant, one receipt snapshot and wire recheck | test_native_operator_search, native_source_capture, native_receipt_indexes. Find older source, deny wrong scope, expired grants and incomplete scan. Keep recall and no new socket route |
| MR-02 graph | provider/service.py:1375,3474 two governed ingestion sites. semantic_ingestion/persistence.py:340,353 two-phase delta enrichment. Never replace those with projection hints | Graph, arbitration and persistence tests. No imports from graph writers in search, no new caller of commit or graph mutation. Hidden and unknown answers stay unknown |
| MR-03 qualification | evidence_reading/comparison.py:150,191 one synthetic index build and search. projections.py calls core typed qualifier after strict replay | test_comparison, test_message_search. Empty and ambiguous inputs, missing parents, late revisions, duplicate references, valid sibling, Unicode, threshold, model outage, separated hints and no label input |
| MR-04 execution | api/service.py:58,74 -> execution/service.py:155,174 task graph under runtime scope. persistence/runtime_api.py signed pause/completion. No change | test_execution_scope_isolation, test_resume_service, test_runtime_step_service. Restore graph after checkpoint and verify unrelated tasks remain distinct |
| MR-05 solver | execution/service.py:214,231,233 run-specific update, separate store. persistence/resume.py:29 reads overlays | solver frontier and resume tests. Separate runs, unanswered branches and status history survive |
| MR-06 planning | Three existing plan clients include memory_plane/service.py:505, execution/service.py:174 and native_search. Synthetic run.py:106,109 direct evaluation only. Shared RetrievalPlanner parts and exact scope, no new permission | test_retrieval_planner, test_message_search, comparison and operator checks. Assert exact domain order, incomplete and wider plans, byte, count, cap, whole-token grounding and retry bounds. Present frozen comparison per question |
| MR-07 evolution | provider/factory.py:60 -> service.py:826,3654,4149. Legacy service absent on governed route. tests/support/memory_evolution_provider_harness.py:87 supplies it. execution/service.py:243 and runtime_api preserve distinct consolidation | test_provider_factory, test_memory_evolution_orchestration, retrieval_channel_arbitration, runtime_consolidation_outputs. Restart, abstain, no double write or activation |
| MR-08 pilots | Tombstone only prior untracked packages and scripts in the explicit inventory. Zero active imports required. Retain eight tracked Postgres files, current direct tools, unrelated object experiments | SHA and mode manifest, collision/drift refusal, independent restore, no stale imports, unchanged scoring vs pinned historical 30. Tests and commands travel with their pilots, no gate change |

Inventory below evals/source_extraction is the untracked source and subject
tests in answer_context, decision_checks, decision_pilot, entity_precision,
historical_context, iterative_search, memory_decisions, message_search,
pg_search, projection_search, question_extraction, question_selection,
reader_checks, reader_routing, selective_temporal, state_evidence, state_focus,
state_pilot and state_stress plus their run scripts (all untracked run_*.sh
except run_object_interpretation.sh). No tracked non-feature edits, active
tests, credentials, caches or external input trees move. A separate immutable
backup plus ordinary source relocation keeps local recovery possible without
committing the experimental tree. Direct replay uses synthetic checked inputs
only. Report original six and full pool separately. A 23/30 observation
does not constitute a product quality threshold.

## Design evidence, identity and review protocol

Use one internal immutable message plan owned by RetrievalPlanner and an
in-process projection qualifier. Preserve question/mention wire shapes.
Avoid new roots and backups in product storage. Existing alternative of
duplicating caller-specific policy allows drift. Replacing durable graphs
would break replay. Inline live model calls would violate scope. Leaving
historical runners on the active path keeps parallel owners. No approval
decision needed for the reversible scope. Three product policy choices stay open.

Identity ledger applies independently to plan, split, qualification symbols,
search/channel metadata, run hash, direct fixture and archive checksums,
operator and eval commands, tests and guide. Derive names from behavior.
No planning IDs in executable names or persisted fields. Existing field-aware
identity gate and its mutation suite plus a delta scan. No new exception.
Only the direct implementation fingerprint changes, with new-run isolation.
No grammar, alias, migrations, schema, vector, approval, artifact generator,
workflow, registry, prompt or shard edits. Existing typed options and unknown
field rejection apply. No normal-path or replay bypass. Preserve caps and
trace reasons. Static current-state references may distinguish historical
behavior. Verification on project Python 3.12 with warnings as errors, Ruff,
Pyright, identity, focused unit/integration and direct classes on macOS,
no agent path. Inspect PR workflows and record gaps. No CI or live claim.

Candidate review covers the single ownership contract and this matrix.
No implementation writer active. Scope MR-01 to MR-08. Frozen external
baseline and inventory above. Acceptance requires three distinct judgments
on spec, correctness and proof, then fresh final cohort.

## Next action

None. Design complete at Level 2. [Implementation plan](implementation.plan.md).

## Coordinator reconstruction and review record

Cohort candidate ae0334844292ce80b78b8001a4f47bd92f9499f87d0568139be189f8b1a09d51
dirty 716a3d99112583c1b7e170d6fb091b51945004c7bbe3b5e8f6755b7c265f752d.
Terra spec auditor, correctness reviewer and test reviewer independently
checked assignment boundaries and code/test examples. Preliminary limited
reports were sent back for direct evidence. No confirmed design defect.
Partial path coverage is an evidence limit. Test reviewer requires exact
plan parity, qualifier siblings, UTF-8, halt and archive recovery as planned.
Owner independently reconstructed all eight rows from callers, verified
domain orders, checked four-message recall, separate evolution harness and
reconciliation, execution resolution and solver resume. Recounted 286
untracked retirement paths, no active imports outside the research family
identified. Checked plan and contract names, no new artifact or gate binding.
Focused design check git diff --check passed. No production edit yet.
Fresh Terra spec, correctness and test reviewers finished the final pass
on ae033484, plan b5b74177, dirty c8e1a095. Checked source anchors after
initial reports including provider availability, execution and solver,
Postgres dependencies and selection limits. Confirmed no validated design
gaps at Level 2. No proof of implementation or measured quality implied.
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
