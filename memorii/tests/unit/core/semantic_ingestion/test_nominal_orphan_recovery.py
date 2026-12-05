"""A retained nominal sidecar cannot be ignored as legacy normalization."""

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError
from tests.unit.core.semantic_ingestion.test_bootstrap_v3_recovery_reopen import (
    _atlas_owner_proposal,
    _service,
    _sync,
)
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import _v3_normalization_host_builder


def test_found_generation_rejects_orphaned_nominal_record(tmp_path, monkeypatch):
    builder, _ = _v3_normalization_host_builder(proposal=_atlas_owner_proposal())
    service = _service(storage=tmp_path / "plane", builder=builder)
    _sync(service)
    plane = service._memory_plane
    index, = plane.list_records(source_kind="semantic_ingestion_bootstrap_v3_recovery_index")
    key = index.content["recovery_key_digest"]
    store = service._semantic_atomic_store
    assert store.recover_bootstrap_v3_source_normalization(recovery_key_digest=key) is not None
    original_get = plane.get_record
    orphan_id = "semantic_ingestion:nominal-publication:" + key
    monkeypatch.setattr(plane, "get_record", lambda memory_id: index if memory_id == orphan_id else original_get(memory_id))
    with pytest.raises(PreplanningStoreError, match="recovery index is corrupt"):
        store.recover_bootstrap_v3_source_normalization(recovery_key_digest=key)
