# Persona-derived extraction vocabulary

- Work ID: persona-extraction-vocabulary
- Work type: design
- Delivery fidelity: Level 1, reviewable vocabulary and validation plan
- Status: active
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [General multilingual graph extraction](general-graph-extraction.design.plan.md)
- Related implementation: [Extraction recovery fixes](extraction-recovery-fixes.implementation.plan.md)
- Candidate data: [Persona starter vocabulary](../../../evals/source_extraction/vocabulary/persona-starter-v1.json)
- Job-to-concept data: [Persona jobs](../../../evals/source_extraction/vocabulary/persona-jobs-v1.json)
- Review examples: [Vocabulary contrast cases](../../../evals/source_extraction/vocabulary/contrast-cases-v1.json)
- Sources: [Memorii specification](../../design/memorii_spec.md), [learned ontology](../../design/learned_ontology.md), [base catalog](../../design/learned_ontology_base_catalog.md), [persona journeys](../../design/long_running_release_evaluation.md), and the unchanged 50-note extraction corpus.

## Objective

Create an extensible starter vocabulary for the Stanza backup by working from
what users need their agents to remember and do. Treat language entries as
reviewable hints for candidate extraction, not a closed set of entity or
relationship types, a grammar, or proof of fact. The configurable Luna primary
must continue to support unseen types and relationships. English and Spanish
are initial language data; additional languages must not require changes to a
shared extraction engine.

This is a **data and evaluation prototype**, not a claim that the vocabulary
is installed, that Stanza uses it, or that any relationship can be committed.
The user authorized creating the vocabulary after considering curated terms;
that does not authorize reinstating English/Spanish sentence-pattern code.

## Starting evidence

- The release evaluation names 13 owner-approved persona coverage families.
  These are scenarios to cover, not measured market frequencies.
- The ontology design derives 20 work personas, 20 root entity types, seven
  home subtypes, 53 semantic relations, and a separate user-context preference
  record. Its base catalog is specified but explicitly not implemented.
- The prior Stanza prototype matched 56/76 directed relations on the 50-note
  development corpus using curated vocabulary and role rules. The current
  Stanza-only Hermes evaluation matched 0/76 relations and 24/160 exact typed
  entities. These are not comparable committed-graph results, and neither
  establishes generalization.
- The 50-note corpus remains unchanged; its SHA-256 is
  `37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5`.

## Work backward from jobs

The table identifies information an agent must carry forward to do the job.
It does not require a specific wording, identity type or predicate when the
source instead supports a different open-ended meaning.

| Persona | Job to be done | Information and relationships needed |
| --- | --- | --- |
| Home assistant | Reconcile a schedule conflict, respect a standing priority and continue a draft. | People, appointments, time and place; participants, assignments and changes; confirmed preference and scoped exception; document and current version. |
| Product manager | Triage an issue against an agreed MVP and sequence a release. | Goal, project, issue, work item, decision and milestone; ownership, impact, dependency, priority, decision scope and due/status history. |
| Software engineer | Continue an accepted design and revisit a rejected option when constraints change. | Project, issue, document, decision, option and constraint; authorship, dependency, rationale, approval, supersession and affected work. |
| Sales or account executive | Follow through on a customer commitment after the contact or terms change. | Person, organization, account, opportunity, agreement, message and work item; account ownership, counterparty, stage, commitment, recipient, due time and exception. |
| Marketer | Continue a campaign using the current audience, message and approved claims. | Campaign/project, audience, document, message, event, product and decision; authorship, audience, approval, subject, version and supersession. |
| Small-business owner | Replan a supplier delay while meeting a customer promise. | Supplier/customer roles, organization, agreement, obligation, issue, work item and date; counterparty, dependency, due date, owner, commitment and escalation rule. |
| Chief of staff | Prepare an authorized briefing and track delegated commitments. | People, groups, workstreams, decisions, work items, messages and dates; assignment, status, deadline, reporting line, source and audience scope. |
| HR business partner | Continue a case under the applicable policy and explain a historical decision. | People, roles, case/issue, policy, decision, work item and event; assignment, applicability, rationale, supersession, allowed audience and follow-up. |
| Recruiter | Reschedule with changed availability and retain the correct candidate and requisition. | Person, opportunity/requisition, role, event, message and time; participation, assignment, stage, availability, communication and change. |
| Customer support specialist | Resume a case using prior troubleshooting and promised updates. | Issue, product, work item, message, decision and person; reporter, affected item, assignee, attempted/resolved action, status, promise and escalation. |
| IT service operations lead | Continue an incident across shifts with current evidence and unresolved actions. | Service, asset, incident/issue, event, work item, finding and person; affected asset, maintenance, assignment, status, evidence and ruled-out hypothesis. |
| Finance controller | Prepare a close handoff using the correct period, adjustment and approval. | Account, obligation, amount, document, decision, event and time period; owed-by/to, amount, evidence, due date, approval, variance and scope. |
| Researcher or analyst | Revise a conclusion after new evidence without losing provenance. | Finding, evidence, document, decision, person and time; authorship, subject, supports/refutes, revision, attribution and uncertainty. |

The 20 organizational personas and ten home scenarios in the base catalog
provide additional coverage, including QA, design, recruiting, legal,
caregiving and animal care. The structured job crosswalk also includes the
user's explicitly requested customer service, technical program manager,
Human Resources, marketer, account executive, customer success, executive
assistant and chief of staff. Customer service, technical support and customer
success are distinct jobs; executive assistance and chief of staff are also
distinct. The documented personas are a coverage set, not a list of the only
users or a claim about prevalence. The JSON connects each job to starter
concepts and clearly marked gaps.

## Vocabulary shape and boundaries

1. Reuse existing catalog identities and meanings where they fit. A term is a
   **candidate lexical hint**, not a new catalog alias or an authorization to
   write the relation. Do not infer a relation solely because a hint occurs.
2. Treat entities and relationships as extensible data. No entry is a required
   type/predicate allowlist. Retain unknown source-grounded types and labels as
   candidates instead of coercing them into a nearby listed type.
3. Record language, concept, meaning, direction and ambiguous usage separately.
   Candidate phrases can help discover evidence; they cannot determine subject,
   object, polarity, attribution, certainty or temporal state by themselves.
   No regular expressions or hand-authored sentence frames are part of this
   vocabulary.
4. A relation must retain exact source evidence, direction, source/author,
   polarity, commitment, time and change. The existing domain validation,
   candidate/commit policy, user scope and transactional writer still apply.
   Preserve an unsupported or ambiguous suggestion without describing it as a
   validated fact.
5. `Preference` remains a separate user-context record with its own lifecycle;
   it is not an invented semantic graph predicate. A task/event mention is not
   automatically an execution action, and a vendor role does not invent a
   named vendor organization.
6. Do not present the catalog's 53 IDs as already shipped. Data not covered by
   an existing catalog row is listed separately as a proposed extension, not
   silently promoted into the approved catalog.

### Concrete handoff

For “At the handoff this morning, I recorded Lina Valdez as the owner of
Seabrook Recall. Amir will handle the vendor call”, a useful proposal retains:

- `Seabrook Recall` as the project and `Lina Valdez` as a person; the source
  supports the project-owned-by relationship in that direction.
- `vendor call` as the work/event and `Amir` as the person assigned to handle
  it; `will` supports a planned action, not a completed call.
- `handoff` and `this morning` as event/time context when supported by the
  source. The source does not name a vendor, so the system must not invent one.

Lexical hints such as `owner` and `responsable` alone do not establish the
role, direction or assertion. They can also describe an absent owner, a
question, a quote or a different kind of responsibility.

## Proposed gaps beyond the existing catalog

Candidate extensions are driven by the jobs above, not treated as approved
catalog changes: decision rationale and rejected alternatives; evidence that
supports or refutes a finding; policy applicability and scoped exceptions;
commitments and their beneficiaries; explicit constraints and priorities;
audience/recipient and campaign intent; and incident hypotheses and
disposition. Each needs an unambiguous meaning, endpoint direction, source
evidence and lifecycle before it can become an installed canonical relation.
Where an existing typed relation or the separate preference/decision/execution
owner already captures the job, reuse that owner instead of duplicating it.

## Verification and acceptance

- Check every starter entity and existing relation against the 20-type and
  53-row catalog ledgers, with no duplicate IDs. Keep proposed extensions
  clearly separate. Confirm each listed persona and home journey has at least
  one traceable job-to-concept connection; do not infer real-world frequency.
- Independently inspect English and Spanish hints for sense and direction.
  Common polysemous terms must have a counterexample. A lexical hint alone
  must not create a fact, and the absence of a hint must not forbid an unseen
  type or relation.
- Keep the original 50 examples frozen. Measure the actual class and installed
  Hermes paths separately: entity spans/types, ordered relationships, exact
  citations, event state, false positives, abstention, and proposed versus
  committed/readable records. Include explicit negation, quotation,
  conditionality, correction, attribution and unknown values.
- Before claiming generalization, author independent persona-derived examples
  with unseen people, types, relationships and phrasing, and languages beyond
  English/Spanish when packs exist. Keep those examples separate from vocabulary
  authoring and do not tune against the final evaluation split.
- A future implementation needs a separate implementation WorkPlan and a
  demonstrated source-semantic qualification path. Vocabulary coverage alone
  does not prove that Stanza can infer relationships or meet the old score.

## Current evidence and decisions

- 2026-12-04: The user asked for vocabulary derived from personas and jobs,
  after considering curated vocabulary. Existing catalog IDs and persona
  evidence are reused as a starter, not treated as the complete universe.
- 2026-12-04: The user explicitly requested customer service, technical
  program management, HR, marketing, account executive, customer success,
  executive assistant and chief of staff, as well as broader coverage. Add
  distinct job records for distinct needs and use existing documented
  organizational and home coverage as the starting floor.
- 2026-12-04: The user continues to require Luna first, Stanza after three
  failed calls, multilingual support and no hardcoded English/Spanish grammar.
  The separate runtime implementation remains active.
- Two independent reviews confirmed the 20 entity roots, seven subtype parents
  and 53 relation IDs, directions, meanings and coverage codes against the
  catalog. They found Level 1 data gaps: the handoff's `handle` cue,
  time/state/negation/attribution hints, missing persona-to-entry links and
  endpoint types, ambiguous surface orientation, concrete counterexamples and
  a commitment described as a binary edge. These were confirmed as design and
  data gaps, not demonstrated defects in a shipped runtime.
- Remediation adds the requested roles and documented work/home personas; a
  structured job-to-concept crosswalk; distinct qualifiers and proposed types;
  cautious handle/owner/role hints; separate actor, action and recipient
  commitment roles; and EN/ES author contrast examples. The examples are not
  an independently labeled holdout. The local vocabulary validator checks 20
  roots, seven subtypes, 53 relation rows, seven proposed relations, 38 persona
  jobs, ten home journeys and 24 author examples against their source ledgers.
  It checks references and exact quotes, not translation quality, extraction,
  catalog approval or runtime support.
- The candidate vocabulary and its language hints are **not yet independently
  re-reviewed after remediation or empirically qualified**. The earlier live
  Luna prototype score used a closed schema; the new open-label adaptation has
  not been live-run.

## Next action

Validate the candidate vocabulary against the persona jobs and existing
catalog, review ambiguous English/Spanish hints, and record the result.
