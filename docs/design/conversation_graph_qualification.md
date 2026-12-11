# Qualifying graph updates from conversation

## Objective

From a message and an authorized read-only graph interface, propose the
graph updates the message supports and show the original evidence for
each update. The updater retains authority to apply proposals. The first
implementation target is the direct-class Mac replay and incremental
forks. Vineyard exercises the workflow. Independent English and Spanish
examples exercise the same rules with different people, work, wording,
and identifiers. This design does not change durable storage, Hermes,
release certification, or the original equipment record path.

## What Vineyard showed

The opening graph retained only the relationship between E-41 and its
job card. The old scorer initialized its fact matches to an empty list.
The report's 0/38 therefore combined a real reconstruction gap with a
scorer incapable of recognizing a newly recovered fact.

| Evidence across 38 opening facts | Live Luna | Stanza fallback |
| --- | ---: | ---: |
| No proposal overlapping the fact's cited source text | 18 | 30 |
| Only unverified proposal overlap | 17 | 5 |
| Overlap with the admitted service-ticket citation, without the matching typed fact | 3 | 3 |

Overlap locates the stage for inspection. It is not semantic correctness.
All 57 ordinary opening Luna relationships stayed unverified. Its 25
other rejected members failed source binding. Luna cited the new 2 p.m.
booking time, but its separate `supersedes` candidate pointed at a time
instead of the old revision. It mentioned fleet locations and equipment
classes without proposing the counts, and it did not propose the two
explicit release denials. The current open-graph adapter allows only ISO
date literals. The graph's belief value contract supports dates and
labels, and its qualification pack covers a small calibration grammar.
There is no single prompt or qualification error behind all 38 misses.

## Requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| CQ-01 | Keep Luna first and the selected Stanza fallback. Preserve open labels and show candidate, binding, qualification, resolution, and admitted effects independently. | One controlled reply, one native fallback, and one fresh live arm exercise the same direct class. Report actual dispatch bounds and producer routes. |
| CQ-02 | Bind claims to exact source spans, source version, scope, original origin, and the relevant speaker/subject relationship. Separate identity from display names and from semantic qualification. | Cross-scope names, two people with the same badge claim, false speaker binding, and quoted forwards produce no improper merge or corroboration. |
| CQ-03 | Independently prove typed values, roles, polarity, modality, and time for supported assertions. Retain unsupported meaning as candidate data. | Positive/negative pairs include numeric quantities, units, unknown values, embedded questions, conditional assignments, negation, and contradictory statements with the same entity spans. |
| CQ-04 | Separate observed statements, revisions, attributed evidence, and derived facts. | A revised booking preserves the original time and changes only its authorized revision. A forwarded report adds no evidence origin. An unrelated schedule and clearance remain unaffected. |
| CQ-05 | Score the expected graph independently of runtime, with coverage and failure reasons at each stage. | Score every opening fact as matched, missing, incorrect, or explicitly unscored with a reason. Mutation of a value, basis, cite, source, scope, or time must change the relevant result. |

## Authority chain

1. The host constructs `SourceMessage` and supplies the exact message
   receipt, access scope, observed clock, actor, source class, and original
   occurrence. It may supply independently authenticated identity facts
   such as actor membership or an issued badge. A channel name in message
   text and a self-asserted badge cannot supply those facts. In the eval,
   any public enrollment is fixture input with its own provenance and
   diff, separate from the expected graph.
2. The normal `BeliefAwareEntityExtractor.extract` entrypoint checks
   source processing and the provider's existing egress permission.
   Luna proposes typed graph members through the existing adapter. The
   fallback contract stays intact, including after three definite
   retryable failures and the existing treatment of unknown completion.
   Selected Stanza syntax can also be used locally after a successful
   Luna response. Report this as local validation, separately from
   fallback. The analyzer is lazy and reused in-process.
3. Binding maps every required subject, predicate cue, literal, value,
   attributed speaker, and time component to exact source offsets.
   Producers may nominate a different analysis or label. Those are
   hypotheses. The verifier reconstructs the supported roles and meaning
   from source-bound evidence and a pre-enrolled fact family. Producer
   predicate labels and confidence scores are never verifier input
   authority. Both producers can share the same local syntax analysis.
   Independence here means the verifier checks its obligations without
   using the producer's proposed answer as proof, rather than statistical
   independence from a parser. Conflicting or ambiguous analysis remains
   unresolved. An optional separate model can expand proposal coverage or
   rank cases for review. Its agreement supplies no admission authority.
4. Resolver queries the existing authorized, scoped `EntityBeliefReader`
   at one snapshot. Identity uses a verified identifier within its
   namespace or an independently grounded alias. A tenant string, a
   pronoun, and matching display names are insufficient. Self-description
   can be represented as a source-attributed candidate while the identity
   remains unresolved. No repeated self-assertion can bootstrap the same
   person ID for two actors.
5. The assessor checks independent source eligibility for the predicate
   and effect. The direct class returns proposals with the allowed
   disposition, exact cited evidence, reasons and prior comparisons.
   The existing replay consumer rechecks source, authenticated facts,
   snapshot, resolved target and policy. It applies accepted effects,
   retains source history, and deduplicates source-version retries. If
   one update needs a stale or unavailable read, withhold that update;
   independent effects retain their current behavior.

For the direct prototype the qualifier creates an in-process proof
attached to the trusted source stage. It binds the immutable source
envelope, selected proof/profile digest, exact enclosing and role/value
spans, normalized typed roles, polarity, modality and time. Before
applying an effect, the consumer compares these fields and the proposed
effect against the trusted stage from the same extraction and the exact
scoped read audit. Lost stage, changed proof profile, changed value or
bindings, and stale read require re-extraction under the current grant.
A caller-supplied assertion of `qualified` supplies no proof.

The complete identity key is `(scope, issuer namespace, normalized ID)`.
The host's versioned, scope-authorized enrollment adjunct supplies any
authenticated actor-to-person, actor-to-organization or badge binding,
with its issuer, evidence, version, and first-known time. The reader
may return it only at a compatible knowledge cut. An approved proof
family supplies the source document's identifier namespace through
caller configuration, free of model type guesses. Propagate the tuple
through reader lookup, audit, provisional and canonical ID derivation,
adoption, and scorer comparison. A legacy untyped key can be used only
through an explicitly enrolled alias or migration mapping in the same
scope. Otherwise hold the new join for review. Mutate tests to cover
the same ID from two issuers in one scope, a public binding visible only
after the cut, and changing gold while holding every input byte fixed.

## Supported evidence and extension boundaries

Use a bounded set of independently reviewable evidence checks for the
first iteration. English and Spanish packs supply lexical cues and
normalization conventions. The core sees syntax relations and typed
values, with no asset, business, custodian, or expected eval IDs.
The pack can add paraphrases using only training material. Unknown
entity types and predicates can remain open candidates. A language pack
cannot grant a source, actor, scope, canonical identity or write permission.

| Family | Minimum proof for a qualified effect | Vineyard contrast and expected treatment |
| --- | --- | --- |
| Identity and literal attributes | Independently justified scoped identity. A complete assertion binds the literal value to that subject and property. Preserve the raw spelling and normalized representation. | Badge and radio handle need authenticated actor-to-person binding or trusted identity evidence. An equipment description may attach to an unambiguous asset tag. Company-level facts stated as `we` need authorized company-role context or a separate grounded mention. |
| Quantities and requirements | Exact amount, unit, scope and time where expressed. Represent exact, approximate and ranged values distinctly. Units and role must come from the clause. Preserve policy or preference modality. | Fleet count, employee count, delivery rates, deposit and supplier terms are different kinds of fact. `About 26 stops a week` remains approximate. Two counts do not establish a company total without an explicit qualified computation. |
| Temporal and revision assertions | Bind booking/asset, time expression, named revision and authority. Effective time and observation time remain separate. A time can be retained at source precision. Normalize to an instant only with uniquely resolved calendar, zone and clock. Apply revision replacements only with an independently identified prior revision and complete read. | `2 p.m.` belongs to B-22 revision 2, `10 a.m.` to revision 1. A bare time cannot play the role of a prior revision. B-23 stays separate. False or missing current-revision proof leaves applicability unresolved. |
| Events, states, and denials | Bind subject, action or state, polarity, actor, target and any supported time. Separate offer, condition, plan, completed occurrence and current situation. Reconstruct discourse scope before accepting a subspan. | Walkaround completion does not complete the serial check. The staging offer stays conditional. Ellis's two denials refer to a time and card, rather than supplying a timeless negative. The later signed release retains the earlier status history. |
| Reports, beliefs, and derivations | Store the assertion's basis, the origin occurrence, and the applicable time. A copied origin contributes context only. Inference uses declared, independently qualified premises and rules, with explicit links. | The oily patch and the later dry hoses are separately observed. Neither proves what caused the patch. A deduced fleet total must cite the premises and arithmetic; the raw extraction stage cannot invent it. |

The first proof pack has three supported forms. A direct attribute binds
one identified subject to an explicitly named property and its literal
value. A direct measurement adds one exact amount and explicit unit or
counted noun to the same form. A direct denial binds the same roles plus
an unambiguous negator in the closed assertion. The locale declaration
enumerates admitted cue sequences and literal representations for each
form. It has no inherited wildcard, nesting, alias-to-identity grant, or
undeclared modality. Duplicate forms with different meanings, unbound
subjects, competing cues, multi-clause scope and numeric range attachment
stay in review for this slice. Validate the containing clause or
recognized discourse block so an extract from a question, quote, draft,
as-if example, conditional, or locally repudiated assertion cannot be
promoted as an asserted fact. An eligible direct assertion that opposes
an existing belief stays qualified and can open a dispute through the
existing assessor. A bare exact quote or a broad match inside a source
is insufficient. A clause boundary the verifier cannot establish remains
unresolved. Extend only after an independent contrast set exercises true
paraphrases and adjacent false positives for the same family. General
coreference, loose discourse continuations and cross-message premises
remain candidates until their dedicated proof checks exist.

Each declaration has a language tag, one of the three proof forms, a
predicate, one subject role, one value role, exact cue sequences, and a
literal contract. The measurement form additionally declares valid
units or counted nouns. The denial form adds an explicit scoped negator.
Only exact labels and exact integers with a declared unit are admitted
in this slice. A declaration cannot match a subject role by dropping a
negator, qualifier, or modality cue. Unknown declaration fields, duplicate
form/meaning identities and profile version mismatches fail closed. For
example an independently identified equipment item could be described as
`EQ-12 has a maximum load of 200 kg` or
`EQ-12 admite una carga máxima de 200 kg`. `Around 200 kg`, a negated
sentence, and a forward do not
satisfy the exact positive measurement form. Denials need their own
declared role/value proof.

For these three forms the local qualification lane enumerates proof
opportunities directly from authorized source text and its selected
language analysis, including when no producer nominates the fact. This
addresses the current Luna literal restriction and Stanza's filter of
non-entity proposal objects. Record direct local discoveries separately
from model and fallback proposer hits. All three use the same typed
evidence requirements. A correct, wrong, or absent hint cannot change
what the independent evidence proves. Later booking and event proofs
must declare whether they can nominate from source or require a hint.
Outcomes for accepted empty or partial Luna, denied egress, missing
credentials, and uncertain completion retain the current dispatch and
fallback rules. Local proof can still run when source processing is
currently authorized and the exact language analysis is available. That
creates a partial result with the original producer or transport outcome
and zero extra provider attempts. Missing processing authority or local
analysis cannot yield a qualified effect. Existing record forms govern
the signed artifact path independently of this conversational extension.

No type is inferred from which arm ran. Use the existing source/relationship
contracts where they can preserve meaning. Add explicit in-process literal
variants only for a demonstrated family, with exact source span and a
lossless, strict JSON round trip. Old dates and labels keep their meaning.
For normalized clock values, missing year or zone remains partial unless
independently authenticated calendar context and a predeclared date policy
give exactly one valid instant. A fixture may publish calendar authority
as a separate, versioned input. It may not copy the expected timestamp.
Revision effects must preserve old values and version citations. A booking
record on its own cannot clear a machine or consummate delivery.

Treat observation of a time on the named revision and changing which
revision is current as separate effects. First retain the exact value
and source precision against the scoped booking and named revision.
For replacement, require the declared single-value current-revision slot,
same complete booking key, complete known-at and effective-time read,
the exact applicable old proposition/version, and an authorized
correction. Atomic admission of the replacement makes the successor
applicable and retires the old pointer while preserving its evidence and
times. If the statement names a stale predecessor, withhold the pointer
change. A separately supported observation of a new revision remains
independently eligible. Verify this with a real intervening revision in
the learned prefix and a retry of the immutable correction.

The prototype's existing `has_worked_on` inference remains the sole
supported inference proposal. Its inferred evidence remains contextual
for factual admission. Fleet
arithmetic and other new derivations are scorer diagnostics or review
candidates until a separate contract authorizes their premises, lineage
and disposition. Rule implementation must never use author-only truth.

## Scoring contract

Maintain two axes, typed coverage and behavior. The scorer freezes a
supported and deferred slice before running. The 38 expected opening
facts stay in the denominator. Per execution key record one terminal
availability and reason, one expected-effect verdict, and any forbidden
effects. For each fact distinguish absent nomination, unavailable raw
proposal evidence, binding rejection, semantic unverified/rejected,
identity or context unresolved, policy/consumer withholding, and
missing or incorrect admitted effect. A safe withhold for a deferred
claim still leaves its intended-effect miss visible. Supported controlled
positives must pass. Forbidden admitted effects fail at every recall
level. Live reports publish measured coverage without adopting a new
global threshold.
Exact matches compare subject namespace and ID, predicate, directed
roles, typed value, unit, modality, polarity, applicable time and basis.
They must use an eligible original occurrence and exact cited text. A
schedule value with unresolved supersession can earn a value-only
diagnostic without passing the full version claim. A mention, near quote,
or partly correct edge earns a diagnostic only. Absent scorer support
appears as `unscored` with its own count. The scorer never sends labels
or reference IDs into extraction, qualification, or the reader.

The same learned prefix, timestamp and expected view apply to both forks
of each arm. Score adding the right effects, preservation of existing
facts and historical versions, and required unknowns. A no-op caused by
provider failure cannot pass the question's negative contract without
complete required local evidence and honest source diagnostics. Compare
Luna and Stanza on the same scope and sources, publish the graph differences,
and track changes to selection, runtime and fixture digests.

Use a supported matched contrast and a separate carry-forward control
on the committed-to-eval prototype graph. In the second, hold the later
message bytes and digest fixed. Vary or omit only an earlier eligible
observation about one scoped booking or asset. The valid later update
must reference the actual earlier scoped ID or version. The alternate
must link differently or withhold for the expected missing evidence.
A wrong-target mutation and a no-later-read mutation must both fail.
An absolute opening score stays separate from the local verdict when a
branch is missing its prerequisite.

## Alternatives and implementation order

Broad prompt changes would improve nomination but cannot establish source
authority, corroboration or identity. Whole-message record templates are
effective for enrolled artifacts and too rigid for normal conversation.
A second model verifier may offer broader semantics but repeats the
unsupported authority problem and changes cost and provider behavior.
The selected design combines open proposal coverage with small,
independent proof families and explicit review outcomes. Evidence of both
recoverable exact fields and ambiguous ones makes it feasible to stage.

1. **Make coverage observable.** Independently label evidence roles for
   all 38 facts. Fix scorer semantics with mutations at each boundary.
   Keep the prior report available to run through the new scorer.
2. **Single-message slice.** Implement public identity binding, literal
   quantities and exact claims for supported source roles. Prove a strict
   typed positive and negative pair outside Vineyard for every family
   with correct, incorrect, and absent producer hints. Tune language
   forms only on training families. Keep each business family with all
   translations, paraphrases, and branches in one split. Vineyard is
   an audited development case. Freeze before fresh bilingual validation
   and keep the sealed test separate.
3. **Threaded claims.** Qualify revision transitions, negation, completion
   and reported beliefs using typed roles, original origins, and the
   scoped snapshot. Preserve earlier evidence and unknowns. Score
   prospective derivations independently while their later admission
   contract remains open.
4. **Direct verification.** Replay only the chosen world and branches
   through the direct class with real native Stanza and fresh live Luna.
   Keep a no-network control, record provider attempt bounds and wall
   time, and require both branches plus the negative cases to hold.
   Report opening coverage honestly before expanding to other worlds.

Each slice must be reversible by disabling the new opt-in profile or
restoring the prior eval scorer version. This prototype uses in-memory
state and does not migrate stores. Replay of an immutable envelope
is idempotent under the existing updater. Unsupported date forms,
late grants, ambiguous identity, stale views, and analyzer/provider
failure have explicit outcomes. Resource use remains one local analysis
per delivered source per arm and the existing provider attempt bounds.
