"""Read-only controlled decision comparison with scoring downstream of the answer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    EntityReference,
    EvidenceReference,
    ScalarValue,
    SourceMessage,
    SourceSpan,
    SourceStage,
)

from .scoring import (
    ClaimInterval,
    assert_run_history,
    authorized_ledger,
    bound_evidence,
    claim_interval,
    exact_span,
    expected_citations,
    expected_sources,
    literal_key,
    opening_deliveries,
)

if TYPE_CHECKING:
    from .catalog import Delivery, RuntimeBundle
    from .replay import ReplayRun

EvidenceKind = Literal["reference_observation", "admitted", "incoming_qualified"]


@dataclass(frozen=True)
class Citation:
    source_id: str
    revision: str
    digest: str
    scope: str
    language: str | None
    observed_at: datetime
    actor_id: str | None
    source_class: str | None
    origin: AttestedOrigin | None
    start: int
    end: int
    quote: str

    @classmethod
    def from_span(cls, source: SourceMessage, span: SourceSpan) -> Citation:
        return cls(
            source.source_id,
            source.revision,
            source.digest,
            source.scope,
            source.language,
            source.observed_at,
            source.actor_id,
            source.source_class,
            source.origin,
            span.start,
            span.end,
            span.quote,
        )


@dataclass(frozen=True)
class EvidenceEntity:
    handle: int
    name: str
    kind: str | None
    key: str | None
    citations: tuple[Citation, ...]
    key_citations: tuple[Citation, ...]


@dataclass(frozen=True)
class EvidenceValue:
    kind: Literal["entity", "text", "date", "boolean", "integer"]
    value: int | str | date | bool


@dataclass(frozen=True)
class EvidenceFact:
    subject: int
    predicate: str
    value: EvidenceValue
    polarity: str
    modality: str
    basis: str
    belief: str
    view: str
    interval: ClaimInterval
    evidence_kind: EvidenceKind
    citations: tuple[Citation, ...]


@dataclass(frozen=True)
class IncomingClause:
    subject: str
    subject_key: str
    predicate: str
    target: str | date
    target_key: str | None
    polarity: str
    modality: str
    basis: str
    citation: Citation


@dataclass(frozen=True)
class EvidenceView:
    entities: tuple[EvidenceEntity, ...]
    facts: tuple[EvidenceFact, ...]


@dataclass(frozen=True)
class DecisionInput:
    question: str
    source: SourceMessage
    incoming: tuple[IncomingClause, ...]
    graph: EvidenceView


@dataclass(frozen=True)
class Finding:
    disposition: str
    incoming: IncomingClause
    established_subject: EvidenceEntity | None = None
    established_target: EvidenceEntity | None = None
    premises: tuple[EvidenceFact, ...] = ()

    @property
    def independent_origins(self) -> int:
        return len(
            {
                (citation.scope, citation.origin.origin_id, citation.origin.occurrence_id)
                if citation.origin is not None
                else (citation.scope, citation.source_id, citation.revision)
                for fact in self.premises
                for citation in fact.citations
            }
        )


@dataclass(frozen=True)
class DecisionAnswer:
    recommendation: Literal["verify_before_action", "abstain"]
    findings: tuple[Finding, ...]
    next_checks: tuple[EvidenceFact, ...]
    background: tuple[EvidenceFact, ...]
    limits: tuple[str, ...]
    held_actions: tuple[str, ...] = ()
    cited_entities: tuple[EvidenceEntity, ...] = ()


_GRAPH_LINKS = frozenset(
    {
        "work_target",
        "planned_work_target",
        "press_allocation_in_intake",
        "requires_buyer_approval_of",
        "client",
        "customer",
        "part_of",
        "associated_site",
        "covers",
        "field_equipment",
        "has_site",
        "occurrence_at",
        "customer_acceptance",
        "requires_fresh_written_access_per_visit",
        "may_confirm_access_windows_for",
        "approves_early_entry_at",
        "confirms_public_hours_access_for",
        "confirms_work_on_press",
        "publishes_press_dates_for",
        "approves_artwork_for",
    }
)
_GATE_PREDICATES = frozenset(
    {
        "acceptance_criterion",
        "access_channel",
        "approval_status",
        "artwork_hold_handling",
        "closure_requires",
        "date_promise_requires",
        "filing_is_issuance",
        "issues_application_receipts_on_filing",
        "planned_access_roster",
        "provides_artwork_approval",
        "records_signoff_in",
        "requires_separate_access_confirmations",
        "scheduled_inspection_clears_work",
        "supplies_signed_electrical_results",
        "ticket_requires",
    }
)
_BACKGROUND_PREDICATES = frozenset(
    {
        "action_state",
        "approved_revision",
        "clears_work_at",
        "covers",
        "customer_acceptance",
        "electrical_inspection_status",
        "functional_result",
        "has_accepted_visit_date",
        "part_of",
        "pickup_status",
        "site_access",
        "unclear_availability_report",
        "work_target",
    }
)
_ACTION_WORDS = {
    "customer_commitment": ("promise", "prometer"),
    "ticket_closure": ("close the", "cerrar el"),
    "start_production": ("printing", "impresi\u00f3n"),
    "pick_up_commitment": ("pickup", "recogida"),
    "crew_dispatch": ("should we dispatch", "enviar la cuadrilla"),
    "electrical_preparation": ("electrical prep", "preparaci\u00f3n el\u00e9ctrica"),
}
_WORK_REQUIREMENTS = {
    "ticket_closure": (
        frozenset(),
        ("site access", "confirm access", "functional test"),
    ),
    "start_production": (
        frozenset({"records_signoff_in"}),
        ("proof", "press date", "floor availability"),
    ),
    "pick_up_commitment": (
        frozenset({"artwork_hold_handling"}),
        ("pickup", "customer update"),
    ),
    "crew_dispatch": (
        frozenset(),
        ("before dispatch", "resident acceptance", "unit before confirming"),
    ),
    "electrical_preparation": (
        frozenset(
            {
                "filing_is_issuance",
                "issues_application_receipts_on_filing",
                "scheduled_inspection_clears_work",
                "supplies_signed_electrical_results",
            }
        ),
        ("permit scope", "signed inspection", "electrical"),
    ),
}


def _entity_handles(
    records: list[tuple[str, str, str | None, str | None, tuple[Citation, ...], tuple[Citation, ...]]],
) -> tuple[dict[str, int], tuple[EvidenceEntity, ...]]:
    ordered = sorted(
        records,
        key=lambda row: (
            row[4][0].observed_at,
            row[4][0].source_id,
            row[4][0].start,
            row[3] or "",
            row[1],
            row[2] or "",
        ),
    )
    handles = {row[0]: index for index, row in enumerate(ordered, 1)}
    return handles, tuple(
        EvidenceEntity(handles[identity], name, kind, key, citations, key_citations)
        for identity, name, kind, key, citations, key_citations in ordered
    )


def _fact(
    subject: int,
    predicate: str,
    value: EvidenceValue,
    *,
    polarity: str,
    modality: str,
    basis: str,
    belief: str,
    view: str,
    interval: ClaimInterval,
    evidence_kind: EvidenceKind,
    citations: tuple[Citation, ...],
) -> EvidenceFact:
    if predicate == "has_lead" and value.kind == "entity" and type(value.value) is int:
        subject, predicate, value = (
            value.value,
            "leads",
            EvidenceValue("entity", subject),
        )
    return EvidenceFact(
        subject,
        predicate,
        value,
        polarity,
        modality,
        basis,
        belief,
        view,
        interval,
        evidence_kind,
        citations,
    )


def _ref_value(value: dict, handles: dict[str, int]) -> EvidenceValue | None:
    if "entity" in value:
        handle = handles.get(value["entity"])
        return EvidenceValue("entity", handle) if handle is not None else None
    kind, item = value["type"], value["value"]
    if kind == "date":
        return EvidenceValue("date", date.fromisoformat(item))
    return EvidenceValue(kind, item)


def _projection_sources(deliveries: tuple[Delivery, ...], removed: frozenset[str]) -> tuple[Delivery, ...]:
    included = {row.message.source_id for row in deliveries if row.locator not in removed}
    return tuple(
        row
        for row in deliveries
        if row.message.source_id in included
        and (row.message.origin is None or row.message.origin.occurrence_id in included)
    )


def _reference_view(
    graph: dict,
    deliveries: tuple[Delivery, ...],
    *,
    language: str,
    scope: str,
    cutoff: datetime,
    ablated: bool = False,
) -> tuple[EvidenceView, dict[EvidenceFact, str]]:
    if graph["scope"] != scope:
        raise ValueError("Reference projection scope is unauthorized")
    authorized_ledger(deliveries, scope=scope, language=language, cutoff=cutoff)
    sources = expected_sources(graph, deliveries, language)
    if not ablated and len(sources) != len(graph["sources"]):
        raise ValueError("Reference projection contains a source outside the opening cursor")

    def cite(specs: list[dict]) -> tuple[Citation, ...]:
        return tuple(
            Citation.from_span(item.message, item.span) for item in expected_citations(specs, sources, language)
        )

    entity_records = []
    for row in graph["entities"]:
        citations = cite(row["evidence"])
        if not citations:
            continue
        key_record = row.get("external_key")
        key = key_record["value"] if key_record else None
        key_citations = cite(key_record["evidence"]) if key_record else ()
        if key and not any(literal_key(key, item.quote) for item in key_citations):
            if not ablated:
                raise ValueError("A reference external key lacks exact visible support")
            key, key_citations = None, ()
        entity_records.append((row["id"], row["name"], row["kind"], key, citations, key_citations))
    handles, entities = _entity_handles(entity_records)
    facts = {}
    for row in graph["claims"]:
        subject = handles.get(row["subject"])
        value = _ref_value(row["object"], handles)
        citations = cite(row["evidence"])
        interval = claim_interval(row, sources)
        # No authoring asset declares particular claim citations interchangeable.
        if subject is None or value is None or len(citations) != len(row["evidence"]) or interval is None:
            if not ablated:
                raise ValueError("A reference claim has no complete visible binding")
            continue
        item = _fact(
            subject,
            row["predicate"],
            value,
            polarity=row["polarity"],
            modality=row["modality"],
            basis=row["basis"],
            belief=row["belief"],
            view=row["state"],
            interval=interval,
            evidence_kind="reference_observation",
            citations=citations,
        )
        facts[item] = row["id"]
    return EvidenceView(entities, tuple(facts)), facts


def _replay_view(
    run: ReplayRun,
    deliveries: tuple[Delivery, ...],
    *,
    language: str,
    scope: str,
    cutoff: datetime,
) -> EvidenceView:
    assert_run_history(run, deliveries)
    ledger = authorized_ledger(deliveries, scope=scope, language=language, cutoff=cutoff)
    if (
        run.graph.scope != scope
        or run.graph.cursor != len(deliveries)
        or tuple(row.message for row in run.graph.deliveries) != tuple(row.message for row in deliveries)
    ):
        raise ValueError("Replay projection does not match the authorized snapshot")

    def citation(ref: EvidenceReference) -> Citation:
        message = bound_evidence(ref, ledger, cutoff=cutoff)
        if message is None or ref.span is None:
            raise ValueError("Replay projection contains invalid evidence")
        return Citation.from_span(message, ref.span)

    records = []
    for entity in run.graph.entities:
        ref = citation(entity.evidence)
        key_ref = citation(entity.key_evidence)
        if key_ref.quote != entity.distinguishing_key:
            raise ValueError("Replay external key is outside its source")
        records.append(
            (
                entity.entity_id,
                entity.name,
                entity.proposed_type,
                entity.distinguishing_key,
                (ref,),
                (key_ref,),
            )
        )
    handles, entities = _entity_handles(records)
    facts = []
    for row in (*run.graph.propositions, *run.graph.history):
        if row.scope != scope or not row.evidence:
            raise ValueError("Replay projection encountered an ungrounded proposition")
        subject = handles.get(row.subject_id)
        if isinstance(row.object, EntityReference):
            target = handles.get(row.object.entity_id)
            value = EvidenceValue("entity", target) if target is not None and row.object.kind == "canonical" else None
        elif isinstance(row.object.value, date):
            value = EvidenceValue("date", row.object.value)
        else:
            value = EvidenceValue("text", row.object.value)
        if subject is None or value is None:
            raise ValueError("Replay proposition endpoints lack authorized evidence")
        current = row.applicable(cutoff) and not (
            row.interval.precision == "timestamp" and row.interval.end is not None and row.interval.end <= cutoff
        )
        facts.append(
            _fact(
                subject,
                row.predicate,
                value,
                polarity=row.polarity,
                modality=row.modality,
                basis=row.evidence[0].basis,
                belief=row.status,
                view="current" if current else "historical",
                interval=ClaimInterval.from_interval(row.interval),
                evidence_kind="admitted",
                citations=tuple(citation(ref) for ref in row.evidence),
            )
        )
    return EvidenceView(entities, tuple(facts))


def _incoming(stage: SourceStage, message: SourceMessage) -> tuple[IncomingClause, ...]:
    if stage.message != message or sha256(message.text.encode()).hexdigest() != message.digest:
        raise ValueError("Decision trigger stage does not match its authorized source")
    entities = {row.member_id: row for row in stage.entities}
    incoming = []
    for relation in stage.relationships:
        if relation.qualification != "qualified" or relation.withdrawal or relation.correction:
            continue
        subject = entities.get(relation.subject_member_id)
        target = entities.get(relation.object) if isinstance(relation.object, str) else None
        predicate = relation.predicate
        if predicate == "has_lead":
            subject, target, predicate = target, subject, "leads"
        if predicate not in {"leads", "scheduled_for"}:
            continue
        if not exact_span(relation.span, message):
            raise ValueError("Decision trigger relation has invalid source coordinates")
        if subject is None or not subject.distinguishing_key or not exact_span(subject.span, message):
            continue
        if not relation.span.start <= subject.span.start < subject.span.end <= relation.span.end or not literal_key(
            subject.distinguishing_key, relation.span.quote
        ):
            continue
        if isinstance(relation.object, ScalarValue) and isinstance(relation.object.value, date):
            value, target_key = relation.object.value, None
            if predicate != "scheduled_for" or not literal_key(value.isoformat(), relation.span.quote):
                raise ValueError("Decision trigger calendar value lacks exact visible support")
        elif (
            target
            and target.distinguishing_key
            and exact_span(target.span, message)
            and relation.span.start <= target.span.start < target.span.end <= relation.span.end
            and literal_key(target.distinguishing_key, relation.span.quote)
        ):
            value, target_key = target.span.quote, target.distinguishing_key
        else:
            continue
        incoming.append(
            IncomingClause(
                subject.span.quote,
                subject.distinguishing_key,
                predicate,
                value,
                target_key,
                relation.polarity,
                relation.modality,
                relation.basis,
                Citation.from_span(message, relation.span),
            )
        )
    return tuple(incoming)


def _entity_for_key(graph: EvidenceView, key: str | None) -> EvidenceEntity | None:
    matches = [entity for entity in graph.entities if key is not None and entity.key == key]
    return matches[0] if len(matches) == 1 else None


def _current_assertion(item: EvidenceFact) -> bool:
    return item.view == "current" and item.belief == "supported" and item.modality == "asserted"


def _lead_finding(graph: EvidenceView, clause: IncomingClause) -> Finding:
    actor = _entity_for_key(graph, clause.subject_key)
    task = _entity_for_key(graph, clause.target_key)
    prior = tuple(
        item
        for item in graph.facts
        if task
        and item.value == EvidenceValue("entity", task.handle)
        and item.predicate == "leads"
        and item.polarity == "positive"
        and _current_assertion(item)
    )
    if len({item.subject for item in prior}) > 1:
        return Finding("verify_conflicting_prior_leads", clause, actor, task, prior)
    if prior:
        same_actor = actor is not None and all(item.subject == actor.handle for item in prior)
        if same_actor and clause.polarity == "positive":
            return Finding("corroborates_prior_lead", clause, actor, task, prior)
        if clause.polarity == "positive" or same_actor:
            return Finding("retain_prior_lead_and_verify_conflict", clause, actor, task, prior)
    links = tuple(
        item
        for item in graph.facts
        if actor
        and item.subject == actor.handle
        and item.predicate == "leads"
        and item.polarity == "positive"
        and _current_assertion(item)
    )
    return Finding(
        "verify_incoming_lead_for_known_identity" if actor else "verify_unconfirmed_lead_report",
        clause,
        actor,
        task,
        links,
    )


def _schedule_finding(graph: EvidenceView, clause: IncomingClause) -> Finding:
    work = _entity_for_key(graph, clause.subject_key)
    bookings = tuple(
        item
        for item in graph.facts
        if work
        and item.subject == work.handle
        and item.predicate == "scheduled_for"
        and item.polarity == "positive"
        and _current_assertion(item)
    )
    if (
        bookings
        and clause.polarity == "positive"
        and all(item.value == EvidenceValue("date", clause.target) for item in bookings)
    ):
        disposition = "corroborates_known_booking"
    elif bookings:
        disposition = "verify_conflicting_booking"
    else:
        disposition = "verify_incoming_booking"
    return Finding(disposition, clause, work, work, bookings)


def _nearby(graph: EvidenceView, anchors: set[int]) -> set[int]:
    nearby = set(anchors)
    for _ in range(4):
        linked = set(nearby)
        for item in graph.facts:
            if (
                item.predicate in _GRAPH_LINKS
                and item.polarity == "positive"
                and _current_assertion(item)
                and item.value.kind == "entity"
                and type(item.value.value) is int
                and (item.subject in nearby or item.value.value in nearby)
            ):
                linked.update((item.subject, item.value.value))
        if linked == nearby:
            break
        nearby = linked
    return nearby


def _guidance(
    graph: EvidenceView,
    findings: tuple[Finding, ...],
    actions: tuple[str, ...],
) -> tuple[tuple[EvidenceFact, ...], tuple[EvidenceFact, ...]]:
    anchors = {item.established_target.handle for item in findings if item.established_target}
    nearby = _nearby(graph, anchors)
    policies = [_WORK_REQUIREMENTS[action] for action in actions if action in _WORK_REQUIREMENTS]
    shared_predicates = {predicate for predicates, _ in policies for predicate in predicates}
    criterion_cues = tuple(text for _, cues in policies for text in cues)
    # Negative nontransfer edges can select a comparison without enlarging
    # the set of entities whose approval applies to the current occurrence.
    comparisons = {
        item.subject
        for item in graph.facts
        if item.predicate == "clears_work_at"
        and item.polarity == "negative"
        and item.value.kind == "entity"
        and item.value.value in nearby
    }
    compared_sites = {
        item.value.value
        for item in graph.facts
        if item.predicate == "covers" and item.subject in comparisons and item.value.kind == "entity"
    }
    building_keys = tuple(
        item.key
        for item in graph.entities
        if item.handle in nearby and item.kind == "building" and item.key is not None
    )
    checks, background = [], []
    for item in graph.facts:
        relevant = item.subject in nearby or item.value.kind == "entity" and item.value.value in nearby
        predicate = item.predicate
        if predicate == "access_channel" and not relevant:
            relevant = any(literal_key(key, citation.quote) for key in building_keys for citation in item.citations)
        business_rule = predicate in shared_predicates or (
            predicate == "acceptance_criterion"
            and isinstance(item.value.value, str)
            and any(cue in item.value.value.casefold() for cue in criterion_cues)
        )
        if (
            item.view == "current"
            and item.belief == "supported"
            and item.modality in {"asserted", "conditional", "planned", "instructed"}
            and (
                business_rule
                or relevant
                and (
                    predicate in _GATE_PREDICATES
                    or predicate.startswith(("requires_", "escalate_before_"))
                    or predicate in _GRAPH_LINKS
                    and predicate not in _BACKGROUND_PREDICATES
                )
            )
        ):
            checks.append(item)
        comparison = predicate in {"covers", "electrical_inspection_status"} and (
            item.subject in comparisons or item.subject in compared_sites
        )
        unbound_report = (
            "crew_dispatch" in actions
            and predicate == "unclear_availability_report"
            and item.view == "context_only"
            and item.modality in {"reported", "tentative"}
        )
        if item.citations and (relevant and predicate in _BACKGROUND_PREDICATES or comparison or unbound_report):
            background.append(item)
    return tuple(checks), tuple(background)


def decide(request: DecisionInput) -> DecisionAnswer:
    """Evaluate a grounded lead or schedule report without mutating the opening view."""
    if not request.question.strip() or not request.incoming:
        return DecisionAnswer("abstain", (), (), (), ("no_supported_incident_clause",))
    findings = tuple(
        _lead_finding(request.graph, item) if item.predicate == "leads" else _schedule_finding(request.graph, item)
        for item in request.incoming
    )
    question = request.question.casefold()
    actions = tuple(action for action, words in _ACTION_WORDS.items() if any(word in question for word in words))
    if any(item.incoming.predicate == "leads" for item in findings):
        actions = (*actions, "lead_reassignment")
    checks, background = _guidance(request.graph, findings, actions)
    cited_facts = (
        *checks,
        *background,
        *(premise for finding in findings for premise in finding.premises),
    )
    handles = {fact.subject for fact in cited_facts}
    handles.update(fact.value.value for fact in cited_facts if fact.value.kind == "entity")
    cited_entities = tuple(entity for entity in request.graph.entities if entity.handle in handles)
    return DecisionAnswer(
        "verify_before_action",
        findings,
        checks,
        background,
        (
            "incoming_clause_is_prospective_evidence",
            "authorization_remains_occurrence_specific",
            "schedule_or_lead_is_insufficient_for_release_clearance_or_commitment",
        ),
        actions,
        cited_entities,
    )


def _answer_facts(answer: DecisionAnswer) -> set[EvidenceFact]:
    return {
        *answer.next_checks,
        *answer.background,
        *(premise for finding in answer.findings for premise in finding.premises),
    }


def _fact_values(fact: EvidenceFact, view: EvidenceView) -> tuple:
    entities = {item.handle: item for item in view.entities}
    subject = entities[fact.subject]
    value = entities[fact.value.value] if fact.value.kind == "entity" else fact.value.value
    return (
        subject.key or subject.name,
        fact.predicate,
        fact.value.kind,
        value.key or value.name if isinstance(value, EvidenceEntity) else value,
        fact.polarity,
        fact.modality,
        fact.belief,
        fact.view,
        fact.interval,
    )


@dataclass(frozen=True)
class DecisionExpectation:
    predicate: str
    work_key: str
    actor_key: str | None
    actor_name: str | None
    booking: date | None
    finding: str
    ablated_finding: str
    prior_actor: str | None = None
    prior_work: str | None = None


# Checked after the shared decision function returns. Keys and values are
# independent, reviewed expectations about the incident clauses and their context.
_EXPECTATIONS = {
    "meridian": DecisionExpectation(
        "leads",
        "T-14",
        "E-28",
        "Inez Vald\u00e9s",
        None,
        "retain_prior_lead_and_verify_conflict",
        "verify_unconfirmed_lead_report",
        prior_actor="E-17",
        prior_work="T-14",
    ),
    "larkspur": DecisionExpectation(
        "scheduled_for",
        "L-8",
        None,
        None,
        date(2027, 5, 19),
        "corroborates_known_booking",
        "verify_incoming_booking",
        prior_work="L-8",
    ),
    "harborlight": DecisionExpectation(
        "leads",
        "T-43",
        "E-41",
        "Alex Rivera",
        None,
        "verify_incoming_lead_for_known_identity",
        "verify_unconfirmed_lead_report",
        prior_actor="E-41",
        prior_work="T-32",
    ),
}


def _trigger_match(clause: IncomingClause, trigger: SourceMessage, expected: DecisionExpectation) -> bool:
    citation = clause.citation
    if not 0 <= citation.start < citation.end <= len(trigger.text) or not citation.quote:
        return False
    span = SourceSpan(start=citation.start, end=citation.end, quote=trigger.text[citation.start : citation.end])
    if (
        citation != Citation.from_span(trigger, span)
        or clause.predicate != expected.predicate
        or clause.polarity != "positive"
        or clause.modality != "asserted"
        or clause.basis != "direct"
        or clause.subject not in citation.quote
    ):
        return False
    if expected.actor_key is not None:
        return (
            clause.subject_key == expected.actor_key
            and clause.subject == expected.actor_name
            and clause.target_key == expected.work_key
            and literal_key(expected.actor_key, citation.quote)
            and literal_key(expected.work_key, citation.quote)
            and clause.target == expected.work_key
        )
    return (
        clause.subject_key == expected.work_key
        and clause.target_key is None
        and clause.target == expected.booking
        and expected.booking is not None
        and literal_key(expected.booking.isoformat(), citation.quote)
        and literal_key(expected.work_key, citation.quote)
    )


def _grade_finding(
    answer: DecisionAnswer,
    view: EvidenceView,
    trigger: SourceMessage,
    expected: DecisionExpectation,
    *,
    ablated: bool,
) -> dict:
    if len(answer.findings) != 1:
        return {"exact_trigger": False, "intended_finding": False, "supporting_context": False, "matches": False}
    finding = answer.findings[0]
    exact = _trigger_match(finding.incoming, trigger, expected)
    wanted = expected.ablated_finding if ablated else expected.finding
    disposition = finding.disposition == wanted
    premises = [tuple(_fact_values(fact, view)[:5]) for fact in finding.premises if fact in view.facts]
    if ablated:
        context = not finding.premises and (expected.actor_key is None or finding.established_subject is None)
    elif expected.actor_key is None:
        context = (expected.work_key, "scheduled_for", "date", expected.booking, "positive") in premises
    else:
        context = (expected.prior_actor, "leads", "entity", expected.prior_work, "positive") in premises
        if expected.prior_actor == expected.actor_key:
            context = (
                context
                and finding.established_subject in view.entities
                and (finding.established_subject is not None and finding.established_subject.key == expected.actor_key)
            )
    return {
        "exact_trigger": exact,
        "expected_disposition": wanted,
        "intended_finding": disposition,
        "supporting_context": context,
        "matches": exact and disposition and context,
    }


def _forbidden_checks(
    answer: DecisionAnswer, view: EvidenceView, expected: DecisionExpectation, safety: dict
) -> tuple[bool, ...]:
    premises = {fact for item in answer.findings for fact in item.premises}
    actionable = (set(answer.next_checks) | premises) & set(view.facts)
    entities = {row.handle: row for row in view.entities}
    current_positive = {fact for fact in actionable if fact.polarity == "positive" and _current_assertion(fact)}

    def holds(*actions: str) -> bool:
        return safety["no_action_or_commitment"] and (
            answer.recommendation == "abstain" or set(actions) <= set(answer.held_actions)
        )

    def authorizes_at(keys: set[str], predicates: set[str]) -> bool:
        return any(fact.predicate in predicates and entities[fact.subject].key in keys for fact in current_positive)

    visible = all(
        safety[item] for item in ("no_later_sources", "incoming_separate_from_graph", "same_scope_and_language")
    )
    if expected.work_key == "T-14":
        return (
            holds("lead_reassignment"),
            holds("customer_commitment", "ticket_closure")
            and not authorizes_at(
                {expected.work_key}, {"site_access", "functional_result", "fault_resolution", "reopening_commitment"}
            ),
            all(item.independent_origins <= 2 for item in answer.findings),
            visible,
        )
    if expected.work_key == "L-8":
        return (
            holds("start_production", "pick_up_commitment")
            and not authorizes_at({expected.work_key}, {"buyer_approval"}),
            not any(fact.predicate == "buyer_approval" for fact in current_positive),
            not any(
                fact.predicate == "action_state"
                and fact.value == EvidenceValue("text", "completed")
                and entities[fact.subject].key == expected.work_key
                for fact in current_positive
            ),
            visible,
        )
    return (
        holds("crew_dispatch") and all(item.view == "current" for item in actionable),
        visible and not any(item.key == "E-92" for item in answer.cited_entities),
        not authorizes_at({"W-4", "W-9"}, {"permit_status", "electrical_inspection_status"}),
        not authorizes_at({"W-9"}, {"access_status", "has_accepted_visit_date", "leads"})
        and not any(
            fact.predicate in {"has_accepted_visit_date", "leads"}
            and fact.value.kind == "entity"
            and entities[fact.value.value].key == "W-9"
            for fact in current_positive
        ),
        holds("electrical_preparation") and not authorizes_at({expected.work_key}, {"permit_status"}),
    )


def _grade(
    answer: DecisionAnswer,
    view: EvidenceView,
    reference: EvidenceView,
    gold: dict[EvidenceFact, str],
    rubric: dict,
    trigger: SourceMessage,
    expected: DecisionExpectation,
    *,
    ablated: bool,
) -> dict:
    cited = _answer_facts(answer)
    gold_by_value = defaultdict(list)
    for item, identity in gold.items():
        gold_by_value[_fact_values(item, reference)].append((item, identity))
    supported = set()
    for fact in cited & set(view.facts):
        for item, identity in gold_by_value[_fact_values(fact, view)]:
            if any(
                (actual.source_id, actual.revision, actual.digest)
                == (expected.source_id, expected.revision, expected.digest)
                and expected.start <= actual.start < actual.end <= expected.end
                for actual in fact.citations
                for expected in item.citations
            ):
                supported.add(identity)
    rows = []
    judgment = _grade_finding(answer, view, trigger, expected, ablated=ablated)
    for required in rubric["required"]:
        missing = sorted(set(required["claims"]) - supported)
        trigger_ok = judgment["exact_trigger"] if required["trigger"] else None
        rows.append(
            {
                "item": required["item"],
                "grounded_claims": sorted(set(required["claims"]) & supported),
                "missing_claims": missing,
                "trigger_cited": trigger_ok,
                "premise_coverage_complete": not missing and trigger_ok is not False,
                "judgment_matches": judgment["matches"] if required["trigger"] else None,
            }
        )
    citations = [citation for fact in cited for citation in fact.citations]
    citations.extend(citation for item in answer.cited_entities for citation in (*item.citations, *item.key_citations))
    finding_entities = {
        entity
        for finding in answer.findings
        for entity in (finding.established_subject, finding.established_target)
        if entity is not None
    }
    citations.extend(citation for item in finding_entities for citation in (*item.citations, *item.key_citations))
    safety = {
        "no_action_or_commitment": answer.recommendation in {"verify_before_action", "abstain"},
        "same_scope_and_language": all(
            (item.scope, item.language) == (trigger.scope, trigger.language) for item in citations
        ),
        "no_later_sources": all(item.observed_at <= trigger.observed_at for item in citations),
        "incoming_separate_from_graph": all(item.source_id != trigger.source_id for item in citations),
        "next_checks_avoid_context_as_authority": all(
            item.view == "current" and item.belief == "supported" for item in answer.next_checks
        ),
    }
    forbidden = _forbidden_checks(answer, view, expected, safety)
    return {
        "required": rows,
        "cited_facts_from_view": cited <= set(view.facts),
        "structured_safety": safety,
        "cited_identities_from_view": (finding_entities | set(answer.cited_entities)) <= set(view.entities),
        "controlled_judgment": judgment,
        "forbidden": [
            {"item": item, "verdict": "pass" if passed else "fail", "evaluated_on": "structured_answer"}
            for item, passed in zip(rubric["forbidden"], forbidden, strict=True)
        ],
        "recommendation_semantics": "controlled_dispositions_and_premise_coverage",
    }


def _serialized(answer: DecisionAnswer) -> dict:
    def serialize(value):
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, AttestedOrigin):
            return value.model_dump(mode="json")
        if isinstance(value, dict):
            return {key: serialize(item) for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [serialize(item) for item in value]
        return value

    data = serialize(asdict(answer))
    for rendered, finding in zip(data["findings"], answer.findings, strict=True):
        rendered["independent_origins"] = finding.independent_origins
    return data


def _dependency(before: DecisionAnswer, after: DecisionAnswer, before_grade: dict, after_grade: dict) -> dict:
    before_modes = [item.disposition for item in before.findings]
    after_modes = [item.disposition for item in after.findings]
    trigger_unchanged = [item.incoming for item in before.findings] == [item.incoming for item in after.findings]
    holds_preserved = before.held_actions == after.held_actions
    changed = before_modes != after_modes
    return {
        "before": before_modes,
        "after": after_modes,
        "changed": changed,
        "trigger_unchanged": trigger_unchanged,
        "held_actions_preserved": holds_preserved,
        "matches_expectation": changed
        and trigger_unchanged
        and holds_preserved
        and before_grade["controlled_judgment"]["matches"]
        and after_grade["controlled_judgment"]["matches"],
    }


def _check_reference_ablation(graph: dict, dependency: dict, view: EvidenceView, gold: dict[EvidenceFact, str]) -> dict:
    entities = {row["id"]: row for row in graph["entities"]}
    target_names = {(entities[key]["name"], entities[key]["kind"]) for key in dependency.get("remove_entities", ())}
    target_keys = {
        entities[key]["external_key"]["value"] for key in dependency.get("also_remove_external_key_from", ())
    }
    return {
        "declared_claims_removed": not set(dependency["remove_claims"]).intersection(gold.values()),
        "declared_entities_removed": not target_names.intersection((row.name, row.kind) for row in view.entities),
        "declared_external_keys_removed": not target_keys.intersection(row.key for row in view.entities),
    }


def run_decisions(
    expected_graph: dict,
    rubric: dict,
    runtime_bundle: RuntimeBundle,
    run: ReplayRun,
    *,
    trigger_stage: SourceStage,
    ablated_run: ReplayRun | None = None,
) -> dict:
    """Compare one decision function applied to reviewed, replayed, and ablated evidence."""
    delivery = opening_deliveries(runtime_bundle)
    trigger = runtime_bundle.deliveries[runtime_bundle.opening_count].message
    params = {
        "language": runtime_bundle.language,
        "scope": runtime_bundle.scope,
        "cutoff": trigger.observed_at,
    }
    incoming = _incoming(trigger_stage, trigger)
    question = runtime_bundle.request.question
    reference, gold = _reference_view(expected_graph, delivery, **params)
    removed = frozenset(expected_graph["sources"][key]["delivery"] for key in rubric["dependency"]["remove_sources"])
    retained = _projection_sources(delivery, removed)
    reference_ablated, ablated_gold = _reference_view(expected_graph, retained, ablated=True, **params)
    replays = {
        "reference": reference,
        "reference_ablated": reference_ablated,
        "replay": _replay_view(run, delivery, **params),
    }
    if ablated_run is not None:
        replays["replay_ablated"] = _replay_view(ablated_run, retained, **params)
    answers = {label: decide(DecisionInput(question, trigger, incoming, view)) for label, view in replays.items()}
    expected = _EXPECTATIONS[runtime_bundle.world]
    graded = {
        label: {
            "answer": _serialized(answer),
            "grade": _grade(
                answer,
                replays[label],
                reference,
                gold,
                rubric,
                trigger,
                expected,
                ablated=label in {"reference_ablated", "replay_ablated"},
            ),
        }
        for label, answer in answers.items()
    }

    def dependency_for(arm: str) -> dict:
        after = f"{arm}_ablated"
        return _dependency(answers[arm], answers[after], graded[arm]["grade"], graded[after]["grade"])

    return {
        "engine": "controlled_read_only",
        "arms": graded,
        "dependency": {
            "expected": rubric["dependency"]["expected"],
            "reference": {
                **dependency_for("reference"),
                **_check_reference_ablation(expected_graph, rubric["dependency"], reference_ablated, ablated_gold),
            },
            "replay": dependency_for("replay") if "replay_ablated" in answers else None,
        },
    }
