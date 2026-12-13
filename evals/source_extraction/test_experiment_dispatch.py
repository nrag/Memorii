"""Offline direct-class checks for independent recovery, typing and propositions."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from belief_extractor_eval_fixture import message
from belief_extractor_eval_notes import NOTES, entity, envelope
from memorii.core.semantic_ingestion import context_dispatch
from test_belief_aware_extractor import _action, _main
from test_context_trial import _direct, _normalize, _primary, _support
from test_guidance_dispatch import _calls, _start
from test_relationship_trial import _links


def _trial(note, responses):
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, responses, opening=1, mode="experiments")
    _, trial, _ = _start(note, source, engine, session, control, False)
    return engine, session, trial, control


def _frames(note):
    return {"frames": [{"evidence": note.lead, "occurrence": 1, "participants": [
        {"index": 1, "role": "coordinator"}, {"index": 2, "role": "activity"},
    ]}]}


def _reviews(note):
    vote = {"decisions": [_support(1, note.lead)]}
    link = {"subject": 2, "object": 1, "predicate": "coordinated_by", "frame": 1,
            "polarity": "positive", "modality": "asserted", "attribution": None}
    return [_primary(note), {"mentions": []}, _links(note.lead), vote,
            {"entities": _normalize()["entities"]}, _frames(note), {"relationships": [link, link]}, vote]


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note.language)
def test_independent_screen_typing_and_propositions(note):
    engine, _, trial, control = _trial(note, _reviews(note))
    raw = engine.extract(trial.message, trial.reader, trial=trial)
    out = trial.output
    recovery, typing, propositions = (out.variants[name] for name in ("recovery", "typing", "propositions"))
    calls = _calls(control)
    assert len(calls) == 8 and sum(kind == "stanza" for kind, _ in control.events) == 1
    assert len(raw.relationships) == len(out.primary_attempts) == 1
    assert recovery.views == {"mentions": raw, "screened": out.views["screened"]}
    assert recovery.reused_control and recovery.decisions == out.decisions
    assert all(a.outcome == "reused_control" and not a.dispatched for a in recovery.attempts)
    assert set(calls[4]) == {"entities", "source_text", "context"}
    assert typing.views["typed"].relationships == out.views["screened"].relationships
    assert typing.views["typed"].entities[0].proposed_type == "facilitator" != raw.entities[0].proposed_type
    assert calls[2] == calls[5] and calls[6] == {**calls[2], **_frames(note)}
    assert propositions.frame_indices == (1, 1) and propositions.rejections["links"] == ("duplicate_link",)
    assert propositions.binding_trace.slots == out.binding_trace.slots
    assert len(calls[7]["relationships"]) == propositions.new_links == len(propositions.decisions) == 1
    assert [r.predicate for r in propositions.views["screened"].relationships] == ["directs_work", "coordinated_by"]
    assert out.views["screened"].relationships[-1].predicate == "unseen_role"
    with pytest.raises(ValueError, match="reused"):
        engine.extract(trial.message, trial.reader, trial=trial)


def _broken(note):
    raw = _primary(note)
    action, = _action(note, completed=True)["action_states"]
    action.update(id="PRIVATE_ID", state_label="PRIVATE_STATE")
    action["roles"][0].update(label="PRIVATE_ROLE", grounding_quotes=[])
    raw["action_states"] = [action]
    raw["relationships"][0]["predicate"] = "PRIVATE_PREDICATE"
    return raw


def test_adapter_failure_consumes_only_independent_mentions_and_redacts_failed_receipt():
    note = NOTES[0]
    broken = _broken(note)
    broken["entities"].append(entity(3, "not in source", "PRIVATE_LABEL"))
    engine, session, trial, control = _trial(note, ["failed", broken])
    raw = engine.extract(trial.message, trial.reader, trial=trial)
    variant = trial.output.variants["recovery"]
    projection = variant.views["mentions"]
    assert [e.span.quote for e in projection.entities] == [note.person, note.task]
    assert variant.rejections == {"mentions": ("invalid_span",)}
    assert projection.relationships == raw.relationships == () and not raw.entities
    assert not trial.output.views and not variant.decisions and not variant.reused_control
    assert len(_calls(control)) == 2 and not any(a.dispatched for a in trial.output.attempts)
    receipt = session.freeze({"one": trial.message})["one"]
    assert receipt["attempts"][-1]["rejection_reason"] == "adapter"
    assert not receipt["stages"]["received"]["rows"]
    assert "PRIVATE_" not in json.dumps([receipt, projection.model_dump(mode="json"), variant.rejections])


@pytest.mark.parametrize("identifier", ["entity:2", "relationship:1", "event-state:1", "duplicate-action"])
def test_duplicate_member_id_excludes_the_entire_recovery(identifier):
    note = NOTES[0]
    broken = _broken(note)
    broken["entities"][0]["state"] = "open"
    broken["action_states"][0]["id"] = identifier
    if identifier == "duplicate-action":
        broken["action_states"].append(broken["action_states"][0])
    engine, _, trial, control = _trial(note, [broken])
    engine.extract(trial.message, trial.reader, trial=trial)
    variant = trial.output.variants["recovery"]
    assert not variant.views and variant.rejections == {"mentions": ("duplicate_member_id",)}
    assert len(_calls(control)) == 1


@pytest.mark.parametrize("model", ["different", None])
def test_wrong_primary_model_cannot_recover_even_a_validated_graph(model):
    note = NOTES[0]
    engine, session, trial, control = _trial(note, [_broken(note)])
    create = control.create

    def respond(**request):
        response = create(**request)
        response.model = model
        return response

    control.create = respond
    engine.extract(trial.message, trial.reader, trial=trial)
    assert not trial.output.variants["recovery"].views and len(_calls(control)) == 1
    receipt = session.freeze({"one": trial.message})["one"]
    assert receipt["attempts"][-1]["rejection_reason"] == "envelope_or_model"


@pytest.mark.parametrize("responses", [["failed"] * 3, ["malformed"], [envelope()],
                                       [envelope([entity(1, "a", "x"), entity(1, "b", "y")])]])
def test_failed_primary_fallback_and_abstention_stop_experiments(responses):
    count = len(responses)
    engine, _, trial, control = _trial(NOTES[0], responses)
    engine.extract(trial.message, trial.reader, trial=trial)
    assert len(_calls(control)) == count
    for variant in trial.output.variants.values():
        assert not variant.views and all(a.outcome == "dependency_unavailable" for a in variant.attempts)


def _split(note, halves, *, model="controlled", reason="max_output_tokens", count=3):
    link, = _links(note.lead)["relationships"]
    links = {"relationships": [{**link, "predicate": f"relation_{i}"} for i in range(count)]}
    responses = [_primary(note), {"mentions": []}, links, "incomplete", *halves, {"frames": []}]
    engine, _, trial, control = _trial(note, responses)
    create = control.create

    def respond(**request):
        response = create(**request)
        response.usage = SimpleNamespace(input_tokens=17, output_tokens=5)
        if response.status == "incomplete":
            response.model = model
            response.incomplete_details = SimpleNamespace(reason=reason)
        return response

    control.create = respond
    return engine, trial, control


@pytest.mark.parametrize("failed", [None, 0, 1, "both"])
def test_split_remaps_only_complete_votes_and_preserves_every_cost(failed):
    note = NOTES[0]
    halves = [{"decisions": [_support(1, note.lead), {**_support(2, note.lead), "verdict": "unsupported"}]},
              {"decisions": [_support(1, note.lead)]}]
    if failed in (0, "both"):
        halves[0]["decisions"][1].update(verdict="supported", direction=False)
    if failed in (1, "both"):
        halves[1] = "incomplete"
    engine, trial, control = _split(note, halves)
    raw = engine.extract(trial.message, trial.reader, trial=trial)
    out = trial.output
    variant = out.variants["recovery"]
    calls = _calls(control)
    assert len(calls) == 7 and calls[6] == calls[2]
    assert [c["source_text"] for c in calls[4:6]] == [trial.message.text] * 2
    assert [[row["index"] for row in call["relationships"]] for call in calls[4:6]] == [[1, 2], [1]]
    assert calls[5]["relationships"][0] == {**calls[3]["relationships"][2], "index": 1}
    assert all((a.input_tokens, a.output_tokens) == (17, 5) for a in [*out.attempts, *variant.attempts])
    assert out.attempts[-1].outcome == "incomplete" and "screened" not in out.views
    assert variant.new_links == 3 and not variant.reused_control and not out.variants["typing"].views
    assert out.variants["propositions"].views["screened"] == out.views["expanded"]
    links = out.views["combined"].relationships[-3:]
    expected = {None: (0, 1, 2), 0: (2,), 1: (0, 1), "both": ()}[failed]
    assert [d.member_id for d in variant.decisions] == [links[i].member_id for i in expected]
    if failed == "both":
        assert set(variant.views) == {"mentions"}
    else:
        view = "screened" if failed is None else "partial"
        assert set(variant.views) == {"mentions", view}
        assert variant.views[view].relationships == (*raw.relationships, *(links[i] for i in expected if i != 1))


@pytest.mark.parametrize("kwargs", [{"model": None}, {"model": "wrong"}, {"reason": "content_filter"},
                                    {"reason": "unknown"}, {"count": 1}])
def test_only_matching_model_and_splittable_token_exhaustion_retry(kwargs):
    engine, trial, control = _split(NOTES[0], [], **kwargs)
    engine.extract(trial.message, trial.reader, trial=trial)
    variant = trial.output.variants["recovery"]
    assert set(variant.views) == {"mentions"} and not any(a.dispatched for a in variant.attempts)
    assert len(_calls(control)) == 5


def test_empty_typing_and_independent_proposition_failures():
    note = NOTES[0]
    engine, _, trial, control = _trial(note, [_main(note), {"mentions": []}, {"relationships": []},
                                              _frames(note), "malformed"])
    engine.extract(trial.message, trial.reader, trial=trial)
    typing = trial.output.variants["typing"]
    assert typing.attempts[0].outcome == "no_candidates"
    assert typing.views["typed"] == trial.output.views["screened"]
    proposals = trial.output.variants["propositions"]
    assert proposals.frames and not proposals.views and len(_calls(control)) == 5
    assert [a.outcome for a in proposals.attempts] == ["completed", "malformed", "dependency_unavailable"]


@pytest.mark.parametrize("stop", [1, 3, 5, 7, 8, 9])
def test_access_loss_discards_pending_and_published_material(stop):
    note = NOTES[0]
    engine, session, trial, control = _trial(note, _reviews(note))
    if stop <= 8:
        control.revoke_after = stop
        with pytest.raises(PermissionError):
            engine.extract(trial.message, trial.reader, trial=trial)
    else:
        engine.extract(trial.message, trial.reader, trial=trial)
        control.authorized = False
        with pytest.raises(PermissionError):
            engine.check_trial_access(trial)
        control.authorized = True
    outputs = (trial.output, *trial.output.variants.values())
    assert sum(a.dispatched for out in outputs for a in out.attempts) == len(_calls(control)) - 1 == min(stop, 8) - 1
    for out in outputs:
        assert out.revoked and not out.views and not out.decisions and not out.rejections
        assert not out.frames and not out.frame_indices and out.binding_trace is None
        assert not out.trace and not out.resolved and all(a.reason is None for a in out.attempts)
    trace = session.freeze({"one": trial.message})["one"]
    assert all(not stage["rows"] for stage in trace["stages"].values())


def test_registration_and_experiment_mode_are_mandatory(monkeypatch):
    engine, _, trial, control = _trial(NOTES[0], [])
    with pytest.raises(ValueError, match="catalogue"):
        replace(trial, relation_registrations=None)
    with pytest.raises(ValueError, match="guidance"):
        replace(trial, guidance_registrations=("a", "b"))
    original = context_dispatch.relationship_contract

    def changed(stage):
        contract = original(stage)
        return contract.model_copy(update={"registration_digest": "changed"}) if stage == "project" else contract

    monkeypatch.setattr(context_dispatch, "relationship_contract", changed)
    with pytest.raises(PermissionError):
        engine.extract(trial.message, trial.reader, trial=trial)
    assert not control.events


@pytest.mark.parametrize("partial", [False, True])
def test_failed_occurrence_never_exports_provider_label(partial):
    note = NOTES[0]
    replies = _reviews(note) if partial else [envelope([])]
    rejected = entity(3, "absent from this source", "PRIVATE_UNBOUND_LABEL")
    replies[0]["entities"].append(rejected)
    engine, session, trial, _ = _trial(note, list(replies))
    result = engine.extract(trial.message, trial.reader, trial=trial)
    trace = session.freeze({"one": trial.message})["one"]
    assert trace["attempts"][-1]["outcome"] == ("accepted" if partial else "abstained")
    rows = trace["stages"]["received"]["rows"]
    assert any(r["reason"] == "invalid_occurrence" and r["label"] is None for r in rows)
    assert "PRIVATE_UNBOUND_LABEL" not in json.dumps([result.model_dump(mode="json"), trace])
    if partial:
        assert any(r["label"] == replies[0]["entities"][0]["type"] for r in rows)
        assert result.entities and trial.output.variants["typing"].views
