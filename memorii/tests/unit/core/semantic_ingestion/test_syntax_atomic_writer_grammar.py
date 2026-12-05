"""Controlled source syntax and mention publications share one generation."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import _is_bootstrap_v3_publish_consume_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.source_mention_publication import mention_publication_record
from memorii.core.semantic_ingestion.source_syntax_publication import syntax_publication_record

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_syntax_publication",)


def test_syntax_and_mentions_share_exact_generation_and_journal(syntax_publication, mention_publication):
    _request, _source, _retained, _overlay, publication, journal = syntax_publication
    mention = mention_publication[4]
    syntax_record = syntax_publication_record(publication, timestamp=datetime.now(UTC))
    mention_record = mention_publication_record(mention, timestamp=datetime.now(UTC))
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
            pytest.fail("captured normalization publication batch is missing")
    field = "luna_recovery_dispatch_progress"
    before = current[found.memory_id]
    current[before.memory_id] = before.model_copy(update={"content": {**before.content, field: journal.model_dump(mode="json")}})
    tagged = found.model_copy(update={"content": {
        **found.content, field: journal.model_dump(mode="json"), "mention_publication_digest_v1": mention.publication_digest,
        "syntax_publication_digest_v1": publication.publication_digest,
    }})
    combined = [tagged if row.memory_id == found.memory_id else row for row in rows] + [mention_record, syntax_record]
    assert _is_bootstrap_v3_publish_consume_write(combined, tuple(current.values()))
    syntax_only_index = tagged.model_copy(update={"content": {
        key: value for key, value in tagged.content.items() if key != "mention_publication_digest_v1"
    }})
    syntax_only = [syntax_only_index if row.memory_id == found.memory_id else row for row in rows] + [syntax_record]
    assert _is_bootstrap_v3_publish_consume_write(syntax_only, tuple(current.values()))
    assert not _is_bootstrap_v3_publish_consume_write(combined[:-1], tuple(current.values()))
    mismatch = tagged.model_copy(update={"content": {**tagged.content, field: before.content[field]}})
    assert not _is_bootstrap_v3_publish_consume_write(
        [mismatch if row.memory_id == found.memory_id else row for row in combined], tuple(current.values()),
    )
    snapshot = dict(current)
    snapshot.update((row.memory_id, row) for row in combined)
    store = object.__new__(SemanticIngestionAtomicStore)
    loaded = store.reload_selected_syntax_publication(recovery_key_digest=publication.recovery_key_digest,
                                                      snapshot_records=snapshot)
    assert loaded is not None and loaded[0] == publication
    assert {found.memory_id, syntax_record.memory_id}.issubset(loaded[1])
    with pytest.raises(PreplanningStoreError):
        store.reload_selected_syntax_publication(recovery_key_digest=publication.recovery_key_digest,
            snapshot_records={key: value for key, value in snapshot.items() if key != syntax_record.memory_id})
