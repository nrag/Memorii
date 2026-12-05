"""Exercise the direct evaluator with the production class and a controlled SDK."""

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from luna_direct_class_evals import evaluate, main
from luna_persona_baseline import PERSONA_EXAMPLES_DIGEST, PERSONA_PROMPT_DIGEST
from luna_workflow_stages import StagedLunaTransport
from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
    StanzaOnlyLunaTransport,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1
from stanza_runtime_class_evals import load_corpus

_DATASET = Path(__file__).with_name("workflow-comparison-v1") / "labels.jsonl"
_STAGE_ASSETS = Path(__file__).with_name("luna_workflow_prompts")
_ASSERTIONS = {"relationships": [], "action_states": [], "corrections": [], "retractions": []}
_CURRENT_REGISTRATION = "96c5e25916e5f9c9352f76c2ed0c3afc76d7de18466239f8e7b4eba434687924"
_ONE_CALL_SCHEMA = "8e4a67e7ba9a3d498e030c0933485d7442d27346f096dae135419b00ee74e810"
_ONE_CALL_WIRE_HASHES = {
    "current": ("711e1b6f82b3aad8f7a659e9151f4a7ec95be3a99643fe8ea23fb04f0926b89f",
                "56d2ae69ba5590b59e57d0ed833da48bcd10e098633eabc99e5ae9fa52f3ea9c"),
    "persona": ("8b6d6b34199f860281d7ab1527d59366f9496b28aa204839e8d71e1734a5c4f5",
                PERSONA_EXAMPLES_DIGEST),
}


def _completed(payload):
    return SimpleNamespace(status="completed", model="controlled", output=[], output_text=json.dumps(payload))


def _controlled_factory(respond):
    def create_sdk(*, api_key, timeout, max_retries):
        assert (api_key, timeout, max_retries) == ("test-key", 10.0, 0)
        return SimpleNamespace(responses=SimpleNamespace(create=respond))
    return create_sdk


def _relationship(subject, object_id, evidence, *, predicate="depends_on", anchor="depends on"):
    return {
        "predicate": predicate, "subject_id": subject, "object_id": object_id, "evidence": evidence, "anchor": anchor,
        "polarity": "positive", "commitment": "asserted", "attributed_to_id": None,
    }


def _case(transport, source, *, expected=None, language="en"):
    return evaluate([{
        "id": "controlled-case", "text": source, "language": language,
        "expected": expected or {"entities": [], "relationships": []},
    }], transport=transport, selection_digest="a" * 64)["cases"][0]


def _staged(respond, *, credentials=lambda: "test-key"):
    return StagedLunaTransport(
        model="controlled", is_authorized=lambda request: request.selection_digest == "a" * 64,
        credential_resolver=credentials, sdk_factory=_controlled_factory(respond),
    )


def _json_digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def test_direct_luna_scores_proposals_and_reports_failures_without_retries():
    notes, _ = load_corpus(Path(__file__).with_name("labels.jsonl"))
    selected = notes[:3]
    requests, sources = [], []
    selection_digest = "a" * 64

    def authorize(request):
        requests.append((request.source_id, request.language))
        return request.selection_digest == selection_digest

    def respond(**kwargs):
        source = kwargs["input"][-1]["content"][0]["text"]
        note = selected[len(sources)]
        assert source == note["text"]
        sources.append(source)
        if len(sources) == 3:
            return SimpleNamespace(status="failed")
        graph = note["expected"]
        entities = [
            {"id": index, "type": entry["type"], "quote": entry["mention"]["text"],
             "occurrence": 1, "state": "none", "state_anchor": None, "state_evidence": None}
            for index, entry in enumerate(graph["entities"], 1)
        ]
        edges = [{
            "predicate": "owner", "subject_id": 1, "object_id": 2,
            "evidence": graph["relationships"][0]["evidence"]["text"],
            "anchor": "owner" if len(sources) == 1 else "responsable", "polarity": "positive",
            "commitment": "asserted", "attributed_to_id": None,
        }]
        if len(sources) == 2:
            entities.append({**entities[0], "id": 3, "quote": "invented entity"})
            entities.append({**entities[0], "id": 4, "occurrence": 2})
            edges.append({**edges[0], "evidence": "invented citation"})
        return SimpleNamespace(status="completed", model="controlled", output=[], output_text=json.dumps({
            "entities": entities, "relationships": edges, "action_states": [], "corrections": [], "retractions": [],
        }))

    transport = StanzaOnlyLunaTransport(
        model="controlled", is_authorized=authorize, credential_resolver=lambda: "test-key",
        sdk_factory=lambda **_: SimpleNamespace(responses=SimpleNamespace(create=respond)),
    )
    result = evaluate(selected, transport=transport, selection_digest=selection_digest)
    assert json.loads(json.dumps(result)) == result
    assert list(dict.fromkeys(requests)) == [(note["id"], note["language"]) for note in selected]
    assert len(sources) == result["scores"]["all"]["provider_attempts"] == 3
    first, second, third = result["cases"]
    assert first["scored_graph_exact"]
    assert second["matched_exact_citations"] == 1 and not second["scored_graph_exact"]
    assert len(second["proposal"]["facts"]) == 2 and len(second["candidate"]["proposal"]["facts"]) == 1
    assert second["transport_rejected_members"][0]["reason"] == "invalid_source_evidence"
    assert second["rejected_mention_evidence"] == [
        {"local_id": "entity:3", "quote": "invented entity", "requested_occurrence": 1, "source_occurrences": 0},
        {"local_id": "entity:4", "quote": "Saffron Quay", "requested_occurrence": 2, "source_occurrences": 1},
    ]
    assert second["binding_rejected_members"] == ["relationship:2"]
    assert third["transport_outcome"] == "retryable_failure" and third["candidate"] is None


@pytest.mark.parametrize("baseline,example_messages", [("current", 20), ("persona", 16)])
def test_compare_workflows_on_same_fresh_bilingual_notes(tmp_path, baseline, example_messages):
    notes, corpus_digest = load_corpus(_DATASET)
    sources = {note["text"]: note["language"] for note in notes[:2]}
    seen, packets, demo_sources, systems = [], {}, {}, {}

    def respond(**request):
        assert request["model"] == "controlled" and request["store"] is request["background"] is False
        assert request["reasoning"] == {"effort": "none"}
        assert (request["service_tier"], request["max_output_tokens"]) == ("default", 1000)
        wire = request["text"]["format"]
        assert wire["type"] == "json_schema" and wire["strict"]
        kind = wire["name"]
        system, *examples, _ = request["input"]
        systems[kind] = system["content"]
        packet = {
            "system_prompt_sha256": sha256(system["content"].encode("utf-8")).hexdigest(),
            "output_schema_sha256": _json_digest(wire["schema"]),
            "demonstration_messages_sha256": _json_digest(examples),
        }
        assert packets.setdefault(kind, packet) == packet
        assert [example["role"] for example in examples] == ["user", "assistant"] * (len(examples) // 2)
        demo_sources[kind] = {json.loads(example["content"])["source_text"] if kind == "memorii_luna_assertions"
                              else example["content"] for example in examples[::2]}
        latest = request["input"][-1]["content"][0]["text"]
        payload = json.loads(latest) if kind == "memorii_luna_assertions" else None
        source = payload["source_text"] if payload else latest
        language = sources[source]
        seen.append((kind, language))
        project_occurrence = 1 if language == "en" else 2
        entities = [
            {"id": 1, "type": "project", "quote": "Kestrel", "occurrence": project_occurrence},
            {"id": 2, "type": "dataset", "quote": "Kestrel", "occurrence": 3 - project_occurrence},
        ]
        edge = _relationship(1, 2, source[:-1], anchor="depends on" if language == "en" else "dependencia")
        if kind == "memorii_open_graph":
            assert len(examples) == example_messages
            return _completed({
                **_ASSERTIONS, "relationships": [edge],
                "entities": [{**entity, "state": "none", "state_anchor": None, "state_evidence": None}
                             for entity in entities],
            })
        assert len(examples) == 12
        if kind == "memorii_luna_mentions":
            assert set(wire["schema"]["properties"]) == {"entities"}
            assert set(wire["schema"]["$defs"]["_Mention"]["properties"]) == {"id", "type", "quote", "occurrence"}
            return _completed({"entities": entities})
        assert kind == "memorii_luna_assertions"
        assert set(wire["schema"]["properties"]) == set(_ASSERTIONS)
        assert set(payload) == {"source_text", "mentions"}
        occurrences = [source.index("Kestrel"), source.rindex("Kestrel")]
        assert payload["mentions"] == [
            {**entity, "start": occurrences[entity["occurrence"] - 1], "end": occurrences[entity["occurrence"] - 1] + 7}
            for entity in entities
        ]
        return _completed({**_ASSERTIONS, "relationships": [edge]})

    main(["--workflow", "compare", "--baseline", baseline, "--model", "controlled", "--corpus", str(_DATASET),
          "--limit", "2", "--output", str(tmp_path / "ignored-name.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert seen == [("memorii_open_graph", "en"), ("memorii_open_graph", "es"), ("memorii_luna_mentions", "en"),
                    ("memorii_luna_assertions", "en"), ("memorii_luna_mentions", "es"), ("memorii_luna_assertions", "es")]
    assert {path.name for path in tmp_path.iterdir()} == {
        "direct-one-call.json", "direct-two-step.json", "direct-comparison.json",
    }
    comparison = json.loads((tmp_path / "direct-comparison.json").read_text())
    assert comparison["execution_order"] == ["one-call", "two-step"]
    graph_packet = packets["memorii_open_graph"]
    assert (graph_packet["system_prompt_sha256"], graph_packet["demonstration_messages_sha256"]) == (
        _ONE_CALL_WIRE_HASHES[baseline]
    )
    assert graph_packet["output_schema_sha256"] == _ONE_CALL_SCHEMA
    baseline_assets = comparison["baseline_prompt_assets"]
    assert all(baseline_assets[key] == value for key, value in graph_packet.items())
    assert baseline_assets["prompt_registration_digest"] == (
        PERSONA_PROMPT_DIGEST if baseline == "persona" else _CURRENT_REGISTRATION
    )
    assert len(set(systems.values())) == 3
    all_sources = demo_sources["memorii_open_graph"] | {note["text"] for note in notes}
    for stage in ("mentions", "assertions"):
        name = f"memorii_luna_{stage}"
        assert comparison["prompt_assets"]["two-step"][stage] == {"schema_name": name, **packets[name]}
        assert systems[name] == (_STAGE_ASSETS / f"{stage}.txt").read_text(encoding="utf-8")
        authored = json.loads((_STAGE_ASSETS / f"{stage}.json").read_text(encoding="utf-8"))
        assert demo_sources[name] == {demo["source"] for demo in authored}
        assert len(demo_sources[name]) == 6 and all_sources.isdisjoint(demo_sources[name])
        all_sources.update(demo_sources[name])
    for workflow, attempt_count in (("one-call", 1), ("two-step", 2)):
        report = json.loads((tmp_path / f"direct-{workflow}.json").read_text())
        assert report["workflow"] == workflow and report["mode"] == "controlled"
        assert report["model"] == "controlled" and report["corpus_sha256"] == corpus_digest
        assert report["baseline"] == baseline and report["complete"] is False
        for field in ("selection_digest", "selected_notes_sha256", "baseline_prompt_assets"):
            assert report[field] == comparison[field]
        assert report["prompt_assets"] == comparison["prompt_assets"][workflow]
        assert report["scores"] == comparison["scores"][workflow]
        assert report["scores"]["all"]["provider_attempts"] == 2 * attempt_count
        assert report["scores"]["all"]["scored_graph_exact_notes"] == 2
        for language in ("en", "es"):
            totals = report["scores"][language]
            assert totals["provider_attempts"] == attempt_count and totals["elapsed_ms"] >= 0
            assert totals["matched_exact_citations"] == totals["scored_graph_exact_notes"] == 1
        for case in comparison["cases"]:
            trace = case[workflow]
            assert trace["transport_outcome"] == "accepted" and trace["scored_graph_exact"]
            assert trace["provider_attempts"] == attempt_count and trace["elapsed_ms"] >= 0
            assert len(trace["stages"]) == attempt_count


def _assertion_demonstration(prefix, *, change_edge=None):
    demos = json.loads((_STAGE_ASSETS / "assertions.json").read_text(encoding="utf-8"))
    demo, = (item for item in demos if item["source"].startswith(prefix))
    source = demo["source"]

    def respond(**request):
        latest = request["input"][-1]["content"][0]["text"]
        if request["text"]["format"]["name"] == "memorii_luna_mentions":
            assert latest == source
            return _completed(demo["catalogue"])
        catalogue = json.loads(latest)["mentions"]
        assert all(source[item["start"]:item["end"]] == item["quote"] for item in catalogue)
        if change_edge is not None:
            demo["answer"]["relationships"][1].update(change_edge)
        return _completed(demo["answer"])

    return source, _case(_staged(respond), source, language=demo["language"])


@pytest.mark.parametrize(("prefix", "edges", "action"), [
    ("Dario Finn", {("assigned_to", "2", "1"), ("scheduled_for", "2", "3")}, "reconcile the receipts"),
    ("Luz Peralta", {("assigned_to", "2", "1"), ("target", "2", "3"), ("scheduled_for", "2", "4")},
     "autorizará la orden PV-603"),
    ("The pressure test", {("occurred_at", "1", "2"), ("assigned_to", "4", "3")}, "clean the intake filter"),
])
def test_staged_demonstrations_keep_future_assignment_state_and_timing_separate(prefix, edges, action):
    _, report = _assertion_demonstration(prefix)
    assert report["provider_attempts"] == 2
    assert report["transport_rejected_members"] == report["binding_rejected_members"] == []
    candidate = report["candidate"]
    assert {(fact["predicate_id"], fact["subject_entity_ref"].removeprefix("entity:"),
             fact["object"]["entity_ref"].removeprefix("entity:")) for fact in candidate["proposal"]["facts"]} == edges
    state, = candidate["proposal"]["action_states"]
    assert (state["state_id"], state["action_anchor_quote"]) == ("planned", action)
    if prefix == "Dario Finn":
        schedule, = (fact for fact in candidate["proposal"]["facts"] if fact["predicate_id"] == "scheduled_for")
        assert schedule["assertion_quote"] == "reconcile the receipts after lunch on Tuesday"
        assert state["assertion_quote"] == "Dario Finn will reconcile the receipts"


def test_staged_completed_approval_demonstration_distinguishes_an_offer():
    _, report = _assertion_demonstration("Renata Bois")
    assert report["binding_rejected_members"] == []
    candidate = report["candidate"]["proposal"]
    assert candidate["action_states"] == []
    fact, = candidate["facts"]
    assert fact["predicate_id"] == "approved_by"
    assert fact["assertion_quote"] == "Renata Bois aprobó la licencia ZW-391"


def test_staged_shared_subject_demonstration_cites_the_intervening_clause_verbatim():
    source, report = _assertion_demonstration("Reed Nwosu")
    assert report["binding_rejected_members"] == []
    fact = report["candidate"]["proposal"]["facts"][1]
    assert (fact["predicate_id"], fact["subject_entity_ref"], fact["object"]["entity_ref"]) == (
        "operator", "entity:3", "entity:1"
    )
    assert fact["assertion_quote"] == source[:source.index(" service")]
    _, spliced = _assertion_demonstration("Reed Nwosu", change_edge={"evidence": "Reed Nwosu operates the Fen Relay"})
    assert spliced["binding_rejected_members"] == ["relationship:2"]


def test_staged_reported_demonstration_uses_the_second_occurrence_and_bearer():
    source, report = _assertion_demonstration("Elisa Franco")
    assert report["binding_rejected_members"] == []
    fact = report["candidate"]["proposal"]["facts"][1]
    assert (fact["polarity"], fact["commitment"], fact["attributed_to_entity_ref"]) == (
        "negative", "reported", "entity:3"
    )
    quote, = (item for item in report["candidate"]["quotes"]
              if item["member_id"] == fact["subject_entity_ref"] and item["field"] == "mention")
    assert quote["start"] == source.rindex("Elisa Franco")
    _, wrong_subject = _assertion_demonstration("Elisa Franco", change_edge={"subject_id": 1})
    assert wrong_subject["binding_rejected_members"] == ["relationship:2"]


def test_staged_keeps_bound_members_and_rejects_wrong_occurrence_and_missing_evidence():
    first, second = "Lena filed the report.", "Later Lena filed the report again."
    source = f"{first} {second}"
    entities = [
        {"id": 1, "type": "person", "quote": "Lena", "occurrence": 1},
        {"id": 2, "type": "event", "quote": "filed the report", "occurrence": 1},
        {"id": 3, "type": "person", "quote": "Lena", "occurrence": 2},
        {"id": 4, "type": "event", "quote": "filed the report", "occurrence": 2},
        {"id": 5, "type": "person", "quote": "Lena", "occurrence": 3},
    ]
    state = {"id": "file-second", "logical_action_id": "second-filing", "action_mention_id": 4,
             "assertion_quote": second, "state_label": "completed", "state_anchor_quote": "filed",
             "roles": [], "temporal_quotes": []}
    calls = []

    def respond(**request):
        latest = request["input"][-1]["content"][0]["text"]
        calls.append(latest)
        if len(calls) == 1:
            return _completed({"entities": entities})
        assert [item["id"] for item in json.loads(latest)["mentions"]] == [1, 2, 3, 4]
        return _completed({
            **_ASSERTIONS,
            "relationships": [
                _relationship(2, 1, first, predicate="performed_by", anchor="filed"),
                _relationship(4, 5, second, predicate="performed_by", anchor="filed"),
                _relationship(4, 3, second, predicate="performed_by", anchor="invented"),
            ],
            "action_states": [state, {**state, "id": "file-wrong-occurrence", "action_mention_id": 2},
                              {**state, "id": "file-without-mention", "action_mention_id": 99}],
        })

    report = _case(_staged(respond), source)
    assert len(calls) == report["provider_attempts"] == 2
    assert report["transport_outcome"] == "accepted" and not report["scored_graph_exact"]
    assert report["binding_rejected_members"] == ["relationship:2", "relationship:3"]
    assert [item["local_id"] for item in report["transport_rejected_members"]] == [
        "entity:5", "file-wrong-occurrence", "file-without-mention",
    ]
    assert report["rejected_mention_evidence"] == [{
        "local_id": "entity:5", "quote": "Lena", "requested_occurrence": 3, "source_occurrences": 2,
    }]
    candidate = report["candidate"]["proposal"]
    assert len(candidate["facts"]) == len(candidate["action_states"]) == 1
    assert candidate["action_states"][0]["local_id"] == "file-second"


@pytest.mark.parametrize(("response", "outcome"), [
    ({"entities": []}, "abstained"),
    ({"entities": [{"id": 1, "type": "person", "quote": "Lena", "occurrence": 2}]}, "rejected"),
    ({"entities": [{"id": 1, "type": "person", "quote": "Lena"}]}, "rejected"),
    ({"entities": [], "relationships": []}, "rejected"),
    (None, "retryable_failure"),
])
def test_staged_skips_assertions_after_empty_invalid_or_failed_mentions(response, outcome):
    calls = []

    def respond(**request):
        calls.append(request["text"]["format"]["name"])
        return _completed(response) if response is not None else SimpleNamespace(status="failed")

    report = _case(_staged(respond), "Lena waited.")
    assert calls == ["memorii_luna_mentions"]
    assert report["transport_outcome"] == outcome and report["provider_attempts"] == 1
    assert [(stage["outcome"], stage["provider_attempts"]) for stage in report["stages"]] == [
        (outcome, 1), ("skipped", 0),
    ]
    assert (report["candidate"] is not None) == report["scored_graph_exact"] == (outcome == "abstained")


@pytest.mark.parametrize(("failure", "outcome", "attempts"), [
    ("unexpected_entities", "rejected", 2), ("failed_status", "retryable_failure", 2), ("no_credential", "unavailable", 1),
])
def test_staged_assertion_failure_cannot_score_an_otherwise_exact_mention_graph(failure, outcome, attempts):
    calls = []

    def respond(**request):
        calls.append(request["text"]["format"]["name"])
        if len(calls) == 1:
            return _completed({"entities": [{"id": 1, "type": "person", "quote": "Lena", "occurrence": 1}]})
        if failure == "unexpected_entities":
            return _completed({**_ASSERTIONS, "entities": []})
        return SimpleNamespace(status="failed")

    transport = _staged(respond, credentials=lambda: None if failure == "no_credential" and calls else "test-key")
    report = _case(transport, "Lena waited.", expected={
        "entities": [{"id": "lena", "type": "person", "mention": {"text": "Lena", "start": 0, "end": 4}}],
        "relationships": [],
    })
    assert report["provider_attempts"] == len(calls) == attempts
    assert report["transport_outcome"] == report["stages"][1]["outcome"] == outcome
    assert report["candidate"] and report["matched_entities"] == 1 and not report["scored_graph_exact"]
    assert report["candidate"]["proposal"]["facts"] == []


def test_staged_dispatch_requires_a_separate_permit_for_assertions():
    source = "Lena waited."
    digest = "a" * 64
    request = StanzaOnlyRequestV1.for_source(
        source_id="controlled-case", source_digest=digest, source_text=source, language="en", selection_digest=digest,
    )
    permits = iter((True, False))
    calls = []

    def respond(**wire):
        calls.append(wire["text"]["format"]["name"])
        return _completed({"entities": [{"id": 1, "type": "person", "quote": "Lena", "occurrence": 1}]})

    transport = _staged(respond)
    denied = transport(request, source_text="Different source.", permit=lambda: next(permits))
    assert denied.outcome == "denied" and not calls
    result = transport(request, source_text=source, permit=lambda: next(permits))
    assert result.outcome == "denied" and result.proposal.mentions[0].mention_quote == "Lena"
    assert calls == ["memorii_luna_mentions"]
    assert [(stage.outcome, stage.provider_attempts) for stage in result.stages] == [("accepted", 1), ("denied", 0)]
    with pytest.raises(StopIteration):
        next(permits)


def test_staged_correction_and_retraction_use_the_same_bound_mentions():
    source = "Lena owned Atlas before Omar took ownership of Atlas."
    entities = [
        {"id": 1, "type": "person", "quote": "Lena", "occurrence": 1},
        {"id": 2, "type": "project", "quote": "Atlas", "occurrence": 1},
        {"id": 3, "type": "person", "quote": "Omar", "occurrence": 1},
        {"id": 4, "type": "project", "quote": "Atlas", "occurrence": 2},
    ]
    corrected = {"id": "prior", "label": "owner", "subject_id": "2", "object_id": "1",
                 "assertion_quote": "Lena owned Atlas", "anchor_quote": "owned", "polarity": "positive",
                 "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": []}
    replacement = {**corrected, "id": "new", "subject_id": "4", "object_id": "3",
                   "assertion_quote": "Omar took ownership of Atlas", "anchor_quote": "took ownership"}
    operation = {"assertion_quote": source, "anchor_quote": "before"}

    def respond(**wire):
        if wire["text"]["format"]["name"] == "memorii_luna_mentions":
            return _completed({"entities": entities})
        return _completed({
            **_ASSERTIONS,
            "corrections": [{**operation, "id": "ownership-correction",
                             "corrected": corrected, "replacement": replacement}],
            "retractions": [
                {**operation, "id": "prior-owner-retraction", "retracted": corrected},
                {**operation, "id": "ungrounded-retraction", "retracted": {**corrected, "object_id": "99"}},
            ],
        })

    report = _case(_staged(respond), source)
    assert report["provider_attempts"] == 2 and report["binding_rejected_members"] == ["ungrounded-retraction"]
    assert report["unscored_members"] == 2 and not report["scored_graph_exact"]
    candidate = report["candidate"]["proposal"]
    assert candidate["corrections"][0]["replacement_fact"]["subject_entity_ref"] == "entity:4"
    assert candidate["retractions"][0]["retracted_fact"]["subject_entity_ref"] == "entity:2"


def test_compare_reserves_all_output_paths_before_provider_dispatch(tmp_path):
    existing = tmp_path / "direct-two-step.json"
    existing.write_text("existing report")
    def respond(**request):
        pytest.fail(f"Unexpected SDK dispatch: {request['text']['format']['name']}")

    with pytest.raises(SystemExit) as error:
        main(["--workflow", "compare", "--model", "controlled", "--corpus", str(_DATASET),
              "--limit", "2", "--output", str(tmp_path / "unused.json")],
             sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert error.value.code == 2
    assert list(tmp_path.iterdir()) == [existing] and existing.read_text() == "existing report"


def test_default_single_workflow_uses_supplied_output_path(tmp_path):
    output = tmp_path / "custom-report.json"
    main(["--model", "controlled", "--corpus", str(_DATASET), "--limit", "1", "--output", str(output)],
         sdk_factory=_controlled_factory(lambda **_: _completed({**_ASSERTIONS, "entities": []})),
         credential_resolver=lambda: "test-key")
    assert list(tmp_path.iterdir()) == [output]
    report = json.loads(output.read_text())
    assert report["workflow"] == "one-call"
    assert report["prompt_registration_digest"] == report["prompt_assets"]["graph"]["prompt_registration_digest"]
