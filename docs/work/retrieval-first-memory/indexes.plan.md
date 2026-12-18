# Secondary search indexes and evidence expansion

- Work ID: retrieval-indexes
- Work type: design
- Delivery fidelity: Level 2, same bounded opt-in trial as the parent
- Status: complete
- Coordinator: main thread, sole writer
- Created: 2026-12-16
- Last updated: 2026-12-17
- Parent WorkPlan: design.plan.md
- Related WorkPlans: ../contextual-extraction/projection-search.plan.md
- Canonical inputs: parent design at c0d837c4, stakeholder decisions, sealed Vineyard experiment
- Expected outputs: aligned specification, storage, temporal and retrieval-first design

## Objective and problem definition

A user asking about prior messages needs the originals even if extraction
fails. A search relying on literal wording can miss a supplier's terms or a
correction. Incorporate four stakeholder choices and explain the remaining
selection tradeoff without changing a reader, trial limit or search policy.

## Completion contract and scope

Amend the parent design at its existing fidelity. Preserve its eight requirements
and three open policy choices. Provide checkable examples, a source-to-index
contract, failure handling, comparisons and independent design review. The
adopted indexes apply where processing is permitted. No implementation, model
calls, grading change, release, migration, persistent index, new native grant,
new prompt or permission to ship. Scale and production qualification remain
separate.

## Sources of truth and constraints

AGENTS.md, .agents/PLANS.md, specification 10.6, storage 1.4, event replay,
implementation rules, temporal retrieval, prompt contracts, retrieval-first
design and the parent authority ledger. The user's four adopted recommendations
supply the following delta. The final selector remains a question.

## Requirements ledger and verification strategy

| ID | Requirement and owner | Discriminating check | State |
| --- | --- | --- | --- |
| IDX-01 | Source owner keeps raw evidence authoritative | Both channels absent, unavailable or invalid must leave lexical coverage, identity and original citations intact. A revoked source prevents release. | Existing admission, trial contract specified |
| IDX-02 | Search owner can use contextual questions and answers as a secondary index | Match alternate wording and return only originals. Omit bad occurrences, repeated context IDs and entries with unknown lineage. Withdraw an uncited input, swap a sibling ending or change an earlier version. Its terms, statistics and derived links must disappear before ranking. | Fixed synthetic inputs measured, dynamic invalidation specified |
| IDX-03 | Standard high-confidence entity index wherever authorized | Verify that standard retrieval searches the index. Require exact span, type and a valid score at or above the declared cutoff. Exercise the boundary, absent or nonfinite score, homonyms and unresolved pronouns. No manufactured name or identity merge. | Fixed synthetic inputs measured, activation policy specified |
| IDX-04 | Planner supports iteration and cross-message expansion separately and together | An identifier can find a prior message, a link can find a correction. Preserve the initial search, cut, visited set, query deduplication, one budget and deadline. Cycles, repeated queries and no gain must terminate. | Direct algorithms measured, integrated bounded contract specified |
| IDX-05 | Evaluator separates candidate misses from selection losses | Compare selectors on the identical admitted pool and final limits without exposing proofs. Measure evidence loss and reader behavior separately. Keep all three policy choices open. | Specific loss observed, proposed alternative untested |

## Existing-system analysis and production_entrypoint_bindings

Preflight by indexes_mapper validated against the parent ledger. Its production
paths remain unchanged. NativeSourceService.capture and recall still enforce
enrollment, receipt visibility and read grants. The existing recall returns
up to four recent messages. RetrievalPlanner.build_plan still needs explicit
raw inclusion. No production search or projection callers exist. The parent's
proposed operator read remains deterministic, disabled and subject to its
existing release checks. Model-derived processing belongs only to the isolated
synthetic comparison.

Extend RF-08 at evals/source_extraction. question_extraction/trial.inputs builds
a branch prefix. answer_context/writer.grounded checks literal evidence.
selective_temporal/saved.load checks supplied history IDs. entity_precision/catalogue
binds typed occurrences. projection_search/prepare validates the archived
predictions, then reduces projections to terms. direct and postgres rank those
terms. pg_search/pipeline ranks admitted originals. projection_search/report
seals rankings before message_search/assessment reads accepted source sets.
This fixed-input chain does not retain all lineage for dynamic use. The new
design requires that lineage before any such reuse.

## Identity and coordinate hygiene, change impact and verification closure

Sole normative changes under docs/design are memorii_spec.md,
memorii_storage_details.md, semantic_temporal_retrieval.md and
retrieval_first_memory.md in that digest order. This record is supporting
evidence. No new symbols, schema fields on the wire, durable IDs, commands,
fixture versions, event kinds, generated assets, authority registries, workflow
pins, aggregate gates or migration identities. The ledger IDs are traceability
only. Existing identity checks and mutation corpus still apply. Keep the old
design and its review frozen in Git history. Exclude all 240 pre-existing
local paths inventoried at start.

## Alternatives considered and non-goals

Lexical-only is the fallback and control. Obligatory extraction could hide
sources and conflate indexing with truth. A concatenated index would make
independent omission and attribution difficult. Selective secondary channels
can be withdrawn independently. Always retrying wastes work if an original
was already found. The design distinguishes a new query from a linked lookup
and from reselecting existing candidates. No final ranking algorithm chosen.

## Feasibility evidence and evidence log

Local synthetic trial /private/tmp/memorii-vineyard-replay/projected.ydqza2cg,
ranking seal 9bcbc339c0d8f132e9ffbd3d304df2dfcb96b1bca4451af8b1a62f8a872c8d02.
The original 27 observations form 25 shared records and two exclusive endings.
There were 130 Q&A pairs and 136 selected occurrences using a pilot-only
joint cutoff of 72. Each extra channel could add 0.4 to a normalized lexical
score. Human corrections and reviewer names were excluded. See the paired
table and billing example in the detailed design. In the combined Postgres
pool, the original bay observation, billing statement and connecting ownership
message ranked 1, 4 and 14. A forwarded report repeated the original concern.
This establishes a selection loss without predicting the effect of a new selector.

## Failure and operational analysis

Retain the parent's attack matrix. Check every version used by a projection,
including uncited context and candidate inputs. Fail closed on ambiguous
authority. Exclude invalid optional hints, discard incomplete builds, fence
late workers, and revalidate through release. A correction affects current
ranking even when the original remains eligible. A suppressed dependency
cannot survive in statistics or retries. Exercise cold rebuild, withdrawal
during a search, duplicate recovery, unsupported languages and rollback to
the raw-only profile. Existing native interfaces and limits remain unchanged.
Track aggregate omissions and selection losses without logging message text.
No persistent backfill or external transmission.

## Assumptions and open questions

Context size, selection strategy and gap detection remain independent trials.
No confidence threshold, fusion weight, model or backend was selected for
general use. Retrieval coverage does not measure correctness of an answer.

## Milestones or experiments and progress log

2026-12-16. Reconciled the frozen parent, inspected message-level results,
drafted the four aligned documents and checked the prior controls. No new
live experiment. The verification and two design review rounds are complete.

## Decision log

2026-12-16. Retain raw evidence, secondary Q&A, optional entity hints and both routes to
related messages. Keep pointwise ranking as a comparator. A test of joint
selection must hold the pool and output limits constant.

2026-12-17. The owner changed IDX-03 to Keep. Build and search the
high-confidence entity index alongside Q&A wherever authorized. Individual
messages may have zero qualifying mentions. This decision supersedes the
earlier opt-in choice for the index. The review results below cover the
December 16 revision.

## Current state and review log

Base c0d837c4f81973146e6bf2fc5422f73e6856c8c7. Prior ordered digest
b58a03d250ec419ce01cf4c531b665ac8f54f59a42b0f5ae29fd395accb27a74.
Candidate ordered digest f6b4ec02b93311ebe36af7d7866bd3e807e5a2a4b35aaf051b0bfa05ee62c88c
uses shasum -a 256 on the four relative paths, then hashes that output.
Pre-existing inventory digest 6f2623604ab67c7084ad7a4d249636d2670d16b46a07b77cf343756f8e389275.
Local Python 3.12 checks covered identity hygiene, planner and scoped context
(207 tests) and the projection search controls (3 tests). No CI or live gate.

Delegation and cost ledger. Inherited model throughout. Coordinator owns all
writes. indexes_mapper returned the read-only production and pilot preflight.
Three read-only design roles checked the first frozen candidate. No paid
provider calls or test execution by reviewers.

2026-12-16. Initial review completed. No validated P1/P2 or external blocker.
The coordinator confirmed these bounded changes after checking the code,
original packets, proof sets and rankings.

- index_spec and index_correct, one confirmed and one duplicate. Not applicable,
  changes_required, design conformance. Require distinct prior references in
  the generator's actual input. Test malformed entries against their absence.
  See selective_temporal/saved.py and answer_context/test_context.py.
- index_tests and index_spec, one confirmed and one duplicate. Not applicable,
  changes_required, evidence accuracy. The historical heuristic combined
  four signals. It dropped the final message on customer and assurance/card.
  The pilot used annotation terms for iteration. Label the original-only
  query seed rule as untested. See message_search/search.py and
  projection_search/direct.py.
- index_tests, P3, follow_up, clarity. Confirmed the billing proof excludes
  the question at rank eight that provides the supplier's name. Disclosed
  it alongside the unchanged grades. No review of model answers implied.

The revised ordered digest is
4eeb2e9d7c9f6cf79fa8d4b5952d2e6fc359ab1ab6b0db5ef68931f41fa50d83.
Recomputed the seal and minimum proof sizes from the pinned reference sets.
Combined PostgreSQL coverage at six was 15/15, 6/10 and 2/5 for questions
requiring one, two and three messages respectively. Checked all 376 unique
reader packets against the eligible original versions. The five amendment
requirements map to the parent's admission, discovery, selection, withdrawal
and evaluation requirements. No durable public names changed. The fresh
whole-design review covered the corrected boundaries.

2026-12-16. Final review of the revised four-file digest by final_index_spec,
final_index_correct and final_index_tests, inherited model, read-only.
All three approved the Level 2 design. No unresolved P1/P2, conformance
action or external blocker. The coordinator confirmed one P3 evidence
clarity follow-up from final_index_tests. For the billing example in the
paired table, the entity gain means **adding entities to Q&A**. In iterative
text retrieval this moved message 16 from tenth to sixth. Entities without
Q&A left it outside twelve. The billing terms in message 7 ranked ninth
with both channels. These ranks use a different pipeline from the Qwen3
example. This clarification concerns attribution only. All scores stand.

Final checks passed for relative links, the three open policy rows, matched
digest, source counts, ranking seal, tables, packet contents, diff whitespace
and identity hygiene. All 240 pre-existing local files retained their
original bytes. No affected generators or CI gates. No production execution.

remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []

## Blockers and limits

No external decision needed to document the agreed architecture. Historical
synthetic observations are development evidence. No new runtime proof.

## Next action

None for this design amendment.

## Outcome and retrospective

The four choices are specified at Level 2. All three policy decisions remain
open. Full input lineage and invalidation, original-only query seeds, verified
release timing and evaluation of group selection require separate implementation
evidence. The data supports testing joint selection without choosing a model.
