"""Validate real retained event_fact publication and the exact writer grammar."""

import json
import os
from pathlib import Path

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import _is_bootstrap_v3_publish_consume_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.bootstrap_graph_builtin import _merge_literal_date_inputs
from memorii.core.semantic_ingestion.source_event_fact_publication import decode_source_event_fact_publication_record_v1


def test_installed_event_fact_checkpoint_reloads_and_rejects_changed_evidence():
    path = os.environ.get("MEMORII_TEST_EVENT_FACT_RECORDS")
    if not path:
        pytest.skip("retained installed event_fact checkpoint is not supplied")
    current = {}
    with Path(path).open() as stream:
        for line in stream:
            rows = tuple(CanonicalMemoryRecord.model_validate_json(json.dumps(row)) for row in json.loads(line)["records"])
            found = next((row for row in rows if row.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                          and "source_event_fact_publication_digest_v1" in row.content), None)
            if found is not None:
                break
            current.update((row.memory_id, row) for row in rows)
        else:
            pytest.fail("installed event_fact publication generation was not retained")
    record, = (row for row in rows if row.source_kind == "semantic_ingestion_source_event_fact_publication_v1")
    publication = decode_source_event_fact_publication_record_v1(record)
    assert _is_bootstrap_v3_publish_consume_write(list(rows), tuple(current.values()))
    assert not _is_bootstrap_v3_publish_consume_write([row for row in rows if row != record], tuple(current.values()))
    changed = record.model_copy(update={"content": {**record.content, "publication_digest": "0" * 64}})
    assert not _is_bootstrap_v3_publish_consume_write([changed if row == record else row for row in rows], tuple(current.values()))
    snapshot = {**current, **{row.memory_id: row for row in rows}}
    store = object.__new__(SemanticIngestionAtomicStore)
    result = store.reload_selected_source_event_fact_publication(recovery_key_digest=publication.recovery_key_digest,
                                                              snapshot_records=snapshot)
    assert result is not None and result[0] == publication
    with pytest.raises(PreplanningStoreError):
        store.reload_selected_source_event_fact_publication(recovery_key_digest=publication.recovery_key_digest,
            snapshot_records={key: value for key, value in snapshot.items() if key != record.memory_id})

    base = publication.request.semantic_reduction_authority.operation_inputs
    selected = publication.overlay.selected_operation_inputs
    merged = _merge_literal_date_inputs(base, selected)
    assert _merge_literal_date_inputs(merged, selected) == merged
    with pytest.raises(ValueError, match="conflicts"):
        _merge_literal_date_inputs(base, (selected[0].model_copy(update={"source_id": "foreign"}),))
