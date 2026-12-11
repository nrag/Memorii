"""Verify literal conversation facts independently of a model reply."""

import json
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from belief_worlds.conversation_forms import (
    EQUIPMENT_DESCRIPTION,
    RADIO_HANDLE,
    SCHEDULED_DELIVERY,
    conversation_forms,
)
from belief_worlds.equipment_records import SERVICE_RECORD
from belief_worlds.producer import make_session
from belief_worlds.replay import replay
from belief_worlds.vineyard import compare_vineyard, load_vineyard
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    SourceMessage,
)
from run_belief_world_evals import BUNDLE_ROOT, RunSettings, _vineyard_report

_SCOPE = "cascade-workshop"
_CLOCK = datetime(2025, 9, 18, 14, tzinfo=UTC)
_BOOKING = "RQ-63 revision 3 changes the PN-15 booking on Sat Sep 20 from 10 a.m. to 2 p.m."


def _message(text, *, actor="routing-lead", source_class="staff", source_id="chat-1", occurrence=None,
             timezone="America/New_York", observed_at=_CLOCK):
    return SourceMessage(
        source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(), text=text,
        observed_at=observed_at, scope=_SCOPE, language="en", actor_id=actor, source_class=source_class,
        timezone=timezone, origin=AttestedOrigin(
            origin_id=f"observation:{occurrence or source_id}", occurrence_id=occurrence or source_id,
            source_class=source_class, actor_id=actor,
        ),
    )


def _execute(*messages):
    forms, rules = conversation_forms(
        _SCOPE, staff_actors=("routing-lead",), service_actors=("repair-shop",), dispatch_actors=("routing-lead",),
    )
    session = make_session(
        messages, scope=_SCOPE, language="en", correction_actors=(), backend="controlled", model="test",
        conversation_forms=forms, record_policy=rules,
    )
    return replay(session.extractor, messages, scope=_SCOPE,
                  qualification=session.qualification, policy=session.policy, clock=session.clock)


def test_direct_declarations_bind_exact_distinct_subjects_and_value():
    description = _message("PN-15 is a folding metal lift.", actor="repair-shop",
                           source_class=SERVICE_RECORD, source_id="desc")
    radio = _message("My radio handle is Finch and my staff badge is RR-67.", source_id="radio")
    original = _message("Sat Sep 20: Pine Harbor booked PN-15 for 10 a.m., RQ-63 revision 2.", source_id="book")
    changed = _message(_BOOKING, source_id="change")
    graph = _execute(description, radio, original, changed).graph
    key_by_id = {item.entity_id: item.distinguishing_key for item in graph.entities}
    actual = {(key_by_id[item.subject_id], item.predicate): item.object.value for item in graph.propositions}
    assert actual == {
        ("PN-15", EQUIPMENT_DESCRIPTION): "folding metal lift",
        ("RR-67", RADIO_HANDLE): "Finch",
        ("RQ-63 revision 2", SCHEDULED_DELIVERY): datetime(2025, 9, 20, 14, tzinfo=UTC),
        ("RQ-63 revision 3", SCHEDULED_DELIVERY): datetime(2025, 9, 20, 18, tzinfo=UTC),
    }
    for claim, message in zip(graph.propositions, (description, radio, original, changed), strict=True):
        evidence, = claim.evidence
        assert evidence.span is not None and evidence.span.quote == message.text
        assert evidence.source_id == message.source_id


@pytest.mark.parametrize(("text", "kwargs"), (
    (_BOOKING, {"actor": "outside-authority"}),
    (_BOOKING, {"occurrence": "original-from-another-delivery"}),
    (_BOOKING, {"timezone": None}),
    (_BOOKING.replace("Sat Sep 20", "Fri Sep 20"), {}),
    (_BOOKING.replace("Sat Sep 20", "Sat Dec 20"), {}),
    (_BOOKING.replace("2 p.m.", "2 p.m.?"), {}),
    (f"She said that {_BOOKING}", {}),
    (f"If {_BOOKING} we can move it.", {}),
    (f"“{_BOOKING}”", {}),
    (f"Example only. {_BOOKING}", {}),
    ("RQ-63 revision 3 schedules delivery on Sun Nov 2 at 1 a.m.", {
        "observed_at": datetime(2025, 10, 31, 14, tzinfo=UTC),
    }),
))
def test_ambiguous_unsupported_or_unauthorized_conversation_cannot_write(text, kwargs):
    result = _execute(_message(text, **kwargs))
    assert not result.graph.propositions
    assert not result.graph.entities


def test_vineyard_scorer_requires_exact_value_and_retains_known_fact_matches():
    settings = RunSettings(backend="controlled", model="test", config=None, assets=None)
    report = _vineyard_report(BUNDLE_ROOT, settings, None)
    counts = report["comparison"]["opening"]["facts"]
    assert counts["matched"] == 4
    assert counts["missing"] == 34
    bundle, _ = load_vineyard(BUNDLE_ROOT)
    reference = json.loads((BUNDLE_ROOT / "world_drafts" / "vineyard_expected_graph.json").read_bytes())
    original = report["opening"]
    claims = original["graph"]["propositions"]
    wrong = next(item for item in claims if item["predicate"] == RADIO_HANDLE)
    wrong["object"]["value"] = "Fake label"
    comparison = compare_vineyard(reference, bundle, original, report["branches"])
    facts = comparison["opening"]["facts"]
    assert len(facts["matched_records"]) == 3
    assert facts["adjudication_candidates"] == [wrong]
