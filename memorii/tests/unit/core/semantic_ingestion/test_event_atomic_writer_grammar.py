"""Controlled atomic grammar over an actual retained V3 publication batch."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import _is_bootstrap_v3_publish_consume_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.source_event_state_publication import (
    SourceEventStatePublicationV1,
    event_state_publication_record,
)

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_event_state_publication",)


def test_event_and_nominal_members_share_the_exact_generation(retained):
    request, _source, _source_record, overlay = retained
    event = SourceEventStatePublicationV1.for_request(request=request, overlay=overlay)
    event_record = event_state_publication_record(event, timestamp=datetime.now(UTC))
    path = Path(os.environ["MEMORII_TEST_NOMINAL_RECORDS"])
    current = {}
    for line in path.open():
        rows = tuple(CanonicalMemoryRecord.model_validate_json(json.dumps(row))
                     for row in json.loads(line)["records"])
        found = next((row for row in rows if row.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                      and row.content.get("state") == "found"
                      and row.content.get("recovery_key_digest") == event.recovery_key_digest), None)
        if found is not None:
            break
        current.update((row.memory_id, row) for row in rows)
    else:
        pytest.fail("captured normalization publication batch is missing")
    prior = tuple(current.values())
    assert _is_bootstrap_v3_publish_consume_write(list(rows), prior)
    tagged = found.model_copy(update={"content": {**found.content, "event_state_publication_digest_v1": event.publication_digest}})
    combined = [tagged if row.memory_id == found.memory_id else row for row in rows] + [event_record]
    assert _is_bootstrap_v3_publish_consume_write(combined, prior)
    assert not _is_bootstrap_v3_publish_consume_write(combined[:-1], prior)
    substituted = event_record.model_copy(update={"content": {**event_record.content, "publication_digest": "0" * 64}})
    assert not _is_bootstrap_v3_publish_consume_write(combined[:-1] + [substituted], prior)

    event_only_index = tagged.model_copy(update={"content": {key: value for key, value in tagged.content.items()
                                                              if key != "nominal_publication_digest_v1"}})
    event_only = [event_only_index if row.memory_id == found.memory_id else row for row in rows
                  if row.source_kind != "semantic_ingestion_nominal_normalization_publication"] + [event_record]
    assert _is_bootstrap_v3_publish_consume_write(event_only, prior)


def test_event_snapshot_recovery_requires_its_exact_same_generation(retained):
    request, _source, _source_record, overlay = retained
    event = SourceEventStatePublicationV1.for_request(request=request, overlay=overlay)
    record = event_state_publication_record(event, timestamp=datetime.now(UTC))
    records = {}
    with Path(os.environ["MEMORII_TEST_NOMINAL_RECORDS"]).open() as stream:
        for line in stream:
            for row in json.loads(line)["records"]:
                item = CanonicalMemoryRecord.model_validate_json(json.dumps(row))
                records[item.memory_id] = item
    index_id = "semantic_ingestion:bootstrap-v3-recovery:" + event.recovery_key_digest
    index = records[index_id]
    records[index_id] = index.model_copy(update={"content": {
        **index.content, "event_state_publication_digest_v1": event.publication_digest,
    }})
    records[record.memory_id] = record
    store = object.__new__(SemanticIngestionAtomicStore)
    loaded = store.reload_selected_event_state_publication(
        recovery_key_digest=event.recovery_key_digest, snapshot_records=records,
    )
    assert loaded is not None and loaded[0] == event
    assert {index_id, record.memory_id}.issubset(loaded[1])
    missing = {key: value for key, value in records.items() if key != record.memory_id}
    with pytest.raises(PreplanningStoreError):
        store.reload_selected_event_state_publication(recovery_key_digest=event.recovery_key_digest,
                                                      snapshot_records=missing)
    orphaned = {**records, index_id: index}
    with pytest.raises(PreplanningStoreError, match="orphaned"):
        store.reload_selected_event_state_publication(recovery_key_digest=event.recovery_key_digest,
                                                      snapshot_records=orphaned)
