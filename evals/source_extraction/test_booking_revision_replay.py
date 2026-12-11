"""Replay signed revision changes with unrelated bookings and varied wording."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from belief_worlds.conversation_forms import (
    CURRENT_BOOKING_REVISION,
    DISPATCH_BOOKING,
    booking_revision_rules,
)
from belief_worlds.producer import make_session
from belief_worlds.replay import replay
from belief_worlds.vineyard import compare_vineyard, load_vineyard
from run_belief_world_evals import BUNDLE_ROOT, RunSettings, _vineyard_report

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    SourceMessage,
)

_SCOPE = "warehouse-cycle"
_OPERATOR = "receiving-lead"
_ISSUER = "assigned-dock-board"
_ORIGINAL = (
    "Sat Sep 20: Copper Mill booked TK-62 for 10 a.m., LF-42 revision 1. "
    "Use the east gate and text Rowan when the carrier leaves. "
    "Birch Farm has WL-79 at 11 a.m. on YD-99. "
    "They are separate bookings; keep the equipment tags with the jobs."
)
_UNRELATED = "Sat Sep 20: Booking YD-99 revision 1 schedules delivery for 10 a.m."
_CORRECTION = (
    "LF-42 revision 2 changes the TK-62 booking on Sat Sep 20 from 10 a.m. to 2 p.m. "
    "Retain revision 1 in booking history and record the correction on revision 2. "
    "Birch Farm's 11 a.m. WL-79 booking YD-99 is unchanged."
)
_INTERVENING_CHANGE = "Sat Sep 20: Booking LF-42 revision 3 replaces revision 1 and changes the delivery from 10 a.m. to 12 p.m."


def _source(identity, text, hour, *, actor=_OPERATOR, original=None):
    occurrence = original or identity
    return SourceMessage(
        source_id=identity, revision="1", text=text, digest=sha256(text.encode()).hexdigest(),
        observed_at=datetime(2025, 9, 18, hour, tzinfo=UTC), scope=_SCOPE, language="en",
        timezone="America/New_York", actor_id=actor, source_class=DISPATCH_BOOKING,
        origin=AttestedOrigin(
            origin_id=f"receipt:{occurrence}", occurrence_id=occurrence, actor_id=actor, source_class=DISPATCH_BOOKING,
        ),
    )


def _run(*messages):
    forms, issuers, policy = booking_revision_rules(_SCOPE, dispatch_actors=(_OPERATOR,), issuer_namespace=_ISSUER)
    session = make_session(
        messages, scope=_SCOPE, language="en", correction_actors=(_OPERATOR,), backend="controlled", model="test",
        versioned_slots=forms, conversation_issuers=issuers, record_policy=policy,
    )
    return replay(session.extractor, messages, scope=_SCOPE,
                  qualification=session.qualification, policy=session.policy, clock=session.clock)


def _active(run, when):
    entities = {row.entity_id: (row.issuer_namespace, row.distinguishing_key) for row in run.graph.entities}
    rows = [
        (entities[row.subject_id], (row.object.value.revision, row.object.value.value))
        for row in run.graph.read_propositions(scope=_SCOPE, effective_at=when)
        if row.slot == CURRENT_BOOKING_REVISION
    ]
    assert len(dict(rows)) == len(rows)
    return dict(rows)


def test_authorized_board_amendment_preserves_the_original_receipt_and_other_booking():
    original = _source("original", _ORIGINAL, 8)
    independent = _source("independent", _UNRELATED, 9)
    correction = _source("amended", _CORRECTION, 10)
    run = _run(original, independent, correction, correction)
    earlier, = run.steps[0].admitted
    amended, = run.steps[2].admitted
    assert amended.disposition == "correct" and amended.predecessor == earlier.proposition
    assert amended.proposition.evidence[0].span.quote == correction.text
    assert _active(run, correction.observed_at) == {
        (_ISSUER, "LF-42"): (2, datetime(2025, 9, 20, 18, tzinfo=UTC)),
        (_ISSUER, "YD-99"): (1, datetime(2025, 9, 20, 14, tzinfo=UTC)),
    }
    assert _active(run, independent.observed_at)[_ISSUER, "LF-42"] == (1, datetime(2025, 9, 20, 14, tzinfo=UTC))
    archived, = run.graph.history
    assert archived.version_id == earlier.proposition.version_id
    assert archived.evidence == earlier.proposition.evidence
    assert not run.steps[3].admitted


@pytest.mark.parametrize(("text", "actor", "original"), (
    (_CORRECTION.replace("from 10 a.m.", "from 9 a.m."), _OPERATOR, None),
    (_CORRECTION.replace("on revision 2", "on revision 1"), _OPERATOR, None),
    (_CORRECTION.replace("Retain revision 1", "Retain revision 6"), _OPERATOR, None),
    (_CORRECTION.replace("booking YD-99", "booking LF-42"), _OPERATOR, None),
    (_CORRECTION + " Do not apply this change yet.", _OPERATOR, None),
    (_CORRECTION, "another-dispatcher", None),
    (_CORRECTION, _OPERATOR, "different-receipt"),
))
def test_mismatched_or_unverified_corrections_cannot_change_the_pointer(text, actor, original):
    correction = _source("amended", text, 10, actor=actor, original=original)
    run = _run(_source("original", _ORIGINAL, 8), correction)
    assert not run.steps[-1].admitted
    assert _active(run, correction.observed_at)[_ISSUER, "LF-42"][0] == 1


def test_same_correction_requires_the_exact_active_predecessor():
    correction = _source("amended", _CORRECTION, 10)
    missing = _run(_source("independent", _UNRELATED, 8), correction)
    stale = _run(_source("original", _ORIGINAL, 8), _source("intervening", _INTERVENING_CHANGE, 9), correction)
    assert not missing.steps[-1].admitted and not stale.steps[-1].admitted
    assert _active(missing, correction.observed_at) == {(_ISSUER, "YD-99"): (1, datetime(2025, 9, 20, 14, tzinfo=UTC))}
    assert _active(stale, correction.observed_at)[_ISSUER, "LF-42"][0] == 3


def test_a_second_initial_declaration_does_not_replace_the_active_revision():
    competing = _source("competing", "Sat Sep 20: Booking LF-42 revision 4 schedules delivery for 5 p.m.", 9)
    run = _run(_source("original", _ORIGINAL, 8), competing)
    assert not run.steps[-1].admitted
    assert _active(run, competing.observed_at)[_ISSUER, "LF-42"][0] == 1


def test_an_unrelated_booking_may_share_a_hyphenated_prefix():
    correction = _source("amended", _CORRECTION.replace("YD-99", "LF-42-SIDE"), 10)
    run = _run(_source("original", _ORIGINAL, 8), correction)
    assert _active(run, correction.observed_at)[_ISSUER, "LF-42"][0] == 2


@pytest.mark.parametrize("mutation", ("predecessor", "history", "other_issuer"))
def test_world_comparison_requires_exact_qualified_transition(mutation):
    settings = RunSettings(backend="controlled", model="test", config=None, assets=None)
    report = _vineyard_report(BUNDLE_ROOT, settings, None)
    comparison = report["comparison"]["booking_revisions"]
    transition, = comparison["expected_transitions"]
    assert transition["status"] == "matched_transition"
    assert not comparison["unexpected_corrections"]
    bundle, _ = load_vineyard(BUNDLE_ROOT)
    ref_path = BUNDLE_ROOT / "world_drafts" / "vineyard_expected_graph.json"
    reference = json.loads(ref_path.read_bytes())
    opening = report["opening"]
    correction, = (step for step in opening["trace"] if any(entry["disposition"] == "correct" for entry in step["admitted"]))
    effect, = (entry for entry in correction["admitted"] if entry["disposition"] == "correct")
    match mutation:
        case "predecessor":
            effect["predecessor"]["version_id"] = "another-prior-version"
        case "history":
            prior = next(row for row in opening["graph"]["history"] if row["version_id"] == effect["predecessor"]["version_id"])
            prior["object"]["value"]["value"] = "2025-08-16T09:00:00-07:00"
        case "other_issuer":
            extra = deepcopy(effect)
            other = deepcopy(next(item for item in opening["graph"]["entities"]
                                  if item["entity_id"] == effect["proposition"]["subject_id"]))
            other.update(entity_id="other-booking-id", issuer_namespace="unrelated-issuer")
            opening["graph"]["entities"].append(other)
            extra["proposition"].update(subject_id=other["entity_id"], slot_anchor_id=other["entity_id"])
            correction["admitted"].append(extra)
    comparison = compare_vineyard(reference, bundle, opening, report["branches"])["booking_revisions"]
    expected = "matched_transition" if mutation == "other_issuer" else "missing_or_incorrect_transition"
    assert comparison["expected_transitions"][0]["status"] == expected
    assert comparison["unexpected_corrections"]
