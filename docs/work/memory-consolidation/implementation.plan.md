# Integrate retrieval ownership and retire superseded pilots

- Work ID: message-retrieval-ownership-implementation
- Work type: implementation
- Delivery fidelity: Level 2 early real-world testing of the opt-in interface and direct classes
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: [Approved design](design.plan.md)
- Related WorkPlans: [Reader checks](../grounded-message-reading/verification.md)
- Canonical inputs: memorii_spec 10.6, storage 1.4, event model, implementation rules, retrieval_first_memory, memory_evolution_runtime, semantic_temporal_retrieval and scoped_memory_context
- Expected outputs: Integrated message planning, projections, preserved domain behavior and archived experiments

## Objective, completion and limits

Base codex/extraction-recovery b557ebe263d78b54e27315459a8ff8ef51613940.
[Approved contract](../../design/message_retrieval_ownership.md) SHA256
ae0334844292ce80b78b8001a4f47bd92f9499f87d0568139be189f8b1a09d51.
Inherit the [preflight, exact binding and verification matrix](design.plan.md#binding-inventory-alternatives-and-verification)
and recorded 339 pre-existing files. Only 286 pilot paths may move after
verified recovery. Six tracked edits and remaining untracked paths are
protected. Preserve all raw and durable state, the independent graph and
solver authorities, the opt-in processing limits, the existing prompts and
the strict scorer. No host, paid runs or other-world judgments. One
integrated Level 2 milestone with four disjoint owners. Close only after all
eight requirements have concrete proof, independent focused review, archive
recovery and scope reconciliation. No deployment, release, Linux matrix or
compatibility certification here.

## Binding, change and delegation ledger

Mapper ownership_mapper (inherited model in place of unavailable Spark)
and pre-coding test_reviewer (Terra) supplied the binding ledger, approval
and test challenge in the parent. Coordinator verified counts by rg over
runtime_operator, sidecar, native_sources, native_search, build_plan,
retrieve_runtime_context, evolve, load_execution_graph, solver updates,
test harness, reconciliation and comparison. Keep one operator root,
no HTTP/model access on native and no graph writer from evaluation.

- Planning writer (Terra), MR-01/06. retrieval/intents and planner, native_search, memory_plane/service and direct adapter. Domain order, scoped plan, exact binding and split. Tests local to these callers.
- Qualification writer (Terra), MR-02/03. Typed projection conversion and projection tests. No graph extraction or synthetic schema change. No shared edits.
- Selection writer (Terra), MR-06. evidence_selection and message_search, test_message_search. Rerank, limit and gap tests, no labels. Preserve standalone calls.
- Coordinator MR-04/05/07/08. Verify protected runtime paths independently. Correct current-state docs. Preserve a standalone frozen direct replay. Verify archive integrity, relocation and restoration.

## Evidence, identity and rollback

Use Python 3.12 from the main checkout with PYTHONPATH=memorii:evals/source_extraction,
python -B -W error -m pytest -q -p no:cacheprovider on the matrix in design.plan.md,
scoped Ruff and Pyright, identity_hygiene, git diff --check. Report commands
and outcomes here. No gate definition, schema, prompt, persistence, public
types or event migration changes. Former whole-tree Ruff/typing issues in
the prior implementation packet are baseline only. PR workflow has Ubuntu
3.11/3.12 static, packages, six unit shards, integration and separately
sharded state, host, registry and release checks. No PR request. No new
identity exception. Use behavioral filenames and purpose-derived symbols
throughout and no milestone coordinates in payloads. Invalidate affected
direct resumes. Roll back coordinated source changes together, leave data
unchanged, recover the local pilots separately into a clean tree.

## Next action

None. The Level 2 consolidation and focused review are complete.

## Implementation checkpoint

Planning and qualification writers completed their slices. Coordinator took
over selection and its tests, checked the provider factory and standalone
harness and aligned three current-state documents. Planning focused checks
41 passed, qualification 19 passed and selection 11 passed. Overlap between
groups is possible. The direct runner uses pinned records separately from
proof alternatives and scores after collection. Before moving pilots, the
local comparison found 20/30 complete at six for raw and 22/30 with frozen
indexes. Postgres and ColBERT with cached pointwise scores found 24/30 for
both, one gain and no lost complete selections versus 23/30 before. The
focused prototype remains ahead at 26/30. No prompt or grader tuning.

## Pilot recovery

Local archive `/Users/nandaraghunathan/.codex/archives/memorii/b557ebe2-pilots`.
The private manifest.json (SHA256 c95730650be89ece73d350000f42a6cd85ca409ab7f44bdef627944df634f337)
contains exact relative paths, modes, sizes and hashes. The untracked files
are in sources/ and independently in pilots.tar.gz (SHA256
6ad15043b9c04674faab4fbfda670fd834040c03753561c25c3ffd80910e2c9c).
Verified 286 regular files, 2496872 bytes, including independent extraction
and byte and mode comparison before moving. Rechecked after move. No active
Python import or launcher dependency found. Drift, conflicting destinations
and interrupted moves tested with throwaway fixtures. Eight tracked backend
files remain. The archive is private to this Mac and outside git.

For recovery verify the two digests with shasum -a 256. Extract with
`tar -xzkpf pilots.tar.gz -C "$empty_dir"` into a new private directory.
Check the manifest before combining with a clean copy of b557ebe2. Never
extract over local edits. The historical research may require additional
saved provider outputs. Run the maintained retrieval comparison independently.

## Focused review and correction

Initial reviewed change digest e76f802c0ed1ac334e6276c59a610f67d38cba14e8c4da4c33e847759c0f4611.
Both post-move reports matched pre-move reports byte for byte. 798 passed
with three structurally inapplicable prompt cases. Scoped Ruff, Pyright,
identity and diff checks passed with project environment and both imports.
The independent replay reviewer reproduced the local retrieval seal with
reference and historical files denied, matched all 180 historical cells,
regraded the two new reports and confirmed archive and protected paths.

Runtime reviewer reported one confirmed P2, changes_required, runtime
selection. Reproduced a two-slot packet with two redundant leading matches
and a lower-ranked explicit revision. Literal protection or unique term
retention could block the correction after the initial selection. An
important correction can change an action. Prefer eligible successors
of already chosen originals before the leader bonus, after distinct needs.
Add positive and negative controls for both protections, packet limits
and the unchanged ranked arm. No other validated findings.

Targeted follow-up at c98567ad showed the same P2 when a parent was
selected last. A preference during greedy ranking alone was insufficient.
Replace that preference with packet-wide revision closure before ordinary
exchanges. Each change must add a protected revision, use admitted originals,
preserve distinct covered needs and fit the byte and count limits. Verify
both visit orders, multi-hop successors, exact size, insufficient space and
competing independent needs. This does not change the approved contract.

The targeted reviewer verified 32 direct combinations on 8721feb3.
Both visit orders, all four modes, byte and count limits, independent needs,
chains and incidental replies passed. The confirmed P2 is resolved.
No new findings. No behavior change to the historical ranked control.

## Final integrated evidence

The 27 paths are the four current design documents including the frozen
ownership contract, design.plan.md, the evidence_reading guide, comparison,
projections and run, eight vineyard_replay files, native_search,
memory_plane/service, five core retrieval modules and three tests
(test_message_projections, test_retrieval_planner and test_message_search).
The owned digest uses the same encoding as the design ledger and excludes
this progress log. The final tested working tree also included 53 protected
paths with a combined digest of 6537e553f486d45c897c4d0fd30fc3906dd2be734758e23b8a63abb136d40d4e.
None changed. The 286 local moves are recorded separately. No changes in
the main checkout. No active dependency on a retired module found after
a second import and launcher scan. The historical grader AST is identical.

| Requirement | Verified result |
| --- | --- |
| MR-01 | Private managed search through native_sources.py:425 and native_search.py:116,205. Operator, custody, capture, receipt, expiry, denial and wire checks pass |
| MR-02 | No semantic graph writer in the message path. Existing committed graph, reference-ledger rollback, arbitration and graph validation checks pass. No basis to delete the structured store |
| MR-03 | projections.py:108 now delegates to message_records.py:158. Checked UTF-8, bad and good siblings, confidence, references, corrections and disabled channels. Synthetic terms remain disposable |
| MR-04 | Execution scope, step and checkpoint tests preserve dependency and resume behavior |
| MR-05 | Solver frontier and ResumeService tests preserve independent run progress |
| MR-06 | One intent policy and scoped plan in operator, provider planning and direct classes. Question parts reused. Verified exact plan, malformed alternatives, session/task/user, corrections, rank controls, gap and cap |
| MR-07 | Independently traced factory, service, recovery harness and consolidation in design packet. Tested provider failures, reopening, retries, solver promotion, signed pause and invalidation. No automatic graph work added to reads |
| MR-08 | Independent restoration twice, original and copied bytes and modes checked. Direct replay runs independently after removal. Maintained Postgres backend and evidence desk preserved |

Reproduce from the checkout root with the Python 3.12 project environment.
Use fresh directories for each command. This is the exact focused selection,
including the two local commands in the replay guide and the preview.

```sh
export PYTHONPATH=memorii:evals/source_extraction
out=$(mktemp -d)
python3 -B -W error -m vineyard_replay --out "$out/local"
python3 -B -W error -m vineyard_replay --postgres --out "$out/postgres"
python3 -B -W error -m evidence_reading --out "$out/preview"
MEMORII_EVAL_POSTGRES=1 PYTHONPATH=memorii:evals/source_extraction python3 -B -W error -m pytest -q -p no:cacheprovider --tb=short -rs \
  evals/source_extraction/evidence_labeling \
  evals/source_extraction/evidence_reading \
  evals/source_extraction/grounded_reader \
  memorii/tests/unit/core/test_message_search.py \
  memorii/tests/unit/core/test_retrieval_planner.py \
  memorii/tests/unit/core/test_native_receipt_indexes.py \
  memorii/tests/unit/core/test_managed_spool_store.py \
  memorii/tests/unit/tools/test_runtime_schema_export.py \
  memorii/tests/integration/test_native_operator_search.py \
  memorii/tests/integration/test_native_source_capture.py \
  memorii/tests/integration/test_native_capture_profile.py \
  memorii/tests/integration/test_runtime_source_authority.py \
  memorii/tests/integration/test_installed_native_operator.py::test_operator_enrolls_distinct_credentials_for_the_same_principal \
  memorii/tests/integration/test_sidecar_socket_release.py::test_already_composed_sidecar_cannot_release_after_custody_registration \
  memorii/tests/integration/test_sidecar_socket_release.py::test_live_native_startup_and_capture_require_pinned_custody \
  memorii/tests/integration/test_sidecar_socket_release.py::test_live_native_resume_prepares_and_admits_without_generic_command_access \
  memorii/tests/unit/tools/test_identity_hygiene.py \
  memorii/tests/unit/core/test_prompt_contracts.py \
  evals/source_extraction/vineyard_replay \
  memorii/tests/unit/core/test_{message_projections,provider_factory,execution_scope_isolation,runtime_step_service,solver_frontier_planner,resume_service,memory_evolution_graph,memory_evolution_orchestration,retrieval_channel_arbitration,runtime_consolidation_outputs,consolidation_pipeline}.py \
  memorii/tests/integration/test_runtime_resume_checkpoint.py \
  memorii/tests/unit/core/test_{memory_plane_visibility,memory_plane_query_parity}.py \
  memorii/tests/unit/core/semantic_ingestion/test_semantic_terminal_persistence.py::test_reference_ledger_failure_leaves_no_partial_event_or_graph_state \
  memorii/tests/integration/test_consolidation_read_sidecar.py::test_managed_pause_queues_a_signed_projection_for_the_enrolled_worker \
  memorii/tests/integration/test_consolidation_read_sidecar.py::test_owner_pause_and_resume_invalidates_the_outstanding_projection_claim
```

Focused suite 803 passed. Three existing parameter cases in
test_prompt_contracts.py:645 skip because luna_graph_extraction,
semantic_ingestion_proposal and source_meaning_read have no structured
prompt input. No new skips or weakened checks. Ruff and Pyright passed
for evidence_labeling, evidence_reading, grounded_reader, vineyard_replay
and affected core operators, stores, planner, provider binding, native and
retrieval tests. Repository identity gate with the existing allowlist and
git diff --check passed. Whole-tree findings outside the scoped checks
remain recorded separately in the parent trial. No branch-wide claim.

Local report root /private/tmp/vineyard-retrieval.gpltl41a. See verified.log and
verified-{local,postgres,preview}/comparison.json. The replay uses 25
shared originals plus one of two endings, a separate grade file, pointwise
scores bound to query and original, and six selected originals. Same
selections and proof scores as the independently reviewed run.
Implementation fingerprint ba2a821cab12c6033745c2e78ea1f6b2f237df37cb0f353bf4e3749a1e91f866.
Local report SHA256 b4ca7c618cc3e541bdfed7712cc68d9ed1166a061b5b62f66b2c6f88f3132f22.
Postgres report SHA256 0e9d59dea08d8a9101f0596a769d000202a3c49c25e483863a50645bba882632.

| Search | Complete at six | Precision | Recall | Complete in pool |
| --- | ---: | ---: | ---: | ---: |
| Previous Postgres with indexes | 23/30 | 22.8% | 86.1% | 30/30 |
| Focused prototype | 26/30 | 25.0% | 93.3% | 30/30 |
| Local originals | 20/30 | 20.6% | 76.7% | 29/30 |
| Local with indexes | 22/30 | 22.2% | 83.3% | 29/30 |
| Current Postgres originals | 24/30 | 23.3% | 89.4% | 30/30 |
| Current Postgres with indexes | 24/30 | 23.3% | 89.4% | 30/30 |

Postgres gained the harvest staffing question without losing a complete
selection. Handoff, mechanic, debtor, assurance/desk, stage/card and cause
still miss support at six. All had evidence in the pool. No gain from
the indexes measured on this Postgres sample. This measures retrieval
only. The unlabeled preview exercised Meridian, Larkspur and Harborlight
in English and Spanish, 32 questions and 224 cells with zero incomplete.
Further reduction of durable graph features is deferred until reviewed
cross-world quality and explicit migration authority exist. Paid, host,
held-out, full Linux, release and remote workflow gates are outside this
local early-trial contract. No production defaults changed.

## Revision-bound closure

```yaml
base_revision: b557ebe263d78b54e27315459a8ff8ef51613940
reviewed_revision: 8721feb3bb9edb780cb67ed7d80dcc90972833d4d2694cccd4e7b9afc0b4b705
tested_revision: 8721feb3bb9edb780cb67ed7d80dcc90972833d4d2694cccd4e7b9afc0b4b705
tested_tree_digest: c72c19209da288aee68b4ffe8e3ca868ac86301cfc0f08dee872e077198519f8
tree_state: local working tree before closure log only
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [focused-pytest, scoped-ruff, scoped-pyright, identity, diff, replay, postgres, preview, archive]
passed_local_jobs: [focused-pytest, scoped-ruff, scoped-pyright, identity, diff, replay, postgres, preview, archive]
known_local_failures: []
failure_exclusions: []
workflow_identities: [.github/workflows/pr-gates.yml]
ci_event: not_applicable_local_trial
ci_executed_sha: not_applicable_local_trial
ci_executed_ref: not_applicable_local_trial
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: scoped_local_only
acceptance_gate_inventory: [design-contract, local-jobs, focused-review, authority-check, inventory]
github_run_urls: []
pr_head_sha: not_applicable_no_pr
pr_base_sha: not_applicable_no_pr
merge_base_sha: not_applicable_no_pr
required_checks_green: not_applicable_local_trial
```
