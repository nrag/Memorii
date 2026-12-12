"""Exercise opt-in profiles through the direct class with a controlled provider."""

import json
import sys
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import MANIFESTS, ControlledTransport
from belief_extractor_eval_notes import NOTES, entity, envelope, relation
from belief_worlds import producer
from belief_worlds.statement_comparison import compare_statements
from memorii.core.semantic_ingestion import stanza_only_luna_transport as transport
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_contract,
    luna_graph_examples,
)
from test_source_discovery import _direct


@pytest.mark.parametrize("mode", ["suggested", "events"])
@pytest.mark.parametrize(
    "language,phrase", [("en", "could archive"), ("es", "podría archivar")]
)
def test_open_mentions_and_unverified_relationships(mode, language, phrase):
    note = next(n for n in NOTES if n.language == language)
    text = f"{note.person} {phrase} 🐝"
    response = envelope(
        [entity(1001, note.person, "speaker"), entity(1, phrase, "open_occurrence")],
        [relation("new_relation", 1, 1001, text, phrase, commitment="reported")],
    )
    result, trace, calls, _ = _direct(note, text, [response], mode=mode)
    assert [name for name, _ in calls] == ["stanza", "permit", "sdk"]
    assert json.loads(calls[-1][1]) == {
        "source_text": text,
        "suggestions": [{"id": 1001, "quote": note.person, "occurrence": 1}],
    }
    assert (
        trace["native_calls"]
        == trace["native_hint_calls"]
        == trace["suggestion_count"]
        == 1
    )
    assert (
        not result.source_diagnostics.fallback_attempted and trace["origin"] == "luna"
    )
    assert [e.span.quote for e in result.entities] == [note.person, phrase]
    (edge,) = result.relationships
    assert (edge.predicate, edge.modality, edge.qualification) == (
        "new_relation",
        "reported",
        "unverified",
    )
    assert all(row["origin"] == "luna" for row in trace["stages"]["received"]["rows"])


@pytest.mark.parametrize("mode", ["suggested", "events"])
def test_ignored_or_altered_suggestions_do_not_become_answers(mode):
    note = NOTES[0]
    text = note.person + " visits 阿里"
    for output in (
        envelope(),
        envelope([entity(1001, "阿里", "name")]),
        envelope([entity(1002, note.person, "name")]),
        "incomplete",
        "malformed",
    ):
        result, trace, calls, _ = _direct(note, text, [output], mode=mode)
        assert not result.entities and not result.relationships
        assert not result.source_diagnostics.fallback_attempted
        assert [event for event, _ in calls] == ["stanza", "permit", "sdk"]
        if output == "incomplete":
            assert trace["attempts"][0]["incomplete_reason"] == "other"
        if isinstance(output, dict) and output["entities"]:
            assert trace["attempts"][0]["outcome"] == "rejected"


def test_recovery_reuses_the_native_analysis_and_keeps_attempts():
    note = NOTES[0]
    result, trace, calls, _ = _direct(
        note, note.lead, ["failed", "cancelled", "failed"], mode="suggested"
    )
    assert [event for event, _ in calls] == [
        "stanza",
        "permit",
        "sdk",
        "permit",
        "sdk",
        "permit",
        "sdk",
    ]
    assert trace["native_calls"] == trace["native_hint_calls"] == 1
    assert trace["origin"] == "stanza" and len(trace["attempts"]) == 3
    assert trace["stages"]["received"]["rows"][0]["origin"] == "stanza"
    assert trace["stages"]["selected"]["status"] == "observed"
    assert (
        result.source_diagnostics.fallback_attempted
        and result.provider_dispatch_bounds.lower == 3
    )


def test_local_failure_and_revocation_never_start_unassisted_calls(monkeypatch):
    note = NOTES[0]
    for kwargs in ({"deny": True}, {"revoke_after": 0}, {"revoke_after": 1}):
        result, _, calls, _ = _direct(
            note, note.lead, ["failed"], mode="events", **kwargs
        )
        assert sum(event == "sdk" for event, _ in calls) == kwargs.get(
            "revoke_after", 0
        )
        assert not result.source_diagnostics.fallback_attempted
        if kwargs.get("deny"):
            assert calls == []

    def unavailable(*_):
        raise OSError("missing local files")

    monkeypatch.setattr(ControlledTransport, "analyze", unavailable)
    result, trace, calls, _ = _direct(note, note.lead, [], mode="events")
    assert not calls and not result.provider_dispatch_bounds.upper
    assert (
        trace["native_hint_calls"] == 1
        and not result.source_diagnostics.fallback_attempted
    )


def test_changed_example_digest_blocks_dispatch(monkeypatch):
    monkeypatch.setattr(transport, "luna_graph_examples", lambda: ())
    result, _, calls, _ = _direct(NOTES[0], NOTES[0].lead, [], mode="expanded")
    assert not calls and not result.provider_dispatch_bounds.upper


@pytest.mark.parametrize("mode", ["expanded", "suggested", "events"])
def test_profile_validation_precedes_credentials(mode, monkeypatch):
    monkeypatch.setattr(runner, "_live_key", lambda: pytest.fail("credential access"))
    args = ["--world", "vineyard", "--extract-only", "--discovery", mode]
    with pytest.raises(SystemExit):
        runner.main(args + ["--backend", "fallback"])
    with pytest.raises(SystemExit):
        runner.main(args + ["--backend", "live", "--discovery", "observe"])


def test_four_receipts_through_actual_cli_and_direct_class(tmp_path, monkeypatch):
    config = tmp_path / "packs.json"
    config.write_text("[]")
    analyzer = StanzaCandidateExtractor(
        lambda *_: (), fingerprints={"en": MANIFESTS["en"][1]}
    )
    monkeypatch.setattr(
        producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]})
    )
    monkeypatch.setattr(runner, "_live_key", lambda: "controlled-key")
    original = runner.read_vineyard_extraction_labels
    control = []
    reports = []
    calls = []
    schema = luna_graph_contract().output_schema
    examples = list(luna_graph_examples())

    def sdk(**options):
        assert options["max_retries"] == 0 and options["timeout"] == (
            10 if mode == "observe" else 30
        )

        def create(**request):
            assert (
                request["text"]["format"]["schema"] == schema
                and request["store"] is False
            )
            assert request["max_output_tokens"] == (1000 if mode == "observe" else 3072)
            assert request["input"][1:-1] == examples
            text = request["input"][-1]["content"][0]["text"]
            if mode in ("suggested", "events"):
                assert json.loads(text)["suggestions"] == []
                text = json.loads(text)["source_text"]
            if mode == "observe":
                control.append(request["input"])
            elif mode == "expanded":
                assert request["input"] == control[len(calls)]
            calls.append(text)
            output = envelope([entity(1, text[0], "referent")])
            return SimpleNamespace(
                model=request["model"],
                output=[],
                status="completed",
                usage=SimpleNamespace(input_tokens=11, output_tokens=4),
                output_text=json.dumps(output),
            )

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    def after_outputs(*args, **kwargs):
        assert len(calls) == 27
        return original(*args, **kwargs)

    monkeypatch.setitem(
        sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError)
    )
    monkeypatch.setattr(runner, "read_vineyard_extraction_labels", after_outputs)
    for mode in ("observe", "expanded", "suggested", "events"):
        calls.clear()
        out = tmp_path / f"{mode}.json"
        rc = runner.main(
            [
                "--world",
                "vineyard",
                "--extract-only",
                "--discovery",
                mode,
                "--backend",
                "live",
                "--config",
                str(config),
                "--assets",
                str(tmp_path),
                "--output",
                str(out),
            ]
        )
        assert rc in (0, 1) and len(calls) == 27
        reports.append(json.loads(out.read_text()))
    result = compare_statements(*reports)
    assert not result["reasons"]
    assert len(result["comparisons"]) == 3
    for pair in result["comparisons"].values():
        assert len(pair["completed_luna"]) == 27
    assert result["decision"] == "keep_control"


@pytest.mark.parametrize(
    "reason,tag",
    [
        ("max_output_tokens", "max_output_tokens"),
        ("content_filter", "content_filter"),
        ("unknown detail", "other"),
    ],
)
def test_incomplete_attempt_is_classified_without_retry(monkeypatch, reason, tag):
    def create(self, **request):
        self.events.append(("sdk", request["input"][-1]["content"][0]["text"]))
        return SimpleNamespace(
            status="incomplete", incomplete_details=SimpleNamespace(reason=reason)
        )

    monkeypatch.setattr(ControlledTransport, "create", create)
    result, trace, _, _ = _direct(NOTES[0], NOTES[0].lead, [], mode="suggested")
    (attempt,) = trace["attempts"]
    assert attempt["incomplete_reason"] == tag
    assert (
        attempt["outcome"] == "indeterminate"
        and not result.source_diagnostics.fallback_attempted
    )
    assert result.provider_dispatch_bounds.upper == 1


def test_mismatched_analyzer_cannot_supply_the_catalogue(monkeypatch):
    from dataclasses import replace

    analyze = StanzaCandidateExtractor.extract

    def mismatched(self, **kwargs):
        return replace(analyze(self, **kwargs), analyzer_fingerprint="0" * 64)

    monkeypatch.setattr(StanzaCandidateExtractor, "extract", mismatched)
    result, _, events, _ = _direct(NOTES[0], NOTES[0].lead, [], mode="suggested")
    assert [event for event, _ in events] == ["stanza"]
    assert result.source_diagnostics.reason == "local_analysis_unavailable"
    assert result.provider_dispatch_bounds.upper == 0
