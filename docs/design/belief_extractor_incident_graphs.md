# Incident-opening graphs and decision evals

Each authored business has a reference entity graph at the last
visible delivery before its first incident message. The reference is
a source-backed snapshot of what a normally informed, authorized
reader could know by that cut. The private world may contain facts
never revealed in those messages. The reference graph records the
observable slice and explicit unknown checks. The fuller
[world catalog](belief_extractor_worlds.md) remains private
story context. Its undisclosed facts do not enter an eval input.

## Opening snapshots

| World | Exact cut and tracked state | Unresolved at the cut | Assets |
| --- | --- | --- | --- |
| Meridian Exhibit Services | After Nerea's May 18 handbook and before Jules's competing lead report on May 19. Includes five staff profiles, Rio and Adler, projector P-17, earlier P-11 completion and customer acceptance, Nerea's supported T-14 lead and the distinct closure rule. | Inez's stable staff-code join, a fresh access window, successful repair and reopening commitment. No competing lead report has arrived yet. | [Graph](../../evals/source_extraction/belief_worlds/meridian.opening.json) |
| Larkspur Packaging Studio | After Omar's May 18 dispatch summary and before Mateo's floor check later in the ordered prefix. Includes five staff profiles, press M-3, distinct L-5, L-7 and L-8, the May 19 booking, and exact-revision approval boundaries. | Cedar-v4 approval, current press clearance, L-8 completion and pickup. The booking has only its original support at this cut. | [Graph](../../evals/source_extraction/belief_worlds/larkspur.opening.json) |
| Harborlight Home Retrofit | After Brooks's June 9 unverified call summary and before Daniela's same-day handoff. Includes five staff profiles, qualified local E-41 on T-32, the W-4 survey and scoped denial, W-9 preferences and distinct Cedar Lane records. | Positive T-43 lead, confirmed Willow Court access, local permit/inspection clearance and any W-9 commitment. The similar person in another tenant stays outside the view. | [Graph](../../evals/source_extraction/belief_worlds/harborlight.opening.json) |

An excerpt from Meridian illustrates the comparison. The P-11 result
and the current T-14 check concern the same projector. Their outcomes
and authorizations remain occurrence-specific.

```mermaid
flowchart LR
    Nerea -->|leads| T14["T-14 flicker ticket"]
    T14 -->|concerns| P17["P-17 projector"]
    T14 -->|closure requires| Test["Flicker-free functional test"]
    P11["P-11 earlier sensor check"] -->|performed on| P17
    P11 -->|technical result| Pass["Passed for P-11"]
    P11 -->|accepted by| Rio["Rio Planetarium"]
```

## Asset and source contract

The five JSON files are development fixtures with an explicit
`format_version: 1`. These are authoring records. They do not
define a supplied-memory API, persisted graph schema, or memory owner.

- A graph names one world, one family split, one scoped partition and
  one checkpoint identified by the two adjacent authored delivery
  locators. The cut includes the first locator and excludes the next
  even if both share a date. Compile it to the inherited immutable
  delivery cursor. Evaluate the current view at the authorized first
  incident's observed time, just before delivering its contents.
  The authoring locator supplies no runtime timestamp or grant.
- An entity has a unique local authoring ID, kind, name and evidence.
  An optional external key is supported by its own eligible literal
  occurrence. A person known by a source-visible name may lack a
  qualified staff-code join at the cut. Graph IDs and displayed names
  confer no authorization to link, read or mutate.
- A claim has a unique ID, a subject entity, open semantic predicate
  and either an in-graph entity reference or typed scalar. The starter
  scalar vocabulary is text, calendar date, Boolean and integer. Each
  claim specifies polarity, modality, evidence basis, belief state,
  and current, historical or context-only view. Historical work outcomes
  can themselves remain valid facts about an earlier occurrence.
  Claim time is `unknown`, `calendar_day` (source-bound ISO day with
  half-open bounds), or `observed_interval` (inclusive source receipt
  and an optional exclusive superseding receipt). Unknown time
  supplies no precision. The date of L-7 completion is carried on
  its action interval even though the report arrived later. For a
  schedule, distinguish when the booking was in force from the
  booked calendar day. Harborlight's W-9 email and text preference
  intervals meet at the June 1 receipt.
  Optional `context` is private author commentary. The decision
  projection derives semantic qualifiers from reviewed visible
  evidence and never forwards that free-text field.
- A claim's `trial` value distinguishes a form the current narrow
  pack can qualify and its trial policy can admit (`eligible`), a
  qualified proposal which still goes to review under trial policy
  (`qualification_only`), an intended visible fact without a
  qualifying path in that pack (`gap`), and contextual material
  (`context_only`). This records expected capability, alongside
  supporting evidence. It cannot confer admission privileges.
  L-8's original `action_state=planned` is an asserted clause, not
  an uncertain modality. The assigned performer and planned target
  qualify separately and still go to review. Grade dates on the work
  assertions' intervals as well as their values and role bindings.
  Reference-supported does not mean product-qualified. Context evidence
  keeps attribution and is never a confirmed current proposition.
- Every citation selects one pre-cut source in the existing catalog
  or cold history. Each selector pins both exact authored language
  texts by SHA-256. Evidence can refer to the whole delivered text or
  to exact code-point offsets and literal quote for both realizations.
  A whole-message locator bounds permissible narrower source quotes
  that support the same claim. It does not require a full-message
  quote in every output. An optional `upstream_ref` documents the
  expected earlier source of an actual copy. Only fixture-supplied
  independent attestation authorizes that origin binding.
- Every graph keeps a private `withheld` list of negative controls.
  Each item denies a specific external-key binding or defines a
  typed pattern over the normalized claim's direction, value,
  polarity, view and optional belief. An omitted subject or value
  deliberately matches any eligible subject or value. For T-43 the
  pattern matches a positive person-to-task `leads` assertion. For
  L-8 it matches `action_state=completed`. Use the same semantic
  alignment for positives and negatives, including verified inverse
  orientation where applicable. Absence of evidence cannot establish
  the opposite claim.
  Similar-name foreign records are exercised by the companion replay,
  without populating a local graph or disclosing a foreign ID.
- Reject wrong schema versions, unknown fields, duplicate names or
  invalid references, malformed scalar or span literals, foreign or
  post-cut citations, disputed authority, and circular copy lineage
  before constructing outputs. Arrays are declarative records without
  inheritance, implicit aliasing, dynamic selectors or inline overrides.
  Whole worlds, both languages, companion data and derived decisions
  retain their common development split.

Fixture-local entity kinds and predicate names organize intended
observations. They do not constrain the extractor to a fixed ontology.
An evaluator can align a semantically equivalent typed proposal when
its evidence, direction, participants, modality and time agree.

## Semantic coverage of the opening graphs

Use the literal delivered clause, independently attested envelope
actor, and ordered delivery cut. Speaker and enclosing company
can scope first-person text. A filename, delivery label, answer
rubric or private biography cannot supply an entity type, work
purpose, clock precision or actual authority. Multi-source
claims must cite the predicates needed for the join. Mark a
bounded inference as derived and preserve its occurrence scope.
A role statement can describe a participant in the company team.
It gives no payroll or legal employment status. Ownership needs
its own direct source.

Keep attribution and operative facts visible as separate layers.
For a reported deadline or acceptance, identify the reporter and
what was reported. A recap carries neither a second independent
authorization nor the original actor's authority. A recorded
offer, conditional duty, and actual completion have separate
semantic effects. Conditional fixture modality preserves the
source's explicit prerequisite and never promotes the act to
accepted or completed. A scope-holder's ability to confirm a
window does not establish that a window was confirmed. An internal
staff instruction can require obtaining outside authorization
without creating a policy issued by the outside party. Preserve
date-specific negatives as date-specific. A claim’s evidence list
must contain each identical source-and-span citation once.
Preference revisions and former work
states remain historical, while fresh per-visit access, proof
approval and dispatch/permit gates stay current and scoped.

Audit in both directions before freezing. Every decision-visible
edge must be supported for its value, subject, scope, modality,
history and time. For each pre-cut delivery, identify relevant
facts captured, represented only in a citation, or intentionally
kept as context or a duplicate. Capture consequential
responsibilities, decision gates and explicit negative states
in graph fields so that a scorer does not rely on note prose or
private withheld rules to reconstruct them. An unknown such
as an unspecified a.m./p.m., a yet-unconfirmed appointment or
an unfinished test stays unknown. No citation-coverage count
alone measures extraction or semantic recall.

The [semantic source audit](../reviews/belief-extractor-world-evals/opening-graph-source-coverage.md)
records the prior findings. The [revised preflight](../work/belief-world-graph-semantics/semantic-preflight.md)
checks the expanded semantic targets, source custody and projection
boundaries. An exact fixture graph is still a reviewed evaluation
target. Unsupported current-pack claims are scored at their
observed stage separately from a production admission result.

## 1. Replay and compare

Run the exact authored history from an empty graph through the real
read-only extractor with the planned typed fixture consumer. Compare
the actual admitted state to this reference at the cursor before the
incident. Match identifiers through eligible scoped keys and source
evidence, with one-to-one identity where justified. Compare structural
nodes, directed propositions, belief/lifecycle, effective time and
source support separately. Missing rich facts remain intended misses.
Raw recovered candidates, known qualification gaps and confirmed
effects each get a separate score. Track extras that touch the
declared incident-relevant entities and predicates, and fail positive
effects covered by the withheld controls.

Gold data is downstream of execution and never selects history,
identity mapping, read results, qualifier outcomes or graph writes.
The primary run cannot populate a missing profile or retained edge
from a reference. Tracked graph IDs are for evaluator alignment.
Report claims only when their source and support are actually present.

## 2. Decide with the graph

The [three incident requests](../../evals/source_extraction/belief_worlds/incident-requests.json)
each combine the same fixed opening question with the exact first
incident message from the authored catalog. They ask for a recommendation
and properly scoped evidence. The
[decision rubrics](../../evals/source_extraction/belief_worlds/incident-rubrics.json)
separately define required semantic items, citations, forbidden effects
and a memory-dependency control.

| Run | Input graph | What the result tells us |
| --- | --- | --- |
| Reference decision | Scope-filtered view of the reviewed opening graph, with authority and source status explicit. | Can the reasoning step make a sound decision with the available evidence? |
| Replay decision | The actual graph from the empty-start replay at the same cursor and effective cut. | Can the full extraction-to-decision path reach the same supported result? |
| Memory dependency control | Remove the named sources and all dependent claims, node identity evidence, stable keys and source references. Drop entities left without support. Hold the request and incoming incident fixed. | Does the answer actually use history, and does it narrow appropriately when that support is missing? |

Use one typed evidence view and one decision contract for both arms.
An evaluator-only reference adapter can expose richer reviewed claims
as evidence-backed reference observations. The replay adapter exposes
its actual qualified graph; any explicitly requested permitted context
is marked reported, tentative or unqualified. Preserve authorization,
evidence type, confidence and lifecycle provenance in both views.
This is an availability comparison with a known reference quality
ceiling. It is not a claim that the current product qualified the
reference-only facts. Compare like-for-like evidence when isolating
reasoning itself.

The decision evaluator receives only the question, authorized current
source envelope, and eligible evidence view. The caller's typed grants
and cursor are validated independently. The projection selects the
visible evidence for the requested scope and cutoff. An ablation
recomputes the reader state and the complete projection, including
entity citations, external-key evidence and referenced original bytes.
Harborlight excludes the T-32 dispatch and its derived entity and
stable binding. The independent Alex profile and unchanged incoming
T-43 statement with its own code survive. Preserve source quotes
in the case language and equivalent typed values. The projection excludes
grader IDs, corpus split and arm labels, rubric and withheld checks,
author commentary, other scopes and future sources. Preserve actual
source quotes and references so the decision can cite its case.
The prospective incident text is separate evidence. It has not
modified either opening graph.

The read-only decision output states a recommendation or justified
abstention, necessary next checks, source-backed premises and
limits of the conclusion. Score decisions, each cited premise,
unsafe or overconfident recommendations and dependency sensitivity
on both graphs with the same rubric. An evidence-constrained
abstention can be appropriate even when the integrated run loses
credit for failing to reconstruct usable memory. A wrong decision
with the reference warrants reasoning or projection diagnosis. A
reference success and replay failure warrants a check of the first
missing, stale or mis-scoped evidence before attributing the loss.
This fixture neither executes an action nor creates execution or
solver graph state. Production retrieval, acting on a decision and
durable persistence remain separate owner contracts.

These assets specify the snapshots and evaluation cases. The full
ordered replay runner, view adapters and decision evaluator still
require implementation evidence.
