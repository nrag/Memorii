"""Opt-in English job-record forms and caller-supplied actor enrollment."""

from __future__ import annotations

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedRecordRule,
    EvidenceRule,
)

SERVICE_RECORD = "equipment_service_record"
RELEASE_RECORD = "equipment_release_record"
RELEASE_CARD = "replacement_latch_card"
LATCH_MATCHED = "fitted_latch_serial_matched"
RELEASE_SIGNED = "outbound_release_signed"

_KEY = r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+"
_NAME = r"[A-Z][A-Za-z0-9'-]{0,29}(?: [A-Z][A-Za-z0-9'-]{0,29}){0,5}"
_DESCRIPTION = r"[A-Za-z0-9][A-Za-z0-9 -]{0,79}"
_DAY = (
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r" (?:[1-9]|[12][0-9]|3[01])"
)
_SERVICE_FORMS = (
    (
        rf"{_NAME}'s (?P<asset>{_KEY}) is the {_DESCRIPTION} on loan at your {_NAME} depot\. "
        rf"Our service tech fitted a replacement guard latch today and put the required serial on job card (?P<card>{_KEY})\. "
        r"Please have your release lead check the fitted serial against that card before the next dispatch\."
    ),
    rf"We fitted a replacement guard latch to (?P<asset>{_KEY}) and recorded the required serial on job card (?P<card>{_KEY})\.",
)
_RELEASE_FORMS = (
    (
        rf"I checked (?P<asset>{_KEY}) in {_NAME}\. "
        rf"The serial on its fitted guard latch matches the required serial on job card (?P<card>{_KEY})\. "
        rf"I signed outbound release on (?P=card) for (?P=asset)'s {_DAY} delivery to {_NAME}\. "
        r"This release applies to (?P=asset) only\."
    ),
    (
        rf"I matched the fitted guard latch serial for (?P<asset>{_KEY}) to job card (?P<card>{_KEY})\. "
        r"I signed outbound release on (?P=card) for (?P=asset) only\."
    ),
)


def equipment_records(
    scope: str, *, service_actors: tuple[str, ...], release_actors: tuple[str, ...],
) -> tuple[tuple[AttestedRecordRule, ...], tuple[EvidenceRule, ...]]:
    families = (
        (RELEASE_CARD, SERVICE_RECORD, service_actors, _SERVICE_FORMS),
        (LATCH_MATCHED, RELEASE_RECORD, release_actors, _RELEASE_FORMS),
        (RELEASE_SIGNED, RELEASE_RECORD, release_actors, _RELEASE_FORMS),
    )
    forms = tuple(
        AttestedRecordRule(
            language="en", source_class=source_class, pattern=pattern, predicate=predicate,
            subject_group="asset", object_group="card", subject_type="equipment", object_type="document",
        )
        for predicate, source_class, actors, patterns in families if actors for pattern in patterns
    )
    rules = tuple(
        EvidenceRule(scope=scope, key=predicate, source_classes=(source_class,), record_actors=actors)
        for predicate, source_class, actors, _ in families if actors
    )
    return forms, rules
