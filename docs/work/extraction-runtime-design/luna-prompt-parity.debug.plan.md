# Production Luna prompt parity

- Work type: debugging
- Delivery fidelity: Level 2
- Status: diagnosing differences in complete graphs after two direct persona-prompt runs
- Parent: [Extraction recovery fixes](extraction-recovery-fixes.implementation.plan.md)
- Scope: the direct production Luna proposal and source-binding path at
  `592a0c26` with local extraction changes. The user will run live evaluation
  privately before any Hermes work.

## Completion contract

Compare the saved prototype request and production packet. Restore useful
semantic and evidence guidance while keeping labels open and preserving the
typed output and scope rules. Verify the real production SDK request in an
offline test with examples outside the scored corpus. Live quality requires
the user's direct class rerun. The same labels and scores are used before and
after the fix.

## Findings

- The saved `outputs/memorii-proposer-eval-2026-12-03/results/few-shot/comparison.md`
  in the main Memorii checkout
  reports 145/160 entities, 56/76 directed edges, 50/76 exact citations, and
  29/50 exact graphs. The saved production direct report
  `/private/tmp/memorii-luna-direct.nTebCe/direct-live.json` reports 127/160,
  20/76, 16/76, and 6/50 respectively. The stricter production note score also
  checks rejected members. Both runs used `gpt-6-luna` and the original corpus.
- Prototype prompt and schema supplied an inventory of entity names and
  directed predicate definitions and allowed affirmative facts only. Production
  removed the inventory, explicitly invited free naming, expanded the schema
  to preserve semantic scope and operations, and kept six adapted examples.
  Current examples also use whole citations as anchors and show bare verbs
  for two completed event mentions. Those differences are confirmed at the
  request boundary. Their individual impact on live accuracy is unmeasured.
- In the saved production run, Luna accepted 50/50 calls. Thirty-two failed
  notes had no rejected members. Source binding correctly withheld 16 edges
  across 12 notes, including citations that excluded part of a cited event.
  Label and direction drift is visible before source binding. The shared
  transport uses the same requested model, reasoning effort, service tier and
  1,000-token output limit as the prototype.
- Offline packet comparison matched the saved prototype prompt-and-example
  digest `1e1c1b9262c1e74b667cc5ef0473f5355a6a809553912518b96fbaf4d5fe6a6e`.
  It confirmed identical example inputs and the original schema's eight
  entity types and fifteen predicates versus open production strings.

## Fix and verification

- Restored common graph labels and relationship directions as optional
  guidance in the registered prompt. Kept explicit scope and attribution,
  and clarified complete event phrases, one representation per state, and
  contiguous evidence covering all participants. The demonstrations now
  distinguish the lexical anchor from the citation and show complete events.
  The regression for whole-citation anchors failed before the change.
- Targeted review found that the initial wording did not explain the
  validator's uniqueness requirements. Corrected the prompt to disambiguate
  repeated evidence and anchors. The wire and validation contracts and
  both evaluation corpora and scoring rules are unchanged.
- Final offline Docker run with warnings as errors passed 175 tests. The two
  structured-input checks skipped for free-text inputs. A fresh installed
  wheel took the direct command through one controlled English dispatch and
  one controlled Spanish dispatch with networking disabled. The report is
  `/private/tmp/memorii-direct-luna-prompt-smoke.671z9H/direct-live.json`.
  It records prompt registration digest
  `50ffc2fe603e7273f8b62d1d5b8713b4a85bfd7faceb1935a5fdbb286e107def`
  and demonstration messages digest
  `0eef376d7ffc856a924b3dbaeb90fc939397e7c5b3dca3ad8fc29117e3502f00`.
  Live extraction quality remains open. The direct test is authorized for the
  user's terminal with their private credentials.

## Operator's direct live comparison

`/private/tmp/memorii-luna-direct.zHQ3hl/direct-live.json` records the verified
prompt and demonstration digests above and the unchanged 50-note corpus.
The report contains 50 real provider attempts and 50 accepted responses.
Original production scores were 20/76 directed matches, 16/76 exact citations
and 6/50 exact graphs. The rerun recorded 66/76, 54/76 and 17/50 respectively.
English scored 30/38 directed matches, 25/38 exact citations and 7/25 exact
graphs. Spanish scored 36/38, 29/38 and 10/25. Source binding dropped four
relationships across four notes, down from 16 in the first production run.
Prototype directed and citation scores were lower in each language. Complete
prototype graphs were 13/25 English and 16/25 Spanish under its affirmative
graph scoring convention. Hermes remains deferred at the user's direction.

## Common-scorer diagnosis

Replaying both saved reports with `compare_luna_reports.py` reproduced all
scored direct outcomes and the prototype's 29/50 exact graphs using one
scorer. The direct report is 17/50. When both reports are projected to
affirmative edges in a separate diagnostic, the direct report is 23/50 and
the prototype stays 29/50. Exact cases for this comparison are stored in
`/private/tmp/memorii-luna-common-verified.dk2yy0/common-score.json`. Six direct failures
are solely attributable to scoped edges outside the affirmative labels.

Other observed families include extra independently ungrounded graph nodes
for common nouns that were only part of action descriptions, wrong repeated
mention IDs or missing attribution in citations, and differences in span or
state conventions. The direct run has 11 notes with a correctly directed
relationship and at least one nonmatching citation. Some longer citations
still support their facts. Preserve the strict scorer, source validator, and
scoped information while correcting the model-facing extraction guidance.

The follow-up prompt uses separate occurrence IDs inside each relationship's
citation, asks for independently supported participants, and distinguishes
an observed date or past-tense verb from a work-state assertion. Different
English and Spanish examples demonstrate repeated names, target precision,
and preserved attributed negation. The mutation test confirms a wrong
occurrence is withheld without losing a grounded sibling. The output schema,
validator, scoring rules and both corpus digests are unchanged. The final
offline suite passed 178 tests (two structured-input checks skipped for
free-text contracts), and the direct runner verified a fresh wheel and two
controlled calls. The new prompt registration digest is
`23e2be74aa621cb5e8d7679de62e1df195980ee79b90c395644be39c005fd911`.
Targeted review found the initial comparison checked direct source identity
but did not reverify retained evidence and the binding-rejection list.
The existing production verifier now checks each saved direct candidate.
Seven focused tests passed after this correction and the recomputed report
is byte-for-byte identical to the earlier comparison.

## Follow-up direct live results

The operator's report `/private/tmp/memorii-luna-direct.Wcji71/direct-live.json`
records the new prompt registration digest above, demo digest
`8681ea9090c9403680c4d2941a8f065baab664ebbf93c95ae9819aab196f2d8b`, and the
original 50-note corpus. All 50 provider attempts were accepted. One offline
scorer verified both saved production runs against the prototype. Results
are in `/private/tmp/memorii-luna-latest-comparison.bWMUpc/latest-vs-prototype.json`
and `/private/tmp/memorii-luna-latest-comparison.bWMUpc/previous-vs-prototype.json`.
The previous comparison reproduces byte-for-byte.

Strict graphs improved from 17/50 to 24/50, with English increasing from
7/25 to 10/25 and Spanish from 10/25 to 14/25. The prototype remains at
29/50. In the separate affirmative-only diagnostic the latest run scores
31/50, compared with 23/50 previously and 29/50 for the prototype. Exact
citations rose from 54/76 to 58/76. Matched directed relationships fell from
66/76 to 63/76, all three in Spanish, and rejected relationships rose from
four across four notes to nine across seven notes. No Hermes run occurred.

## Evidence-binding diagnosis

- Four rejected relationships used a citation excluding a bound actor, target,
  or quoted speaker. One of those cited the wrong occurrence of a document noun.
  Four referenced unresolved mentions: one used an undeclared ID, and three
  depended on two mentions the adapter rejected from the restart response.
  One Spanish ownership edge used `es` as its anchor, which also appears
  inside another word in the citation and therefore fails exact uniqueness.
- Spanish lost five former directed matches and gained two. The omitted
  owner and ambiguous anchor explain two losses. Three relationships still
  had the intended meaning but used different endpoint spans: a reflexive
  event quote left off its clitic and two invoice edges included the generic
  document type before the identifier.
- Older direct reports omitted the raw quote and occurrence for rejected
  mention IDs. Direct eval diagnostics now retain those fields only for
  rejected mentions and show their exact occurrence count in the source.
  Validation and scoring are unchanged.
- Replayed all nine rejects against the unchanged production binder and
  reproduced the retained candidate digests. Editing only the model's
  citation and anchor in the two Spanish reproductions recovered their
  expected directed matches.
- The revised prompt checks complete citations before trimming, requires
  declared occurrence IDs, uses a unique descriptive predicate anchor, and
  preserves bare identifiers and verb-bound reflexive markers. Two of the
  six demonstration sources now show these conventions using different
  notes. Neither corpus is included in the prompt examples.
- 179 tests passed offline and a fresh installed wheel completed the direct
  runner's simulated English and Spanish calls. The report at
  `/private/tmp/memorii-luna-evidence-smoke.SVmnS9/direct-live.json` records
  prompt registration digest
  `443238980ba3b0044385e72ca44db25d64a363ced9394fac2f5d46dffb061f3d` and
  demonstration digest
  `6aa3325c316530dc35c60c5619389926c9e839a115e2e40fa7e5f2067dbfe41c`.

## Evidence-correction live rerun

The completed report `/private/tmp/memorii-luna-direct.M1xcOY/direct-live.json`
matches both smoke-test digests and the original 50-note corpus. It records 50
provider attempts, with 47 accepted outputs and three explicit abstentions.
The shared offline scorer produced both comparisons under
`/private/tmp/memorii-luna-evidence-comparison.WpYQE8/`. The previous-run
comparison reproduces byte-for-byte.

Directed matches rose from 63/76 to 68/76 and exact citations from 58/76 to
60/76. Exact graphs fell from 24/50 to 21/50, with English holding at 10/25
and Spanish falling from 14/25 to 11/25. The prototype scored 29/50 exact
graphs, 56/76 directed matches, and 50/76 exact citations. The affirmative-only
graph diagnostic scored 27/50, compared with 31/50 previously and 29/50 for
the prototype.

Spanish gained four directed matches and lost three. Exact citations fell
from 32/38 to 29/38. The four lost exact graphs involved an added generic
counterparty and citation change, a missing action state, broader restart
citations, and a shortened relative-date mention. One assignment graph
became exact. Source binding rejected three relationships across both
languages, down from nine, and rejected no mentions at the adapter. The
Spanish relationship rejects omitted the quoted speaker from the citation
and referenced an undeclared action mention, respectively.

## Complete-graph follow-up

- Six notes missed the strict graph score only because of citation boundaries.
  In an offline diagnostic, substituting the reference spans for those
  relationships passed the original source binder and the unchanged scorer on
  all six notes. Five notes' proposed citations already covered all reference
  spans. One omitted an actor from a scheduling citation where the annotation
  included that actor. Similar schedule annotations elsewhere exclude the actor.
  The divergence calls for a citation-boundary audit before more prompt tuning.
  The diagnostic used the labels only to isolate the cause. It did not measure
  provider improvement or change runtime evidence or scoring.
- All three conditional abstentions omitted two expected named mentions each.
  The previous run recovered those mentions but also added unsupported candidate
  members on two of the notes. The production adapter already supports an
  entities-only graph. All six prior demonstrations included relationships.
- The live prompt now explicitly preserves supported mentions when there is no
  supported relationship or operation. Two independently authored conditional
  examples demonstrate this in English and Spanish. The original six examples,
  fixed corpus, score, schema, and validation stay intact. The repository has
  16 separate challenge notes with no matching example source text.
- Both regression cases failed on the old demonstration inventory and passed
  through the controlled SDK and source binder with the correction. Source-tree
  verification passed 167 tests and skipped two expected free-text checks.
  A fresh `memorii-0.1.0` wheel installed in the existing Docker image with
  networking disabled passed both targeted regression cases. Installed module
  verification passed at `592a0c26` with local extraction changes.
- Updated registration digest
  `3d53279b580c973b6029fd48a048b07960c54d39568df5e6cec87a261ab450fb` and
  demonstration-message digest
  `9b2268f8eab8daeb6f7f46fb80a5818c9cd67d8d003e290ddb280b0f9402e87f`.
  No paid call or Hermes run occurred in this iteration.
- The independent correctness review confirmed the bound mention-only path
  and the six citation-only misses. Previous outputs recovered both named
  mentions on all three abstentions, so the absent example is a plausible
  contributor, not an established live cause. Keep the Spanish vendor-action
  sibling in the comparison because it retained both mentions but proposed
  a hypothetical edge that the binder rejected. The reviewed offline change
  has no confirmed P1 or P2 findings. Live graph quality remains unverified.

## Live mentions-only comparison and persona prompt

The completed `/private/tmp/memorii-luna-direct.zFsruf/direct-live.json`
records both mentions-only digests and the original 50-note corpus. The common
scorer report is `/private/tmp/memorii-luna-mentions-comparison.5LV5uw/latest-vs-prototype.json`.
The four English/Spanish conditionals all became exact, with zero abstentions
across 50 provider attempts. Exact graphs rose from 21/50 to 25/50, from 10/25
to 14/25 in English, and stayed at 11/25 in Spanish. The prototype scores 29/50.
Directed matches rose from 68/76 to 70/76 and exact citations from 60/76 to
61/76. Spanish exact citations rose from 29/38 to 31/38. The only rejected
relationship used the first `Orchid` occurrence (the project) in evidence
for the second occurrence (the service).

At the user's direction, the active prompt is now `luna_graph_extraction:v1`.
The prompt adds a goal, 24 persona contexts derived from the persona job
crosswalk, 20 common entity hints, 31 directed relationship hints, and five
short positive or negative examples. Persona is context for extraction and
does not establish somebody's role. Labels remain open. The same eight
structured demonstrations are still sent as separate turns. The original
corpus and the 16-note challenge sources do not overlap the demonstrations.
The completed run predates the new prompt registration digest
`a7571e287347062d8d242d47dfbc75603b1434562b6b3b48b618c2b05f622dbe`.
The source-tree prompt, transport, binder, direct class, and report checks
passed 167 tests with two free-text skips. A fresh wheel built in offline
Docker passed installed-source verification and all 18 controlled transport
tests. No provider call or Hermes run was made for this change.

## Direct persona-prompt results

The newest completed report `/private/tmp/memorii-luna-direct.ghyyMu/direct-live.json`
and the preceding report `/private/tmp/memorii-luna-direct.2a860s/direct-live.json`
both cover all 50 original notes and match the persona registration digest and
eight-example digest. The common scorer replayed both files and the pre-persona
run against the preserved prototype. The comparison directory is
`/private/tmp/memorii-luna-persona-comparison.hLkA7x/`. The pre-persona
comparison reproduced byte-for-byte.

The latest run has 12/25 English and 14/25 Spanish exact graphs. The preceding
persona run has 13/25 in each language. The pre-persona run has 14/25 English
and 11/25 Spanish, and the prototype has 13/25 and 16/25. Latest directed and
citation matches are 71/76 and 62/76. All 50 latest provider attempts were
accepted, with one Spanish source-binding rejection caused by a quoted ownership
citation excluding its attributed speaker. No Hermes execution was needed.

## Complete-graph regression diagnosis

The same-prompt English results changed on three notes. The service restart
retained all entities, relationships, and state. Its occurrence-time citation
added an actor outside the reference span. The mixed completed and planned
actions note added two generic document nodes and their target edges and
changed two exact citation spans. The invoice and approval note became exact.

Five Spanish notes are exact only in the prototype and three are exact only
in the latest Luna run. Three of the five prototype-only notes retain a
source-supported negative ownership edge in production that the reference
does not score. One omitted the attributed speaker from the proposed citation
and was correctly rejected. The fifth is the Spanish sibling of the mixed
actions note and has the same generic targets and a different citation span.
The separate affirmative projection is 17/25 for Spanish Luna and 16/25 for
the prototype. It does not replace the strict score.

Using saved proposals, the unchanged binder and scorer confirmed these
distinctions. Restoring the previously accepted occurrence-time quote made
the English restart exact with no change to the graph. Removing the generic
document nodes and target edges in the diagnostic alone left the mixed action
notes short of exact because of citation spans. Extending the quoted Spanish
citation to include the observed speaker made binding succeed while the
strict corpus still counted the scoped relationship as extra. The diagnostic
does not run in production.

## Ten-example live rerun

The completed report `/private/tmp/memorii-luna-direct.2Sgelf/direct-live.json`
matches the updated prompt digest `96c5e259…`, the ten-example digest
`56d2ae69…`, and the original 50-note corpus. The shared scorer comparison
is `/private/tmp/memorii-luna-grounding-comparison.F7FhuF/latest.json`. The
previous-run comparison reproduced byte-for-byte.

Exact graphs fell from 26/50 to 22/50, from 12/25 to 11/25 in English and
from 14/25 to 11/25 in Spanish. The prototype remains at 13/25 and 16/25.
Directed matches fell from 71/76 to 65/76 and exact citations from 62/76 to
60/76. All 50 provider responses were accepted. Source binding rejected
four relationships, compared with one previously. Both service-restart
notes became exact and the Spanish quoted relationship retained its speaker.
The mixed-action notes still proposed generic document nodes. Hermes
was not needed to score the saved reports.

## Next action

Verify the bounded prompt and demonstration correction on source and installed
direct class requests with a controlled provider. Hermes remains deferred.
