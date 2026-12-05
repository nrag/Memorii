"""Versioned date evidence cannot be silently substituted at recovery."""

from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import (
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    _bootstrap_v3_recovery_id,
    _generation_manifest_id,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion import source_literal_date_overlay, source_literal_date_overlay_v2
from memorii.domain.enums import CommitStatus, MemoryDomain


@pytest.mark.parametrize("version", (1, 2))
def test_selected_date_recovery_uses_only_the_selected_version(monkeypatch, version):
    key = "a" * 64
    marker = f"literal_date_publication_digest_v{version}"
    prefix = "semantic_ingestion:literal-date-publication:" if version == 1 else "semantic_ingestion:literal-date-publication-v2:"

    def record(memory_id, *, content=None):
        return CanonicalMemoryRecord(memory_id=memory_id, domain=MemoryDomain.EXECUTION,
                                     text="", status=CommitStatus.COMMITTED, content=content or {})

    index = record(_bootstrap_v3_recovery_id(key), content={marker: "b" * 64, "namespace_id": "namespace"})
    publication_record = record(prefix + key)
    manifest = record(_generation_manifest_id("namespace", 1))
    snapshot = {row.memory_id: row for row in (index, publication_record, manifest)}
    publication = SimpleNamespace(publication_digest="b" * 64)
    module = source_literal_date_overlay if version == 1 else source_literal_date_overlay_v2
    decoder = "decode_source_literal_date_publication_record" + ("_v2" if version == 2 else "")
    monkeypatch.setattr(module, decoder, lambda value: publication if value == publication_record else None)
    store = object.__new__(SemanticIngestionAtomicStore)
    store.recover_bootstrap_v3_source_normalization = lambda **_kwargs: (1, "request", "result", ())
    found = store.reload_selected_literal_date_publication(recovery_key_digest=key, snapshot_records=snapshot)
    assert found is not None and found[0] is publication
    assert set(found[1]) == set(snapshot)

    with pytest.raises(PreplanningStoreError, match="unavailable"):
        store.reload_selected_literal_date_publication(recovery_key_digest=key, snapshot_records={
            k: v for k, v in snapshot.items() if k != publication_record.memory_id
        })
    conflicting = index.model_copy(update={"content": {**index.content,
        f"literal_date_publication_digest_v{3 - version}": "c" * 64}})
    with pytest.raises(PreplanningStoreError, match="conflict"):
        store.reload_selected_literal_date_publication(recovery_key_digest=key, snapshot_records={
            **snapshot, index.memory_id: conflicting,
        })
