"""Direct controlled transport and scoring checks for contextual extraction."""

import json
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import (
    MANIFESTS,
    NOW,
    SCOPE,
    SELECTION,
    ControlledTransport,
    GraphFixture,
    message,
    rule_pack,
)
from belief_extractor_eval_notes import NOTES, entity, envelope
from belief_worlds import producer
from belief_worlds.context_comparison import PROFILES, _pair, compare_context
from belief_worlds.context_controls import run_controls
from belief_worlds.context_replay import DirectHistory
from belief_worlds.discovery_session import DiscoverySession
from belief_worlds.meaning_trial import _measure
from belief_worlds.replay_context import ContextGrant, ReplayProfile
from memorii.core.semantic_ingestion.belief_entity_extractor import (
    BeliefAwareEntityExtractor,
)
from memorii.core.semantic_ingestion.context_dispatch import ReviewClient
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_belief_aware_extractor import _main
from test_belief_world_replay import _delivery, _policy


def _direct(note, sources, responses, *, opening=None, mode=None):
    control = ControlledTransport(responses, named_span=note.person)
    session = DiscoverySession(mode or ("phrases" if opening is None else "incremental"),
                               sources, opening_count=opening)
    profile = session.bind(SELECTION, "controlled", control.processing_permitted)
    engine = BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(control.analyze, fingerprints={k: v[1] for k, v in MANIFESTS.items()}),
        manifests=MANIFESTS, selection_digest=profile.selection, model=profile.model,
        credential_resolver=lambda: "controlled-key", sdk_factory=control.sdk,
        processing_is_authorized=control.processing_permitted, current_egress_permit=control.permit,
        qualification=rule_pack(note.language), policy=_policy(), clock=lambda: NOW, discovery=profile,
    )
    return engine, session, control


def _primary(note):
    raw = _main(note)
    raw["relationships"][0]["predicate"] = "directs_work"
    return raw


def _normalize():
    return {"entities": [{"index": 1, "label": "facilitator"}, {"index": 2, "label": None}],
            "relationships": [{"index": 1, "label": "entrusted_to", "reverse": True}]}


def _support(index, evidence):
    return {"index": index, "verdict": "supported", "evidence": evidence, "grounding": True,
            "direction": True, "meaning": True, "force": True, "attribution": True,
            "identity": True, "temporal": True, "conflict": False}


@pytest.mark.parametrize("note", NOTES, ids=lambda item: item.language)
def test_direct_review_reuses_literal_evidence_and_stays_detached(note):
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, [
        _primary(note), _normalize(), {"decisions": [_support(1, note.lead)]},
    ])
    graph = GraphFixture()
    trial = session.begin_trial(source, graph)
    result = engine.extract(source, graph, trial=trial)
    raw, typed, supported = result.relationships[0], trial.output.views["typed"], trial.output.views["supported"]
    assert result.entities[0].proposed_type != typed.entities[0].proposed_type == "facilitator"
    assert raw == typed.relationships[0] and raw.predicate == "directs_work"
    inverse, = supported.relationships
    assert inverse.subject == raw.object and inverse.object == raw.subject and inverse.evidence == raw.evidence
    assert inverse.predicate == "entrusted_to" and inverse.qualification == "unverified"
    assert result.provider_dispatch_bounds.lower == 1
    assert [a.dispatched for a in trial.output.attempts] == [True, True]
    calls = [json.loads(text) for kind, text in control.events if kind == "sdk"]
    assert calls[0]["suggestions"] == [{"quote": note.person, "occurrence": 1}]
    assert calls[0]["context"] == calls[1]["context"] == []
    assert set(calls[2]) == {"source_text", "relationships"}
    assert calls[2]["relationships"][0]["predicate"] == inverse.predicate
    with pytest.raises(ValueError, match="reused"):
        engine.extract(source, graph, trial=trial)
    assert session.freeze({"one": source})["one"]["native_calls"] == 1


@pytest.mark.parametrize("responses,states", [
    (["incomplete"], ["incomplete", "dependency_unavailable"]),
    ([{"entities": [], "relationships": []}], ["malformed", "dependency_unavailable"]),
    ([_normalize(), {"decisions": [_support(1, "invented")]}], ["completed", "malformed"]),
    ([_normalize(), "failed"], ["completed", "unavailable"]),
])
def test_invalid_review_never_retries_or_credits_missing_output(responses, states):
    note = NOTES[0]
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, [_primary(note), *responses])
    graph = GraphFixture()
    trial = session.begin_trial(source, graph)
    result = engine.extract(source, graph, trial=trial)
    assert result.relationships[0].predicate == "directs_work"
    assert "supported" not in trial.output.views
    assert [a.outcome for a in trial.output.attempts] == states
    assert sum(k == "sdk" for k, _ in control.events) == 1 + len(responses)


def test_denied_source_wrong_reader_and_expired_review_fail_closed():
    note = NOTES[0]
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, [_primary(note), _normalize()])
    graph = GraphFixture()
    trial = session.begin_trial(source, graph)
    with pytest.raises(ValueError):
        engine.extract(source, GraphFixture(), trial=trial)
    with pytest.raises(PermissionError):
        engine.extract(source, graph, trial=replace(trial))
    assert engine.extract_source(source).outcome == "unavailable"
    assert not control.events
    control.revoke_after = 2
    with pytest.raises(PermissionError):
        engine.extract(source, graph, trial=trial)
    assert not trial.output.views and trial.output.resolved is None
    assert sum(k == "sdk" for k, _ in control.events) == 2


def test_prior_egress_cannot_be_derived_from_a_current_source_grant():
    note = NOTES[0]
    first, second = _delivery(note, "first", 0), _delivery(note, "second", 1)
    engine, session, control = _direct(note, {"one": first, "two": second}, [envelope()], opening=1)
    history = DirectHistory(SCOPE, lambda: NOW, ReplayProfile(
        context_authorize=ContextGrant.for_request, principal="test"))
    read = history.begin(first)
    trial = session.begin_trial(first, read.reader, read)
    result = engine.extract(first, read.reader, trial=trial)
    history.advance(read, trial.output.resolved, result, producer.ExtractorSession(
        engine, rule_pack(note.language), _policy(), lambda: NOW))
    read = history.begin(second)
    with pytest.raises(PermissionError):
        session.begin_trial(second, read.reader, replace(read, sources=()))
    with pytest.raises(PermissionError):
        session.begin_trial(second, read.reader, replace(read))
    grant = engine._egress
    engine._egress = lambda item, model: grant(item, model) if item == second else None
    with pytest.raises(PermissionError):
        engine.extract(second, read.reader, trial=session.begin_trial(second, read.reader, read))
    assert sum(k == "sdk" for k, _ in control.events) == 1 and history.graph.cursor == 1


@pytest.mark.parametrize("recovery", [False, True])
def test_diagnostic_rejection_or_three_confirmed_failures(recovery):
    note = NOTES[0]
    source = message(note)
    responses = ["failed"] * 3 if recovery else [envelope([entity(1, note.person, "x"), entity(1, note.task, "y")])]
    engine, session, control = _direct(note, {"one": source}, responses)
    graph = GraphFixture()
    trial = session.begin_trial(source, graph)
    result = engine.extract(source, graph, trial=trial)
    trace = session.freeze({"one": source})["one"]
    assert trace["native_calls"] == 1 and not trial.output.views
    assert result.source_diagnostics.fallback_attempted == recovery
    assert sum(k == "sdk" for k, _ in control.events) == (3 if recovery else 1)
    if not recovery:
        assert trace["attempts"][0]["rejection_reason"] == "duplicate_entity_id"


def test_distinct_extra_relationship_costs_precision_at_fixed_recall():
    note = NOTES[0]
    source = message(note)
    engine, session, _ = _direct(note, {"one": source}, [_primary(note), "incomplete"])
    graph = GraphFixture()
    result = engine.extract(source, graph, trial=session.begin_trial(source, graph))
    edge = result.relationships[0]

    def span(item):
        return {"text": item.quote, "start": item.start, "end": item.end}

    entities = [{"id": i, "mention": span(e.span), "type": e.proposed_type} for i, e in enumerate(result.entities)]
    labels = {"messages": [{"id": "one", "text_sha256": source.digest, "expected": {
        "entities": entities, "relationships": [
            {"subject_id": 0, "object_id": 1, "predicate": edge.predicate, "evidence": span(edge.span)}]}}]}
    extra = edge.model_copy(update={"predicate": "other"})
    extended = result.model_copy(update={"relationships": (edge, extra)})
    scores = [_measure(labels, {"one": source}, {"one": x}) for x in (result, extended)]
    assert [s["directed_recall"] for s in scores] == [1, 1]
    assert [s["directed_precision"] for s in scores] == [1, 0.5]

def test_cli_requires_prior_schema_opt_in_before_credentials(monkeypatch):
    monkeypatch.setattr(runner, "_live_key", lambda: pytest.fail("no credentials"))
    args = ["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery"]
    with pytest.raises(SystemExit):
        runner.main(args + ["incremental"])
    with pytest.raises(SystemExit):
        runner.main(args + ["phrases", "--allow-prior-schema"])


def test_context_receipts_controls_and_incomplete_intersections(monkeypatch, tmp_path):
    config = tmp_path / "packs.json"
    config.write_text("[]")
    analyzer = StanzaCandidateExtractor(lambda *_: (), fingerprints={"en": MANIFESTS["en"][1]})
    monkeypatch.setattr(producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]}))
    monkeypatch.setattr(runner, "_live_key", lambda: "controlled-key")
    calls = []
    reports = []

    def sdk(**options):
        assert options["max_retries"] == 0

        def create(**request):
            assert request["store"] is False
            text = request["input"][-1]["content"][0]["text"]
            calls.append(request["model"])
            if len(request["input"]) > 2:
                if text.startswith("{"):
                    observation = json.loads(text)
                    assert observation["suggestions"] == []
                    text = observation["source_text"]
                output = envelope([entity(1002, text.split()[0], "referent")])
            else:
                data = json.loads(text)
                if "entities" in data:
                    if len(calls) == 56:
                        return SimpleNamespace(status="incomplete")
                    output = {"entities": [{"index": row["index"], "label": None} for row in data["entities"]],
                              "relationships": []}
                else:
                    output = {"decisions": [_support(row["index"], row["evidence"]) for row in data["relationships"]]}
            return SimpleNamespace(model=request["model"], output=[], status="completed",
                                   usage=SimpleNamespace(input_tokens=11, output_tokens=4), output_text=json.dumps(output))

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError))
    for mode in PROFILES:
        path = tmp_path / f"{mode}.json"
        rc = runner.main(["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery", mode,
                          "--config", str(config), "--assets", str(tmp_path), "--output", str(path)]
                         + (["--allow-prior-schema"] if mode == "incremental" else []))
        assert rc in (0, 1)
        reports.append(json.loads(path.read_bytes()))
    controls = run_controls(ReviewClient(calls[0], lambda: "controlled-key", lambda: True, sdk))
    result = compare_context(tuple(reports), controls)
    assert result["all_calls"]["dispatches"] == len(calls)
    assert not result["controls_passed"] and controls["false_support"] == 2
    assert result["status"] == "inconclusive" and result["decision"] == "keep_control"
    assert len(result["projections"]["phrases_raw_to_typed"]["completed_luna"]) == 26
    assert reports[2]["context"]["projections"]["typed"]["precision"]["entities"]["expected"] == (
        reports[2]["reviewed_score"]["entities"]["expected"])
    assert result["all_calls"]["input_tokens"] is None
    context = reports[-1]["context"]
    cases = list(context["cases"].values())
    assert [row["prior_messages"] for row in cases] == [*range(25), 25, 25]
    assert cases[-2]["graph"]["before"] == cases[-1]["graph"]["before"]
    assert context["replay"]["usage"]["executed_source_stages"] == 27
    overlay = context["provisional"]
    assert overlay["opening"]["deliveries"] == 25
    assert overlay["question"]["deliveries"] == overlay["signed_release"]["deliveries"] == 26
    assert overlay["question"]["evidence_ids"][:-1] == overlay["opening"]["evidence_ids"]
    assert overlay["signed_release"]["evidence_ids"][-1] not in overlay["question"]["evidence_ids"]
    assert "provisional" not in reports[2]["context"]
    assert all(case["provisional"]["source_view"] == "raw" for case in cases)
    traceability = result["arms"]["incremental"]["provisional"]
    assert traceability["all_components_indexed"] <= traceability["withheld"]
    assert all(row["indexed"] == (bool(row["components"]) and not row["missing"]) for row in traceability["rows"])
    with pytest.raises(ValueError):
        compare_context(tuple(reports[::-1]), controls)
    with pytest.raises(ValueError):
        compare_context(tuple(reports), {**controls, "registration": "other"})

def test_partial_precision_uses_only_the_shared_completed_cases():
    rows = {"shared": {"entities": [], "relationships": []}, "missing": {"entities": [], "relationships": []}}
    strict = {"cases": rows}
    good = {"typed_matches": 1, "typed_predictions": 1, "directed_matches": 1, "directed_predictions": 1}
    extra = {**good, "directed_matches": 0}
    shared = {"strict": strict, "available": ["shared"], "per_message_precision": {"shared": extra, "missing": {}}}
    full = {"strict": strict, "available": ["shared", "missing"],
            "per_message_precision": {"shared": extra, "missing": good}}
    paired = _pair(full, shared)
    assert paired["status"] == "inconclusive"
    assert paired["unavailable"] == {"left": [], "right": ["missing"]}
    assert paired["paired_metrics"]["left"]["directed_precision"] == 0.0
    assert paired["paired_metrics"]["left"] == paired["paired_metrics"]["right"]
    assert "regressed_directed_precision" not in paired["screen_failures"]
