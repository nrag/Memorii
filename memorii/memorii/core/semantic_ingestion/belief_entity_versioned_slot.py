"""Qualify complete enrolled declarations and recheck them before correction."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime
from hashlib import sha256
from itertools import pairwise

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefPolicy,
    EffectiveInterval,
    PriorProposition,
    QualificationPack,
    ScalarValue,
    SourceEntity,
    SourceMessage,
    SourceRelationship,
    SourceSpan,
    VersionedDatetime,
    VersionedSlotProof,
    VersionedSlotRule,
)
from memorii.core.semantic_ingestion.belief_entity_conversation import qualified_delivery_datetime
from memorii.core.semantic_ingestion.belief_entity_conversation_proof import enrolled_proof_issuer
from memorii.core.semantic_ingestion.belief_entity_qualification import _capture

_REVISION = re.compile(r"[1-9][0-9]{0,8}")
_MAX_RECORD_LENGTH = 16_384


def _version(message: SourceMessage, revision: SourceSpan, day: SourceSpan, clock: SourceSpan) -> VersionedDatetime | None:
    if not _REVISION.fullmatch(revision.quote):
        return None
    instant = qualified_delivery_datetime(message, day.quote, clock.quote)
    return VersionedDatetime(revision=int(revision.quote), value=instant) if instant is not None else None


def _derive(
    message: SourceMessage, rule: VersionedSlotRule, policy: BeliefPolicy, selection: str,
) -> tuple[tuple[SourceEntity, ...], SourceRelationship] | None:
    if (message.language, message.source_class) != (rule.language, rule.source_class):
        return None
    authority = policy.for_key(message.scope, rule.slot)
    if authority is None or not authority.record_actors:
        return None
    correction = rule.previous_revision_group is not None
    if correction and message.actor_id not in authority.correction_actors:
        return None
    issuer = enrolled_proof_issuer(message, rule.predicate, policy, authority_key=rule.slot)
    if issuer is None or (match := re.fullmatch(rule.pattern, message.text)) is None:
        return None
    record = SourceSpan(start=0, end=len(message.text), quote=message.text)
    subject = _capture(match, rule.subject_group, record)
    revision = _capture(match, rule.revision_group, record)
    day = _capture(match, rule.date_group, record)
    clock = _capture(match, rule.value_group, record)
    if subject is None or revision is None or day is None or clock is None or (
        len(subject.quote) > 128 or any(char.isspace() or not char.isprintable() for char in subject.quote)
    ):
        return None
    if (version := _version(message, revision, day, clock)) is None:
        return None

    previous_revision = _capture(match, rule.previous_revision_group, record)
    previous_date = _capture(match, rule.previous_date_group, record)
    previous_clock = _capture(match, rule.previous_value_group, record)
    predecessor = None
    if correction:
        if (previous_revision is None or previous_clock is None
                or rule.previous_date_group is not None and previous_date is None):
            return None
        predecessor = _version(message, previous_revision, previous_date or day, previous_clock)
        if predecessor is None or predecessor.revision >= version.revision:
            return None
    roles = tuple(sorted((span for span in (subject, revision, day, clock, previous_revision, previous_date, previous_clock)
                          if span is not None), key=lambda span: span.start))
    if any(left.end > right.start for left, right in pairwise(roles)):
        return None

    proof = VersionedSlotProof(
        envelope_digest=sha256(message.model_dump_json().encode("utf-8")).hexdigest(),
        rule_digest=sha256(rule.model_dump_json().encode("utf-8")).hexdigest(), selection_digest=selection,
        issuer_namespace=issuer.issuer_namespace, revision=revision, date=day, value=clock,
        previous_revision=previous_revision, previous_date=previous_date, previous_value=previous_clock,
        predecessor=predecessor,
    )
    entity = SourceEntity(member_id=f"versioned-slot:subject:{subject.start}", span=subject,
                          proposed_type=rule.subject_type, distinguishing_key=subject.quote,
                          issuer_namespace=issuer.issuer_namespace)
    previous = (SourceEntity(member_id=f"versioned-slot:predecessor:{previous_revision.start}", span=previous_revision,
                             literal=ScalarValue(kind="versioned_datetime", value=predecessor))
                if previous_revision is not None and predecessor is not None else None)
    relationship = SourceRelationship(
        member_id=f"versioned-slot:{rule.predicate}", span=record, subject_member_id=entity.member_id,
        predicate=rule.predicate, slot=rule.slot, object=ScalarValue(kind="versioned_datetime", value=version),
        interval=EffectiveInterval.current(message.observed_at), qualifiers=tuple(span for span in roles if span != subject),
        qualification="qualified", reason="matched_versioned_slot", correction=correction,
        corrects_member_id=previous.member_id if previous is not None else None, versioned_slot_proof=proof,
    )
    return (entity, previous) if previous is not None else (entity,), relationship


def qualify_versioned_slot(
    message: SourceMessage, pack: QualificationPack, policy: BeliefPolicy, *, selection: str,
) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
    """Use an enrolled source declaration, without trusting a producer's choice of roles."""
    if (not pack.versioned_slots or not 0 < len(message.text) <= _MAX_RECORD_LENGTH
            or sha256(message.text.encode("utf-8")).hexdigest() != message.digest):
        return (), ()
    matches = [matched for rule in pack.versioned_slots if (matched := _derive(message, rule, policy, selection)) is not None]
    if len(matches) != 1:
        return (), ()
    entities, relationship = matches[0]
    return entities, (relationship,)


def verify_versioned_slot(
    message: SourceMessage, pack: QualificationPack, policy: BeliefPolicy,
    subject: SourceEntity, relationship: SourceRelationship, *, selection: str,
) -> bool:
    """Re-derive the proof and effect. Source-stage local IDs have no authority."""
    entities, relations = qualify_versioned_slot(message, pack, policy, selection=selection)
    return bool(relations and (relationship.corrects_member_id is None) == (len(entities) == 1)
        and subject == entities[0].model_copy(update={"member_id": subject.member_id})
        and relationship == relations[0].model_copy(update={"member_id": relationship.member_id,
            "subject_member_id": subject.member_id, "corrects_member_id": relationship.corrects_member_id}))


def applicable_overlapping_versions(
    rows: Iterable[PriorProposition], at: datetime, interval: EffectiveInterval,
) -> tuple[PriorProposition, ...]:
    """Include known future-effective conflicts and exclude closed historical remainders."""
    return tuple(row for row in rows if row.applicable(at) and row.interval.overlaps(interval))
