"""Controlled retained-core mention publication; not installed quality proof."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchProgressV3
from memorii.core.semantic_ingestion.nominal_overlay_atomic import decode_nominal_publication
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions
from memorii.core.semantic_ingestion.source_mention_publication import (
    SourceMentionOverlayV1,
    SourceMentionPublicationV1,
    decode_mention_publication,
    decode_mention_publication_record,
    encode_mention_publication,
    mention_publication_record,
    verify_mention_publication,
)
from memorii.core.semantic_ingestion.source_mention_read import read_source_mentions
from memorii.core.semantic_ingestion.source_mention_records import SourceObservedMentionV1
from tests.unit.core.semantic_ingestion.test_source_event_state_publication import retained as retained


@pytest.fixture
def mention_publication(retained):
    request, source, retained_record, _ = retained
    nominal = decode_nominal_publication(Path(os.environ["MEMORII_TEST_NOMINAL_PUBLICATION"]).read_bytes())
    original, = nominal.overlay.raw_bundles
    selection_digest = "f" * 64
    lanes = tuple(RawSourceAnalysisV1.create(lane=name, selection_digest=selection_digest,
                                              analysis=getattr(original, name).analysis) for name in ("stanza", "spacy"))
    bundle = RawAnalysisBundleV1.create(selection_digest=selection_digest, source_id=original.source_id,
        source_digest=original.source_digest, preparation_fingerprint=original.preparation_fingerprint,
        segment_id=original.segment_id, stanza=lanes[0], spacy=lanes[1])
    selection = MentionAnalyzerSelection.create(capability_digest=selection_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=original.segment_id, language_route_digest=lanes[0].analysis.segment_language_route_digest,
        stanza_manifest_digest=lanes[0].analysis.analyzer_manifest_digest,
        stanza_fingerprint=lanes[0].analysis.analyzer_fingerprint,
        spacy_manifest_digest=lanes[1].analysis.analyzer_manifest_digest,
        spacy_fingerprint=lanes[1].analysis.analyzer_fingerprint)
    observations = observe_source_mentions(source=source, bundle=bundle, selection=selection).observations
    assert {row.quote for row in observations} == {"Lina", "Meridian"}
    selected = next(row for row in observations if row.quote == "Lina")
    mention = SourceObservedMentionV1.for_observation(operation_fence_digest=request.bootstrap_recovery_key.operation_fence_digest,
        selection=selection, bundle=bundle, observation=selected)
    path = Path(os.environ["MEMORII_TEST_NOMINAL_RECORDS"])
    records = [row for line in path.open() for row in json.loads(line)["records"]]
    index = next(row for row in records if row["source_kind"] == "semantic_ingestion_bootstrap_v3_recovery_index"
                 and row["content"].get("state") == "found")
    raw = index["content"]["luna_recovery_dispatch_progress"]
    journal = LunaRecoveryDispatchProgressV3.model_validate({**raw, "kind": "mention_qualification_v3",
        "proposal": {**raw["proposal"], "outcome": "operations"}})
    overlay = SourceMentionOverlayV1.create(capability_digest=selection_digest, core=request.normalization_request_core,
                                             journal=journal, mentions=(mention,))
    publication = SourceMentionPublicationV1.for_request(request=request, overlay=overlay)
    return request, source, retained_record, overlay, publication, journal


def test_retained_source_mention_binds_selected_journal_and_exact_normalization(mention_publication):
    request, source, retained_record, overlay, publication, journal = mention_publication
    encoded = encode_mention_publication(publication)
    assert decode_mention_publication(encoded) == publication
    stored = mention_publication_record(publication, timestamp=datetime.now(UTC))
    assert decode_mention_publication_record(stored) == publication
    assert verify_mention_publication(publication=publication, request=request, retained_source=source,
        retained_source_record=retained_record, rederive=lambda **_: overlay) == overlay
    read_args = dict(publication=publication, request=request, retained_source=source,
        retained_source_record=retained_record, rederive=lambda **_: overlay,
        authorize=lambda *_: True, is_current=lambda: True)
    read = read_source_mentions(**read_args)
    assert read.status == "ok" and read.mentions[0].quote == "Lina"
    assert read.mentions[0].type_status == "unverified"
    assert read_source_mentions(**{**read_args, "authorize": lambda *_: False}).status == "unavailable"
    approvals = iter((True, False))
    assert read_source_mentions(**{**read_args, "authorize": lambda *_: next(approvals)}).status == "unavailable"
    with pytest.raises(ValueError):
        decode_mention_publication(encoded + b" ")
    with pytest.raises(ValueError):
        verify_mention_publication(publication=publication, request=request, retained_source=source,
            retained_source_record=retained_record, rederive=lambda **_: None)
    with pytest.raises(ValueError):
        SourceMentionOverlayV1.create(capability_digest=overlay.capability_digest, core=request.normalization_request_core,
            journal=journal.model_copy(update={"request_digest": "0" * 64}), mentions=overlay.mentions)
