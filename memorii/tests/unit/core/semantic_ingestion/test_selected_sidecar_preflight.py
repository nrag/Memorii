"""A renewed checkpoint may reuse only its host-verified source evidence."""

from contextlib import nullcontext
from contextvars import ContextVar
from datetime import timedelta

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_mention_publication",)


def test_preflight_reuses_only_exact_source_writer_core_and_selection(mention_publication):
    request, source, source_record, _overlay, publication, _journal = mention_publication
    store = object.__new__(SemanticIngestionAtomicStore)
    store._selected_sidecar_proof = ContextVar("test_selected_sidecar_proof", default=None)
    store.partial_snapshot_preflight = lambda: nullcontext(None)
    state = {"record": source_record, "current": True, "verifications": 0, "writes": 0}
    store._nominal_source_snapshot = lambda _fence: (source, (state["record"],))

    def verify(**kwargs):
        assert kwargs["request"] == request and kwargs["publications"][2] == publication
        state["verifications"] += 1

    def current():
        if not state["current"]:
            raise PreplanningStoreError("selection changed")

    def write(*_args, **_kwargs):
        state["writes"] += 1
        return ()

    store._verify_selected_sidecars = verify
    store._require_current_mention_selection = current
    store._recover_exact_generation_if_current = lambda _request: None
    store._require_current_generation_authority = lambda _request: None
    store._publish_generation = write
    with store.selected_sidecar_preflight(request, mention_publication=publication):
        assert state["verifications"] == 1
        assert store._checkpoint_selected_nominal_source(request, None, None, publication) == ()
        assert state["verifications"] == 1 and state["writes"] == 1
        altered_request = request.model_copy(update={"expected_operation_generation": request.expected_operation_generation + 1})
        with pytest.raises(PreplanningStoreError, match="does not match"):
            store._checkpoint_selected_nominal_source(altered_request, None, None, publication)
        altered_writer = request.writer_commit_binding.model_copy(update={
            "expected_writer_epoch": request.writer_commit_binding.expected_writer_epoch + 1,
        })
        with pytest.raises(PreplanningStoreError, match="does not match"):
            store._checkpoint_selected_nominal_source(request.model_copy(update={"writer_commit_binding": altered_writer}),
                                                       None, None, publication)
        renewed_shape = request.model_copy(update={
            "bootstrap_recovery_claim": request.bootstrap_recovery_claim.model_copy(update={
                "renewal_count": request.bootstrap_recovery_claim.renewal_count + 1,
            }),
            "operation_lease_binding": request.operation_lease_binding.model_copy(update={
                "lease_expires_at": request.operation_lease_binding.lease_expires_at + timedelta(seconds=1),
            }),
            "request_digest": "0" * 64,
        })
        assert store._selected_sidecar_request_basis(renewed_shape) == store._selected_sidecar_request_basis(request)
        foreign_lease = request.operation_lease_binding.model_copy(update={
            "execution_token": request.operation_lease_binding.execution_token + "-other",
        })
        with pytest.raises(PreplanningStoreError, match="does not match"):
            store._checkpoint_selected_nominal_source(request.model_copy(update={"operation_lease_binding": foreign_lease}),
                                                       None, None, publication)
        state["record"] = source_record.model_copy(update={"text": source_record.text + " changed"})
        with pytest.raises(PreplanningStoreError, match="does not match"):
            store._checkpoint_selected_nominal_source(request, None, None, publication)
        state["record"] = source_record
        state["current"] = False
        with pytest.raises(PreplanningStoreError, match="selection changed"):
            store._checkpoint_selected_nominal_source(request, None, None, publication)
    assert store._selected_sidecar_proof.get() is None
