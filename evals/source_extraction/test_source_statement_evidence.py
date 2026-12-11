"""Exercise enrolled source statements with varied scope, prose and record roles."""

from datetime import UTC, date, datetime
from hashlib import sha256

import pytest
from belief_worlds.conversation_forms import (
    CURRENT_BOOKING_REVISION,
    DISPATCH_BOOKING,
    booking_revision_rules,
    conversation_source_evidence,
)
from belief_worlds.equipment_records import RELEASE_RECORD, equipment_records
from belief_worlds.producer import make_session

from memorii.core.semantic_ingestion.belief_entity_contracts import AttestedOrigin, ScalarValue, SourceMessage
from memorii.core.semantic_ingestion.belief_entity_source_evidence import BOOKING_ASSET, BOOKING_DELIVERY_TIME

_SCOPE = "ridge-rental"
_DISPATCH = "board-writer"
_RELEASER = "yard-release-supervisor"
_ORIGINAL = (
    "Sat Sep 20: Copper Mill booked TK-62 for 10 a.m., LF-42 revision 1. "
    "Use the east gate. Birch Farm has WL-79 at 11 a.m. on YD-99."
)
_DATED_SIGNOFF = (
    "I checked TK-62 in Graystone Yard. The serial on its fitted guard latch matches the required serial on job card SC-82. "
    "I signed outbound release on SC-82 for TK-62's September 20 delivery to Copper Mill at 10 a.m. under booking LF-42. "
    "This release applies to TK-62 only."
)


def _source(source_id, text, *, actor="observer", source_class="staff", original=None, timezone="America/New_York"):
    return SourceMessage(
        source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(), text=text, language="en",
        observed_at=datetime(2025, 9, 18, 16, tzinfo=UTC), scope=_SCOPE, timezone=timezone, actor_id=actor,
        source_class=source_class, origin=AttestedOrigin(
            origin_id=f"delivery:{original or source_id}", occurrence_id=original or source_id,
            actor_id=actor, source_class=source_class,
        ),
    )


def _session(*messages):
    local, local_policy = conversation_source_evidence(_SCOPE, dispatch_actors=(_DISPATCH,), release_actors=(_RELEASER,))
    slots, issuers, slot_policy = booking_revision_rules(_SCOPE, dispatch_actors=(_DISPATCH,))
    records, record_policy = equipment_records(_SCOPE, service_actors=(), release_actors=(_RELEASER,))
    return make_session(
        messages, scope=_SCOPE, language="en", correction_actors=(_DISPATCH,), backend="controlled", model="test",
        source_evidence_forms=local, versioned_slots=slots, conversation_issuers=issuers, record_forms=records,
        record_policy=(*local_policy, *slot_policy, *record_policy),
    )


def _statements(session, message):
    stage = session.extractor.extract_source(message)
    assert stage.source_diagnostics.source_evidence_analysis == "available"
    for item in stage.source_evidence:
        assert session.extractor.verify_source_evidence(message, item)
        assert all(message.text[span.start:span.end] == span.quote for span in item.spans)
    return stage, {item.statement.kind: item.statement for item in stage.source_evidence if item.statement is not None}


def test_observation_clock_and_hypothesis_survive_varied_framing():
    floor = _source("floor", "End of the morning round. I found an oily patch beneath TK-62's tray in bay 7. "
                    "It might be a hose leak. Radio the evening crew.", actor="floor-operator")
    dry = _source("inspection", "I examined the hydraulic lines and couplings on TK-62 in bay 7. "
                  "The fittings were dry at 11:05. Return keys to the desk.", actor="yard-mechanic")
    late = _source("bad-clock", dry.text.replace("11:05", "14:05"), actor="yard-mechanic")
    session = _session(floor, dry, late)
    _, floor_statements = _statements(session, floor)
    patch, cause = floor_statements["patch_observation"], floor_statements["possible_cause"]
    assert (patch.actor.actor_id, patch.asset_key, patch.literal, patch.effective_at) == (
        "floor-operator", "TK-62", "oily patch", floor.observed_at,
    )
    assert (cause.asset_key, cause.modality, cause.literal, cause.effective_at) == ("TK-62", "tentative", "hose leak", None)
    _, dry_statements = _statements(session, dry)
    inspection = dry_statements["dry_inspection"]
    assert (inspection.actor.actor_id, inspection.asset_key, inspection.effective_at) == (
        "yard-mechanic", "TK-62", datetime(2025, 9, 18, 15, 5, tzinfo=UTC),
    )
    _, late_statements = _statements(session, late)
    assert late_statements["dry_inspection"].effective_at is None
    assert late_statements["dry_inspection"].unresolved[0].field == "observed_clock"


@pytest.mark.parametrize("text", (
    '"I found an oily patch beneath TK-62\'s tray in bay 7."',
    "A training example. I found an oily patch beneath TK-62's tray in bay 7.",
    "I found an oily patch beneath TK-62's tray in bay 7. I retract that report.",
    "If I found an oily patch beneath TK-62's tray in bay 7, I'd phone the desk.",
    "Dispatch said the following. I found an oily patch beneath TK-62's tray in bay 7.",
    "Dispatch bulletin from another crew:\nI found an oily patch beneath TK-62's tray in bay 7.",
))
def test_nonassertive_or_repudiated_patches_remain_text_occurrences(text):
    message = _source("nonobservation", text)
    stage, statements = _statements(_session(message), message)
    assert statements == {}
    assert stage.source_evidence[0].spans[0].quote == text


def test_same_name_badges_and_roles_remain_actor_local_and_unenrolled():
    employee = _source("staff", "I am Alex, the Graystone loading lead. My staff badge is RT-82. "
                       "I am Lark on the radio. The phone is charging.", actor="yard-staff-opaque")
    vendor = _source("vendor", "My vendor badge is AC-40. Graystone's Alex is a different person. "
                     "I handle invoice questions. Email works for me.", actor="vendor-opaque", source_class="supplier")
    session = _session(employee, vendor)
    _, staff = _statements(session, employee)
    _, supplier = _statements(session, vendor)
    assert {kind: row.literal for kind, row in staff.items()} == {
        "roster_role": "loading lead", "badge_claim": "RT-82", "radio_handle_claim": "Lark",
    }
    assert {kind: row.literal for kind, row in supplier.items()} == {
        "actor_distinction": "Graystone's Alex", "roster_role": "invoice questions", "badge_claim": "AC-40",
    }
    assert staff["roster_role"].actor != supplier["roster_role"].actor
    assert all(statement.unresolved[0].reason == "not_independently_enrolled" for statement in (
        staff["badge_claim"], staff["radio_handle_claim"], supplier["badge_claim"],
    ))


def test_source_verifier_rechecks_booking_endpoints_and_independently_dated_clause():
    message = _source("board", _ORIGINAL, actor=_DISPATCH, source_class=DISPATCH_BOOKING)
    session = _session(message)
    source, _ = _statements(session, message)
    roles = {item.statement.booking_key: item for item in source.source_evidence if item.statement is not None}
    original, secondary = roles["LF-42"], roles["YD-99"]
    assert original.statement is not None and secondary.statement is not None
    assert (original.statement.booked_party, original.statement.asset_key, original.statement.revision_number) == (
        "Copper Mill", "TK-62", 1,
    )
    assert (secondary.statement.booked_party, secondary.statement.asset_key, secondary.statement.revision_number,
            secondary.statement.delivery_at) == ("Birch Farm", "WL-79", None, datetime(2025, 9, 20, 15, tzinfo=UTC))
    assert {role.role: role.span.quote for role in secondary.roles}["day"] == "Sat Sep 20"
    assert {role.role for role in secondary.roles if role.reference is not None and role.reference.kind == "local"} == {
        "booked_party", "asset_key", "booking_key",
    }
    expected = {BOOKING_ASSET, BOOKING_DELIVERY_TIME, CURRENT_BOOKING_REVISION}
    assert {relation.predicate for relation in source.relationships} == expected
    relationships = [rel for rel in source.relationships if rel.source_evidence_id == secondary.occurrence_id]
    assert {rel.predicate for rel in relationships} == {BOOKING_ASSET, BOOKING_DELIVERY_TIME}
    assignment = next(rel for rel in relationships if rel.predicate == BOOKING_ASSET)
    entities = {entity.member_id: entity for entity in source.entities}
    assert isinstance(assignment.object, str)
    subject, asset = entities[assignment.subject_member_id], entities[assignment.object]
    verify = session.extractor.source_proof_is_current
    assert verify(message, session.qualification, session.policy, subject, assignment, asset)
    assert not verify(message, session.qualification, session.policy, subject, assignment,
                      asset.model_copy(update={"distinguishing_key": "TK-62"}))
    altered = secondary.model_copy(update={"statement": secondary.statement.model_copy(update={"booked_party": "Copper Mill"})})
    assert not session.extractor.verify_source_evidence(message, altered)
    reassessed = session.extractor.reassess_source(message, source)
    assert reassessed.source_evidence == source.source_evidence
    assert reassessed.provider_dispatch_bounds.upper == 0


@pytest.mark.parametrize(("text", "secondary_day"), (
    (_ORIGINAL.replace("Birch Farm has", "Sat Sep 27: Birch Farm has"), date(2025, 9, 27)),
    (_ORIGINAL.replace("Birch Farm has", "Fri Sep 20: Birch Farm has"), None),
    (_ORIGINAL.replace("Birch Farm has", "West Board route: Birch Farm has"), None),
    (_ORIGINAL.replace("Birch Farm has", "Use the south gate. Birch Farm has"), None),
    (_ORIGINAL.replace("at 11 a.m.", "at 25 a.m."), None),
))
def test_separate_clause_requires_own_valid_heading_or_allowed_inheritance(text, secondary_day):
    message = _source("board", text, actor=_DISPATCH, source_class=DISPATCH_BOOKING)
    source, _ = _statements(_session(message), message)
    assert sum(rel.predicate == CURRENT_BOOKING_REVISION for rel in source.relationships) == 1
    dates = [rel.object for rel in source.relationships if rel.predicate == BOOKING_DELIVERY_TIME]
    dated = []
    for value in dates:
        assert isinstance(value, ScalarValue) and isinstance(value.value, datetime)
        dated.append(value.value.date())
    assert dated == ([secondary_day] if secondary_day else [])


def test_conditional_offer_and_scoped_question_keep_distinct_clocks_and_acts():
    offer = _source("offer", "I can get TK-62 staged for the 2 p.m. run if Morgan signs the release by 1 p.m. Saturday. "
                    "The keys are on my desk.", actor="loading-crew")
    question = _source("question", "The customer called. May I tell Copper Mill that TK-62 is cleared for "
                       "the two o'clock delivery on Saturday?")
    pending = _source("pending", "I'm checking SC-82. The fitted latch serial is still unmatched and "
                      "outbound release is still unsigned. I'll call the supervisor.", actor=_RELEASER)
    session = _session(offer, question, pending)
    offer_source, offer_statements = _statements(session, offer)
    question_source, question_statements = _statements(session, question)
    pending_source, pending_statements = _statements(session, pending)
    stage = offer_statements["staging_offer"]
    assert (stage.modality, stage.asset_key, stage.authority_label, stage.deadline_at, stage.delivery_at) == (
        "conditional", "TK-62", "Morgan", datetime(2025, 9, 20, 17, tzinfo=UTC), datetime(2025, 9, 20, 18, tzinfo=UTC),
    )
    ask = question_statements["release_question"]
    assert (ask.modality, ask.asset_key, ask.booked_party, ask.delivery_day, ask.delivery_at, ask.literal) == (
        "questioned", "TK-62", "Copper Mill", date(2025, 9, 20), None, "two o'clock",
    )
    assert set(pending_statements) == {"latch_status", "signature_status"}
    assert all((statement.modality, statement.polarity, statement.card_key, statement.effective_at) == (
        "denied", "negative", "SC-82", pending.observed_at,
    ) for statement in pending_statements.values())
    assert not any(source.relationships for source in (offer_source, question_source, pending_source))


def test_dated_signoff_binds_exact_party_card_asset_and_optional_booking_clock():
    valid = _source("signed", _DATED_SIGNOFF, actor=_RELEASER, source_class=RELEASE_RECORD)
    legacy = _source("legacy", "I matched the fitted guard latch serial for TK-62 to job card SC-82. "
                     "I signed outbound release on SC-82 for TK-62 only.", actor=_RELEASER, source_class=RELEASE_RECORD)
    wrong_actor = _source("wrong-actor", _DATED_SIGNOFF, actor="random-employee", source_class=RELEASE_RECORD)
    wrong_card = _source("wrong-card", _DATED_SIGNOFF.replace("on SC-82 for", "on SC-90 for"), actor=_RELEASER,
                         source_class=RELEASE_RECORD)
    stale = _source("stale", _DATED_SIGNOFF.replace("September 20", "September 17"), actor=_RELEASER,
                    source_class=RELEASE_RECORD)
    session = _session(valid, legacy, wrong_actor, wrong_card, stale)
    _, statements = _statements(session, valid)
    signed = statements["signed_release"]
    assert (signed.asset_key, signed.card_key, signed.booked_party, signed.booking_key, signed.delivery_day, signed.delivery_at) == (
        "TK-62", "SC-82", "Copper Mill", "LF-42", date(2025, 9, 20), datetime(2025, 9, 20, 14, tzinfo=UTC),
    )
    for message in (legacy, wrong_actor, wrong_card, stale):
        _, statements = _statements(session, message)
        assert "signed_release" not in statements
