# Selecting evidence after a focused search

- Work ID: evidence-selection
- Work type: design
- Delivery fidelity: Level 2, opt-in trial design. Level 1 synthetic measurement only.
- Status: complete
- Coordinator: main thread, sole writer
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: indexes.plan.md
- Related WorkPlans: design.plan.md, selection-review.plan.md, ../contextual-extraction/iterative-search.plan.md
- Canonical inputs: current retrieval-first design, specification and two sealed direct runs
- Expected outputs: amended specification section 10.6, retrieval design and separately recorded review

## Objective and problem definition

The user asked to incorporate the automatic decomposition results, deprioritize
deeper search and obtain cohort review. The reader can miss a connecting
record even when both original and focused results contain it. Preserve the
originals and distinguish search, selection and answer failures.

## Completion contract, scope and non-goals

Document how and when to consider a focused follow-up, how to judge selection,
and where the evidence stops. Verify scores, losses, links and ownership.
Require an independent full design review with no outstanding validated
product or conformance blockers. No code, activation, new operator, provider
call, benchmark change, persistence, release, or choice of production defaults.
Level 3/4 deployment evidence, migration and compatibility breadth are deferred.

## Sources of truth, constraints and invariants

AGENTS precedence. docs/design/memorii_spec.md section 10.6,
memorii_storage_details.md section 1.4, event_model.md, docs/IMPLEMENTATION_RULES.md,
retrieval_first_memory.md, semantic_temporal_retrieval.md, prompt_contracts.md,
native_host_memory_continuity.md and the parent plans. Preserve the six
domains, immutable source versions, capture and release checks, separate
structured decisions and the three open policies. No judge inputs in search.

## Requirements ledger and verification strategy

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| ES-01 | Distinguish pool from packet and optional planning | Spec 10.6, RF-05, user | Core | Look within the eligible pool first. Preserve originals and report unmet dependencies. No visibility change. | Specified |
| ES-02 | Bounded follow-up with attributable query terms | IDX-04, RF-04/05 | Core | Original or visible literal seed, identified need, no duplicate work or reset. Extra pass has to justify its cost. | Stronger rule specified. Literal pilot measured |
| ES-03 | Compare selection at fixed evidence and effort | RF-06/08, user | Core | Freeze one-follow-up twelve, reproduce six, evaluate alternatives and budget effect separately. No promotion from retrieval alone. | Specified |
| ES-04 | Trace all scores and costs | Frozen comparator and original evaluator | Core | Recompute all 30 on each planner, preserve alternative paths, unresolved labels, failed cells and actual attempts. | Locally verified |

## Existing-system analysis and production_entrypoint_bindings

Preflight by evidence_map, inherited model, read-only mapper. Coordinator
checked at c0d837c4f81973146e6bf2fc5422f73e6856c8c7 plus local prototypes.
Search native_recall_candidates, NativeSourceService, build_plan, rank_channels,
paired, check_case and assess. Reuse the parent RF-01 through RF-08 map.
No new runtime binding in this amendment.

- Under memorii/memorii, core/harness_state/sidecar.py dispatches to
  native_sources.py NativeSourceService.recall with native credential and
  scoped request. One recall dispatch. Separate read grant and epoch, task,
  namespace, receipt and source checks guard the read in stores/sqlite/native_receipts.py.
  Protected release rechecks live authority. Four recent messages at most.
  Existing recall exclusions cannot prove complete search coverage.
- core/retrieval/planner.py RetrievalPlanner.build_plan scopes queries.
  Two non-benchmark calls in core/execution/service.py and core/memory_plane/service.py.
  Zero production callers of proposed operator search or synthetic selectors.
  Existing recall is not this design. For the proposed path use the canonical
  operator binding, deterministic only. Reject unsupported profiles before access.
- Under evals/source_extraction, run_iterative_search.sh invokes iterative_search/run.py.
  pilot.load checks source, branch and projection fingerprints. run_planner
  sees question, visible texts and earlier queries. database.collect uses
  projection_search/postgres.py, pg_search/pipeline.py and pg_search/grade.py
  to retrieve and verify. Per-search internal retries differ from new planning
  passes. paired interleaves productive lists with the original, truncates to
  twelve and seals rankings before message_search/assessment.py reads proof
  sets. message_search/trial.packet restores chronological order in the branch.
  No answer or proposed joint selector was evaluated.

## Identity, change impact and verification closure

Only docs/design/memorii_spec.md and docs/design/retrieval_first_memory.md
change the target. These plans and review records are documentation. No new
symbol, executable grammar, public field, wire version, schema, event, prompt,
artifact format, config, generated authority, CLI, job, pin, shard or gate.
ES and RF identifiers are traceability only. Compare headings, inline code
and target paths against the old files. Keep protocol 1 and numeric budgets
as behavioral values. Reject planning coordinates in durable names under
the existing field-aware identity rules. No new executable identity to mutate.
Preserve the prior dirty tree, including all prior design edits.

## Alternatives and assumptions

The conditional second pass added cost without a gain at six. Sending twelve
directly could distract the reader. Interleaving is reproducible but can
lose the only connection. Compare joint selection and per-need coverage
without another retrieval pass. Keep context size, selector and trigger open.

## Failure and operational analysis, attack matrix

| Family | Positive and negative cases | Required observation |
| --- | --- | --- |
| Scope and lineage | Authorized literal, cross-ending ID, hidden metadata, revoked grant, altered source or cut | Only the visible original may seed, any indeterminate authority aborts, recheck through release |
| Planner | No decomposition, anchor from an answer, injected command, unrelated need, repeated query, rewording with no new discriminator, exhausted budget | Preserve eligible original results, reject unsafe proposals, account attempts and limitations, no privilege gain |
| Selection | Booking reason displaced, billing link missing, later denial, duplicate forward, incomplete set, substituted ID, bad range, oversized output | Validate closure and bounds, flag or withhold insufficient support, fail on invalid selection, preserve uncertainty |
| Measurement | Alternate path, signed and unsigned forks, signer unavailable, invalid packet, paused/replayed call, overlapping cases, unequal caps | No oracle in inputs, no missing denominator, distinguish complete IDs from visible proof and reader accuracy, report cost |
| Lifecycle | Scan overflow, profile replacement, deadline, retry, stale release, opt-out | Inherit the source owner's denial and release behavior. No new storage, migration or mixed-version behavior |

## Milestones, progress and evidence log

2026-12-16. Read the parent design and prior pilot. Checked both saved
reports locally on macOS using Python 3.12, existing score caches and the
unchanged grade and assessment functions. No fresh inference. Inputs under
/private/tmp/memorii-vineyard-replay, directory and rankings.json seal below.

| Run | SHA-256 of canonical rankings |
| --- | --- |
| projected.ydqza2cg | 9bcbc339c0d8f132e9ffbd3d304df2dfcb96b1bca4451af8b1a62f8a872c8d02 |
| iterative-replay.jBFPTWsG | 30aa2db14e717d7e26a31380d582d893a49334cdddd1fcd17ab247ee0ba74a26 |
| iterative-live.tykd_ljt | c322ebeb6d1f830bcac0cd3405886181bb9400d9f47e38fd7a986668d263ebde |

To reproduce, load the original via iterative_search.pilot.load, check the
independent branch inputs, read_scores, check_case and the seal, reconstruct
paired from the two saved stages, then compare assess, packets and metrics
with each comparison.json. Scripts, prompt and Qwen3 revision agreed across
runs. Experiment metadata differed only in mode. Apple had 48 accepted plans
and one interrupted startup. Luna had 46 accepted attempts, 36,349 input and
4,440 output tokens, USD 0.0058549, 59.782 planner seconds. Local Qwen3
scored 416 and 286 pairs in 553.217 and 395.515 seconds respectively. These
are additional costs over the frozen baseline.

At six the Postgres control, Apple and Luna recovered 23, 24 and 26 complete
sets. Luna gained handoff, mechanic, stage/card and cause, lost change.
First-pass failures change and debtor lack message 22 and 16 respectively
at rank seven. assurance/desk needs 16 and 25 at ten and twelve. stage/desk
needs 25 at ten. The unchanged signed example measures coverage only.
No transfer evidence. The saved data live outside Git.

### Frozen control for selection

For each case in stored order, retain the tuple of case key, branch, question
and ordered `rankings.focused` list in the sealed Luna rankings. Using
message_search.trial.fingerprint on the array of these four-element arrays
gives 687cad8e0d085f4673deafead2c7305ce832da98b2d0cc69f64ea0cbf30df71b.
Reconstruct from the saved control and productive first lists alone. The
digest over the ordered array of the thirty corresponding six-source packet
fingerprints is 5103dfe59eca88f59c141a541788d82d303d74074950889ccf8245c764771c42.
The coordinator reproduced all thirty lists and chronological packets.
Using the other Luna view changed six lists. Using Apple changed 24.
Only the evaluator uses these identifiers and signatures for comparison.
Expose just the original question and scoped candidates to selection.

## Decision log

Prioritize comparison of selection on the one-follow-up list. Keep deeper
search as a comparator and the original full-text ranking as a reference.
This is a research priority. No installed default changes.

## Current state and review log

2026-12-16. Initial cohort and [report](../../reviews/retrieval-first-memory/evidence-selection-initial.md).
Confirmed DREV-201, a conformance gap in the design. Independent rewrites
now use only the question. Any dependent search, even within the backend,
requires a visible seed, gap check and reservation under the same allowance.
Checked pg_search/pipeline.py retry against the distinction. No new caller or
grant. With rewrites enabled and follow-ups zero, only independent searches,
bounded traversal and selection remain. With one follow-up, a competing
second request must stop even if the first lookup failed. An unseen literal,
already covered need or packet-size shortage cannot authorize another search.
The allowed positive case is a missing connection with a visible anchor.

DREV-101 and duplicate DREV-301 identified an ambiguity in the evidence
description. Recorded exact control identity without changing any grade or
runtime policy. The direct search and selection tests passed (32 cases).
The fresh whole-design cohort approved the revised digest with one P3
historical heading clarification, recorded in the
[final report](../../reviews/retrieval-first-memory/evidence-selection-final.md).
No validated product or conformance changes remain at the stated level.
The earlier required-only reader controls contained one to three messages,
with identical packets within each reader pair. This does not change the
six-source comparison for the new experiment.

## Blockers and limits

No decision is required to specify this comparison. No real user-model
authorization, implementation claim, CI or release evidence.

## Next action

None for this amendment.

## Outcome and retrospective

The design separates candidate coverage, selection and reasoning. The next
experiment can use the saved focused candidates without another query round.
The integrated policy, choice of selector and any reader gain remain untested.
