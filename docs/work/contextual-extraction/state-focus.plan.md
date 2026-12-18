# Paired evidence and verification experiment

- Work ID: state-focus
- Work type: implementation
- Delivery fidelity: Level 1, local synthetic experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: None
- Related WorkPlans: state-evidence.plan.md, state-stress.plan.md
- Canonical inputs: evidence-live.egv3psnu and its pinned predecessor
- Expected outputs: isolated direct experiment, tests, offline evidence and a live command

## Objective and completion contract

Compare all subsets of D, E and F on top of A+B. Reproduce the saved
baseline, measure retrieval offline, verify live plumbing with controlled
transport and leave the live run to the user.

## Scope and invariants

Keep 18 harder hypothetical histories of 2,048 records, six originals per
reader, Luna, strict score and all prior experiments fixed. No production
storage, agents or paid calls. Manually authored links are available to
the planner in every arm. Ground truth never enters the planner or reader.

## Identity and coordinate hygiene

codex/extraction-recovery at c0d837c4, with pre-existing local files hashed.
The source run seal is c1311dce357b2c8ce48cfb590ba0ec891290d21347a8b9bc29bad7f780354a12.
Use source IDs only inside their originating history. Bind reuse to exact wire
hashes and validate the previous run before computing new packets.

## Requirement coverage ledger

| Change | Test |
| --- | --- |
| D, recover omitted support | Trace exchanges, grade gained and lost required sources |
| E, isolate unrelated contexts | Count off-thread originals and citations |
| F, selective consistency checks | Gate before reviewing, keep unflagged decisions and all B citations intact |
| Joint comparison | Same packet for each verifier pair, 144 histories across arms and 336 judgments |

## Change map

New evals/source_extraction/state_focus module, run_state_focus.sh and this plan.
Charge actual attempts once, standalone costs include reused calls.
Withhold aggregate accuracy whenever even one response is missing.

## Evidence and progress

- Replayed 216 cells and 504 judgments from the source trial offline, including response hashes and score equality.
- D searches for missing links between retrieved sources, follows unfinished
  branches and checks alternative hits for terms outside the anchored threads.
  The first pass missed paths with an intervening record. Transitive traversal
  and requiring multiple rare contextual overlaps avoid a lone number as a join.
- E removes an isolated competing-thread hit only when there is corroborating
  scope and a replacement. Both passes exchange at most one original each.
- F flags uncertain decisions, removed or missing support, divergent readings
  and potentially qualifying updates before requesting the old verifier.
  Only flagged decisions can change. Reject unsupported changes and partial
  rebuttals to definite decisions without a rationale conflict.
- Offline A+B has 37/42 complete proofs, 35/42 right decisions, 31/42 grounded.
  D retrieves all 42, E removes six off-thread records and DE does both.
  F improves grounded to 33/42 on the unmodified packets. No new Luna calls.
  Changed packets await the live run. This is development data, not a holdout.
- Seven focused tests pass with Ruff and Pyright, including controlled
  collection, resume, cost stop, exact replay, isolation and unchanged scoring.

## Verification and handoff

From outside the checkout, the direct launcher reproduced 106/144 cells
and 242/336 decisions offline. Report at
/private/tmp/memorii-vineyard-replay/focus-offline.qgw5ke8i/comparison.json,
seal 5d4ec513818053c3888b8860f415bf1fc03b0735a8f930591c31c02bd487908e.
Ten distinct new inputs remain, at most 30 new requests before retries.
The saved F comparison checks 20 flagged decisions with 11 distinct reviews.
It has two grounded gains and no losses. Four duplicate-source reviews and
one partial rebuttal were rejected. Both sides passed in three of nine pairs,
unchanged from A+B.

Shell syntax, Ruff lint and format, and Pyright passed. Direct pytest on
state_focus, state_evidence, state_stress, state_pilot, selective_temporal,
iterative_search, memory_decisions and message_search passed 90 tests and
58 subtests. All 305 original local file hashes matched. No live calls or
agent execution. The controlled transport tests establish plumbing only.

User command from the extraction checkout:

    bash evals/source_extraction/run_state_focus.sh --live
