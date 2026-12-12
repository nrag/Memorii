# Belief-aware entity extraction

Prototype design for an in-process, read-only component. Refer to the
[design WorkPlan](../work/entity-extraction/design.plan.md) for acceptance
criteria and evidence.

## Contract

```python
extract(message: SourceMessage, graph: EntityBeliefReader) -> ExtractionResult

ExtractionResult(
    source, read_context, extractor_policy,
    entities: tuple[EntityProposal, ...],
    relationships: tuple[RelationshipProposal, ...],
    unresolved: tuple[UnresolvedItem, ...],
    outcome, source_diagnostics, provider_dispatch_bounds,
)
```

The caller invokes the component for one message and supplies the graph
reader. The component returns what the message proposes, where each claim
came from, what the accessible graph says about it, and why the assessed
belief changed or stayed the same. A separate updater may consume the
proposals under its own authority. The result is in memory. Storage,
migration, public APIs, automatic task assignment, and execution and solver
graph updates are outside this design.

```mermaid
flowchart LR
    M[Message and host context] --> P[Luna or Stanza source proposal]
    P --> V[Bind and qualify source evidence]
    V --> R[Resolve identities and read relevant beliefs]
    G[Authorized graph snapshot] <--> R
    R --> B[Assess support and compile proposals]
    B --> U[Separate updater]
```

### Input and authority

- `SourceMessage` contains exact text, source ID and revision, digest,
  observation time, and optional language and time-zone context. The host
  supplies authorized scope and authenticated actor and origin bindings
  when available. Check source binding and scope before analysis. Require
  a current, exact source-bound egress permit for the selected provider
  before each remote dispatch. Source processing, graph access, egress
  and permission to correct a claim are distinct. Fixtures use simulated
  permits and SDK responses. Denied or revoked egress and absent
  credentials do not trigger Stanza. A name in text is an attribution.
- Reuse `StanzaOnlyRuntime` with the configured Luna transport and
  Stanza fallback, a source-bound in-memory journal implementing its
  compare-and-set protocol, and the existing binder. Invoke enrolled
  Stanza after three confirmed failed Luna dispatches if local analysis
  remains authorized. Valid abstention, invalid members, unavailable
  qualification and uncertain completion do not count as confirmed
  failures. The provider sees the source extraction input. Graph
  resolution and proposition qualification add no provider dispatches.
- Bind half-open Unicode code point offsets to the exact input text.
  Preserve mention occurrences, quotes, polarity, modality, effective
  time and precision. Keep graph evidence and current message evidence
  distinct. Graph references can resolve an endpoint or supply a premise.

### Source qualification

A local qualifier independently checks that the cited clause supports the
proposed roles, direction, polarity, modality and effective time. It
returns `qualified`, `unverified`, or `rejected` with per-member reasons.
Source authority, exact spans and graph matches cannot replace this check.

Use a narrow declarative rule pack supplied by the fixture host, with
English and Spanish evidence patterns for an explicit lead-role statement
or denial, an explicit correction, a scheduled occurrence and a
completed action with performer and work target. For each rule, declare
the language, clause pattern, grounded role bindings, polarity and
modality markers, time rule and optional comparison-slot mapping.
The same qualifier validates both producers, using source text and bound
spans with no gold labels, expected IDs or prewritten verdicts. A
contradicted direction or polarity is rejected. Unsupported formulations
and open labels remain source-grounded candidates for review. They cannot
establish factual support, feed inference or change assertions. The
extractor stays open to arbitrary labels; the qualification pack defines
which claims the prototype can independently verify.

For an explicitly enrolled operational record, the qualifier can bind a
typed relationship directly from a whole-record form. The form defines
the predicate and literal endpoint keys. The evidence policy requires the
enrolled source class and actor in the same scope, with a directly attested
original occurrence. The evidence cites the complete record verbatim.
This establishes the signer’s recorded assertion for those endpoints.
Graph resolution, belief assessment, and updater admission still apply.

An enrolled conversation form can verify a complete declarative sentence
with an explicit subject identifier and a literal value. The form applies
the same scope, direct-origin, source-class and actor checks as a record
form. Its subject and value are derived from the original sentence,
independently of proposals. A quoted, conditional, question or ambiguous
sentence cannot supply the fact. Each read and update still uses the
existing validation and belief policy.

The English delivery-time form requires a stated weekday, month, day,
and clock time, plus the source's authorized time zone and observation
time. It binds a single future local instant within 31 calendar days
with matching weekday. Ambiguous and nonexistent local times stay
unresolved. The booking identifier includes its stated revision. A time
for one revision supplies no activation, retirement, or completion of
another revision.

The qualifier turns a bound date mention into a typed calendar date in
a provider-proposed temporal role before any graph query. Its date grammar is exactly
`YYYY-MM-DD` using the existing ISO calendar date check and round trip.
This consumes the entity reference from the existing Luna adapter after
binding. Bind the date either as a typed relationship value or as the
effective time of the explicitly linked occurrence, according to the
qualified role. Use calendar-day precision, with date bounds
`[day, next_day)` and no time-zone inference. A qualified current-role
assertion uses its authenticated observation timestamp as the inclusive start
of an open-ended effective interval, unless the rule binds an explicit date.
Unassociated, competing, relative and unsupported localized dates stay
unresolved. A date mentioned next to an action supplies no time link.

The qualifier returns source spans, normalized role and slot descriptors,
typed literals, effective intervals and qualification reasons. The
resolver adds scoped identities and keyed coverage. The assessor and
compiler consume those bindings unchanged. Test this handoff with a
source date differing from a prior qualified value on the same slot.

### Reader

Pin one snapshot on first graph use. Both operations return its opaque
token and a typed coverage row per requested key, including empty matches.

| Operation | Query derived from | Minimum required response |
| --- | --- | --- |
| Resolve entities | Grounded IDs or names and source-grounded qualifiers, including occurrence or task anchors | Scoped IDs, matched identifier or alias, identity evidence, and separately scoped existence and type assessments with their prior statuses and evidence references. A proposed or returned type label alone is no evidence. |
| Read related propositions | Canonical anchor, exact proposition or declared comparison-slot key, scope, applicable qualifiers and effective-time interval | Proposition and version IDs, scoped endpoints, time and lifecycle, belief and stances, and the provenance and authority data required for comparison. |

Use a known subject and predicate for exact comparisons, with a canonical
object ID or a typed literal when available. A prospective local object
never goes into a reader query. Query by the known subject and predicate,
and compare values locally. For a declared single-value slot, query by
anchor and slot key, omitting the proposed value so competitors remain
visible. The rule pack maps qualified cases to the same anchor and value.
For example, `person leads task` and `task has lead person` both anchor
the current-lead slot at the task. The result keeps the observed
direction. Complete identity evidence with no viable existing match
permits a qualified new anchor to establish an empty comparison for
propositions anchored there. An unresolved anchor makes comparison
unavailable. The prototype enforces only the declared slot orientation.

Each key is complete, incomplete, or unavailable. Complete applies
only to that key and its visible scope. Bound and order keys and results
deterministically. An omitted, truncated or malformed key is incomplete.
Mixed scope or snapshot invalidates the batch. Expiry invalidates all
dependent results. Denied or failed reads yield unavailable without
disclosing inaccessible records. An incomplete key affects only dependent
proposals. A qualified identity match requires a verified scoped ID or
verified alias with source-grounded disambiguation. A proposed new
referent requires a complete lookup, no viable match and a grounded
distinguishing key, such as a namespaced ID or a qualified enclosing
context. A unique visible name alone is insufficient.

### Result

Each item carries evidence references or an unresolved reason. Sort by
source span and typed reference. The adapter captures typed dispatch
dispositions and per-member rejections at the injected transport seam,
then combines them with validated journal status and binding and
qualification results. Preserve safe producer-member IDs and reasons
without exposing raw provider payloads. Use validated dispatch state to
report attempt bounds, including an uncertain completion.

| Outcome | Precedence and summary |
| --- | --- |
| `unavailable` | Source processing is unauthorized or neither producer returned an analyzable proposal, due to missing credentials, denied or uncertain dispatch, malformed response, or exhausted transport. Preserve the specific reason. |
| `source_only` | A genuine empty primary abstention or a completed empty fallback, with no rejected members. Preserve which occurred. |
| `partial` | A rejected, unverified or unresolved member, or an incomplete required comparison. An all-rejected analyzed reply can have empty lists and still report rejections. |
| `complete` | At least one grounded member, all members assessed and all required comparisons complete. This includes a fully assessed dispute. |

| List | Fields and meaning |
| --- | --- |
| `entities[]` | Source occurrence, exact span, open proposed type, canonical or result-local ID, separate existence and type assessments, separate identity link outcome (`linked`, `new_referent`, or `unresolved`), and supporting identity references. Assess the proposed type from its own evidence, even if the reader affirmed existence and identity. |
| `relationships[]` | Directed subject and object references, open predicate, qualifiers, effective time, polarity and modality, assertion basis (`direct`, `attributed`, or `inferred`), and exact new evidence. Keep the text-attributed actor ref or unresolved span separate from the authenticated envelope actor and attested upstream origin. A bounded scalar such as a calendar date can be a typed literal endpoint. Actions and events can have result-local entity references with action state expressed as its own proposition. Each relationship carries a belief assessment, relevant existing proposition and version IDs, and a proposed disposition. |
| `unresolved[]` | Item reference or source span, machine-readable reason and authorized candidate references when available. No hidden IDs or scope details. |

Entity assessments describe existence and type separately from the entity
link and separately from beliefs about all its relationships. A tentative
or hypothetical proposition can be retained as evidence of what was said.
It must keep its modality and is ineligible as factual support. A grounded
relationship can use local endpoints for display and later resolution.
Factual add, evidence attachment and proposed correction require semantic
qualification, applicable source authority, complete comparison and
qualified links or qualified new referents.

The compiler can propose `link` or `create` for an entity and `add`,
`attach_evidence`, `correct`, or `review` for a
relationship. Evidence-only items use `review` for relationships or
`unresolved` for entity links, without any change-ready disposition.
Equivalent evidence can be attached under the same proposition ID with
a new citation. Applied evidence from the same source version has no
change-ready disposition on replay. A new disputed relationship goes to
review unless it qualifies as an authorized correction.
Explicit correction requires an eligible
source, grounded replacement language, a unique applicable
prior proposition and its version, and complete affected reads. In a
correction, the target and replacement are one proposal. Negation alone
adds contrary evidence. Explicit withdrawals will require a separate
qualification rule; this prototype returns them for review. The updater must recheck the source, snapshot,
scope, effective-time conditions and version, resolve local references in
an accepted group, and deduplicate the source version. A stale result
requires a fresh extract before applying its dependent proposals.

### Belief assessment

A belief assessment is an explanation on a proposal. It records
`supported`, `disputed`, or `insufficient`, with separate reference
sets for supporting, opposing, and contextual evidence. Record prior
status when the matching scoped belief was readable and projected status
when the proposal is evaluated. Use no provider confidence or arbitrary
probability. A host policy determines evidence eligibility per
proposition. The fixture policy binds eligible source classes and authorized
correction actors to a scope and proposition rule. Apply it to both the
new and prior evidence. Attestation for a forwarding author does not
authenticate the quoted actor. A confirmed citation to a report
establishes that the report exists.
The report's underlying claim gets support only if that origin is eligible
as evidence. Pending or merely proposed actions cannot support completed
action propositions.

Evaluate lifecycle separately from effective-time overlap. Only prior
assertions applicable to the requested scope and governed lifecycle as
of the comparison can support, oppose, feed inference, or serve as a
correction target. Superseded, invalidated, expired or retracted
assertions can remain visible context when permitted. Historical
comparisons use the lifecycle that was valid as of the requested view.

1. Compare resolved, signed propositions in the same scope and effective
   time. Explicit negation opposes the same proposition. Different values
   oppose each other only in a declared single-value slot
   and overlapping effective time. Use the effective time interval and
   certainty sufficient to establish overlap. Different roles, multiple
   allowed assignees, distinct occurrences, and unknown cardinality do
   not imply a contradiction. Compare times in the same applicable time
   domain with known overlap. Unknown predicates can still carry exact
   evidence as candidates.
2. Deduplicate known observations by attested origin and occurrence, with
   an additional identity for exact source-version replay. A verified
   forwarding chain preserves the upstream observation ID. Unattested
   origin may retain its quote as context and cannot add independent
   support. Show the number of independent supporting and opposing origins
   alongside the evidence references.
3. Given complete, well-bound reads, eligible evidence on both sides yields
   `disputed`. Eligible supporting evidence alone yields `supported`.
   Otherwise the proposition is `insufficient`. A lower-authority or
   historically inapplicable conflicting report stays visible as context
   under the host policy. An incomplete comparison or unresolved identity
   yields `insufficient` for the projection, with the reason and any
   separately available prior status. Projected status neither elects a
   durable winner nor changes the authoritative current graph state.
4. Allow one illustrative one-hop inference in the prototype. Given a
   grounded completed occurrence, a qualified performer, and an attested
   target of the actual work, propose that the person `has_worked_on` the
   target. Require at least one premise from this message, exact evidence
   for all premises, resolved identities, applicable time and scope, and a
   complete comparison. Cite the typed rule and all premise IDs or local
   references. A tentative, disputed, insufficient, or unrelated premise
   withholds the inference and records why when material. Inferred
   evidence remains contextual for factual admission. General propagation
   and recalculation after a graph change belong to the separate
   belief/updater system. A future assignment alone supplies evidence of a
   commitment and cannot establish expertise.

### Example

The graph says Nerea leads the T-14 calibration task. A second eligible
source independently says “Inez Valero (staff E-28) is the lead on T-14.”
The component links Inez by the verified ID, links T-14, and emits a lead
relationship with the exact new quote. If both claims cover the current
lead role and remain eligible, the relationship is `disputed` with two
separate evidence references and a `review` disposition. A forwarded copy
does not add a third origin. An authorized “Correction: Inez Valero
(staff E-28) replaces Nerea as lead on T-14” can yield a `correct`
proposal referencing the exact prior version. The original and alternative
reports remain explainable. “Inez might lead T-14 next year” concerns a
different time and modality.

## Prototype seams and evals

### Source discovery in the direct class

The [source discovery design](source_discovery.md) specifies an opt-in
comparison for this prototype. The first question is whether the producer
found a relationship with the right participants, direction and evidence.
Observe it before conversion can discard it. Compare that result with
what survives grounding, independent proof and scoped assessment.

```text
authorized message -> source positions -> mentions and semantic roles
                   -> directed claims -> exact binding -> qualification
independent source evidence ---------------------------> separate proof
                                                        |
                           scoped reader <-> resolution and assessment
                                                        |
                                               read-only proposals
```

The comparison changes the candidate-producing step in an isolated arm.
The ordinary prompt, source binder, caller-owned graph and proof rules keep
their existing contracts. Source positions identify occurrences. Only
scoped resolution can identify the same person across messages. This is
a design for an experiment. The public API and deployed behavior stay
unchanged.

### Existing prototype checks

Use the existing source transport and binder and reuse scoped identity and
trust semantics where applicable. [The current open graph read](../../memorii/memorii/core/provider/open_graph_read.py)
exposes scoped source projections and exact evidence, with a narrower reply
than this component needs. Use an injected fixture reader to prove the
contract. A future integrated reader needs to demonstrate completeness,
richer origin and authority data, and common snapshot semantics for both
queries before it can replace the fixture. No production route is altered.

1. **Extraction and grounding.** Measure exact spans, entity typing,
   directed roles, attribution, event state, time, and exact citations.
   Exercise open labels, repeated names, punctuation and bilingual notes.
2. **Identity and reader.** Feed labeled source candidates to a fixed
   snapshot. Assert correct IDs, ambiguous and new identities, absence
   versus incomplete reads, and scope/expiry rejection. Inspect the
   actual keys and how many graph calls each case made.
3. **Belief and proposal.** Feed labeled resolved candidates and versioned
   read replies. Cover independent corroboration, copied reports, dispute,
   authority and temporal boundaries, correction versus negation, and
   permitted versus withheld inference. Compare evidence IDs, disposition,
   and both projected and prior belief.
4. **Direct class sequence.** Run the same case sequence in English and
   Spanish with controlled provider responses and the fixture reader.
   Score complete proposals and unresolved items. A fixture consumer
   checks that stale or repeated results cannot be applied again.

Label fixtures before running. Use disjoint training and validation
families, including distinct subjects and scenarios. Prompt tuning uses
training only. Existing direct extraction runs remain useful regressions,
with no sealed-set or live harness run needed for this design.
