"""Bind enrolled, language-specific reports to exact original source occurrences."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from datetime import date
from hashlib import sha256
from typing import NamedTuple, get_args
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from memorii.core.semantic_ingestion.belief_entity_business_forms import (
    ACCOUNT_NAME,
    ENGLISH,
    NUMERALS,
    SPANISH,
    SPANISH_NUMERALS,
    BusinessForm,
)
from memorii.core.semantic_ingestion.belief_entity_business_shapes import BUSINESS_SHAPES, BusinessKind, numeric_role
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    BusinessEvidenceProfile,
    BusinessRole,
    BusinessStatement,
    CountedInteger,
    EffectiveInterval,
    ObservedActor,
    QualificationPack,
    ScalarValue,
    SourceEntity,
    SourceEvidence,
    SourceEvidenceRoleName,
    SourceMessage,
    SourceReference,
    SourceRelationship,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_conversation_proof import enrolled_proof_issuer

_START = re.compile(r"\A\s*|(?<=[.!?])\s+")
_UNRELIABLE = re.compile(
    r"\b(?:for example|sample|not true|false|misquoted|withdrawn|retracted|hypothetical|"
    r"ejemplo|borrador|supongamos|falso|incorrecto|hipotético|ignora lo anterior)\b", re.IGNORECASE,
)


def _ranking(match: re.Match[str], actor: ObservedActor) -> tuple[BusinessStatement, ...]:
    accounts = tuple(ACCOUNT_NAME.finditer(match.string, *match.span("accounts")))
    size = match["size"].casefold()
    count = int(size) if size.isdecimal() else NUMERALS.get(size, SPANISH_NUMERALS.get(size))
    if count != len(accounts) or len({account[0].casefold() for account in accounts}) != count:
        return ()
    cue = BusinessRole(role="cue", span=SourceSpan(start=match.start("cue"), end=match.end("cue"), quote=match["cue"]))
    return tuple(BusinessStatement(
        family="measure", kind="ranking", modality="reported", polarity="positive", actor=actor, ordinal=index,
        roles=(BusinessRole(role="account", span=SourceSpan(start=name.start(), end=name.end(), quote=name[0])), cue),
    ) for index, name in enumerate(accounts, 1))


def _bind(form: BusinessForm, match: re.Match[str], actor: ObservedActor) -> tuple[BusinessStatement, ...]:
    if form.kind == "ranking":
        return _ranking(match, actor)
    shape = BUSINESS_SHAPES[form.kind]
    statements: list[BusinessStatement] = []
    for prefix in (("", "next_") if form.paired else ("",)):
        roles: list[BusinessRole] = []
        for name in shape.roles:
            key = prefix + name
            literal = match[key]
            number = None
            if numeric_role(form.kind, name):
                number = int(literal) if literal.isascii() and literal.isdecimal() else NUMERALS.get(literal.casefold())
                if number is None or name == "percent" and number > 100:
                    return ()
            start, end = match.span(key)
            roles.append(BusinessRole(role=name, span=SourceSpan(start=start, end=end, quote=literal), number=number))
        statements.append(BusinessStatement(
            family=shape.family, kind=form.kind, modality=shape.modality,
            polarity="negative" if shape.modality == "denied" else "positive", actor=actor, roles=tuple(roles),
        ))
    # Do not infer distinct sites, ranked parties or supplier roles by list position.
    for group in ({"site", "other_site"}, {"vendor"}, {"location", "other_location"}):
        values = [item.span.quote.casefold() for s in statements for item in s.roles if item.role in group]
        if len(values) != len(set(values)):
            return ()
    for statement in statements:
        products = [item.span.quote.casefold() for item in statement.roles if item.role in {"product", "other_product"}]
        if len(set(products)) != len(products):
            return ()
    return tuple(statements)


def business_profile_applies(message: SourceMessage, profile: BusinessEvidenceProfile | None) -> bool:
    return bool(
        profile is not None and (message.scope, message.language) == (profile.scope, profile.language)
        and message.source_class in profile.source_classes and (not profile.actors or message.actor_id in profile.actors)
    )


def business_occurrences(
    message: SourceMessage, profile: BusinessEvidenceProfile, origin: AttestedOrigin,
) -> Iterator[SourceEvidence]:
    """Interpret a digest-checked direct envelope. Never search arbitrary substrings."""
    if not business_profile_applies(message, profile) or not message.actor_id or _UNRELIABLE.search(message.text):
        return
    actor = ObservedActor(scope=message.scope, issuer_namespace=profile.actor_issuer_namespace, actor_id=message.actor_id)
    envelope = sha256(message.model_dump_json().encode()).hexdigest()
    forms = ENGLISH if profile.language == "en" else SPANISH
    for boundary in _START.finditer(message.text):
        matches = [(form, match) for form in forms if (match := form.pattern.match(message.text, boundary.end()))]
        if len(matches) != 1:
            continue
        form, match = matches[0]
        clause = SourceSpan(start=match.start(), end=match.end(), quote=match[0])
        for statement in _bind(form, match, actor):
            occurrence = f"business:{envelope}:{clause.start}:{clause.end}:{statement.kind}:{statement.roles[0].span.start}"
            yield SourceEvidence(
                occurrence_id=occurrence, source=SourceReference.from_message(message), origin=origin,
                spans=(clause, *(item.span for item in statement.roles)), business_statement=statement,
            )


class _Record(NamedTuple):
    predicate: str
    subject_type: str
    object_type: str | None


# Only these explicitly keyed record shapes can be promoted. The policy
# grants the predicate and its identifier namespace independently of prose.
_RECORDS: dict[BusinessKind, _Record] = {
    "loading_assignment": _Record("leads_loading_at_site", "worker", "site"),
    "site_operator": _Record("operates_site", "organization", "site"),
    "service_area": _Record("serves_region", "organization", "region"),
    "rental_count": _Record("reported_rental_unit_count", "site", None),
    "repair_routing": _Record("routes_repairs_to_workshop", "site", "workshop"),
    "gate_request": _Record("requested_delivery_gate", "customer", "gate"),
    "recorded_unload": _Record("unloaded_at_site", "equipment", "site"),
}


def _role_types() -> dict[str, str]:
    """Reuse the pack's typed operands only for class names and explicit key roles."""
    keys = {name.removesuffix("_key") for name in get_args(SourceEvidenceRoleName) if name.endswith("_key")}
    declarations: dict[str, set[str]] = defaultdict(set)
    for kind, record in _RECORDS.items():
        for role, label in zip(BUSINESS_SHAPES[kind].roles[:2], (record.subject_type, record.object_type), strict=True):
            if label is not None:
                declarations[role].add(label)
    # A participant's role in one record need not be its type in another.
    return {role: next(iter(labels)) for role, labels in declarations.items()
            if len(labels) == 1 and (role in keys or role in labels)}


_ROLE_TYPES = _role_types()


def declared_operand_type(operand: BusinessRole) -> str | None:
    """Return only a unique class declared by the record contracts, never a role as a fallback."""
    return _ROLE_TYPES.get(operand.role)


def refine_stanza_types(
    message: SourceMessage, entities: tuple[SourceEntity, ...], items: tuple[SourceEvidence, ...],
    pack: QualificationPack,
) -> tuple[SourceEntity, ...]:
    """Refine existing unkeyed mentions only at independently bound source coordinates."""
    if not business_profile_applies(message, pack.business_profile):
        return entities
    source = SourceReference.from_message(message)
    hints: dict[SourceSpan, set[str]] = defaultdict(set)
    slot_types = {rule.subject_type for rule in pack.versioned_slots
                  if (rule.language, rule.source_class) == (message.language, message.source_class)}
    for item in items:
        if item.source != source or item.origin is None or item.origin != message.origin:
            continue
        if item.business_statement is not None:
            for operand in item.business_statement.roles:
                if (label := declared_operand_type(operand)) is not None:
                    hints[operand.span].add(label)
        for endpoint in item.roles:
            if endpoint.reference is None or not endpoint.role.endswith("_key"):
                continue
            role = endpoint.role.removesuffix("_key")
            if role in slot_types:
                hints[endpoint.span].add(role)
            if role in _ROLE_TYPES:
                hints[endpoint.span].add(_ROLE_TYPES[role])

    def refine(entity: SourceEntity) -> SourceEntity:
        labels = hints.get(entity.span)
        if (not labels or len(labels) != 1 or entity.literal is not None
                or entity.distinguishing_key is not None or entity.issuer_namespace is not None):
            return entity
        return entity.model_copy(update={"proposed_type": next(iter(labels))})

    return tuple(refine(entity) for entity in entities)


def qualify_business_record(
    message: SourceMessage, items: tuple[SourceEvidence, ...], policy: BeliefPolicy,
) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
    """Admit only a whole, unambiguous declaration by a separately enrolled record issuer."""
    candidates = [item for item in items if item.business_statement is not None]
    if len(candidates) != 1:
        return (), ()
    item, = candidates
    statement = item.business_statement
    if statement is None or item.spans[0].quote != message.text or statement.kind not in _RECORDS:
        return (), ()
    record = _RECORDS[statement.kind]
    issuer = enrolled_proof_issuer(message, record.predicate, policy)
    rule = policy.for_key(message.scope, record.predicate)
    if issuer is None or rule is None or not rule.record_actors:
        return (), ()
    subject, target, *qualifiers = statement.roles
    if subject.span.quote == target.span.quote:
        return (), ()
    interval = EffectiveInterval.current(message.observed_at)
    if statement.kind == "recorded_unload":
        if not message.timezone:
            return (), ()
        try:
            day = date.fromisoformat(qualifiers[0].span.quote)
            observed = message.observed_at.astimezone(ZoneInfo(message.timezone))
        except (ValueError, ZoneInfoNotFoundError):
            return (), ()
        if day > observed.date() or day == date.max:
            return (), ()
        interval = EffectiveInterval.calendar_day(day)

    def endpoint(role: BusinessRole, kind: str) -> SourceEntity:
        return SourceEntity(
            member_id=f"business-record:{role.role}:{role.span.start}", span=role.span, proposed_type=kind,
            distinguishing_key=role.span.quote, issuer_namespace=f"{issuer.issuer_namespace}:{kind}",
        )

    head = endpoint(subject, record.subject_type)
    entities = [head]
    value: str | ScalarValue
    if record.object_type is None:
        if target.number is None:
            return (), ()
        value = ScalarValue(kind="integer", value=CountedInteger(amount=target.number, unit="rental_unit"))
    else:
        tail = endpoint(target, record.object_type)
        entities.append(tail)
        value = tail.member_id
    effect = SourceRelationship(
        member_id=f"business-record:{record.predicate}", span=item.spans[0], subject_member_id=head.member_id,
        predicate=record.predicate, object=value, qualifiers=item.spans[1:], interval=interval,
        qualification="qualified", reason="matched_business_record", source_evidence_id=item.occurrence_id,
    )
    return tuple(entities), (effect,)
