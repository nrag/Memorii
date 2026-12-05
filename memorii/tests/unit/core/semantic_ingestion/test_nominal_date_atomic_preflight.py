"""The nominal-date publication joins the existing source-bound checkpoint proof."""

from contextlib import nullcontext
from contextvars import ContextVar

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.semantic_ingestion.source_nominal_date_publication import SourceNominalDatePublicationV1

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_event_state_publication",)


def test_nominal_date_preflight_rejects_changed_core_and_selection(retained, monkeypatch):
    request, source, source_record, overlay = retained
    # Structural test only: independent event qualification is exercised by installed fixtures.
    publication = SourceNominalDatePublicationV1.model_construct(overlay=overlay)
    monkeypatch.setattr(SourceNominalDatePublicationV1, "require_request", lambda self, value: None)
    store = object.__new__(SemanticIngestionAtomicStore)
    store._selected_sidecar_proof = ContextVar("nominal_date_preflight_test", default=None)
    store.partial_snapshot_preflight = lambda: nullcontext(None)
    store._nominal_source_snapshot = lambda _fence: (source, (source_record,))
    state = {"current": True, "verified": 0, "writes": 0}

    def verify(**kwargs):
        assert kwargs["request"] == request and kwargs["publications"][7] is publication
        state["verified"] += 1

    def current():
        if not state["current"]:
            raise PreplanningStoreError("nominal date selection changed")

    def write(*_args, **kwargs):
        assert kwargs["source_nominal_date_publication"] is publication
        state["writes"] += 1
        return ()

    store._verify_selected_sidecars = verify
    store._require_current_source_nominal_date_selection = current
    store._recover_exact_generation_if_current = lambda _request: None
    store._require_current_generation_authority = lambda _request: None
    store._publish_generation = write
    with store.selected_sidecar_preflight(request, source_nominal_date_publication=publication):
        assert store.checkpoint_source_progress(request, source_nominal_date_publication=publication) == ()
        assert state["verified"] == 1 and state["writes"] == 1
        changed = request.model_copy(update={"expected_operation_generation": request.expected_operation_generation + 1})
        with pytest.raises(PreplanningStoreError, match="does not match"):
            store.checkpoint_source_progress(changed, source_nominal_date_publication=publication)
        state["current"] = False
        with pytest.raises(PreplanningStoreError, match="selection changed"):
            store.checkpoint_source_progress(request, source_nominal_date_publication=publication)
    assert store._selected_sidecar_proof.get() is None
