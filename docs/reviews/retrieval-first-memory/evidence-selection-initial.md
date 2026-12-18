# Design Review: Retrieval-first memory for message-backed questions

## Review Metadata

- Review ID: evidence-selection-initial
- Review mode: full, initial independent cohort
- Review outcome: Changes required
- Design path: docs/design/retrieval_first_memory.md and docs/design/memorii_spec.md section 10.6
- Design baseline: SHA-256 b3c67873c400e689126f9a681ad4374cc4ab88d0078b2df65b351b1b7ada6634 and 3f453cc758b6dcf66910c0804d80237840200e345dc1c2923427741f3d71dbdf, respectively
- Implementation baseline: c0d837c4f81973146e6bf2fc5422f73e6856c8c7 plus uncommitted prototypes. See the [design ledger](../../work/retrieval-first-memory/evidence-selection.plan.md).
- Review date: 2026-12-16
- Reviewers: search_spec, search_correct, search_test and coordinating reviewer
- Included scope: Level 2 opt-in retrieval design, evidence selection, authority and failure handling, Level 1 direct comparison
- Excluded scope: production readiness, new permissions, implementation sign-off, changing the scorer or selecting production defaults

## Executive Assessment

Close the distinction between independent rewrites and follow-ups before approval. The cohort found no demonstrated P1 or P2 runtime defect. Two readers also flagged an ambiguity in reproducing the historical control.

## Governing Sources

AGENTS and .agents/PLANS.md govern this review. In order of authority,
memorii_spec.md, memorii_storage_details.md, event_model.md and
docs/IMPLEMENTATION_RULES.md constrain the detailed design. Temporal retrieval,
native host continuity and prompt contracts govern the corresponding boundaries.
Historical pilots supply observations only.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| Retain originals and their history | Spec 10.6, storage 1.4 | Admission, indexes and recovery | Recall survives optional processing loss. Corrections preserve history. | Inspect writer and source authority boundaries | Specified |
| Preserve scope, time, origin and authorization | Spec 10.6, temporal and host contracts | Input paths, eligibility and release | No unverified, revoked, future or other-branch input. No new native inference. | Trace capture to release, denied and stale cases | Specified |
| Separate candidate search and reader selection | User, index design and original comparisons | Planning, needs and bounded selection | Keep original candidates and check support before more work | Examine billing and revision losses | Covered, reproduction note below |
| Permit focused queries under one budget | Retrieval policy and grant | Revisit a gap, limits | No widening, circular seeds, stale results or unbounded work | Trace planner inputs, stop and failure behavior | Partial, DREV-201 |
| Attribute gains and losses fairly | Frozen evaluator and user | Fixed candidates, comparison and assessment | Same branches, grader, eligible pool and bounds. Distinguish reader error. | Verify ranking identity, outcomes and controls | Verified with follow-up |
| Separate release and reasoning | Spec, implementation rules | Packet and reader contract | Original citations, visible limitations, no write or action | Examine signed and unsigned forks, attribution and insufficient proof | Specified |

## Contract And Evidence Boundaries

The planner can suggest where to look. Only the source owner can admit a
version, establish time and authorize disclosure. Query text has no authority.
The storage and temporal bindings, preflight and negative matrix in the
design ledger remain applicable. No new executable identities, migrations,
public enums, generated authority, workflow pins or credential grants.
Identifiers in reports are review metadata. The two storage-independent
design changes preserve current clients and existing gate ownership.

## Confirmed Findings

### DREV-201: Apply the same gap check to every dependent query

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: architecture, tier 2 reliability
- Affected scenario and prevalence evidence: Both planned paths allow optional rewrites. An enabled rewrite with zero follow-ups exposes the ambiguity. No production caller or demonstrated deployed defect.
- Design location: retrieval_first_memory.md lines 337, 552, 606 and 815
- Governing source or requirement: Spec 10.6 and ES-01/02 require checking the available evidence before a focused search.
- Expected behavior: Only question-derived subqueries can run in initial planning. Inspect the candidates before any result-dependent search.
- Design behavior: Initial planning permits dependent terms from the eligible population. Later rules govern follow-ups separately.
- Evidence: The proposed owner captures the whole eligible population. The pilot instead limits the planner's view in iterative_search/pilot.py at line 90. pg_search/pipeline.py at line 146 also has an internal retry loop.
- Impact: Calling the same dependent search a rewrite could bypass visibility, novelty and round limits.
- Root invariant or contract boundary: Classify by information dependency and requested work, independent of the operation name.
- Equivalence class and adjacent bypasses inspected: Native and synthetic planning, independent rewrites, population-derived anchors, alternate routes, SQL retries, rescoring, expansion and selection.
- Positive behavior that must remain valid: Question-only rewrites, bounded traversal of declared connections and evaluating already admitted IDs keep their distinct budgets.
- Recommended invariant-level resolution: One need check, visible original binding, attempted-query ledger and follow-up allowance for every result-dependent search.
- Verification needed: Cross zero and one round with available rewrites. Reject unseen terms, unnecessary retries, budget-only gaps and repeated proposals. Permit a useful new search within limits.
- Evidence maturity affected: Proposed contract only. No activation or change to historical scores.

### DREV-101: Distinguish the saved control from intermediate lists

- Product priority: P3
- Approval disposition: follow_up
- Remediation eligibility: record_only
- Confidence: high
- Finding type: verification, tier 2 reproducibility
- Affected scenario and prevalence evidence: The planned selection trial has two planners with focused lists and two Luna treatments with identical aggregate scores. This is a documentation ambiguity in a future experiment.
- Design location: retrieval_first_memory.md lines 719 and 759, evidence-selection.plan.md line 92
- Governing source or requirement: ES-03 and ES-04 require fixed rankings and a reproducible six-message control.
- Expected behavior: Identify a single first-pass result for each question, preserving the branch and order.
- Design behavior: Refers to a saved ranking before pass two and describes the extra pass as mandatory in the planning record.
- Evidence: iterative_search/run.py lines 33 and 155-172 assemble named views after both batches. The second pass is conditional. Luna's two arms differ on six ordered twelve-message lists.
- Impact: A replay could compare unequal inputs despite equal aggregate scores.
- Root invariant or contract boundary: Input identity precedes scoring.
- Equivalence class and adjacent bypasses inspected: Baseline, text, Apple, Luna, first-stage search alone, focused and iterative views, inactive cases and both forks.
- Positive behavior that must remain valid: Keep the original scores for all arms and include unchanged cases.
- Recommended invariant-level resolution: Identify the sealed Luna focused view in the reproduction record.
- Verification needed: Rebuild all 30 lists from original and first-stage queries only and check every rendered control packet.
- Evidence maturity affected: The coordinator reproduced all 30. No score changed.

## Requirements Coverage

The inherited RF-01 through RF-08 and IDX-01 through IDX-05 boundaries were inspected alongside ES-01 through ES-04. The spec and test reviewers recommended approval with follow-ups. The correctness reviewer required a change. The coordinator confirmed the zero-round counterexample in the planning and profile sections.

## Architecture And Feasibility

NativeSourceService.recall currently reads recent messages. The proposed
owner-operated deterministic search is distinct and has zero production
callers. Synthetic planner requests consume visible text, the question and
prior queries. The local Postgres search uses validated pointwise scores.
The pilot's interleaving of populated ranks can drop a connection even
when a single list would have retained it. Designer and evaluator can check
the loss against the source IDs without giving the planner the reference sets.

## Failure, Security, And Operations

Recheck permissions and lineage through release. Distinguish an optional
planning failure from inability to establish access, verify originals or
complete required work. Shared request ceilings include retries. Keep model
processing out of the native trial. Retain actual failed attempts in the
synthetic evaluation. Profile withdrawal remains the rollback path.

## Verification And Evidence Maturity

Using saved artifacts, the coordinator validated both experiment identities,
score caches, registered revisions, branch inputs, per-query ranking order,
sealed lists, packets and strict assessments. The two experiments differ
in planning mode. The 30-question PostgreSQL control reached 23 complete sets
at six. Apple reached 24 and Luna 26. The first Luna pass reached 30 at twelve.
This is local verification of saved direct results. It is neither independent
implementation nor operational evidence. No provider or agent run was needed.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Noisy follow-ups | Already adequate evidence | Displaced support and wasted cost | Inspect existing candidates, limit work and count losses | Incomplete need detection | Open empirical question |
| Misleading proof | Hidden attribution or incompatible alternatives | False credit | Audit visible packets, keep strict grades separate | One development world | Requires transfer trials |
| Scope drift | Cross-branch or stale dependency | Unauthorized evidence | Check closure, suppression and release | Native path unimplemented | Specified only |

## Rejected Or Consolidated Findings

DREV-301 duplicates DREV-101. Both reviewers independently identified the same difference between a raw follow-up list and the merged focused ranking. A separate reviewer reconstructed the rankings and confirmed the observed counts. This is corroboration of the saved measurements only.

## Required Changes Before Approval

Resolve DREV-201 in the linked design plan before approval. One correction to the query boundary covers all search routes.

## Non-Blocking Follow-Ups

DREV-101 is a reproducibility clarification for the next experiment. No product revision is justified by this observation.

## Final Outcome

Changes required. Return the architecture issue to the design writer. Freeze and independently review the whole revised contract.

## Review Limitations

Review concerns the documented opt-in trial and experiment design only.
No runtime or deployment was approved. The frozen comparison cannot
establish generalization, optimal packet size or answer accuracy.
