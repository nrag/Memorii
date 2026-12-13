"""Direct-class control and independent relationship guidance, using an offline SDK."""

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from belief_extractor_eval_fixture import MANIFESTS, NOW, SCOPE, message
from belief_extractor_eval_notes import NOTES, envelope
from belief_worlds.context_replay import DirectHistory
from belief_worlds.discovery_session import DiscoverySession
from belief_worlds.replay_context import ContextGrant, ReplayProfile
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion import context_dispatch, relationship_prompts
from memorii.core.semantic_ingestion.belief_entity_discovery import statement_selection
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_belief_aware_extractor import _main
from test_context_trial import _direct, _normalize, _primary, _support
from test_relationship_trial import _links


def _trial(note, responses, *, extra_syntax=False):
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, list(responses), opening=1, mode="guidance")
    return _start(note, source, engine, session, control, extra_syntax)


def _start(note, source, engine, session, control, extra_syntax):
    if extra_syntax:
        def analyze(text, language):
            control.events.append(("stanza", language))
            tokens, names = [], []
            for index, quote in enumerate((note.person, "E-28", note.lead_anchor, note.task), 1):
                start = text.index(quote)
                end = start + len(quote)
                tokens.append(SyntaxToken(index, 0 if index == 3 else 3, "root" if index == 3 else "dep",
                                          quote, "X", frozenset(), start, end))
                if index == 2:
                    names.append(NamedSpan(start, end, "ID"))
            return (SyntaxSentence(tuple(tokens), tuple(names)),)

        engine._analyzer = StanzaCandidateExtractor(analyze, fingerprints={note.language: MANIFESTS[note.language][1]})
    history = DirectHistory(SCOPE, lambda: NOW, ReplayProfile(
        context_authorize=ContextGrant.for_request, principal="test"), snapshot_ttl=timedelta(minutes=7))
    read = history.begin(source)
    return engine, session.begin_trial(source, read.reader, read), control


def _catalogue(note):
    return {"mentions": [{"quote": note.lead_anchor, "occurrence": 1, "label": None}]}


def _reviews(note):
    support = {"decisions": [_support(1, note.lead)]}
    retained = _links(note.lead)
    retained["relationships"][0].update(object=4, predicate="identified_by")
    refine = _normalize()
    refine["entities"].append({"index": 3, "label": None})
    refine["relationships"] = [
        {"index": 1, "label": None, "reverse": False},
        {"index": 2, "label": "coordinates", "reverse": False},
    ]
    return [_primary(note), _catalogue(note), _links(note.lead), support,
            retained, support, _links(note.lead), support, refine, support]


def _calls(control):
    return [json.loads(payload) for kind, payload in control.events if kind == "sdk"]


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note.language)
def test_one_analysis_nine_reviews_and_independent_projections(note):
    engine, trial, control = _trial(note, _reviews(note), extra_syntax=True)
    raw = engine.extract(trial.message, trial.reader, trial=trial)
    engine.check_trial_access(trial)
    out = trial.output
    retained, guided, refined = (out.variants[name] for name in ("retained", "guided", "refined"))
    attempts = [a for output in (out, retained, guided, refined) for a in output.attempts]
    assert len(attempts) == 9 and all(a.dispatched and a.outcome == "completed" for a in attempts)
    assert raw.provider_dispatch_bounds.lower == raw.provider_dispatch_bounds.upper == 1
    assert sum(kind == "stanza" for kind, _ in control.events) == 1
    calls = _calls(control)
    assert len(calls) == 10
    assert calls[0]["suggestions"] == calls[1]["suggestions"] == [{"quote": "E-28", "occurrence": 1}]
    assert calls[4]["mentions"][:-1] == calls[2]["mentions"] == calls[6]["mentions"]
    assert calls[4]["mentions"][-1] == {"index": 4, "quote": "E-28", "occurrence": 1, "label": None}
    assert retained.binding_trace is not None and out.binding_trace is not None
    assert len(retained.binding_trace.slots) == len(out.binding_trace.slots) + 1
    assert retained.views["screened"].entities[-1].span.quote == "E-28"
    assert set(guided.pairs) == {(1, 3), (2, 3)}
    assert calls[6]["pairs"] == [{"left": left, "right": right} for left, right in guided.pairs]
    assert guided.views["combined"].relationships[-1].predicate == "unseen_role"
    assert guided.binding_trace is not None and guided.binding_trace.slots == out.binding_trace.slots
    assert [row["predicate"] for row in calls[8]["relationships"]] == ["directs_work", "unseen_role"]
    assert [row["quote"] for row in calls[8]["entities"]] == [note.person, note.task, note.lead_anchor]
    assert [(row["index"], row["predicate"]) for row in calls[9]["relationships"]] == [(1, "coordinates")]
    assert all(set(calls[i]) == {"source_text", "relationships"} for i in (3, 5, 7, 9))
    assert refined.new_links == len(refined.decisions) == 1
    assert refined.decisions[0].member_id == out.views["screened"].relationships[-1].member_id
    assert refined.views["screened"].relationships[-1].predicate == "coordinates"
    assert out.views["screened"].relationships[-1].predicate == "unseen_role"
    assert len(raw.relationships) == 1 and raw.relationships[0].predicate == "directs_work"
    with pytest.raises(ValueError, match="reused"):
        engine.extract(trial.message, trial.reader, trial=trial)


@pytest.mark.parametrize("failed", ["links", "verify"])
def test_independent_discovery_survives_control_failure(failed):
    note = NOTES[0]
    responses = [_primary(note), _catalogue(note)]
    if failed == "verify":
        responses.append(_links(note.lead))
    responses.extend(["malformed", {"relationships": []}, {"relationships": []}])
    engine, trial, control = _trial(note, responses, extra_syntax=True)
    engine.extract(trial.message, trial.reader, trial=trial)
    assert "screened" not in trial.output.views and not control.responses
    for arm in ("retained", "guided"):
        output = trial.output.variants[arm]
        assert "screened" in output.views and not output.reused_control
        assert [a.outcome for a in output.attempts] == ["completed", "no_candidates"]
    refined = trial.output.variants["refined"]
    assert not refined.views and [a.outcome for a in refined.attempts] == ["dependency_unavailable"] * 2


@pytest.mark.parametrize("responses", [
    ["failed"] * 3, [envelope()], [_primary(NOTES[0]), "incomplete"],
    [_primary(NOTES[0]), {"mentions": []}, "malformed"],
    [_primary(NOTES[0]), {"mentions": []}, _links(NOTES[0].lead), "incomplete"],
])
def test_unavailable_dependencies_never_earn_reuse(responses):
    count = len(responses)
    engine, trial, control = _trial(NOTES[0], responses)
    engine.extract(trial.message, trial.reader, trial=trial)
    assert len(_calls(control)) == count
    assert set(trial.output.variants) == {"retained", "guided", "refined"}
    for variant in trial.output.variants.values():
        assert not variant.views and not variant.reused_control and not variant.decisions
        assert [a.outcome for a in variant.attempts] == ["dependency_unavailable"] * 2


def test_reuse_and_empty_refinement_are_free():
    note = NOTES[0]
    engine, trial, control = _trial(note, [
        _main(note), {"mentions": []}, _links(note.lead), {"decisions": [_support(1, note.lead)]},
    ])
    engine.extract(trial.message, trial.reader, trial=trial)
    assert len(_calls(control)) == 4
    for arm in ("retained", "guided"):
        output = trial.output.variants[arm]
        assert output.reused_control and output.binding_trace == trial.output.binding_trace
        assert output.decisions == trial.output.decisions
        assert output.views == {key: trial.output.views[key] for key in ("combined", "screened")}
        assert all(not a.dispatched and a.outcome == "reused_control" for a in output.attempts)
    refined = trial.output.variants["refined"]
    assert [a.outcome for a in refined.attempts] == ["no_candidates"] * 2
    assert refined.views["typed"] == refined.views["normalized"] == refined.views["screened"] == trial.output.views["screened"]


def test_missing_syntax_is_not_reuse_and_type_edits_need_no_verification():
    note = NOTES[0]
    refine = _normalize()
    refine["relationships"][0].update(label=None, reverse=False)
    engine, trial, control = _trial(note, [_primary(note), {"mentions": []}, {"relationships": []}, refine])
    control.empty_analyzer = True
    engine.extract(trial.message, trial.reader, trial=trial)
    guided = trial.output.variants["guided"]
    assert not guided.views and not guided.reused_control
    assert guided.attempts[0].outcome == "unavailable" and guided.attempts[0].reason == "syntax_unavailable"
    refined = trial.output.variants["refined"]
    assert [a.outcome for a in refined.attempts] == ["completed", "no_candidates"]
    assert refined.views["screened"].entities[0].proposed_type == "facilitator"
    assert refined.views["screened"].relationships == trial.output.views["screened"].relationships
    assert len(_calls(control)) == 4


def test_incomplete_edit_verification_keeps_cost_and_withholds_screened_projection():
    note = NOTES[0]
    refine = _normalize()
    refine["relationships"][0].update(reverse=False)
    engine, trial, control = _trial(note, [_primary(note), {"mentions": []}, {"relationships": []}, refine, "incomplete"])
    create = control.create

    def with_usage(**request):
        response = create(**request)
        response.usage = SimpleNamespace(input_tokens=123, output_tokens=34)
        return response

    control.create = with_usage
    engine.extract(trial.message, trial.reader, trial=trial)
    variant = trial.output.variants["refined"]
    assert set(variant.views) == {"typed", "normalized"} and not variant.decisions
    verify = variant.attempts[1]
    assert (verify.outcome, verify.input_tokens, verify.output_tokens) == ("incomplete", 123, 34)
    assert len(_calls(control)) == 5


@pytest.mark.parametrize("revoke_after", [1, 2, 5, 9, 11])
def test_denial_is_terminal_and_clears_all_dependent_outputs(revoke_after):
    note = NOTES[0]
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, _reviews(note), opening=1, mode="guidance")
    engine, trial, control = _start(note, source, engine, session, control, True)
    if revoke_after <= 10:
        control.revoke_after = revoke_after
        with pytest.raises(PermissionError):
            engine.extract(trial.message, trial.reader, trial=trial)
    else:
        engine.extract(trial.message, trial.reader, trial=trial)
        assert trial.output.resolved is not None
        control.authorized = False
        with pytest.raises(PermissionError):
            engine.check_trial_access(trial)
    sent = len(_calls(control))
    assert sent == min(10, revoke_after)
    outputs = (trial.output, *trial.output.variants.values())
    assert sum(a.dispatched for out in outputs for a in out.attempts) == sent - 1
    for output in outputs:
        assert output.revoked and not output.views and not output.decisions
        assert not output.sentences and not output.suggestions and not output.pairs and not trial.hints
        assert not output.rejections and not output.new_links and output.binding_trace is None
        assert output.resolved is None and all(a.reason is None for a in output.attempts)
    control.authorized, control.revoke_after = True, None
    receipt = session.freeze({"one": source})["one"]
    assert not receipt["complete"] and receipt["origin"] is None
    assert len(receipt["attempts"]) == 1 and receipt["attempts"][0]["dispatched"]
    assert all(not stage["rows"] and stage["reason"] is None for stage in receipt["stages"].values())
    assert not receipt["suggestion_count"]
    with pytest.raises(PermissionError):
        engine.check_trial_access(trial)


@pytest.mark.parametrize("restored", [False, True])
def test_processing_denial_keeps_source_free_primary_accounting(restored):
    note = NOTES[0]
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, _reviews(note), opening=1, mode="guidance")
    engine, trial, control = _start(note, source, engine, session, control, True)
    create = control.create

    def expire(**request):
        reply = create(**request)
        control.authorized = False
        return reply

    control.create = expire
    with pytest.raises(PermissionError):
        engine.extract(source, trial.reader, trial=trial)
    assert trial.output.revoked and not trial.output.views and not trial.output.trace
    attempt, = trial.output.primary_attempts
    assert attempt.dispatched and attempt.ordinal == 1 and len(_calls(control)) == 1
    if not restored:
        with pytest.raises(PermissionError):
            session.freeze({"one": source})
    else:
        control.authorized = True
        receipt = session.freeze({"one": source})["one"]
        assert not receipt["complete"] and not receipt["stages"]
        assert receipt["origin"] is None and receipt["suggestion_count"] == 0
        assert len(receipt["attempts"]) == 1 and receipt["attempts"][0]["dispatched"]
        assert receipt["attempts"][0]["input_tokens"] is None


def test_guidance_pins_registration_and_pair_limit_before_access(monkeypatch):
    note = NOTES[0]
    with pytest.raises(ValueError, match="prior grant"):
        DiscoverySession("guidance", {"one": message(note)})
    engine, trial, control = _trial(note, [])
    original = context_dispatch.relationship_contract
    selection = statement_selection("base", "guidance", "primary", "examples")
    baseline = statement_selection("base", "catalogue", "primary", "examples")
    monkeypatch.setattr(relationship_prompts, "PAIR_LIMIT", 15)
    assert selection != statement_selection("base", "guidance", "primary", "examples")
    assert baseline == statement_selection("base", "catalogue", "primary", "examples")

    def changed(stage):
        contract = original(stage)
        return contract.model_copy(update={"registration_digest": "changed"}) if stage == "refine" else contract

    monkeypatch.setattr(context_dispatch, "relationship_contract", changed)
    with pytest.raises(PermissionError):
        engine.extract(trial.message, trial.reader, trial=trial)
    assert not control.events
