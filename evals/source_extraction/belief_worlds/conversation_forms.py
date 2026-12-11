"""English declaration forms for scoped equipment and booking facts."""

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ConversationFactRule,
    ConversationProofIssuer,
    EvidenceRule,
    VersionedSlotRule,
)

from .equipment_records import SERVICE_RECORD

EQUIPMENT_DESCRIPTION = "equipment_description"
UNLOADED_AT = "unloaded_at"
SCHEDULED_DELIVERY = "scheduled_delivery"
DISPATCH_BOOKING = "dispatch_booking_record"
CURRENT_BOOKING_REVISION = "current_booking_revision"
BOOKING_ISSUER_NAMESPACE = "dispatch_board_booking"

_KEY = r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+"
_NAME = r"[A-Z][A-Za-z0-9'-]{0,29}(?: [A-Z][A-Za-z0-9'-]{0,29}){0,5}"
_DESCRIPTION = r"[A-Za-z0-9][A-Za-z0-9 -]{0,79}"
_REVISION = r"[1-9][0-9]{0,5}"
_BOOKING_REVISION = rf"{_KEY} revision {_REVISION}"
_DATE = r"[A-Z][a-z]{2,8} [A-Z][a-z]{2,8} (?:[1-9]|[12][0-9]|3[01])(?:, [0-9]{4})?"
_CLOCK = r"(?:[1-9]|1[0-2])(?::[0-5][0-9])? [ap]\.m\."

# Recognized dispatch continuations can accompany a declaration, but
# they cannot add a second statement about its target booking.
_OTHER_BOOKING = rf"(?!(?P=booking)(?![A-Z0-9-])){_KEY}"
_ROUTING = rf" Use (?:the|their) (?:[a-z]+ )?gate(?: and text {_NAME} when the (?:truck|driver|carrier) leaves)?\."
_SEPARATE_LOAD = rf" {_NAME} has {_KEY} at {_CLOCK} on {_OTHER_BOOKING}\."
_SEPARATE_LOAD_NOTE = r" They are separate (?:loads|bookings); keep the (?:asset|equipment) tags with the (?:jobs|loads)\."
_UNCHANGED_BOOKING = rf" {_NAME}'s {_CLOCK} {_KEY} booking {_OTHER_BOOKING} (?:stays as it was|is unchanged)\."


def booking_revision_rules(
    scope: str, *, dispatch_actors: tuple[str, ...], issuer_namespace: str = BOOKING_ISSUER_NAMESPACE,
) -> tuple[tuple[VersionedSlotRule, ...], tuple[ConversationProofIssuer, ...], tuple[EvidenceRule, ...]]:
    """Enroll the signed dispatch-board form without supplying booking identities."""
    if not dispatch_actors:
        return (), (), ()
    date = rf"(?P<date>{_DATE})"
    booking = rf"(?P<booking>{_KEY})"
    number = rf"(?P<revision>{_REVISION})"
    time = rf"(?P<time>{_CLOCK})"
    prior_time = rf"(?P<previous_time>{_CLOCK})"
    prior_number = rf"(?P<previous_revision>{_REVISION})"
    initial_forms = (
        (
            rf"{date}: {_NAME} booked {_KEY} for {time}, {booking} revision {number}\."
            rf"(?:{_ROUTING})?(?:{_SEPARATE_LOAD}(?:{_SEPARATE_LOAD_NOTE})?)?"
        ),
        rf"{date}: Booking {booking} revision {number} schedules delivery for {time}",
    )
    correction_forms = (
        (
            rf"{booking} revision {number} changes the {_KEY} booking on {date} from {prior_time} to {time}"
            rf" (?:Keep|Retain) revision {prior_number} in (?:the )?booking history and "
            r"(?:attach|record) (?:this|the) correction (?:to|on) revision (?P=revision)\."
            rf"(?:{_UNCHANGED_BOOKING})?"
        ),
        (
            rf"{date}: Booking {booking} revision {number} replaces revision {prior_number}"
            rf" and changes the delivery from {prior_time} to {time}"
        ),
    )
    def form(pattern: str, *, correction: bool) -> VersionedSlotRule:
        return VersionedSlotRule(
            language="en", source_class=DISPATCH_BOOKING, pattern=pattern, predicate=CURRENT_BOOKING_REVISION,
            slot=CURRENT_BOOKING_REVISION, subject_type="booking", subject_group="booking",
            revision_group="revision", date_group="date", value_group="time",
            previous_revision_group="previous_revision" if correction else None,
            previous_value_group="previous_time" if correction else None,
        )

    forms = (*(form(pattern, correction=False) for pattern in initial_forms),
             *(form(pattern, correction=True) for pattern in correction_forms))
    issuers = (ConversationProofIssuer(
        scope=scope, predicate=CURRENT_BOOKING_REVISION, issuer_namespace=issuer_namespace,
        source_classes=(DISPATCH_BOOKING,), actors=dispatch_actors,
    ),)
    policy = (EvidenceRule(
        scope=scope, key=CURRENT_BOOKING_REVISION, source_classes=(DISPATCH_BOOKING,),
        record_actors=dispatch_actors, correction_actors=dispatch_actors,
    ),)
    return forms, issuers, policy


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
