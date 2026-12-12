"""English declaration forms for scoped equipment and booking facts."""

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ConversationFactRule,
    ConversationProofIssuer,
    EvidenceRule,
    SourceEvidenceForm,
    SourceSpeechAct,
    SourceStatementKind,
    VersionedSlotRule,
)
from memorii.core.semantic_ingestion.belief_entity_source_evidence import (
    BOOKING_EVIDENCE_PREDICATES,
)

from .equipment_records import SERVICE_RECORD, signed_release_form
from .organization_roster import roster_claim_forms

EQUIPMENT_DESCRIPTION = "equipment_description"
UNLOADED_AT = "unloaded_at"
SCHEDULED_DELIVERY = "scheduled_delivery"
DISPATCH_BOOKING = "dispatch_booking_record"
CURRENT_BOOKING_REVISION = "current_booking_revision"
BOOKING_ISSUER_NAMESPACE = "dispatch_board_booking"
ACTOR_ISSUER_NAMESPACE = "conversation_actor"

_KEY = r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+"
_NAME = r"[A-Z][A-Za-z0-9'-]{0,29}(?: [A-Z][A-Za-z0-9'-]{0,29}){0,5}"
_DESCRIPTION = r"[A-Za-z0-9][A-Za-z0-9 -]{0,79}"
_REVISION = r"[1-9][0-9]{0,5}"
_BOOKING_REVISION = rf"{_KEY} revision {_REVISION}"
_DATE = r"[A-Z][a-z]{2,8} [A-Z][a-z]{2,8} (?:[1-9]|[12][0-9]|3[01])(?:, [0-9]{4})?"
_CLOCK = r"(?:[1-9]|1[0-2])(?::[0-5][0-9])? [ap]\.m\."
_WEEKDAY = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"

# Recognized dispatch continuations can accompany a declaration, but
# they cannot add a second statement about its target booking.
_OTHER_BOOKING = rf"(?!(?P=booking)(?![A-Z0-9-])){_KEY}"
_ROUTING = rf" Use (?:the|their) (?:[a-z]+ )?gate(?: and text {_NAME} when the (?:truck|driver|carrier) leaves)?\."
_SEPARATE_LOAD_NOTE = r" They are separate (?:loads|bookings); keep the (?:asset|equipment) tags with the (?:jobs|loads)\."
_UNCHANGED_BOOKING = rf" {_NAME}'s {_CLOCK} {_KEY} booking {_OTHER_BOOKING} (?:stays as it was|is unchanged)\."


def _primary_continuation(other_key: str) -> str:
    """Accept a separate bounded clause without using it to prove the primary booking."""
    heading = rf"(?:{_DATE}|{_NAME} (?:board|depot|route)): "
    literal_clock = r"[0-9]{1,2}(?::[0-9]{2})? [ap]\.m\."
    other = rf" (?:{heading})?{_NAME} has {_KEY} at {literal_clock} on {other_key}\."
    return rf"(?:{_ROUTING}){{0,3}}(?:{other}(?:{_SEPARATE_LOAD_NOTE})?)?"


def conversation_source_evidence(
    scope: str, *, dispatch_actors: tuple[str, ...], release_actors: tuple[str, ...],
    issuer_namespace: str = BOOKING_ISSUER_NAMESPACE, actor_issuer_namespace: str = ACTOR_ISSUER_NAMESPACE,
) -> tuple[tuple[SourceEvidenceForm, ...], tuple[EvidenceRule, ...]]:
    """Enroll closed statement forms independently of provider proposals and graph expectations."""

    def form(kind: SourceStatementKind, modality: SourceSpeechAct, pattern: str, *,
             source_class: str = "staff", actors: tuple[str, ...] = (), booking: bool = False) -> SourceEvidenceForm:
        return SourceEvidenceForm(
            scope=scope, language="en", source_classes=(source_class,), actors=actors,
            actor_issuer_namespace=actor_issuer_namespace, kind=kind, modality=modality,
            pattern=pattern, booking_issuer_namespace=issuer_namespace if booking else None,
            match_scope="record" if source_class == DISPATCH_BOOKING else "wrapper" if kind == "forwarded_report" else "statement",
        )

    def group(role: str, value: str) -> str:
        return f"(?P<{role}>{value})"

    def clause(value: str) -> str:
        return group("clause", value)

    asset, card, booking = group("asset_key", _KEY), group("card_key", _KEY), group("booking_key", _KEY)
    party, day, clock = group("booked_party", _NAME), group("day", _DATE), group("clock", _CLOCK)
    revision, previous_revision = group("revision_number", _REVISION), group("previous_revision", _REVISION)
    patch_start = r"(?:There's|There is|I found) an "
    patch_location = rf" (?:under|beneath) {asset}'s tray in bay [1-9][0-9]*\."
    dry_check = rf"I (?:checked|examined) the (?:hose and fittings|hydraulic lines and couplings) on {asset} in bay [1-9][0-9]*\."
    dry_result = (r"(?:They|The fittings) were (?P<literal>dry) (?:when I looked at|at) "
                  r"(?P<observed_clock>(?:[01][0-9]|2[0-3]):[0-5][0-9])\.")
    release_policy = (
        r"When (?:a|the) supplier replaces a guard latch, I'll "
        r"(?P<literal>(?:compare|check) the serial on the fitted latch (?:with|against) the card before I sign)\."
    )
    inspect_card = rf"I'm (?:looking at|checking) {card}(?: now)?\. "
    latch_not_matched = r"The fitted latch (?:hasn't been matched to the serial on the card|serial is still unmatched)"
    unsigned = r"(?:I haven't signed outbound release|outbound release is still unsigned)"
    weekday = group("day", _WEEKDAY)
    question_clock = group("clock", rf"{_CLOCK}|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) o'clock")

    declarations = [
        form("patch_observation", "asserted", clause(patch_start + r"(?P<literal>oily patch)" + patch_location)),
        form("possible_cause", "tentative", patch_start + "oily patch" + patch_location
             + " " + clause(r"(?:Could be|It might be) a (?P<literal>hose (?:seep|leak))\.")),
        form("dry_inspection", "asserted", clause(f"{dry_check} {dry_result}")),
        form("staging_offer", "conditional", clause(
            rf"I can (?:have|get) {asset} staged for the {clock} run if (?P<authority_label>{_NAME}) signs the release by "
            rf"(?P<deadline_clock>{_CLOCK}) {weekday}\."), booking=True),
        form("release_question", "questioned", clause(
            rf"(?:Based on what we have right now, can|Can|May) I tell {party} that {asset} is cleared for "
            rf"the {question_clock} delivery on {weekday}\?"), booking=True),
        form("forwarded_report", "reported", clause(rf"Forwarding (?P<literal>{_NAME}'s {_DESCRIPTION}) for dispatch:")
             + r' (?:“[^”]+”|"[^"]+")'),
    ]
    if release_actors:
        declarations.extend((
            form("release_authority", "reported", clause(
                rf"I (?:sign|handle) outbound release (?:on|for) the (?P<literal>{_NAME} job cards)\."), actors=release_actors),
            form("release_policy", "conditional", clause(release_policy), actors=release_actors),
            form("latch_status", "denied", inspect_card + clause(latch_not_matched) + rf" and {unsigned}\.",
                 actors=release_actors),
            form("signature_status", "denied", inspect_card + rf"{latch_not_matched} and " + clause(unsigned + r"\."),
                 actors=release_actors),
        ))

    if dispatch_actors:
        primary = rf"{_NAME} booked {_KEY} for {_CLOCK}, {_KEY} revision {_REVISION}\."
        primary_with_roles = rf"{party} booked {asset} for {clock}, {booking} revision {revision}\."
        other_key = rf"(?!(?P=booking_key)(?![A-Z0-9-])){_KEY}"
        other_with_roles = rf"{party} has {asset} at {clock} on {booking}\."
        recap = rf"(?:{_SEPARATE_LOAD_NOTE})?"
        inherited_tail = rf"(?:{_ROUTING})? {other_with_roles}{recap}"
        inherited = rf"(?={_DATE}: {primary}{inherited_tail}$)"
        distinct_primary = rf"{_NAME} booked {_KEY} for {_CLOCK}, {other_key} revision {_REVISION}\."
        declared_second = (rf"(?={_DATE}: {primary}(?:{_ROUTING})? {day}: {other_with_roles}{recap}$)"
                           rf"{_DATE}: {distinct_primary}(?:{_ROUTING})? (?P=day): ")
        correction_first = (
            rf"{_KEY} revision {_REVISION} changes the {_KEY} booking on {_DATE} from {_CLOCK} to {_CLOCK}"
            rf" (?:Keep|Retain) revision {_REVISION} in (?:the )?booking history and "
            rf"(?:attach|record) (?:this|the) correction (?:to|on) revision {_REVISION}\."
        )
        correction_roles = (
            rf"{booking} revision {revision} changes the {asset} booking on {day} "
            rf"from (?P<previous_clock>{_CLOCK}) to {clock}"
            rf" (?:Keep|Retain) revision {previous_revision} in (?:the )?booking history and "
            r"(?:attach|record) (?:this|the) correction (?:to|on) revision (?P=revision_number)\."
        )
        unchanged = rf"{_NAME}'s {_CLOCK} {_KEY} booking {other_key} (?:stays as it was|is unchanged)\."
        preserved = rf"{party}'s {clock} {asset} booking {booking} (?:stays as it was|is unchanged)\."

        def record(kind: SourceStatementKind, pattern: str) -> SourceEvidenceForm:
            return form(kind, "asserted", pattern, source_class=DISPATCH_BOOKING, actors=dispatch_actors, booking=True)

        declarations.extend((
            record("booking", rf"{day}: " + clause(primary_with_roles) + _primary_continuation(other_key)),
            record("booking", inherited + rf"{day}: {distinct_primary}(?:{_ROUTING})? "
                   + clause(r"(?P=booked_party) has (?P=asset_key) at (?P=clock) on (?P=booking_key)\.") + recap),
            record("booking", rf"{day}: " + clause(other_with_roles) + recap),
            record("booking", declared_second
                   + clause(r"(?P=booked_party) has (?P=asset_key) at (?P=clock) on (?P=booking_key)\.") + recap),
            record("booking", clause(correction_roles) + rf"(?: {unchanged})?"),
            record("booking_preserved", rf"(?={correction_first} {preserved}$)" +
                   correction_first.replace(rf"{_KEY} revision", rf"{other_key} revision", 1) + " "
                   + clause(r"(?P=booked_party)'s (?P=clock) (?P=asset_key) booking (?P=booking_key) (?:stays as it was|is unchanged)\.")),
        ))
    declarations.extend(roster_claim_forms(scope, actor_issuer_namespace))
    declarations.extend(signed_release_form(scope, release_actors, actor_issuer_namespace, issuer_namespace))
    rules = tuple(EvidenceRule(scope=scope, key=predicate, source_classes=(DISPATCH_BOOKING,), record_actors=dispatch_actors)
                  for predicate in BOOKING_EVIDENCE_PREDICATES if dispatch_actors)
    return tuple(declarations), rules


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
            + _primary_continuation(_OTHER_BOOKING)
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
