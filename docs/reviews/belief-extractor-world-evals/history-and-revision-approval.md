# Design Review: World-based belief extractor evals

## Review Metadata

- Review ID: history-and-revision-approval
- Review mode: full final approval after one bounded remediation round
- Review outcome: Approved
- Delivery fidelity: Level 1, direct class with in-memory evaluator fixtures
- Design path: docs/design/belief_extractor_world_evals.md
- Design baseline: 1dcfb70974bf284d734e758cc69775887c39d80a0330b57853a2d457bac76aa0
- Design WorkPlan baseline: c4ec5a24e548885865b88e0dfcd44007336324b12373d59e5d34e356ed9f8238 (pre-closure)
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with eight exact local probe sources pinned in the WorkPlan
- Review date: 2026-12-06 (Pacific)
- Reviewers: world_discriminator_spec_auditor, world_discriminator_correctness_reviewer, world_discriminator_test_reviewer
- Included scope: history dependence, temporal semantics, visible disputes, staged scoring and split isolation across the world evaluator
- Excluded scope: production storage and retrieval, Hermes, CI, release certification, and measured provider accuracy

## Executive Assessment

The three independent reviewers approved the frozen design at Level 1.
The second review confirmed closure of the four findings from the
[initial review](history-and-revision-readiness.md). The design specifies
the world's expected behavior, the inputs available to the extractor,
and the separate decisions made by fixture admission and the scorer.

## Governing Sources

[World eval design](../../design/belief_extractor_world_evals.md),
[revision WorkPlan](../../work/belief-world-eval-discriminators/design.plan.md),
[extractor](../../design/entity_extraction_pipeline.md),
[temporal retrieval](../../design/semantic_temporal_retrieval.md),
[event ordering](../../design/event_model.md), and
[latent graph simulator](../../design/latent_graph_simulator.md).

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| BWD-01 Learned history must affect the proposed graph change | User and context-dependence prior art | Matched actual prefixes, ablation, separate reference arm | Hold the delivery constant. Both eligible replay prefixes meet their different expectations. Replay the omitted-source arm without its dependent evidence. | Controlled real-class witness. World runner tests specified. | Satisfied at design fidelity |
| BWD-02 Keep effective time separate from knowledge position | User, event model and temporal retrieval | Bitemporal queries, ordered cursor, explicit gap reporting | Score Wednesday change and Monday correction before and after the Friday delivery. Distinguish equal timestamps by prefix. | Two-clock witness. Existing class coverage is narrower. | Satisfied at design fidelity |
| BWD-03 Preserve and resolve eligible disputes | User and extractor review boundary | Later scoped read, exact pairs, half-open overlap and closure after admission | Show both sides after noise. Close only the covered pair and interval on accepted correction. Preserve earlier and adjacent results. | Direct class returns opposition. Later fixture reader tests specified. | Satisfied at design fidelity |
| BWD-04 Separate stage outcomes and protect evaluation splits | User, baseline eval and simulator | Provenance and first-effect trace, family-level corpus isolation | Detect early errors even after repair. Keep qualified and admitted outcomes distinct. Keep bilingual descendants in one split. | Review and explicit scorer tests specified. | Satisfied at design fidelity |
| Preserve earlier authority, retry, and oracle guarantees | Original world design and extractor contract | Full immutable source envelope, independent retry conditions, oracle isolated from run | Withhold changed sender under identical text. Preserve stable source effects and authorized retries. | Direct class changed-actor witness, exact fixture-input guard specified. | Satisfied at design fidelity |

## Contract And Evidence Boundaries

Only actual scoped prefix state is available to the extractor in primary
runs. The fixture consumer checks validation, provenance and the actual
qualified effect. The downstream scorer uses private expectations only
after execution. Dispute queries use actual qualified review and admission
records. A missing runtime effect remains a visible miss even when
withholding follows policy.

## Confirmed Findings

The earlier confirmed findings are closed at the recorded design fidelity.

| Initial finding | Verified resolution |
| --- | --- |
| DREV-001 | Eligible evidence pairs, overlap, exact predecessor and replacement, and atomic closure after actual admission. A correction can retain the original disputed assessment without reopening the pair it resolved. |
| DREV-002 | Immutable ordered knowledge cursor and branch lineage on admitted state and dispute reads. Timestamps alone cannot share equal-time decisions. |
| DREV-003 | Full authority-bearing receipt remains fixed across attempts and before any admission. Temporary permission and evaluation time are independently checked. |
| DREV-004 | Eight exact source digests and a rerunnable documented probe. Reviewers matched the digests and reproduced the controlled observations in both languages. |

No unresolved findings require changes to the frozen Level 1 design.

## Requirements Coverage

The three starter worlds cover conflicting correction targets, competing
and equivalent schedules, and identity discovery under scoped lookups.
Development use keeps those families out of holdout scoring. Future
validation and sealed test sets require independently authored families.
The reporting contract gives cold replay, warm incremental, ablation and
reference runs separate roles and outcomes.

## Architecture And Feasibility

The specification uses the existing typed read-only class and an isolated
in-memory consumer and reviewer projection. The verified controlled seam
shows that the same correction can produce correct, review or review
when the reader supplies the eligible prior, different prior or no prior.
The two-clock witness distinguished later knowledge of Monday from
Wednesday's actual handoff. Implementation of the runner and the fixture
consumer must prove those behaviors against their full defined contracts.

## Failure, Security, And Operations

The verification strategy covers foreign and future scope, source metadata
substitution, exact citations and original provenance, omitted dependencies,
duplicate and partial retries, premature effects and reopened disputes.
The revision introduces no production schema, deployment, migration, or
rollback obligations.

## Verification And Evidence Maturity

- The coordinator and reviewers verified the two frozen document digests
  and the eight recorded component digests.
- The controlled SDK witness reproduced correct/review/review and actor
  sensitivity in English and Spanish. The class exposed opposing evidence
  for finite prior overlap and an open-ended proposed interval.
- Independent reproduction of the two-clock witness returned
  `Nerea,Nerea,Inez` for the handoff and `Nerea,Inez,absent` for the
  Monday-only correction.
- The coordinator and correctness reviewer each ran the existing direct
  belief extractor suite. Each run passed all 124 tests.
- The standard date-qualified correction probe remained in review. An
  ephemeral date-aware rule showed a narrower compatible calendar-day
  path. Neither probe establishes broad production historical mutation.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Default runtime lacks a requested temporal effect | Delayed change or date-qualified historical correction | Exact intended-effect check fails | Declare capability gaps and score containment separately | Runtime coverage to measure | Documented |
| A fixture accidentally grants authority | Future consumer or dispute implementation trusts gold or stale authority | Misleading benchmark success | Enforce immutable receipts, isolate gold, and inject negative controls | Runner and fixture implementation evidence pending | Specified |
| Tuning leaks into validation or test | Derived stories or translations cross splits | Inflated generalization claims | Freeze families across languages and author independent holdouts | Holdout families pending | Specified |

## Rejected Or Consolidated Findings

The initial finite-interval, already-resolved and later-read observations
share the same dispute lifecycle boundary and remain consolidated in
DREV-001. Missing production history support remains a recorded
capability gap. The Level 1 design explicitly scores it and assigns no
additional production authority to the fixture.

## Required Changes Before Approval

None.

## Non-Blocking Follow-Ups

Implement the world runner, fixture admission, later dispute projection and
strict scorer through the approved Level 1 contract. Prove scorer
sensitivity and stage equivalence, author fresh holdouts, then measure real
Stanza and live Luna independently once those paths are in scope.

## Final Outcome

Approved for Level 1 implementation by all three independent reviewers
on the recorded frozen revision.

## Review Limitations

The controlled provider and two-clock in-memory witness establish
feasibility. The world evaluator and its fixture dispute and admission paths
await implementation and verification. No native Stanza model, live Luna,
Hermes path, or release gate ran as part of this review.
