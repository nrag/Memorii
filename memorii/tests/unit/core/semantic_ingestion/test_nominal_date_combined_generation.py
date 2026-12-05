"""Controlled grammar and merge for multiple selected sidecars in one CAS.

The nominal date decoder is stubbed; selected source evidence requires separate
real-analyzer and installed commit/read tests.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.writer_admission import _is_bootstrap_v3_publish_consume_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion import (
    source_clause_overlay,
    source_event_fact_publication,
    source_literal_date_overlay_v2,
    source_nominal_date_publication,
)
from memorii.core.semantic_ingestion.bootstrap_graph_builtin import _merge_literal_date_inputs
from memorii.core.semantic_ingestion.contracts import BootstrapNativePlanningConstructionAuthorityV3
from memorii.domain.enums import CommitStatus, MemoryDomain

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_event_state_publication",)


def test_nominal_date_sidecar_shares_generation_and_denies_missing_or_foreign_evidence(retained, monkeypatch):
    request, _source, _source_record, _overlay = retained
    current = {}
    with Path(os.environ["MEMORII_TEST_NOMINAL_RECORDS"]).open() as stream:
        for line in stream:
            rows = tuple(CanonicalMemoryRecord.model_validate_json(json.dumps(row)) for row in json.loads(line)["records"])
            found = next((row for row in rows if row.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                          and row.content.get("state") == "found"
                          and row.content.get("recovery_key_digest") == request.bootstrap_recovery_key.recovery_key_digest), None)
            if found is not None:
                break
            current.update((row.memory_id, row) for row in rows)
        else:
            pytest.fail("captured nominal normalization generation was not retained")

    def publication(digest):
        return SimpleNamespace(publication_digest=digest, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            operation_fence_binding=request.operation_fence_binding, atomic_request_digest=request.request_digest,
            publication_generation=request.expected_operation_generation + 1, request=request)

    date, clause, nominal_date, event_fact = (publication(value * 64) for value in ("d", "c", "e", "f"))
    monkeypatch.setattr(source_literal_date_overlay_v2, "decode_source_literal_date_publication_record_v2", lambda _: date)
    monkeypatch.setattr(source_clause_overlay, "decode_source_clause_publication_record_v1", lambda _: clause)
    monkeypatch.setattr(source_nominal_date_publication, "decode_source_nominal_date_publication_record_v1", lambda _: nominal_date)
    monkeypatch.setattr(source_event_fact_publication, "decode_source_event_fact_publication_record_v1", lambda _: event_fact)
    def sidecar(memory_id, source_kind):
        return CanonicalMemoryRecord(memory_id=memory_id, source_kind=source_kind, domain=MemoryDomain.EXECUTION,
                                     text="", content={}, status=CommitStatus.COMMITTED, timestamp=datetime.now(UTC))
    date_record = sidecar("controlled:date", "semantic_ingestion_literal_date_publication_v2")
    clause_record = sidecar("controlled:clause", "semantic_ingestion_source_clause_publication_v1")
    nominal_date_record = sidecar("controlled:nominal-date", "semantic_ingestion_nominal_date_publication_v1")
    event_fact_record = sidecar("controlled:event-fact", "semantic_ingestion_source_event_fact_publication_v1")
    tagged = found.model_copy(update={"content": {**found.content, "literal_date_publication_digest_v2": date.publication_digest,
                                                   "source_clause_publication_digest_v1": clause.publication_digest,
                                                   "source_nominal_date_publication_digest_v1": nominal_date.publication_digest,
                                                   "source_event_fact_publication_digest_v1": event_fact.publication_digest}})
    combined = [tagged if row == found else row for row in rows] + [date_record, clause_record, nominal_date_record, event_fact_record]
    assert _is_bootstrap_v3_publish_consume_write(combined, tuple(current.values()))
    assert not _is_bootstrap_v3_publish_consume_write([row for row in combined if row != nominal_date_record], tuple(current.values()))
    assert not _is_bootstrap_v3_publish_consume_write(combined[:-1], tuple(current.values()))
    nominal_date.atomic_request_digest = "f" * 64
    assert not _is_bootstrap_v3_publish_consume_write(combined, tuple(current.values()))

    original, = request.semantic_reduction_authority.operation_inputs
    base = tuple(original.model_copy(update={"operation_id": char * 64, "planning_construction_authority": None})
                 for char in ("a", "b", "c"))
    authority = BootstrapNativePlanningConstructionAuthorityV3.model_construct()
    nominal, date_input, clause_input = tuple(item.model_copy(update={"planning_construction_authority": authority}) for item in base)
    merged = _merge_literal_date_inputs(base, (nominal,))
    merged = _merge_literal_date_inputs(merged, (date_input,))
    merged = _merge_literal_date_inputs(merged, (clause_input,))
    assert merged == (nominal, date_input, clause_input)
    assert _merge_literal_date_inputs(merged, (clause_input,)) == merged
    with pytest.raises(ValueError, match="conflicts"):
        _merge_literal_date_inputs(merged, (clause_input.model_copy(update={"source_id": "foreign"}),))
