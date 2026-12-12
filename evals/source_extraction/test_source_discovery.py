"""Exercise the direct constructor, real transport, binding, proof and scoped reader with a local SDK."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import (
    MANIFESTS,
    NOW,
    SELECTION,
    ControlledTransport,
    GraphFixture,
    message,
    rule_pack,
)
from belief_extractor_eval_notes import NOTES, entity, envelope, relation
from belief_worlds.discovery_session import DiscoverySession

from memorii.core.semantic_ingestion import belief_entity_discovery as discovery
from memorii.core.semantic_ingestion.belief_entity_contracts import BeliefPolicy
from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor
from memorii.core.semantic_ingestion.stanza_only_position_graph import PositionBindings


def _graph(text, left, cue, right):
    def address(quote):
        start = text.index(quote)
        return {"start": start, "end": start + len(quote)}

    return {
        "mentions": [
            {"span": address(phrase), "type": label} for phrase, label in ((left, "novel_class"), (right, None))
        ],
        "relationships": [
            {
                "subject": 1,
                "object": 2,
                "predicate": "unseen_relation",
                "assertion": address(text),
                "cue": address(cue),
                "times": [],
                "attribution": None,
                "polarity": "negative",
                "commitment": "reported",
            }
        ],
        "action_states": [],
        "corrections": [],
        "retractions": [],
    }


def _direct(note, text, responses, *, mode="indexed", revoke_after=None, deny=False):
    msg = message(note, text)
    inputs = {msg.source_id: msg}
    trial = DiscoverySession(mode, inputs) if mode else None
    control = ControlledTransport(list(responses), named_span=note.person, revoke_after=revoke_after)
    profile = trial.bind(SELECTION, "controlled", control.processing_permitted) if trial else None
    if deny:
        profile = replace(profile, permitted=lambda *_: False)
    engine = BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(control.analyze, fingerprints={k: v[1] for k, v in MANIFESTS.items()}),
        manifests=MANIFESTS,
        selection_digest=profile.selection if profile else SELECTION,
        model="controlled",
        credential_resolver=lambda: "controlled-key",
        sdk_factory=control.sdk,
        processing_is_authorized=control.processing_permitted,
        current_egress_permit=control.permit,
        qualification=rule_pack(note.language),
        policy=BeliefPolicy(policy_id="direct-source", rules=()),
        clock=lambda: NOW,
        discovery=profile,
    )
    reader = GraphFixture()
    result = engine.extract(msg, reader)
    trace = trial.freeze(inputs)[msg.source_id] if trial and not deny else None
    return result, trace, control.events, reader.calls


@pytest.mark.parametrize(
    "language,text,left,cue,right",
    [
        ("en", "😃 Eli allegedly never lent Amaru a skiff.", "Eli", "lent", "Amaru"),
        ("es", "Según Luz, Óscar nunca avisó a Naïma.", "Óscar", "avisó", "Naïma"),
        ("es", "Mina dice que 松 no notified Étienne.", "松", "notified", "Étienne"),
    ],
)
def test_direct_indexed_uses_source_addresses_without_promoting_novel_meaning(language, text, left, cue, right):
    note = next(item for item in NOTES if item.language == language)
    result, trace, events, _ = _direct(note, text, [_graph(text, left, cue, right)])
    assert [event for event, _ in events] == ["permit", "sdk"]
    fragments = json.loads(events[-1][1])
    assert "".join(word for _, word in fragments) == text
    assert all(text[offset : offset + len(word)] == word for offset, word in fragments)
    assert result.source_diagnostics.origin == "luna" and result.provider_dispatch_bounds.upper == 1
    assert trace["complete"] and trace["native_calls"] == 0
    assert [item.span.quote for item in result.entities] == [left, right]
    (edge,) = result.relationships
    assert (edge.predicate, edge.polarity, edge.modality) == ("unseen_relation", "negative", "reported")
    assert edge.qualification == "unverified" and edge.disposition == "review"
    parent = None
    for stage in ("received", "converted", "bound", "verified", "returned"):
        (row,) = [item for item in trace["stages"][stage]["rows"] if item["kind"] == "relationship"]
        assert row["parents"] == ([parent] if parent else [])
        assert text[slice(*row["subject"])] == left and text[slice(*row["object"])] == right
        parent = row["key"]


def test_observation_keeps_control_wire_result_reader_and_invalid_occurrence():
    text = "Ari inspected Zuri"
    bad = entity(3, "missing", "unseen")
    output = envelope(
        [entity(1, "Ari", "unknown"), entity(2, "Zuri", "novel"), bad], [relation("inspected", 1, 2, text, "inspected")]
    )
    control, _, wire, reads = _direct(NOTES[0], text, [output], mode=None)
    result, trace, observed, recorded = _direct(NOTES[0], text, [output], mode="observe")
    assert (result, observed, recorded) == (control, wire, reads)
    assert len(trace["stages"]["received"]["rows"]) == 4
    assert any(row["kind"] == "rejection" for row in trace["stages"]["converted"]["rows"])
    assert "missing" not in json.dumps(trace)


@pytest.mark.parametrize(
    "responses,expected_calls",
    [
        (["failed", "cancelled", "failed"], 3),
        (["malformed"], 1),
        (["incomplete"], 1),
        (["failed", "malformed"], 2),
    ],
)
def test_recovery_only_after_three_confirmed_failures(responses, expected_calls):
    note = NOTES[0]
    result, trace, events, _ = _direct(note, note.lead, responses)
    assert sum(event == "sdk" for event, _ in events) == expected_calls
    assert trace["native_calls"] == int(expected_calls == 3)
    assert result.source_diagnostics.fallback_attempted == (expected_calls == 3)
    assert len(trace["attempts"]) == expected_calls
    if expected_calls == 3:
        assert trace["origin"] == "stanza" and trace["stages"]["selected"]["status"] == "observed"
    else:
        assert trace["stages"]["received"]["status"] == "unavailable"


def test_permission_and_fragment_limits_prevent_dispatch():
    for settings in ({"deny": True}, {"revoke_after": 0}):
        result, _, events, _ = _direct(NOTES[0], "Hello", [], **settings)
        assert not any(event in ("sdk", "stanza") for event, _ in events)
        assert result.provider_dispatch_bounds.upper == 0
    for text in ("!" * 513, "a" * 2049):
        result, _, events, _ = _direct(NOTES[0], text, [])
        assert not events and not result.provider_dispatch_bounds.upper


def test_sealed_addresses_remain_mandatory_when_trace_overflows(monkeypatch):
    text = "Uma no llamó a Yu"
    payload = _graph(text, "Uma", "llamó", "Yu")
    monkeypatch.setattr(discovery, "_MAX_EVENTS", 1)
    valid, trace, _, _ = _direct(NOTES[0], text, [payload])
    assert len(valid.relationships) == 1 and not trace["complete"]
    assert trace["stages"]["received"]["reason"] == "trace_limit"
    monkeypatch.setattr(PositionBindings, "verify", lambda *_: False)
    invalid, _, _, _ = _direct(NOTES[0], text, [payload])
    assert not invalid.relationships and invalid.source_diagnostics.reason == "indexed_binding_mismatch"


def test_parallel_scopes_have_independent_sources_and_seals():
    def invoke(name):
        text = f"{name} may never meet Íñigo."
        return _direct(NOTES[0], text, ["failed", _graph(text, name, "meet", "Íñigo")])

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(invoke, ["Liu", "Martina"]))
    assert len({trace["source_sha256"] for _, trace, _, _ in outcomes}) == 2
    for result, trace, _, _ in outcomes:
        assert trace["complete"] and result.provider_dispatch_bounds.lower == 2
        assert trace["source_sha256"] == result.source.digest
        assert trace["stages"]["received"]["rows"][0]["key"].startswith("luna:2:")


@pytest.mark.parametrize(
    "args",
    [
        ["--discovery", "observe"],
        ["--extract-only", "--disc", "observe"],
        ["--extract-only", "--discovery", "indexed", "--discovery", "observe"],
        ["--extract-only", "--discovery", "unknown"],
        ["replay", "--extract-only", "--discovery", "observe"],
    ],
)
def test_cli_rejects_wrong_selection_before_credentials(args, monkeypatch):
    monkeypatch.setattr(runner, "_live_key", lambda: pytest.fail("credentials accessed"))
    with pytest.raises(SystemExit):
        runner.main(["--world", "vineyard", "--backend", "live", "--assets", ".", "--config", ".", *args])


def test_cli_observe_records_all_sources_with_proof_separate(tmp_path):
    out = tmp_path / "observed.json"
    assert runner.main(["--world", "vineyard", "--extract-only", "--discovery", "observe", "--output", str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["score"]["passed"] and data["counts"]["messages"] == 27
    assert list(data["discovery"]["traces"]) == [row["delivery"] for row in data["cases"]]
    assert data["discovery"]["summary"]["strict"] == data["reviewed_score"]
    assert data["counts"]["live_provider_attempt_bounds"] == {"lower": 0, "upper": 0}
    assert any(
        row["origin"] == "proof"
        for trace in data["discovery"]["traces"].values()
        for row in trace["stages"]["proof"]["rows"]
    )


def test_indexed_direct_report_uses_registered_schema_and_never_reads_gold_early(tmp_path, monkeypatch):
    import sys

    from belief_worlds import producer

    from memorii.core.semantic_ingestion.stanza_only_position_graph import position_graph_contract

    calls = []

    def sdk(**options):
        assert options["max_retries"] == 0 and options["timeout"] == 10.0

        def create(**request):
            assert request["text"]["format"]["schema"] == position_graph_contract().output_schema
            assert request["max_output_tokens"] == 1000 and request["store"] is False
            system, user = request["input"]
            assert (system["role"], user["role"]) == ("system", "user")
            source = "".join(part[1] for part in json.loads(user["content"][0]["text"]))
            calls.append(source)
            # The double reports only a source mention. Independent proof can still contribute.
            output = {
                "mentions": [{"span": {"start": 0, "end": 1}, "type": None}],
                "relationships": [],
                "action_states": [],
                "corrections": [],
                "retractions": [],
            }
            return SimpleNamespace(
                model=request["model"],
                output=[],
                status="completed",
                usage=SimpleNamespace(input_tokens=30, output_tokens=11),
                output_text=json.dumps(output),
            )

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    assets = tmp_path / "packs.json"
    assets.write_text("[]")
    analyzer = StanzaCandidateExtractor(lambda *_: (), fingerprints={"en": MANIFESTS["en"][1]})
    monkeypatch.setattr(producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]}))
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError))
    monkeypatch.setattr(runner, "_live_key", lambda: "test-credential")
    original = runner.read_vineyard_extraction_labels

    def after_all_outputs(*args, **kwargs):
        assert len(calls) == 27
        return original(*args, **kwargs)

    monkeypatch.setattr(runner, "read_vineyard_extraction_labels", after_all_outputs)
    out = tmp_path / "indexed.json"
    exit_code = runner.main(
        [
            "--world",
            "vineyard",
            "--extract-only",
            "--discovery",
            "indexed",
            "--backend",
            "live",
            "--config",
            str(assets),
            "--assets",
            str(tmp_path),
            "--output",
            str(out),
        ]
    )
    data = json.loads(out.read_text())
    assert exit_code == int(not data["score"]["passed"])
    assert len(calls) == 27
    assert data["identity"]["luna_prompt_registration_sha256"] == position_graph_contract().registration_digest
    summary = data["discovery"]["summary"]
    assert summary["cost"]["input_tokens"] == 810 and summary["cost"]["output_tokens"] == 297
    assert all(t["origin"] == "luna" and t["native_calls"] == 1 for t in data["discovery"]["traces"].values())
    assert all(not c["result"]["source_diagnostics"]["fallback_attempted"] for c in data["cases"])
    assert "test-credential" not in out.read_text()


def test_observer_handles_duplicate_raw_candidates_without_weakening_proposal_uniqueness():
    from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal

    item = message(NOTES[0], "Ari")
    session = DiscoverySession("observe", {"note": item})
    profile = session.bind(SELECTION, "controlled", lambda _: True)
    trace = discovery.DiscoveryTrace(item, profile)
    mention = ProviderMention(local_id="mention:0:3", mention_quote="Ari", mention_context_quote="Ari")
    trace.native()
    trace.native_graph((mention, mention), (), ())
    trace.proposal("selected", ProviderSemanticProposal(mentions=(mention,), abstained=False))
    rows = trace.export()["stages"]
    assert rows["received"]["status"] == "observed"
    assert rows["selected"]["rows"][0]["parents"] == [r["key"] for r in rows["received"]["rows"]]
    with pytest.raises(ValueError):
        ProviderSemanticProposal(mentions=(mention, mention), abstained=False)


def test_direct_discovery_identity_fields_reject_planning_coordinates():
    from memorii.tools.identity_hygiene import scan_vineyard_report_identity

    coordinate = "M" + str(17)
    for field in ("profile", "generator", "codec", "thresholds", "decision"):
        assert scan_vineyard_report_identity({"discovery": {field: coordinate}})
    assert scan_vineyard_report_identity({"label": coordinate})
    assert not scan_vineyard_report_identity({"codec": "source_position_graph:v1", "quote": coordinate})


def test_rejected_indexed_members_remain_visible_without_retry_or_fallback():
    text = "I met Jo"
    payload = _graph(text, "I", "met", "Jo")
    for mention in payload["mentions"]:
        mention["span"]["start"] = len(text)
    result, trace, wire, _ = _direct(NOTES[0], text, [payload])
    assert [event for event, _ in wire] == ["permit", "sdk"]
    assert trace["attempts"][0]["outcome"] == "rejected"
    assert not result.relationships and not result.entities and not trace["native_calls"]
    rows = trace["stages"]["converted"]["rows"]
    assert [row["member"] for row in rows] == ["entity:1", "entity:2", "relationship:1"]
    assert all(row["kind"] == "rejection" and len(row["parents"]) == 1 for row in rows)


def test_observation_tracks_roles_and_nested_paths_without_crediting_them_as_edges():
    text = "Ada sent Kit"
    payload = _graph(text, "Ada", "sent", "Kit")
    fact = payload["relationships"].pop()
    payload["retractions"] = [{"assertion": fact["assertion"], "cue": fact["cue"], "retracted": fact}]
    payload["action_states"] = [
        {
            "logical": 1,
            "assertion": fact["assertion"],
            "action": fact["cue"],
            "state": "disputed",
            "state_cue": fact["cue"],
            "times": [],
            "roles": [
                {
                    "label": "initiator",
                    "endpoint_kind": "actor",
                    "participants": [{"mention": 1, "grounding": payload["mentions"][0]["span"]}],
                }
            ],
        }
    ]
    _, trace, _, _ = _direct(NOTES[0], text, [payload])
    rows = {row["member"]: row for row in trace["stages"]["received"]["rows"]}
    child = rows["retraction:1:retracted"]
    assert child["parents"] == [rows["retraction:1"]["key"]]
    assert child["label"] == fact["predicate"] and child["kind"] == "group"
    assert rows["action:1:role:1:1"]["object"] == [0, 3]
    assert rows["action:1:role:1:1"]["parents"] == [rows["action:1"]["key"]]
