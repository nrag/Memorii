"""Interpret locally enrolled source statements and qualify exact booking roles."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from typing import Literal, get_args
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from memorii.core.semantic_ingestion.belief_entity_business_evidence import business_occurrences
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    BusinessEvidenceProfile,
    EffectiveInterval,
    EntityReference,
    EvidenceReference,
    ObservedActor,
    ScalarValue,
    SourceEntity,
    SourceEvidence,
    SourceEvidenceForm,
    SourceEvidenceGap,
    SourceEvidenceRole,
    SourceEvidenceRoleName,
    SourceMessage,
    SourceReference,
    SourceRelationship,
    SourceSpan,
    SourceStatement,
)
from memorii.core.semantic_ingestion.belief_entity_conversation import (
    _MONTHS,
    _WEEKDAYS,
    _date_part,
    _qualified_clock,
    _qualified_days,
)

BOOKING_ASSET = "booking_asset"
BOOKING_DELIVERY_TIME = "booking_delivery_time"
BOOKING_EVIDENCE_PREDICATES = (BOOKING_ASSET, BOOKING_DELIVERY_TIME)
_MAX_SOURCE_LENGTH = 16_384
_MAX_ITEMS = 32
_MAX_FUTURE_DAYS = 31
_KEY = re.compile(r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+")
_DAY_WITHOUT_WEEKDAY = re.compile(r"([A-Za-z]+) ([0-9]{1,2})(?:, ([0-9]{4}))?")
_REVISION = re.compile(r"[1-9][0-9]{0,8}")
_ENDPOINT_ROLES = frozenset({"asset_key", "card_key", "booking_key", "booked_party", "authority_label"})
_QUOTATION = re.compile(r'''["“”«»„]|(?<!\w)['‘’]|['‘’](?!\w)''')
_UNRELIABLE_FRAME = re.compile(
    r"\b(?:example|hypothetical|illustrative|mock|pretend|suppose|assume|imaginary|fictional|simulation|"
    r"draft|report was wrong|mistaken|retract(?:ed|ion)?|disregard|incorrect|ignore (?:the|my) (?:above|previous)|"
    r"not (?:actually|true)|merely quoting|(?:said|wrote|reported|claimed) (?:the following|this|that|below))\b",
    re.IGNORECASE,
)
Analysis = Literal["available", "unavailable", "coverage_limit"]


def _direct_origin(message: SourceMessage) -> AttestedOrigin | None:
    origin = message.origin
    if origin is not None and (origin.occurrence_id, origin.actor_id, origin.source_class) == (
        message.source_id, message.actor_id, message.source_class,
    ):
        return origin
    return None


def _source_span(match: re.Match[str], group: str) -> SourceSpan | None:
    start, end = match.span(group)
    return SourceSpan(start=start, end=end, quote=match[group]) if 0 <= start < end else None


def _zone(message: SourceMessage) -> ZoneInfo | None:
    if message.timezone is None:
        return None
    try:
        return ZoneInfo(message.timezone)
    except (ValueError, ZoneInfoNotFoundError):
        return None


def _upcoming_day(label: str, observed: date) -> date | None:
    candidates = _qualified_days(label, observed)
    if not candidates:
        if (weekday := _date_part(label, _WEEKDAYS)) is not None:
            candidates = (observed + timedelta(days=(weekday - observed.weekday()) % 7),)
        elif (match := _DAY_WITHOUT_WEEKDAY.fullmatch(label)) and (month := _date_part(match[1], _MONTHS)) is not None:
            candidates = tuple(
                day for delta in range(_MAX_FUTURE_DAYS + 1)
                if (day := observed + timedelta(days=delta)).month == month + 1
                and day.day == int(match[2]) and (match[3] is None or day.year == int(match[3]))
            )
    eligible = tuple(day for day in candidates if 0 <= (day - observed).days <= _MAX_FUTURE_DAYS)
    return eligible[0] if len(eligible) == 1 else None


def _local_instant(day: date | None, label: str | None, zone: ZoneInfo | None) -> datetime | None:
    clock = _qualified_clock(label) if label is not None else None
    if day is None or clock is None or zone is None:
        return None
    instant = datetime.combine(day, clock, tzinfo=zone)
    if (instant.utcoffset() != instant.replace(fold=1).utcoffset()
            or instant.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != instant.replace(tzinfo=None)):
        return None
    return instant


def _occurrence(
    message: SourceMessage, clause: SourceSpan, origin: AttestedOrigin | None,
    roles: tuple[SourceEvidenceRole, ...] = (), statement: SourceStatement | None = None,
) -> SourceEvidence:
    identity = sha256(message.model_dump_json().encode()).hexdigest()
    kind = statement.kind if statement is not None else "exact"
    occurrence_id = f"source:{identity}:{clause.start}:{clause.end}:{kind}"
    references = tuple(role.model_copy(update={
        "reference": EntityReference(kind="local", entity_id=f"{occurrence_id}:role:{role.role}:{role.span.start}"),
    }) if role.role in _ENDPOINT_ROLES or (kind == "actor_distinction" and role.role == "literal") else role for role in roles)
    return SourceEvidence(
        occurrence_id=occurrence_id,
        source=SourceReference.from_message(message), origin=origin,
        spans=tuple(dict.fromkeys((clause, *(role.span for role in roles)))), roles=references, statement=statement,
    )


def _interpret(
    message: SourceMessage, form: SourceEvidenceForm, origin: AttestedOrigin | None, match: re.Match[str],
) -> SourceEvidence | None:
    clause = _source_span(match, "clause")
    if clause is None or message.actor_id is None:
        return None
    roles = tuple(sorted((
        SourceEvidenceRole(role=role, span=span) for role in get_args(SourceEvidenceRoleName)
        if role in match.re.groupindex and (span := _source_span(match, role)) is not None
    ), key=lambda item: (item.span.start, item.span.end, item.role)))
    if len(dict.fromkeys((clause, *(role.span for role in roles)))) > 8:
        return None
    text = {role.role: role.span.quote for role in roles}
    asset, card, booking = text.get("asset_key"), text.get("card_key"), text.get("booking_key")
    keys = tuple(value for value in (asset, card, booking) if value is not None)
    if len(set(keys)) != len(keys) or any(_KEY.fullmatch(value) is None for value in keys):
        return None
    zone = _zone(message)
    observed = message.observed_at.astimezone(zone) if zone is not None else message.observed_at
    day = _upcoming_day(text["day"], observed.date()) if zone is not None and "day" in text else None
    delivery = _local_instant(day, text.get("clock"), zone)
    if delivery is not None and delivery.timestamp() < observed.timestamp():
        delivery = None
    deadline = _local_instant(day, text.get("deadline_clock"), zone)
    if deadline is not None and (delivery is None or not observed.timestamp() <= deadline.timestamp() < delivery.timestamp()):
        deadline = None
    previous_delivery = _local_instant(day, text.get("previous_clock"), zone)
    revision = text.get("revision_number")
    previous = text.get("previous_revision")
    if (revision is not None and not _REVISION.fullmatch(revision)
            or previous is not None and (not _REVISION.fullmatch(previous) or revision is None
                or int(previous) >= int(revision) or previous_delivery is None)):
        return None

    kind = form.kind
    effective = message.observed_at if kind in {"patch_observation", "latch_status", "signature_status"} else None
    if kind == "dry_inspection":
        effective = _local_instant(observed.date(), text.get("observed_clock"), zone)
        if effective is not None and effective.timestamp() > observed.timestamp():
            effective = None
    if kind == "signed_release" and (
        day is None or "clock" in text and delivery is None
        or None in (asset, card, text.get("booked_party"))
    ):
        return None
    gaps = []
    if kind in {"badge_claim", "radio_handle_claim"}:
        gaps.append(SourceEvidenceGap(field="literal", reason="not_independently_enrolled"))
    if kind == "booking_preserved" or kind == "booking" and previous is not None:
        gaps.append(SourceEvidenceGap(
            field="day" if kind == "booking_preserved" else "booked_party", reason="requires_prior_booking",
        ))
    temporal_roles: tuple[tuple[SourceEvidenceRoleName, date | datetime | None], ...] = (
        ("day", day), ("clock", delivery), ("deadline_clock", deadline), ("observed_clock", effective),
    )
    for role_name, qualified in temporal_roles:
        if role_name in text and qualified is None and not (kind == "booking_preserved" and role_name == "clock"):
            gaps.append(SourceEvidenceGap(field=role_name, reason="unqualified_calendar"))
    statement = SourceStatement(
        kind=kind, modality=form.modality, polarity="negative" if form.modality == "denied" else "positive",
        actor=ObservedActor(scope=message.scope, issuer_namespace=form.actor_issuer_namespace, actor_id=message.actor_id),
        asset_key=asset, card_key=card, booking_key=booking, booked_party=text.get("booked_party"),
        literal=text.get("literal") or (text.get("clock") if delivery is None else None),
        authority_label=text.get("authority_label"), booking_issuer_namespace=form.booking_issuer_namespace,
        effective_at=effective, delivery_day=day, delivery_at=delivery, deadline_at=deadline,
        revision_number=int(revision) if revision is not None else None,
        previous_revision=int(previous) if previous is not None else None,
        previous_delivery_at=previous_delivery, unresolved=tuple(gaps),
    )
    return _occurrence(message, clause, origin, roles, statement)


def extract_source_evidence(
    message: SourceMessage, forms: tuple[SourceEvidenceForm, ...],
    business_profile: BusinessEvidenceProfile | None = None,
) -> tuple[tuple[SourceEvidence, ...], Analysis | None]:
    """Re-derive the highest verified interpretation from complete local forms."""
    enrolled = tuple(form for form in forms if (form.scope, form.language) == (message.scope, message.language))
    if business_profile is not None and (business_profile.scope, business_profile.language) != (message.scope, message.language):
        business_profile = None
    if not enrolled and business_profile is None:
        return (), None
    if not 0 < len(message.text) <= _MAX_SOURCE_LENGTH:
        return (), "coverage_limit"
    if sha256(message.text.encode()).hexdigest() != message.digest:
        return (), "unavailable"
    origin = _direct_origin(message)
    statement_frame = not (_QUOTATION.search(message.text) or _UNRELIABLE_FRAME.search(message.text))
    witnessed: dict[str, set[SourceEvidence]] = defaultdict(set)
    for form in enrolled:
        if message.source_class not in form.source_classes or form.actors and message.actor_id not in form.actors:
            continue
        if origin is None and form.kind != "forwarded_report":
            continue
        if form.match_scope == "statement":
            if not statement_frame:
                continue
            matches = (match for match in re.finditer(form.pattern, message.text)
                       if _statement_boundary(message.text, match.start(), match.end()))
        else:
            match = re.fullmatch(form.pattern, message.text)
            matches = (matched for matched in (match,) if matched is not None)
        for match in matches:
            item = _interpret(message, form, origin, match)
            if item is not None:
                witnessed[item.occurrence_id].add(item)
            if len(witnessed) > _MAX_ITEMS:
                return (), "coverage_limit"
    items = [next(iter(choices)) for choices in witnessed.values() if len(choices) == 1]
    if enrolled and not items:
        whole = SourceSpan(start=0, end=len(message.text), quote=message.text)
        items.append(_occurrence(message, whole, origin))
    if business_profile is not None and origin is not None and statement_frame:
        for item in business_occurrences(message, business_profile, origin):
            if len(items) >= _MAX_ITEMS:
                return (), "coverage_limit"
            items.append(item)
    return tuple(sorted(items, key=lambda item: (
        item.spans[0].start, item.spans[0].end,
        item.business_statement.roles[0].span.start if item.business_statement is not None else -1,
        item.occurrence_id,
    ))), "available"


def _statement_boundary(text: str, start: int, end: int) -> bool:
    preceding = text[:start]
    complete_start = not preceding or preceding[-1].isspace() and (
        not preceding.rstrip() or preceding.rstrip()[-1] in ".!?"
    )
    return complete_start and (end == len(text) or text[end].isspace())


def qualify_booking_evidence(
    message: SourceMessage, items: tuple[SourceEvidence, ...], policy: BeliefPolicy,
) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
    """Qualify only complete initial assignment and independently dated booking effects."""
    entities: dict[str, SourceEntity] = {}
    relationships = []
    counts = defaultdict(int)
    for item in items:
        statement = item.statement
        if statement is not None and statement.kind == "booking":
            counts[statement.booking_issuer_namespace, statement.booking_key] += 1
    for item in items:
        statement = item.statement
        if (statement is None or statement.kind != "booking" or statement.modality != "asserted"
                or statement.booking_issuer_namespace is None or statement.booked_party is None
                or statement.delivery_at is None or counts[statement.booking_issuer_namespace, statement.booking_key] != 1):
            continue
        spans = {role.role: role.span for role in item.roles}
        if "booking_key" not in spans or "asset_key" not in spans:
            continue
        booking, asset = spans["booking_key"], spans["asset_key"]
        subject = SourceEntity(
            member_id=f"booking-proof:booking:{booking.start}", span=booking, proposed_type="booking",
            distinguishing_key=booking.quote, issuer_namespace=statement.booking_issuer_namespace,
        )
        endpoint = SourceEntity(member_id=f"booking-proof:equipment:{asset.start}", span=asset,
                                proposed_type="equipment", distinguishing_key=asset.quote)
        evidence = EvidenceReference(
            evidence_id=item.occurrence_id, scope=message.scope, source_id=message.source_id, revision=message.revision,
            digest=message.digest, source_class=message.source_class, actor_id=message.actor_id, origin=item.origin,
        )
        effects: list[tuple[str, str | ScalarValue]] = [(BOOKING_ASSET, endpoint.member_id)]
        if statement.revision_number is None:
            effects.append((BOOKING_DELIVERY_TIME, ScalarValue(kind="datetime", value=statement.delivery_at)))
        grants = tuple(policy.for_key(message.scope, predicate) for predicate, _ in effects)
        if any(grant is None or not grant.record_actors or not grant.allows_record(evidence) for grant in grants):
            continue
        entities.update(((subject.member_id, subject), (endpoint.member_id, endpoint)))
        relationships.extend(SourceRelationship(
            member_id=f"booking-proof:{booking.start}:{predicate}", span=item.spans[0],
            subject_member_id=subject.member_id, predicate=predicate, object=endpoint_value,
            qualifiers=item.spans[1:], interval=EffectiveInterval.current(message.observed_at),
            qualification="qualified", reason="matched_booking_evidence", source_evidence_id=item.occurrence_id,
        ) for predicate, endpoint_value in effects)
    return tuple(entities.values()), tuple(relationships)
