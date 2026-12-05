"""Controlled V2 source-event publication joins the exact retained journal."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.memory_evolution.atomic_store import (
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    _control_from_record,
    _generation_manifest_record,
    _generation_member_record,
)
from memorii.core.memory_evolution.writer_admission import _is_bootstrap_v3_publish_consume_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.source_event_state_publication_v2 import event_state_publication_record_v2

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_event_publication_v2",)


def test_v2_event_publication_joins_generation_and_full_journal(event_mention_publication):
    request, _source, _source_record, _overlay, publication, journal = event_mention_publication
    current = {}
    with Path(os.environ["MEMORII_TEST_NOMINAL_RECORDS"]).open() as stream:
        for line in stream:
            rows = tuple(CanonicalMemoryRecord.model_validate_json(json.dumps(row)) for row in json.loads(line)["records"])
            found = next((row for row in rows if row.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                          and row.content.get("state") == "found"
                          and row.content.get("recovery_key_digest") == publication.recovery_key_digest), None)
            if found is not None:
                break
            current.update((row.memory_id, row) for row in rows)
        else:
            pytest.fail("captured normalization generation is missing")
    before = current[found.memory_id]
    progress = journal.model_dump(mode="json")
    current[before.memory_id] = before.model_copy(update={"content": {**before.content,
        "luna_recovery_dispatch_progress": progress}})
    control_record, = (row for row in rows if row.content.get("semantic_ingestion_kind") == "preplanning_operation_control")
    control = _control_from_record(control_record)
    generation = publication.publication_generation
    now = datetime.now(UTC)
    members = tuple(_generation_member_record(control, generation, member, now) for member in request.members)
    manifest = _generation_manifest_record(control, generation, request, now)
    tagged = found.model_copy(update={"content": {**{key: value for key, value in found.content.items()
        if key != "nominal_publication_digest_v1"}, "atomic_request_digest": request.request_digest,
        "result_digest": request.source_normalization_result.result_digest,
        "luna_recovery_dispatch_progress": progress, "event_state_publication_digest_v2": publication.publication_digest}})
    event_record = event_state_publication_record_v2(publication, timestamp=now)
    batch = [control_record, tagged, manifest, *members, event_record]
    assert _is_bootstrap_v3_publish_consume_write(batch, tuple(current.values()))
    assert not _is_bootstrap_v3_publish_consume_write(batch[:-1], tuple(current.values()))
    changed = tagged.model_copy(update={"content": {**tagged.content, "luna_recovery_dispatch_progress": {}}})
    assert not _is_bootstrap_v3_publish_consume_write([control_record, changed, manifest, *members, event_record], tuple(current.values()))
    conflicting = tagged.model_copy(update={"content": {**tagged.content, "event_state_publication_digest_v1": "a" * 64}})
    assert not _is_bootstrap_v3_publish_consume_write([control_record, conflicting, manifest, *members, event_record], tuple(current.values()))

    snapshot = {**current, **{row.memory_id: row for row in batch}}
    store = object.__new__(SemanticIngestionAtomicStore)
    loaded = store.reload_selected_event_state_publication(recovery_key_digest=publication.recovery_key_digest,
                                                            snapshot_records=snapshot)
    assert loaded is not None and loaded[0] == publication
    with pytest.raises(PreplanningStoreError):
        store.reload_selected_event_state_publication(recovery_key_digest=publication.recovery_key_digest,
            snapshot_records={key: value for key, value in snapshot.items() if key != event_record.memory_id})
