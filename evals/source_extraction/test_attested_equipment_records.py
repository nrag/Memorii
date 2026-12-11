"""Exercise record authority, grounding, and replay with unrelated assets."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from belief_worlds.equipment_records import (
    LATCH_MATCHED,
    RELEASE_CARD,
    RELEASE_RECORD,
    RELEASE_SIGNED,
    SERVICE_RECORD,
    equipment_records,
)
from belief_worlds.producer import make_session
from belief_worlds.replay import ReplayInputError, replay
from belief_worlds.vineyard import compare_vineyard, load_vineyard
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    SourceMessage,
)
from run_belief_world_evals import BUNDLE_ROOT, RunSettings, _vineyard_report

_SCOPE = "riverside-workshop"
_START = datetime(2025, 9, 18, 8, tzinfo=UTC)
_RELEASE = (
    "I matched the fitted guard latch serial for Q-802 to job card WO-77. "
    "I signed outbound release on WO-77 for Q-802 only."
)


def _message(identity, text, actor, kind, *, origin_id=None):
    return SourceMessage(
        source_id=identity, revision="1", digest=sha256(text.encode()).hexdigest(), text=text,
        observed_at=_START + timedelta(minutes=identity == "signed-note"), scope=_SCOPE,
        language="en", actor_id=actor, source_class=kind,
        origin=AttestedOrigin(
            origin_id="record:" + (origin_id or identity), occurrence_id=origin_id or identity,
            actor_id=actor, source_class=kind,
        ),
    )


def _session(messages):
    forms, rules = equipment_records(_SCOPE, service_actors=("repair-desk",), release_actors=("shift-lead",))
    return make_session(
        messages, scope=_SCOPE, language="en", correction_actors=(), backend="controlled", model="test",
        record_forms=forms, record_policy=rules,
    )


def _run(*messages):
    session = _session(messages)
    return replay(
        session.extractor, messages, scope=_SCOPE,
        qualification=session.qualification, policy=session.policy, clock=session.clock,
    )


def test_attested_service_and_release_reuse_exact_equipment_and_card_keys():
    service = _message(
        "repair-note", "We fitted a replacement guard latch to Q-802 and recorded the required serial on job card WO-77.",
        "repair-desk", SERVICE_RECORD,
    )
    signed = _message("signed-note", _RELEASE, "shift-lead", RELEASE_RECORD)
    run = _run(service, signed)
    initial, final = run.steps
    assert {item.proposition.predicate for item in initial.admitted} == {RELEASE_CARD}
    assert {item.proposition.predicate for item in final.admitted} == {LATCH_MATCHED, RELEASE_SIGNED}
    assert final.before.entities == final.after.entities
    assert {item.distinguishing_key for item in final.after.entities} == {"Q-802", "WO-77"}
    for effect in final.admitted:
        evidence, = effect.proposition.evidence
        assert evidence.actor_id == "shift-lead" and evidence.source_id == signed.source_id
        assert evidence.span is not None and evidence.span.quote == signed.text


@pytest.mark.parametrize(
    ("text", "actor", "kind", "origin"),
    (
        ("Did the lead sign outbound release for Q-802?", "shift-lead", RELEASE_RECORD, None),
        (_RELEASE.replace("I signed", "I did not sign"), "shift-lead", RELEASE_RECORD, None),
        (_RELEASE.replace("I signed", "I will sign"), "shift-lead", RELEASE_RECORD, None),
        (_RELEASE.replace("Q-802 only", "Q-803 only"), "shift-lead", RELEASE_RECORD, None),
        (_RELEASE.replace("release on WO-77", "release on WO-78"), "shift-lead", RELEASE_RECORD, None),
        (_RELEASE, "staff-without-release-grant", RELEASE_RECORD, None),
        (_RELEASE, "shift-lead", "staff", None),
        (_RELEASE, "shift-lead", RELEASE_RECORD, "original-signed-note"),
        (_RELEASE + " This is a draft.", "shift-lead", RELEASE_RECORD, None),
    ),
)
def test_unsafe_or_unenrolled_record_cannot_establish_release(text, actor, kind, origin):
    run = _run(_message("signed-note", text, actor, kind, origin_id=origin))
    assert not run.graph.entities and not run.graph.propositions
    assert not any(item.qualification == "qualified" for item in run.steps[0].source.relationships)


def test_record_with_changed_content_cannot_establish_release():
    signed = _message("signed-note", _RELEASE, "shift-lead", RELEASE_RECORD)
    other = signed.model_copy(update={"text": _RELEASE.replace("Q-802", "Q-803")})
    stage = _session((other,)).extractor.extract_source(other)
    assert not stage.relationships
    assert stage.source_diagnostics.reason == "source_binding_mismatch"
    with pytest.raises(ReplayInputError, match="source_binding_mismatch"):
        _run(other)


def test_vineyard_comparison_requires_effect_on_expected_pair():
    settings = RunSettings(backend="controlled", model="test", config=None, assets=None)
    report = _vineyard_report(BUNDLE_ROOT, settings, None)
    assert report["comparison"]["signed_release"]["status"] == "matched_release_effect"
    bundle, _ = load_vineyard(BUNDLE_ROOT)
    reference = json.loads((BUNDLE_ROOT / "world_drafts" / "vineyard_expected_graph.json").read_bytes())
    opening = report["opening"]
    branches = report["branches"]
    wrong_asset = {"entity_id": "other-asset", "key": "Q-802"}
    wrong_card = {"entity_id": "other-card", "key": "WO-77"}
    other_card_edge = deepcopy(next(row for row in opening["graph"]["propositions"] if row["predicate"] == RELEASE_CARD))
    other_card_edge["subject_id"] = wrong_asset["entity_id"]
    other_card_edge["object"]["entity_id"] = wrong_card["entity_id"]
    for graph in (opening["graph"], branches["signed_release"]["graph"]):
        graph["entities"].extend((wrong_asset, wrong_card))
        graph["propositions"].append(other_card_edge)
    for row in branches["signed_release"]["graph"]["propositions"]:
        if row["predicate"] in {LATCH_MATCHED, RELEASE_SIGNED}:
            row["subject_id"] = wrong_asset["entity_id"]
            row["object"]["entity_id"] = wrong_card["entity_id"]
    comparison = compare_vineyard(reference, bundle, opening, branches)
    assert comparison["signed_release"]["status"] == "unexpected_release_effect"
