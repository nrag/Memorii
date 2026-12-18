# Grounded reading implementation evidence

[Plan](implementation.plan.md) and [integration packet](milestones/evidence-reading.md).
Completed locally on codex/extraction-recovery at design commit
341ac0e3fbce49ed8fd0c1e4cad1ca653a058142. Level 2 early real-world testing.
This record covers the opt-in deterministic operator, synthetic direct classes
and offline labeling. The design alone was committed and pushed.

## Scope and revision

The approved design file still hashes to
73752fce2ce7b9b4b2c8a72c4fb54fa69acc65da32ea98febdd94e54dcdc6852.
Compared tracked changes from HEAD plus untracked nonignored paths against
the pre-implementation inventory at
`/private/tmp/memorii-341ac0-pre-implementation.json`. All 347 prior entries
match, including the earlier local Postgres prototype. The 50 additional
non-document files hash to
f0e94865456372df865ddd80a34c68bb03c7bd87ffb59526a3a933a26689eaf8.
Hash the concatenation of sorted lines of file SHA256, two spaces, relative
path and LF. Exclude prior paths, docs/ and Markdown. The remaining changes
are this packet, plan, milestone and two usage guides. The direct Postgres
option reuses local pg_search inputs which are still untracked. A future
implementation commit needs to package those dependencies too.

## Requirement and binding ledger

Use [the preflight and failure matrix](verification.md) for original bindings
and [the usage guide](../../../evals/source_extraction/evidence_reading/README.md)
for invocation. The following replaces the preflight's planned caller counts
for this checkout. Production paths start in memorii/memorii. Evaluation paths
start in evals/source_extraction.

| Scope | Current owner and result | Proof |
| --- | --- | --- |
| GR-01 | core/retrieval/message_records.py, message_search.py and evidence_selection.py constrain source population, revisions, capture, index dependencies, rank fusion, anchored expansion and complementary whole messages. Synthetic projections admit both high-confidence entities and contextual Q&A independently. The sources remain authoritative | test_message_search.py, test_comparison.py, test_postgres.py. Mutation, cutoff, competing history, below threshold, stale source, repeated seed, bytes, cumulative hops and loss of unlinked evidence |
| GR-02 | grounded_reader/reader.py, models.py, proofs.py and transport.py separate provider parsing, typed decisions and exact local UTF-8 passages. Six private prompt contracts | test_reader.py covers a second quote, invalid bytes, ordering and unsupported claims |
| GR-03 | grounded_reader/time_checks.py locks only explicit, attributable clock comparisons | Same suite covers sign, equality, absent facts, ambiguous meridiem, zone and date |
| GR-04 and GR-05 | Reader freezes routing before optional results, checks continuity and opposition, retains one proof or leaves the issue unresolved | Same suite covers missing ancestors, sibling isolation, incomplete reviews, rationale conflict and rebuttal rejection. Compare routed against all checks on identical packets |
| GR-06 native | One production operator command and no new network route. tools/runtime_operator.py:1554 binds the owner, private search profile and exact enrollment. The existing managed sidecar factory calls handle_operator_search at line 1583. core/harness_state/sidecar.py:440 reaches native_sources.py:400 and native_search.capture_search. Transcript-only plan, exact grant, receipt and cap plus one precede search_native at native_search.py:210. Recheck publication, holder, credentials, grant, profile, epoch and snapshot through a read-only socket release | integration/test_native_operator_search.py finds the fifth older original beyond recent recall. Checks wrong principal, invalid nonwinner, authority drift, overflow, grant expiry, busy lock, complete wire fit and partial frames. Adjacent enrollment, capture, authority and socket tests retain existing behavior |
| GR-06 synthetic | evidence_reading/run.py and attempts.py bind inputs and reserve before sending. Per-run private receipts track reuse, cancellation, attempts, model identity, uncertainty and cost. Only explicit authorization and reviewed synthetic inputs enable paid calls | test_comparison.py covers replay, changes of identity, unavailable or interrupted calls, limits and no-call preflight |
| GR-07 | evidence_labeling and evidence_reading/comparison.py load only visible prefixes through load_runtime and ReplayControl.select. DirectComparison.evaluate hands selected originals to Reader.read. No production import. Freeze the regular rows before grading.py joins expected answers, constructs controls and accepts blind assessments | Label validation, scope, alternative support, draft exclusion, blind marks, missing controls and hidden-label permutation. Desktop and mobile browser review, export and reload. Rebuilt self-contained page matched |

The local profile does not authorize model processing or write to any memory
domain. Existing native recall, storage schema, event types and host APIs stay
unchanged. Only the bounded operation activates the lock deadline in the
file, spool and SQLite owners. The deadline cannot preempt arbitrary blocked
filesystem calls. No migration. Stop invoking the profile to roll back.
Remove the disposable trial separately, retaining private run evidence.
No new planning identifiers or traceability exceptions in runtime keys, prompts,
frames, receipts or public types. The identity scan and mutation checks passed.

## Independent review and adjudication

The coordinator checked each finding against the changed path. All P2 entries
were confirmed changes_required and resolved. Focused reviewer rechecks
returned no remaining P1 or P2.

| Reviewer | Priority and type | Scenario, correction and evidence |
| --- | --- | --- |
| Native | P2 tier 1 behavior and tier 2 operability | A valid hit could be lost on escaped frame size, or search could block behind a normal writer. Fit the real frame and bound lock acquisition. Test small frames, busy stores and expiry through release |
| Reader | P2 tier 2 correctness | Contradictory rationale could survive even at the same verdict. Partial AM/PM and offset strings could falsely resolve a deadline. Reject these ambiguous proofs. Focused tests and delta review passed |
| Integration | P2 tier 1 evaluation | An unsafe answer could go uncounted on deficient evidence and controlled responses could resemble paid quality measurements. Preserve known risk and isolate exercise mode. Pending or disputed sufficiency withholds conclusions |
| Integration | P2 tier 2 limits and coverage | Projection work could precede rejection, expansion could reset its budget and early packing could lose the initial need. Preflight the full batch, share limits and preserve coverage. Boundary checks include 4096 and 4097 query bytes |
| Native | P3 tier 2 documentation, follow_up | Added private caller, profile and response handling instructions to the trial guide |

Coordinator checks additionally removed seed self-confirmation and prevented
word overlap alone from displacing an original. The regression and Spanish
Postgres rerun retained the actual acceptance and invoice update together.
A separate review of alternative evidence votes protects indeterminate cases.

## Reproduction

From the extraction-recovery root on macOS, Python 3.12.16, pytest 9.2.0
and Ruff 0.17.6. P is the interpreter in the first command, S the absolute
evals/source_extraction directory. Use the same project environment and model
cache. No host invocation.

```sh
MEMORII_EVAL_POSTGRES=1 PYTHONPATH=memorii:evals/source_extraction /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -B -W error -m pytest -q -p no:cacheprovider --tb=short -rs evals/source_extraction/evidence_labeling evals/source_extraction/evidence_reading evals/source_extraction/grounded_reader memorii/tests/unit/core/test_message_search.py memorii/tests/unit/core/test_retrieval_planner.py memorii/tests/unit/core/test_native_receipt_indexes.py memorii/tests/unit/core/test_managed_spool_store.py memorii/tests/unit/tools/test_runtime_schema_export.py memorii/tests/integration/test_native_operator_search.py memorii/tests/integration/test_native_source_capture.py memorii/tests/integration/test_native_capture_profile.py memorii/tests/integration/test_runtime_source_authority.py memorii/tests/integration/test_installed_native_operator.py::test_operator_enrolls_distinct_credentials_for_the_same_principal memorii/tests/integration/test_sidecar_socket_release.py::test_already_composed_sidecar_cannot_release_after_custody_registration memorii/tests/integration/test_sidecar_socket_release.py::test_live_native_startup_and_capture_require_pinned_custody memorii/tests/integration/test_sidecar_socket_release.py::test_live_native_resume_prepares_and_admits_without_generic_command_access memorii/tests/unit/tools/test_identity_hygiene.py memorii/tests/unit/core/test_prompt_contracts.py
```

638 passed, three skipped in 55.82 seconds. Existing non-structured prompt
skips were luna_graph_extraction:v1, semantic_ingestion_proposal:v1 and
source_meaning_read:v1. No new skip. These zsh checks passed in scope.

```zsh
P=/Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python
S=$PWD/evals/source_extraction
export PYTHONPATH="$PWD/memorii:$S"
set -e
areas=($S/evidence_labeling $S/evidence_reading $S/grounded_reader)
"$P" -B -m ruff check --config memorii/pyproject.toml --no-cache "${areas[@]}"
"$P" -B -m pyright --pythonpath "$P" "${areas[@]}"
cd memorii
files=(memorii/core/retrieval/{message_records,message_search,evidence_selection}.py memorii/core/harness_state/{managed_spool_store,native_search,native_search_socket,native_source_release,native_sources,sidecar}.py memorii/core/memory_plane/file_lock.py memorii/core/provider/runtime_source_authority.py memorii/stores/sqlite/{partition,control}.py memorii/tools/runtime_operator.py tests/unit/core/test_message_search.py tests/integration/test_native_operator_search.py)
"$P" -B -m ruff check --no-cache "${files[@]}"
"$P" -B -m pyright --pythonpath "$P" "${files[@]}"
"$P" -B -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json
git diff --check
```

Broader static runs found 47 Ruff findings and two Pyright errors plus one
warning. Reproduced on the unchanged memorii tree archived at 341ac0e3.
Local reports ruff.txt and typing.json under
`/private/tmp/memorii-evidence-review/` and its baseline.Tv15y0 directory
document the comparison. These are prior findings. No whole-repository
green claim. Reviewed PR and merge-group workflow scopes including Ubuntu
static, packaging, sharded unit, durable and terminal suites, runtime,
integration, host and TypeScript jobs. No workflow change or CI run here.

## Direct evidence and limits

Use the [trial guide](../../../evals/source_extraction/evidence_reading/README.md)
and [desk instructions](../../../evals/source_extraction/evidence_labeling/README.md).
Under `/private/tmp/memorii-evidence-review/` the offline preview
final-retrieval has 224 cells for 32 questions. The empty final-exercise
has 320 cells and no incomplete calls. A controlled nonempty transport
produced valid quoted replies for 320 cells in
structured-8xobal00/verification.json with 1,100 simulated receipts and 418
reuses. These are protocol observations only.

A disposable test-only browser export drove the Spanish Meridian Postgres
check in test-only/checked-postgres. Seven retrieval rows, 72.34 seconds,
no misses in the 36 comparisons with exhaustive top-12 lists. Acceptance
s0019 and invoice s0020 survived selection. No conclusion about overall
accuracy, throughput or useful precision follows from one case.

No human-reviewed labels yet, no live Luna calls, no Hermes, no Linux
deployment evidence and no rollout or release assessment. Product budget,
selection and retry trigger remain open as designed. The complete Level 2
delta has been inspected. Whole-branch approval, full compatibility and
release gates belong to later fidelity levels.

```yaml
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
status: complete_level_2_implementation
```
