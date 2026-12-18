# Grounded answers from retrieved messages

- Work ID: grounded-message-reading
- Work type: design
- Delivery fidelity: Level 2, bounded trial with Level 1 synthetic evidence
- Status: complete
- Coordinator: main thread, sole writer
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: ../retrieval-first-memory/context-and-completeness.plan.md
- Related WorkPlans: design-review.plan.md, ../retrieval-first-memory/design.plan.md, ../contextual-extraction/reader-routing.plan.md
- Canonical inputs: docs/design/retrieval_first_memory.md and the sealed decision and routing comparisons
- Expected outputs: revised canonical design, evidence and separate immutable review records

## Objective and problem definition

The owner wants the retrieval-first architecture updated through the routed
evidence precedence comparison, including both secondary indexes. A caller
can receive every relevant original and still get a wrong deadline, mistaken
identity or a conclusion contradicted by its own evidence. A direct reader
needs to verify individual claims without turning its decisions into writes.
The parent Level 2 trial remains opt-in. A single reader contract and its
evaluation are one reviewable unit.

## Completion contract, scope and non-goals

Freeze a coherent design, verify the paired history measurements and named
failure classes, reconcile three independent roles and obtain fresh full
review with no unresolved validated P1/P2, required evidence, conformance
or authority gap. No implementation, label changes, held-out runs, hosted
native access, new model calls, Hermes, CI dispatch or release activity.
No further tuning of Vineyard. Defer rollout, migration breadth, compatibility
and hostile-environment matrices to Levels 3 and 4. Stop after at most three
coherent correction batches and one final approval pass, or on unresolved
external authority. Review reports stand separately from this design.

## Sources of truth, constraints and invariants

AGENTS.md precedence, .agents/PLANS.md, docs/design/memorii_spec.md 10.6,
memorii_storage_details.md 1.4, event_model.md 11-13, docs/IMPLEMENTATION_RULES.md,
retrieval_first_memory.md, semantic_temporal_retrieval.md, prompt_contracts.md
and latent_graph_simulator.md. Operator search stays local, deterministic and
disabled pending implementation. Only approved synthetic packets enter the
model trial. Keep the original, its eligible version, recording cut, exact
quotes and separate evaluation authority. No change to native permissions,
domain ownership, candidate/commit status, storage, graph or release contracts.

## Requirements ledger and verification strategy

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| GR-01 | Preserve the paired retrieval baseline and both indexes | Owner, spec 10.6, storage 1.4 | Core | Trace selection, gap recovery and isolation. Original stays searchable even with zero qualifying mentions. No native inference | Specified |
| GR-02 | Bind multiple quotations and selective disagreement review | Owner, reader_checks, prompt contracts | Core | Two disjoint spans count once, invalid or partial proof cannot overturn a conclusion, no vote leakage across claims | Specified and reviewed |
| GR-03 | Validate event and deadline before arithmetic | Temporal retrieval, decision_checks | Core | Distinguish equality, direction, drift, ambiguous roles, missing events and incomparable clocks | Specified and reviewed |
| GR-04 | Freeze claim routing, subject continuity and opposing proofs | Owner, reader_routing | Core | Recompute both masks before proposals, reject broken chains and mismatched evidence, count each actual request | Specified and reviewed |
| GR-05 | Resolve evidence and make unsupported conclusions explicit | Spec 10.6, event model, owner | Core | Trace conflicting, lone, clock, unchanged and missing-proof cases. No source union, unsupported positive or action | Specified and reviewed |
| GR-06 | Isolate runtime and control cost, failure and recovery | Existing trial and prompt contracts | Core | Trace real owners, no cross-scope or benchmark input, no fallback writes, caps and retries conserved | Specified and reviewed |
| GR-07 | Separate measured gains from transfer and policy | Owner, existing trial, strict scorer | Core | Recheck all 42 claims, losses, citation sets, spend, domains, controls. Keep three policies open, predeclare transfer comparison | Specified and reviewed |

## Existing-system analysis and production_entrypoint_bindings

See the preflight and test matrix in [verification.md](verification.md).
The current reader evidence is from direct synthetic entrypoints. No new
production trigger is claimed or introduced. The prior design's local
operator proposal remains a future implementation dependency.

## Alternatives considered and assumptions

Compare the frozen selector alone, multi-passage and disagreement checks,
clock binding, always reviewing versus routing and separating identity from
judgment on the same evidence. Retain equivalent quality at lower usage.
The design records the costs, advantages and counterexamples. Assume no
generalization beyond this development sample. Context size, final selection
and research retry policy remain explicit trial parameters.

## Change impact, identity and authority chain

Base c0d837c4f81973146e6bf2fc5422f73e6856c8c7, codex/extraction-recovery.
The initial dirty tree has 357 changed or untracked paths, digest
4ed0df2749fafe4e4c40b2493ad4447108a5060f5dc183e20c30c3ac6289ae58.
Pre-edit canonical document SHA-256
d234d06d2494efa9406a60238e119afc281e8ac8f8ac7d7c1f3da0f6ea5cb09d.
The separate 356 pre-existing paths are frozen as inputs at
754dfb94e353e26b3affe0a790eb4f7c5a827aa9e333617ee791705e86260aa2.
Compute from the sorted union of git diff HEAD --name-only and git ls-files
--others --exclude-standard. SHA-256 each byte stream, then hash concatenated
lowercase digests, two spaces, relative path and LF. Exclude only the owned
paths in the first two rows for the protected digest. Recheck at each freeze.

| Paths | Class and owner | Authority and gates |
| --- | --- | --- |
| docs/design/retrieval_first_memory.md | Normative trial design, this operation | Spec to design to later implementation. No executable consumer, generated artifact, registry, schema, pin, migration or CI matrix change |
| docs/work/grounded-message-reading/ and docs/reviews/retrieval-first-memory/grounded-reading-*.md | Planning and independent investigation | Markdown links, validator, freeze and ledger checks. No runtime or prompt authority |
| 306 evals/source_extraction files, 41 prior docs/work records, 6 other docs/design files, 2 earlier reports | Prior retrieval and experiment operations, preserved separately | Inputs only. Existing prototypes, seals, keys and prompts remain unchanged. No wider branch approval |
| memorii/memorii/tools/identity_hygiene.py | Pre-existing tooling work | Retain byte identity, run present checker and tests. No change to allowance or workflow |

## Milestone, progress and evidence log

2026-12-17. One milestone. Inspected the contract, governing sources,
existing controls, model boundaries and binding map. The earlier baseline
ends before the later reader checks. No fresh model or release evidence.

## Decision, review and delegation log

Use one writer and artifact-only independent passes. The bounded mapping
delegate reading_mapper uses the inherited model for mechanical inspection
(no Spark selector available). Coordinator owns all checks and writing.
See the linked investigation for role assignments, dispositions and costs.

## Blockers and limits

No known external decision for this synthetic contract. No runtime, cross-world
or production-quality claim can be derived from the reviewed design.

## Initial review decision and correction scope

Preflight complete. The mapper reported one installed service constructor,
one recall query caller and no installed trial search or reader. Coordinator
verified the queries. The trial chain is recorded in verification.md.

2026-12-17. Full independent review of e1e84a5e5e12cdf3e74853814bcc3beeec2374852560f62e39fc6a8c079d32bb.
All three roles identified a missing distinction between advancing the
current state and proving continuity. Coordinator confirmed eight of ten
accepted routed paths contain an additional fact and seven fact-only
paths fail the linking rule. The invoice-contact correction requires it.
The existing validator handles both. This is a missing specification
in the chosen trial, with no deployed defect. Admit one bounded
contract_conformance_action for DREV-101. No product-remediation round.
Keep DREV-302 as a qualification on the historical evidence, with no
change to the algorithm, labels or scores. No other action authorized by
the findings. Rebuild the identity and requirements inventories and check
the complete transition family at the next freeze.

## Candidate after contract correction

2026-12-17. The single transition rule now separates a fact, a link and
a distinction. The final fact remains eligible, facts alone and contrast
alone fail, retired and distinguished parents fail, and another reader's
independent proof survives. Replayed the transition mutations and the two
sealed examples. There is no new branch, source, prompt or scoring change.
The transfer caveat now describes rubric agreement and preserves uncertainty.

Canonical SHA-256 73752fce2ce7b9b4b2c8a72c4fb54fa69acc65da32ea98febdd94e54dcdc6852.
Verification record c15819d68d8f572da8b8669ed65d468fb2a778f5cb13540a4925a2a5ee5405af.
Protected inputs and production binding map unchanged. Reconstructed the
source, multi-passage, time, continuity, evidence precedence, operational and
comparison requirements against the seven ledger rows. No extra permission,
name, code identity or derived artifact was introduced. Recheck the full
trial because the accepted transition family was clarified.

## Final review log and disposition

2026-12-17. Fresh independent full approval by reader_spec_final
(requirements and authority), reader_correctness_final (operations and
state transitions) and reader_test_final (behavioral evidence and transfer).
All used inherited models with no context fork or writes. The coordinator
rechecked each material result against artifacts. DREV-101 and duplicates
DREV-201 and DREV-301 are resolved. DREV-302 is addressed as an evidence
qualification. No new validated issue. The [final report](../../reviews/retrieval-first-memory/grounded-reading-final.md)
records the 150 transition combinations, seals, limits and independent
decisions. One contract correction and no product-remediation rounds were
needed. Two full cohorts including final approval, no extra paid experiment.

## Final evidence record

This shared evidence record covers the design and linked investigation
at Level 2. The tree digest covers the freeze reviewed by the final
cohort. The reports and administrative closure entries are outside the
design identity. Protected inputs are checked again at closure. The
acceptance scope is this document change only. CI, PR, parity, release,
merge base and workflow fields are not applicable because this is an
uncommitted design review with no executable authority or PR requested.
No broader checkout status is implied.

```yaml
base_revision: c0d837c4f81973146e6bf2fc5422f73e6856c8c7
reviewed_revision: 73752fce2ce7b9b4b2c8a72c4fb54fa69acc65da32ea98febdd94e54dcdc6852
tested_revision: 73752fce2ce7b9b4b2c8a72c4fb54fa69acc65da32ea98febdd94e54dcdc6852
tested_tree_digest: a1a9b7e40f0c9142e4ba5bbfcc3ac059ea9ca3c0aaaef5ce86c37db5fd8476a7
tree_state: dirty, pre-existing work preserved
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [focused_tests, identity_hygiene, sealed_replay, document_checks, review_report_validation]
passed_local_jobs: [focused_tests, identity_hygiene, sealed_replay, document_checks, review_report_validation]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable
acceptance_gate_inventory: [design_evidence, full_review, final_review]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: not_applicable
required_checks_green: not_applicable
```

| Gate | Command or check | Result |
| --- | --- | --- |
| Reader checks and tooling | Exact [Python command](verification.md) repeated with -rs under Python 3.12.16 | 525 passed, 3 skipped. At test_prompt_contracts.py:645, luna_graph_extraction, semantic_ingestion_proposal and source_meaning_read have no structured input |
| Identity | Existing memorii.tools.identity_hygiene command in verification.md and mutation suite | Passed, unchanged exceptions. No new inline code identity in the design |
| Paired evidence | Replay and transition mutations in verification.md, compare all five cumulative rows against their archived summaries | Passed. Same 18 packets, 42 statements and identical required IDs. No fresh calls |
| Document verification | git diff --check for the design, relative links, table widths, heading anchors, protected inventory and digest checks | Passed. Parent operator, indexing and release contracts preserved |
| Reports | Run Python .agents/skills/review-design/scripts/validate_review_report.py separately for each report from this review | Both structurally valid |

There is no known failing check. The identity checker also appears in the
PR workflow. Invoking that command here does not imply completion of the
job, other required jobs, shard aggregates or remote CI.

## Outcome and retrospective

Approved for the bounded Level 2 design. The chosen synthetic baseline
improved grounded decisions without requiring the separate identity mapper.
The recognized evidence gap was the distinction between qualifying identity
and introducing a fact. Exact citation scores cannot settle semantic
ambiguity. Keep the implementation work, transfer trials and open policy
decisions separate. No release or change to host authority.

## Next action

None. The design operation is complete.
