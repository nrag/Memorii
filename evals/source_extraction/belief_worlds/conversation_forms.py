"""English declaration forms for scoped equipment and booking facts."""

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ConversationFactRule,
    EvidenceRule,
)

from .equipment_records import SERVICE_RECORD

EQUIPMENT_DESCRIPTION = "equipment_description"
UNLOADED_AT = "unloaded_at"
SCHEDULED_DELIVERY = "scheduled_delivery"
DISPATCH_BOOKING = "dispatch_booking_record"

_KEY = r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+"
_NAME = r"[A-Z][A-Za-z0-9'-]{0,29}(?: [A-Z][A-Za-z0-9'-]{0,29}){0,5}"
_DESCRIPTION = r"[A-Za-z0-9][A-Za-z0-9 -]{0,79}"
_BOOKING_REVISION = rf"{_KEY} revision [1-9][0-9]{{0,5}}"
_DATE = r"[A-Z][a-z]{2,8} [A-Z][a-z]{2,8} (?:[1-9]|[12][0-9]|3[01])(?:, [0-9]{4})?"
_CLOCK = r"(?:[1-9]|1[0-2])(?::[0-5][0-9])? [ap]\.m\."


def conversation_forms(
    scope: str, *, staff_actors: tuple[str, ...], service_actors: tuple[str, ...], dispatch_actors: tuple[str, ...],
) -> tuple[tuple[ConversationFactRule, ...], tuple[EvidenceRule, ...]]:
    declarations = (
        (EQUIPMENT_DESCRIPTION, "equipment", SERVICE_RECORD, service_actors, "label", None, (
            rf"(?P<subject>{_KEY}) is a (?P<value>{_DESCRIPTION})\.",
            rf"{_NAME}'s (?P<subject>{_KEY}) is the (?P<value>{_DESCRIPTION}) on loan at your {_NAME} depot\.",
        )),
        (UNLOADED_AT, "equipment", "staff", staff_actors, "label", None, (
            rf"(?P<subject>{_KEY}) is unloaded at (?P<value>{_NAME})\.",
        )),
        (SCHEDULED_DELIVERY, "booking_revision", DISPATCH_BOOKING, dispatch_actors, "delivery_datetime", "date", (
            rf"(?P<date>{_DATE}): {_NAME} booked {_KEY} for (?P<value>{_CLOCK}), (?P<subject>{_BOOKING_REVISION})\.",
            (rf"(?P<subject>{_BOOKING_REVISION}) changes the {_KEY} booking on (?P<date>{_DATE}) "
             rf"from {_CLOCK} to (?P<value>{_CLOCK})"),
            rf"(?P<subject>{_BOOKING_REVISION}) schedules delivery on (?P<date>{_DATE}) at (?P<value>{_CLOCK})",
        )),
    )
    forms = tuple(
        ConversationFactRule(
            language="en", predicate=predicate, pattern=pattern, subject_group="subject", value_group="value",
            subject_type=subject_type, value_kind=value_kind, date_group=date_group,
        )
        for predicate, subject_type, _, actors, value_kind, date_group, patterns in declarations
        if actors for pattern in patterns
    )
    rules = tuple(
        EvidenceRule(scope=scope, key=predicate, source_classes=(source_class,), record_actors=actors)
        for predicate, _, source_class, actors, _, _, _ in declarations if actors
    )
    return forms, rules
