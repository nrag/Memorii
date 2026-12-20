# LongMemEval-S transfer

- Work ID: longmem-transfer
- Work type: implementation
- Delivery fidelity: Level 1, isolated direct evaluation
- Status: complete as an attempted comparison, with 58 missing grades
- Coordinator: Codex
- Created and updated: 2026-12-19
- Parent: None
- Related work: reader-evidence-trials.plan.md
- Input: codex/extraction-recovery 8f057427 plus local reader-evidence-trials changes
- Output: independent retrieval, reader control, grounded answer diagnostics

## Contract

Follow AGENTS, PLANS, spec 10.6, retrieval_first_memory, prompt_contracts,
IMPLEMENTATION_RULES, semantic_temporal_retrieval and evidence_holdout.md.
Freeze reader digest 677b866be1273ab2af5e61edb1bc409e12314bb5132e6f1948ea8bc9dd98fe91
and pinned S SHA from evidence_holdout. No changes to either reader, grading
of internal cases, enrolled retrieval, storage, integrations, Hermes, CI,
workflows, private export, release worktree or external corpora. No public,
migration, lifecycle, privilege, historical identity or compatibility change.
Roll back by omitting this opt-in package. Production and release gates deferred.

## Coverage, progress and validation

Single milestone. Longmem_map preflight (read only, available default model)
confirmed two synthetic and two reader call sites and no external path.
Coordinator sole writer. Binding from pinned full file to history to eligible
opaque turns to planner and search_synthetic. Same source packet to
evidence-aware routed Reader and timeline variant through scoped Journal.
Seal predictions before evidence controls, evaluate independently. Keep answer
keys away from search and readers. Report attempt receipts and failures.
Test clock, duplicates, eligibility, binding, replay, label isolation, scoring and
aggregation. Targeted independent review at freeze. Completion requires recorded
coverage for all 500 retrieval cases and authorized paired reader work or an
explicit blocker. No claims of deployment or generalization.

## Decision log

The S clock is interpreted as UTC wall time for ordering. Exclude future turns
and empty text. Retain original relative position even if time sorting is needed.
44 reference histories include future sessions. Keep them separate.
Use full eligible histories with the scan bound expanded, 24 candidates, 12
whole turns and 24,000 bytes. Share the same ranking. No generation of Q&A
and entity hints on 246,750 turns. Use local PostgreSQL BM25, exact late
interaction with ColBERTv2 and Qwen3. Split long turns for ColBERT's input
window only. Score and select original turns. This tests transfer of readers,
not reproduction of the entire small-world discovery profile.

## Trial ledger

Private workspace /private/tmp/longmem-transfer.zibGgTll, data root
/private/tmp/memorii-evidence-review. Use the package README for commands.
Two CPU packets matched the Metal selection (all 12 messages on each,
candidate order differs). The Metal run is the only full learned ranking.
19 December 06:44 UTC launch, progress in metal-full.log, output device/.
CPU trial interrupted after the parity probe. Original CPU startup was
restarted before the probe to materialize the dependency iterator once.

Local keyword diagnostic froze 500 rows before scoring. On 402 aligned cases
at the cutoff, candidate and selected whole-turn sets were complete in 313
and 291. See keyword-results.json. This is separate from the learned ranking.
Frozen evidence-aware and B readers exercised on the keyword packets and
the separately sealed full-session controls. 2,000 controlled cells and
5,000 receipt lookups on exact rerun. No outbound provider calls or scores.
Post-cut controls exceed 12 turns on 314 questions and have no messages on
20. No truncation or invented sessions. All six focused tests passed.

Read-only review by transfer_check, available default model. Confirmed
P2 changes_required recovery issue in process-specific cache count. Keep
that count in per-invocation usage and verify stable sealed report on replay.
Confirmed verification finding on context sizes. Seals include bytes and
turns, reports include excluded counts. Standalone search quality uses
session positions only. Reference reader construction requires normal freeze.
No product changes. Live budget decision pending before any Keychain use.

## Recovery and verification

The Metal worker is renewed after every five histories to release cached
graphs. The first 369 questions were sealed before a very long original
exceeded the device allocation limit. Streaming logits changed the numeric
score in a parity probe and were discarded. The adopted recovery scored
18,705 tokens on CPU using float32 for that input. On its fixed candidate
list all 24 positions of this over-budget turn give identical selections
and dependencies. The input to retrieval was intact. The 24,000-byte
delivery cap excludes a single 76,719-byte message at every rank.

Use device/parent.json to bind the original prefix. A second worker
finished 500 down to 381 in device/. The float32-capable worker completed
370 through 380 in float-check/. Only the long input requires CPU. Check
the three worker policies before joining with float-check/join.py into
paired/. No alternate reader or label-based choice of rankings. These
hardware differences limit claims about one environment. Repo and
float-check source files agree. Ruff and git diff --check passed, as did
124 direct tests including the opt-in Docker regression (verified.log).

## Local result and resume packet

At 08:59 UTC all 500 questions had exactly one bound ranking, covering
231,565 eligible turns of 246,750. Joining the registered policies gave
ranking digest 5f2c2e96aa865a5bddbb38e0bc071c74d776e3ab39310972e83119851ad2cffe.
Use paired/ as RANKS. A verified backup of the rankings, both measures,
paired-summary.json and independent-counts.json sits beside the HTML in
/Users/nandaraghunathan/.codex/visualizations/2026/12/01/01a23267-e914-7e23-b1d6-a3ebb9a02f57/evidence-en-es-rttrqbnf/LongMemEval-frozen.

Independent recomputation from session and turn annotations agreed with
every count for both methods. Across 470 answerable questions, full marked
turn coverage went from 299 to 352. The 402 cutoff-consistent, aligned
questions went from 291 to 338 (49 gains, two losses), all sessions from
357 to 385 and marked turns from 547 to 647 of 752. Of 64 incomplete
results, 56 already lacked at least one marked turn in the pool, including
42 whose final packet still represented every session. Eight lost full
coverage during final selection. All 402 required sets fit both limits.
Keep the other 41 answerable questions with future evidence, 27 with
conflicting annotations at cutoff and 30 abstentions outside this slice.

Controlled run on the final paired/ ranking completed all 2,000 reader
cells. A repeat reused all 5,000 fixture requests. See paired-check/,
paired-check.log and paired-replay.log. No live provider attempts, no
answer grades and no Keychain access. The reader comparison is distinct
from keyword versus hybrid retrieval. Neither the enterprise nor Spanish
holdout was run. No remaining validated P1/P2 in the local scope.

## Authorized run

The user authorized up to USD 15 total for all 500 public S questions,
including retries and grading. Use only live/ in the same private work
directory for all dispatch. The first three questions completed on the
retrieved view (16 accepted calls, USD 0.011286675). Never reset the
attempt ledger or transfer prior reservations to a new run. No private
corpus or other holdout is enrolled.

The temporary live_setup.py and schedule_luna.py in that directory
schedule independent questions, with serial steps in each question.
One exclusive Journal covers all phases. Reserve for both attempts of
each outstanding request and drain to serial near the limit. Stop on
unknown charges. A synthetic test stopped at USD 1.00 on a 1.01 cap,
and an unknown receipt prevented later dispatch. Both parallel controlled
views matched their sequential files byte for byte. The original runner
reused 5,000 fixture requests and a read-only audit attributed all 3,500
distinct receipts by stage.

At 09:48 UTC the normal phase was sealed. 494 baseline and 479 timeline
responses completed. Missing responses are retained. Rechecked 500 digests
and agreement of all source lists with the 900 baseline and 805 timeline
quotations. No grade yet. The second phase began after the normal seal.

At 09:56 UTC one call returned neither usage nor cost. The original
ledger stopped automatically with 6,271 attempts, 6,125 accepted,
144 invalid, one rejected and one unpriced. Confirmed USD 4.93926859.
Daily key totals did not identify the charge. They were under USD 5.22
at both manual checks, including unrelated activity. Retain the entire
USD 5.50 allocation for this segment including the missing receipt.
The parent ledger stays closed. Its SHA-256 is
f564e3da4cd0e83c195364f01e8e970e203386dac501371945fb3d95915e375c.

Manual reconciliation preserved the full original history, with 375
reference pairs complete or exhausted. The continuation in live/ uses
followup.py, a child ledger bound to the parent, USD 9.50 remaining,
9,729 remaining attempts, 6 independent questions at most. Reuse every
validated parent response, count prior attempts including the unpriced
request and retain the two-attempt limit across segments. Verified via
synthetic exhaustion, bounded retry and repeat. Keep both ledgers
immutable when stopped. No refreshed cohort or prompt change. Do not
call the standard launcher on the stopped parent. Use final_luna.py for
network-free replay of the original collect and grade functions.

## Completion evidence

Three more requests lacked billing metadata, at 456, 483 and 491
saved reference pairs. The closed ledgers retained their original
receipts. segments.py checked each stopped file digest and replayed the
earlier attempts before any new dispatch. Total allocations for prior
work increased to USD 6.50, 7.00 and 7.25, reducing the total available
to the last segment to USD 7.75. Gateway diagnostics added in that segment
record only safe error categories. The request and response logic matched
the frozen transport. No further unknown charges.

The live manifest is
12545e44848a889136b27ce8945e6a3b78c4ab75c817f4955b3900ef6b435d3c.
Dispatch finished at 10:17 UTC. final_luna.py replayed all 500 normal
and 500 reference pairs offline with the original collect and grade
functions. All seals, receipt identities, request attempt limits, token
and charge sums matched. 9,084 attempts include 8,903 accepted, 176
invalid, one rejected and four unpriced calls. The 1,914 distinct
grader calls covered 1,942 responses with 28 receipts reused. Itemized
charges were USD 6.020547805. Prior allocation plus final segment usage
accounted for USD 7.44264197 against the USD 15 cap. No claim of exact
total cost or complete token counts.

All 500 questions were attempted in all four cells. 58 failed under
unchanged limits. cohort_complete is false. Of the 402 aligned questions,
retrieval found all marked turns on 338. Baseline and timeline had
202 and 219 correct answers with retrieval, 154 and 165 with full proof.
Supplied sessions yielded 233 and 255 correct, 170 and 199 with full proof.
Among 378 paired retrieval grades, the timeline gained 48 answers and
lost 23, gained 46 full proofs and lost 30. Among 377 supplied pairs
it gained 47 answers and lost 18. Across 500 retrieved cases, failures
rose from six to 21. Of the 338 questions with all evidence retrieved,
the timeline missed proof on 11 missing responses, 117 incorrect answers,
28 incomplete citation sets and 17 unsupported answers.

LongMemEval-Luna.html and LongMemEval-Luna.json are beside the frozen
backup named earlier. The interactive report passed checks for all 14
sets and five filters. LongMemEval-frozen/live holds private receipts
and comparison.json. Preserve the public S input outside the checkout.
No follow-up dispatch, retuning, Hermes, enterprise or Spanish run.
Luna graded blinded responses, so answer results remain provisional.
No generalization, official score, production or release claim.

remaining_validated_p1_p2: []
