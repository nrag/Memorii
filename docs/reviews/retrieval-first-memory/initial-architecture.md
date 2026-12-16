# Design Review: Retrieval-first memory

## Review Metadata

- Review ID: initial-architecture
- Review mode: full
- Review outcome: Changes required
- Design path: docs/design/retrieval_first_memory.md and the aligned specification, storage and temporal changes
- Design baseline: 57e9312259ed4ef250fcdd7a72c7acbf719d0c659706172e24e82f8b92003106
- Implementation baseline: codex/extraction-recovery bc2816c13d0e582e589efd4fb616e02b74f8dc76 with local pilot evidence as documented in docs/work/retrieval-first-memory/design.plan.md
- Review date: 2026-12-16
- Reviewers: retrieval_spec_pass, retrieval_correct_pass, retrieval_test_pass with coordinator reconciliation
- Included scope: Level 2 trial design, operator journey, validation, isolation, replay, diagnostics and evaluation
- Excluded scope: policy selection, implementation approval, migration to a persistent index, public rollout, agent integrations, certification

## Executive Assessment

The retrieval boundary is coherent. Five scoped corrections are necessary to specify the authority, source verification, capacity, operator initiation and grading assumptions. These are design and evidence corrections. There is no demonstrated P1/P2 product defect on a shipped search path.

## Governing Sources

AGENTS.md precedence. The Memorii specification sections 6, 10 and 11, storage details sections 1, 2 and 5-9, event model and implementation rules control. Scoped context, native host continuity, source ingestion, semantic temporal retrieval, memory from observations, prompt contracts and simulator separation refine those obligations. Frozen historical work manifests and experiment scores are evidence only. The design record gives the ordered manifest command, mapped callers and limitations.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| RF-01 Recover admitted originals | Spec 6.1, event replay | Retaining and finding | One eligible occurrence after interrupted retry irrespective of annotation | Compare receipt and original after restart | partial |
| RF-02 Isolate the whole read | Native authority, storage 2/5 | First binding | No unauthorized influence or completed release on drift | Enrolled and foreign same-task users, revoke at each handoff | partial |
| RF-03 Search independently of enrichment | Spec 10/11, storage 6/7 | Indexing, plan and generate | Eligible terms searchable on lost optional channel | Compare same population with stale and absent projections | partial |
| RF-04 Respect evidence and time | Temporal constraints, observation time | Lineage and time, expansion | No cross-cut data or inferred confirmation | Backdated correction, linked forward, stale branch | partial |
| RF-05 Bound search without choosing policies | Stakeholder instructions | Three decisions and limits | Independent controlled comparisons, no hidden defaults or repeat loops | Exact budget and exhaustion probes | complete |
| RF-06 Return support without writing truth | Implementation rules, scoped activation | Trial contracts and reader | Attributable sources, qualified shortfalls, graph ambiguity stands | Citation, contradiction, invalid response, mandatory overflow | complete |
| RF-07 Recover and withdraw safely | Native protected read, storage | Recovery and rollout | Old readers unaffected, no stale release | Stale worker, restart, opt-out and lock interruption | partial |
| RF-08 Distinguish retrieval and reasoning failures | Storage 8, simulator, user | Evidence and measurement | Isolate labels and sources. Separate selection losses, reader errors and cost | Paired sealed inputs and independent grader | partial |

## Contract And Evidence Boundaries

The proposed endpoint carries a closed scope and caller-independent configuration. Deeper access, model-processing permission and per-source verification lack the necessary owner distinctions. No executable names derive from planning coordinates. Request, evidence and limit fields are behavioral. Version 1 and algorithm numerals are legitimate. No generated authority consumes these Markdown changes.

## Confirmed Findings

### DREV-101: Separate a source read from model processing

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authority and architecture, tier 2 reliability
- Affected scenario and prevalence evidence: All current enrolled native messages that could be considered for model channels.
- Design location: retrieval_first_memory.md lines 179, 219, 286, 327 and 429.
- Governing source or requirement: Native host continuity, Native source and derived commit. RF-02 and RF-03.
- Expected behavior: Respect the sealed processing purpose before invoking a model.
- Design behavior: A narrowing profile mentions processing permission but resolves only command and read authority.
- Evidence: core/harness_state/native_sources.py:133 seals local processing with model none. write_authority.py:78 and native_processing.py:130 bind the separate local project producer.
- Impact: An implementer could infer that local inference is permitted on private user turns.
- Root invariant or contract boundary: The right to read cannot supply a new processing purpose.
- Equivalence class and adjacent bypasses inspected: Legacy and attested captures, local and recovery grants, embeddings, rewrites, rerankers, predicates, derived hints and readers.
- Positive behavior that must remain valid: Deterministic local search and separate authorized synthetic comparisons.
- Recommended invariant-level resolution: Declare the allowed non-model operations for this root. Keep model-consuming paths in the isolated trial dataset until compatible authority is designed and verified.
- Verification needed: Model-enabled configuration on either current source profile must cause zero model calls. Exercise allowed deterministic and synthetic paths separately.
- Evidence maturity affected: Design binding only. No implemented search route or operational defect claimed.

### DREV-102: Keep failed verification distinct from an excluded source

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Verification and integration, tier 2 reliability
- Affected scenario and prevalence evidence: Suppressed records alongside visible messages, or a missing admission pair during routine reads.
- Design location: retrieval_first_memory.md lines 208-219 and 369-374.
- Governing source or requirement: Storage section 1.4, RF-02, RF-03 and RF-07.
- Expected behavior: Skip only a positively proven exclusion and treat uncertainty as unavailable.
- Design behavior: The named resolver exposes one denial for both outcomes.
- Evidence: core/provider/runtime_source_authority.py:92-200 combines suppression, expiry, wrong identity, missing pair and malformed input. core/harness_state/native_sources.py:194-202 wraps failure with a fresh per-row time. Recent recall skips that denial at line 435.
- Impact: Skipping every denial can report a false empty or partial population. Rejecting every denial would hide valid siblings.
- Root invariant or contract boundary: Completeness requires classification before the refusal loses its meaning.
- Equivalence class and adjacent bypasses inspected: Source, index, admission revision, origin, time, suppression, failed decoding, scope, mixed and empty populations and legacy recall.
- Positive behavior that must remain valid: Legitimate exclusion preserves readable neighbors, current external refusal stays opaque.
- Recommended invariant-level resolution: Define a private outcome at the source authority under a single cut with current control rechecks. An undifferentiated failure must preclude success.
- Verification needed: Pair suppressed and broken records with and without matching neighbors, including validity boundaries, and verify release invalidation.
- Evidence maturity affected: Design binding only. No implemented search route or operational defect claimed.

### DREV-103: Bind the trial to actual capacity and execution limits

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Feasibility and governance, tier 1 usability
- Affected scenario and prevalence evidence: Longer histories, multiple enrollments and slow scoring can exceed different limits.
- Design location: retrieval_first_memory.md lines 131, 190 and 440, design.plan.md entrypoint ledger.
- Governing source or requirement: Release readiness native receipt constraints, .agents/PLANS.md production entrypoint and feasibility requirements, RF-01 and RF-07.
- Expected behavior: Distinguish task admission, per-scan and end-to-end response limits and exact callers.
- Design behavior: Only scan and bytes are explicit. The plan attributes planning to the result consumer.
- Evidence: core/consolidation/runtime_outputs.py:18, persistence/runtime_api.py:310 and runtime_repository.py:259 bound the task at 64 distinct pairs. sidecar.py:101,696,743 imposes two seconds. execution/service.py:174 plans and :402 consumes.
- Impact: A 65th retained source can lack a receipt indefinitely. CPU trial time cannot predict serving latency.
- Root invariant or contract boundary: Limits must be owned at each transition.
- Equivalence class and adjacent bypasses inspected: Distinct and duplicate pairs, cross-enrollment accounting, sentinel, retries, command and socket paths, planner versus execution and suppression recovery.
- Positive behavior that must remain valid: Keep exact committed retry and existing native limits.
- Recommended invariant-level resolution: Record existing owners, non-recoverable capacity while unchanged and separate direct comparisons from the native envelope.
- Verification needed: Inspect planner and recovery callsites and require capacity, replay and deadline proofs.
- Evidence maturity affected: Design binding only. No implemented search route or operational defect claimed.

### DREV-202: Prove who initiated the search

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authorization, tier 2 reliability
- Affected scenario and prevalence evidence: Every ordinary client in the enrolled session also possesses a native bearer.
- Design location: retrieval_first_memory.md lines 163 and 179-208.
- Governing source or requirement: Native host continuity, RF-02 and trial operator-only scope.
- Expected behavior: Require explicit operator intent and the native reader grant together.
- Design behavior: The opt-in profile and shared enrollment bearer do not distinguish a user-triggered operator from an adapter.
- Evidence: core/harness_state/managed_enrollment.py:233 resolves an enrollment read. Existing Pi and OpenClaw sidecar transports use the same credential.
- Impact: A normal host could call a deeper search intended for an operator.
- Root invariant or contract boundary: Caller authentication and operator initiation are separate.
- Equivalence class and adjacent bypasses inspected: Direct and automatic requests, reused bearer, installation mode, expiry, config replacement and protected release.
- Positive behavior that must remain valid: Existing ordinary recall stays available.
- Recommended invariant-level resolution: Confine invocation to an operator-owned path or bind each request to independently authenticated operator action.
- Verification needed: Compare a bare enrolled request, wrong operator binding, valid invocation and withdrawal during work.
- Evidence maturity affected: Design binding only. No implemented search route or operational defect claimed.

### DREV-302: Verify that each accepted source set actually supports the label

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: evidence_action
- Confidence: high
- Finding type: Evaluation, tier 2 quality
- Affected scenario and prevalence evidence: One of 30 questions has a concrete signer-identity ambiguity in its required-only packet.
- Design location: retrieval_first_memory.md lines 40-74 and 470-488.
- Governing source or requirement: memory_from_observations.md acceptance and diagnostics, RF-04, RF-06 and RF-08.
- Expected behavior: Evaluate what the reader can establish using the exact rendered input.
- Design behavior: The design counts source set inclusion without requiring a check of the visible attribution.
- Evidence: evals/source_extraction/message_search/references.json:30 and assessment.py:16. The signed staging control [24,26] names Ellis as required but shows only speaker 3 signing.
- Impact: A reasonable abstention can be scored as a reasoning failure. This biases selection.
- Root invariant or contract boundary: Source ID coverage and sufficiency are separate measurements.
- Equivalence class and adjacent bypasses inspected: Alternative sets, branch variants, omitted pointers, anonymous speakers, both readers, disputed revision and negative cases.
- Positive behavior that must remain valid: Historical scores and seals remain frozen.
- Recommended invariant-level resolution: Disclose the ambiguous control and require preflight of each rendered alternative independently of outputs.
- Verification needed: Compare verified, unknown and different signers. Separate label insufficiency from ranking and reading errors.
- Evidence maturity affected: Design binding only. No implemented search route or operational defect claimed.

## Requirements Coverage

Eight requirements traced. The open choices are intentional. Five findings affect the integration envelope or interpretation of grades.

## Architecture And Feasibility

The enrollment and receipt checks in core/harness_state/native_sources.py and the sidecar release path are usable precedents. Existing optional scoped context accepts semantic and episodic records. Provider source admission retains internal-control rows. Neither exposes a general evidence search. The new route and search profile have zero production callers today. The direct Postgres pilot measured a separate, synthetic search path. No comparison proves full trial feasibility under native limits.

## Failure, Security, And Operations

The shape of a fallback, worker fencing and withdrawal is explicit. The current resolver hides failure classes and the current socket time budget constrains every native channel. These facts must be reflected in the owning contract.

## Verification And Evidence Maturity

All eight requirements are at design maturity for the new path. Existing source capture, planner and release behavior are implemented separately. Local checks covered 177 identity and 30 planner and scoped-context tests, plus links, working-tree isolation and report structure. They exercise existing contracts only. Matching saved seals link 30 reader comparisons to 30 rankings. All 30 candidate pools held accepted evidence, falling to 28 at twelve and 23 at six. None of the fourteen retries added evidence. Luna had two failures with sufficient minimum sources. No independent implementation, required CI result for a new API, live rerun or operational validation is claimed.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Corpus dependence | One small synthetic business | Misleading gains | Fresh multilingual and longer paired histories | Actual transfer unknown | open |
| Missing context or noise | Pruning or overlong packets | Unsupported conclusion | Compare complete alternatives, citation checks and abstention | Policy benefit unknown | open |
| Runtime expense | Local index and per-pair inference | Timeouts | Bound work and measure cold latency separately | Real operator latency unknown | open |
| Authority drift | Suppression or profile withdrawal | Invalid evidence | Protected release, fail closed on change | Requires real path testing | specified |

## Rejected Or Consolidated Findings

All nine submissions reconciled against source. DREV-201 and DREV-301 duplicate DREV-102. DREV-203 and DREV-303 consolidate with DREV-103. The processing aspect of DREV-202 duplicates DREV-101. Its initiation concern is distinct. No concern requires changing the three open decisions.

## Required Changes Before Approval

Return the four conformance actions and one bounded evidence action as a single batch to the design writer. Re-freeze and review the material authority change in full.

## Non-Blocking Follow-Ups

Keep context size, selection and follow-up unresolved within the trial. Evaluate conditional answers on unseen data before picking a winner.

## Final Outcome

Changes required. First full review closed on its original baseline. The investigation pauses for a separate design revision.

## Review Limitations

Design inspection and selected existing tests only. No new service, SQL engine, reader, policy, paid call, rollout, agent hook or deployment was exercised. The report validator checks structure only. See docs/work/retrieval-first-memory/design-review.plan.md for review cadence and scope.
