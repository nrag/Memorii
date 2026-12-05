"""Exercise both stage-isolation commands through the real source binder and a fake SDK."""

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import luna_direct_class_evals
import pytest
from luna_direct_class_evals import main
from luna_stage_isolation import _MentionReport
from stanza_runtime_class_evals import load_corpus

_HERE = Path(__file__).parent
_CORPUS = _HERE / "workflow-comparison-v1" / "labels.jsonl"
_ENTITIES = [
    {"id": 1, "type": "project", "quote": "Kestrel", "occurrence": 1},
    {"id": 2, "type": "dataset", "quote": "Kestrel", "occurrence": 2},
]
_ASSERTIONS = {"relationships": [], "action_states": [], "corrections": [], "retractions": []}


def _factory(respond):
    def create(*, api_key, timeout, max_retries):
        assert (api_key, timeout, max_retries) == ("test-key", 10.0, 0)
        return SimpleNamespace(responses=SimpleNamespace(create=respond))

    return create


def _completed(output):
    return SimpleNamespace(status="completed", model="controlled", output=[], output_text=json.dumps(output))


def _args(workflow, output, *extra, corpus=_CORPUS, limit="2", model="controlled"):
    return ["--workflow", workflow, "--output", str(output), "--corpus", str(corpus),
            "--limit", limit, "--model", model, *extra]


def _request(request, stage):
    assert request["model"] == "controlled"
    assert request["store"] is request["background"] is False
    schema = request["text"]["format"]
    assert schema["name"] == f"memorii_luna_{stage}" and schema["strict"]
    system, *examples, user = request["input"]
    match = [variant for variant, directory in (("reference", "luna_workflow_prompts"),
                                               ("candidate", "luna_isolation_prompts"))
             if system["content"] == (_HERE / directory / f"{stage}.txt").read_text(encoding="utf-8")]
    assert len(match) == 1
    assert examples and [item["role"] for item in examples] == ["user", "assistant"] * (len(examples) // 2)
    return match[0], user["content"][0]["text"]


def _call(workflow, output, respond, *extra, **options):
    main(_args(workflow, output, *extra, **options), sdk_factory=_factory(respond), credential_resolver=lambda: "test-key")
    return json.loads(output.read_bytes())


def test_isolated_stages_freeze_catalogues_and_replay_only_the_selected_arm(tmp_path):
    notes, _ = load_corpus(_CORPUS)
    english, spanish = [note["text"] for note in notes[:2]]
    spanish_entities = [{**item, "occurrence": 3 - item["occurrence"]} for item in _ENTITIES]
    mention_calls = []

    def mentions(**request):
        variant, source = _request(request, "mentions")
        assert source in (english, spanish)
        mention_calls.append((variant, source))
        if source == spanish and variant == "candidate":
            return SimpleNamespace(status="failed")
        rows = _ENTITIES if source == english else spanish_entities
        if variant == "candidate":
            rows = [*rows, {**rows[0], "id": 3, "occurrence": 3}]
        if source == spanish:
            rows = [{**rows[0], "type": "organization"}, rows[1],
                    {"id": 3, "type": "concept", "quote": "datos", "occurrence": 1}]
        return _completed({"entities": rows})

    mention_output = tmp_path / "operator-mentions.json"
    report = _call("compare-mentions", mention_output, mentions)
    assert mention_calls == [(variant, source) for source in (english, spanish) for variant in ("reference", "candidate")]
    assert report["execution_order"] == ["reference", "candidate"]
    assert report["prompt_assets"]["reference"]["mentions"]["system_prompt_sha256"] != (
        report["prompt_assets"]["candidate"]["mentions"]["system_prompt_sha256"]
    )
    assert report["catalogue_capsule"]["schema_version"] == 1
    first, second = report["cases"]
    assert first["source_sha256"] == sha256(english.encode("utf-8")).hexdigest()
    assert first["reference"]["scored_mentions_exact"]
    assert not first["candidate"]["scored_mentions_exact"]
    assert first["candidate"]["transport_rejections"] == 1
    assert first["candidate"]["rejected_mention_evidence"][0]["requested_occurrence"] == 3
    assert second["reference"]["matched_mention_spans"] == 2 and second["reference"]["matched_entities"] == 1
    assert second["reference"]["extra_mention_spans"] == 1 and second["reference"]["extra_entities"] == 2
    assert report["scores"]["candidate"]["all"]["provider_attempts"] == 2
    assert report["scores"]["candidate"]["es"]["catalogue_available_notes"] == 0
    assert second["candidate"]["transport_outcome"] == "retryable_failure" and second["candidate"]["catalogue"] == []

    assertion_calls = []

    def assertions(**request):
        variant, payload = _request(request, "assertions")
        packet = json.loads(payload)
        assert set(packet) == {"source_text", "mentions"}
        assert all(set(mention) == {"id", "type", "quote", "occurrence", "start", "end"} for mention in packet["mentions"])
        source = packet["source_text"]
        assert source in (english, spanish)
        assertion_calls.append((variant, source, payload))
        return _completed({**_ASSERTIONS, "relationships": [{
            "predicate": "depends_on", "subject_id": 1, "object_id": 2,
            "anchor": "depends on" if source == english else "dependencia",
            "evidence": source[:-1] if variant == "reference" else source,
            "polarity": "positive", "commitment": "asserted", "attributed_to_id": None,
        }]})

    for catalogue_variant, options, sources in (
        ("candidate", (), (english,)), ("reference", ("--catalogue-variant", "reference"), (english, spanish)),
    ):
        assertion_report = _call(
            "compare-assertions", tmp_path / f"{catalogue_variant}-assertions.json", assertions,
            "--mention-report", str(mention_output), *options,
        )
        assert assertion_report["catalogue_input"]["variant"] == catalogue_variant
        assert assertion_report["catalogue_input"]["mention_report_sha256"] == sha256(mention_output.read_bytes()).hexdigest()
        assert [(variant, source) for variant, source, _ in assertion_calls] == [
            (variant, source) for source in sources for variant in ("reference", "candidate")
        ]
        for index, source in enumerate(sources):
            pair = assertion_calls[2 * index:2 * index + 2]
            assert pair[0][2].encode("utf-8") == pair[1][2].encode("utf-8")
            assert json.loads(pair[0][2]) == {"source_text": source, "mentions": report["cases"][index][catalogue_variant]["catalogue"]}
        first, second = assertion_report["cases"]
        assert first["reference"]["scored_assertions_exact"]
        assert first["reference"]["scored_graph_exact"] == (catalogue_variant == "reference")
        assert first["catalogue_input"]["transport_rejections"] == (catalogue_variant == "candidate")
        assert first["candidate"]["matched_directed_edges_without_exact_citation"] == 1
        assert first["candidate"]["extra_directed_edges"] == 0
        assert all(arm["eligible_expected_edges"] == 1 for arm in (first["reference"], first["candidate"]))
        if catalogue_variant == "candidate":
            for arm in ("reference", "candidate"):
                assert second[arm]["transport_outcome"] == "skipped"
                assert second[arm]["provider_attempts"] == 0 and second[arm]["expected_edges"] == 1
                assert second[arm]["eligible_expected_edges"] == 0 and not second[arm]["scored_graph_exact"]
                assert assertion_report["scores"][arm]["es"]["outcome_skipped"] == 1
        assertion_calls.clear()


def test_assertion_eligibility_uses_the_action_span_and_requires_the_reported_bearer(tmp_path):
    notes, _ = load_corpus(_CORPUS)
    quoted_source = notes[4]["text"]
    planned_source = notes[7]["text"]
    planned_action = "imprimirá las credenciales"
    mentions_by_source = {
        quoted_source: [
            {"id": 1, "type": "person", "quote": "Celia Mare", "occurrence": 1},
            {"id": 2, "type": "team", "quote": "Glasswing", "occurrence": 1},
        ],
        planned_source: [{"id": 1, "type": "event", "quote": planned_action, "occurrence": 1}],
    }
    received = []

    def mentions(**request):
        _, source = _request(request, "mentions")
        return _completed({"entities": mentions_by_source.get(source, [])})

    def assertions(**request):
        _, payload = _request(request, "assertions")
        source = json.loads(payload)["source_text"]
        received.append(source)
        if source == quoted_source:
            return _completed(_ASSERTIONS)
        assert source == planned_source
        return _completed({**_ASSERTIONS, "action_states": [{
            "id": "badge-state", "logical_action_id": "badge-plan", "action_mention_id": 1,
            "assertion_quote": f"Inez Leiva {planned_action}", "state_label": "planned",
            "state_anchor_quote": "imprimirá", "roles": [], "temporal_quotes": [],
        }]})

    mention_output = tmp_path / "mentions.json"
    _call("compare-mentions", mention_output, mentions, limit="8")
    output = _call("compare-assertions", tmp_path / "assertions.json", assertions,
                   "--mention-report", str(mention_output), limit="8")
    assert received == [quoted_source, quoted_source, planned_source, planned_source]
    for variant in ("reference", "candidate"):
        quoted = output["cases"][4][variant]
        assert quoted["proposed_entities"] == 2 and quoted["expected_edges"] == 2 and quoted["eligible_expected_edges"] == 0
        planned = output["cases"][7][variant]
        assert planned["expected_edges"] == 1 and planned["eligible_expected_edges"] == 0
        assert planned["expected_event_states"] == planned["eligible_expected_event_states"] == planned["matched_event_states"] == 1
        assert output["scores"][variant]["all"]["outcome_skipped"] == 6
        assert output["scores"][variant]["all"]["provider_attempts"] == 2


@pytest.fixture
def mention_report(tmp_path):
    path = tmp_path / "mention-report.json"
    report = _call("compare-mentions", path, lambda **_: _completed({"entities": _ENTITIES}))
    return path, report


@pytest.mark.parametrize("corruption", ["checksum", "source", "coordinate", "occurrence", "duplicate", "missing", "outcome"])
def test_replay_validates_every_note_before_any_dispatch(mention_report, tmp_path, capsys, corruption):
    path, report = mention_report
    second = report["cases"][1]
    catalogue = second["candidate"]["catalogue"]
    if corruption == "checksum":
        report["catalogue_capsule"]["content_sha256"] = "0" * 64
    elif corruption == "source":
        second["source_sha256"] = "0" * 64
    elif corruption == "coordinate":
        catalogue[0]["start"] += 1
    elif corruption == "occurrence":
        catalogue[0]["occurrence"] = 2
    elif corruption == "duplicate":
        catalogue[1]["id"] = catalogue[0]["id"]
    elif corruption == "missing":
        report["cases"].pop()
    else:
        second["candidate"]["transport_outcome"] = "unavailable"
    if corruption != "checksum":
        report["catalogue_capsule"]["content_sha256"] = _MentionReport.model_validate(report).content_digest()
    path.write_text(json.dumps(report), encoding="utf-8")

    def fail(**_):
        pytest.fail("an assertion was sent before the whole replay validated")

    output = tmp_path / "should-not-exist.json"
    with pytest.raises(SystemExit, match="^2$"):
        _call("compare-assertions", output, fail, "--mention-report", str(path))
    assert not output.exists()
    assert "Cannot replay --mention-report" in capsys.readouterr().err


@pytest.mark.parametrize("mismatch", ["model", "selection", "corpus", "mode"])
def test_replay_rejects_a_different_execution_identity(mention_report, tmp_path, monkeypatch, capsys, mismatch):
    path, _ = mention_report
    output = tmp_path / "invalid-assertions.json"

    def fail(*_, **__):
        pytest.fail("replay must reject an incompatible identity before resolving credentials or sending")

    options = {"model": {"model": "different"}, "selection": {"limit": "1"}, "corpus": {"corpus": _HERE / "labels.jsonl"}}
    if mismatch == "mode":
        monkeypatch.setattr(luna_direct_class_evals, "_live_credential", fail)
    with pytest.raises(SystemExit, match="^2$"):
        main(_args("compare-assertions", output, "--mention-report", str(path), **options.get(mismatch, {})),
             sdk_factory=None if mismatch == "mode" else _factory(fail),
             credential_resolver=None if mismatch == "mode" else fail)
    assert not output.exists()
    assert "mention report does not match this mode, model, corpus, and note selection" in capsys.readouterr().err
