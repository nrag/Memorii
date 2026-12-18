# Design Review: Retrieval-first memory for message-backed questions

## Review Metadata

- Review ID: evidence-selection-final
- Review mode: full, fresh independent final cohort
- Review outcome: Approved with follow-ups
- Design path: docs/design/retrieval_first_memory.md and docs/design/memorii_spec.md section 10.6
- Design baseline: SHA-256 4c7ff9d84eb6c0754b87f7f3b1eed54e2e1418ced09c219214ca77dbd419cd77 and 3f453cc758b6dcf66910c0804d80237840200e345dc1c2923427741f3d71dbdf, respectively
- Implementation baseline: c0d837c4f81973146e6bf2fc5422f73e6856c8c7 plus uncommitted prototypes. See the [design ledger](../../work/retrieval-first-memory/evidence-selection.plan.md).
- Review date: 2026-12-16
- Reviewers: fresh_spec, fresh_correct, fresh_test and coordinating reviewer
- Included scope: Level 2 opt-in retrieval design, evidence selection, authority and failure handling, Level 1 direct comparison
- Excluded scope: production readiness, new permissions, implementation sign-off, changing the scorer or selecting production defaults

## Executive Assessment

The revised design can guide a controlled trial. Reconsider already available
evidence before another lookup. The inherited reader table has a minor
labeling issue documented below. No P1, P2 or required conformance change
remains under the stated scope.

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
| Separate candidate search and reader selection | User, index design and original comparisons | Planning, needs and bounded selection | Keep original candidates and check support before more work | Examine billing and revision losses | Specified |
| Permit focused queries under one budget | Retrieval policy and grant | Revisit a gap, limits | No widening, circular seeds, stale results or unbounded work | Trace planner inputs, stop and failure behavior | Specified, prior ambiguity resolved |
| Attribute gains and losses fairly | Frozen evaluator and user | Fixed candidates, comparison and assessment | Same branches, grader, eligible pool and bounds. Distinguish reader error. | Verify ranking identity, outcomes and controls | Measured control, new comparisons specified |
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

### DREV-601: Historical reader inputs were paired at different sizes

- Product priority: P3
- Approval disposition: follow_up
- Remediation eligibility: record_only
- Confidence: high
- Finding type: verification and documentation, tier 2 clarity
- Affected scenario and prevalence evidence: All 30 historical required-source controls have fewer than six messages.
- Design location: retrieval_first_memory.md line 76, historical reader table
- Governing source or requirement: RF-08 and ES-03 distinguish paired readers from equal-size selector trials.
- Expected behavior: Compare readers on the same packet within each pair. Report actual packet sizes per policy.
- Design behavior: An inherited heading says six sources within each pair, which describes only the retrieved packets.
- Evidence: pg_search/answer.py:35 and message_search/assessment.py:50 use the first accepted proof for the required-only control. In postgres-reader-audit.lIn6uW6B/comparison.json there are 15 one-message, 10 two-message and five three-message control packets per model. The coordinator and reviewer verified all within-pair hashes.
- Impact: The label could imply the historical reader control was a fixed-size ranking comparison. No score, pairing or new selection control changes.
- Root invariant or contract boundary: Pair equality across readers is independent of size across policies.
- Equivalence class and adjacent bypasses inspected: Both readers, both retrieval baselines, required-only controls, all 30 questions and the new packet identity checks.
- Positive behavior that must remain valid: Keep the historical scores, exact pairings and the six-source control in the new experiment.
- Recommended invariant-level resolution: At the next edit label the column "Same packet within each reader pair" and distinguish six retrieved messages from one to three required messages.
- Verification needed: Group visible counts by policy and compare reader packet hashes for each question. Completed during review.
- Evidence maturity affected: Reporting clarity only. No production evidence.

## Requirements Coverage

The requirements and correctness reviewers approved. The evidence reviewer
approved with a documentation follow-up. The coordinator reconciled the
parent requirements, index commitments and ES-01 through ES-04. Both
normative document hashes were unchanged during the review. The three
empirical choices remain open.

DREV-201 is closed. Initial rewrites use the question alone. The section
"Count searches by what they use" distinguishes traversal and rescoring
from a dependent query, including SQL feedback that can admit new rows.
At zero rounds the latter cannot run. With one round a failed lookup spends
the reservation. Concurrent workers recheck the gap against the latest
combined results. The historical prototype is explicitly a weaker system.

DREV-101 and duplicate DREV-301 are closed. Use the ordered Luna focused
lists, reconstructed from baseline and first-stage outputs. The fresh
evidence reviewer and coordinator matched all thirty lists and packet
digests. The other Luna view changes six lists despite equal totals.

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

The earlier ambiguities are resolved in the [revised design](../../design/retrieval_first_memory.md).
No product defect follows from the lack of an installed implementation for
a proposed interface. The development scores establish no reader advantage.

## Required Changes Before Approval

None for the recorded Level 2 design scope. No external blocker.

## Non-Blocking Follow-Ups

Carry the historical packet-size clarification in DREV-601 into the next
document revision. The independent checks used 30 paired historical cases.
PostgreSQL and prior SQLite packets each contain six sources in every case.
Required-only controls use one to three. Reader packet hashes match in
all 30 cases for every policy.

## Final Outcome

Approved with follow-ups. The next design-supported experiment is a controlled selector comparison
on the frozen first-pass candidates. No model or budget default is approved.

## Review Limitations

Review concerns the documented opt-in trial and experiment design only.
No runtime or deployment was approved. The frozen comparison cannot
establish generalization, optimal packet size or answer accuracy.
