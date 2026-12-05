"""Graph identity allocation must use requalified selected operation inputs."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.bootstrap_graph_builtin import _selected_graph_operation_inputs
from memorii.core.semantic_ingestion.source_event_fact_publication import decode_source_event_fact_publication_record_v1


def test_retained_event_operations_are_reloaded_before_graph_allocation():
    path = os.environ.get("MEMORII_TEST_EVENT_FACT_RECORDS")
    if not path:
        pytest.skip("retained event-fact checkpoint not supplied")
    with Path(path).open() as stream:
        record = next(CanonicalMemoryRecord.model_validate_json(json.dumps(row)) for line in stream
                      for row in json.loads(line)["records"]
                      if row.get("source_kind") == "semantic_ingestion_source_event_fact_publication_v1")
    publication = decode_source_event_fact_publication_record_v1(record)
    base = publication.request.semantic_reduction_authority.operation_inputs
    selected = publication.overlay.selected_operation_inputs
    assert len(base) == len(selected) == 2
    assert all(item.planning_construction_authority is None for item in base)
    assert all(item.planning_construction_authority is not None for item in selected)
    seen = []

    def reload(*, recovery_key_digest):
        seen.append(recovery_key_digest)
        return selected

    store = SimpleNamespace(reload_selected_source_event_fact_operation_inputs=reload)
    result = _selected_graph_operation_inputs(atomic_store=store,
        recovery_key_digest=publication.recovery_key_digest, base=base)
    assert result == selected and seen == [publication.recovery_key_digest]
    conflicting = selected[0].model_copy(update={"source_id": "foreign"})
    store.reload_selected_source_nominal_date_operation_inputs = lambda **_: (conflicting,)
    with pytest.raises(ValueError, match="conflicts"):
        _selected_graph_operation_inputs(atomic_store=store,
            recovery_key_digest=publication.recovery_key_digest, base=base)
