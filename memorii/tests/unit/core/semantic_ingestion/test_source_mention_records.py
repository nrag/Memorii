"""Standalone mention storage values retain their exact source evidence."""

import pytest
from memorii.core.semantic_ingestion.source_mention_observation import SourceMentionObservation, observe_source_mentions
from memorii.core.semantic_ingestion.source_mention_records import (
    SourceObservedMentionV1,
    decode_source_observed_mention,
    encode_source_observed_mention,
)
from tests.unit.core.semantic_ingestion.test_source_mention_observation import _named_fixture


def test_mention_record_is_canonical_and_binds_exact_source_and_evidence():
    source, bundle, selection = _named_fixture()
    result = observe_source_mentions(source=source, bundle=bundle, selection=selection)
    record = SourceObservedMentionV1.for_observation(
        operation_fence_digest="e" * 64, selection=selection, bundle=bundle, observation=result.observations[0],
    )
    encoded = encode_source_observed_mention(record)
    assert decode_source_observed_mention(encoded) == record
    assert record.observation.source_span.source_id == source.source_id
    with pytest.raises(ValueError):
        decode_source_observed_mention(encoded + b" ")
    foreign = SourceMentionObservation.create(**{
        **result.observations[0].model_dump(mode="python", exclude={"schema_version", "observation_digest"}),
        "segment_id": "foreign",
    })
    with pytest.raises(ValueError, match="source evidence"):
        SourceObservedMentionV1.for_observation(
            operation_fence_digest="e" * 64, selection=selection,
            bundle=bundle, observation=foreign,
        )
    substituted = SourceMentionObservation.create(**{
        **result.observations[0].model_dump(mode="python", exclude={"schema_version", "observation_digest"}),
        "stanza_mention_digest": "0" * 64,
    })
    with pytest.raises(ValueError, match="source evidence"):
        SourceObservedMentionV1.for_observation(
            operation_fence_digest="e" * 64, selection=selection, bundle=bundle, observation=substituted,
        )
