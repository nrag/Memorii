"""Direct-class experiment boundaries and paired measurement."""

import json
import sys
from datetime import timedelta
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import MANIFESTS, NOW, SCOPE, message
from belief_extractor_eval_notes import NOTES, entity, envelope
from belief_worlds import producer
from belief_worlds.context_controls import run_controls
from belief_worlds.context_replay import DirectHistory
from belief_worlds.relationship_comparison import compare_relationships
from belief_worlds.replay_context import ContextGrant, ReplayProfile
from memorii.core.semantic_ingestion.context_dispatch import ReviewClient
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_context_trial import _direct, _primary, _support


def _trial(note, responses):
    source = message(note)
    engine, session, control = _direct(note, {"one": source}, responses, opening=1, mode="catalogue")
    history = DirectHistory(SCOPE, lambda: NOW, ReplayProfile(
        context_authorize=ContextGrant.for_request, principal="test"), snapshot_ttl=timedelta(minutes=4))
    read = history.begin(source)
    assert read.snapshot.expires_at == NOW + timedelta(minutes=4)
    return source, engine, session.begin_trial(source, read.reader, read), control


def _links(text):
    return {"relationships": [{"subject": 1, "object": 2, "predicate": "unseen_role", "evidence": text,
                               "occurrence": 1, "polarity": "positive", "modality": "asserted", "attribution": None}]}


@pytest.mark.parametrize("note", NOTES, ids=lambda x: x.language)
def test_new_links_only_reach_the_diagnostic_view(note):
    source, engine, trial, control = _trial(note, [
        _primary(note), {"mentions": [{"quote": note.lead_anchor, "occurrence": 1, "label": "job_function"}]},
        _links(note.lead), {"decisions": [_support(1, note.lead)]},
    ])
    raw = engine.extract(source, trial.reader, trial=trial)
    out = trial.output
    assert [a.outcome for a in out.attempts] == ["completed"] * 3
    assert raw.provider_dispatch_bounds.lower == 1
    assert len(out.views["expanded"].entities) == len(raw.entities) + 1
    assert out.views["combined"].relationships[:-1] == raw.relationships
    assert out.views["screened"].relationships == out.views["combined"].relationships
    assert out.new_links == len(out.decisions) == 1
    assert out.views["screened"].relationships[-1].qualification == "unverified"
    calls = [json.loads(payload) for kind, payload in control.events if kind == "sdk"]
    assert calls[0]["suggestions"] == calls[1]["suggestions"] == [{"quote": note.person, "occurrence": 1}]
    assert len(calls[2]["mentions"]) == 3
    assert [row["predicate"] for row in calls[3]["relationships"]] == ["unseen_role"]
    assert sum(kind == "stanza" for kind, _ in control.events) == 1


@pytest.mark.parametrize("responses,expected", [
    (["failed"] * 3, ["non_luna", "dependency_unavailable", "dependency_unavailable"]),
    ([_primary(NOTES[0]), "incomplete"], ["incomplete", "dependency_unavailable", "dependency_unavailable"]),
    ([_primary(NOTES[0]), {"mentions": []}, "malformed"], ["completed", "malformed", "dependency_unavailable"]),
    ([_primary(NOTES[0]), {"mentions": []}, _links(NOTES[0].lead), {"decisions": []}],
     ["completed", "completed", "malformed"]),
    ([_primary(NOTES[0]), {"mentions": []}, {"relationships": []}], ["completed", "completed", "no_candidates"]),
])
def test_partial_review_has_no_retries_or_invented_success(responses, expected):
    count = len(responses)
    source, engine, trial, control = _trial(NOTES[0], responses)
    engine.extract(source, trial.reader, trial=trial)
    assert [attempt.outcome for attempt in trial.output.attempts] == expected
    assert sum(kind == "sdk" for kind, _ in control.events) == count
    assert ("screened" in trial.output.views) == (expected[-1] == "no_candidates")


def test_egress_revocation_stops_before_verification():
    note = NOTES[0]
    source, engine, trial, control = _trial(note, [_primary(note), {"mentions": []}, _links(note.lead)])
    control.revoke_after = 3
    with pytest.raises(PermissionError):
        engine.extract(source, trial.reader, trial=trial)
    assert not trial.output.views and not trial.output.decisions
    assert trial.output.binding_trace is None and not trial.output.rejections
    assert [a.dispatched for a in trial.output.attempts] == [True, True, False]


def test_rejected_link_receipt_survives_successful_sibling():
    note = NOTES[0]
    links = _links(note.lead)
    valid = links["relationships"][0]
    links["relationships"].insert(0, {**valid, "evidence": "not a source quote"})
    source, engine, trial, _ = _trial(note, [
        _primary(note), {"mentions": []}, links, {"decisions": [_support(1, note.lead)]},
    ])
    raw = engine.extract(source, trial.reader, trial=trial)
    output = trial.output
    assert output.new_links == 1 and len(output.decisions) == 1
    rejected, accepted = output.binding_trace.rows
    assert rejected.reasons == ("nonliteral_evidence",)
    assert rejected.review_index is None
    assert accepted.ordinal == 2 and accepted.review_index == 1
    assert output.views["screened"].relationships[:-1] == raw.relationships


def test_malformed_link_schema_stops_before_verification_and_redacts_input():
    note = NOTES[0]
    links = _links(note.lead)
    links["relationships"][0]["occurrence"] = "hidden provider text"
    source, engine, trial, _ = _trial(note, [_primary(note), {"mentions": []}, links])
    engine.extract(source, trial.reader, trial=trial)
    assert trial.output.attempts[1].reason == "invalid_link_schema/1/occurrence"
    assert trial.output.binding_trace.rows is None
    assert "combined" not in trial.output.views
    assert not trial.output.attempts[2].dispatched


def test_cli_rejects_missing_prior_grant(monkeypatch):
    monkeypatch.setattr(runner, "_live_key", lambda: pytest.fail("unexpected credential read"))
    with pytest.raises(SystemExit):
        runner.main(["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery", "catalogue"])

def test_operator_command_pairs_identical_primaries_and_counts_every_dispatch(monkeypatch, tmp_path):
    config = tmp_path / "packs.json"
    config.write_text("[]")
    analyzer = StanzaCandidateExtractor(lambda *_: (), fingerprints={"en": MANIFESTS["en"][1]})
    monkeypatch.setattr(producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]}))
    monkeypatch.setattr(runner, "_live_key", lambda: "controlled-key")
    calls = []

    def sdk(**options):
        assert options["max_retries"] == 0

        def create(**request):
            assert request["store"] is False and request["max_output_tokens"] == 3072
            observation = json.loads(request["input"][-1]["content"][0]["text"])
            text = observation["source_text"]
            calls.append(request["model"])
            if len(request["input"]) > 2:
                output = envelope([entity(1, text.split()[0], "referent")])
            elif "suggestions" in observation:
                if len(calls) == 2:
                    return SimpleNamespace(status="incomplete")
                output = {"mentions": [{"quote": word, "occurrence": 1, "label": None}
                                       for word in text.split()[:4]]}
            elif "mentions" in observation:
                output = _links(text)
            else:
                output = {"decisions": [_support(r["index"], r["evidence"]) for r in observation["relationships"]]}
            return SimpleNamespace(model=request["model"], output=[], status="completed",
                                   usage=SimpleNamespace(input_tokens=11, output_tokens=4), output_text=json.dumps(output))

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError))
    path = tmp_path / "catalogue.json"
    rc = runner.main(["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery", "catalogue",
                      "--config", str(config), "--assets", str(tmp_path), "--output", str(path), "--allow-prior-schema"])
    report = json.loads(path.read_bytes())
    assert rc in (0, 1)
    controls = run_controls(ReviewClient(calls[0], lambda: "controlled-key", lambda: True, sdk))
    result = compare_relationships(report, controls)
    assert result["all_calls"]["dispatches"] == len(calls)
    assert result["all_calls"]["input_tokens"] is None
    assert not result["controls_passed"] and controls["false_support"] == 2
    assert result["status"] == "inconclusive" and result["decision"] == "keep_control"
    assert len(result["projections"]["raw_to_screened"]["completed_luna"]) == 26
    assert result["arms"]["catalogue"]["added_links"] == 26
    binding = result["arms"]["catalogue"]["binding"]
    assert binding["proposed"] == binding["bound"] == 26
    assert binding["rejected"] == 0 and len(binding["cases"]) == 27
    context = report["context"]
    assert context["replay"]["usage"]["executed_source_stages"] == 27
    overlay = context["provisional"]
    assert overlay["opening"]["deliveries"] == 25
    assert overlay["question"]["deliveries"] == overlay["signed_release"]["deliveries"] == 26
    assert overlay["question"]["evidence_ids"][:-1] == overlay["opening"]["evidence_ids"]
    assert overlay["signed_release"]["evidence_ids"][-1] not in overlay["question"]["evidence_ids"]
    with pytest.raises(ValueError, match="verifier"):
        compare_relationships(report, {**controls, "registration": "wrong"})
    receipt = next(t["rows"][0] for t in binding["cases"].values() if t and t["rows"])
    receipt["ordinal"] += 1
    with pytest.raises(ValueError, match="binding receipts"):
        compare_relationships(report, controls)
    receipt["ordinal"] -= 1
    context["cost"]["links"]["dispatches"] += 1
    with pytest.raises(ValueError, match="secondary"):
        compare_relationships(report, controls)
