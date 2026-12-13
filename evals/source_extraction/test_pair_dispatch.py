"""Controlled direct checks for the opt-in grounded pair review."""
import json

import pytest
from belief_extractor_eval_fixture import message
from belief_extractor_eval_notes import NOTES
from belief_worlds.candidate_inputs import _control
from belief_worlds.context_run import _binding, _receipt
from memorii.core.semantic_ingestion.relationship_pairs import (
    missing_pairs,
    uncovered_directions,
)
from test_context_trial import _direct, _primary, _support
from test_guidance_dispatch import _calls, _start
from test_relationship_trial import _links


def _trial(note, responses):
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, responses, opening=1, mode="grounded")
    _, trial, _ = _start(note, source, engine, session, control, False)
    return engine, trial, control


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note.language)
def test_pair_review_accepts_only_screened_solicited_claims(note):
    link = _links(note.lead)["relationships"][0]
    reverse = {**link, "subject": link["object"], "object": link["subject"], "predicate": "reverse_role"}
    vote = {"decisions": [_support(1, note.lead)]}
    engine, trial, control = _trial(note, [_primary(note), {"mentions": []}, _links(note.lead), vote,
                                           {"relationships": [reverse]}, vote])
    raw = engine.extract(trial.message, trial.reader, trial=trial)
    out = trial.output
    variant = out.variants["pairs"]
    assert len(_calls(control)) == 6
    assert out.variants["recovery"].views["screened"] == out.views["screened"]
    assert variant.views["screened"].relationships[:len(out.views["screened"].relationships)] == out.views["screened"].relationships
    assert variant.views["screened"].relationships[-1].predicate == "reverse_role"
    assert raw.relationships == out.views["screened"].relationships[:len(raw.relationships)]
    assert len({row.member_id for row in variant.views["screened"].relationships}) == len(variant.views["screened"].relationships)
    assert len(variant.pairs) == len({tuple(sorted(pair)) for pair in variant.pairs})


@pytest.mark.parametrize("response", ["malformed", "failed", {"relationships": []}])
def test_pair_failure_or_empty_does_not_invent_links(response):
    note = NOTES[0]
    vote = {"decisions": [_support(1, note.lead)]}
    engine, trial, _ = _trial(note, [_primary(note), {"mentions": []}, _links(note.lead), vote, response])
    engine.extract(trial.message, trial.reader, trial=trial)
    variant = trial.output.variants["pairs"]
    if isinstance(response, dict):
        assert variant.views["screened"] == trial.output.variants["recovery"].views["screened"]
    else:
        assert not variant.views


def test_covered_orientation_is_discarded_while_reverse_is_verified():
    note = NOTES[0]
    link = _links(note.lead)["relationships"][0]
    reverse = {**link, "subject": link["object"], "object": link["subject"], "predicate": "reverse_role"}
    vote = {"decisions": [_support(1, note.lead)]}
    reject = {"decisions": [{**_support(1, note.lead), "verdict": "unsupported"}]}
    engine, trial, _ = _trial(note, [_primary(note), {"mentions": []}, _links(note.lead), vote,
                                      {"relationships": [link, reverse]}, reject])
    engine.extract(trial.message, trial.reader, trial=trial)
    variant = trial.output.variants["pairs"]
    assert variant.rejections["pairs"] == ("unsolicited_or_covered",)
    assert variant.new_links == 1
    assert variant.views["screened"] == trial.output.variants["recovery"].views["screened"]


def test_access_loss_during_pair_review_revokes_every_view():
    note = NOTES[0]
    vote = {"decisions": [_support(1, note.lead)]}
    engine, trial, control = _trial(note, [_primary(note), {"mentions": []}, _links(note.lead), vote,
                                            {"relationships": []}])
    control.revoke_after = 5
    with pytest.raises(PermissionError):
        engine.extract(trial.message, trial.reader, trial=trial)
    assert trial.output.revoked and all(not v.views for v in trial.output.variants.values())


def test_fresh_pair_receipt_rebinds_from_exact_catalogue():
    note = NOTES[0]
    source = message(note)
    link = _links(note.lead)["relationships"][0]
    reverse = {**link, "subject": link["object"], "object": link["subject"], "predicate": "reverse_role"}
    vote = {"decisions": [_support(1, note.lead)]}
    engine, session, control = _direct(note, {"one": source},
                                       [_primary(note), {"mentions": []}, _links(note.lead), vote,
                                        {"relationships": [reverse]}, vote], opening=1, mode="grounded")
    _, trial, _ = _start(note, source, engine, session, control, False)
    raw = engine.extract(source, trial.reader, trial=trial)
    out = trial.output
    def export(output):
        return {**_receipt(output), **_binding(output), "pairs": output.pairs, "reused_control": output.reused_control}
    inputs = json.loads(json.dumps([raw.model_dump(mode="json"), export(out), export(out.variants["recovery"]),
                                    session.freeze({"one": source})["one"], export(out.variants["pairs"])]))
    rebound = _control(source, *inputs)
    assert rebound.control == out.variants["recovery"].views["screened"]
    assert rebound.pairs == out.variants["pairs"].views["screened"]


def test_pair_indices_and_direction_exclusion():
    note = NOTES[0]
    vote = {"decisions": [_support(1, note.lead)]}
    engine, trial, _ = _trial(note, [_primary(note), {"mentions": []}, _links(note.lead), vote,
                                      {"relationships": []}])
    engine.extract(trial.message, trial.reader, trial=trial)
    out = trial.output
    assert out.binding_trace is not None and out.binding_trace.rows is not None
    slots = out.binding_trace.slots
    screened = out.variants["recovery"].views["screened"]
    directions = uncovered_directions(trial.message, screened, slots)
    receipt = next(row for row in out.binding_trace.rows if row.review_index)
    assert (receipt.subject, receipt.object) not in directions
    assert (receipt.object, receipt.subject) in directions
    assert len(missing_pairs(trial.message, screened, slots)) <= 16
    assert not missing_pairs(trial.message, screened, (slots[0], slots[0]))
    with pytest.raises(ValueError, match="source"):
        missing_pairs(trial.message.model_copy(update={"source_id": "other"}), screened, slots)
