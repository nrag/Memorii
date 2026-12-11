"""Opt-in English job-record forms and caller-supplied actor enrollment."""

from __future__ import annotations

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedRecordRule,
    EvidenceRule,
    SourceEvidenceForm,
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
    r" (?:[1-9]|[12][0-9]|3[01])(?:, [0-9]{4})?"
)
_CLOCK = r"(?:[1-9]|1[0-2])(?::[0-5][0-9])? [ap]\.m\."
_SERVICE_FORMS = (
    (
        rf"{_NAME}'s (?P<asset>{_KEY}) is the {_DESCRIPTION} on loan at your {_NAME} depot\. "
        rf"Our service tech fitted a replacement guard latch today and put the required serial on job card (?P<card>{_KEY})\. "
        r"Please have your release lead check the fitted serial against that card before the next dispatch\."
    ),
    rf"We fitted a replacement guard latch to (?P<asset>{_KEY}) and recorded the required serial on job card (?P<card>{_KEY})\.",
)
_DATED_RELEASE = (
    rf"I checked (?P<asset_key>{_KEY}) in {_NAME}\. "
    rf"The serial on its fitted guard latch matches the required serial on job card (?P<card_key>{_KEY})\. "
    rf"(?P<clause>I signed outbound release on (?P=card_key) for (?P=asset_key)'s (?P<day>{_DAY}) delivery to "
    rf"(?P<booked_party>{_NAME})(?: at (?P<clock>{_CLOCK}))?(?: under booking (?P<booking_key>{_KEY}))?"
    r"(?:(?<!\.)\.|(?<=\.))) "
    r"This release applies to (?P=asset_key) only\."
)
_RELEASE_FORMS = (
    _DATED_RELEASE.replace("asset_key", "asset").replace("card_key", "card"),
    (
        rf"I matched the fitted guard latch serial for (?P<asset>{_KEY}) to job card (?P<card>{_KEY})\. "
        r"I signed outbound release on (?P=card) for (?P=asset) only\."
    ),
)


def signed_release_form(
    scope: str, release_actors: tuple[str, ...], actor_issuer_namespace: str, booking_issuer_namespace: str,
) -> tuple[SourceEvidenceForm, ...]:
    if not release_actors:
        return ()
    return (SourceEvidenceForm(
        scope=scope, language="en", source_classes=(RELEASE_RECORD,), actors=release_actors,
        actor_issuer_namespace=actor_issuer_namespace, kind="signed_release", modality="asserted",
        pattern=_DATED_RELEASE, booking_issuer_namespace=booking_issuer_namespace,
    ),)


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
