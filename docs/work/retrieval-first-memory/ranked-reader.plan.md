# Claim support on frozen ranked messages

- Work ID: ranked-reader
- Work type: implementation
- Delivery fidelity: Level 1 direct synthetic comparison
- Status: Complete
- Coordinator: Codex
- Created: 2026-12-19
- Last updated: 2026-12-19
- Parent WorkPlan: None
- Related WorkPlans: focused-search.plan.md
- Canonical inputs: 7ae7348006c4ab14dcbf064928b935a3bb68118a, approved bilingual workbook and frozen focused rankings
- Expected outputs: direct reader option, regressions, offline replay and fresh Luna comparison

## Objective and completion contract

Evaluate a narrower support check, stronger chains of citations and consistent
reasoning on the same 32 questions. One bounded milestone. Reproduce the
baseline offline first. Require matched packet bytes and ordering, strict
original source scoring after sealing and exact attempted-call accounting.
Inspect all results. Quality gains are measured outcomes, never a reason to
change labels, scorer, selection or thresholds.

## Scope, constraints and design baseline

Spec 10.6, IMPLEMENTATION_RULES, retrieval_first_memory (direct trial),
message_retrieval_ownership, semantic_temporal_retrieval and prompt_contracts.
The direct reader returns provisional judgments. Preserve authority, clock,
proof checks, disagreement, uncertain and failed-call behavior. No production
entrypoint, storage, graphs, host, Hermes, migration, release or CI changes.
Roll back by selecting the original direct route. Use separate run directories.
No installed or held-out claims. Full deployment and upgrade gates are deferred.

## Current state, evidence log and decision log

The original twelve-message direct run inherited the isolation selector's
warnings for 23 questions. Rechecking identifiers in the ranked packets
flagged 18. A single incomplete bit invalidates unrelated answers. The old
comparison and receipts are under luna-ranked12.isPMwaH2 in the local
memorii-evidence-review directory. Baseline complete retrieval 27/32,
complete citations 11/32. The 98 reference occurrences stay frozen.

## Requirement coverage ledger and change map

- Scope omissions to the source and identifier actually involved. Fail closed
  on unattributed gaps and preserve proven sibling claims. Test related,
  unrelated, forwarded and repeated sources and unchanged default behavior.
- Improve passages at construction time only. Preserve exact quotes and
  source-bound proof validation. Exercise registered prompts and literal tests.
- Improve timeline, assignment and corroboration reasoning before freezing
  proposals. Test contradictions and incomplete responses and review outcomes.
- DirectComparison and the direct evaluation adapter own the opt-in path.
  No reference sets, unselected text or expected outputs enter prompts.
  Changed identities use behavior names. No shared schemas or generated
  registries change. Reconcile the final file list before closure.

## Delegation, progress and review log

Coordinator owns the experiment, local reader logic and evidence. Inherited
reader_writer owns only prompt versions, transport and associated tests.
Targeted read-only review of the coherent direct path follows. No overlap.

Independent targeted review (bounded_reader_review, inherited, read-only)
reported P2 changes_required runtime tier 1. Confirmed on the English
access record. Distinct complete quoted sentences no longer inherit an
unrelated identifier elsewhere in the same source. Fragments, explicit
references and forwarded sources remain guarded. Added a paired regression
and verified the mixed-source case on saved receipts. The worker provided
the two registered v2 prompts and digest validation. No other model changes.

The first local replay recovered 19 provisional correct answers. After the
sentence check, ranked-support-offline reproduced all 32 original seals and
107 successful requests from a copy, twice per receipt, without egress.
All 384 selections and all pre-support decisions matched. 20/32 retained
answers passed the original provisional comparison. No citation change.
106 focused tests passed before running fresh calls. Live candidate digest
6bd2d8c5541e9c9d57efb3793f37e263f4d02015b0a51c7b7396d9cbf31d032e.

## Verification commands

Use Python 3.12, PYTHONPATH=memorii:evals/source_extraction. Run targeted
reader and comparison tests, direct saved replay, then fresh Luna. Bind
the run to implementation, frozen source digests and reader policy.

## Blockers, assumptions and limits

No external decision. Saved calls can test deterministic changes only.
Fresh replies are required to assess changed prompts. Human grading stays
separate from the provisional case audit.

## Outcome and retrospective

Verified the direct trial on the working tree based on 7ae73480, at the
implementation digest recorded above. The code inventory is core
message_search.py (enumeration with unchanged discovery order), grounded_reader
reader.py and transport.py, message_draft and message_passages v2 registrations,
test_claim_support and test_prompt_variants, evidence_reading comparison.py,
ranked_reader.py, test_ranked_reader and README. This is the sole plan change.
No label, scorer, registry generator, installed path, or workflow edits.

Reproduce from the recovery worktree with the approved workbook. Use the README
command twice, first offline, then --live in another directory. Run digest
6e9c150ecee4ff34914e2ebf0d4f143523e93b4eb82d7cbe2a94fd574ddc7eac,
predictions SHA-256 b2c961823dc007ef23eb6266a01bafab9c8fbdf9c1009bc4afb0fffaf8026367,
workbook SHA-256 e145174c49ec4c1958d25f6cc8dc99cea5b05e00a12d13e0a1202b138f117f7d.
Local comparison.json SHA-256 values in memorii-evidence-review are
97e15407b2422fdd94fa7cece592a27815cbead3981770b093a9fbbd60c737ad
(ranked-support-offline) and
93c15fdbfbeeb77a1c81a6fb2a3f834aef59247471b7039e6446c9394d5c7bcc
(ranked-support-live). The unchanged grading.py SHA-256 is
30683e7ad8c1a1074bbb643b45ad3218bb9e5a18774f52fceef8e5e085856bf4.

Scoped test command with the declared PYTHONPATH and MEMORII_EVAL_POSTGRES=1
was `python -B -m pytest -q -p no:cacheprovider --tb=short memorii/tests/unit/core/test_message_search.py memorii/tests/unit/core/test_message_projections.py memorii/tests/unit/core/test_retrieval_planner.py evals/source_extraction/evidence_reading evals/source_extraction/evidence_labeling evals/source_extraction/grounded_reader evals/source_extraction/vineyard_replay`.
167 passed. Diff whitespace passed. Two existing Ruff findings in transport.py
(I001 and TRY004) reproduced from HEAD. Targeted delta reviewer reproduced
the repaired access decision and passed all seven support regressions. No
required remediations remain in this bounded experiment.

Fresh run completed 32/32. All 83 attempts accepted, no reused or unknown
charges, USD 0.034652275, 212.184 provider seconds. Identical ranked pools
and 384 selected messages. All 166 passages matched unique literal intervals.
The provisional coordinator review is in Luna-claim-review.html and CSV
beside the workbook. Independent human approval is pending. Compare the
original, recomputed whole packet, offline claim check and fresh results.

| Measure | Original | Rechecked | Claim check | Fresh |
| --- | ---: | ---: | ---: | ---: |
| Correct before support gate | 22 | 22 | 22 | 25 |
| Correct after checks | 7 | 10 | 20 | 21 |
| Correct after checks with all references | 3 | 5 | 9 | 13 |
| All required references cited | 11 | 11 | 11 | 17 |
| Exact reference sets | 6 | 6 | 6 | 3 |
| Required references cited out of 98 | 68 | 68 | 68 | 77 |
| Total citations by question and source | 96 | 96 | 96 | 120 |

All six new complete citation sets are Spanish. Compared to the local
replay, three earlier handoff/correction misses improved, but both access
questions now rely on a broader quote or an explicit open identifier and
are withheld. Both shorthand revision answers remain withheld. Semantic
inconsistency across paraphrases, attribution and omitted earlier history
persist. Do not infer generalization, human-grade accuracy, or full resolution
of these model errors. No paid calls or background gates remain active here.

remaining_validated_p1_p2: []

## Next action

None. Direct experiment complete.
