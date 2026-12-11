# Memory from observations

## Purpose

Memorii turns conversations, notes, and tool results into memory that helps
someone recall what is coming, continue work, find useful knowledge, and
understand what changed. A memory is useful when it can be found again,
distinguished from similar things, evaluated at the relevant time, and
explained from its evidence. Extracting a person, a date, and an action is
one input to that process.

The first design target is an isolated, deterministic direct-class
prototype. It exercises the existing memory boundaries with repeatable
multi-note journeys. English and Spanish are the first evidence languages.
The contracts use open entity and relation labels and do not partition
memory by language or persona.

## Work backward from the questions

| User job | Example question | What memory must keep |
| --- | --- | --- |
| Be ready for something | What is coming up this week, and did anything move? | Event, interval or date precision, relevant participants, scope, source, and changes in schedule |
| Follow through or hand off | What did we agree to do, who owns it, and what is overdue or blocked? | Assignee or promisor when expressed, recipient or beneficiary when expressed, action, deadline versus event time, status changes, and rationale or blocker |
| Find people and things through what we know | Who can help with this equipment, and what makes them a good lead? | Resolved entity, observed actions and outcomes, source-supported capability statements, contrary evidence, and qualified inferences |
| Respect context and preferences | Should this account get a written recap, and does that apply to all accounts? | Holder, exception or constraint, task scope, applicable time, and confirmation authority |
| Explain a decision or change | Why did we switch vendors? What was true before the switch? | Linked decisions, explicit reasons and alternatives, earlier and later states, attribution, and effective time |
| Resume work or reuse a lesson | Where did we leave the rollout, and what worked the last time this failed? | Existing execution state, a separately authored episodic summary, source references, and enough context to distinguish the two cases |

The jobs overlap. An incident debrief can contain an upcoming review, an
assigned remediation, a disputed explanation, and evidence of who has relevant
experience. Extraction produces one source-local account of the observation.
The respective memory owners decide which items become useful in each domain.

## Unit of capture

Capture distinct referents and relationships that can have identity, history,
uncertainty, or follow-up value. For each relevant assertion, preserve its
direction, participants, polarity, commitment or attribution, verbatim source
references, explicit time, and any resolution or retraction. Use an
independently identifiable object as the target of an action when source
evidence supports the link. An incidental noun can remain in the source and
its citation. Labels stay open, and unsupported labels remain candidates when
the existing policy cannot qualify them.

For the planetarium example this means the planned action, assignee, scheduled
date, and identifiable projector are useful source-level information. A
confirmed assignment can make Nerea a lead for related work. Evidence that she
actually performed the work can support a narrower experience inference.
Neither interpreting an assignment as a promise from Nerea nor asserting the
job title or broad credential “optics expert” follows from the note. The same
distinction matters for who can troubleshoot a service, negotiate a contract,
coach a teammate, speak a language in a work context, or explain a past decision.
Earlier qualified evidence remains about the person when a later assignment
moves to someone else.

Time has three roles. The recording time tells us when Memorii learned
something. Effective time tells us when the assertion applies. A scheduled
event date or due date is the subject of an assertion. Keep these distinct,
including in historical answers. Preserve literal date-only precision and
observation time zone when supported. If an intended date or zone remains
ambiguous, retain the quote and ask for clarification in a time-sensitive read
or return an explicitly unresolved date. Expiring a deadline cannot complete
a commitment.

Each question carries both its effective-time point or window and a recorded
knowledge cut, alongside current caller scope. A live read uses the current
observed snapshot. A historical reconstruction can ask either what the latest
evidence says was true at a past effective time or what was known at an
earlier checkpoint about that same effective time. The direct harness uses
ordered immutable source prefixes to honor the knowledge cut independently
of the requested effective time. In production, an owner must support the
requested cut or return unavailable. An old checkpoint never restores
revoked access. Test the same effective time before and after a backdated
correction and after revocation at the present read.

Build upcoming and overdue lists from readable, currently applicable schedule
or deadline assertions, then filter their event or due intervals against the
question window. Current claim validity already filters future effective
assertions. It must not be repurposed to filter scheduled event time. A
canceled event leaves the upcoming list. An overdue commitment remains open
while its last valid status is open. A date-only occurrence can be ordered at
day precision. An ambiguous day-boundary result stays unresolved.

## Owners and authority

| Step | Owner and inputs | Observable outcome and absence behavior |
| --- | --- | --- |
| Retain | Existing authenticated ingestion and transcript path retains the exact source, authorized scope, recording coordinate, and available upstream provenance | A retained source ID and citation range. Missing retention or current scope yields unavailable. |
| Propose | Installed Luna transport emits unverified candidates from one source. The existing Stanza fallback follows its enrolled retry and recovery policy. Both use the existing source binder. | Typed source-local proposals and member-level rejections. Unsupported evidence is ineligible for a committed read. |
| Qualify and update | Existing domain validators, entity/alias resolution, writer authority and lifecycle policies own admission. Existing preference service and execution authority own their domains. | Qualified evidence or an explicit unresolved result. A reported claim retains its attribution. A later revision may supersede an earlier view while preserving history. |
| Resolve question | Direct prototype caller supplies a structured query with name, explicit subject ID, or a collection selector, the effective-time frame, knowledge cut and principal-bound read context. Existing retrieval, source-state read and preference selectors own candidate visibility and lifecycle checks. | Scoped, time-eligible evidence and distinct selected, context, and conflicting results where supported. A name-only query with multiple eligible matches remains ambiguous. Explicit IDs are independently checked against the caller's current scope. |
| Interpret | A small in-process answer layer groups evidence for the question and applies the rules below over the eligible set. | A typed answer and authorized citations, with a separately marked inference when supported. The answer layer has read access only and creates no structural nodes, records, reminders, calendar writes, or execution transitions. |

The authenticated MemoryPlane provider is the future composition boundary.
Current code implements the individual reads, including
ProviderMemoryService.read_open_graph, read_source_event_states and
retrieve_evolution_decision. The first two release different artifacts.
Open graph reads expose admitted claims with provenance and retain the
producer's unverified entity type. Source event state reads requalify a
source-attributed state, which is distinct from an execution record.
MemoryEvolutionService.retrieve supplies scoped temporal and graph
decisions. PreferenceService owns candidate and confirmed preference reads
and writes. Solver belief updates belong to an active investigation.
Their score or node status has no authority over a person's semantic memory.
The direct Stanza-only class fixture emits unverified source-bound graphs.
There is no automatic path in this design from that fixture's candidates to
any accepted claim or execution state.

The existing action transition path consumes authenticated named-branch
commands. It cannot accept generic plans as execution writes. The existing
semantic validator keeps attributed beliefs as evidence-only. Use the
authorized source or relevant qualified read when the assertion can be
attributed. The prototype never changes that admission decision. General
retrieval can rank two otherwise identical claims by claim ID when they tie.
The protected directory read has a separate, predicate-specific authority
comparison. Treat retrieval ranking as relevance and obtain authority and
independence through their appropriate owners before drawing conclusions.

For the first prototype, use two separate runs per journey. The extraction
run calls the installed class with observations only and records candidates.
Use frozen controlled provider responses and, for a separately reported
fallback lane, the existing controlled three-failure runtime. These checks
measure deterministic candidate plumbing. They do not measure model accuracy.
The memory run loads **observable typed evidence** through the selected
existing read owners or their current fixture adapters with a scoped
in-memory repository and frozen clock. Trusted test setup supplies genuinely
accepted facts, confirmed preference evidence, and existing work state as
appropriate. A fixture can exercise a runtime owner where that owner supports
the needed relation. Unsupported relations are visible diagnostics for that
read path, without synthesizing a publication receipt. Answers, expected
citations, and latent truth stay out of both inputs. Comparing the two
runs isolates extraction omissions from read and interpretation failures.

The prototype composition root is a direct evaluation runner in
evals/source_extraction. It starts an isolated repository and authorized
test context per journey, invokes the named class methods or their existing
typed fixture adapters, and passes only returned evidence to the answer
layer. Put candidate, retrieval and interpretation results in separate report
sections. It does not register a new production API or persisted schema.
A later implementation must prove the equivalent handoff with the actual
provider root before claiming end-to-end capability.

### Prototype evidence handoff

Construct the controlled domain evidence before questions or scoring labels
are loaded. Bind each item to an isolated fixture authority and an immutable
source prefix. The fixture holds a source registry keyed by opaque source ID
with original text, content digest, scope, recorded coordinate and available
origin proof. An evidence item identifies its owner, relation or state kind,
ordered endpoints, commitment, effective range and any event date, and one or
more source ID, digest and start/end coordinates. Infer no missing field from
the wording of the test question. Resolve these references against the source
registry and recheck visibility on return. Require matching digests and exact
source slices. A returned quote without offsets may be mapped only if it
uniquely matches the retained bytes of the returned source. Otherwise expose
the answer as unresolved or omit that evidence. Capture exact item-level
authorization before any answer layer sees the evidence.

The harness derives scope from the authorized principal and journey context.
It does not treat a caller-filled MemoryScope as an authorization receipt.
Construct the existing MemoryQueryRequest with a frozen reference clock and
deterministic fixture QueryAnalyzer that sees the question and readable
entity candidates. It can abstain on a name collision. Give the transcript
control the same scoped fixture read, rather than a raw transcript accessor.
An in-process fixture authorization earns only fixture-level evidence.

| Journey | Positive prototype inputs | Fail-closed control |
| --- | --- | --- |
| Schedule and follow-through | Typed fixture assertions about a source-attributed event or commitment, with the authorized observed actor, state, relevant time, and independently reviewed occurrence link. Existing source state and claim reads can be adapted when they supply the required evidence. | An unbound event remains source-local. An offer, mismatched event, or stale due time cannot close the open commitment. |
| People, resources, and knowledge | Accepted, scoped claims from MemoryEvolutionService.retrieve where the fixture predicate is supported. Otherwise use the same typed fixture assertion view. Add exact independently checked source and identity links, and only use origin proofs the owner or fixture can supply. | A relevance tie gives no authority. Same-name people, copies, and ambiguous incidence cannot establish identity or stronger experience. |
| Preferences | PreferenceService.select_confirmed with the existing holder, topic and exact two-source confirmation evidence in a scoped fixture. | A temporary preference, wrong holder, or missing confirmation returns no confirmed preference. |
| Decision rationale | DecisionStateService.get_decision for a controlled fixture ID, with owner/scope checked by the harness. Resolve the decision's evidence source IDs to exact quotes. A separately linked, explicit causal statement can establish a recorded reason. | Evidence merely favoring an option can be shown as related evidence. It does not imply that it caused the final choice. A reported reason remains attributed. |
| Resume or reuse a prior case | Existing execution state or continuation reducer from typed admitted progress events. For prior cases, read an isolated, scoped accepted episodic MemoryObject through MemoryPlaneService.query_runtime_memory with candidates off, then verify original source references and spans. | An EpisodicSummary candidate cannot stand in for an accepted prior case or for current execution. A prior case supplies its lesson and context without changing work status. |

Cross-note occurrence grouping requires an explicit, source-supported join
from an existing resolver or a reviewed fixture binding. The fixture binding
contains scope, a stable occurrence ID and the exact source-local references
it joins. Reject out-of-scope, ambiguous, or contradictory mappings. Source
event coordinates identify mentions within one source. Shared actor, date,
label, or origin can help find candidates and confers no occurrence identity.
Test a linked reschedule, a separate same-label event, and two rephrasings
with and without a valid join. Apply the same principle to people and assets.

In the prototype report distinguish an installed-owner read from a simulation
using typed fixture assertions. The isolated accepted-open-graph test does
not currently produce its expected projection in the offline environment.
Fixture assertions let the prototype run without depending on that path.
They confer no production admission evidence. Where an existing admission
owner is runnable and applicable, exercise a supported and unsupported
candidate through it and check the subsequent read. Otherwise report only
source binding and fixture isolation, leaving admission coverage explicit.

## Inference and uncertainty

Use a typed, read-only result. The result has a subject (resolved ID when
required), question context and reference time, a decision, a conclusion
limited to the requested scope, supporting and contrary source references,
and an uncertainty reason when applicable. Citation references resolve to
currently authorized source IDs and exact ranges. Reasons and evidence roles
remain visible to the caller. Apply the following semantics:

| Decision | When to return it |
| --- | --- |
| Directly supported | An eligible assertion directly supports the requested proposition at the relevant scope and time. A first-person statement may confirm a preference only through the existing preference owner. |
| Attributed | The eligible evidence establishes who reported or believed the proposition. Preserve attribution and the distinction between that report and its subject. |
| Inferred | Eligible evidence supports a bounded conclusion with an explicit basis and qualifier. One assignment can support “potential contact through assigned work”. A qualifying observed result can support “has experience with this task”. Neither classification grants an expertise credential. |
| Contested | Readable eligible sources provide material support and opposition the existing authority or revision rule cannot resolve. Return both, without selecting truth from plurality alone. |
| Unknown | Required time, identity, evidence, applicability, or authority is unresolved. Return a supported source fragment or clarification option if doing so is useful and authorized. |

Separate the stated question from the inference permission. A question about
whether an explicit accreditation exists stays factual. A question asking who
could help allows a qualified lead. A question about broader expertise can
return directly supported credentials or bounded experience with limits
stated, leaving the broader claim unresolved. Keep occurrence, assigned
responsibility, observed proficiency, qualifications and preference distinct.
An explicit claim about expertise can be attributed and recalled under its
normal authority. It does not have to be independently reproduced merely to
prove that someone said it.

Deduplicate repeated, quoted, and transformed accounts by authenticated origin
and the existing resolved event or assertion identity. Two accounts of one
occurrence can corroborate that occurrence. Two distinct justified
occurrences can support a pattern of experience. Distinct note, delivery, or
speaker IDs alone establish neither. When origin or event independence is
unknown, return the narrower evidence-supported result without upgrading on
the repetition. Use existing source/authority evidence, including
AuthenticatedOriginLineageEvidence where it is actually available. The
ontology recurrence code shows a conservative dedup pattern. Its relation
learning threshold and scoring stay in that domain.

A correction can remove or replace one support. A conflicting report keeps
its status even when it involves an authoritative subject. A late-arriving
historical observation is eligible according to the query's supported
time frame. Recompute a read-time inference from the same snapshot and
current visibility so backfills, revocations, or scope changes cannot leave
a stale derived profile. The first implementation uses deterministic
interpretation of typed evidence. An optional Luna interpretation pass is a
future experiment over a bounded list of readable evidence references. It
cannot select its own authority, grant itself sources, or write its answer
back. Resolve semantic relevance independently of syntactic source binding.

## Choices and alternatives

| Choice | Alternative evaluated | Decision |
| --- | --- | --- |
| Broad source-local candidates with domain admission | One extractor per persona or planned job | A shared observation can serve several user jobs and new labels. Domain owners apply typed policy at promotion. Persona hints can guide recall without dictating which entities exist. |
| Explicit event plus separately resolvable targets | Store the event phrase alone or split every noun and verb into an entity | Retaining action text protects evidence. A grounded object link enables object-centered recall. A normalized action field needs an independently demonstrated cross-asset or multilingual query. |
| Read-time inference over qualified evidence | Eager persona profile built from extracted statements | Read-time inference makes updates, competing evidence, and scope clear. It trades recomputation against the cost and staleness of writing unverified traits. |
| Domain views composed by the question | Put schedules, user preferences, persona beliefs, execution and cases into a universal event graph | Compose results without changing who can write each domain. Cross-domain transfers require existing authority or a separate design. |
| User task outcomes as the primary eval | Optimize complete-graph exactness as the primary metric | Keep strict graph scores for diagnosing extraction. Measure correct, useful, grounded answers across observations when evaluating memory. |

## Acceptance and diagnostics

The first corpus is a new development set of paired scenarios. An author
starts with the intended evidence, negative controls, and expected question
decisions before writing notes. A second reader checks the labels using
only the source and the task, before outputs exist. Keep English and Spanish
versions of each scenario in one split. Use other training scenarios for
prompt edits. Freeze untouched test scenarios independently before promotion.
Report each family per language and each checkpoint per journey. Do not pool
the languages to hide a regression. The first prototype counts deterministic
case verdicts, rather than inferring quality percentages from a small set.

| ID | Required observable result | Discriminating cases |
| --- | --- | --- |
| MFO-01 | Preserve verbatim evidence and proposal versus qualified state at each stage. | Identified target, generic incidental object, ungrounded quote, mixed note, reported assertion. Test candidate stage and verify unsupported candidates cannot populate the qualified answer. |
| MFO-02 | Return the correct scoped upcoming and historical results, with source-supported time precision. | Confirmed vs tentative, date-only vs zoned time, rescheduled and canceled, exclusive interval boundary, late note and historical query. |
| MFO-03 | Reconstruct current responsibility, progress and blockers without inventing a commitment. | Offer vs acceptance, report vs owner-confirmed assignment, handoff, overdue vs complete, later correction, event without an execution item. |
| MFO-04 | Provide grounded recall or qualified leads and revise when evidence changes. | One assignment, one observed success, independent later occurrence, copied account with new wording, competing explanation, correction or revocation. Each step asserts the permissible decision and citations. |
| MFO-05 | Keep direct, attributed, inferred, contested and unknown distinct across people, items and accounts. | Same-name entity, trusted direct statement versus unverified report, reversed target or claim, irrelevant evidence, unsupported generalization, ambiguous scope or entity. |
| MFO-06 | Combine domain-specific answers with valid authorization and lifecycle. | Confirmed preference and exception versus wrong holder or unconfirmed behavior. Explicit decision reason versus option evidence or a reported reason. Accepted prior lesson versus source-only or candidate summary and live execution. Withhold an answer when the qualifying evidence is revoked. |
| MFO-07 | Attribute failures to a stage and compare question outcomes fairly. | Identical frozen inputs with transcript-only recall, existing qualified-memory read, and proposed read-time interpretation. Assert actual outputs before scoring. Compare zero authority or source leaks, exact decision, citation correctness, relevant coverage, justified abstention, and cost. |

For MFO-07, score a direct-only answer builder and the proposed interpreter
over the **same fixed qualified evidence** using the same typed answer schema
and scorer. Take a second view of each journey with earlier observation
history withheld for both. Compare transcript-only and qualified retrieval
separately on source-span coverage using the same set of readable text, byte
budget, question and knowledge cut. Never compare raw retrieval to interpreted
answers as a single metric. Mark a comparison unpaired where an authority input
cannot be derived in both configurations. Keep existing exact extraction and
runtime benchmark metrics separate. The prototype calls no model for
inference. A subsequent live validation can test extraction and language
coverage on independently reviewed labels.

Each scored checkpoint declares the expected decision, required and forbidden
answer items, and permitted supporting and contrary source ranges. Score
semantic items such as assignee, status, date precision and object identity
independently of the decision label and citation match. Each user job must
pass a positive multi-note checkpoint. In its matched no-history checkpoint,
the expected prior fact or supported inference must be lost. A blanket
unknown response earns no positive credit. Permute evaluator labels and
verify inputs and runtime outputs stay fixed. Independently change the scope,
effective time, knowledge cut and event time in paired cases. Use explicit
authorized IDs only for the disambiguated case, and exercise the actual
name-only selector on two visible similar candidates.

Start with one development journey per row in the user-job table, mirrored in
English and Spanish, using data authored from the evidence upwards. Within
journeys, mutate the evidence while holding the question constant. For
example, a delegation question sees actual independent outcomes, repeated
copies, a description of someone else's work, an unresolved disagreement, and
a similarly named person. Withholding the earlier evidence provides a
no-memory control. Permuting opaque IDs exposes accidental evidence ranking
by a stable-looking ID. Score assertion class and the evidence for it
independently. Compare what a decision or answer would be, without taking the
action or sending a notification.

## Failure, compatibility and operations

A denied or revoked read exposes no restricted evidence or derived conclusion.
If the authority or snapshot changed after reading, verify again under the
same scope before returning a result or use the existing reader's unavailable
outcome. Never recover by switching to a more permissive owner. Replays use a
fixed reference time and deterministic ordering. Perform no writes from the
new read layer. Retries re-evaluate the current snapshot and do not duplicate
commitments. If a dependency is missing, return eligible evidence with the
specific result absent or unavailable. Explicitly test partial input,
alias ambiguity, cross-scope contamination and conflicting revisions before
any integration trial. The prototype runs in process with synthetic evidence.
Profile assets, package selection, existing event types and data migration
remain governed by their current owners. Removing the prototype or opting
out of the read layer is a safe rollback.

Bound the first prototype by an isolated memory space per journey, one
question per checkpoint, at most twelve eligible evidence items, and no extra
provider dispatch. Use the same inclusive evidence bound in every answer
arm. Assemble the scoped relevant set before capping it, including material
conflicts, revisions and context. Record proven completeness or overflow.
An owner that returns a full page without a scoped completeness proof yields
an incomplete view. Its cutoff does not certify the absence of conflicts.
When material conflict or current-state evidence may have been omitted,
show qualified partial evidence or abstain. Test an omitted contrary or
superseding item after twelve supportive items and a provably complete
twelve-item result. Record readable evidence count, admitted results, discarded
duplicates, unavailable dependencies, decision and traceable evidence IDs.
Avoid source text in diagnostic traces beyond authorized citations. The
Level 1 trial checks behavior under controlled fixtures. Production rollout,
durable inference, large retrieval context tuning and automatic notifications
require separate implementation and operational evidence.

## Governing references

- [Memorii architecture and domain ownership](memorii_spec.md), [source retention and scope](memorii_storage_details.md), [typed event replay](event_model.md), [commit gating](../IMPLEMENTATION_RULES.md).
- [Extraction design](../work/extraction-runtime-design/general-graph-extraction.design.plan.md), [persona and domain routing](../work/extraction-runtime-design/persona-extraction-vocabulary.design.plan.md), [registered prompts](prompt_contracts.md).
- [Runtime graph and state](memory_evolution_runtime.md), [temporal retrieval and query authorization](semantic_temporal_retrieval.md), [runtime benchmark and oracle boundary](memory_evolution_runtime_benchmark.md).

