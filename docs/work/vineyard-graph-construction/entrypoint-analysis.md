# Vineyard graph construction architecture preflight

## Scope and baseline

Read-only analysis at `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`. Compare
`/private/tmp/memorii-vineyard-replay/live-booking-revision.json` and
`stanza-vineyard-affiliation-reviewed.json` at the same opening cut. This is
Level 1 direct-class evidence. The deployed storage, execution graph, solver
graph, backend migrations and other authored worlds are outside the experiment.

## Canonical owner map

| Boundary | Current implementation and inputs | Design implication |
| --- | --- | --- |
| Delivered source | `evals/source_extraction/belief_worlds/vineyard.py`, `_deliver` and `load_vineyard`. Maps host actor/source class, preserves original forwarding occurrence, text digest, source version, scope, clock and zone in `SourceMessage`. | The private authored notes contain `reply_to`, but `_deliver` and `SourceMessage` do not expose it to the extractor. Pronouns and continuation across messages cannot use it now. Consult a separately authorized prior-source interface or explicit attested context if a proposed design needs it. Never expose full author bundles, future notes or scorer IDs. The actor IDs are scoped host subject IDs, not evidence that their suffixes are official issued badges. |
| Actual composition | `evals/source_extraction/run_belief_world_evals.py`, `_vineyard_report` -> `_Execution._session` -> `belief_worlds/producer.py:make_session`. Instantiates real `BeliefAwareEntityExtractor` with trial proof forms, source/eligibility rules, independent public Rosa affiliation input, Luna transport and enrolled Stanza. `_Execution.run` forks only the same actually learned prefix. | Extend this normal direct-class entrypoint for trials. The in-memory evaluator reader/updater are genuine only at the eval boundary. This checkout shows no non-eval construction of that exact prototype class. Do not claim a deployed graph projection, or put policy or oracle data in the runner. |
| Provider and source binding | `belief_entity_extractor.py:BeliefAwareEntityExtractor.extract_source` validates source processing and envelope digest, then delegates to `StanzaOnlyRuntime` and `StanzaOnlyLunaTransport`. Exact source-bound egress permit must be current at dispatch. Source diagnostics distinguish provider, transport and rejected bound members. Local Stanza analysis can occur on a successful Luna path without executing fallback. | More nominations improve candidate coverage only. Technical unknown provider completion and true abstention do not trigger the existing fallback contract. Preserve attempts and diagnostics. Undelivered replies and discarded relation bindings cannot be graded from trace absence. |
| Qualification | `belief_entity_qualification.py:_Qualification.fact/action` evaluates declared utterance forms. `belief_entity_extractor.py:_with_independent_source_facts` additionally derives attested records, conversation forms, versioned slot proofs and local conversation proofs independent of hints. | The chosen rule/profile and source class are necessary for typed effect. Open candidates with exact spans do not supply semantic qualification. Existing date, versioned datetime, counted integer and label values do not cover general scoped/ranged numbers, times, modality or attribution semantics. A syntactically correct provider role is not authority. |
| Reader and resolver | `belief_entity_reader.py:resolve_source` calls `EntityBeliefReader.open_snapshot(scope, as_of=message.observed_at)`, then scoped identity and proposition lookups. `_entity` binds governed identifier or alias, otherwise stays unresolved. It chooses a stable prospective referent for a complete empty lookup and properly distinguished key. `_resolve_relationship` only obtains comparable anchors for qualified source meaning. | This is a current keyed, auditable interface, not arbitrary text history or model graph access. New source context, if necessary, must be separately scoped, at the same knowledge cut, bounded, and explicitly rechecked under the consumer's view. |
| Assessment | `belief_entity_assessment.py:_assess_relationship` checks source/authority, endpoint qualification, applicability and complete reads. Produces add, attach, correct, or review outcome with separate origin-aware belief evidence. | Lack of a model candidate can explain a coverage miss, while unsupported form, absent authority, unresolved endpoint, outdated snapshot, failed comparison and missing effect are different reasons. Missing evidence is never a denial. |
| Projection | `evals/source_extraction/belief_worlds/replay.py:replay` calls extractor source, resolve and assess stages and obtains `ReadAudit`, then invokes `_Consumer(..., qualification, policy, clock, extractor.source_proof_is_current).consume()`. It checks exact envelope/retry identity, current snapshot, supplied source proof, authority, prospective identity and comparison targets. `_Reader` filters by both delivery cursor and observed-at, and checks scope before returning replies. Entity creation happens inside a bound effect. | Candidate/entity coverage needs independent instrumentation. A bare name or bound mention will not materialize an identity by itself today. A source-attested identity effect can be added carefully, or keep occurrence observations separate until link/create qualifies. Keep independent effect groups atomic. Unknown/stale/replayed scope and corrections fail closed. |
| Scoring | `belief_worlds/vineyard.py:compare_vineyard` matches only the named release-card edge family, and records B-22 transitions independently. The opening fact diagnostic only has closed exact comparisons for equipment description and two staffing counts. Sampled unknowns and beliefs are currently flagged for adjudication. The no-op branch compare alone is only unchanged graph, which is weaker than the explicit evidence preservation/evidence sufficiency contract. | Publish scoreability, absence, candidate stage and effects independently. A version pointer proved in a transition report is not a missing structural effect because the legacy relation counter lacks its mapping. A deliberate unknown needs a negative check and defensible known-state floor so a blank graph cannot earn a clean bill. |

Supporting designs: `docs/design/conversation_graph_qualification.md`
(requirements CQ-01–CQ-05, authority, closed forms and separate temporal effects),
`docs/design/entity_extraction_pipeline.md` (single-message source contract,
scope, dispositions and separate updater),
`docs/design/belief_extractor_world_evals.md` (oracle isolation,
in-memory replay and branch criteria), and `docs/design/memorii_spec.md`
(raw, semantic, execution and solver domains).

## Discriminating evidence from saved data

1. On both original B-22 and the revised B-22 deliveries, the fresh live
   provider was indeterminate. Independently qualified B-22 effects still
   arrived, and the final graph matches Stanza. Native Stanza nominated
   E-42 and B-23 in the original delivery but admitted neither. The missing
   B-23 graph effect therefore cannot be fixed by asking Luna for more
   suggestions alone. A separate B-23 booking/calendar proof must bind its
   explicit customer, asset and clock to its own occurrence and the authorized
   date context. It does not receive an invented revision or an E-42 clearance.
   If the date header is interpretable only for B-22 in a contrast, retain
   the partial time and leave the exact instant unresolved.
2. For the two Linh messages both arms surfaced mentions still unable to
   become canonical role/badge claims. The fixture already attests two
   different actors. Source assertions, exact aliases, subject issuer
   namespace and independently verified enrolled badge binding are distinct.
   Require the authorized identity evidence at the observation cut. Keep
   an exact source-attributed self-identification when that evidence is
   absent, separate by original occurrence. Do not fill a roster from gold.
3. Live proposed relations from Mo's initial patch, Rosa's forwarded note,
   Hadi's later inspection, and Ellis's explicit outstanding checks. None of
   those deliveries admitted these effects. Local qualification lacks the
   observed/attributed and bounded negative forms in this profile. Mo's
   speculation is not fact. Hadi's dry finding at 11:30 is neither a proof
   that the earlier patch never existed nor a denial of an intermittent
   leak. Persist an attributed observation if that typed evidence is proved.
   A forwarded copy adds no independent origin.
4. E-40 has an actual qualified `unloaded_at` observation and B-22 has
   a confirmed transition plus a historic pointer. E-40 scoring correctly
   withholds full completed-delivery credit unless exact completion authority,
   actors and effective time are met. Its partial evidence and B-22 relations
   should be visible in a typed two-plane score. Signed E-41 clearance
   effects still require the verified match and signature, not a booking,
   conditional stage offer, signed-artifact transport label or no-op output.
5. Proposal count changed sharply (live 198 bound source entities and
   64 unverified opening relationships including action forms, Stanza 117
   bound source entities and six unverified relationships), while committed
   graphs are exactly equal. This validates diagnosing source/identity/value
   gaps and evaluator blind spots before buying another provider attempt.
   It does not measure how would-be new clauses or providers will perform.

## Three genuinely different designs

| Design | Structural choice and family coverage | Pros | Cons and falsifier |
| --- | --- | --- | --- |
| Extend proof-first canonical projection | Keep one visible authoritative graph. Add invariant-based proof families for identity statements, scoped quantities/preferences and operations, appointment versus revision, original and quoted observations, scoped statuses and conditions. Each family can nominate independently of Luna/Stanza where a closed local proof is available. Source- or read-dependent facts wait for authorized scoped inputs. Exact alias assertions bind known host identity or stay unresolved. Verification score reports each failure, unknown and forbidden effect. | Smallest change to normal composition. Keeps one reference projection and existing transaction guard. Clean input for decision consumers. Zero new provider calls by default. | Precision remains strict while new proof forms expand. Unqualified but useful reported context is discarded from the graph or visible only via diagnostics. Cost grows with semantic families/languages, and overfit is a risk. Discriminate by proving two locales and an unseen same-shape operational family with paraphrases and matched adverse scope/revision cases. |
| Evidence-first observation projection plus governed authoritative projection | Treat each deliverable independently. Store separately authorized, exact source-observation objects and typed reported statuses with origin, actors, observation and effective precision, eligibility and link state. Unknown semantics remain a quote/mention with no typed factual label or raw private truth. Qualification can promote independently proved effects through existing resolver/assessor/updater. An explicit, scoped observation reader can surface partial attributable facts and evidence trails. Preserve append-only observation dedupe, filter known-at and cutoff, and never let candidate or observation fields feed belief support, execution or authorization without normal proof. For review of linked evidence use immutable source refs/data at that cut, never full world context. Score observation and authoritative recall independently. | Best matches incident behavior when the system should remember what was said even when cause, entities or authority are unsettled. Supports graceful uncertainty and independent observation reconstruction. Can advance recall without damaging clearance or decision gates. Reuses typed proof families for governed facts. | Adds another state/read surface and requires honest consumer separation and explicit retention/access. Exact provenance and guarded promotion are more substantial than a bigger grammar. Could appear improved on attribution count while authority remains unhelpful. Guard by requiring every incident-critical authoritative outcome in separate scorer and forbidding projection-to-authorization shortcuts. |
| Context-bounded multi-pass hypothesis assembly | First pass extracts source-local quote/role mentions. A second bounded reconciliation pass sees only policy-checked prior snippets/proposals/known entities at the exact cut, proposes multi-message roles, identities, chronology and hypotheses. Each read is auditable. All candidate joins are checked against authorized roster/calendar/origin, exact supporting text and deterministic typed semantics through normal proofs. Same final projection and scoring unless a separate observation projection is explicitly chosen. Keep context growth, provider dispatch, egress, fallback outcomes and source removal contrasts measurable. | Better chance of resolving natural phrasing and linked snippets while avoiding single-delivery pack expansion for nomination. A zero-network deterministic counterpart or controlled second pass can isolate coverage gain. | Highest latency, cost and context permission risk. Existing egress covers one exact source. Additional remote context requires separate host authorization for every source. Disagreement or consensus gives no authority. Cannot itself repair version, belief, consumer and scorer gaps. First falsifier is whether saved source/controlled candidate replay yields better qualified coverage at the same unauthorized/false-admission threshold. |

## Recommended Level 1 direction and evidence

Choose evidence-first where actors' reports and unknowns are incident
requirements, while reusing proof-first qualification for independent
authoritative effects. Option C remains a separable nomination experiment only
after exact stage diagnostics show miss rates, since present data show the same
opening projection across a large nomination difference. Do not require an
additional provider or model name for this design.

Slice the experiment around three unchanged incident anchors:

- B-23 independent positive and B-22 correction/historical retention. Remove
  or vary the earlier authorized B-23/date evidence with a byte-identical
  later delivery. Expect partial or withheld on missing, stale or mismatched
  evidence, with unchanged unrelated prior. Verify fake nomination is not
  enough and deterministic independent proof can handle provider outage.
- Both Linh observations and governed identity when independently supported.
  Match authentic scoped identity binding versus no roster evidence, identical
  display/suffix across scope or issuer, late grants, out-of-cut visible alias,
  quoted versus actor-authenticated original. Missing proof must leave
  separate attributable occurrences, never silently counted as fully
  resolved identities. If host authority to validate badges is absent, surface
  a data dependency rather than manufacturing a success criterion.
- Mo's, Rosa's and Hadi's observations, plus Ellis's dated negatives and both
  release continuations. Distinguish direct observation, copied origin,
  speculation, later unrelated state and supported denial. One original
  origin is one corroborator. Unknown cause and release serial values stay
  unknown. Wrong author/asset/job, no-op provider outage, conditional versus
  committed, and source deletion controls must identify the specific
  missing/evidence dependency without writing any unauthorized fact.

Keep the old opening corpus, expected reference, branch inputs, and historic
reports intact. New public authority receipts or context claims are separately
versioned inputs and require an explicit A/B that distinguishes workflow
change from improved nomination/qualification. Exact expected edges are
constructed only in the scorer. Use digest-identical runtime input when
mutating gold. Per expected fact show exempt/unknown, absent, bound/qualified,
or admitted as the appropriate separate dimensions. For a contradiction
contrast require mutually exclusive same-predicate scopes, identity, and
overlapping applicability, not simply different reports about one asset.

One in-memory append/admit transaction per source/group, idempotent exact
envelope and independent original-effect identities, no duplicate origin on
retry, chronological fork from actual learned prefix, and stale read
withhold. Check ambiguity in each effect group without losing independent
observations from the same authorized source. Retain the existing canonical
simulation and runtime access boundaries. Mark only saved-report evidence as
observed. Proposed effects, scores, and locale generalization remain untested
until the controlled, real Stanza and fresh live arms are executed.
