# Design Review: Retrieval-first memory

## Review Metadata

- Review ID: reviewed-architecture
- Review mode: full
- Review outcome: Approved
- Design path: docs/design/retrieval_first_memory.md and the aligned specification, storage and temporal changes
- Design baseline: b58a03d250ec419ce01cf4c531b665ac8f54f59a42b0f5ae29fd395accb27a74
- Implementation baseline: codex/extraction-recovery bc2816c13d0e582e589efd4fb616e02b74f8dc76 with local pilot evidence as documented in docs/work/retrieval-first-memory/design.plan.md
- Review date: 2026-12-16
- Reviewers: retrieval_spec_final, retrieval_correct_final, retrieval_test_final with distinct read-only mandates with coordinator reconciliation
- Included scope: Level 2 trial design, operator journey, validation, isolation, replay, diagnostics and evaluation
- Excluded scope: policy selection, implementation approval, migration to a persistent index, public rollout, agent integrations, certification

## Executive Assessment

The contract separates admissible evidence, search and interpretation. It preserves the three open comparisons and can be evaluated without giving the model authority over relevance filters, memory or execution. The native trial and synthetic study have different permissions and feasibility envelopes.

## Governing Sources

AGENTS.md precedence. The Memorii specification sections 6, 10 and 11, storage details sections 1, 2 and 5-9, event model and implementation rules control. Scoped context, native host continuity, source ingestion, semantic temporal retrieval, memory from observations, prompt contracts and simulator separation refine those obligations. Frozen historical work manifests and experiment scores are evidence only. The design record gives the ordered manifest command, mapped callers and limitations.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| RF-01 Recover admitted originals | Spec 6.1, event replay | Retaining and finding | One eligible occurrence after interrupted retry irrespective of annotation | Compare receipt and original after restart | complete for trial design |
| RF-02 Isolate the whole read | Native authority, storage 2/5 | First binding | No unauthorized influence or completed release on drift | Enrolled and foreign same-task users, revoke at each handoff | complete for trial design |
| RF-03 Search independently of enrichment | Spec 10/11, storage 6/7 | Indexing, plan and generate | Eligible terms searchable on lost optional channel | Compare same population with stale and absent projections | complete for trial design |
| RF-04 Respect evidence and time | Temporal constraints, observation time | Lineage and time, expansion | No cross-cut data or inferred confirmation | Backdated correction, linked forward, stale branch | complete for trial design |
| RF-05 Bound search without choosing policies | Stakeholder instructions | Three decisions and limits | Independent controlled comparisons, no hidden defaults or repeat loops | Exact budget and exhaustion probes | complete for trial design |
| RF-06 Return support without writing truth | Implementation rules, scoped activation | Trial contracts and reader | Attributable sources, qualified shortfalls, graph ambiguity stands | Citation, contradiction, invalid response, mandatory overflow | complete for trial design |
| RF-07 Recover and withdraw safely | Native protected read, storage | Recovery and rollout | Old readers unaffected, no stale release | Stale worker, restart, opt-out and lock interruption | complete for trial design |
| RF-08 Distinguish retrieval and reasoning failures | Storage 8, simulator, user | Evidence and measurement | Isolate labels and sources. Separate selection losses, reader errors and cost | Paired sealed inputs and independent grader | complete for trial design |

## Contract And Evidence Boundaries

The native binding is confined to an operator using existing owner verification and an exact enrolled source. The ordinary adapter bearer cannot start this action. Read access confers no model-processing purpose. The framework-neutral retrieval owner accepts a validated population, never a grant minted by the query. Local model, PostgreSQL and inference comparisons are limited to the isolated synthetic evaluator. The original internal visibility and closed public APIs survive. New protocol fields and the proposed operator command are behavioral names with a genuine protocol version. The design adds no executable schema, generated identity, exception, registry member or gate pin. The review compared the normative diff to the four-file manifest, existing event authority and workflow references.

## Confirmed Findings

None outstanding at this scope. The initial findings are recorded with their classifications in initial-architecture.md.

## Requirements Coverage

All eight requirements reconstructed independently and compared with the design ledger. Scope and data availability determine the eligible arm. The design specifies a new operation without claiming the existing implementation already provides it. The fresh spec auditor confirmed source precedence, classification and acceptance criteria. The correctness reviewer confirmed operator and native control boundaries and flagged the unverified cold-start budget as a trial risk. The verification reviewer confirmed the revised controls, failure matrix and score limitations. All three independently verified the ordered revision and approved this scope.

## Architecture And Feasibility

The enrollment and receipt checks in core/harness_state/native_sources.py and the sidecar release path are usable precedents. Existing optional scoped context accepts semantic and episodic records. Provider source admission retains internal-control rows. Neither exposes a general evidence search. The new route and search profile have zero production callers today. The direct Postgres pilot measured a separate, synthetic search path. No comparison proves full trial feasibility under native limits.

## Failure, Security, And Operations

The native binding separates the task-wide 64 distinct source pairs from the 256-receipt scan cap and two-second protected release. Source eligibility has three internal outcomes at one recorded cut. Unavailable verification invalidates a search even if other matches exist. Task denial, late correction, revocation and cleanup failures are covered by the failure and release rules. Existing operation recovery remains separate from rebuilding a disposable projection. The existing publication fence in core/storage_administration/service.py can involve manifest verification. No latency result is available for the proposed end-to-end operator action. Bound lock acquisition and include cold-start and contention in the future timing checks.

## Verification And Evidence Maturity

All eight requirements are at design maturity for the new path. Existing source capture, planner and release behavior are implemented separately. Local checks covered 177 identity and 30 planner and scoped-context tests, plus links, working-tree isolation and report structure. They exercise existing contracts only. Matching saved seals link 30 reader comparisons to 30 rankings. All 30 candidate pools held accepted evidence, falling to 28 at twelve and 23 at six. None of the fourteen retries added evidence. Luna missed two answers with complete source IDs in the PostgreSQL selection. The separate required-only control includes the disputed signer. No independent implementation, required CI result for a new API, live rerun or operational validation is claimed.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Corpus dependence | One small synthetic business | Misleading gains | Fresh multilingual and longer paired histories | Actual transfer unknown | open |
| Missing context or noise | Pruning or overlong packets | Unsupported conclusion | Compare complete alternatives, citation checks and abstention | Policy benefit unknown | open |
| Runtime expense | Local index and per-pair inference | Timeouts | Bound work and measure cold latency separately | Real operator latency unknown | open |
| Authority drift | Suppression or profile withdrawal | Invalid evidence | Protected release, fail closed on change | Requires real path testing | specified |

## Rejected Or Consolidated Findings

The initial review (SHA-256 9afeda6d5d2870bb20937250f172fdce569b0e9b733569b09d00df87e503d0a2) remains immutable. The coordinator checked each family against the sources cited there.

| Prior finding | Disposition | Evidence in revised contract |
| --- | --- | --- |
| DREV-101 | resolved | Two permitted input paths, lines 195-210. Native deterministic only, including legacy and attested user turns. No processing right inferred. |
| DREV-102, DREV-201, DREV-301 | resolved as one family | Authoritative eligibility, lines 296-321. Verify or positively exclude at one cut. Fail the read on uncertainty. Preserve existing opaque resolver behavior. |
| DREV-103, DREV-203, DREV-303 | resolved as one family | Admission bounds and limits at lines 139 and 527. Ledger separates execution/service.py:174 from :402 and names both suppression paths. |
| DREV-202 | resolved | Operator invocation and release, lines 212-294. Existing bearer alone is insufficient. |
| DREV-302 | resolved | Original grade caveat and source-only review at lines 81 and 575. The signer identity is not visible. Disputed cases get separate reporting. |

## Required Changes Before Approval

None for the stated architecture scope. No permission to implement or enable a new entry point is implied.

## Non-Blocking Follow-Ups

Keep the explicit policy comparisons open. Demonstrate protected handoff and deadlines on the real installed path under cold start and lock contention in a later implementation. Validate support on unseen, multilingual and longer synthetic histories with a separately reviewed scoring set.

## Final Outcome

Approved. No unresolved validated findings remain under the recorded trial scope, sources and review method. This is a design disposition only.

## Review Limitations

Design inspection and selected existing tests only. No new service, SQL engine, reader, policy, paid call, rollout, agent hook or deployment was exercised. The report validator checks structure only. See docs/work/retrieval-first-memory/design-review.plan.md for review cadence and scope.
