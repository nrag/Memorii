"""Analyzer captures are shared only inside an exact host-owned phase."""

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from hashlib import sha256
from threading import Thread
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_analysis_phase import phase_raw_analysis, source_analysis_phase
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3Lanes
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _analysis


def _request():
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(source_id="source:literal-clause", source_text=text,
                                                       source_digest=sha256(text.encode()).hexdigest())
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    ).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    return material.linguistic_request(request, "stanza")


def _lane(monkeypatch):
    text = "Lina repaired Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    analysis, _ = _analysis(text, words)
    calls = []

    def analyze(_self, _request, *, kind, raw_receiver=None):
        calls.append((kind, raw_receiver is not None))
        if raw_receiver is not None:
            raw_receiver(analysis)
        return analysis

    monkeypatch.setattr(SourceLiteralV3Lanes, "_real_analysis", analyze)
    return object.__new__(SourceLiteralV3Lanes), calls


def test_capabilities_rewrap_one_raw_capture_and_phases_are_independent(monkeypatch):
    lane, calls = _lane(monkeypatch)
    request = _request()
    with source_analysis_phase():
        first, raw_first = lane.stanza_with_raw(request, selection_digest="a" * 64)
        second, raw_second = lane.stanza_with_raw(request, selection_digest="b" * 64)
        assert first == second and raw_first.analysis == raw_second.analysis
        assert raw_first.selection_digest != raw_second.selection_digest
        assert len(calls) == 1
        with source_analysis_phase():
            lane.stanza_with_raw(request, selection_digest="a" * 64)
            assert len(calls) == 2
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        assert len(calls) == 2
    with source_analysis_phase():
        lane.stanza_with_raw(request, selection_digest="a" * 64)
    assert len(calls) == 3


def test_request_substitution_foreign_lane_and_plain_calls_do_not_reuse(monkeypatch):
    lane, calls = _lane(monkeypatch)
    request = _request()
    with source_analysis_phase():
        lane.stanza(request)
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        bad = request.model_copy(update={"request_digest": "0" * 64})
        with pytest.raises(ValueError):
            lane.stanza_with_raw(bad, selection_digest="a" * 64)
        lane.spacy_with_raw(request, selection_digest="a" * 64)
        other = object.__new__(SourceLiteralV3Lanes)
        other.stanza_with_raw(request, selection_digest="a" * 64)
        lane.stanza(request)
    assert calls == [("stanza", False), ("stanza", True), ("spacy", True), ("stanza", True), ("stanza", False)]


def test_propagated_context_cannot_share_capture_with_another_thread(monkeypatch):
    lane, calls = _lane(monkeypatch)
    request = _request()
    with source_analysis_phase():
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        context = copy_context()
        thread = Thread(target=lambda: context.run(lane.stanza_with_raw, request, selection_digest="b" * 64))
        thread.start()
        thread.join()
        lane.stanza_with_raw(request, selection_digest="a" * 64)
    assert len(calls) == 2


def test_copied_context_cannot_resume_an_exited_phase(monkeypatch):
    lane, calls = _lane(monkeypatch)
    request = _request()
    with source_analysis_phase():
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        context = copy_context()
    context.run(lane.stanza_with_raw, request, selection_digest="a" * 64)
    context.run(lane.stanza_with_raw, request, selection_digest="a" * 64)
    assert len(calls) == 3


def test_child_async_task_does_not_reuse_parent_phase(monkeypatch):
    lane, calls = _lane(monkeypatch)
    request = _request()

    async def child():
        lane.stanza_with_raw(request, selection_digest="a" * 64)

    async def run():
        with source_analysis_phase():
            lane.stanza_with_raw(request, selection_digest="a" * 64)
            await asyncio.create_task(child())
            lane.stanza_with_raw(request, selection_digest="a" * 64)

    asyncio.run(run())
    assert len(calls) == 2


def test_unavailable_analysis_is_never_cached(monkeypatch):
    lane, calls = _lane(monkeypatch)
    request = _request()

    def unavailable(_self, _request, *, kind, raw_receiver=None):
        calls.append(kind)
        return None

    monkeypatch.setattr(SourceLiteralV3Lanes, "_real_analysis", unavailable)
    with source_analysis_phase():
        assert lane.stanza_with_raw(request, selection_digest="a" * 64) == (None, None)
        assert lane.stanza_with_raw(request, selection_digest="a" * 64) == (None, None)
    assert calls == ["stanza", "stanza"]


def test_partial_raw_analysis_is_not_cached_as_a_complete_result():
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    complete, _ = _analysis("Lina repaired Orion.", words)
    partial = type(complete).create(**{**complete.model_dump(mode="python", exclude={"analysis_digest"}),
                                       "status": "partial", "diagnostics": ("incomplete",)})
    request = _request()
    lane_owner = object()
    calls = []

    def capture():
        calls.append(1)
        return complete, partial if len(calls) == 1 else complete

    with source_analysis_phase():
        assert phase_raw_analysis(lane_owner=lane_owner, lane="stanza", request=request, capture=capture)[1] == partial
        assert phase_raw_analysis(lane_owner=lane_owner, lane="stanza", request=request, capture=capture)[1] == complete
        assert phase_raw_analysis(lane_owner=lane_owner, lane="stanza", request=request, capture=capture)[1] == complete
    assert len(calls) == 2


def test_writer_preflight_gets_a_fresh_capture_and_restores_outer_phase(monkeypatch):
    from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore

    lane, calls = _lane(monkeypatch)
    request = _request()
    store = object.__new__(SemanticIngestionAtomicStore)
    store._selected_sidecar_proof = ContextVar("test_phase_preflight", default=None)
    @contextmanager
    def partial_preflight():
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        yield

    store.partial_snapshot_preflight = partial_preflight
    store._nominal_source_snapshot = lambda _fence: (object(), ())
    store._selected_sidecar_request_basis = lambda _request: b"basis"
    store._selected_sidecar_overlay_bytes = lambda _publications: (b"overlay",)

    def verify(**_kwargs):
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        lane.stanza_with_raw(request, selection_digest="b" * 64)

    store._verify_selected_sidecars = verify
    with source_analysis_phase():
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        assert len(calls) == 1
        with store.selected_sidecar_preflight(SimpleNamespace(operation_fence_binding=object()),
                                              mention_publication=object()):
            assert len(calls) == 2
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        assert len(calls) == 2
    assert store._selected_sidecar_proof.get() is None


def test_each_protected_read_starts_a_fresh_phase_even_inside_an_outer_scope(monkeypatch):
    from memorii.core.provider.service import ProviderMemoryService

    lane, calls = _lane(monkeypatch)
    request = _request()

    def ingress(_value):
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        lane.stanza_with_raw(request, selection_digest="b" * 64)
        return None

    service = SimpleNamespace(_scoped_read_authority=None, _resolve_catalog_read_ingress=ingress,
                              _bootstrap_profile=None, _catalog_read_suppression_view=None)
    reads = (ProviderMemoryService.read_open_graph, ProviderMemoryService.read_source_event_states,
             ProviderMemoryService.read_source_mentions, ProviderMemoryService.read_source_syntax)
    with source_analysis_phase():
        lane.stanza_with_raw(request, selection_digest="a" * 64)
        for read in reads:
            read(service, object())
            read(service, object())
        lane.stanza_with_raw(request, selection_digest="a" * 64)
    # The outer capture is reused only by the outer phase. Each of the eight
    # reads has its own cache and therefore performs exactly one new capture.
    assert len(calls) == 9
