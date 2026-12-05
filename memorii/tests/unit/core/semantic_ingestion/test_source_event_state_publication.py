"""Controlled retained-core publication and read plumbing, not quality proof."""

import base64
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.detected_source_contracts import decode_prepared_source_v2
from memorii.core.semantic_ingestion.nominal_overlay_atomic import decode_nominal_publication
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventSourceSpan,
    SourceEventObservation,
    SourceEventSelection,
    SourceEventState,
)
from memorii.core.semantic_ingestion.source_event_state_overlay import SourceEventStateOverlayV1
from memorii.core.semantic_ingestion.source_event_state_publication import (
    SourceEventStatePublicationV1,
    decode_event_state_publication,
    decode_event_state_publication_record,
    encode_event_state_publication,
    event_state_publication_record,
    verify_event_state_publication,
)
from memorii.core.semantic_ingestion.source_event_state_read import read_source_event_states
from memorii.core.semantic_ingestion.source_event_state_records import SourceObservedEventStateV1, _event_coordinate


@pytest.fixture
def retained():
    capsule_path = os.environ.get("MEMORII_TEST_NOMINAL_PUBLICATION")
    records_path = os.environ.get("MEMORII_TEST_NOMINAL_RECORDS")
    if not capsule_path or not records_path:
        pytest.skip("requires an explicitly supplied controlled installed V3 checkpoint")
    nominal = decode_nominal_publication(Path(capsule_path).read_bytes())
    with Path(records_path).open() as stream:
        records = [record for line in stream for record in json.loads(line)["records"]]
    prepared = next(record["content"] for record in records
                    if record["content"].get("prepared_source_codec") == "detected_prepared_source.v2")
    source = decode_prepared_source_v2(base64.b64decode(prepared["prepared_source_wire"]))
    retained_record = CanonicalMemoryRecord.model_validate(next(record for record in records
        if "source_admission" in record["content"] and "text" in record["content"]))
    original, = nominal.overlay.raw_bundles
    selected = "f" * 64
    stanza = RawSourceAnalysisV1.create(lane="stanza", selection_digest=selected, analysis=original.stanza.analysis)
    spacy = RawSourceAnalysisV1.create(lane="spacy", selection_digest=selected, analysis=original.spacy.analysis)
    bundle = RawAnalysisBundleV1.create(selection_digest=selected, source_id=original.source_id,
        source_digest=original.source_digest, preparation_fingerprint=original.preparation_fingerprint,
        segment_id=original.segment_id, stanza=stanza, spacy=spacy)

    def lane(raw):
        return EventLanePolicy(analyzer_manifest_digest=raw.analysis.analyzer_manifest_digest,
            analyzer_fingerprint=raw.analysis.analyzer_fingerprint, event_pos=("AUX",),
            allowed_dependencies=tuple(sorted({arc.relation for arc in raw.analysis.dependencies})),
            forbidden_lemmas=("not",), forbidden_features=(("Polarity", "Neg"),), terminal_punctuation=(".",))

    selection = SourceEventSelection.create(capability_digest=selected, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=original.segment_id, language_route_digest=stanza.analysis.segment_language_route_digest,
        stanza=lane(stanza), spacy=lane(spacy))
    # This deliberately constructed observation tests only the publication
    # contract. These retained analyzers do not independently qualify it.
    text = source.semantic_text
    start = text.index("is")
    marker = EventSourceSpan(start=start, end=start + 2, quote="is")
    state = SourceEventState(state="identity_asserted", marker=marker)
    observation = SourceEventObservation.create(source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint, segment_id=original.segment_id,
        selection_digest=selection.selection_digest, raw_bundle_digest=bundle.bundle_digest,
        event=marker, assertion=EventSourceSpan(start=0, end=len(text) - 1, quote=text[:-1]), roles=(), state=state)
    record = SourceObservedEventStateV1.create(operation_fence_digest=nominal.request.bootstrap_recovery_key.operation_fence_digest,
        event_coordinate=_event_coordinate(observation), selection=selection, bundle=bundle,
        observation=observation, state=state)
    overlay = SourceEventStateOverlayV1.create(capability_digest=selected,
        core=nominal.request.normalization_request_core, states=(record,))
    return nominal.request, source, retained_record, overlay


def test_publication_and_read_require_the_exact_authorized_rederived_overlay(retained):
    request, source, source_record, overlay = retained
    publication = SourceEventStatePublicationV1.for_request(request=request, overlay=overlay)
    raw = encode_event_state_publication(publication)
    assert decode_event_state_publication(raw) == publication
    assert publication.publication_generation == request.expected_operation_generation + 1
    record = event_state_publication_record(publication, timestamp=datetime.now(UTC))
    assert decode_event_state_publication_record(record) == publication
    with pytest.raises(ValueError):
        decode_event_state_publication(raw + b" ")
    with pytest.raises(ValueError):
        decode_event_state_publication_record(record.model_copy(update={"memory_id": "foreign"}))
    calls = []
    def rederive(**kwargs):
        calls.append(kwargs)
        return overlay
    args = dict(publication=publication, request=request, retained_source=source, retained_source_record=source_record,
                rederive=rederive, authorize=lambda *_: True, is_current=lambda: True)
    result = read_source_event_states(**args)
    assert result.status == "ok" and result.states[0].assertion.quote == source.semantic_text[:-1]
    assert result.states[0].marker.quote == "is" and len(calls) == 1
    assert read_source_event_states(**{**args, "authorize": lambda *_: False}).states == ()
    assert len(calls) == 1
    decisions = iter((True, False))
    assert read_source_event_states(**{**args, "authorize": lambda *_: next(decisions)}).states == ()
    assert read_source_event_states(**{**args, "rederive": lambda **_: None}).states == ()
    assert read_source_event_states(**{**args, "is_current": lambda: False}).states == ()
    with pytest.raises(ValueError, match="independently reconstructed"):
        verify_event_state_publication(publication=publication, request=request, retained_source=source,
                                       retained_source_record=source_record, rederive=lambda **_: None)
