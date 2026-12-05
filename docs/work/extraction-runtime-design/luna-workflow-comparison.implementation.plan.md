# Direct Luna workflow comparison

- Work type: implementation
- Delivery fidelity: Level 1, direct evaluation prototype
- Status: dedicated stage prompts measured in the live comparison; retain the one-call baseline
- Base: `592a0c26` with local extraction changes
- Parent evidence: [Luna prompt parity](luna-prompt-parity.debug.plan.md)

## Scope and acceptance

The operator approved comparing the existing one-call production Luna class
with an experimental two-stage direct evaluation on fresh English and Spanish
notes. In the two-stage mode, Luna proposes typed mention occurrences first.
The evaluator checks the spans and passes the fixed mention catalogue and
source text to a second Luna request for directed relationships and event
states. The existing source binder and exact-graph scorer apply to both modes.
Labels and expected graphs stay in the scorer. Unknown or ungrounded mentions
cannot become endpoints in the second stage. A failed stage stays visible in
the report and does not count as an exact graph.

The same direct runner can evaluate both modes on the same versioned corpus,
recording exact graphs, entities, relationships, evidence, states, dispatches,
and elapsed time by language. The current single-call command remains valid.
The prototype belongs to the evaluation package. It has no production route,
persisted schema change, memory write, Stanza fallback, or Hermes invocation.

## Validation and ownership

- The coordinator owns shell integration, corpus registration, documentation,
  and the installed controlled test. The direct-runner worker owns the staged
  adapter, report comparison, and focused tests. A separate corpus writer
  authors and checks fresh source-graph pairs without changing the runner.
- Prove baseline and staged results on controlled responses through the real
  direct classes. Exercise repeated mention selection, unknown IDs, missing
  evidence, first-stage failure, second-stage failure, and exact call counts.
- Freeze the fresh examples and verify their quoted evidence and graph labels.
  Prove both modes use the same files, scorer, and configured model.
- This comparison is an early evaluation tool. Live quality and latency
  require the operator's execution with their private credential.

## Implementation and evidence

- `run_extraction_evals.sh direct live` selects the existing production
  one-call transport by default. The `compare` workflow writes three paired
  reports. The `persona` control verifies the exact earlier registration and
  message digests (`a7571e28…` and `9b2268f8…`). The two-step variant uses the
  same selected instructions and demonstrations projected onto its two
  response schemas. Both variants pin the same provider endpoint.
- The 16-note corpus contains eight paired English and Spanish cases and
  freezes under `b7924c1889079e6d56c5efe1e7a88f25d45fd7c6da29589b1d4a817b7f87155d`.
  `python3 evals/source_extraction/workflow-comparison-v1/materialize.py --check`
  passed. Corpus review confirmed no complete source or sentence overlap with
  the older evals or request examples.
- Python 3.12 source-tree direct and historical scorer verification passed 24
  checks with warnings as errors. The shell syntax check and controlled Docker
  argument forwarding, collision protection, and old defaults passed. Ruff
  passed on the new evaluator, baseline adapter, materializer, and focused tests.
- A fresh offline Docker wheel passed source verification and 18 direct
  workflow and historical baseline tests. The independent fixture-driven
  comparison through the same entrypoint scored 16/16 per workflow and
  counted 16 versus 32 controlled dispatches. The local output is at
  `/private/tmp/memorii-luna-workflow-offline.QzDPyr/installed/direct-comparison.json`.
  These checks establish wiring and scoring with controlled responses. Live
  quality and latency remain unmeasured.
- Targeted review verified the stage schemas against the SDK strict schema
  conversion and found no P1 or P2 issues. The existing scorer collapses
  identical typed spans emitted under distinct local IDs. The raw proposals
  retain the IDs for inspection. `remaining_validated_p1_p2: []`.

## Direct live result

The completed `persona` comparison for `gpt-6-luna` is in
`/private/var/folders/z_/4pzkg4td1gz3vlfjsv6f7xq00000gn/T/memorii-stanza-candidate.92BfkQ/`.
The saved detailed reports and comparison agree on all 16 frozen notes.
Replaying source validation and the exact scorer reproduced both variants.

The one-call control scored 4/8 exact graphs in each language and 8/16
overall. The staged variant scored 3/8 in each language and 6/16 overall.
One English staged relationship failed source binding because its citation
skipped intervening words. No control relationship and no Spanish staged
relationship failed source binding. All note outcomes were accepted.
The staged variant also omitted the expected assignment on both future
approval notes. Correct directed edges fell from 32/34 to 27/34.

English median latency rose from 2.257 to 3.054 seconds per note, and Spanish
median latency from 2.368 to 3.085 seconds. Across all notes, elapsed case
time was 38.041 versus 49.671 seconds and actual attempts were 16 versus 32.
The comparison records one-call followed by two-step. A single paired run
supports keeping the one-call default. It does not establish a general model
effect or measure monetary cost. No Hermes invocation occurred.

## Dedicated stage prompts

The operator authorized a second direct experiment with one prompt and a set
of fresh worked examples for each stage. The same one-call persona request and
16-note comparison corpus are controls. The first staged run used
`approved_by` for future approvals in both languages despite retaining the
mention occurrences needed for `assigned_to`. One reviewer assertion failed
binding because its quote skipped intervening words. The new assertion examples must demonstrate the
assignment edge separately from the planned state and scheduled time. They
must also show a verbatim contiguous span when an edge depends on a shared
lead-in. The mention stage teaches only source span selection and IDs.

The comparison retains the same model settings, provider interfaces, report
format, binding, and scoring. New demonstrations are authored separately from
all scored notes and verified through the existing parser and binder. Only the
eval-only two-step configuration changes. The frozen persona assets and
previous paired live report remain available for comparison.

## Offline verification of the tuned prompts

The stage assets under `evals/source_extraction/luna_workflow_prompts/` each
contain six worked examples, three per language. The mention loader and
assertion loader verify the examples with the existing production binding
functions before sending them. The prompts no longer inherit the whole-graph
persona system instructions. Future commitment examples emit a separate
`assigned_to` edge and `planned` state plus a timing edge when supported. A
completed approval stays distinct. The shared-context example copies the
intervening clause verbatim.

The targeted review reproduced and closed an overbroad scheduled citation in
the original draft. Both new example sets are source- and sentence-disjoint
from the earlier examples and corpora. The historical control digests remain
`a7571e28…` and `9b2268f8…`, and the corpus remains `b7924c18…`. New system
digests are `22993144…` for mentions and `2d4c0ad8…` for assertions. New
demonstration digests are `6b71360c…` and `fe5aa798…`, respectively. The
two-stage schemas, provider settings, source binder, and scorer are unchanged.

Source-tree checks passed 25 tests with warnings as errors. The offline
installed-wheel verification passed 24 direct and baseline tests and the
full 16-note controlled comparison counted 16 one-call and 32 staged
dispatches. Its report is in
`/private/tmp/memorii-luna-tuned-workflow-offline.wjG4PT/installed-final/direct-comparison.json`.
The targeted freeze review closed its sole confirmed finding.
`remaining_validated_p1_p2: []`. Neither live Luna quality nor latency was
measured in the controlled run.

## Tuned live comparison

The latest paired report is
`/private/var/folders/z_/4pzkg4td1gz3vlfjsv6f7xq00000gn/T/memorii-stanza-candidate.vh4mUY/direct-comparison.json`.
Its stage systems and examples match the tuned fingerprints, and its frozen
persona control and 16-note selection match the earlier live comparison.
Replaying the detailed reports reproduced the exact scores and source bindings.

The same-run one-call control was exact on 3/8 English and 3/8 Spanish notes.
The tuned staged run was exact on 0/8 English and 1/8 Spanish. The old staged
run was exact on 3/8 in each language. Source binding rejected no one-call
members and one member in each staged run. The older rejection was English;
the tuned rejection was a Spanish planned state that cited a time outside its
assertion quote. The tuned run matched only 3/10 event states, against 8/10
in the same-run one-call and 9/10 in the old staged run.

English median elapsed seconds were 2.243 for one-call, 2.633 tuned staged,
and 3.054 old staged. The Spanish medians were 2.266, 3.132, and 3.085.
The totals were 39.451, 50.505, and 49.671 seconds over 16, 32, and 32
provider attempts. The tuned experiment did not improve the measured binding
failure count or complete graph rate. Hermes was not run.

## Next action

Keep one-call as the direct baseline. Preserve both staged reports for
comparison. Hermes remains deferred.
