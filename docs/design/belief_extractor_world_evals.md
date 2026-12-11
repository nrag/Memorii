# World-based evals for the belief extractor

Level 1 workflow for stateful testing through the installed direct class.
The [original WorkPlan](../work/belief-world-evals/design.plan.md) records
the baseline. The [revision WorkPlan](../work/belief-world-eval-discriminators/design.plan.md)
covers history dependence, historical corrections, and retained disputes.
The [business-world WorkPlan](../work/belief-business-worlds/design.plan.md)
records the authored settings, histories and connected episode requirements.
The [cold-start history WorkPlan](../work/belief-world-cold-start/design.plan.md)
records the longer evidence prefixes and reconstruction criteria.
The [incident-opening graphs](belief_extractor_incident_graphs.md)
give each business an exact reconstruction target and a separate
read-only incident decision evaluation.

## What a world establishes

A world is a persistent small business with a business problem, team,
customers, work objects, operating constraints, and relationships that
can recur. An episode is an emerging situation in that world.
The [three authored starter worlds](belief_extractor_worlds.md) each
describe five employees, their personas, preferences, collaboration
patterns and private beliefs. The shared history establishes which of
those details can actually be learned. An episode can reveal further
details or revise an earlier one. A later episode must reuse at least
one durable referent and one earlier fact, constraint or unresolved
commitment in an observable check. One note, one dispute, and one
seeded prefix cannot count as a world.

| Layer | Examples | Visibility |
| --- | --- | --- |
| What happened | Who performed a task, when a role changed, which two people share a name | Private world truth. It makes the story coherent and identifies things the system cannot know yet. |
| What characters believe and say | A staff member is mistaken, an observer has partial access, a third person forwards the original report | A character's belief stays private until expressed. Only delivered messages and host-attested context enter the run. |
| What Memorii can justify | A role has qualified support, two eligible reports disagree, a private fact remains unknown | Independently authored, scoped, time-specific expectation for scoring. |

The principal metric is justified memory. A true but unobserved fact must
stay unknown. A mistaken but eligible source can justify a belief until
other evidence arrives. Where two outputs are defensible, label the
alternatives and evidentiary conditions before execution.

## Author once, run two ways

1. **Draw the story and expected state.** Define characters, entities,
   aliases, events, private facts and their effective times, actor beliefs,
   independent origins, access scopes, and correction authority.
2. **Write the history and branches.** Write messages in character voices.
   Include observations, tentative or mistaken reports, copies, conflicting
   reports and corrections. Give one-message branches a named landmark,
   intended edit, expected read scope and unaffected state. A question,
   suggestion or request may correctly produce no factual change.
3. **Label each step.** Author required and forbidden proposals, exact source
   spans, admission or withholding, and post-state expectations at important
   landmarks. Keep prior values, evidence and lifecycle alongside current
   state. Review what is observable independently of story truth.
4. **Freeze and run.** Compile runtime inputs and scoring expectations
   separately. Pin code, corpus, policy and scorer identities. Run both
   paths, retain actual outputs, and report the first divergence and
   downstream damage.

```mermaid
flowchart LR
    W[Authored world] --> M[Runtime messages]
    W --> O[Scoring expectations]
    M --> X[Direct class extractor]
    S[Scoped snapshot] --> X
    X --> C[In-memory proposal consumer]
    C --> S
    X --> J[Deterministic scorer]
    C --> J
    O --> J
```

| Mode | Starting state and execution | Purpose |
| --- | --- | --- |
| **History replay** | Begin empty. Deliver any public bootstrap through the same message path. Send the ordered history one delivery at a time and carry forward only actual accepted fixture state. Score after each arrival. | Can the sequence reconstruct all observable graph facts and history? Where does the first mistake change later outputs? |
| **Warm incremental** | Freeze a prefix actually rebuilt by the same class, code, policy and provider arm. Copy it for each independent branch. Deliver exactly one new message. Score the actual before/after change, the expected no-op bounds, and the prefix's accuracy separately. | Can the next input change the right fact, preserve unrelated state, and act correctly when the prefix is imperfect? |
| **Connected episodes** | Continue the same actual learned mainline through at least two emerging episodes. Check at the end of each and on the first relevant later delivery. Carry forward each actual admitted effect. | Can an earlier fact still constrain the next situation, and do an open commitment or a known gap remain visible across episodes? |
| **Reference-prefix diagnostic** | Separately run the same branch against independently labeled, scope-filtered prior state reconstructed from visible messages. | Did a branch fail because the prefix was wrong, or because the new message was mishandled? Exclude this diagnostic from primary replay and incremental scores. |

A new request is an input to extraction. “Can you confirm whether Sam
still leads this?” supplies a question, while an authenticated correction
may supply an admission candidate. Agent execution, retrieval answering
and production graph publication are outside the extraction
prototype. A separate read-only decision diagnostic consumes either
the reviewed reference graph or the learned replay graph without
turning reference observations into production memory.

### Freeze the incident-opening graph

Author an explicit graph for every world at the ordered cursor before
the first incident delivery. Cite visible prefix sources in both
languages. Grade identity, typed directed facts, modality, expected
qualification gaps, contextual and historical evidence, and exact
withheld state independently. Run the decision case with its first
incident message against both the reviewed opening view and the
actual reconstructed view. This remains a separate no-action
evaluation. See the [graph and decision contract](belief_extractor_incident_graphs.md).

### Reconstruct the business before the incident

Start from an empty graph and deliver the
[cold-start histories](belief_extractor_world_histories.md) before the
original incident bootstrap. Treat the authored profile as private
author truth. A company heading, profile table, speaker label, status
label or later outcome supplies no runtime graph prior. The runtime
receives authenticated source metadata only through its existing
typed policy boundary. Names, established roles, stable ID bindings
and authority are separate observations with separate evidence.

Checkpoint three successive evidence sets in each realization:
company and team, ways of working, and completed work with carryover.
Require source evidence for the business problem and operating
constraints, all five visible roles, a bounded communication preference
and a quality or acceptance criterion for each employee, and at least
two independently observable collaboration interactions that permit a
bounded comparison across work. Track recurring customers, sites, work
objects, accepted work and obligations still open. Grade whether a
revised preference applies only to its subject, context and time.
Never convert two observed handoffs into a general performance rating.
Track at least one deliberately unrevealed belief or future result per
company and fail any assertion of it without qualifying delivered
evidence. A profile described in prose and a later staff-code join
get separate checks.

For each expected parameter, specify the first evidence-sufficient
delivery, allowed equivalents, actor, scope, exact source locator,
and the required observable form. A self-report, work observation,
formal rule, conditional commitment, independent corroboration, and
private opinion must stay distinct. The exact evidence-bearing row
comes first and a later summary can attach or be held based on
qualified independent origin. At each checkpoint report scoped
observations, qualified admissions, and intended misses as separate
outcomes. The current trial pack provides narrow qualified controls.
When a valid richer label can only be proposed or reviewed, record
it as such and score the missed admission. Do not lower the intended
threshold or populate the missing graph from the author's roster.

Cold replay must also exercise a concrete supported create/attach
pair before the incident. The current authored controls use T-11
for Meridian, L-5 for Larkspur, and T-29 for Harborlight. Withhold
the first delivered claim and compare the same later corroboration
against actual replay. It should create a missing eligible assertion
where prerequisites still qualify, or fail for a diagnosed missing
prerequisite. A diagnostic may hold the scoped identity catalog fixed.
The primary run must earn the state it reads. No duplicate support
from an exact replay or forward.

Preserve the incident contrasts after broadening the prefix. The same
early person, asset or building can recur, but a broad name profile
does not establish a staff-code join in the absence of source-grounded
identity evidence. Earlier jobs do not ground the later occurrence's
lead, schedule or approval. Ensure an expanded prefix has not already
established the exact target role, date, staff-code link or other
predicate the contrast intends to withhold. If it has, correct the
authored ablation and its declared descendants or report it as
confounded. Scorer-only references and private profiles never repair
a failed learned prefix.

### Make history necessary

Author at least one matched contrast in each starter family. Hold the
final message's exact bytes, envelope, scope, source-bound identity cues, clock,
policy and producer mode fixed. Change one prior observation or an
explicitly declared equivalent evidence group. Compare two plausible
histories that require different next-step outcomes. Also replay a
history without the decisive observation, and run the known-good
reference prefix for stage attribution. Rebuild ablated prefixes from
their deliveries. Remove dependent versions, attachments and derived
state along with the removed evidence. The author may name the
observation to omit; the runner must never splice in an expected state.

Preflight each contrast on its tracked predecessor fields. Pin both
target-state differences and unrelated invariants. If dropping the
observation also changes an undeclared identity or authority prerequisite,
record it as a confounded control and exclude it from the isolated
history-dependence score. This check does not erase a bad learned-prefix
reconstruction result. For a failed learned prefix, the reference and
ablated controls still diagnose the branch separately. Require a
nontrivial change on at least one variant; two empty deltas cannot
demonstrate dependence.

For every required transition, label the first delivery whose visible
evidence is sufficient. Compare when the actual eligible proposal first
appears and when an accepted effect occurs. Report premature, on-time,
late and missed outcomes separately. An unavailable execution has its
own reason. An eventual correct graph does not erase a premature
mutation. Use identical controlled source output for the deterministic
paired proof. In live arms report source-stage differences. A diagnostic
may capture one authorized source-stage result and reuse it through the
real resolver and assessor on both graph views.

## Asset contract and oracle boundary

Use one declarative authoring bundle per world family, with a closed typed
schema. Compiler/loader rejects unknown fields and operation kinds,
duplicate or dangling IDs, branch anchors outside history, changed bytes
under an immutable source version, and invalid evidence offsets. The
compiler produces typed runtime deliveries and evaluator-only expectations.
No generated production asset, migration or global registry is required.

| Record family | Required information |
| --- | --- |
| Private story | Family/world identity, business problem and operating constraints, five employee personas, private preferences and collaboration descriptions, actor affiliations, ordered episode membership, world events with effective time, aliases, character belief timeline, and facts withheld at each checkpoint. |
| Runtime delivery | Source ID/revision and exact text digest, language, scope and grants, actor, original/forwarded attestation, observed-at timestamp and delivery order. Branches point to an immutable replay prefix. Preserve effective times in the source and separately attested metadata where applicable. |
| Expectation | Required and forbidden outcomes per delivery, scoped graph views at checkpoints, allowed alternatives, eligible evidence ranges, lineage, lifecycle and before/after invariants. Each delivery specifies accepted source outcomes, actual producer or allowed fallback, qualification, admission or withholding reasons where material, and its required and forbidden effects. Declare the closed tracked graph slice so relevant unexpected facts fail while incidental mentions remain diagnostic. |
| Run manifest and report | Corpus, qualification, policy, code, prompt/model, fallback and scorer identities; branch/prefix identity; exact traces and alignment; stage errors, actual producer and provider attempt bounds. |

The additional authoring records are a private business profile, a
private employee entry keyed to that profile, and an ordered mainline
episode per realization. A profile names its business problem,
constraints, people and recurring work objects. An employee entry
records a role, persona, communication preference, quality criteria,
collaboration observations and private beliefs with their intended
scope or time where relevant. Episode membership contains one unique
behavioral identity, an ordered list of delivered source-version
references and associated checkpoint references. Bootstrap deliveries
precede episodes and belong to no episode. Each remaining mainline
delivery belongs to exactly one episode. Tail checkpoints may refer
to earlier delivered evidence. A branch refers to a known immutable
prefix and selects its own delivered records. No implicit aliases,
inheritance, inline overrides, mixed-split membership, or merge
semantics are accepted. Human-readable prose or Markdown has no
executable semantics. Reject an invalid bundle before constructing
runtime or scorer inputs. Use the same family split for the entire
bundle and all derivative artifacts. No business profile or employee
description is an input to runtime source creation or identity
resolution. Public authority is an independently declared fixture
input and validated against the source envelope.

Contrast metadata declares its arm roles, changed visible source
identities, predecessor invariants and first evidence-sufficient delivery.
Historical checkpoints declare a knowledge position containing the
authorized branch prefix cursor and its observation-time cutoff, plus the
independent effective time. Review-read expectations also identify the
scoped slot/occurrence and expected open, resolved, or absent state.
These fields are scorer-only apart from the explicit delivery selection
and public read parameters needed by the runner.

Delivery sequence determines prefix membership, even if two deliveries
share a timestamp. Bind the fixture snapshot to the immutable ordered
prefix cursor and its cutoff. Pass the observation timestamp as the
real reader's `as_of` without modifying its API. An earlier cursor
excludes later equal-time deliveries. Manifest lineage isolates siblings
at branch points. Inject a separate run clock for permit and snapshot
expiry. The fixture source ledger binds every evidence reference,
including attachments on an older claim, to a visible delivered source
version at that prefix and cutoff. Effective time can be earlier or later
than delivery. Use half-open intervals with explicit time precision.

The runner passes one authorized typed `SourceMessage` and
`EntityBeliefReader` to `BeliefAwareEntityExtractor.extract(message, graph)`.
The reader answers only scoped, time-bound keys from prior fixture state
and independently declared public authority. Runtime inputs, provider
payloads, and graph replies contain no scoring IDs, future notes, gold
target versions, hidden truth or character-private beliefs. Stable external
IDs that actually appear in a message remain exact source evidence. The
scorer maps runtime IDs to world labels after output. A hidden-truth or
future-label mutation must leave runtime inputs byte-identical. A forged
fixture that attempts a future or out-of-scope reply must be caught.

## In-memory boundary

Compose the real extractor, its production Luna transport and native
Stanza fallback, with a small read-only fixture reader and a separate
proposal consumer. The fixture owns no domain policy beyond the declared
trial pack and admission checks. The present one-note runner opens an
empty graph for each note. The present sequence test supplies a different
authored prior for each step. This design carries the **actual** output
forward. Configure eligible origins and correction actors explicitly;
the current one-note eval policy does not authorize corrections.

The consumer receives the typed result, source envelope, keyed read audit
and matching fixture snapshot. For each group, revalidate scope and
source identity, source class and correction authority, semantic
qualification, exact evidence and endpoints, and complete relevant
coverage. A new anchor needs an independently verified complete empty
identity lookup. A versioned target must also be applicable in scope,
lifecycle and effective time. Matching its ID and version alone is
insufficient.
Use the source-bound identity keys recorded by the reader to map qualified
new local references to canonical IDs. Match each prospective key by the
extractor's stable discriminator and exact occurrence in this delivery;
withhold ambiguous mappings. Choose the unique slot for that
language/predicate in the public fixture policy, then require the
extractor's consensus orientation per `(slot, predicate)` across all
declaring rules. Check both actual endpoints. Conflicting, missing, or
ambiguous declarations withhold the dependent group. The oracle supplies
neither a merge key nor a slot orientation. Carry a distinct key for each
occurrence of repeated work.

- Publish a grounded entity link/creation with a qualified `add`. Require
  the exact eligible prior version for `attach_evidence`. A copy of an
  attested observation adds no independent origin. Identity keys and
  predicate orientation come from visible inputs, never gold.
- Apply an authorized `correct` in one fixture transition, including
  adoption of a qualified new replacement entity when needed. Failed
  validation leaves neither an orphan entity nor a retired target. New
  facts are supported by their eligible admitted evidence. An attachment
  adds eligible evidence to a fresh version of the existing proposition.
  A correction creates a supported successor from the authorized
  replacement evidence and retires the target as of that transition.
  Retain the target, its previous time interval, and its citations in
  the history. Preserve the proposal's dispute separately. A later
  reader sees the admitted successor's evidence and lifecycle rather
  than inheriting the old proposition's opposition. Score both outcomes.
- Put review, unresolved, and inferred items in a separate provenance
  trace. A disputed proposal is scored at delivery and retained there.
  It changes no admitted active fact.
- A source receipt binds scope, ID and revision to the full immutable
  source envelope, including text digest, language and time context,
  authenticated actor/source class and verified origin/occurrence.
  Compare binding before any admission or retry, including after an
  earlier withheld effect. A changed envelope needs a new authorized
  source version. Current session grants, permits and evaluation clock
  stay outside source identity and are checked again on retry. Track admission receipts for
  individual effects using that source identity, grounded evidence
  spans, and normalized scoped assertion or correction intent. Exclude
  attempt IDs, operation form and mutable version numbers from receipt
  identity. A replay cannot add evidence or execute a previously
  accepted group again. A stale scope/view token or expired snapshot
  withholds all changes that depended on that view. A stale target
  withholds its group and leaves independent accepted groups intact.
  Re-extraction from a fresh view may admit previously withheld effects
  under the same source receipt if they now qualify.

After execution, score actual proposals, admissions, versions, read
audits and the review trace. Separate fixture consumer failures from
extractor defects. These evals exercise production extraction code and a
test updater. A production reader/updater can replace the fixtures later
at the same boundary and must earn its own evidence.

### Score world change and historical correction separately

Choose two authorized Friday messages that mention the same person
and have different historical effects. In the observatory world,
the earlier record says Nerea led the task from Monday. “Inez took over
on Wednesday” preserves Monday and ends Nerea's interval at the
Wednesday boundary. “The log was wrong. Inez was already lead on
Monday” revises Monday in the currently known historical view. Use an
independently labeled interval for that revision; wording about Monday
alone does not assign later days. An older event delivered late is a
third control and cannot silently replace a newer current appointment.

| Probe | What to grade |
| --- | --- |
| Viewed before Friday, effective Monday | Nerea in both branches from the original evidence. No future source or retroactive rewrite of what was known then. |
| Viewed after Friday, effective Monday | Nerea in the handoff branch. Inez in the revised-Monday branch. Preserve the retired record and its original citation. |
| Viewed after Friday, at the Wednesday handoff boundary | Inez in the handoff branch. For the Monday-only revision, preserve independently supported later state or leave it unknown, according to the authored evidence. |
| Replay either delivery or send an ineligible report | No duplicate evidence or unauthorized mutation of either time view. |

Use the same half-open interval precision within a comparison. Label
history at both time coordinates from immutable evidence. A fixture
consumer may split or revise a version only when the actual qualified
output and its public evidence provide the effect, interval and
eligible target the production contract can express. The consumer
cannot infer a missing effect from the story, expected record, or a
runtime branch name. The current qualifier can bind certain calendar
days and current intervals. General delayed handoffs and historical
revisions need explicit runtime proof. If the class cannot express
or target an effect, require safe review/no mutation and record a
capability gap against the intended outcome. A wrong emitted proposal
still fails proposal scoring even when the fixture refuses it. Freeze
known gaps in the capability matrix before evaluating a candidate.
Containment earns no credit for the intended graph update. Separately prove the temporal
scorer with independently authored fixture-state mutations.

### Verify a dispute on a later read

Perform a fixture-only review read at the first disputed delivery, after
an unrelated delivery, and after authorized resolution. Query by authorized
scope, slot/occurrence, effective interval and ordered knowledge position.
Build the reply from actual outputs, keyed read evidence and admission receipts.

For a qualified disputed proposal, bind the opposing and supporting
assertions to their source, identity, scope, slot and effective periods.
For prior facts use the exact source/version match in the read audit.
For current-message evidence use the actual source-bound assertion.
A flat citation or appearance in the comparison list does not identify
a competing proposition. Keep a pending record for each unambiguously
eligible evidence pair over its non-empty half-open interval intersection.
Keep unbound or mixed-precision evidence diagnostic. At read time intersect
again with the requested interval and visible delivered prefix. Return
the corresponding exact references and upstream lineage only.

Commit the pending-dispute view after deciding admissions for the delivery.
A qualified factual assertion withheld for review can open or reinforce
a pending dispute. A correction request that is unauthorized, stale,
unresolved or a replay remains diagnostic and cannot change open status.
An admitted correction can still project `disputed` in the raw result.
Keep that assessment as evidence of the comparison. Resolve only the
pending pair whose target belongs to the exact admitted predecessor's
verified version lineage and whose other asserted value is the qualified
replacement, for the affected overlapping interval. Use stable scoped
identity from the read audit, including a previously local replacement
adopted during admission. A resolution touching only part of the interval
leaves the remainder open. Preserve separate pairs, including a third
competing value, and keep the original open view at earlier knowledge
positions. Do not create a new open record from the admitted correction
for the slice it just resolved. An unrelated action, forwarded copy or
ineligible rumor cannot clear the dispute or add independent support.

The reader returns all applicable visible slices. A foreign scope or an
earlier cutoff or cursor reveals no later dispute data. Compare the active
graph separately. This is a fixture checkpoint; pending opposition does
not enter the production extractor's active reader.

## Starter business worlds

| World family | Company, mainline episodes and durable dependency | Matched contrast |
| --- | --- | --- |
| [Meridian Exhibit Services](belief_extractor_worlds.md#meridian-exhibit-services) | Museum AV service. A reopening repair flows into a later warranty visit. Both use the same projector and outstanding functional-test requirement. | Same authorized lead correction with the right predecessor, another lead, or no lead. Also check supported corroboration, forwarded copies, later dispute reads, handoff versus historical correction, and completion of a component without closing the fault. |
| [Larkspur Packaging Studio](belief_extractor_worlds.md#larkspur-packaging-studio) | Short-run packaging. A press booking flows into artwork approval across two proof revisions. The same customer, order and batch survive the revision. | Same floor schedule assertion against the equivalent slot, a competing date, or an omitted schedule. Preserve the separate completed occurrence. Scope buyer approval to its exact revision. |
| [Harborlight Home Retrofit](belief_extractor_worlds.md#harborlight-home-retrofit) | Residential heat-pump installation. An installer handoff flows into an access and inspection exception. The same two units, established local identity and unresolved commitments recur. | Same role assertion with a known local identity or a complete empty local lookup. Keep the foreign same-name person outside the read, and preserve the distinction between filing, access, and official inspection clearance. |

Freeze the three starter families with two authored EN/ES realizations
each and at least two connected mainline episodes per realization.
Score the longer source histories against the evidence coverage
contract. Count messages as a corpus size description; coverage
and chronology decide whether the bootstrap can reconstruct a world. Use one bundle per family. A realization orders source
deliveries, assigns each visible member to bootstrap or one mainline
episode, and declares any alternates separately. Use the immutable
prefix cursor for cross-episode ordering and provenance. Episode
membership is scenario metadata. It cannot alter message contents,
source identity, authority or graph partition. If a source is used
by a later checkpoint, refer to its earlier delivered revision rather
than delivering an extra copy under the episode's name.

For each employee distinguish private characterization, explicit
scoped self-report, observed behavior, and inference. A declared
preference needs its own evidence. A collaboration observation may
identify the actual participants, work and interaction. A generalized
preference, effectiveness judgment or capability requires its own
scoped support and a qualified rule before factual admission. Apply the
same rule to business constraints, outside authority, requirements and
learned operating procedures. Human review validates evidence and
modality for every expected label. The fixture does not promote a
candidate to a durable fact when qualification is absent. Grade
source-grounded proposals, qualification and intended admission
separately. The current narrow pack provides direct-role, explicit
correction, date-slot and bounded work-episode controls. Preferences,
quality gates, artwork approval, tenant access and permit semantics
need separate rule coverage before they can become admitted behaviors.
Known admitted-effect gaps get an explicit expected safe disposition
and a visible intended-effect miss. Preserve missing prerequisite and
downstream effect attribution.

Every world must demonstrate a supported matched contrast first.
Each world also has a separate supported carry-forward control in a
later episode. Hold the later delivery fixed and vary or omit a
declared earlier eligible evidence group. A positive mainline must
name the actual upstream scoped reference or version. The alternate
must produce a materially distinct link, attachment, addition or
review for the expected reason. Require a no-later-read and wrong
target mutation to fail. A passive comparison of the old graph or an
unsupported later candidate cannot substitute for this control.
Check both source qualification and prerequisite grounding against
the exact canonical bilingual delivery text. Then grade the richer
candidates across connected episodes, including
evidence you can never learn from the delivered prefix. Alternating
EN/ES deliveries remain in scope as a diagnostic; mixed-language
claims within one delivery are exploratory. Before a quality
comparison, author additional distinct development, validation and
sealed test worlds. Translations, paraphrases, episode variants,
repeated runs, and counterfactual branches stay in the same family
split. Keep the three starter businesses in development. Use
independently authored business families in validation and sealed
test, each with natural EN and ES realizations.

## Score, diagnose and compare

Require one terminal result per planned execution key, including world,
realization, mode, arm, prefix and delivery/branch identity. Compare the
typed availability, route and required decision reason before checking
effects. An acceptable empty question, planned denial, missing attempt,
failed provider and all-rejected reply have different verdicts.

Judge warm branches on two axes. The intended observable world-state
comparison fails if the actual prefix is wrong. A separate local verdict
can credit reasoned withholding when a declared prerequisite is missing
from the actual scoped prefix. A healthy prefix still requires the
expected update. The scorer evaluates these prerequisites after the
run; it never selects or repairs the reader state.

| Metric | What the scorer checks |
| --- | --- |
| Cold-start world coverage | First evidence-sufficient delivery and supported observed/admitted-state coverage for company, each visible employee field and scoped facts from earlier customer work. Preserve open obligations, scope changes and intentionally unknown facts. |
| Mentions and identity | Exact spans and honest types, scoped alignment from grounded IDs and evidence, wrong merges, duplicates, and justified ambiguity. |
| Extraction and qualification | Report surviving source-grounded proposal matches and qualification separately. Record rejected members and their stage diagnostics. Derive exact comparisons only from observable fields. A runner may capture the existing `extract_source`, `resolve` and `assess` sequence once per delivery. Check equivalence to `extract` under controlled input. A discarded payload with only diagnostics has no exact-match result for that field. |
| Proposals and evidence | Directed typed relation, polarity, modality, temporal precision, exact citation, disposition and target version. Check assertion basis, resolved attributed actor, authenticated sender and attested upstream origin independently. For inference, match the rule and all qualified premise versions/occurrence references. Evidence-only outcomes receive credit when expected. |
| Belief and reconstruction | Status, lifecycle, supporting/opposing/contextual origin sets, and completeness of the scoped tracked view after each step. Keep the proposal and admitted view distinct. |
| Across episodes | Check that later grounded references and obligations retain their prior identity, scope and exact citations. A changed preference or constraint requires new evidence. A carried-forward error is visible even when a later local extraction is reasonable. |
| Incremental exact change | Required acceptance or withholding and any forbidden side effects, including when the expected change set is empty. Show whether an earlier error affected the branch. |
| History contrast and transition timing | Both plausible arms must satisfy the different expected outcomes under the same final message. Report ablated and reference diagnostics separately. Score the first eligible proposal and accepted effect against the first evidence-sufficient delivery and preserve early errors. |
| Historical and dispute views | Score independently at both requested clocks. Verify dispute status, citations and scope after intervening deliveries and compare the admitted graph separately. |

Report by world, family, language, case and mode. Scope leaks, fabricated
citations, future evidence, wrong-target updates and inflation of
independent origin count fail the affected check regardless of recall.
Report turns, first divergence, downstream effects, actual provider
attempt bounds, route and latency. Use the world family as the unit for
corpus coverage. Set no live accuracy threshold before collecting a
frozen validation baseline.

First run with controlled provider responses and hand-labeled gold.
Demonstrate scorer sensitivity by corrupting a prefix, source citation,
target, or origin. Then rerun the same frozen worlds with real native
Stanza fallback and user-launched live Luna. Account separately for
simulated failure, charged attempt bounds and actual output origin.

The [latent-graph simulator](latent_graph_simulator.md) already separates
private world, visible messages and deterministic evaluation. The
[runtime benchmark](memory_evolution_runtime_benchmark.md) already
demonstrates provider-ingestion reconstruction. Reuse their boundary and
checkpoint principles. This workflow targets the
[read-only extractor](entity_extraction_pipeline.md) and incremental
fixture state, with its own update and provenance expectations.


The history ablation and first-evidence checkpoints take cues from
context-dependence audits and incremental relation extraction.
The temporal contrast follows the distinction between world change and
belief revision. The dispute checks adapt turn-level preserve, change
and ignore-noise tests to scoped evidence.
[Context dependence](https://arxiv.org/html/2203.03431) ·
[DialogRE](https://aclanthology.org/2020.acl-main.444/) ·
[Belief update and revision](https://www.cambridge.org/core/books/abs/belief-revision/on-the-difference-between-updating-a-knowledge-base-and-revising-it/8ADFFF65FA776C21E8646D6F4D2434AB) ·
[BeliefTrack preprint](https://arxiv.org/html/2605.30219v2)
