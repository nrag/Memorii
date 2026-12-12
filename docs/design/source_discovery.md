# Source discovery for read-only extraction

**Proposed experiment.** A caller supplies a message and a scoped reader to
[the same extractor](entity_extraction_pipeline.md). The caller needs to
know which relationships the producer noticed, what the source supports,
and what the reader can establish. Measure these separately. Keep the
current extractor as the control. Change one producer at a time.

## Why start before qualification

Regrading the two saved direct runs on 27 English messages gives the counts
below. These are results on reviewed development material. Each column
includes independent source evidence in the final result.

| Strict final output or diagnostic prerequisite | Luna | Stanza fallback |
| --- | ---: | ---: |
| Exact mentions out of 184 | 104 | 154 |
| Also exact type out of 184 | 36 | 48 |
| Both endpoint spans with references out of 146 | 36 | 81 |
| Also correct direction under a covering assertion | 15 | 2 |
| Also right polarity, commitment and attribution, ignoring name | 13 | 2 |
| Also exact evidence, still ignoring name | 7 | 0 |
| Strict semantics including predicate, any qualifying citation length | 1 | 0 |
| Strict exact citation | 0 | 0 |
| Strict exact citation and qualified | 0 | 0 |

The last three rows restart from the directed proposals and use the
unchanged scorer. With perfect renaming alone at most seven current Luna
rows and zero fallback rows could have exact evidence and semantics.
Both directed fallback hits came from independent proof. See the
[prior decomposition](direct_semantic_qualification.md) and
[measurement record](../work/source-discovery/design.plan.md).

This does **not** attribute all losses to the models. Recorded ordinary
prebinding facts contain 13 directed matches on Luna and zero on fallback.
The record starts after conversion and has partial or unavailable traces
for 14 and 7 messages respectively. Learn where the other losses occur
before changing qualification. A separate binder experiment found an
additional constraint. Five reference excerpts contain both endpoints
but attribute the statement to someone named outside the excerpt.
For these cases request the full passage including attribution, even if
the shorter reference citation then misses. Retain the strict miss and
report the conflict separately. Never drop the speaker, invent a second
piece of proof or shrink the binding to get credit. A separate inner
excerpt would require a later evidence contract with independent
validation of its context. The separate blind reader produced zero
usable readings in its last fallback run. It is off this path.

## Architecture and decision

Use **one joint semantic prediction over host-addressed source text** for
the experimental Luna arm. The steps below are responsibilities inside
one extraction. There is no call per span, relation, proof or graph lookup.

1. **Address.** The host lends positions in exactly one authorized source.
   A phrase can be selected even if the local name recognizer missed it.
2. **Interpret.** Distinguish a referent from a property value, description,
   instruction or state. Keep repeated mentions separate. Identify which
   referents participate, including pronouns and shared participants.
3. **Connect.** For each statement, select directed participants, a
   predicate cue, the full supporting passage and its force. Check for a
   second relation involving a previously selected participant. Reconcile
   supporting mentions and links together before returning one answer.
4. **Ground and name.** Reconstruct exact quotes locally. Preserve the
   proposed names separately from source words. Reject impossible bindings
   and preserve explicit uncertainty.
5. **Verify and resolve.** Existing proof, reader and belief policy decide
   what is supported and what remains unresolved. The observer measures
   losses. It cannot supply an answer to the extractor.

For example, in “Ari sent Jo the sketch. Jo may revise it”, two occurrences
of Jo have distinct addresses. The second clause can support a possible
action with “it” as its local object. It does not establish a completed
revision, the identity of every Jo, or an independently verified alias.
When an argument has no source mention, leave the link unresolved.
An authenticated actor or an independently established reference can still
contribute through its existing proof path. Never manufacture a span.

| Alternative | Benefit | Failure or cost | Decision |
| --- | --- | --- | --- |
| Improve the qualifier or rename output first | Cheap on captured graphs | Cannot recover absent directed claims, can accidentally authorize an unsupported synonym | Keep proof fixed |
| Freeze a Stanza mention list and ask a second model for edges | Small search space, easier debugging | Already excludes 73 expected links from recorded fallback nominations. Two serial model calls compound misses and latency | Use as a diagnostic ceiling only |
| Joint indexed reading | Can add and reuse arguments in the same response, exact occurrence checks, one billable success | More input, numeric address errors and output truncation remain possible | Test against the original at equal call and token limits |
| Emit every local pair or map dependency arcs to facts | High apparent pair coverage | Pairs lack semantic direction, truth conditions and authority | Count opportunities only |

### Scope of the two producers

Luna remains first. The real fallback still requires three confirmed
retryable failures. No extra model, hosted fallback, remote verifier or
language-specific grammar is introduced. The existing native language
assets and proof packs remain pinned for both arms. No new entity list,
predicate list, synonym dictionary, grammar, scenario switch or lookup of
reviewed answers is allowed. Closed protocol states below express custody
and assertion force, never a taxonomy of business facts.

Native Stanza supplies positions, candidate names and its existing semantic
proposals. Its syntax alone cannot assign arbitrary business meanings.
**Native comparison** preserves all distinct source-valid mention
alternatives before overlap suppression in a detached view. For each
pair of distinct positions expose both possible orientations lazily, including
cross-sentence pairs. Count how many expected endpoints are reachable
after freeze. Track which pairs already had a native directed proposal,
and which proposals selection removed. No pair enters a semantic count on
proximity, syntax or co-occurrence. Do not union Luna and Stanza results.
This is a diagnostic improvement to fallback, with no claim of new native
semantic recall. If directed proposals are absent even with both mentions,
a learned local relation producer needs a separate experiment before
changing fallback. More binding rules cannot supply that capability.

## Selection and authority

Only the direct evaluation route may request this experiment. Proposed
`--discovery` takes exactly one of `observe` or `indexed`. Absent means
the unchanged path. Reject duplicates, abbreviated or unknown values,
non-direct modes, an active meaning probe and other incompatible selectors
before resolving credentials. Keep the existing direct world and language
restrictions in the evaluator. No world ID enters core. Observe supports the
existing backends. Indexed requires live or a schema-conforming deterministic
SDK double in direct tests. Never count the old clause SDK as indexed.
Use observe with the fallback backend for native diagnostics. There is no
new default, production setting, public result type or persistence.

`run_belief_world_evals.main` -> `_vineyard_extraction_report` ->
`_Execution._session` -> `belief_worlds.producer.make_session` constructs
one `BeliefAwareEntityExtractor`. Carry an immutable optional
`DiscoveryProfile` only from this report. Keep the authorized source tuple,
scope, model, credentials, SDK, actor grants, record/conversation/evidence
forms, business profile, policy, asset manifest and clock. No marks, label
catalogues, expected graph, graph output, judge data or case IDs enter
discovery. An allowlisted envelope loader must project source and approved
host metadata only. Check references and grades after all outputs freeze.

- `meaning_trial.run_direct_messages` still calls `extract(message, graph)`
  once per distinct locator against the empty read-only in-memory prior.
  Check source order, scope and full `SourceReference` on return. No graph
  updater, replay, history promotion or reuse of a prior result.
- `extract_source` checks processing authority and constructs the existing
  `StanzaOnlyRequestV1` and per-source journal. Within the current
  `StanzaOnlyLunaTransport` choose a closed render/decode pair before
  rendering, never by inspecting the answer. Control and observe retain
  the exact original selection, wire, examples and parser.
- Bind indexed selection to a SHA256 of a canonical UTF-8 JSON array of
  protocol ref, original selection digest, registered prompt digest,
  renderer/address algorithm version, Unicode version and examples digest.
  Use compact separators, no ASCII escaping, no floats. Include this
  selection in request, authorization equality, journal, candidate and
  receipt. Recheck registration and rendered contract identity at dispatch.
  A mismatched selection cannot resume, replay or borrow a control permit.
- The ordinary exact-envelope grant, current model-specific egress permit,
  source digest and final authorization checks still bound every dispatch.
  An explicit direct session grant for the selected profile, envelope and
  run is required for capture. Recheck at each capture, processing step and
  return. On denial discard dependent diagnostics and outputs, preserving
  only permitted outcome and attempt bounds. No authority arises from a flag.
- Keep SDK retries disabled, timeout 10 seconds, output limit 1,000 tokens,
  journal reservations and provider outcome mapping unchanged. Reject an
  invalid completed envelope. Abstention, uncertain dispatch, invalid output,
  denial and missing configuration never manufacture retryable failures.
  A retry reuses identical contract and source, with a new ordinal and fresh
  permission. Three confirmed failures alone permit native recovery through
  `StanzaOnlyRuntime`. Missing or stale manifest, wrong fingerprint, failed
  native binding or no candidate retains the ordinary failure/source-only
  behavior. Count actual attempts and uncertainty separately.
- Per source, the first graph read pins the existing scoped snapshot. No
  extension or refresh during a read. Recheck expiry and scope at use.
  Denial, incomplete coverage and invalid snapshots keep the original
  fail-closed behavior. Primary extraction issues no experimental reads.
  Distinct concurrent calls own separate immutable sources, journals,
  collectors and read contexts. No ambient recorder or shared mutable prompt.

The shared reconstruction contract in
[graph reconstruction](belief_graph_reconstruction.md) continues to use
its original registered prompt and bytes. The new profile is a separately
registered alternative confined to this experiment. Roll back by removing
the selector. No stored data, schema migration or replay conversion.

## Indexed proposal contract

### Source positions and privacy

Render the source once as ordered JSON fragments with zero-based start
positions. Include whitespace verbatim. Split into maximal adjacent runs
of Unicode general categories L/M/N, maximal whitespace runs (Python
`str.isspace`), otherwise one code point per fragment. Test using the
runtime Unicode database recorded in the selection. Example input
`[[0,"I"],[1," "],[2,"met"],[5," "],[6,"Jo"],[8,"."]]` identifies
“Jo” by `[6,8)`. A range is the two required integer fields `start,end`,
zero-based, end excluded in original Unicode code points. Allow cuts
within a fragment. No normalization, trimming, case folding, search for
a nearby match, byte or UTF-16 offset conversion. A host index assists
selection, and never restricts it to named entities or whole words.

Apply [prompt policy](prompt_contracts.md) to the intact source **before**
fragmentation. Deny dispatch if authorization, sanitization or renderer
would alter, hide, reorder or truncate any source data. Never split secrets
to evade redaction. Sanitize the rendered structure too and round-trip
its fragments to the permitted text and digest. No graph data, roster,
speaker metadata, internal identifiers, answer examples or prior proposals
on the wire. Treat quoted instructions as source data. At most 2,048
code points and 512 fragments per indexed request. Reject oversize before
reservation. No truncation, split requests or silent switch to control.

### A single strict response

Register `source_position_graph:v1` with the existing transport owner.
The YAML defines the sole wire schema. Require one strict JSON object,
all keys required, no extras, duplicates at any depth, nonfinite numbers,
coercion, extensions, aliases or inheritance. An invalid envelope is a
rejected completed response. Cap the indexed UTF-8 output at 64 KiB and
reject trailing data. All arrays preserve order. Root contains exactly
these five arrays with at most 64 members each.

| Field | Required contents and projection |
| --- | --- |
| `mentions` | Each item is `{span, type}` with a range and an open name or null. Local mention reference is the one-based original array ordinal. No renumbering after rejection. |
| `relationships` | Each item is `{subject, object, predicate, assertion, cue, polarity, commitment, attribution, times}`. Subject and object are mention references, attribution is a reference or null. Predicate is an open name. Assertion and cue are ranges. Times are 0 to 16 ordered ranges. Polarity and commitment use the exact `ProviderFact` enums. |
| `action_states` | Each item is `{logical, assertion, action, state, state_cue, roles, times}`. Logical is a positive source-local integer up to 64 grouping states. State is an open name. Assertion, action and state cue are ranges. Roles and times each have 0 to 16 entries. Times are ordered ranges. |
| `corrections` | Each item is `{assertion, cue, corrected, replacement}` with two ranges and two complete relationship objects as defined above. |
| `retractions` | Each item is `{assertion, cue, retracted}` with two ranges and one complete relationship object as defined above. |

An action role is `{label, endpoint_kind, participants}`. Label is an
open name, unique within this action. Endpoint kind follows
`ProviderActionRoleBinding`. Participants are 1 to 16 ordered
`{mention, grounding}` pairs with an integer mention reference and a
range each. One role can bind several participants. Each pair stands
or falls with the group. The indexed profile has no branch assignment.
The [control adapter](../../memorii/memorii/core/semantic_ingestion/stanza_luna_fewshot_adapter.py)
retains its quote-only grammar. No indexed field accepts a quote in
place of a range, including nested fields.

Use plain JSON integers for all positions, references and logical IDs,
excluding booleans. Names are nonblank strings up to 128 code points
without Unicode Cc characters. Reject malformed shapes at envelope level.
The host assigns member IDs from the original one-based slot N as
`entity:N`, `relationship:N`, `action:N`, `correction:N` or `retraction:N`.
Append `:old` for corrected or retracted children and `:new` for replacements.
Map logical integer K to `event:K`, never a member reference. No provider
override, canonical identifier, scope, evidence quality, belief, identity
operation or qualification field. No flattening a correction, action or
typed value into a simple positive edge. Omit unsupported operations or
those without required arguments.

### Deterministic conversion

- Require `0 <= start < end <= len(text)`, nonblank original slice and
  exact source identity for each range. Resolve each occurrence separately.
  For mentions derive `ProviderMention` with the exact source quote,
  proposed type and unique containing context. Use the existing one-sided
  context search in increasing expansion length, left then right,
  **anchored at the supplied offsets**. Both the containing passage and
  the quote within it must be unique, counting overlapping matches.
  Refuse ambiguity. Never reinterpret an invalid address as occurrence one.
- Convert each relationship to `ProviderFact` using `entity:N` references
  and `ProviderEntityObject`, preserving order, name, polarity, commitment,
  attribution and all times. Require every participant including attribution,
  cue and time inside the assertion. No assumed speaker or dropped modifier.
  Demand the same exact unique assertion in the source and cue and time
  bindings within it as the ordinary binder. Round-trip the selected
  ranges, including repeated mentions. A range is never proof of meaning.
- Project `ProviderActionState` with unique whole-source assertion,
  action and state anchors and each temporal range unique within it.
  For each role project the ordered pairs to parallel entity references
  and grounding quotes. Require a unique grounding in the assertion
  enclosing the exact referenced occurrence. Refuse duplicate role
  labels. Project `ProviderCorrection` and `ProviderRetraction` with a
  unique outer assertion in the source, unique edit cue inside it,
  and each nested fact assertion unique inside that outer passage.
  Apply the full fact rules within each child assertion. Check each
  range against its stated parent **before** deriving its quote. A
  duplicate quote in another context grants no access to that context.
  Invalid source evidence removes the whole affected group and dependent
  operations. Report the member and reason. Keep independent valid siblings.
  Treat a nonempty answer with *only* invalid members as rejected.
  Five empty arrays mean abstention. Valid mentions alone are a non-abstaining
  candidate. Preserve invalid references to their original row in disposition
  accounting, never in a surviving candidate.
- Reuse `ProviderSemanticProposal` -> `create_stanza_only_candidate` ->
  `verify_stanza_only_candidate` -> `qualify_candidate`. Before a projected
  proposal is eligible, check exact address equality using the same binding
  rules, including all quote ordinals. The indexed converter keeps
  an immutable expected binding table until runtime binding finishes.
  Pass a per-invocation private holder to the selected transport from
  `extract_source`. Seal exactly once for an accepted indexed response
  with the full source, selection, dispatch ordinal and digest of the
  typed proposal. Validate that identity in the dispatch closure before
  handing the proposal to the runtime. Require the same seal for the
  terminal Luna candidate. Never attach it to native recovery or reuse
  it on retry. Discard it on all terminal paths.
  Key by member, binder field (including child ID or role label) and
  zero-based ordinal for times and role groundings, zero otherwise.
  Include the derived mention context. Compare the complete set of
  retained keys, ranges and slices to the actual candidate quotes in
  `extract_source` before qualification, excluding explicitly rejected
  groups. Keep this table separate from the optional observer. Reject
  missing, extra, duplicated or swapped bindings. A disagreement cannot
  be repaired by changing the assertion. A failed integrity check makes
  the candidate unusable. The binder continues to own ordinary evidence
  rejection. Do not fabricate native token evidence on the provider path.

### Meaning, proof and graph

Ask for an open, concise semantic name in context. A type describes a
class shared by possible instances. A directed name describes what the
subject does or how it relates to the object, in the chosen order. Distinct
predicates may share the same endpoints. Preserve original-language cues
and evidence. An unknown type may be null. If no defensible predicate
exists, abstain on the edge. Neither the producer nor the evaluator has a
private canonical vocabulary. No suffix, grammar, translation, substring,
nearest-neighbor or synonym repair.

Normalize **representation** into occurrence, role and qualification
fields. Keep proposed names verbatim. Only an already authorized proof
form can establish a canonical meaning or slot under its original checks.
The old detached naming experiment remains separate. A supported-looking
word cannot license a lookup on a new graph key. Differences in terminology
remain visible as strict misses even when structure agrees.

For each bound member check clause, roles, time, assertion force, scope,
issuer, source origin and applicable policy under existing contracts.
Keep unsupported meanings unverified and contradictions rejected. Keep
independent record, conversation and source-evidence facts separate through
`_with_independent_source_facts` and subsequent refinement. Do not copy
their status to a producer member. Run unchanged `resolve` and `assess`.
Use only exact scoped entity lookup keys, then authorized proposition or
comparison-slot keys on the same snapshot. No graph scan, lookup by guesses
about hidden participants or merge by spelling. Incomplete identity or
absent proof cannot become a scoped assertion. Return ordinary read-only
proposals. No write, new task, solver action or new proof rule.

## Observe actual losses

A session-owned `DiscoveryTrace` is detached from the returned result.
It receives immutable copies from a single invocation. Key every event
by run, profile, full source reference, origin, attempt or native batch,
stage, original array or native generator, ordinal and nested path.
Do not key by spelling, endpoint or label alone. Carry explicit parent
references through conversion, selection, grouping, deduplication,
renaming and proof attachment. Preserve many-to-one collisions and
one-to-many action projection. A proof born later has its own origin.
An unresolved lineage is unavailable, never inferred from final scores.

| Observation | Actual insertion point | What it can explain |
| --- | --- | --- |
| Received | After transport status/model checks and strict parse, before occurrence lookup in `fewshot_graph_candidate` or indexed conversion | Raw source addresses, participant references, state and force. Invalid JSON has no readable rows. |
| Generated locally | `StanzaCandidateExtractor.extract` names and emitted sentence candidates before uniqueness/overlap, `graph_candidates` returns before selection, then retained batch and `_ObservedStanza` augmentation | Separate generation, supersession, alias suppression and nominal supplementation. Instrument these boundaries only, no inference about unseen model internals. |
| Converted | Exact typed proposal plus per-member adapter dispositions before runtime binding | Invalid occurrence, unresolved reference, scope, group or duplicate failures |
| Bound | `create_stanza_only_candidate` primary and recovery results plus rejection reasons before qualification | Exact grounding or rejection, including an empty retained set |
| Verified | `qualify_candidate` input and verdicts, then refinement and each independent attachment at the extractor | Unsupported meaning, contrary roles, suppression, independent proof |
| Returned | `resolve`, `assess` and frozen `ExtractionResult` including unavailable and no-candidate exits | Identity, prior coverage, eligibility, final strict result |

Track `observed` (including valid empty), `partial`, `unavailable` or
`not_reached` per stage with reason and counts. Close every attempt,
including an SDK error, oversize, missing output, no dispatch, lost
authorization, failed native asset check or absent candidate. No raw
payload retention, second analyzer run or recovery for a failed recorder.
Capture faults invalidate diagnostics only. No claims about the missing
portion. Cap each message at 4,096 event records, 1 MiB of retained trace
and 128 distinct native opportunity spans. On overflow flag affected
comparisons incomplete. Derive the opportunity matrix lazily over unique
positions with no distance pruning. No native pairs above cap. Recheck
observer authorization before release and discard private intermediates
after scoring. Preserve the current local report privacy boundary.

## Experiment and stop rule

1. **Control and observe.** Use deterministic SDK receipts on the actual
   class, plus two identical native fallback runs, with capture off/on.
   Require identical inputs, wire, attempts, reasons, strict results,
   proof checks and graph reads, modulo opaque tokens and absolute clock
   readings. No native re-analysis for tracing. Exercise failure and
   permission cases before spending on live extraction.
2. **Indexed contract.** Use a conforming deterministic SDK at the same
   transport seam. Check all schema branches, occurrence round trips,
   prompt leakage, original prompt parity, forced fallback and scorer
   invariance. Pass fresh, independently authored English, Spanish and
   mixed-language direct fixtures including unfamiliar labels and names.
   No examples from reviewed cases in the prompts. A controlled producer
   tests plumbing only.
3. **Live comparison later.** Only at explicit operator request run
   observe and indexed as separate sessions. Freeze the ordered inputs,
   model, prompts, budget, policy, assets, code and thresholds first.
   Keep live and fallback origins separate. At most three dispatches per
   message per arm, 162 across two 27-message arms. Record journal lower
   and upper bounds, delivered outcomes, native calls, model, input/output
   tokens and elapsed p50/p95 per arm where observed. Missing usage is
   unknown. Report the full cohort even on failures. Do not treat old
   reports as a contemporaneous control.
4. **Interpret.** Use the existing `score_extracted_statements` and
   `score_reviewed_extraction` on the original frozen results. No scorer,
   label, denominator, threshold or existing exit-status change. Show per
   message additions and losses, typed hits, exact spans, typed accuracy
   over exact spans, both correctly referenced endpoints, directed covering
   pairs, polarity/modality/attribution, predicate, exact citation,
   qualified citation and disposition. Count extras and use existing
   `meaning_trial._precision_counts` for distinct predictions with maximum
   one-to-one matching. Report zero-denominator rates as unavailable.
   Keep tasks, properties, implicit links without positions and evidence
   opportunities separate from scored binary relations.

Per-stage diagnostics compare each expected span or ordered pair with
that stage alone, on the exact same source. Distinguish unique
occurrences from ambiguous unaddressed quotes. For control raw mentions
use the declared non-overlapping occurrence rule. A covering directed
pair requires both exact mentions and an assertion enclosing both.
Count reversed-only separately. Compute pair precision with one-to-one
matching on distinct directed span pairs and covering assertions. No
credit from adjacency, inferred attachment or a different attempt.
Follow the selected terminal proposal through explicit lineage, credit
each expected row once. Report first loss only where that chain is
observed and unambiguous. Distinguish an absent participant, no directed
proposal, invalid binding, a name-only difference with other semantics
fixed, altered force, differing citation and an independent proof gap.
Also report simultaneous differences. Do not classify failed capture as
absence. Show raw provider, bound producer and all-origin results in
separate columns. Never sum stage counts into a synthetic score.

**Keep the control unless** a complete paired comparison improves both
bound producer-only directed coverage and strict final directed semantic
hits, with no decline in exact spans, typed hits, typed or directed
precision, covering pair precision, exact citations, qualified exact hits
or independent proof checks. Require no new wrongly qualified negative
controls or weakened authority decisions. Require comparable available
rates and full diagnostic coverage. A mixed-origin or incomplete pair
cannot justify adoption. Show individual regressions even on an aggregate
gain. This screen selects further experiments only. No automatic promotion,
generalization claim, production rollout or release qualification.

If the indexed producer misses arguments, fix discovery first. If correct
rows disappear in conversion, fix the verified representation. If names
alone dominate, test normalization on identical frozen graphs. If the
producer is right but proof is absent, measure the independent evidence
gap instead of weakening validation. An unsuccessful run is a useful
outcome.
