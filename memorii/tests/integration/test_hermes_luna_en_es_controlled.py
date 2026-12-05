"""Two source-exact English/Spanish primary-path checks with a controlled SDK."""
from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_only_graph import candidate_graph_view
from memorii.core.semantic_ingestion.stanza_only_luna_transport import StanzaOnlyLunaTransport
from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadRequest, StanzaOnlyReadResult
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1, StanzaOnlyRuntime
from memorii.integrations.hermes_local_authority import authorize_local_level2, select_local_stanza_only_profile
from tests.integration.test_hermes_nominal_capability_installed import _copy
from tests.unit.core.semantic_ingestion.test_stanza_only_runtime import Journal, _extractor

CASES = (
    ("en", "The owner of the Saffron Quay project is Tessa Park.", "owner"),
    ("es", "La responsable del proyecto Saffron Quay es Tessa Park.", "responsable"),
)


def _response(text, anchor):
    return {"entities": [
        {"id": 1, "type": "project", "quote": "Saffron Quay", "occurrence": 1,
         "state": "none", "state_anchor": None, "state_evidence": None},
        {"id": 2, "type": "person", "quote": "Tessa Park", "occurrence": 1,
         "state": "none", "state_anchor": None, "state_evidence": None}],
        "relationships": [{"predicate": "owner", "subject_id": 1, "object_id": 2,
            "evidence": text.removesuffix("."), "anchor": anchor, "polarity": "positive",
            "commitment": "asserted", "attributed_to_id": None}],
        "action_states": [], "corrections": [], "retractions": []}


def _sdk(text, anchor, calls):
    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="completed", model="controlled-model", output=[],
                               output_text=json.dumps(_response(text, anchor)))
    return lambda **_kwargs: SimpleNamespace(responses=SimpleNamespace(create=create))


def _assert_graph(graph, text, calls):
    assert len(calls) == 1 and calls[0]["input"][-1]["content"][0]["text"] == text
    assert graph is not None and graph.status == "unverified"
    assert [node.text for node in graph.nodes] == ["Saffron Quay", "Tessa Park"]
    edge, = graph.edges
    assert (edge.predicate, edge.subject_id, edge.object.entity_ref) == ("owner", "entity:1", "entity:2")
    assert edge.citation.quote == text.removesuffix(".") and edge.citation.start == 0


@pytest.mark.parametrize("language,text,anchor", CASES)
def test_controlled_luna_direct_class(language, text, anchor):
    calls = []
    transport = StanzaOnlyLunaTransport(model="controlled-model", is_authorized=lambda _request: True,
        credential_resolver=lambda: "controlled-test-only", sdk_factory=_sdk(text, anchor, calls))
    runtime = StanzaOnlyRuntime(extractor=_extractor([]), manifests={"en": ("c" * 64, "b" * 64)},
        selection_digest="a" * 64, is_authorized=lambda _request: True, dispatch=transport)
    request = StanzaOnlyRequestV1.for_source(source_id="source", source_digest="d" * 64,
        source_text=text, language=language, selection_digest="a" * 64)
    result = runtime.extract(request=request, source_text=text, journal=Journal())
    assert result is not None and result.candidate is not None and result.origin == "luna"
    assert (result.attempts_lower_bound, result.attempts_upper_bound) == (1, 1)
    graph = candidate_graph_view(StanzaOnlyReadResult(status="ok", candidate=result.candidate,
        provider_attempts_lower_bound=1, provider_attempts_upper_bound=1)).graph
    _assert_graph(graph, text, calls)


@pytest.mark.parametrize("language,text,anchor", CASES)
def test_controlled_luna_installed_hermes(language, text, anchor, tmp_path, monkeypatch):
    required = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline Stanza and language detector assets are required")
    if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
        import sysconfig
        roots = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
        for name in ("memorii", "memorii.integrations.hermes_factory", "memorii.core.provider.service",
                     "memorii.core.semantic_ingestion.stanza_only_luna_transport"):
            origin = Path(import_module(name).__file__).resolve()
            assert any(root in origin.parents for root in roots), f"{name} is not an installed-wheel import"
    authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "stanza-only-assets"
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_root = Path(os.environ["MEMORII_TEST_STANZA_ASSETS"])
    stanza_files = tuple(_copy(stanza_root / name, root, name) for name, _ in inventory.files)
    detector = _copy(Path(os.environ["MEMORII_TEST_OPEN_DETECTOR"]), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(language="en", analyzer_id=inventory.analyzer_id,
        library_version=inventory.library_version, adapter_version=inventory.adapter_version,
        distribution_wheel_sha256=inventory.distribution_wheel_sha256, processors=inventory.processor_configuration,
        assets=stanza_files)
    select_local_stanza_only_profile(hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        stanza_packs=(stanza,))
    calls = []
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=_sdk(text, anchor, calls), OpenAIError=Exception))
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:controlled",
        user_id="user:controlled", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        receipt = runtime.sync_completed_turn(user_content=text, assistant_content="Understood.", messages=[
            {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=600)
        result = runtime.read_stanza_only_graph(request=StanzaOnlyReadRequest(source_id=receipt.source_id),
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and (result.provider_attempts_lower_bound, result.provider_attempts_upper_bound) == (1, 1)
        _assert_graph(result.graph, text, calls)
    finally:
        runtime.close(timeout=10)
