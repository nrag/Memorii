# Belief-aware entity extraction design

- Work ID: belief-aware-entity-extraction
- Work type: design
- Delivery fidelity: 1, direct-class prototype with replaceable controlled reader
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Entity-centered memory](../entity-centered-memory/design.plan.md)
- Related WorkPlans: [Memory from observations](../memory-from-observations/design.plan.md)
- Canonical inputs: The requested one-message plus graph reader to entity and relationship lists with beliefs, core [spec](../../design/memorii_spec.md), [storage contract](../../design/memorii_storage_details.md), [event model](../../design/event_model.md), [implementation rules](../../IMPLEMENTATION_RULES.md), [memory evolution](../../design/memory_evolution_runtime.md), [temporal reads](../../design/semantic_temporal_retrieval.md), [semantic ingestion](../../design/semantic_ingestion_architecture.md), and [prompt contracts](../../design/prompt_contracts.md)
- Expected outputs: [Extractor design](../../design/entity_extraction_pipeline.md), bounded evidence, and a design review record

## Objective

Give the prototype author a direct-class contract that turns a single
message into entity and relationship proposals with explainable beliefs.
Stage evals must locate misses in extraction, binding, identity, scope,
belief, or proposal compilation. A separate caller can apply qualified
changes under its own authority.

## Completion contract

Requirements count as designed when each has explicit ownership,
observable criteria, applicable feasibility evidence, and an independently
reviewed contract. Complete after reconciled findings and a fresh
whole-design review. No runtime implementation or provider quality is
claimed at design completion.

## Scope and non-goals

In process, one authorized message, one consistent graph reader, two
proposal lists, optional unresolved items, and one bounded inference rule.
The standard direct fixture supplies graph state and controlled provider
responses. Storage schema, public APIs, production reader activation,
cross-message belief propagation, enterprise trust policy, release
qualification, and storage and harness verification are outside this
fidelity. No Luna or Hermes live run, test-set run or training/scorer
change is required.

## Constraints and invariants

Keep raw message evidence separate from prior graph evidence. A reader
capability cannot establish authority outside the caller's scope. Use
candidate results and per-proposition belief projections. Canonical
truth, replay effects, update transactions, and solver/execution memory
remain independently owned. Preserve source-time, effective-time,
citation, linguistic uncertainty, and actor attribution. Domain types and
predicates remain open. Typed discriminators and statuses are closed.

## Requirements and verification closure

| ID | Requirement and owner | Concrete acceptance for the next prototype |
| --- | --- | --- |
| EE-01 | Host binds one message and each remote dispatch; producer, binder and local qualifier ground source candidates. | Exact EN/ES spans, open labels, Unicode repeated spans, directions, valid affirmative and negative assertions, reversed or fabricated polarity, quoted and hypothetical assertions. At the actual controlled SDK boundary, verify true empty abstention, all-rejected, valid sibling with invalid occurrence (partial), malformed response, missing credentials, and uncertain completion. Test source-bound egress revoked before first dispatch and between retries, one-dispatch success, and three confirmed failures routing to enrolled Stanza once. Assert dispatch bounds and fallback counters. |
| EE-02 | Resolver uses one authorized, bounded view. | Assert per-key queries, typed statuses and shared snapshot. Test stable ID, verified alias, ambiguous name, ambiguous occurrence, complete empty beside an incomplete key, denied/expired, bad token, wrong scope, omitted key and truncated competitor. A linked staff ID can have supported existence and insufficient proposed type; add independent eligible type evidence to prove those assessments use distinct evidence. |
| EE-03 | Assessor explains the exact evidence and comparison. | Score relationship direction, signed proposition, normalized role slot, time, belief, and origin sets in EN/ES. Assert new-local versus a competing canonical value, a fully new anchor versus unresolved identity, a typed literal value versus its competitor, active versus invalidated/retracted at identical origin and overlapping interval, overlapping assigned lead roles in both allowed directions, independent support, forwarding, eligible conflict, old record, tentative report, negation and multi-assignee coexistence. Keep author and attributed actor distinct and change upstream eligibility without changing the quote. |
| EE-04 | Assessor may propose a bounded inference. | Compare completed qualified work against a shared target in another occurrence, planned or denied outcome, unsupported or disputed premise, and out-of-scope premise. Inspect rule identity and premise references. No durable factual admission from inference. |
| EE-05 | Compiler returns typed lists and unresolved items to its caller. | Score precise quotes, entity assessments, belief statuses, typed references, discriminators, literal precision and dispositions. Through actual SDK adapter and binder, assert the qualified ISO literal and effective date in EN/ES reach reader query planning unchanged. Compare a different prior ISO value on the same slot. Verify explicit unsupported withdrawal returns review, separately from a qualified negation or correction. Test invalid date, bare adjacent date and relative controls. Replay duplicate and stale correction and a changed target/scope through a fixture consumer. Assert supported siblings remain visible. |
| EE-06 | Eval owner keeps stage and direct sequence outcomes separate. | Run labeled-input seam tests and direct class notes with actual upstream stage outputs. Report entity span/type/link separately, relationship role and evidence, projected belief and origin explanation, disposition, and complete proposals. Record input manifest and provider simulation. Keep validation families disjoint from training and exclude the sealed test. |

All six requirements are specified in the canonical design. The existing
seams have the limited evidence below. Neither new composition nor future
eval stages are implemented.

## Existing system and authority chains

The prototype direct-class runner composes the new extractor under
`memorii.core.semantic_ingestion` with the existing `StanzaOnlyRuntime`,
its in-memory journal precedent in `stanza_runtime_class_evals.py`, and
controlled SDK and graph fixtures. The installed transport call is
`StanzaOnlyLunaTransport` → `ProviderSemanticProposal`.
`StanzaOnlyRuntime` uses the recovery controller and
`create_stanza_only_candidate` validates exact evidence. A
`StanzaCandidateGraph` is a source-candidate view. Existing
`EntityResolutionService` and scoped retrieval rules supply policy
precedent. The `OpenGraphReadResponse` lacks the proposed reader's
snapshot/completeness contract and richer trust context.

Prototype dispatch records typed transport rejections before recovery reduces
the proposal. After binding, the local qualifier owns role, polarity and ISO date interpretation before
reader planning. The compiler consumes those qualified fields unchanged. Readers attest both identity and
separate existence/type context. Production source egress policy remains
owned by source governance.

| Trigger | Composition and owner-to-owner chain | Durable and absent behavior |
| --- | --- | --- |
| Direct class call from prototype fixture or caller | Host-authorized source + read capability → proposed extractor → configured source transport, fallback and binder → resolver and assessor using pinned reader → typed return | In-process with zero persistence. No host route is added. With denied intake, dispatch is unavailable. Simulated source-bound permit and independent read authorization substitute for external integration in this scope. With missing or incomplete graph context, output remains qualified only for dependency groups whose reads completed, or source-only evidence. |
| Hypothetical acceptance by a separate caller | In-process proposal and versioned evidence → optional fixture consumer | Prototype consumer tests repeat and stale handling. No production updater binding or durable effect in this scope. |

## Changed-surface ledger

| Path | Surface | Owner and acceptance |
| --- | --- | --- |
| `docs/design/entity_extraction_pipeline.md` | Level 1 design | Exact frozen design, reviewed cohort and local links. No generated or externally published dependents. |
| `docs/work/entity-extraction/design.plan.md` | WorkPlan and evidence | Recorded exact reviewed artifact identity, required local seam checks, independent findings and disposition. |
| Existing extraction edits, eval files and design work in `extraction_evals` | Other operations already in progress | Pre-existing before this operation. Left in their existing worktrees and WorkPlans. The primary checkout's memory accumulation benchmark edit is independent. |

No code, schema, dependency, generated artifact, CI workflow or gate was
changed by this design. The relevant local checks are the documented seam
tests and the two documents' link and whitespace checks. There is no
PR or CI acceptance in this Level 1 revision.

## Alternatives and compatibility

Graph-in-prompt was considered for disambiguation. A deterministic
post-proposal resolver preserves source independence and allows the
prototype to measure both alternatives later on identical notes. Returning
only graph operations was considered. Two typed lists help the caller
inspect non-actionable claims, belief and proposed changes in one result.
A numerical confidence score was considered. An evidence classification
allows repeat and contrast cases to be audited without implying
calibration. Reusing the open-graph API directly would require assigning
completeness to a response that does not expose it. Use an injected reader.
Backing out the prototype removes the composition and fixtures without
changing persisted records, public compatibility or deployment.

## Identity and failure checks

`SourceMessage`, `EntityBeliefReader`, `ExtractionResult` and status
tags describe runtime behavior. Entity refs are a typed canonical/local
union, and proposition versions are opaque references. The WorkPlan IDs
above and the review digest only belong in planning/test trace metadata.
There are no new external protocol records or durable surfaces. Test the
closed fields with a planning label in place of each tag, integer
coordinate in place of a typed reference, and unknown update disposition.
Accept valid numerals in dates, names and external identifiers (T-14,
staff E-28). Open source labels are data. They cannot bind any operation
or authority and must never be validated by rejecting numerals.

| Family | Examples and expected result |
| --- | --- |
| Grounding and control | Reordered repeated anchors, paraphrased quote, actor name in message, attempted user-driven scope expansion, malformed transport reply. Preserve scoped rules and exact evidence per member, account for actual attempt bounds. |
| Data access | Partial, expired, unavailable, out-of-scope, reordered or duplicate response items, and valid results with another snapshot. No invalid link, hidden-ID leak, or claim of complete belief. |
| State and causality | Old versus current and ambiguous time, one-to-many versus single-value, equal eligible conflicting observations, same-origin forwards and replays, and evidence-only report. Preserve context and qualify effects by exact proposition. |
| Inference | Missing/wrong performer, unrelated target, planned versus completed, unsupported premise, or inferred input. Only direct/attested qualifying support in a complete view can trigger the one-hop candidate. |
| Handoff | Out-of-date target version, old read snapshot, exact source replay, changed scope, invalid local ref or status after schema validation. Fixture consumer requests re-extraction or withholds the group. Valid independent groups remain visible. |

## Feasibility and environment

On the `extraction_evals` worktree rooted at `5397b2f4` with prior
source-extraction edits, copied the source into the existing
`memorii-extraction-stanza-only:local` Docker image, disabled networking,
installed a wheel offline, and verified installed modules against the
copied source. Ran 14 focused tests. They passed and discriminate between
exact quote and paraphrase, unique and ambiguous identity, repeated note
and independent origin, equal-evidence conflict, and controlled Luna
success versus confirmed failure followed by Stanza. This verifies existing
reuse primitives, not new orchestration or live provider behavior. The
worktree is dirty. This is local seam evidence, not certification.

Targeted tests: `test_stanza_only_candidate.py`,
`test_luna_call_has_exact_source_and_one_permit`,
`test_three_confirmed_sdk_failures_route_to_stanza_once`,
`test_equal_rank_nonidentical_evidence_is_contested`,
`test_equal_raw_text_requires_independently_verified_origins_within_the_group`,
`test_scope_shadowing_does_not_hide_distinct_same_name_entity`, and
`test_production_retrieval_abstains_on_ambiguous_entity_anchor`.
Used `python -m pytest -q -W error -p no:cacheprovider -o pythonpath=`.
The design can be tested offline on the installed Python package and a
controlled provider, using scoped fixture authority. Live EN/ES quality
and the production snapshot adapter are unmeasured and reserved for later
scope.

## Progress, decisions and current state

- 2026-12-06. Established a single Level 1 design slice from the earlier
  parent discussion. Defined separate entity-link and proposition beliefs.
- 2026-12-06. Confirmed source binding, dispatch, trust and resolver seams
  with 14 installed tests. Drafted and froze the design for cohort review.

## Review log

Round 1, specification, correctness and test reviewers. Frozen design
SHA-256 `11610cbbafd5ba9fe3cd4cec20e1153a18740ffbf9e50605d00b90e8f145bc31`,
WorkPlan `d0ea1e8131711be536a51f7cd2662237bba9bd11bfc3584b11091a62b65d69ea`.
The coordinator reviewed the installed runtime, binder, adapter,
recovery, reader and governing egress rules. The correctness reviewer
separately reproduced preserved but unverified wrong polarity/direction,
and loss of an invalid occurrence from a mixed result.

| Family | Coordinator disposition and remediation |
| --- | --- |
| Reader coverage and slot orientation | Confirmed contract conformance. Bound completeness per typed key, canonical anchor independent of proposed value, local-reference and typed-literal rules, and separately evidenced entity assessments. Added partial/sibling and inverse-direction cases. |
| Egress and attribution | Confirmed contract conformance. Separated source, graph, egress and correction permission. Preserved text attribution separately from authenticated actor and origin. Added revoked and forwarded cases. |
| Stage diagnostics | Confirmed contract conformance. Existing runtime collapse demonstrated. Defined transport/binder/qualification diagnostics and outcome precedence with mixed and all-rejected controls. |
| Domain qualification and time | Confirmed contract conformance. Source bind alone allows unverified sign and direction. Added bounded language-owned qualification, accepted date grammar, role-owned conversion and actual adapter proof cases. |
| Entity belief discrimination | Confirmed verification action. Distinct existence and type fields have separate source/evidence rules and an expected differing-outcome test case. |

The test reviewer proposed P2 for the diagnostic and literal seams. The
diagnostic root is demonstrated in the existing candidate runtime, which
has a narrower contract than this proposed component. The literal gap
concerns new behavior at the proposed composition. Both must be resolved
in the Level 1 design. Neither demonstrates a product-priority defect in
the scoped prototype, which is unimplemented. Classify them as
`Not applicable / changes_required` conformance actions. Other reviewer
findings use the same classification, except the distinct entity evidence
case which is a bounded verification action.

Round 2 fresh whole-design review, same three roles. Exact design
`99d17121480750bc788bf108277e4a56cd8e75e1d26d98aea021118048efb32c` and
WorkPlan `943cfb07ca10c817a52a8f09728656a36316290fb27dbdc537fc158a0f77ec00`.
All initial findings closed. Three confirmed bounded conformance actions
were applied together: lifecycle eligibility before belief or correction
targeting, typed dates and slot qualification before read planning, and
explicitly scope unsupported withdrawals to review. Added the matching
bilingual acceptance cases. No validated product-priority defect.

Final targeted delta approved by the specification, correctness, and test
reviewers. They verified exact design
`998e8ea79890d16491c2a6a0d81a9b0964e4e89b4bd0ea22e00c90ec80570ef5`
and the pre-closure WorkPlan
`d86a8b07b6a03dc3a53789b12e757a7e586e75c9dc6e113bb2750534f410d5a5`.
Lifecycle, date/role handoff, and withdrawal coverage findings are closed.
The last WorkPlan edit records review and evidence only.

## Blockers and limits

No external decision is needed for the fixture-backed design. A production
reader and updater have no acceptance evidence from this work. General
belief propagation, live provider behavior and production policy remain
outside the prototype contract.

## Next action

Design complete. The follow-on implementation operation will compose the
in-process extractor and run the controlled EN/ES slice and sequence
checks EE-01 through EE-06.

## Outcome and retrospective

The reviewed Level 1 design is ready for prototype implementation.
Independent review materially improved the reader and the distinction
between source binding and qualification. Existing package checks passed
14 of 14. New composition, production reader/updater integration and live
quality remain unmeasured. No unrelated files were edited.

```yaml
base_revision: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
reviewed_revision: design-sha256-998e8ea79890d16491c2a6a0d81a9b0964e4e89b4bd0ea22e00c90ec80570ef5
tested_revision: local installed source from the extraction_evals worktree at the base above
tested_tree_digest: not captured for the full tree; installed Python source parity was verified for the focused probe
tree_state: dirty worktree, design-only changes for this operation
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [installed-seam-probe, design-link-and-identity-check]
passed_local_jobs: [installed-seam-probe, design-link-and-identity-check]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable_design_only
ci_executed_sha: not_applicable_design_only
ci_executed_ref: not_applicable_design_only
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable_design_only
acceptance_gate_inventory: [installed-seam-probe, design-link-and-identity-check, independent-design-review]
github_run_urls: []
pr_head_sha: not_applicable_design_only
pr_base_sha: not_applicable_design_only
merge_base_sha: not_applicable_design_only
required_checks_green: not_applicable_design_only
```
