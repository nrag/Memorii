# Routing and conflicting proof experiments

- Work ID: reader-routing
- Work type: investigation
- Delivery fidelity: Level 1, disposable direct reader experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: decision-checks.plan.md
- Related WorkPlans: reader-checks.plan.md
- Canonical inputs: decisions-qv-live.64ev_cp0 and retrieval_first_memory.md
- Expected outputs: direct replay, comparison, focused tests, live command

## Objective and completion contract

Compare evidence precedence (C), selective routing (R) and separating
identity reconstruction from judgment (L), alone and jointly, with the
T arm A+B+D+E+Q+V+T. Reuse the original attempts and seal, six originals
per history, clock, Luna transport and strict scorer. Complete when the
saved comparisons, controlled matrix, interrupted run and launcher work
offline. Live measurement is user-run. No real deployment claims.

## Scope, identity and invariants

Synthetic experiments only. No production, storage, integration or Hermes
changes. Apply the spec, temporal retrieval, prompt contracts, implementation
rules and retrieval-first design, especially Answering and acting.
No domain, case name, branch, expected result, future evidence or scores in
routing or prompts. Verify quoted originals before applying a proposal.
Pin the ungraded predictions before loading reference proofs.

Base c0d837c4 with 343 pre-existing local files in manifest
02b381789fc6aeeaeb8b579e96c24318a91efdf12912d40a80994a14db7b08b7.
Original decision run seal
4955142c814203d127328f15e8038a8e5d9f390d21c6a235fe981e9ac0bb63e6.

## Experiments and verification

- C prioritizes validated time comparisons and requires corroboration
  for overturning settled decisions. Compare with identical candidate pools.
- R freezes claim eligibility using control evidence gaps and uncertainty
  before looking at any downstream decision. Charge the entire batch if
  even one claim needs it. No retrospective choice by track.
- L builds a claim-blind reference map. Pass only checked literal links
  into a separate adjudication. A link cannot become a citation by itself.
- Reuse proposals across all combinations. Score the standalone L arm and
  report additional matched pools to separate policy effects from inputs.
  Count every attempted request once in total spend. Keep unmeasured rows
  pending. Test clock precedence, failure handling, leakage, proof coverage
  and resume using controlled replies.

## Progress, decisions and limits

2026-12-17. The prior T arm corrected a late event. Its effect was lost
when the joint experiment reverted a conflict to the pre-T answer.
Keep T as the fallback throughout the new comparison. No tuning on
reference answers, production routing, storage migration or certification.

2026-12-17. The first saved replay reproduced the 38 correct, 37 grounded
T control. C, R and CR each reached 39 grounded, with three gains and
one loss. Inspecting the loss revealed that rejection of a partial
reviewer rebuttal counted as missing original support. Separate the
two signals. A rejected challenge may route a review but cannot
justify a reversal. Only an actual failure in the original evidence
stage can count as a proof gap. Treat the revised result as exploratory
on these histories and test both causes on independent fixtures.

2026-12-17. Revised saved replay gave 40/42 grounded for C and CR. R
remained at 39. The 74 requests attributed to CR include 51 control
requests, 15 identity batches and eight three-way checks. No new calls.
Tests exercised the claim-blind map, decision evidence, isolated routing,
both evidence failure causes, all arms and three matched controls. The
simulated interruption reused prior successes.

## Verification and outcome

2026-12-17. Invoked `bash evals/source_extraction/run_reader_routing.sh`
by absolute path from outside the worktree. Compared all 18 T histories,
including request IDs, 42 scores and citations, with the original live file.
No differences. The saved replay graded 266 decisions in 114 cells, with
84 cells pending. Zero new provider attempts.

| Saved policy | Correct | Grounded | Exact sets | Standalone calls |
| --- | ---: | ---: | ---: | ---: |
| T control | 38 | 37 | 37 | 51 |
| C | 41 | 40 | 37 | 87 |
| R | 40 | 39 | 32 | 74 |
| CR | 41 | 40 | 37 | 74 |

CR added three grounded answers without losses. Two misses remain, one
original-contact citation and a booking revision decision. This is a
development replay. Add `--live` to measure L and the combined variants
on Luna. The controlled matrix exercised 198 cells and 462 judgments
including the matched controls. No inference about live L quality follows.

- Offline report `/private/tmp/memorii-vineyard-replay/routing-offline.zewrm2qi/comparison.json`
- Seal `64be6d40a79f6c8854638ff0f6319bd77ed8c592c58e54db1c78f0b9f5c2bea8`
- Tested checkout c0d837c4 with local changes, reader_routing and launcher digest `9de43b86c959b4e1ec061785a835315a39580ece817f358e6504bdccd83966be`
- Shell syntax, Ruff lint and format, Pyright, and adjacent warnings-as-errors pytest passed
- 119 tests and 58 subtests passed. All 343 original file hashes match.
- remaining_validated_p1_p2: []
- remaining_blocks_approval: []
- remaining_changes_required: []
