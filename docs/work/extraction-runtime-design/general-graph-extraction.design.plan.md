# General multilingual graph extraction

- Work ID: general-graph-extraction
- Work type: design
- Delivery fidelity: Level 2, real local and Hermes integration
- Status: active
- Coordinator: Codex
- Created: 2026-12-03
- Last updated: 2026-12-03
- Parent WorkPlan: None
- Related WorkPlans: [Recovery fixes](extraction-recovery-fixes.implementation.plan.md), [Parser-backed extraction](parser-backed-extraction.plan.md), [Narrow recovery design](governed-luna-stanza-recovery.design.plan.md)
- Canonical inputs: user-requested full bilingual production extraction; `docs/design/memorii_spec.md`; `docs/design/semantic_ingestion_architecture.md`; `docs/design/prompt_contracts.md`; the frozen 50-note corpus.
- Expected outputs: reviewed design for a general graph capability and a linked implementation operation with installed class and Hermes evaluation.

## Objective and problem

Extract and retain source-grounded entities, relationships, events and time
information in multiple languages, including types and relationships not
known when the software is written. English and Spanish are initial evaluation
languages, not a closed product language list. Do not hardcode the corpus's
entity types or predicate names into the production extractor. Luna is the
configurable primary producer for all supported languages; after three
confirmed failed dispatches, local Stanza produces independently qualified
fallback facts using the selected language pack. Both paths must support
additional languages without adding a language-specific extraction engine.
The product must support multiple facts per source, including mixed sentences
and multiple source segments.
Evaluate production classes and the Hermes entrypoint against the unchanged
50-note graph corpus. The local fallback must not rely on hardcoded
language-specific sentence regexes; adding another language should use a
language capability rather than modifying a shared sentence grammar.

The currently installed project profile is not this capability. Its local
fallback admits only English project owner and deadline, and the current
primary semantic gate also rejects all project statuses. The class evaluation
reported 2/76 directed edges and the installed Hermes evaluation 5/76, with
zero Spanish matches. The broader Stanza candidate run reported 56/76 and the
earlier tuned source-graph frame baseline 73/76; neither proves installed
publication. The latter was tuned on this corpus and is not an unbiased
generalization measure. `labels.jsonl` SHA-256 is
`37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5`.

## Scope and completion contract

Included: language identification or authenticated language selection;
language-pack asset and routing; general typed provider proposals; Stanza
candidate generation; independent grounding, scope and role qualification;
typed fact and action mapping; multi-fact and multi-segment write, recovery and
readback; per-attempt accounting; configurable Luna; class and installed
Hermes evaluators; and correction of the new valid-status rejection.
Preserve user changes, the original labels, and the existing project profile.
Use only offline controlled transport for our fallback and deterministic
tests; the user runs live Luna separately without sharing a key.

Success means the design enumerates every production boundary and evidence
needed for those behaviors, independent review validates it at Level 2, and
the linked implementation proves the complete path rather than a project-only
slice. The existing development-corpus parity target is 37/38 English and
36/38 Spanish directed edges, with exact citation targets of 32/38 and 27/38
respectively. The
50 notes are a development set; fresh examples are needed to assess
generalization. A candidate score alone is not a saved/readable fact score.
Do not lower a target or remove cases to claim completion.

Excluded: paid live calls on the user's behalf, GitHub release workflows,
release signing, unrelated memory systems, and new hardcoded sentence regexes.
Exhaustive hostile-storage matrices and release qualification are Level 3
follow-up; basic scope, permission, retry, persistence, and recovery remain
in scope.

## Requirements ledger

| ID | Requirement and acceptance evidence | Source | Status |
| --- | --- | --- | --- |
| G1 | Source language is selected from authenticated host metadata or a real source-only classifier; English and Spanish installed-path tests exercise both without using oracle labels. Additional language capabilities are registered as data and assets, with no product language allowlist or language-specific extractor changes. Unknown or mixed language is explicitly unresolved when unsupported. | User and architecture | Design in progress |
| G2 | The graph capability discovers and represents source-grounded entity and relationship types beyond a fixed list, without a product code change for each type. The frozen predicate, entity and event-state inventory is test data, not a production allowlist; include unseen categories in generalization tests. | User and 50-note corpus | Design in progress |
| G3 | Luna is configurable and is the first extractor in every supported language. Three actual failed dispatches select the appropriate local Stanza capability when attempts can occur. Credential, policy, abstention and unknown-completion behavior must be explicit and report actual, not invented, calls. | User and recovery design | Design in progress |
| G4 | Qualified candidates preserve quote, endpoints, direction, polarity, attribution, modality, time, action state and evidence; invalid, quoted and hypothetical facts cannot be published as affirmative truth. A supported status is not rejected merely because it is a status. | User and architecture | Design in progress |
| G5 | Every supported relation and action goes through an appropriate typed policy and the normal compiler, atomic writer, scoped read and replay; open labels do not require a fixed closed catalog, and partial valid facts survive independent failures when safe. | User and architecture | Design in progress |
| G6 | Real Stanza-based recovery handles multiple languages without fixed language, project-specific or benchmark-specific categories or production sentence-regex frames; language packs, assets and semantic evidence are explicit and versioned. English and Spanish are the first measured examples, and a third language pack is exercised without changing the engine. | User | Design in progress |
| G7 | Production class and installed Hermes offline evaluations score the complete entity/edge/state/citation graph and separate proposal, validated, committed and readable outputs, provider attempts and unresolved outcomes. | User | Design in progress |
| G8 | Old persisted profile and unrelated data retain their behavior; deployment is explicit, no test-only oracle input reaches production, and interruption/replay does not create duplicate calls or writes. | Architecture | Design in progress |

## Full wiring work

| Work | Required production result | Current state |
| --- | --- | --- |
| Language decision and packs | Select supported languages from the source, route each child through the configured model and language pack, preserve the decision on replay, and add packs without engine changes. | Source-derived generic route and source-bound witness are under integration; focused materialization tests pass, but no installed run has yet passed source normalization. |
| Luna graph proposal | Replace the project-only prompt and adapter with a configurable general structured proposal that preserves arbitrary concept names, roles and source anchors. | Open-label adapter, counted transport and profile selection are implemented; the installed test has not yet reached a dispatch. |
| Stanza fallback | After the required Luna failures, extract source-supported open propositions in each supported language and independently qualify what can be saved, without enumerating types or phrase regexes. | A source-literal candidate and qualifier use real packs, and the profile is wired into factory composition; installed dispatch, saving and general meaning/scope qualification are unproven. |
| Qualification and partial results | Validate each result's role, direction, negation, modality, attribution, time, evidence and type; preserve a valid sibling when another is unresolved. | One incorrect-owner write is blocked, but the gate rejects valid statuses and mixed facts. |
| Identity, revision and write | Admit novel types and predicates as typed data, resolve identity only on evidence, persist independently qualified groups, and retain correction history. | An opt-in generic predicate template, arbitration and writer integration exist, but installed publication, nonliteral label qualification, generic entity type verification and temporal/revision handling remain unproven. |
| Scoped retrieval and replay | Read each saved assertion with its citation under the proper scope after reopen; replay without duplicate calls or writes. | A scoped generic reader and Hermes prefetch integration exist; its unit fixture simulates open selection and actual open assertion readback is unproven. |
| Evaluations | Run the same production classes and installed Hermes flow; score multilingual types, relations, event states, citations, uncertainty and actual saved/readable records. | Scorer partly improved; real multilingual class routing and per-record readback remain absent. |
| Operational behavior | Use one configurable primary model, distinguish real provider attempts, and preserve the current project profile and existing stored data. | Narrow-profile model selection and a segment-normalization defect are fixed; general capability and full failure-state matrix are open. |

## Existing system and proposed boundaries

1. Hermes completed turns enter `integrations/hermes_memory_provider.py` and
   the provider coordinator. Both ordinary and completed-turn paths must carry
   the same source-bound language decision. The installed factory currently
   declares English; bootstrap route/proof contracts and preparation are
   English-only. A new capability must not reinterpret old persisted bytes.
2. `current_bootstrap_v3_authority.py` composes the project-only adapter,
   transport and recovery. A general capability needs its own bound prompt,
   schema, extensible concept and relationship authority, asset and checker identities and an actual factory
   selection. Reuse retry journals and writer fences where their contracts
   permit, with exact replay and producer provenance. A valid Luna result
   must not require the fallback extractor to independently generate an
   identical complete graph. Source grounding, scope and semantic checks still
   qualify each proposed assertion; source analysis used by validation is
   distinct from invoking the fallback producer and must not silently narrow
   Luna to the fallback's available relation types.
3. `ProviderSemanticProposal` already represents mentions, facts, corrections,
   retractions and actions with role bindings. `bootstrap_v3_proposal.py`
   normalizes them and `bootstrap_graph_builtin.py` and the atomic store own
   compilation and publication. The prototype `SourceGraphProposal` is
   candidate-only and must not bypass those owners. Existing fixed predicate
   and endpoint types alone do not satisfy G2. Define how newly discovered
   names, endpoint meanings and relation direction become validated data,
   how concept identity and equivalent aliases are resolved, and how they
   can be admitted and persisted without a code change or allowing raw model
   output to mutate committed truth. This open-ontology boundary is not yet
   specified or proven.
4. Stanza NER and Universal Dependencies supply mentions and syntactic
   evidence, not predicate meaning by themselves. The design must identify a
   source-only semantic detector, how its evidence is independently checked,
   and how English and Spanish models or language resources support it without
   grammar hardcoding. Exact detector choice and capability evidence are not
   yet established; the 56/76 candidate result is feasibility evidence, not
   proof of an independently validated, writable general graph.
5. The current evaluator recognizes project facts and only Person/Project
   entities; event and wider endpoint scoring need to consume the real typed
   action and entity output, retain unscorable outputs in precision, and
   distinguish proposed, accepted, committed and scoped-readable facts.
   The existing E2E report scores normalized proposals and counts claims
   separately, so it does not establish readback for each scored edge.
   Canonical date values cannot reconstruct an expression such as `next
   Friday`; preserve and score the original source-local temporal span.
6. The frozen test set covers 15 predicate labels: owner, assigned-to, occurred-at,
   performed-by, scheduled-for, deadline, operator, reviewer, depends-on,
   member-of, applies-to, counterparty, target, issued-by and issued-on. Its
   eight entity types include events and time expressions. Planned/completed
   state and event roles are separate from a static relation. These labels are
   illustrative evaluation inputs, not a closed product inventory. The default
   action catalog currently registers only actor/declared, so action catalog
   and validator wiring are required, not just a general prompt.

### Open-ontology direction

Use a versioned generic source-assertion arm in semantic memory alongside the
existing closed-catalog facts. Its typed structure carries source-local mention
IDs and verbatim spans, source-grounded type and relationship descriptions,
ordered endpoints or a typed literal, assertion and predicate anchors,
polarity, commitment, attribution, temporal evidence and exact citation.
Event mentions and typed role bindings allow arbitrary events and participants;
their labels are data rather than Python enums or per-label code. Unknown
labels remain discoverable as source-attributed assertions, not discarded or
silently mapped to a generic `other` type.

The candidate versioned contract has these structural fields, independent of
any entity or relationship vocabulary:

```text
existing SourceMention(source span, token/head coordinates, optional model label)
MentionQualification(existing mention reference, open type description,
                     independent supporting evidence spans)
OpenPredicate(open semantic label, source phrase anchor, language)
OpenEndpoint(mention reference | typed literal with original evidence span)
OpenAssertion(subject, predicate, object, polarity, commitment,
              optional attributed speaker, temporal evidence, citation,
              authenticated scope, source and validation provenance)
```

The open type and relation names are data. A source phrase such as `left`
can itself be a predicate without inferring that it means membership; a
normalized name that is not verbatim is retained separately from the source
anchor. Semantic events are source-grounded open mentions and assertions;
they do not become execution actions unless the existing execution policy
independently authorizes that mapping.

`SourceMention` already exists in `semantic_ingestion/contracts.py`; do not
create a duplicate under that name. The qualification and open assertion
shapes above are proposed, not existing contracts. Exact persisted owners and
schema names remain to be selected after tracing the existing graph record and
scoped-reader representations; `CanonicalMemoryRecord.content` is an untyped
projection and is not sufficient as the new persisted schema by itself.

Each source assertion identity uses canonical typed encoding and the existing
digest helper over its authenticated tenant/scope binding, retained source
identity/digest, exact assertion and predicate spans, ordered source-local
endpoint identities, semantic label, polarity, commitment and temporal basis.
The session token, clock, confidence and array position are excluded. The
producer/profile and validation evidence bind provenance; they do not make an
otherwise identical source assertion a new fact on replay. These preimage
fields and all projection offsets must be finalized with the actual writer
contracts before implementation, including Unicode and source-quote checks.

The intended production route is: Hermes completed-turn or ordinary ingress
-> retained admitted source -> per-child language and profile -> Luna or
Stanza proposal -> source/meaning/scope qualification -> typed normalization
-> versioned open assertion group through `bootstrap_graph_builtin` ->
`SemanticIngestionAtomicStore.commit_or_reload_bootstrap_graph_group_v3` ->
typed canonical record -> authorized scoped read and replay. A group contains
an assertion and its necessary mention/event records. Independent groups have
independent outcomes. Corrections append a transition and replacement against a
uniquely resolved prior assertion; ambiguous targets stay unresolved. The
existing scoped identity/alias authority may connect mentions only on evidence,
not matching names alone. Before approval, specify exact extension points and
read-query types and prove a previously unseen relation through this route;
this diagram is not evidence that the route exists today.

An assertion may become active only after source grounding, semantic and scope
qualification, authorization, and ordinary fenced atomic persistence. Generic
assertions accumulate idempotently by exact scoped source assertion identity.
They do not assume a one-value cardinality, overwrite an earlier claim, infer
cross-language equivalence, or merge entity identities merely because labels
match. Such decisions require separately supported evidence. Retractions or
corrections retain history. A separately qualified mapping can bind a generic
assertion to an existing catalog concept; lack of that mapping must not make a
valid general assertion invisible to scoped retrieval.

The semantic label may be inferred, but the supporting assertion, predicate
anchor, endpoints and temporal reference carry separate exact source spans.
`Amir will handle the vendor call` can propose an action and Amir's role
without inventing a vendor name. An inferred label must pass an independent
source-meaning check; presence of words alone does not prove a role or imply
membership after departure.

This is a proposed design change, not an existing product feature. Current
architecture treats an unknown predicate or cardinality as a contract failure,
and existing entity kinds contain closed enums. The change must update the
normative semantic-ingestion design, typed persistence and reader contracts,
composition, and compatibility rules instead of bypassing those boundaries.
It remains unresolved how to obtain sufficiently accurate independent semantic
qualification for open relationship meanings during an offline Stanza
fallback; the Relex experiment demonstrates that name matching is inadequate.

## Alternatives and unresolved feasibility

- Reuse the old regex source graph as the new production fallback: high score
  on tuned examples, but conflicts with the user's explicit direction and
  does not establish generalization; retain it only as a comparison baseline.
- Treat Stanza dependencies as semantic proof: no extra model, but syntax does
  not distinguish, for example, joining a team from leaving it; reject.
- Introduce a source-only semantic detector combined with Stanza and
  extensible, data-driven semantic qualification: aligns with language packs
  and source qualification, but the detector, local assets, open-ended
  predicate meanings, independence and empirical recall must be demonstrated
  before selecting its exact contract. A finite hardcoded list or a manual
  per-relationship code change is not an acceptable solution.
- Let Luna decide all semantics and publish directly: insufficient for a
  fallback after the remote provider fails and would bypass independent
  qualification; reject.
- Use a configured host language: precise when supplied, but the current
  Hermes callback does not supply it. A source-only classifier or a real host
  metadata integration must be proven; benchmark labels are not metadata.
- The existing design specifies pinned fastText language identification. The
  offline image has neither that library nor a language-identification model.
  Stanza contains a language-ID processor but its model is also absent. An
  explicit verified asset and measured route are needed; Stanza's multilingual
  word-embedding file is not a language identifier.
- Relex Multi is already available locally and is a plausible model-based
  semantic candidate, but the prior zero-shot comparison returned 19/76
  directed matches out of 122 type-valid predicted edges and emitted edges in
  six mention-only notes. It cannot serve as independently sufficient write
  authority based on that trial. The local few-shot Qwen trial matched 50/76
  but adds a local generative model and does not establish semantic
  qualification; it is not silently substituted for the requested Stanza
  backup. Both are feasibility comparisons, not installed-path results.

### Language routing and provider configuration

Select a pinned source-only language-ID capability with scored alternatives,
threshold and margin; the current architecture calls for fastText, which must
be installed and measured rather than implicitly assumed available. Optional
authenticated host declarations are checked against, not substituted for,
source evidence. A language-pack registry maps language identifiers to pinned
Stanza and supporting assets as data, with no source-code language allowlist.
Independently route each child segment, preserving original offsets and exact
model/pack identities and decisions across persistence and replay. An
unsupported or ambiguous child is unresolved without suppressing supported
neighbors. Code switching within one child can be unresolved until a tested
subsegment route is available.

One installation configuration selects the Luna model and prompt/profile;
real Hermes and both runners resolve it through the same production
configuration. Admission and replay retain the exact model and capability
identity. A test must configure a different allowed model and prove that the
actual dispatch and report use it. Benchmark language and gold types never
enter product input.

### Recovery and local permission

Remote egress and local source processing are distinct decisions. In the
normal Luna-first production mode, use the requested three-attempt fallback
after three confirmed failures; do not invent attempts when no key or remote
egress is available. Follow the existing source and capability authorization
for missing credentials or denied egress, and report zero network dispatches.
The separately requested direct Stanza-only mode is an evaluation mode; it
does not by itself authorize an automatic production fallback after zero
attempts. Record each actual SDK attempt and do not relabel a valid abstention
as a failure. An indeterminate completion is distinct: do not fabricate an
outcome or repeat an unsafe dispatch, and permit local recovery only when the
writer can fence out a later competing remote result. Exact failure classes,
retry/journal transitions, and treatment of permanent provider failures still
need to be reconciled with the existing design and proven against the
single-writer semantics; no new default is implied by the eval mode.

Each source has stable per-child identity and independent typed success,
unsupported, rejected or unresolved outcomes. A qualified member or
dependency group may commit without an unrelated failed sibling. Entity,
action and relationship members that depend on one another remain atomic.
Retry and restart use retained child identity and committed receipts; replay
must not dispatch again or duplicate a fact. A correction requires an
evidence-qualified link to its predecessor; scoped current and historical
reads distinguish the two without unconditional name-based merging.

## Failure, compatibility, and verification

Unknown language, absent assets, model unavailability, ambiguous scope,
wrong role, unsupported predicate and unresolved time must remain visible,
with no invented positive fact. A valid neighboring fact should not disappear
merely because another is unresolved. Verify negation, quotation,
conditionals, corrections, attribution, multiple clauses, time attachment,
retries, lost response, lease recovery, duplicate delivery, restart, scoped
read and revoke. Preserve old profile readers and data and provide an explicit
profile selection and rollback path.

Run a real installed wheel in an offline Docker image; no provider
credentials. Compare English and Spanish separately; the class runner must
call the same production graph extractor and validator, while Hermes tests the
real entrypoint, publication and scoped reads. Verify 50 original notes,
precision/recall, direction, event state, exact citations, unscored predictions
and attempt counts. Report per-language precision and recall, and require no
false affirmative writes on labeled negation, quotation, conditional or offer
cases and no invalid graph. Preserve strict frozen scores and targets.
Separately score open-vocabulary equivalence using a predeclared, independently
adjudicated one-to-one matching procedure; unsupported predictions remain in
precision and no evaluator mapping enters production. Add independently
authored fresh phrasings and unseen types and relationships. User-run live Luna
evaluates provider quality, not fallback success.

Installed tests include a real third-language Stanza pack, source-derived
routing, mixed-language neighbors, an unsupported pack and low-confidence
cases. For every scored saved assertion or action, join its normalized
proposal to durable identity, source and exact citation, reopen the store and
verify the authorized scoped read. Report candidate, qualified, committed and
readable denominators separately. Test 0/1/2/3 actual calls, missing/invalid
credentials, egress denial, 429/5xx, timeout, abstention and replay while
distinguishing real SDK calls, scripted failures and journal permits.

## Identity and authority ledgers

Existing owners: `ProviderSemanticProposal`, source route/proof, installed
capability registry, graph compiler, writer and scoped reader. New public or
persisted identities have not yet been selected. Choose behavioral names and
genuine protocol versions, maintain old identities, and include field-aware
identity checks when concrete new schemas are selected. The authority chain is
source admission -> source-bound language and profile -> provider/local
candidate -> source qualification -> typed normalization and catalog -> graph
compiler -> atomic writer -> authorized read/replay. Profile prompt, schema,
model/asset and checker digests and their consumers must be enumerated before
implementation closure.

## Progress, evidence and reviews

- 2026-12-03: Opened design to correct the narrow project-only implementation.
  Parallel read-only mapping covers production, language and evaluation owners.
- 2026-12-03: Mapped both Hermes paths, versioned English route/proof,
  project-only provider and fallback, general typed proposals and normal
  compiler/writer. Confirmed actual language-ID and general semantic
  qualification are absent. Existing local model comparison and offline
  Docker inventory establish the evidence above without provider calls.
- 2026-12-03: User clarified that Luna is primary and Stanza the fallback in
  multiple languages, not just English and Spanish. Additional languages
  must be enabled by language capabilities and assets without an extraction
  code change; the two labeled languages are the initial measured set.
- 2026-12-03: User clarified that entity and relationship categories must not
  be hardcoded. The 50-note categories are examples and measurement only;
  open-ended discovery, typed extensibility and normal write qualification
  are now explicit requirements. The current fixed catalogs do not by
  themselves solve this requirement.
- 2026-12-03: Ran the already-downloaded Relex model on six source-only
  positive and negative probes in a network-disabled Docker container. It
  proposed `member_of` for both joining and leaving the same team, in both
  English and Spanish, and identified no type-valid owner for either the
  affirmative or negated owner sample. This narrow probe does not measure
  general accuracy; it proves that this model's relationship label alone
  cannot authorize an active membership fact. Reproduction script:
  [relex_open_semantics.py](reproduction/relex_open_semantics.py), run with
  image `memorii-relex-eval:2026-12-03`, the user's existing model comparison
  input directory mounted read-only at `/eval-input`, this script mounted
  read-only, and `--network none`.
- 2026-12-03: Downloaded public Stanza language-ID and French `default_fast`
  assets into `/private/tmp/memorii-multilingual-assets` through Docker, then
  ran [stanza_language_probe.py](reproduction/stanza_language_probe.py) with
  `--network none`. Three individual English, Spanish and French sentences
  were labeled `en`, `es`, `fr`, and real French NER and dependency analysis
  ran. The mixed French/English two-sentence input was labeled only `en`,
  demonstrating the need for segment-level decisions. The language-ID model
  SHA-256 is `085cfa83b81f753abfbfd2d0fc587b6b8caa8cd6b75e9c70223237ee31d6e4ed`.
  This four-input probe does not establish routing confidence, calibration,
  production activation or extraction accuracy. Stanza is an alternative to
  the currently specified fastText router; it requires an explicit design
  change and a way to supply the architecture's score and margin evidence.
- A separate [route experiment](reproduction/stanza_language_route_experiment.py)
  exercises the existing `SegmentLanguageRoute` with arbitrary supplied pack
  tags, per-segment source binding, confidence and margin thresholds, and
  typed uncertain/conflict/missing-resource decisions. Its real Stanza
  EN/ES/FR outputs are diagnostic: model scores are uncalibrated, resource
  bindings are synthetic, code-switch absence is assumed, and no Hermes
  admission or replay uses the experiment. Twenty focused route tests passed.
  It is not production routing.
- An additional offline [Qwen verification probe](reproduction/qwen_relation_probe.py)
  produced 5 of 9 expected judgments on fresh English/Spanish minimal pairs.
  It marked a report as established fact and returned unsupported
  contradictions for departure-versus-joining and reversed roles. The
  [observed results](reproduction/qwen_relation_probe_results.jsonl) are a
  small diagnostic rather than a quality estimate. They do not justify
  inserting a local generative model as an automatic Stanza verifier.
- The same nine cases run through the already-downloaded local
  [GLiNER semantic probe](reproduction/gliner_semantic_probe.py) matched 4/9;
  it marked reported, conditional and reversed-role claims as supported.
  [Results](reproduction/gliner_semantic_probe_results.jsonl). The model was
  run in network-disabled Docker and emitted a transformer checkpoint-type
  warning; this is a feasibility probe, not a calibrated model comparison.
  It does not establish an independent semantic validator either.
- Existing fallback results and the status false-negative regression are
  recorded in the linked recovery workplan. No live call is running.
- Independent Level-2 specification, correctness and test review identified
  missing open-schema semantics, generic persistence and retrieval, local
  semantic qualification, true multilingual routing, partial outcomes,
  model configuration, local versus remote permission, and evaluation
  precision/readback. These findings are confirmed from the listed code paths;
  the draft records the intended behavior, not a claim that concrete contracts
  and tests have been implemented.
- Confirmed review findings:

  | Concern | Product priority | Disposition | State |
  | --- | --- | --- | --- |
  | General local semantic qualification for ordinary relationship facts | P1 | changes_required | Open: available models and syntax have not proven this. |
  | Open typed assertion through writer, scoped reader and replay | P1 | changes_required | Open: proposed contracts and owners require implementation and proof. |
  | Real source-bound language routing for normal Hermes calls | P1 | changes_required | Open: third-language experiment is not activated. |
  | Per-child outcomes and dependent member recovery | P2 | changes_required | Partial: anchor ownership is covered; one failed child can still suppress siblings. |
  | Configurable model, local/remote permissions, retry and recovery | P2 | changes_required | Partial: the narrow profile and runners now support a selected model; general profile and complete state machine remain open. |
  | Open-label scoring, precision, scope and persisted readback | P2 | changes_required | Partial: scorer improvements are tested; per-record scoped readback and semantic-equivalence evaluation are not implemented. |

  These priorities reflect the broken requested default workflow and
  important failure scenarios, not the existence of documents or reviewers.
- An evaluator change accepts open-ended test labels while verifying their
  exact source spans; preserves additional entity types and unknown predicate
  outputs; and separates negative, hypothetical, quoted and attributed facts
  from affirmative labels. It adds event-state metrics without treating an
  untyped temporal qualifier as a scheduled or occurred relation. Corrections
  and retractions that lack matching operation labels are reported separately
  as unscored operations. Canonical literal strings have no retained binding
  to a source span in the current typed contract, so even a unique substring
  is reported as unscored rather than credited as exact provenance. These are
  evaluation changes, not production extraction.
- The current narrow project profile now accepts a configured provider model
  with the previous default, binds it to profile and egress identities, and
  exposes it through the local authorization command and both evaluation
  runners. A controlled installed-Hermes test and both evaluators exercised
  an alternate model without a live provider. On the current candidate, 41
  focused tests passed against a freshly installed wheel and real Stanza
  assets in network-disabled Docker. After the segment and evaluation changes,
  a combined installed-wheel Docker suite passed 92 tests, including the
  route experiment. Targeted Pyright on the four affected production modules
  reported zero errors. This does not add open or multilingual production
  graph extraction.
- A later combined offline Docker run explicitly imported the installed wheel
  and passed 148 focused tests across the then-current open Luna/Stanza candidates,
  generic predicate policy, scoring, language experiment, and existing
  recovery. Four existing installed Hermes recovery tests also passed (seven
  unrelated cases deselected). These verify the current slices and old path;
  they do not establish an installed open-graph path. Targeted Pyright over
  nine affected production modules passed with zero errors using the existing
  Docker HTTP-client package as a temporary type-check dependency; the host
  environment lacks that optional package. No whole-repository type check is
  claimed. Subsequent producer and policy edits require a fresh combined run.
- Independent candidate review identified four remaining product gaps: Stanza
  currently applies negation at sentence rather than predicate scope and
  handles only one subject/object root; the Luna adapter loses valid siblings
  when any relation has invalid evidence; and the open response does not yet
  represent native action states, typed literals, corrections or retractions.
  The first two are candidate-only today, not evidence of committed facts.
  Remediation must not replace them with a list of language-specific phrase
  rules or silently discard invalid members.
- An independent integration audit found that `proposed_type` is currently
  dropped when a general entity is planned for durable storage. Retain an
  arbitrary proposed type as explicitly unverified evidence with its source;
  only independently qualified evidence may establish a type as fact. Prove
  this through scoped readback rather than counting candidate fields.
- A focused production normalization correction applies source-segment anchor
  ownership consistently to facts, actions, corrections, retractions and
  identity operations, preserving valid neighboring facts. Fifteen focused
  ownership tests and 45 related retry/routing tests passed. The recoverable
  producer currently applies a stricter quote-containment check before this
  normalization step, so the test does not establish full general Hermes
  support for overlapping contexts.
- On the updated candidate the complete 50-note offline fallback evaluations
  finished: the class-level report has 1/76 exact directed proposal matches;
  the installed Hermes report has 4/76 and five aggregate committed claims.
  A deadline value in each run is counted as unscored because its exact
  literal span is not retained. The earlier 2/76 and 5/76 scores had credited
  that substring without proof. Spanish is 0/38. The runner still does not
  join each match to scoped readback, so these are proposal scores, not proof
  that four specific matches were saved and retrievable. All 210 Hermes SDK
  attempts were scripted failures, not live calls. Reports are
  `/private/tmp/memorii-open-extraction-review-20261203/class-fallback.json`
  and `/private/tmp/memorii-open-extraction-review-20261203/fallback.json`.
- A separate direct-class `open-candidate` run used source-derived fastText
  language selection and the packaged generic Stanza extractor. It produced
  33 unverified relationship candidates, with zero strict gold relationship
  or typed-entity matches on the frozen examples. Source-worded relation labels
  differ from canonical gold labels, and at least one name span is incomplete;
  this does not mean every candidate is semantically wrong, but it is not
  parity. It made no provider calls and wrote no memory. Results:
  `/private/tmp/memorii-open-candidate-eval/class-open-candidate.json`.
  A second run corrected the per-note no-candidate/uncertain/unsupported
  outcome labels without changing extraction; its results are
  `/private/tmp/memorii-open-candidate-eval-2/class-open-candidate.json`.
  The latest repeat with configured packs is
  `/private/tmp/memorii-open-candidate-eval-3/class-open-candidate.json`;
  it likewise produced 33 unverified relationships and zero strict type or
  relationship matches. Thresholds were set before these runs and remain
  uncalibrated.
- The design's multilingual NLI model, `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli`
  at revision `8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c` (weight SHA-256
  `65af59b1ff4450b09ecbf13ca35c840dbf038b26ff8e10e5ea89ca724828ed1e`),
  matched 5/9 outcomes on the same small bilingual diagnostic as the Qwen
  probe, and incorrectly scored a reported owner as established (0.941
  entailment). Six further probes included valid nonliteral and owner
  paraphrases but also incorrectly supported a picture-as-owner example.
  These are small diagnostic probes, not calibration; they do not justify
  using model entailment alone to approve semantic facts. Inputs and results:
  `/private/tmp/memorii-open-nli-probe/results.jsonl` and
  `/private/tmp/memorii-open-nli-probe/extra-results.jsonl`.
- A separate fixed, non-predicate-specific property-template probe supplied
  the 76 gold relations and their swapped endpoints solely as experimental
  candidates to the same model. It accepted 35/38 correct English hypotheses
  but also 33/38 reversed ones; Spanish accepted 36/38 correct and 37/38
  reversed. Some generic English template strings are awkward for relation
  labels, and swapped edges are not necessarily contradictions, but the
  experiment does not support using this NLI/template combination as a
  direction qualifier. No thresholds or templates were tuned on these data.
  Results: `/private/tmp/memorii-open-nli-probe/gold-property-results.jsonl`.
- A wheel-only Hermes checkpoint (pytest configuration disabled and import
  origin checked) reached the selected open profile but made zero provider
  dispatches. Its V2 language-route set is being decoded by the V1 source
  normalization execution manifest, which rejects the digest. Version-aware
  normalization and its retained/replay contracts are under repair. Earlier
  wheel builds whose pytest configuration added the source tree to the import
  path do not independently establish wheel-only execution.
- The source-literal qualifier currently requires the semantic relationship
  label to equal its source anchor. Thus a valid Luna label such as `vendor
  interaction owner` cannot pass for `Amir will handle the vendor call`.
  Open strings in a candidate schema alone do not meet the user's requirement;
  a grounded interpretation must survive qualification and scoped readback.
  The existing source-literal syntax check does not independently establish
  such paraphrases, and the experimental semantic-model probes above do not
  justify claiming otherwise.
- Tracing the route beyond normalization found the existing terminal and replay
  schemas also embed the original route-set type. The existing generic
  `SegmentLanguageRoute` already represents arbitrary selected languages,
  detector candidates and lane bindings. The current candidate is being
  revised to use that route from preparation onward, with `declared_language`
  unset and separate source-bound detector evidence for child coordinates and
  bytes. The mapping, complete terminal path, and replay have not yet been
  proven; converting only at the terminal would break digest joins.
- The revised generic-route path passed nine focused tests with one optional
  real-asset test skipped, covering controlled preparation, atomic publication,
  source reopen, materialization and a scripted three-failure controller.
  Those tests use synthetic provider and some fake analyzer data. A genuine
  installed-wheel checkpoint with real local language assets then passed
  preparation and normalization but failed on graph recovery: the
  prepared-source lease reload used a V1-only decoder for the separately
  encoded V2 witness. A direct regression and decoder correction are in
  progress; provider attempt count is being recovered. No generic claim or
  scoped read was established. Separately, a legacy Hermes JSONL replay test
  failed on the actively edited working tree and passed on an isolated
  unchanged-HEAD snapshot. An instrumented stable snapshot of the current
  tree also passed; concurrent edits may have caused the failure, but its
  cause is not established. Repeat the test against the final fixed snapshot.
  The source lease decoder
  correction now passes the focused EN/ES/FR regression; the installed-wheel
  checkpoint then recorded exactly three scripted provider failures and ran
  real local analyzers, but graph construction rejected the V2 prepared
  source in a V1 terminal-authority contract. A revised proof-bound V1 view
  and full proof-preserving codec passed focused checks. A subsequent wheel
  run again reached three scripted failures and retained one fallback fact,
  but graph processing returned `graph_transaction_authority_unavailable`.
  That was traced to the selected open capability lacking its active profile
  record and repaired with two focused enrollment tests. The next wheel-only
  run made three scripted failures, committed a literal-source relationship,
  and read it from scoped storage after reopening. It then failed a test's
  trailing-period citation expectation; the returned quote was an exact
  source substring. The corrected offline fallback test passed on installed
  wheel `367110266923e8e03f198eb6c25cda22e1307383a7b2498884b339cecf5f7ddd`,
  including exact source offsets, scoped reopen and Hermes prefetch. Separate
  primary and nonliteral-label cases were subsequently checked separately.
  Code has changed since it was built, so this is not final-candidate evidence.
  No live provider call or full-benchmark parity is claimed.
- The controlled primary case on that wheel passed: an arbitrary source-worded
  relation committed and was read after reopen, with arbitrary entity type
  proposals retained as explicitly unverified. The descriptive-label case
  instead made three attempts because the literal-only qualifier rejected the
  proposed label. Code tracing shows that classification currently drops the
  original unqualified primary proposal before fallback. A later
  frozen-snapshot test confirmed three rejected `restored_equipment`
  attempts followed by a committed, readable source-literal `repaired` fact;
  the primary proposal was not retained. This establishes current behavior,
  not success on the requested descriptive-label capability.
- The public V2 selection API has been exercised through an installed-wheel
  Hermes test. The normal `class`/`e2e` live and fallback shell commands now
  select the open profile; explicit `project-*` aliases select the older
  project-only profile. A default controlled positive fallback smoke passed
  at class level and through Hermes with scoped readback; both used verified
  local assets and no key. An open Stanza
  candidate-only mode does not substitute for production class and
  read-after-write evaluation.
- Production `class` and `e2e` runners now offer the selected open profile.
  One controlled positive example passed in each, while the first frozen
  owner example missed because fallback does not cover its copular structure.
  An offline 50-note class fallback baseline completed after correcting its
  configuration and per-case error reporting: English had 2 proposals and
  0/38 exact directed matches; Spanish had 0 proposals and 0/38 matches.
  Entity matches were 1/80 English and 0/80 Spanish; seven notes reported
  analyzer exceptions. Literal source labels may differ from the gold labels,
  but the quality target remains unmet. Report:
  `/private/tmp/memorii-open-50-class-retry/class-open-fallback.json`.
  A later post-fix class run with verified assets and source-derived request
  IDs again matched 0/38 directed edges per language and 0/20 event states;
  it emitted two English edges and none in Spanish. Report:
  `/private/tmp/memorii-open-class-postfix/class-open-fallback.json`.
  Two installed E2E runs exited 137 after two and six notes; the precise
  causes were not established. A per-note-process runner then completed all
  50 on the same frozen production snapshot with incremental results:
  English 2 committed/scoped-readable claims and 0/38 exact directed matches,
  Spanish 0 claims and 0/38 matches; 15 notes recorded runtime failures.
  It recorded 177 scripted attempts and made no live provider calls. Report:
  `/private/tmp/memorii-open-50-e2e-isolated/open-fallback.json`. This frozen
  snapshot precedes the later parser-unavailable and startup fixes and used a
  controlled placeholder spaCy wheel provenance; it is not a final revision
  or production provenance certification.
- A real Stanza tokenizer split `Daniel Wu` across two sentences while spaCy
  did not. Forcing a single Stanza sentence repairs that example but merges
  genuine separate sentences, and the existing source splitter mishandles
  abbreviations and non-Latin sentence punctuation. A later change turns
  this mismatch into an explicit unavailable result instead of throwing;
  six focused lane tests passed. It does not recover the relationship, and
  the current source-level evidence seal can withhold valid sibling segments.
- English and Spanish spaCy sentence models handled the tested abbreviation
  and multi-sentence examples, but a tested French model split ordinary French
  sentences incorrectly. ICU and Stanza also split some abbreviations wrongly.
  Model-backed parent/child segmentation and language detection need a
  profile-bound, replayable design and per-pack evaluation; none of these
  probes establishes language-general boundaries.
- The V2 detector matches its output label to the configured pack tag
  exactly: a detector returning `en` does not select a pack configured only
  as `en-US`. An explicit detector-label-to-pack mapping needs a versioned
  selection/proof so replay cannot silently choose a different dialect. A
  compatible V2 deployment can register a pack under the detected base tag
  only if that pack actually supports it; no dialect is inferred.
- A parser-unavailable result was initially classified as a failed Luna
  response, causing needless retries. New versioned recovery outcomes
  distinguish unavailable local evidence from an actually rejected provider
  response; focused tests passed, including one-dispatch replay and legacy
  schema preservation. The first installed check recorded one dispatch and
  the correct retained V2 outcome but stopped before terminal completion when
  source-wide analysis was unavailable. For a genuine multi-tree parser
  result, a later change retains one real tree as explicitly partial with no
  qualifying clauses; 43 focused tests passed, one optional test skipped.
  The installed single-child and mixed-sibling checks subsequently passed on
  frozen wheels: unavailable evidence caused one attempt and no false claim,
  an independent valid sibling committed, and reopen made no extra calls.
  Missing assets or a parser returning no tree are not solved by this change.
- A source in a language without an enrolled pack is reported as unsupported
  without a provider call. An installed test proved the factory can reopen,
  retain that nonretryable pending source, and handle an unrelated supported
  message. A later guard also prevents V2 retained sources being treated as
  ordinary legacy sources if the profile is deselected; that guard has focused
  tests but was added after the installed snapshot.
- The lint-fixed focused candidate passed 183 tests with eight skips after
  deselecting seven graph-root cases. Each of the seven failure points was
  reproduced against unchanged HEAD; the original combined candidate run had
  183 passes, eight skips, and those seven failures. Changed-code Ruff has no
  newly introduced findings relative to HEAD; pre-existing findings remain.
- The full 50-note baseline and all task-owned test/model containers have
  exited. The current production, evaluation, and acceptance files match the
  lint-fixed focused snapshot. The semantic qualification and multilingual
  segmentation requirements remain incomplete; this is not an implementation
  completion or a release-readiness claim.

## Blockers and limits

The source-only meaning detector and its independence and language coverage
are currently unproven. No claim of implementation readiness or production
quality is made until the material feasibility choices and entrypoint
bindings are concrete. This is an engineering task, not a request for the
user to supply an authority or approve narrower scope.

## Next action

Implement and evaluate source-grounded open-predicate normalization while
investigating a model-backed multilingual segmenter and genuine semantic
event/time readback, then validate each slice through its production path.

## Current continuation

- The previous literal-only requirement rejects a predicate that is the same
  verb's independently identified base form. A bounded candidate change will
  require both retained analyzer lanes to agree on the predicate-head lemma,
  while preserving source anchors, subject/object roles and scope. It does not
  settle paraphrases, inverted semantic relations or event states.
- A separately pinned multilingual sentence model is under feasibility
  evaluation. A model-backed policy must retain historical preparation
  identities and bind the actual sentence model, offsets and language route;
  the old V1 preparation algorithm cannot silently be reinterpreted.
- Generic semantic event/time relationships are being checked through scoped
  readback with original endpoint offsets. Such source observations remain
  distinct from execution actions and do not authorize execution state.
- The open fact qualifier now accepts a nonliteral predicate only when both
  independently selected source-bound analyzers agree that it is the predicate
  head's lemma; all source anchor, direction and scope checks remain. An
  additional check binds the head token's own span to the source anchor.
  Controlled installed-wheel tests passed after the latter change in English
  (`repaired` to `repair`) and Spanish (`reparó` to `reparar`), with real
  source-selected analyzers and scoped readback after reopen. This does not
  validate paraphrases, inverted predicates or event states.
- The generic scoped reader now returns verified source offsets for both
  endpoints and the evaluator consumes them without guessing repeated names.
  Offline installed-wheel tests passed on common wheel
  `db799da17ceba991ec80c5cc2860782f66725d5fe908151307f1cba5a792fc88`
  for a source-literal event-to-time relation: one controlled Luna response,
  and independently three controlled provider failures followed by Stanza,
  each committed and scoped-read exact offsets after reopen. Wrong-user read
  was denied and no execution action was created. Entity types are unverified;
  the test used a data-configured dependency-role mapping, so it does not
  establish default-pack coverage, true temporal qualifier or event-state
  support.
- A new bounded, offline mDeBERTa diagnostic tests same-role verb paraphrases,
  mismatched verbs, reported/negated claims, and unnamed vendor interactions.
  It uses source-only inputs and independent examples; the model is not a
  production acceptance authority and the frozen 50 notes remain untouched.
  The first 28-case run illustrates the limitation: it treated the Spanish
  source `Mira inspeccionó el telescopio` as entailing `Mira reparó el
  telescopio` with 0.996582 probability, despite the source only stating an
  inspection. It also scored a reversed vendor-call role as entailed at
  0.926270, and a reported Spanish ownership at 0.982422. The script is
  `reproduction/nli_source_roles_probe.py` and the complete result is
  `/private/tmp/memorii-open-nli-probe/source-roles-results.jsonl`. These are
  diagnostic observations, not a calibrated accuracy estimate.
- A source-only experiment with the public Spanish-tuned [SpaXLM-R semantic
  role model](https://huggingface.co/mbruton/spa_XLM-R), revision
  `ff17fbe8678687a1f80f8f89bbd13acf3fb6830c`, identified agents and patients
  on some direct Spanish examples but did not itself detect reported or
  negated scope, missed portions of passive and membership arguments, and
  misassigned a departure example. It is not evidence of adequate general
  multilingual quality or a complete meaning qualifier. Sixteen probe
  outputs: `/private/tmp/memorii-open-srl-probe/results.jsonl`.
