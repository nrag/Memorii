"""Validate a retained installed date checkpoint and its writer grammar."""

import json
import os
from pathlib import Path

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import _is_bootstrap_v3_publish_consume_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.source_literal_date_overlay_v2 import (
    decode_source_literal_date_publication_record_v2,
)


def test_installed_date_v2_checkpoint_reloads_exact_publication():
    path = os.environ.get("MEMORII_TEST_DATE_V2_RECORDS")
    if not path:
        pytest.skip("retained installed date checkpoint is not supplied")
    current = {}
    with Path(path).open() as stream:
        for line in stream:
            rows = tuple(CanonicalMemoryRecord.model_validate_json(json.dumps(row)) for row in json.loads(line)["records"])
            found = next((row for row in rows if row.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                          and "literal_date_publication_digest_v2" in row.content), None)
            if found is not None:
                break
            current.update((row.memory_id, row) for row in rows)
        else:
            pytest.fail("installed date publication generation was not retained")
    publication_record, = (row for row in rows if row.source_kind == "semantic_ingestion_literal_date_publication_v2")
    publication = decode_source_literal_date_publication_record_v2(publication_record)
    assert _is_bootstrap_v3_publish_consume_write(list(rows), tuple(current.values()))
    assert not _is_bootstrap_v3_publish_consume_write([row for row in rows if row != publication_record], tuple(current.values()))
    conflicting = found.model_copy(update={"content": {**found.content, "literal_date_publication_digest_v1": "0" * 64}})
    assert not _is_bootstrap_v3_publish_consume_write([conflicting if row == found else row for row in rows],
                                                      tuple(current.values()))
    snapshot = {**current, **{row.memory_id: row for row in rows}}
    store = object.__new__(SemanticIngestionAtomicStore)
    recovered = store.reload_selected_literal_date_publication(recovery_key_digest=publication.recovery_key_digest,
                                                                snapshot_records=snapshot)
    assert recovered is not None and recovered[0] == publication
    assert {found.memory_id, publication_record.memory_id}.issubset(recovered[1])
    with pytest.raises(PreplanningStoreError):
        store.reload_selected_literal_date_publication(recovery_key_digest=publication.recovery_key_digest,
            snapshot_records={key: value for key, value in snapshot.items() if key != publication_record.memory_id})
