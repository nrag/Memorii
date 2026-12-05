# Extraction recovery fixes

- Work type: implementation
- Delivery fidelity: Level 2
- Status: active
- Parent diagnosis: production-extraction-diagnosis.debug.plan.md
- Scope: fix source-grounded semantic validation, bounded multi-segment
  extraction and recovery, multilingual Luna and Stanza support through
  extensible language packs, open-ended entity and relationship coverage and
  truthful extraction evaluations. English and Spanish are initial examples,
  not the product language limit. Preserve the original 50 labels.
- Related design: [General multilingual graph extraction](general-graph-extraction.design.plan.md).

## Completion contract

Controlled incorrect Luna facts do not commit. Supported multi-sentence notes
retain individual source and retry bounds through the installed writer.
The Luna-first and Stanza-fallback paths support multiple languages through
language packs, with English, Spanish and at least one additional real pack
exercised. Entities and relationships are open data rather than hardcoded
lists. The class and installed Hermes fallback evaluators run on the original
50 notes and report observed behavior, including committed scoped readback. No
paid Luna requests are made on the user's behalf.

## Work ownership

One writer each handles semantic validation, segment/recovery, and multilingual
fallback boundaries. The coordinator handles evaluation diagnostics and
cross-boundary integration.

## Next action

Review the operator's direct Luna rerun after the
[Luna prompt correction](luna-prompt-parity.debug.plan.md).

## Evidence and open gaps

- The user authorized a live class comparison run from their terminal and
  clarified that the class must be called directly. `direct live` instantiates
  `StanzaOnlyLunaTransport` once, calls it once per labeled note, and records
  the dispatch outcome, typed proposal, rejected members, and exact scores.
  Both corpora passed an installed Docker command smoke with simulated SDK
  responses, and 19 focused tests passed offline. Live Luna results await the
  operator's run. The Stanza challenge gaps remain open.
- On 2026-12-04 the installed current production class was evaluated against
  all 50 original notes in the offline Docker container. After three simulated
  Luna failures per note, Stanza matched 56/160 typed entities, 4/76 directed
  relationships and 3/76 exact citations; no event states matched (0/20).
  English matched 30/80 entities and 3/38 relationships; Spanish matched
  26/80 entities and 1/38 relationships, with two source-only outcomes.
  Literal-valued edges are not scored. No live calls were made. This result
  fails the user's class-level objective and supersedes older Stanza scores,
  not the unrelated prior live-Luna prototype result. Report:
  `/private/tmp/memorii-stanza-current-class-50-20261204/class-fallback.json`.
  The active native candidate code currently handles relational-noun paths,
  not the prototype's full verb, action, event and temporal coverage. One
  observed parser error splits `Daniel Wu` into separate sentences. The user
  explicitly excluded importing or merging the prototype bridge.
- The real-Stanza direct labeled test passed both owner examples (six entity,
  relation and citation checks) on an earlier snapshot; an installed Hermes
  test on that snapshot passed the same pair with simulated provider failures.
  Neither establishes current 50-case quality or committed graph facts. Do
  not perform further Hermes runs until the class cases work.
- The direct `StanzaCandidateExtractor` unit was expanded to all 50 frozen
  notes, with separate entity, relationship and citation assertions. A fresh
  offline installed-class run produced 25 passed and 125 failed checks; the
  test does not score event state. The test is deliberately failing and is
  the class-level target for the next iteration. The original prototype used
  `source_graph_parser.py` with curated entity, relation, event and temporal
  rules; the current active candidate extractor only implements a narrow
  relational-noun subset. Restore the needed behavior in the production class
  without importing a prototype bridge, and preserve open labels.
- On the subsequent implementation turn, added exact event-state assertions
  to the direct unit and whole-note exact scores to the class report. The
  whole-note metric requires exact entity, relationship, citation, and state
  counts and does not cover corrections, retractions or literal-valued edges;
  it cannot by itself establish full semantic correctness. Three focused
  evaluator tests pass offline. Production extractor implementation is in
  progress; do not run E2E or request live credentials while class cases fail.
- First native graph-candidate iteration: the installed production class on
  all 50 notes matched 134/160 entities, 47/76 directed relationships, 39/76
  citations and 15/20 action states, with 20/50 scored graphs exact. English
  matched 75/80 entities and 30/38 relationships; Spanish matched 59/80 and
  17/38. Two Spanish cases were source-only because language detection did not
  select Spanish. No live provider calls were made. This is an intermediate,
  failing result and needs coordinator verification and follow-up.
- The next offline class iteration produced 145/160 entities, 57/76 directed
  relationships, 47/76 citations and 17/20 event states; 26/50 scored graphs
  were exact (English 15/25, Spanish 11/25). Two Spanish notes remain
  source-only from language selection. Report:
  `/private/tmp/memorii-stanza-graph-iteration-2/class-fallback.json`. This
  is incomplete, and exact scored graphs do not cover unscored semantics.
- A third iteration produced 146/160 entities, 57/76 directed relationships,
  47/76 citations and 17/20 states, with 29/50 exact scored graphs (16 English,
  13 Spanish). Report: `/private/tmp/memorii-stanza-graph-iteration-3/class-fallback.json`.
  Two Spanish notes remain source-only and the user requires further class
  fixes before E2E or a request for live Luna credentials.
- Tightened the exact-note calculation after finding it could overlook extra
  untyped mentions and unscored facts or operations. Four focused evaluator
  tests passed. Subsequent exact-note results use the stricter rule; earlier
  reported note counts did not check those extra members.
- Iteration 4 with the stronger calculation produced 149/160 entities,
  59/76 directed relationships, 49/76 citations, 17/20 states and 32/50
  exact scored graphs (19 English, 13 Spanish). Two Spanish cases remain
  source-only because the detector did not select a supported language.
  Report: `/private/tmp/memorii-stanza-graph-iteration-4/class-fallback.json`.
  The same iteration repairs some unpunctuated Stanza sentence fragments by
  reusing the loaded pipeline; its effect on legitimate unpunctuated sentence
  boundaries needs focused review. No live calls or new E2E runs occurred.
- A later direct production-extractor unit run (known corpus languages,
  no detector and no provider calls) passed 164/200 checks. Exact results:
  entity checks 46/50, relationship checks 37/50, citation checks 32/50,
  and event-state checks 49/50. All four checks passed for 31/50 notes (18
  English, 13 Spanish). Log: `/private/tmp/stanza-graph-unit-iteration-5.log`.
  The same iteration added an unverified source-literal predicate candidate
  for an unknown verb with unique dependency-bound subject/object; the focused
  non-model suite passed 40 tests. This is still failing.
- User directed that the 50-note set must not be used to overfit the Stanza
  vocabulary. Two newly added corpus-specific event exceptions were removed.
  The next direct run passed 47/50 entity, 43/50 relationship, 37/50 citation
  and 46/50 state checks, with 32/50 notes passing all four checks (17 English,
  15 Spanish). Log: `/private/tmp/stanza-graph-unit-iteration-6.log`. These
  are development-set results, not independent generalization evidence.
- Eight additional authored English and Spanish examples test unfamiliar
  verbs, source anchors and endpoint direction. The real-Stanza run passed
  8/8 after correcting the test to accept either the source verb or its lemma;
  it does not validate entity-type suggestions and is not a held-out benchmark.
- A subsequent direct run passed 47/50 entity, 44/50 relationship, 35/50
  citation and 46/50 state checks, with 32/50 notes passing all four. Log:
  `/private/tmp/stanza-graph-unit-iteration-7.log`. All eight additional
  open-verb checks and 41 focused tests passed. A general minimal time-citation
  experiment improved two cases and worsened five, so citation rules must be
  justified by source-evidence semantics, not tuned to these labels. The
  Stanza-only route still does not reliably classify unfamiliar actions.
- The next direct run produced the same 32/50 note result and check counts:
  `/private/tmp/stanza-graph-unit-iteration-8.log`. Forty-five focused tests
  and the eight authored unfamiliar-verb checks passed. Source-citation
  coverage was added as a separate report diagnostic; exact requirements did
  not change. Work is underway to retain proper-name spans without a known
  type as unverified mentions; its impact still needs a frozen-snapshot run.
- Preserving unfamiliar untyped names is implemented and a focused open-verb
  test passes; one development-set entity assertion now fails because of an
  extra untyped candidate. Preliminary direct counts are 32/50 full notes,
  46/50 entity checks, 44/50 relationship checks, 35/50 exact citation checks,
  and 46/50 state checks. These preliminary counts need a frozen-snapshot
  paired direct/runtime run before they are treated as final for that version.
- Paired frozen candidate, source manifest SHA-256
  `380c95df5b25bf7eeb8a867e6a9f18ae170a72cdacb53bb03f4db404edbfcb20`:
  direct class passed 32/50 notes and 46/50 entity, 44/50 relationship,
  35/50 citation, 46/50 state checks; eight authored unfamiliar-verb checks
  and 46 focused tests passed. `/private/tmp/stanza-paired-direct-20261204.log`.
  The separate detector-routed runtime matched 150/160 entities, 64/76
  relationships, 53/76 exact citations, 56/76 covering citations, 18/20
  event states and 31/50 exact scored graphs. It proposed 65 relationships,
  retained two untyped/unscored members, and left two Spanish notes source-only.
  `/private/tmp/memorii-stanza-paired-runtime-20261204/class-fallback.json`.
  Earlier prototype scores were 145/160 entities, 56/76 relationships and
  48/76 exact citations; note-pass scoring differs and the shared development
  corpus is not independent evidence. No live provider calls occurred.
- Later frozen class candidate, source manifest SHA-256
  `d4e2cbc78be688d560654bcdf8a98215b53d7b538a5bcb9a3d634a65a4e72b4b`:
  detector-routed runtime matched 150/160 entities, 67/76 directed relationships
  (67 proposed), 54/76 exact citations, 59/76 covering citations, 18/20 event
  states and 32/50 exact scored graphs. English matched 38/38 relationships;
  Spanish matched 29/38, with two source-only notes. Zero live provider calls.
  Report: `/private/tmp/memorii-stanza-paired-runtime-v2-20261204/class-fallback.json`.
  The worker is running the companion direct test on this frozen source.
- A later frozen runtime matched 150/160 entities, 70/76 relationships (70
  proposed), 57/76 exact citations, 62/76 covering citations, 18/20 states
  and 34/50 exact scored graphs; two Spanish sources were not routed to
  Stanza. `/private/tmp/memorii-stanza-paired-runtime-v5-20261204/class-fallback.json`.
- Following the user's request, added a separate graph-first challenge of 16
  English and Spanish notes under `evals/source_extraction/challenge-v1/`.
  It includes direction, negation, offers, conditional claims, repeated names,
  unfamiliar roles and past/future events. Original labels remain unchanged.
  The challenge is authored development data, not an independent holdout, and
  its canonical-predicate exact matching can penalize equivalent surface forms.
  Its source/label materialization checks and five class-scorer tests passed.
- Frozen source manifest SHA-256
  `e0d0153f1c5592ca5b2834daa0f47687f4eddd9e3bf5d0a95516ef8ca722cc59`
  produced 35/50 exact original graphs in the direct test (47/50 entity,
  50/50 relationship, 38/50 citation and 46/50 state checks). All eight extra
  unfamiliar-verb checks and 57 focused tests passed. The direct challenge
  passed 2/16 strict graphs; runtime challenge results were also 2/16, with
  3/16 expected ordered endpoint pairs matched regardless of predicate label.
  Direct log: `/private/tmp/stanza-frozen-v6-direct.log`; runtime reports:
  `/private/tmp/memorii-stanza-frozen-v6-original/class-fallback.json` and
  `/private/tmp/memorii-stanza-frozen-v6-challenge/class-fallback.json`.
  These challenge failures include incorrect relationship direction, missed
  affirmative siblings under sentence-wide negation, missing unfamiliar
  actions and ambiguous name types, as well as exact-label differences.
- Frozen source manifest SHA-256
  `8ca4db09bf9eca82b5282b075471d745ec608bf2f5f7211dffc249a0fcb112d1`
  added a bounded dependency-based affirmative-sibling scope rule and the
  generic source-literal role-holder direction rule. Original direct results
  remain 35/50 complete graphs (47 entity, 50 relationship, 38 citation and
  46 state checks out of 50). Challenge direct and routed results remain 2/16
  strict graphs, while an affirmative sponsor candidate is recovered in each
  language without emitting the negated sibling. The gold uses the inverse
  property-style orientation, which the exact scorer cannot normalize.
  Sixty focused tests and eight additional real-Stanza open-verb checks passed.
  Direct: `/private/tmp/stanza-frozen-v7-direct.log`; runtime:
  `/private/tmp/memorii-stanza-frozen-v7-original/class-fallback.json` and
  `/private/tmp/memorii-stanza-frozen-v7-challenge/class-fallback.json`.
  No live Luna calls, E2E runs, GitHub actions or commits were made in this turn.
- Bounded general fix: generic verb argument selection must
  not climb out of a nested noun phrase through `nmod` and attach a nested
  person as a direct verb object. Verify unrelated nested-object negatives,
  ordinary names and active/passive positives on the same frozen candidate.
- The nested-noun boundary fix passed 62 focused tests. Frozen source manifest
  `d1d9cb425160e5eb06ef5104c4c1d2f1779872925ec9b6863e65a596411c520b`
  retained 35/50 exact original direct graphs (47 entity, 50 relationship,
  38 citation and 46 state checks out of 50), and 2/16 exact direct challenge
  graphs. Eight additional real-Stanza open-verb checks passed. Routed runtime
  reported 34/50 original and 2/16 challenge exact graphs; the incorrect nested
  `Ivo -> recibir -> Mara` candidate was withheld. Direct log:
  `/private/tmp/stanza-frozen-v8-direct.log`; runtime reports:
  `/private/tmp/memorii-stanza-frozen-v8-original/class-fallback.json` and
  `/private/tmp/memorii-stanza-frozen-v8-challenge/class-fallback.json`.
- A focused independent review reproduced two remaining defects using real
  offline Stanza: unrelated future/past verbs can give an action the wrong
  state (including incorrectly completed requested or proposed actions), and
  single-quoted assertions can be emitted as asserted facts. These are
  confirmed implementation defects, not benchmark-label issues. The following
  frozen candidate records the fix and its verification.
- Frozen source manifest SHA-256
  `c93f798a90480f8e552d0a5b05514dd06a52dfa1606a3040796be08154cc1665`
  uses dependency-local action tense and recognizes paired single quotation
  marks while preserving ordinary apostrophes. Seventy-nine focused tests
  passed; independent real-Stanza probes confirmed the reviewed mixed-tense,
  request/proposal and single-quoted examples no longer produce the reported
  bad facts. Direct scoring remains 35/50 original graphs and 2/16 challenge
  graphs; eight additional open-verb checks pass. Runtime results remain
  34/50 original and 2/16 challenge graphs, with no live provider calls.
  Logs: `/private/tmp/stanza-frozen-v9-direct.log`,
  `/private/tmp/memorii-stanza-frozen-v9-original/class-fallback.json`, and
  `/private/tmp/memorii-stanza-frozen-v9-challenge/class-fallback.json`.
  A name containing an apostrophe in subject position was not extracted in a
  real-model probe because Stanza labeled the entire sentence as one named
  entity; the next frozen candidate records a dependency-bound repair.
- Frozen source manifest SHA-256
  `e04b342910634c564664536a1322c6d79929d9a4c23628084e1e4cfecb49c59a`
  retains raw overlong NER evidence but derives separate untyped endpoints
  when an unambiguous finite clause is detected. The real-model apostrophe
  example now yields the source-grounded relation. Eighty-one focused tests
  and eight real-model open-verb checks passed. Direct scoring remains 35/50
  exact original and 2/16 exact challenge graphs; routed scoring remains
  34/50 original and 2/16 challenge, with two original Spanish notes not
  routed. Direct log: `/private/tmp/stanza-frozen-v10-direct.log`; runtime:
  `/private/tmp/memorii-stanza-frozen-v10-original/class-fallback.json` and
  `/private/tmp/memorii-stanza-frozen-v10-challenge/class-fallback.json`.
  Remaining uncertainty is semantic, not just a missing test: syntax and NER
  alone do not reliably identify unfamiliar events or canonicalize arbitrary
  multilingual relationships and entity types. The exact-label challenge
  also counts some equivalent wording as mismatches. No reliable further
  general Stanza-only correction has been established without vocabulary
  tuning or another semantic source.
- The user requested no Luna credential request until Stanza works, then asked
  how to decide what is good enough. Prototype-level scores are exceeded but
  the new challenge still exposes real gaps. The remaining decision is whether
  prototype-level behavior is sufficient for an exploratory Luna class run
  while the challenge gaps remain open, or whether the fallback must improve
  first. This is not a release-readiness or E2E approval.
- After registering the Luna prompt, a byte-verified installed wheel
  `ad3033064ecf3e847b4874ecceef9640a6f62437bb3336495dcdb038a302cde2`
  passed ordinary and captured-before-tool Hermes turns in controlled primary
  and three-failure real-Stanza fallback modes (4 tests). They used the real
  prompt renderer and transport with a simulated SDK, returned scoped
  unverified candidate graphs after reopen and made no network calls. This is
  not live Luna quality, committed semantic truth or the 50-note graph score.
  Log: `/private/tmp/memorii-urgent-installed-current-results/pytest.log`.
- The full 50-note ordinary-turn installed Hermes fallback evaluation ran on
  frozen wheel `7bf6ddcd1c3af40f2d99d90f5aae4050336074c2bdaf1fc7d1518fd1dfd15df8`.
  It made 150 simulated failures and zero real provider calls; 48 scoped
  candidate reads succeeded and two were unavailable. It matched 24/160 exact
  typed entities, 0/76 directed relationships and 0/20 event states. Raw
  Stanza types are compared literally. These are unverified candidate results,
  not committed graph facts, and the snapshot does not prove captured-before-
  tool routing or restart. Report:
  `/private/tmp/memorii-stanza-e2e-50-results/e2e-fallback.json`.
- The new 50-note E2E runner completed a one-note offline installed Hermes
  smoke using the public source receipt and scoped candidate read. It made
  three simulated failed SDK dispatches and zero real calls; the Stanza
  candidate matched 1/2 typed entities and 0/1 directed edges. This proves the
  ordinary-turn evaluator path for that snapshot, not the full 50 notes,
  captured-before-tool turns, recovery, live Luna, or committed graph facts.
  Report: `/private/tmp/memorii-stanza-e2e-smoke-results/e2e-fallback.json`.
- The installed public Hermes factory passed controlled primary and real
  Stanza fallback tests on frozen wheel `ebf4bce1ea80698c1f3de2cf89a17eabd55631c9c6fcdbc3023b7b913451e0ad`:
  both scoped candidate reads survived reopen and foreign-author denial, with
  one controlled primary dispatch or three controlled failures respectively.
  This uses no live Luna, does not commit graph facts and predates later
  restart changes. Log: `/private/tmp/memorii-stanza-hermes-exact-results/pytest.log`.
- The existing 50-note E2E runner still targets the retired dual-analyzer
  path. The new path also needs a public authorized turn-to-candidate lookup;
  the installed fixture currently locates its operation fence using internal
  test plumbing. Implement that lookup and update the runner before calling
  the 50-note Hermes evaluation complete.
- A refreshed disposable installed Hermes wheel passed two offline tests:
  a controlled Luna primary retained an arbitrary relation label, and three
  simulated failures selected real Stanza. Both produced unverified candidate
  readback, foreign-author denial and readback after reopening. No live Luna
  request or graph promotion occurred. The test snapshot temporarily removed
  the main-tree startup guard; normal entrypoint activation still needs proof.
  Log: `/private/tmp/memorii-stanza-hermes-reopen-results/pytest.log`.
- A disposable installed Hermes wheel without spaCy, transformers or network
  passed three simulated Luna failures, real Stanza candidate publication, an
  initial scoped read and foreign-author denial. Reopen failed because the old
  V3 recovery sweep treated the candidate as pending legacy work. A targeted
  reconciliation fix has focused test coverage but needs a fresh installed
  run. This is not a live Luna result or a complete graph extraction pass.
  Log: `/private/tmp/memorii-stanza-hermes-retry-results/pytest.log`.
- The actual Luna prototype and its saved six-shot results are in the main
  workspace under `outputs/memorii-proposer-eval-2026-12-03/`. Its 50-note
  run matched 145/160 entities, 56/76 directed edges, 50/76 exact citations
  and 29/50 graphs. It used six demonstrations, occurrence numbers for
  repeated quotes and event states, but constrained types and predicates to
  closed enums. The new transport adapts those examples and output handling
  while making entity and relationship labels open strings. Controlled tests
  cover repeated names and event state; no live quality comparison has run.
- After changing unknown language handling, the full class-controller
  diagnostic ran all 50 notes with 150 simulated dispatch failures and zero
  real provider calls. Forty-eight selected Stanza and two returned source
  only. Exact typed entity suggestions matched 24/160 (English 24/80, Spanish
  0/80); semantic relationship matches were 0/76. Event states and literal
  edges were not scored. This remains an unverified class result, not a
  complete-graph pass or a Hermes test. Result:
  `/private/tmp/memorii-stanza-runtime-und-results/fallback.json`.
- A full 50-note evaluation of the new class controller with controlled
  transport failures produced 24/160 exact typed entities (English 24/80,
  Spanish 0/80) and 0/76 relationships; event states and literal-valued
  relationships were not scored. It made zero real provider calls and 144
  simulated failed dispatches because two language routes were not selected.
  Stanza NER labels are not mapped to benchmark entity labels, accounting for
  some type mismatches. This snapshot predates the `und` change that lets
  Luna run when a local language is unknown; it is not Hermes evidence.
  Result: `/private/tmp/memorii-stanza-runtime-class-results/fallback.json`.
- Factory/evaluator trace: none of the new Stanza-only runtime, transport or
  journal is yet used by Hermes. Completing the path requires an enrolled
  Stanza-only profile and detector in the factory, a post-admission branch
  invoking the real runtime and durable journal, and a scoped candidate read.
  Both the production class runner and installed Hermes runner must exercise
  those seams. The candidate read is not a semantic graph write; general
  relationship extraction and validation remain outstanding independently.
- The new Luna transport uses the open-label graph prompt and a host permit;
  controlled tests exercise it without a live call. Stanza pipelines in the
  new class load lazily and are shared per process; a second extractor checks
  the selected assets once, and repeated requests do not rehash them. The
  combined candidate, transport, recovery, nominal retirement and eval
  entrypoint tests pass (38 tests). Admission, journal, publication and Hermes
  factory integration are still under implementation.
- The old XLM nominal capability can no longer be selected or activated by
  Hermes. Historical selection records remain readable, and four focused
  selection/factory tests pass. The separate XLM-based sentence-model option
  and the old spaCy-based profile still require cutover; this is not complete
  removal from production.
- A Stanza-only recovery controller now reuses the existing dispatch journal
  interface. Focused tests cover a source-grounded unfamiliar label, replay,
  three actual failures before fallback, unknown completion and changed
  source. Independent review found and verified fixes for repeated names and
  a dispatched unavailable outcome; thirteen focused tests passed in the
  independent rerun. These use an injected transport and journal; Hermes, its persistent
  journal and publication are not wired to this controller. The active eval
  wrapper runs the explicitly experimental candidate diagnostic without spaCy
  or XLM and reports production class/E2E modes unavailable; six entrypoint
  tests pass. Its real offline 50-note run reproduces the figures below.
- An offline installed-package diagnostic of the experimental Stanza-only
  candidate class completed on the unchanged 50 examples. It matched 109/160
  expected exact source spans, produced 123 spans, and had exact span sets on
  22/50 notes. Language selection selected 48, was uncertain for one and
  unsupported for one. This is not a complete-graph score: relationship and
  event-state extraction are unavailable, and no Luna or Hermes E2E call ran.
  Output: `/private/tmp/memorii-stanza-class-results/summary.json` and
  `cases.jsonl`. The installed container had no spaCy, transformers or
  wtpsplit. The production factory is not wired to this experimental class.
- The Stanza-only candidate extractor now uses Stanza's native sentence and
  token output without spaCy, XLM or the earlier domain vocabulary. It emits
  unverified named spans and syntax, not semantic relationships or committed
  facts. Its five focused tests and the six source-bound candidate tests pass;
  the shared syntax extraction change also passes 25 existing parser/proposal
  tests (four skipped). This is not an installed runtime or a fallback pass.
  A separate Docker image was built without spaCy, transformers or wtpsplit;
  the earlier image is retained. The original corpus hash is unchanged.
- The production Hermes selection and writer still use the earlier dual
  analyzer contract. A single-Stanza candidate contract exists but is not yet
  connected to those paths; do not report spaCy or XLM removal as complete.
- On 2026-12-04 the user explicitly directed removal of spaCy and XLM from
  extraction. This supersedes the earlier two-analyzer/XLM design for the
  requested path. The existing V3 persisted contract names separate Stanza and
  spaCy evidence; implement a truthful single-Stanza version or reuse a real
  existing single-analyzer contract, retaining historical reads. Do not place
  Stanza evidence in a spaCy field. Keep Luna first and exactly three failed
  provider attempts before fallback; keep labels open-ended and no domain
  vocabulary or English grammar hardcoding. Prior spaCy/XLM test results are
  historical and do not establish the new path.
- The 50-note class fallback diagnostic completed on frozen source/config
  digest `3343ded07381c8e5facdbbfc8d9fe7222b5ca4610d00f5cf135a709eb12897cf`.
  Strict complete-graph matches were 0/50 (0/25 per language); directed edges
  matched 5/76 (English 5/38, Spanish 0/38), proposed entity types 7/160,
  independently corroborated mention spans 82/160, and event states 0/20.
  Zero provider calls were made. This snapshot predates the additional date
  source-reference check and subsequent functional changes. Results are in
  `/private/tmp/memorii-full50-datefix-results/class-open-fallback.json`.
- The user explicitly reprioritized functional extraction above performance
  and model ablation. Further lifecycle optimization and XLM-R ablation are
  paused. The newly started, incomplete lifecycle edits were isolated outside
  the tree at `/private/tmp/memorii-lifecycle-interrupted-20261204/` and removed
  without reverting earlier changes; eight imports and 18 existing focused
  tests pass. The 50-note quality run takes priority.
- The user explicitly rejected hardcoded vocabulary and English grammar as a
  fix. Hand-authored language-specific pattern expansion and its queued tests
  are stopped. Focus is the generic model proposal, source evidence, typed
  normalization, graph write and truthful class/E2E evaluation path.
- The user reiterated that arbitrary and previously unseen entity types and
  relationship labels must survive the production pipeline; there must be no
  closed domain allowlist. Compare the original 50 examples across candidate,
  qualification and graph stages, retaining unknown/uncertain proposals as
  such rather than promoting them to validated truth or dropping them silently.
  In a mixed response, one supported member must not cause unsupported siblings
  to be described as qualified.
- The generic Luna prompt/adapter accepts open labels and action/correction/
  retraction members, but the current qualification loop only processes
  facts. Unsupported local semantics can be classified as a retryable provider
  failure despite a structurally successful response, after which the runtime
  may switch to Stanza. Distinguishing unresolved semantics from actual call
  failure and preserving source-grounded candidates without committing
  unsupported truth is under active investigation.
- The older project recovery path still calls the fixed English/Spanish
  vocabulary in `source_graph_parser.py` and limits relations to owner and
  deadline. The separately selected open profile accepts arbitrary labels but
  its current candidate/validation coverage is narrow. The old path must not
  be described as a generic multilingual default, and replacement or removal
  must wait until the new path is functional and its compatibility is checked.
- The full 50-note class-level fallback ran in offline Docker on frozen
  source/config digest `6fc28c2493348e27f3675e9642b981dd5bdf6191932255f1f1c69bf15ed567bd`.
  It stopped on note 41 because the evaluator accepted only direct date evidence
  while the selected nominal-date path supplied its separately typed evidence.
  At 40 completed notes, zero matched the complete expected typed graph and
  event states with exact citations and no extras; four of 52 expected directed
  relationships and six of 120 expected typed entities matched. These are
  partial proposal-level results. The evaluator must validate both evidence
  types and the complete 50 rerun from one fresh frozen candidate. Original corpus SHA-256
  remains `37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5`.
- A frozen four-note class smoke on wheel `433a2956...` verified installed
  source bytes and made zero provider calls. Stanza returned on all four notes,
  but matched only 1/5 directed relationships, 2/9 typed entities and 7/9
  source mention spans. Event and syntax capabilities were not selected. This
  is a failing smoke, not the full 50-note quality evaluation. Its same-source
  Hermes counterpart was stopped during its first note after over 16 minutes,
  with three controlled retryable provider failures recorded but no completed
  proposal or graph commit. Retained data and logs are preserved; this is not
  an E2E pass. A one-note timing profile found that in its first 138 seconds
  the runtime started 256 open-profile verifications and 43 full hashes of the
  1.1 GiB role-model directory before any analyzer inference or provider
  dispatch. Nested timings must not be summed. Deduplicating checks within
  one authorization operation while retaining fresh dispatch, write and release
  checks initially reduced a representative six full checks to two.
  Independent review found a closing-check gap for independently changing
  selected callbacks; no installed asset/delegation bypass was demonstrated.
  The selected checks are now rerun before fresh closing host/delegation
  checks, and the exact revocation regression passes. Two independent reviews
  found no further concrete defect; 26 authority/analysis tests pass. An
  installed timing rerun is still required.
- The four-note audit traced the Spanish owner miss to unqualified semantic
  label/direction and types despite exact source spans. It traced English
  owner/reviewer to missing copular relational-noun candidates, and the
  deadline miss to an unsupported nested noun/date construction. A generic
  pack-selected relational-noun assertion scope now passes 39 controlled tests.
  Independent review caught and verified fixes for omitted trailing qualifiers
  and ambiguous sibling modifiers; shared scope remains limited. The real parser paths and a
  non-benchmark held-out check remain unproven. A separate generic nominal-date
  evidence path now has local selection and controlled atomic/read hooks. Local
  selection requires matching open and date-role languages (seven selection
  tests pass); it is not factory-enabled. A real source-only probe qualified an
  English positive and withheld English and Spanish negation, but also withheld
  the Spanish positive. That difference is under investigation; no installed
  nominal-date result is established. The existing date V2 cannot authorize
  nominal evidence by itself.
- The earlier 56/76 Stanza result measured candidates from the old
  `source_graph_parser.py` vocabulary and hand-built English/Spanish label
  mappings; it did not pass the independent production qualifier or writer.
  A separately scoped, source-bound multi-clause qualification is under
  development because the current whole-sentence rule can withhold an
  otherwise supported relationship beside an independent clause. Sibling
  negation and attribution must not leak across clauses.
- The E2E evaluator previously counted normalized proposal event states even
  when no protected event read had occurred. It now scores only successful
  protected reads and records whether one occurred (61 focused event/runner
  tests passed, two skipped). The full class and E2E runs must use one frozen
  candidate; separately rebuilding a changing checkout is not comparable.
  E2E now exposes `--partial-sources` with a required sentence profile and
  forwards it through isolated workers to the installed factory (64 broader
  runner tests passed, two skipped). Pack-change retry remains unimplemented.
  A further report fix labels normalized-proposal and unverified-type metrics
  separately from protected graph readback; 74 evaluator tests passed with
  three skips. The older frozen smoke predates those report-label changes.
- Repeated independent analyzer calls made an installed event primary take
  14m48s. A phase-local raw capture reuse change is under independent review;
  it retains fresh writer-preflight and protected-read scopes. Independent
  review found and confirmed fixes for incomplete captures and copied-context
  lifetime; child-task isolation is also covered. Thirty-three focused scope
  and controller tests pass with one skip, and the independent review suite
  passed nine. The current real event fallback uses the earlier wheel, so no
  installed speed gain is claimed.
  The separate typed clause-evidence codec now passes synthetic dual-parser
  positive, sibling-scope, reversal and incomplete-evidence tests. Explicit
  local selection against an active language profile also passes focused
  tests. A versioned store arm and read-evidence join are under construction;
  20 controlled clause snapshot/release and related checks pass. A real offline Stanza/spaCy probe passed four
  bounded cases: positive, negated sibling, attributed sibling and own
  negation withheld ([results](reproduction/source_clause_english_results.jsonl),
  [probe](reproduction/source_clause_english_probe.py)). One Spanish
  positive-with-negated-sibling case also passed
  ([results](reproduction/source_clause_spanish_results.jsonl),
  [probe](reproduction/source_clause_multilingual_probe.py)). A disposable
  three-clause real-parser probe retained the first positive clause, but the
  analyzers disagreed on the third clause's attachment, so it does not prove
  that the third relationship can be saved.
  A disposable
  installed primary on clean wheel `7c5cf3d3f49e6e093095c2bff99fa87ec8c58c502ca812f4b0d3a8bdf171afb3`
  committed the positive clause, withheld its negated sibling and returned a
  scoped citation after reopen. On the same wheel, fallback passed after three
  controlled failures and returned the scoped citation (204.19 seconds). Its
  actual retained primary records pass writer/reload,
  evidence-removal and changed-input checks. A controlled combined
  nominal/date/clause generation passes marker, merge and conflicting-input
  checks; no real combined extraction has run. The main factory exposes the explicit,
  default-off clause selection; the latest expanded qualifier, fallback and
  combined factory path still require installed verification. These are not
  corpus scores.
- A separate event-only V2 publication now binds selected source, fence and
  provider/fallback journal. Controlled tests cover primary and three-failure
  selection and withhold negative or conditional cases. Its observation is
  synthetic; controlled atomic writer/recovery and protected-read branches now
  exist (14 combined deterministic tests passed), but real-analyzer and
  installed replay are not yet complete. It does not represent execution-action
  state. The class and Hermes evaluators now recognize event V2; their combined
  focused suite passed 71 tests with three skips. The first real-analyzer event
  primary failed before publication with `source_alignment_authority_unavailable`
  on wheel `59b51f62...`: the retained V3 dispatch remains reserved and its
  claim expired while the selected recovery analyzer was still running. The
  heartbeat started only after that call returned. The fenced heartbeat now
  runs during recovery; 26 recovery/journal tests pass, including long
  qualification, lost renewal, exactly-once dispatch and replay. The corrected
  installed primary passed on wheel `9d4ef981...` in 888 seconds, including
  one controlled provider dispatch, V2 publication, protected read, foreign
  user denial and reopen. Its three-failure Stanza fallback also passed on the
  same wheel in 1,105 seconds, including read, foreign-user denial and reopen.
  The proven English pack
  recognizes an explicit `finish` marker as `finished`; it does not yet
  establish the corpus's completed/planned state coverage in English or
  Spanish. An independent EN/ES candidate marker-pack probe
  matched three of four positive cases and withheld both negated controls; the
  remaining English case exposed analyzer lemma disagreement. A revised pack
  matched one of two fresh English positives and withheld both negative
  controls; it remains unselected and does not establish event coverage.
- `memorii-hermes select-open-graph` now stages verified configured language
  assets and invokes the real selector, with an explicitly operator-supplied
  model identity. Five synthetic setup tests, including a factory restart, and
  four selection tests pass.
  It does not turn on the experimental capabilities or prove live quality;
  a fresh installed real-assets setup/restart remains to be exercised.
- Pyright on the authority, normalization host and execution modules reports
  initially reproduced 16 errors and one warning from clean HEAD `592a0c2`.
  Three execution-module errors were subsequently corrected with explicit
  narrowing; its targeted Pyright now has zero errors and its 27 recovery
  tests pass. The dynamic `__all__` warning and baseline authority/host errors
  remain. Targeted new selection and factory checks pass.
- The copied checkout contained a setuptools `build/` tree whose timestamps
  caused an initial newly built wheel to package an older
  `luna_recovery_dispatch.py`. Its installed tests failed to import V3.
  Inspection of the wheel confirmed the stale contents, while the source
  contains V3. The evaluation wrapper now removes the copied generated build
  directory before installation and verifies installed Python module bytes
  against the copied source before scoring. The clean wheel contains V3 and
  matches all 788 source modules. A focused check detects stale and missing
  installed modules. Earlier results
  must not be assumed to establish the current source behavior without
  confirming the wheel contents; repeat the evaluations with the fixed wrapper.
  On clean wheel `705736cc3200558bf99232e6d7853089a14578a2afcfa3418a6c4317a9ed7f2d`,
  the installed syntax primary and three-controlled-failure fallback passed
  source publication, protected read, wrong-author denial and reopen. Both
  mention primary and three-failure fallback also passed on that wheel: four
  installed tests passed in 1,904.80 seconds. This wheel predates the latest
  date, event, clause and setup changes.
- A timed replay of the unavailable syntax read reproduced the cause: analyzer
  rederivation completed after 54.36 seconds, and its scoped grant had expired
  before the release check. A request-local reauthorization fix and controlled
  revocation tests are in progress; the installed replay has not yet passed.
- The two real analyzers independently qualified the exact ISO date span in
  `Lina scheduled 2027-12-04.` using a versioned role pack despite differing
  dependency parses. This is source-only evidence, not a persisted fact or an
  end-to-end result. Local V1 and V2 date-profile selection round trips and
  rejects a different language or base profile (5 selection tests passed).
  The opt-in factory now passes the selected V2 pack to the writer; V1 remains
  denied. The selected authority and stage passed 46 focused tests with four
  asset-gated skips, and 13 controlled read/release tests passed. A frozen
  installed primary and three-failure fallback fixture awaits the analyzer
  slot. The first clean installed primary attempt on wheel `3f28b987...` failed
  before commit after one controlled provider call: the V2 rederiver rejected
  analyzer-lane evidence that did not match the retained request. The complete
  pytest state is `/private/tmp/memorii-date-v2-results/primary-run`; diagnosis
  found the rederiver compared raw `LinguisticAnalysis` to retained lane wrapper
  objects. The date V1/V2 comparison is fixed; three regressions cover both
  rederivers and substituted analyzer output. The clause sibling now uses the
  same typed, fingerprinted retained-analysis helper; nine date/clause focused
  tests pass. The corrected installed date primary passed on clean wheel
  `47ab18c756d1c9a2fb0c8677a23cf198464b7d68bcf8d7fa76ada7ffe11017ab`:
  one controlled provider response committed and returned the exact ISO value
  and citation after reopen (188.86 seconds). On the same wheel the fallback
  passed after exactly three controlled failed provider attempts (201.01
  seconds), saving and reading the exact date and citation after reopen. Both
  evaluation runners now select V2 from an explicit date pack.
  The real retained generation also passes V2 writer/recovery checks, including
  denial of missing evidence and simultaneous version markers.
  A short Spanish date probe stopped at uncertain language detection before
  either analyzer ran. A longer independent Spanish note routed successfully,
  but both parsers attached the date with a role absent from the candidate
  pack, so it was withheld. A revised pack passed separate longer Spanish
  positive and negated source-only examples; Spanish installed write/read and
  short-note routing remain unproven.
  Class scoring uses only the date span reconstructed by the selected source
  evidence; 64 evaluator tests passed with three skips, and three additional
  date-scoring tests passed. No full date evaluation has run.
  Relative dates and general event meaning remain open.
- A source-only 22-case completion diagnostic ran the previously available
  multilingual mDeBERTa NLI model offline with a threshold of 0.98 fixed before
  execution. Independently phrased natural hypotheses accepted 4/8 completed
  examples (all Spanish) and 0/14 negative examples. The generic event-phrase
  template accepted 0/8 completed examples and incorrectly accepted one
  interrupted Spanish event as completed with score 0.998535. The template is
  not enrolled or suitable as a generic completion authority; this bounded
  experiment is not a general accuracy estimate and does not measure the
  installed event path. The reproducible script is
  `reproduction/nli_event_completion_probe.py` (SHA-256
  `f6d58ccdb99abaae8d20408cc9e67f4002d5d46d62fec67eaf6f339e4c2f7cd7`);
  results are `/private/tmp/memorii-event-nli-results/event-completion-results.jsonl`
  (SHA-256 `eb70f0a203b43ce86b0d685b63f5442f6f12248dc26260398524ae6daa3e4053`).
- A later, installed production-class smoke matched both entities, the directed
  relationship, and the exact citation for one English note, using selected
  nominal and type evidence with zero provider calls. This is one case and
  does not establish overall quality. The subsequent offline 50-note class
  run with nominal and event configuration matched 1/76 directed relationships,
  4/160 typed entities, and 0/20 event states, with zero provider calls. English
  matched 1/38 relationships and 4/80 entities; Spanish matched 0/38 and 0/80.
  It used wheel `e5357fcd2211c820d78b3b65012a180b6ea5ff378d7780ca922e3e682a3a97f1`;
  report `/private/tmp/memorii-event-nominal-class-50/class-open-fallback.json`.
  This fails the quality objective and predates the source-name boundary fix.
- The general source-name boundary logic is now shared by verb and nominal
  candidates, retaining direction and using pack-provided evidence rather than
  project-specific vocabulary. Thirty-five focused tests passed. Installed
  prepositional and passive examples passed on wheel `b27f158add0c0c846cfeb06521cf05023dd9d15aa1d1cb39cb8bfd4e8b4b3c0c`,
  each with both one controlled Luna response and three controlled failures
  followed by Stanza. They verified direction, citation and readback after
  reopen; they are not live Luna calls or a rerun of the 50-note evaluation.
- A separate real French pack passed a controlled installed primary and
  three-failure fallback checkpoint on that wheel, saving and reading the
  source-literal relationship `répare(Lina, Orion)` with the exact citation.
  This is a third-language path check, not a French quality benchmark.
- A frozen four-note class rerun after the partial-NER boundary change still
  matched 1/2 English and 0/2 Spanish relationships. `Juniper Landing` was
  still narrowed to `Juniper`; actual Stanza and spaCy structures need tracing.
  Report `/private/tmp/memorii-name-boundary-class-smoke2/class-open-fallback.json`.
- The selected independent-NER refinement then matched 2/2 English directed
  relationships, both exact citations, and 4/4 entities in the same four-note
  diagnostic, with one additional literal edge and no provider calls. Spanish
  remained 0/2 relationships and 0/4 entities. This is not a full-corpus run.
  Report `/private/tmp/memorii-ner-refiner-class-smoke/class-open-fallback.json`.
- An opt-in language-pack phrase policy then produced the Spanish source
  relation `tiene a su cargo(Daniel Wu, Juniper Landing)` with exact spans and
  citation. It did not establish the benchmark's English `owner` predicate or
  types, so the Spanish score remains 0/2; the direct Spanish case is withheld.
  Report `/private/tmp/memorii-spanish-phrase-class-smoke-v5/class-open-fallback.json`.
- Stanza recovery currently returns only mentions needed by qualified facts;
  the 50-note evaluator therefore does not demonstrate retention of standalone
  entities when their relationships are absent or rejected. Entity-only
  qualification and scoped persistence are not yet wired. A new typed,
  source-bound mention observation intersects selected independent analyzer
  spans and retains open type labels as unverified suggestions. An opt-in
  capability now captures the selected analyzers and binds the implementation
  fingerprint to the selected language profile; explicit selection and a
  default-off factory switch are implemented. The selected controller is wired,
  but persistence and readback remain unproven. This does not establish
  general entity extraction. Mention-only output also needs
  an explicit selected-outcome contract. An experimental V3 journal now seals
  the actual Luna response or three failed calls and the selected local result,
  including per-segment replay after merging; 22 focused tests pass. The
  selected controller is connected. Same-generation atomic mention publication
  and a protected read path are implemented; retained-request tests cover
  missing sidecar and substituted journal. An installed-wheel fallback test
  on `ea70c2383bf62b735c28af28daedb9e8e11b28431012631ed6a8b5b6241e65a7`
  passed after three controlled failures, including protected read, wrong-author
  denial and reopen. Its primary case failed before writing; after a targeted
  fix, primary passed the installed read, insertion-race, wrong-author and
  reopen checks on wheel `f8c28e883b38ae7326f67433f4e3fef1efc28bd2b811d16b1ff5505523930fd9`.
  Both paths still need a same-final-candidate run. The candidate record
  retains the full exact source reference and evidence; seven focused mention
  tests, Ruff, and targeted Pyright pass. Real English/Spanish analyzer smoke
  found exact named spans but retained conflicting type suggestions; it did not
  write memory or call Luna. Current observation only intersects named-entity
  spans: common nouns, events, times and novel proposed entity types remain
  uncovered. A controlled mixed fact-plus-standalone-mention test now passes;
  this is not yet installed publication or readback evidence. Nine focused
  selection/evidence tests and targeted Ruff and Pyright checks passed. A
  broader local authority suite was killed at a 1 GiB Docker memory limit.
  A 3 GiB run against the moving tree reported 22 passes and two preference
  ledger-reload failures. The frozen reproduction first lacked package
  metadata and then stopped on an unfinished syntax-builder interface;
  neither reproduction resolved the original failures. After the builder was
  completed, both preference checks passed on the frozen replay-fix snapshot
  with the package installed in Docker (2 passed in 124.85 s). The exact cause
  of the moving-tree failures was not established; the full authority suite was
  not rerun on the frozen snapshot.
- The additional experimental syntax arm provides language-pack-selected,
  source-bound token and phrase evidence without asserting type, occurrence or
  time meaning. Local selection and the default-off factory switch pass
  focused tests, Ruff and targeted Pyright. A retained-request writer test
  covers shared syntax/mention/event generation; protected read, evaluator
  integration and installed proof remain in progress.
- The user's handoff example still lacks a saved generic event-to-actor graph
  claim. The existing source-event observation can expose a cited event and
  roles under its limited selected marker/scope rules, but it is not a normal
  graph relationship or native execution action. Existing event-fact artifacts
  are being traced into candidate qualification, atomic write and scoped graph
  read. Its first disposable installed primary wrote the source-event sidecar
  but failed before graph commit with `new identity consumer has no pending
  producer target`. The retained trace is
  `/private/tmp/memorii-event-fact-results/primary-console.log`; the identity
  mapping is under investigation. Retained records show that graph planning
  omitted selected event-fact operations, and both stored roles were labeled
  `actor` although the test required distinct actor and target. The latter is
  caused by choosing the first `*_digest` field (the shared event subject)
  rather than the fact's own digest. The graph reload fix and distinct-role
  operation identity fix pass regressions against the actual retained failed
  request, including a real graph-free interpreter replay; historical V3 member
  ordering remains unchanged. A diagnostic installed primary passed in 435s,
  saving distinct actor and target graph claims and the planned state, then
  reading all three after reopen. A later current-build primary passed the same
  graph and planned-state checks in 437.86 seconds on wheel `9e2e9824...`, with
  one controlled provider attempt. The main factory has an explicit default-off
  option; the three-failure event-fact fallback remains required. Moving the new identity helper out
  of the sealed `contracts.py` restored its exact manifest SHA-256 without
  changing generated registry artifacts. Decoder-source verification reports
  no mismatches and 26 authority/analysis tests pass. The new module is now
  included in the selected open-profile component fingerprint, alongside the
  interpreter and graph planner touched by this fix; change detection passes a
  focused test. The in-flight event-fact wheel predates that last fingerprint
  expansion and is diagnostic rather than exact-current proof.
  No end-to-end action claim is established.
- The open Luna adapter currently rejects otherwise grounded literal values,
  and the source-literal qualifier only accepts positive asserted entity-to-
  entity facts without attribution or temporal qualifiers. Typed literal/date
  and broader lifecycle qualification are implementation gaps, not merely
  unrun tests.
- An opt-in ISO-date candidate, typed source evidence, stage builder and
  literal-aware reader are under integration. The selected prompt now has its
  own materializer and transport identity, while the date factory option still
  fails closed. A real-analyzer probe found that ordinary ISO examples attach
  the date differently in the two parsers and are rejected by the direct-object
  qualifier; a data-driven temporal-role check is needed. Atomic date evidence,
  installed replay and non-ISO or relative values remain open.
- The experimental source-syntax arm now has selected token/phrase evidence,
  a language-pack sidecar, a default-off factory switch, controlled atomic
  publication and protected-read tests. Its first installed primary and
  fallback attempts selected spans but failed to publish because the recovery
  claim expired during repeated local analysis. Fenced claim renewal and a
  preflight/rebind path have since been added. The next installed primary
  saved its syntax sidecar, but protected read returned unavailable; fallback
  was interrupted to diagnose that failure and has no result. No full 50-note
  syntax score is claimed.
- Independent implementation audit also identified open work for general
  predicate meaning and inverse direction, negation, attribution, corrections,
  retractions and action-state writes; selected nominal and phrase cases do not
  cover those families. The full current 50-note class and Hermes runs have not
  been repeated. The older isolated Hermes run had zero scoped relationship
  matches, two readable claims and 15 failed cases; it is not a score for the
  present candidate. The default factory still leaves the new capabilities off.
- The first activated installed all-unresolved diagnostic failed at handoff:
  Hermes already has a preplanning operation when preparation finds no usable
  child, whereas the initial no-graph terminal required no operation. The
  transaction now closes that exact unleased operation, and a 278-test offline
  suite includes duplicate-outcome prevention. The activated installed test on
  wheel `f1056328…e2237dd` saved the terminal and ledger, reopened, returned
  the scoped unresolved result, and denied a missing source-result record.
  The test used a test-scoped V4 verifier; automatic reconcile after reopening
  logged two authorization-unavailable warnings. The pinned-witness restart
  fix then passed the clean installed test on wheel
  `d7508564d4d04f1818476868f668ef6b4783dcdb829c9221849bc5795e3efd76`:
  the source upgraded to a pinned record, reopened, reconciled exactly one
  unresolved outcome, and made zero provider calls. This still used a
  test-injected verifier and does not enable the production V4 path.
- Independent review found that an event publication and terminal could be
  individually valid without an exact normalization replay join. The join and
  a substitution regression were added. The earlier installed event readback
  predates the fix and must be rerun on a later wheel.
- The experimental all-unresolved writer now creates a no-graph source
  result and an observation-ledger finalization in the same transaction;
  two focused ledger tests passed. Public partial lookup now verifies the
  complete returned evidence closure against suppression both before and
  immediately before release; 14 focused lookup and replay tests passed.
  A wider offline set of 277 storage, lookup, admission, ledger-replay and
  activation tests also passed. The installed activated-writer checkpoint,
  follow-up of unresolved children after adding a pack, and default production
  activation remain unproven.
- Current continuation: the candidate adds a separately versioned, optional
  model-backed sentence capability, source-bound sentence and language proofs,
  and corresponding materialization and host composition. The V1 and V2
  paths remain distinct. An offline focused run passed 130 tests with one
  skip, but the new installed Hermes path has not yet completed an integrated
  commit and reopen. A captured-source/release-pin collision was found and is
  fixed in a controlled storage/reopen test; a shared-parent routing defect
  and a structured multi-message projection defect were also corrected.
  Model-backed preparation is now selectable in the class and E2E evaluators;
  44 evaluation-runner tests passed with three skipped. A compatible local
  model runtime was needed and the installed-model checkpoint is running.
  These checks do not establish extraction quality.
- The 50-note direct-class Stanza fallback evaluation has now run against an
  installed wheel with the opt-in local sentence model and unchanged corpus.
  It matched 0/38 English and 0/38 Spanish directed relationships, and 0/20
  event states; it proposed three relationships total and made zero Luna
  calls. Ten notes abstained entirely. This is a failing quality result and
  does not test graph persistence. Report:
  `/private/tmp/memorii-open-v3-class-eval/class-open-fallback.json`.
  Wheel SHA-256: `bfdb52f8037903e9bba886316906e894e2f6185356fb991fc785c4de43f6452c`.
- The installed Hermes two-sentence primary diagnostic dispatched two
  controlled requests. One source-literal relation was normalized, committed,
  and read after reopening; the second was withheld during qualification and
  therefore was not committed. This is not a passing two-sentence test.
  Its retained diagnostic state is under
  `/private/tmp/memorii-sat-hermes-results/primary`. Wheel SHA-256:
  `e050e5745ee846db5ea19c03dd366dc010186cc419d2bb4432ef9bb7de14f853`.
- The failure was caused by spaCy emitting leading whitespace as a token on
  the second sentence. After filtering whitespace while retaining exact
  offsets, an installed-wheel fallback test passed with real local sentence,
  language, Stanza and spaCy models: six controlled failed dispatches, two
  Stanza proposals, two committed claims and exact-citation scoped reads after
  reopen. Wheel SHA-256:
  `c62229df1585534d22693cc3ba911f9a8809c408c8b62d6ed5d109536d35ac5a`.
  This demonstrates two simple source-literal sentences, not general graph
  quality or the full 50-note evaluation. The controlled primary run on the
  same wheel also passed: two successful controlled dispatches, two committed
  claims and exact-citation scoped reads after reopen. Neither run made live
  Luna calls.
- Audit caveat: the later integration test harness may have inherited the
  repository pytest `pythonpath` setting, so the two-sentence and mixed-source
  results above are not yet proven to have imported the installed wheel. They
  remain controlled integration evidence pending a rerun with configuration
  disabled and an explicit installed-module-path assertion. The separate
  50-note class run installed a wheel outside the source directory.
- Independent review confirmed that V3 preparation currently rejects a whole
  message when one child has an unsupported language or uncertain sentence
  boundary. This loses otherwise eligible sibling sentences and conflicts
  with the partial-results requirement. Remediation must retain explicit
  unresolved child evidence and cannot silently treat an incomplete source as
  fully processed.
- The V4 source/terminal implementation is still opt-in: independent review
  identified that the existing public outcome lookup cannot expose a partial
  terminal, and a completed partial operation does not automatically retry
  unresolved ranges after a language pack is added. Both need explicit,
  authorized lookup and idempotent retained-source follow-up before this is
  a complete partial-results workflow.
- An installed mixed-language test now passes on wheel SHA-256
  `22f22e155ae09aab9b2170ea425b781d52e44a94e9f642e6e54c2e7fe336d8f9`:
  one controlled Luna call for the supported English child, a committed claim
  and exact citation after reopen, and an authenticated partial lookup showing
  the unsupported Spanish range. It used a test-only partial verifier and
  does not prove a follow-up retry or production activation.
- The initial all-unresolved control omitted the canonical source finalization
  observation-ledger entry required by
  `docs/design/semantic_ingestion_observation.md`. A no-graph ledger grammar
  and replay have since been implemented and passed focused offline tests;
  activated installed-writer verification remains outstanding.
- An opt-in partial-source verifier now reruns the selected sentence model and
  each selected or unresolved language decision and rejects changed results.
  Focused controlled tests pass. It is not yet connected to the default
  factory: the verifier is currently called from storage snapshot and commit
  boundaries, so directly wiring it would run model inference while holding a
  storage lock. Composition needs a source- and fence-bound proof generated
  outside the lock and inexpensive current-authority checks inside it. The
  experimental preflight now covers capture, prepared-source publication,
  all-unresolved, graph-authority and terminal-graph publication, and the
  protected partial-outcome and open-graph reads. Focused tests cover simulated
  locks, changed source/fence/selection, and modified or newly inserted V4
  records during a read; a frozen 306-test local suite and Ruff passed. A real
  model installed test exposed an uncovered prepared-source load on restart.
  After fixing it, the real-model guarded installed restart passed on wheel
  `583dab2a67d0ff0b0d803eadf1f8ad56a8eb724199016b2808383eb9dee533da`,
  recovering exactly one unresolved outcome with zero provider calls. A later
  nested-scope change rejects changed source/fence without further inference
  and passed 38 focused tests. The clean installed restart on wheel
  `604526acc18d17f61423165914645a8c86f3a65900d028a40372c0dc1bb0d144`
  passed with real local model revalidation and one recovered outcome; that
  snapshot also passed 307 focused tests. The real guard is now wired behind
  an explicit default-off factory option; 51 focused factory/guard tests, Ruff,
  and targeted Pyright pass. The factory-backed installed test passed on wheel
  `0252be87d10a0cf171b31829d07c89962e2aa5a81ab880af79eb7f9834d3b8bd`
  with the real verifier and zero provider calls. The factory-backed mixed-
  source test on wheel `bb8c0ea8ac7271a972404beb9d910200c28561cd7c464a493931026671b767da`
  failed at handoff. After handoff and recovery-replay scope fixes, the rerun on
  wheel `89341456938ae4a6c7623d7dc107d98983fafca46fb31c615dfa1b3a7029ef7d`
  advanced to graph construction and failed when that owner reloaded the V4
  source without a preflight proof. The graph-host family was then scoped;
  wheel `7ebad5a6dac1f2bfe7194cda2b5203431e0015d1d6eef881c9ba551f5cb8a014`
  committed the selected child but failed on reopen when ledger activation
  reloaded the V4 source without the proof. After covering the startup and
  activation owners, the factory-backed mixed-child test passed on wheel
  `e33d805fda704c0e7d76bb5d28d66e9359abd0a78e4342ed137333bb27b387cd`:
  one supported child committed with its citation, one unsupported sibling
  remained unresolved, and authorized readback survived reopen. It used one
  controlled provider attempt. Pack-change retry remains unimplemented.
  Historical
  selection changes and follow-up retry still require complete integration;
  this remains disabled by default.
- The retry successor must be separately versioned and bind the prior terminal,
  the exact processed-child evidence, and only the unresolved ranges selected
  for retry. Historical evidence must be verified against its archived
  selection; new work must use the current language pack. This is an
  implementation decision, not evidence that the successor exists yet.
- A typed retry intent and deterministic successor fence now bind the retained
  terminal, prior selected segment IDs, exact unresolved ranges and the new
  selection. Controlled tests include the real mixed-child checkpoint. This
  identity contract grants no dispatch or write authority and is not wired to
  reconciliation. The current V4 source loader also requires the active
  detector route and sentence policy before accepting its source-specific
  proof. After a pack change, those checks reject the historical source even
  if its old assets are archived. Completing retry requires a separately
  authenticated, exact source-and-fence historical route/policy verifier,
  durable successor admission, selective unresolved-range processing, and
  idempotent dispatch and writes. Do not authorize stale fresh admissions.
  Retry design is paused while current extraction fixtures are completed.
- Changing the selected model or language packs can leave the sentence profile
  bound to the old open-profile identity and prevent startup. Retained V3
  sources also require the original profile and assets for replay, so simply
  deleting or rebinding the sidecar is not a complete fix. Historical
  selection and recovery are being investigated.
- Runner review identified incomplete-case, provider-attempt, action-scope and
  timeout reporting defects. The evaluator now distinguishes attempted and
  completed cases, bounds uncertain dispatch counts, records exact-fence
  language/sentence preparation as unresolved rather than a terminal result,
  preserves Hermes worker recovery, and marks unverified action scoring as
  uncertain. The configured case deadline reaches the child worker. Focused
  runner tests passed 48 with three skipped; these do not replace installed
  real-model evaluation.
- The user's later instruction specifies Stanza after three failed Luna calls.
  It supersedes the older recovery-plan wording that stopped after a confirmed
  nonretryable HTTP error: completed 4xx/5xx provider failures count toward
  the three real calls. Local credential absence, denied egress, indeterminate
  completion and rejected model output remain distinct and do not invent
  attempts or become confirmed transport failures.
- On real source-bound English analyzers, a source-only research prototype
  uses unanimous WordNet/NOMLEX nominal-role alternatives to distinguish
  `owner(Orion, Lina)` from its reversal for `Lina owns Orion.`; negative and
  reported variants are withheld by the scope guard. The lexical evidence is
  not yet enrolled or retained in the production writer and this isolated
  example does not establish general relationship or multilingual quality.
- The default generic graph stage admits only source-literal facts; the
  experimental selected nominal path also admits its independently checked
  noun relations. The existing action branch is tied to an execution-branch
  policy and cannot represent arbitrary source-observed event states.
  General event/action-state extraction and persistence remain open.
- A separate source-event candidate, selected capability and typed evidence
  overlay now have 13 passing controlled tests. They preserve the separation
  from execution actions and do not infer completion solely from tense. The
  event overlay and source-attributed state record now have opt-in writer/read
  plumbing; the English checkpoint below passes, while broader real-model and
  multilingual evaluation remain open.
- A later installed-wheel English event-state primary fixture passed with
  controlled Luna transport and real local analyzers, including atomic state
  publication, exact-citation protected read, foreign-author denial and
  reopen. The guarded saved wheel SHA-256 is
  `b56f7361af6e36e5ef929f48ec2161641cd251a3503b2bb9c336f879399ab8b9`.
  The corresponding three-controlled-failure Stanza fallback also passed on
  the same wheel with state publication and protected read after reopen.
  Both cover one English explicit-marker case; 50-note and multilingual
  quality remain unproven, and neither used live calls.
- Open relationship work remains experimental and opt-in. Separate typed
  raw-parser, lexical-role, relational-noun and selected-capability evidence
  contracts preserve the existing V3 bytes. Local positive/negative source
  probes and focused tests pass. The controlled primary installed checkpoint
  below now covers one such relation; fallback and broad quality remain open.
  A real Stanza and
  spaCy probe now preserves multi-token NER offsets for `Barack Obama` and
  `Paris`; it is not a multilingual accuracy measurement.
- A later experimental installed-wheel primary checkpoint passed with real
  local analyzers and one controlled Luna response: the generic relational
  noun claim was committed and returned with its citation after reopen. Wheel
  `8c1b30f9…c3b1b7c7`; the test verified imports from site-packages. The
  same wheel passed the corresponding three-controlled-failure Stanza fallback,
  with a committed claim and exact citation after reopen. The capability
  remains off by default, and full 50-note quality is below target. A later
  orphaned-sidecar guard in the working tree is not covered by that wheel.
- A later isolated installed-wheel nominal test passed on
  `b25c2a2b…67091134`, including commit, exact-citation read after reopen and
  denial after removing or suppressing the supporting nominal publication.
  It remains one controlled English source, not the full benchmark.
- Generic prepositional relationship candidates now have an opt-in,
  pack-configured two-parser qualifier preserving the exact verb and
  preposition; 29 focused tests pass. Real-model and installed write/read
  verification remain open. Passive voice is not yet implemented.
- The subsequent full class fallback run used the selected experimental
  sentence and nominal models, verified installed-wheel imports, and made no
  provider calls. It matched 1/38 English and 0/38 Spanish directed relations,
  3/160 typed entities, and 0/20 event states. Report:
  `/private/tmp/memorii-nominal-class-50-v3/class-open-fallback.json`.
  This is a failing result and replaces neither the quality target nor a
  production end-to-end evaluation.
- The same report records 10 notes abstaining before preparation (19 expected
  edges), 35 prepared notes with no qualified edge (49 expected), and five
  English notes producing eight edges, one an exact match. Candidate diagnostics
  include 24 missing-direct-object, 10 missing-subject and seven passive cases;
  these overlap and do not identify every cause. Four proposed edges had the
  right endpoint containment and exact citation. The report cannot yet
  distinguish all generator, qualifier and cross-language-label failures.
- Source-only replay of the ten preparation abstentions identified six
  uncertain sentence boundaries and four uncertain language decisions; three
  of the latter also had a separately selected sibling. No thresholds or gold
  inputs were changed for this diagnostic.

- Generic proposal types now accept arbitrary entity and relationship labels,
  and a source-attributed predicate policy and scoped reader have been added.
  The initial reader unit fixture reconstructed a closed-catalog commit with
  open-policy selection simulated, so it did not itself prove generic writes.
- Later installed-wheel checkpoints did prove the genuine open-profile path
  for a simple source-literal relation: both a controlled Luna response and
  three controlled failures followed by Stanza produced a committed claim
  with scoped readback after reopen. Arbitrary entity type labels remain
  explicitly unverified. This does not prove nonliteral or inferred labels.
- The complete offline 50-note fallback baseline matched 0/76 exact directed
  relationships at class level and 0/76 through Hermes. Hermes recorded two
  scoped-readable claims, 177 scripted attempts and 15 runtime failures on
  the earlier frozen snapshot. The updated class run also matched 0/76 and
  0/20 event states. Reports and model experiments are linked from the
  related design WorkPlan. These are failing quality results, not live calls.
- The current source-literal qualifier also requires the relationship name to
  match the source verb. It will reject valid inferred labels such as `vendor
  interaction owner`; future assignments, source-grounded temporal facts,
  and general semantic qualification remain implementation gaps. See the
  related design WorkPlan for experiments and review findings.
- A legacy JSONL replay test failed with an activation/inventory mismatch
  while the working tree was actively being edited. The same test passed on
  unchanged HEAD (153.26 seconds) and on an instrumented stable snapshot of
  the current tree (114.38 seconds). Its cause is undetermined; rerun it with
  the full relevant suite against the final fixed snapshot before closure.

- Independent source corroboration prevents the reproduced negated-owner
  incorrect write in an installed-path test. It is overly narrow: it rejects
  every project status and many valid mixed-fact proposals. This is an open
  production regression, not a completed general semantic validator.
- Installed multi-segment recovery passed 62 focused offline tests, including
  three controlled failures per child, one committed owner, and replay. The
  existing admission contract rejects a ninth source child.
- Optional pinned Spanish Stanza assets were verified, and a simulated route
  parsed a Spanish owner. Installed Hermes admission and persisted proof are
  English-only; a real Spanish route remains unimplemented. The general
  architecture describes a pinned language decision, while the currently
  enrolled recovery profile is expressly English-only. The current Hermes
  callback does not supply language metadata, so widening the old persisted
  route would not be a source-bound language decision.
- The class fallback run completed on the unchanged 50 notes with 2 of 76
  exact relationships. Both matched in English; all 25 Spanish notes were
  skipped. Its report is `/private/tmp/memorii-extraction-eval-after-fixes-20261203/class-fallback.json`.
- The evaluator now reports containment and independently matched citations
  as diagnostics without replacing the exact metrics. The live class path and
  production authority share one semantic decision.
- Wider entities, events, actions, and temporal relationships remain absent
  from the installed profile and evaluator. For example, `member_of` exists
  in a broader catalog, but the enrolled response schema, adapter, identity
  typing, recovery, and corroboration are project-specific. A new bound
  capability and typed source qualification are required. The prior regex graph extractor
  is still called by production and the preserved comparison; removing it
  before its replacement would break both.
- The offline installed-wheel Hermes fallback evaluation completed at 5 of 76
  exact relationships, all English (5 of 38 English; 0 of 38 Spanish). The
  210 reported provider attempts were scripted failures, not live calls. Its
  report is `/private/tmp/memorii-extraction-eval-after-fixes-20261203/fallback.json`.
  No live provider requests have been made in this operation.
