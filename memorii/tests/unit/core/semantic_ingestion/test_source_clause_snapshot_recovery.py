"""The selected clause sidecar must belong to the exact retained generation."""

from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import (
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    _bootstrap_v3_recovery_id,
    _generation_manifest_id,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion import source_clause_overlay
from memorii.domain.enums import CommitStatus, MemoryDomain


def test_clause_snapshot_recovery_requires_selected_generation(monkeypatch):
    key = "a" * 64
    record_id = "semantic_ingestion:source-clause-publication-v1:" + key

    def record(memory_id, *, content=None):
        return CanonicalMemoryRecord(memory_id=memory_id, domain=MemoryDomain.EXECUTION,
                                     text="", status=CommitStatus.COMMITTED, content=content or {})

    index = record(_bootstrap_v3_recovery_id(key), content={
        "source_clause_publication_digest_v1": "b" * 64, "namespace_id": "namespace",
    })
    publication_record = record(record_id)
    manifest = record(_generation_manifest_id("namespace", 1))
    snapshot = {row.memory_id: row for row in (index, publication_record, manifest)}
    publication = SimpleNamespace(publication_digest="b" * 64)
    monkeypatch.setattr(source_clause_overlay, "decode_source_clause_publication_record_v1", lambda _: publication)
    store = object.__new__(SemanticIngestionAtomicStore)
    store.recover_bootstrap_v3_source_normalization = lambda **_kwargs: (1, "request", "result", ())
    found = store.reload_selected_source_clause_publication(recovery_key_digest=key, snapshot_records=snapshot)
    assert found is not None and found[0] is publication
    assert set(found[1]) == set(snapshot)
    with pytest.raises(PreplanningStoreError, match="unavailable"):
        store.reload_selected_source_clause_publication(recovery_key_digest=key,
            snapshot_records={key: value for key, value in snapshot.items() if key != record_id})
    bare = index.model_copy(update={"content": {"namespace_id": "namespace"}})
    with pytest.raises(PreplanningStoreError, match="orphaned"):
        store.reload_selected_source_clause_publication(recovery_key_digest=key,
            snapshot_records={**snapshot, index.memory_id: bare})
