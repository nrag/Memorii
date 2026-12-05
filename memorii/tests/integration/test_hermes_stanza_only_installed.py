"""Installed Hermes path with controlled Luna failures and real Stanza assets."""
from __future__ import annotations

import json
import os
import sys
import sysconfig
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_only_publication import decode_stanza_only_publication_record
from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadRequest
from memorii.integrations.hermes_local_authority import authorize_local_level2, select_local_stanza_only_profile
from tests.integration.test_hermes_nominal_capability_installed import _copy


@pytest.mark.parametrize("mode", ("primary", "fallback"))
@pytest.mark.parametrize("capture_first", (False, True))
def test_installed_stanza_fallback_is_readable_after_reopen(tmp_path, monkeypatch, mode, capture_first):
    required = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline Stanza and language detector assets are required")
    if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
        roots = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
        for name in ("memorii", "memorii.integrations.hermes_factory", "memorii.core.provider.service",
                     "memorii.core.semantic_ingestion.stanza_only_execution",
                     "memorii.core.semantic_ingestion.stanza_only_luna_transport"):
            origin = Path(import_module(name).__file__).resolve()
            assert any(root in origin.parents for root in roots), f"{name} was not imported from site-packages: {origin}"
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
    def create(**kwargs):
        calls.append(kwargs)
        if mode == "fallback":
            return SimpleNamespace(status="failed", model="controlled-model", output=[], output_text="")
        response = {"entities": [
            {"id": 1, "type": "person", "quote": "Lina", "occurrence": 1, "state": "none",
             "state_anchor": None, "state_evidence": None},
            {"id": 2, "type": "archive", "quote": "Orion", "occurrence": 1, "state": "none",
             "state_anchor": None, "state_evidence": None}],
            "relationships": [{"predicate": "tends celestial archives", "subject_id": 1, "object_id": 2,
                "evidence": "Lina curates Orion.", "anchor": "curates", "polarity": "positive",
                "commitment": "asserted", "attributed_to_id": None}],
            "action_states": [], "corrections": [], "retractions": []}
        return SimpleNamespace(status="completed", model="controlled-model", output=[], output_text=json.dumps(response))
    def factory(**_kwargs):
        return SimpleNamespace(responses=SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=factory, OpenAIError=Exception))
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:stanza",
        user_id="user:stanza", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        now = datetime.now(UTC)
        messages = [
            {"role": "user", "content": "Lina curates Orion.", "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}]
        if capture_first:
            receipt = runtime.capture_user_turn(session_id=context.session_id, turn_ordinal=1,
                message="Lina curates Orion.", authenticated_author_id=binding.absent_author_id, received_at=now)
            assert runtime.complete_captured_turn(user_content="Lina curates Orion.", assistant_content="Understood.",
                messages=messages, session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
                received_at=now)
        else:
            receipt = runtime.sync_completed_turn(user_content="Lina curates Orion.", assistant_content="Understood.",
                messages=messages, session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
                received_at=now)
        runtime.wait_for_idle(timeout=600)
        assert len(calls) == (1 if mode == "primary" else 3)
        request = StanzaOnlyReadRequest(source_id=receipt.source_id)
        result = runtime.read_stanza_only_candidates(request=request, session_id=context.session_id,
            authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and result.candidate is not None
        records = binding.service._memory_plane.list_records(source_kind="semantic_ingestion_stanza_only_publication")
        assert len(records) == 1
        publication = decode_stanza_only_publication_record(records[0])
        assert publication.candidate is not None and publication.candidate.origin == ("luna" if mode == "primary" else "stanza")
        assert publication.progress.dispatches == (("accepted",) if mode == "primary" else ("retryable_failure",) * 3)
        if mode == "primary":
            assert publication.candidate.proposal.facts[0].predicate_id == "tends celestial archives"
        assert result.status == "ok" and result.candidate == publication.candidate
        assert result.candidate.semantic_status == "unverified"
        graph_result = runtime.read_stanza_only_graph(request=request, session_id=context.session_id,
            authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
        assert graph_result.status == "ok" and graph_result.graph is not None
        assert graph_result.graph.status == "unverified"
        if mode == "primary":
            edge, = graph_result.graph.edges
            assert (edge.subject_id, edge.object.entity_ref, edge.predicate) == (
                "entity:1", "entity:2", "tends celestial archives")
            assert edge.citation.quote == "Lina curates Orion." and edge.status == "unverified"
        denied = runtime.read_stanza_only_candidates(request=request, session_id=context.session_id,
            authenticated_author_id="foreign-author", now=datetime.now(UTC))
        assert denied.status == "unavailable"
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, enable_ontology_observer=False)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        read = reopened.completed_turn_runtime.read_stanza_only_candidates(request=request, session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert read.status == "ok" and read.candidate == publication.candidate
        graph = reopened.completed_turn_runtime.read_stanza_only_graph(request=request, session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert graph.status == "ok" and graph.graph == graph_result.graph
        assert len(calls) == (1 if mode == "primary" else 3)
    finally:
        reopened.completed_turn_runtime.close(timeout=10)
