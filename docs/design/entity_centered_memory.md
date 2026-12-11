# Entity-centered memory

Status: discussion draft. This proposes the organization that extraction
would feed. It precedes physical schema choices and implementation.

## The organizing idea

Give people and agents three useful entry points into the same remembered
evidence: a source timeline, a page for an entity, and a list of work to
track. Keep an entity's identity, an assertion about it, and an authorized
task transition independently verifiable. Different domains may share
physical storage and appear on one page while retaining their own writers
and lifecycles.

## Review of the proposed structure

| Proposed surface | Keep | Devil's advocate and design consequence |
| --- | --- | --- |
| Raw data and interface metadata | Exact source contents, channel, source record and sequence, sender information, timing and any upstream revision or receipt. Retain before extraction. | Metadata can be partial, wrong or unauthenticated. Keep original metadata as delivered and store authenticated principal/scope and receive time distinctly. A later import, edit or extraction replay must not rewrite the original. Apply existing redaction and retention policy to the source and dependent reads. |
| Entities | One scoped canonical identity per distinguishable person, place, project, organization, asset, document, group or other relevant referent. Hold stable identity, kind and display lookup information. | A name is a lookup key. A single note can mention two Alexes. Keep unlinked mentions retrievable as source-local. Link and merge only through identity resolution with source-backed IDs or aliases. Keep message text verbatim and preserve rekeys and splits in lineage. |
| Characteristics and relationships | Show jobs, places, project goals, memberships and requirements when reading an entity. Typed, directed relationships can be queried from both endpoints. | A single mutable profile loses “when,” “according to whom,” and “is that still true.” Store a source-backed assertion with subject, predicate and either an entity reference or a typed value. Track effective time where available, source record/revision, scope, polarity, attribution, and lifecycle. Build current profile and neighborhood views through their approved owners. Validated structural edges remain distinct from claim and belief state. |
| Message decoration | An entity page can list messages where that entity appears. | Keep a separate mention index keyed by exact source occurrence and resolved entity, with offsets and linkage status. A source mention, an evidence-bearing assertion, and a related message answer different searches. Resolve aliases and grounded references where evidence allows. Provide optional related context separately. Re-extraction, identity correction and redaction must rebuild or suppress affected derived links. |
| Sub-entities | Link milestones to projects, features to milestones and members to groups. | A universal parent column would impose the same inheritance everywhere. Model the relationship meaning, such as part of, member of, or scheduled for delivery in. A feature can appear in more than one milestone without being copied. A person can belong to several groups. Apply hierarchy or cycle rules only to relationship types where those rules have meaning. Scope alone does not follow from traversing an edge. |
| Tasks and actions | A structured work list, role links to entities, lifecycle, due dates and context. | A booked event, an obligation, a suggestion and a completed action need separate interpretations. Give tracked work a stable ID, optional deadline, role-typed participants and status history. Give occurrences their own time and identity. Link an occurrence to a task when supported. Label an open item as overdue from the clock. Mark it complete only from a valid transition. |

## Logical model and the read paths it enables

Names below describe logical records and read projections. Decide SQL table
names, indexes, migrations and transaction details in implementation design.
Reuse the existing transcript, scoped identity, catalog, semantic claim,
preference, event, execution and solver contracts.

| View | Logical data | Typical read |
| --- | --- | --- |
| Source timeline | Retained source records, supplied metadata and trusted envelope. Preserve provider time and ingestion time. | Show what was said or delivered, including exact quotes and revision. |
| Entity directory | Canonical identity and name/alias lookup under approved scope. A type or display label can be corrected with lineage. | Find the right Alex, project or device. |
| Entity mentions | Scope, source record and revision, exact span, encountered form and resolved entity or unresolved status. | Show exact mentions and supported aliases in chronological or relevance order. |
| Entity facts and relationships | Qualified scalar properties and relationship views with provenance, history and visible conflict. | Show a project goal, person's current job, and who belongs to or works on what as of a time. |
| Preferences and requirements | Read from the proper owner using holder or project, context, conditions, authority, effective range and evidence. | Which standing rule applies to this request, and who established it? |
| Tracked work and occurrences | Work identity, roles, scope, revisions and optional due date; event identity, time/precision, participants and supported links to work. | What is open or overdue, who is responsible, or what is scheduled this week? |

A single subject can appear in the profile, mention list, relationship view
and task list with the same identity. Efficient reads come from selective
indexes on visible mentions by resolved entity and source time, on outgoing
and incoming edges by entity/predicate, and on open work by participant,
project and due window. Apply authorization and lifecycle before counting,
returning or traversing results. Bound neighborhood traversals and expand
deliberately. No new physical graph store is required by this design.

### Characteristics, rules, and inferences

Make descriptive properties, preferences and binding constraints different
things even if an entity page shows them together.

- “Nerea works at the observatory” is a claim about an affiliation. A later
  source can qualify or supersede it. An attributed report keeps its source
  and attribution.
- “Nerea prefers written updates for this project” is scoped preference
  evidence. The existing preference owner determines whether it becomes
  durable guidance. A pattern over several notes can support a tentative
  preference, with evidence and scope. It has no automatic enforcement
  authority.
- “Project M must meet a particular compliance requirement” is evidence
  of a requirement. Store the criterion and its scope through the
  appropriate authority. Whether the project actually satisfies it is a
  separate claim with separate evidence. An indirect signal can suggest a
  requirement for review without silently activating it.
- Inferred capability or patterns belong in an evidence-backed, revisable
  read or belief view. Distinguish actual performance from assignments,
  prefer independently qualified observations, and keep alternative
  explanations visible. The same treatment applies to people, suppliers,
  projects and systems. Capture sensitive personal facts only under
  the existing scope and relevance policy.

Semantic shapes can be typed while entity and relation labels stay open.
An unfamiliar but grounded label can remain a candidate while its meaning
and admissibility are resolved through the existing catalog. A name or free
text should not create a new executable rule by itself.

### Work items and time

The task list can show work known from a source and managed work in one
read view. Give each item one stable identity and an authority for its
lifecycle. Use role-specific links for assignee, responsible party,
requester, beneficiary, affected project and object when supported.
Assignment, performance, and completion are different assertions. Keep
due date, event schedule, actual completion, effective time and recording
time distinct. Preserve date-only precision and the original expression.
A task can be open without a due date. A deadline passing changes which
query finds it. It does not complete it.

A tracked task can be the endpoint of an entity relationship via a typed
reference to its canonical work ID. This keeps the project or person page
connected to work without giving the semantic graph authority over the
task's lifecycle. An entity directory entry for a task can be a view over
that same work ID.

An appointment is an event with a time and participants. A promise to
prepare for it can be a task. A related message about a possible
alternative time can remain tentative without moving the appointment.
Reschedule or completion joins need a scoped identity or explicit source
reference. Similar wording is useful for finding candidates and is
insufficient to silently close or reschedule the work.

## Execution graph and solver graph

| Graph | Owner and root | What belongs there | Authority boundary |
| --- | --- | --- | --- |
| Entity/relationship graph | Semantic memory and identity owners | People, projects, devices, qualifying relations, time and provenance for assertions about the world | Observations and inference each retain their evidence and lifecycle. Qualified edges never issue work commands. |
| Execution graph | Existing execution owner, linked through the task directory | Managed work, assigned steps, dependencies, checkpoints, acceptance criteria, artifacts and current execution state | A task can enter managed execution when the appropriate owner has authorized that work. Operational status is written by the execution owner. |
| Solver graph | Solver owner, attached to one execution node | Competing hypotheses, tests, assumptions, temporary observations, evidence and branches | A solver result can supply evidence for an independently validated task update or writeback candidate. A tentative branch cannot change the entity profile or close a task. |

### From a message to managed execution

The execution graph opens from a trusted task command. A retained observation
can produce evidence that the command concerns a particular task. Existing
code has a typed task-to-execution-graph link in the memory directory and a
runtime start-task entrypoint. Those are the seams for this proposed handoff.
They are separate today from the proposed general task admission path.

| Step | Owner and write | How the tables connect |
| --- | --- | --- |
| A source says Nerea will tune P-17 on March 8 | Retain the source. Extraction proposes a task or planned event, Nerea's assignment, the device, and the scheduled date with exact evidence. Identity and task admission qualify those candidates. | Store the accepted tracked item with task ID T-14. Link person and asset through typed roles and keep the source reference. Semantic relationships and mention rows remain queryable by entity. No execution mapping is needed to recall T-14. |
| An authorized user asks the agent to check whether the tuning is done and report back | The managed execution owner accepts a separate task M-7, whose deliverable is verification and reporting. It creates or resumes the graph through an authorized command. | M-7 links to T-14 by a typed reference describing the work it verifies. The task directory maps M-7 to execution graph G-7. The execution graph references T-14, P-17 and the evidence it relies on. Its steps and statuses belong to the execution owner. |
| The agent obtains a report and sends its update | Execution can mark M-7 done once its reporting criteria are met. If a verified record or authorized source actually establishes the tuning, that evidence can separately advance T-14. | The task view reads managed work status from G-7 and tracked work status from T-14's history. Sending an update about insufficient evidence leaves T-14 unresolved or open. No independent status copy is required for either row. |

Reuse the same task ID and directory mapping when Memorii explicitly takes
responsibility for the same obligation, with a defined transfer of write
authority for its managed lifecycle. Use separate task IDs when deliverables
differ. A dependency, monitoring step, or verification can refer to multiple
tracked tasks without inheriting their ownership. Resolve and recheck scoped
entity references and source claims when resuming dependent execution.
An ambiguous cross-note join can offer choices to the planner while leaving
the accepted work state intact. Retry the same authorized start by its
operation identity so it cannot create a second graph or repeat an effect.

If an execution step must investigate flickering, it may attach a solver
graph and compare power, cabling and calibration hypotheses. A measured
result can be retained and qualified like other evidence. Managing a simple
task, explaining current evidence, or listing upcoming work requires no
solver run.

```mermaid
flowchart LR
    Source[Retained source] --> Proposals[Source-bound proposals]
    Proposals --> Admission[Domain validation and admission]
    Admission --> Memory[Entities, claims, and mentions]
    Admission --> Work[Tracked work and appointments]
    Command[Authorized work command] --> Execution[Execution graph]
    Work -. Scoped task reference .-> Execution
    Memory -. Scoped context and evidence .-> Execution
    Execution -->|Investigation on one node| Solver[Solver graph]
    Solver -->|Retained test outcome| Source
```

## What extraction supplies

An installed Luna call, or the existing enrolled Stanza fallback when
invoked, emits source-local proposals. The important contract is:

1. Mention candidates and exact ranges, including role-bearing references
   to people, assets, projects and times.
2. Directed, attributed assertions with source, scope and certainty markers.
3. Scheduled/observed action candidates and state, with participant roles,
   target objects and differences such as occurred versus scheduled versus due.
4. Correction, denial, revocation and explicit ownership or identity evidence
   when the observation expresses them.

Keep proposal extraction language-independent at the schema. Binder,
identity resolver and domain writers qualify each candidate separately.
Publication and task activation belong to the relevant policy, not to the
model's chosen verb or label. The existing "memory from observations" design
supplies the read-time inference and evaluation approach after this
organization is agreed.

For belief inputs, both producers propose the text and source modality they
can ground. They can mark their own uncertainty. The authenticated source
owner establishes origin and authority. The binder and resolver establish
whether the spans and identity links qualify. A score from a producer never
substitutes for a source proof or an applicable authorization.

## Confidence and belief propagation

### What is uncertain?

Keep separate evaluations at each boundary. An exact quote can be perfectly
grounded while supporting a false report or referring to the wrong person.

| Boundary | Meaning | Owner and consequence |
| --- | --- | --- |
| Extraction and grounding | Did we identify the right text, roles, polarity, attribution and time? | Extraction records its diagnostic confidence. Source binding and semantic validation decide whether the proposal is eligible as evidence. |
| Identity | Does this mention refer to the same entity, task or occurrence? | The scoped resolver owns the link. Ambiguity limits downstream use to the source-local interpretation. |
| Evidence and claim | Which independent evidence supports, contests or corrects the scoped proposition? | The claim owner applies predicate-specific authority, eligibility, temporal and lifecycle policy. An appointment system can validate a booking without establishing attendance. |
| Inference and decision | What conclusion is justified, and can the relevant owner act on it? | A separate belief view explains the inference. The task, preference or execution owner applies its own write/act policy. Authority is independent of confidence. |

Keep **assertion kind** (explicit report or derived conclusion), **support**
(supported, disputed or insufficient), and **lifecycle** separate. A direct
report can be disputed. A previously supported assertion can be superseded.
The entity row and relationship shape remain stable as interpretations change.
The task list can show the best supported status and disagreement with its
evidence. The execution graph keeps the actual managed task status.

### Store the case for each belief

A belief view refers to a proposition, scope and time, and gives the current
support status and the exact reasons it reached that status. Each reason
identifies the rule version if derived, the versions of its premises,
source and identity links, and whether it supports or opposes the conclusion.
Keep the effective time and knowledge cutoff and apply current access to all
premises on read. A conflicting source can remain visible as context when
authorized. A low-confidence extraction, unresolved identity, or excluded
source supplies neither strong support nor contradiction.

There is a direct way to start with existing code. Memorii has semantic
ConfidenceComponents, confidence change history and predicate-specific
authority policies. The trust projection can distinguish selected, contested
and retained assertions. SolverNodeOverlay serves the investigation attached
to an execution node. Reuse those owners. Use a read-only inference view in
the first prototype. Durable cross-note belief revisions are a separate
implementation decision. The current reinforcement function can add weight
when called with compatible evidence. It cannot itself establish that the
evidence was independent or that the inference was legitimate.

### Propagate through reasons

Use a dependency graph of justifications. Semantic relations can help find
eligible premises. A link such as related to or member of carries no implicit
confidence transfer. Only a declared inference rule may connect a premise to
a conclusion. Use typed premises, required roles and qualifiers, effective
time, scope, and explicit choice between support and opposition. An unrelated
path through the entity graph does not widen any of those criteria.

1. Filter and resolve the premises. A rule that needs three premises is
   eligible only while all three qualify. Its support is bounded by its
   weakest required premise and by what that rule can establish. A chain of
   weak suggestions cannot turn into a strong inference.
2. Group support by original source and occurrence. A forwarded message
   counts once. Several independent reports can corroborate one event.
   Calling something a repeated behavior requires distinct occurrences
   with adequate evidence. If independence is unknown, the prototype
   retains the narrower conclusion.
3. Keep support and opposition visible. Apply the existing evidence
   precedence where it can resolve a direct claim. Derivations preserve
   unresolved conflict or abstain. Alternative reasons may keep a
   conclusion supported after one reason disappears. Shared provenance
   cannot raise confidence merely because more evidence paths mention it.
4. Recompute only beliefs whose premises, applicable rules, time, or
   identity links changed. Index premises back to their dependent
   conclusions. In the prototype, rebuild those views as of the read
   snapshot. Remove or invalidate an affected reason when its evidence is
   corrected, revoked or no longer applies. Cycles in the relationship
   graph are allowed. A proof of a belief must reach independent evidence
   without using the belief as its own premise.
5. Leave authority with the domain owner. A stronger belief can improve
   recall, raise a conflict or suggest verifying a task. It cannot approve
   a preference, close an obligation or authorize an external action on its
   own. An active solver run can use the same sources in its local belief
   overlay and propose a verified writeback through existing admission.

Track source authority per type of claim and scope. If future work adds
observed speaker reliability, derive it from independently adjudicated
claims of the relevant kind, preserve a missing-history state, and keep it
distinct from authority and from popularity across copied notes. The
prototype need not invent a universal reputation score.

### Example and prototype checks

A confirmed assignment makes Nerea a reasonable lead for P-17. A verified
service record can support that she performed a calibration. A second
independently verified successful job can strengthen a scoped inference
about her calibration experience. Three reworded copies of one job still
support one occurrence. If the original record is corrected to say that
Nerea observed and someone else performed the job, recompute the conclusions
depending on performance. Keep the earlier assignment and any independently
supported experience visible. A task status changes only if the correction
qualifies under the task's own lifecycle authority.

Start with explicit support bands and deterministic rules. Report sources,
claim outcome and belief outcome independently. Treat existing numeric
confidence as a diagnostic signal. Introduce comparable probabilities only
after calibration against independently labeled outcomes for each supported
claim/inference family and operating slice.

| Eval | Required behavior |
| --- | --- |
| Extraction versus truth | Bind an exact quote of an incorrect report and retain who said it. It cannot independently win over applicable authority. |
| Copy versus independent proof | Duplicate or paraphrase a report without raising inferred experience. Adding a verified independent occurrence can change the relevant belief. |
| Identity and scope | Reassign a mistaken mention link to another entity. Only dependent beliefs recompute. Restricted evidence does not leak through a conclusion or its citation count. |
| Corrections and contradiction | Replay the same effective-time question at two knowledge cutoffs with a late correction. Withdraw the affected conclusion and preserve independently supported facts. |
| Rule boundaries | Add a shared-neighbor edge, a circular derived path, or a scoped rule that does not apply. None can serve as an independent premise or make a conclusion stronger. |
| Recall versus action | Improve the recommended contact when evidence improves. Keep execution and task status unchanged unless the corresponding authority separately accepts a transition. |

Run these tests first with reviewed evidence and then with actual extraction
proposals. Score exact evidence, the selected subject or occurrence, belief
movement, withheld conclusions, and unauthorized transitions separately.

## Counterexamples that can break the design

| Failure | Why faithful extraction can still lose | Prototype verdict |
| --- | --- | --- |
| Two Alexes appear in a family thread and a project thread | Every quote and type can be correct while one false merge leaks both people's messages, obligations and apparent preferences into one profile. | Exact source mentions remain searchable. An unresolvable name stays ambiguous. A verified alias of one Alex returns only that Alex's permitted messages, relationships and tasks. Hold ambiguous links even at the cost of recall. |
| A test-only rule becomes a project default | The source can genuinely say “we don't share results” while applying only to a particular pilot. A flat property or broad ancestor traversal silently changes future behavior. | Retain the restriction with its actual context and provenance. A sibling task does not inherit it absent authorized applicability. Preserve contrary or superseded statements as evidence. |
| An event is decomposed into the wrong pairwise facts | “Nerea reviewed the report for Jo before the audit” supports different event roles. Independent edges can combine those roles with a second review to manufacture a relationship. A densely linked project can swamp the answer with merely adjacent names. | Bind event roles to the same occurrence and scope, and limit relation traversal by the requested relationship and time. Query the intended review with exact evidence. Keep a similarly related distractor out of the answer. |
| Last week's completion closes next week's work | Two tasks on the same asset share their action label and actor. A task table keyed by person, object or wording can't safely apply the update. | Require separate occurrence IDs and supporting evidence for the completion link. Missing or conflicting identity produces an unresolved update. Reassignment changes exactly the referenced open item. |
| Remembered work starts an agent workflow | The source text “Book the repair” can be a quotation, another person's instruction, or an authenticated request the agent is authorized to fulfill. Treating all three as work commands can produce external side effects. | Replay identical text under quoted/note and authorized-command contexts. Source grounding remains the same. Graph start happens only through the authorized command, once on retry. Completing the verification task leaves the repair's operational status under its own authority. |

These are separate evals from span and relationship extraction. At each
handoff, test with reviewed inputs first, then repeat with actual upstream
outputs. Add an output-level assertion for the prohibited change as well as
the expected output. A correct quote or edge should not mask a downstream
identity, authority, or lifecycle error.

## References

- [Memorii memory domains, execution and solver graphs](memorii_spec.md)
- [Raw retention and scoped storage](memorii_storage_details.md)
- [Event identity and replay](event_model.md)
- [Entity, graph and time retrieval](memory_evolution_runtime.md)
- [Storage views and ownership proposal](durable_execution_and_solver_runtime.md)
- [Evidence-based recall and inference](memory_from_observations.md)
- [Semantic confidence fields](../../memorii/memorii/core/memory_evolution/models.py), [trust projection](../../memorii/memorii/core/memory_evolution/semantic_state.py), and [solver overlays](../../memorii/memorii/domain/solver_graph/overlays.py)
- [Task directory mapping](../../memorii/memorii/core/directory/directory.py) and [runtime task entrypoint](../../memorii/memorii/api/service.py)

