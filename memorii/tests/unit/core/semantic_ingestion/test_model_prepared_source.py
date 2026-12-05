"""The model-prepared source has its own wire identity, not a V1 view."""

from __future__ import annotations

from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.canonical_evidence_arena import (
    CANONICAL_CODEC_REVISION,
    CANONICAL_PROFILE_REVISION,
    CanonicalEvidenceArena,
    CanonicalValidationScope,
)
from memorii.core.semantic_ingestion.contracts import (
    LanguageCandidate,
    PreparedSegment,
    SegmentLanguageRouteSet,
    encode_semantic_contract,
)
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    BootstrapDetectedSegmentProof,
    decode_prepared_source_v2,
)
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPreparedSourceV3,
    decode_model_prepared_source_v3,
    encode_model_prepared_source_v3,
    encode_model_prepared_source_v3_result,
)
from memorii.core.semantic_ingestion.model_sentence_segmentation import ModelSegmentedSource, ModelSentenceSegmenter
from memorii.core.semantic_ingestion.source_preparation import BootstrapTextPreparationProducer
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import build_bootstrap_freeform_prepared_source
from tests.unit.core.semantic_ingestion.test_bootstrap_detected_route import _generic_route
from tests.unit.core.semantic_ingestion.test_model_sentence_segmentation import _Model, _policy


def _source():
    text = "Amira pilote le projet."
    legacy = build_bootstrap_freeform_prepared_source(
        source_id="source:model", source_digest=sha256(text.encode()).hexdigest(), source_text=text,
    )
    projection = legacy.semantic_text_projection
    parent = projection.segments[0]
    policy = _policy()
    sentence = ModelSentenceSegmenter(policy=policy, model=_Model([0.001] * len(text))).segment(
        projection=projection, parent_segment_id=parent.segment_id,
    )
    segmentation = ModelSegmentedSource.create(projection=projection, parents=(sentence,))
    old = legacy.segment_language_routes.routes[0]
    route = _generic_route(old, selection="a" * 64, detector="c" * 64)
    candidate = LanguageCandidate(language="fr", probability_ppm=900_000, model_fingerprint="c" * 64)
    evidence = BootstrapDetectedSegmentLanguageRoute.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_language_route", schema_version=2,
        source_id=old.source_id, source_digest=old.source_digest, semantic_projection_id=old.semantic_projection_id,
        semantic_projection_digest=old.semantic_projection_digest, parent_projection_segment_id=old.parent_projection_segment_id,
        segment_id=old.segment_id, segment_text_artifact_id=old.segment_text_artifact_id,
        segment_text_artifact_digest=old.segment_text_artifact_digest,
        segment_text_content_digest=old.segment_text_content_digest, prepared_segment_index=0,
        unicode_scalar_start=old.unicode_scalar_start, unicode_scalar_end=old.unicode_scalar_end,
        utf8_byte_start=old.utf8_byte_start, utf8_byte_end=old.utf8_byte_end, raw_segment_digest=old.raw_segment_digest,
        profile_selection_digest="a" * 64, source_admission_evidence_digest="b" * 64,
        detector_fingerprint="c" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=150_000,
        candidates=(candidate,), selected_language="fr", manifest_route=route,
    )
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=evidence, raw_segment_bytes=text.encode(),
    )
    segment = PreparedSegment.model_validate({**legacy.segments[0].model_dump(mode="python"), "language_route": route})
    sentence_span = BootstrapTextPreparationProducer._span(
        legacy.source_id, projection.projection_digest, parent,
        segment.owned_projection_span, segment.owned_segment_span,
    )
    return legacy, ModelPreparedSourceV3.create(
        source_id=legacy.source_id, semantic_text=text, semantic_text_projection=projection,
        source_digest=legacy.source_digest, semantic_context=legacy.semantic_context,
        segment_language_routes=SegmentLanguageRouteSet.create(
            source_id=legacy.source_id, source_digest=legacy.source_digest, routes=(route,),
        ),
        segment_governance_carriers=legacy.segment_governance_carriers,
        message_admission_carriers=legacy.message_admission_carriers,
        governance_carrier_artifact=legacy.governance_carrier_artifact, sentence_spans=(sentence_span,),
        segments=(segment,), token_spans=legacy.token_spans, detected_proofs=(proof,),
        preparation_policy=policy, segmentation=segmentation, status="complete", diagnostics=(),
    )


def test_v3_source_roundtrip_staging_and_v1_wire_are_distinct():
    legacy, source = _source()
    legacy_wire = encode_semantic_contract(legacy)
    wire = encode_model_prepared_source_v3(source)
    assert decode_model_prepared_source_v3(wire) == source
    assert encode_model_prepared_source_v3_result(source).canonical_contract_bytes == wire
    assert encode_semantic_contract(legacy) == legacy_wire
    with pytest.raises(ValueError, match="envelope"):
        decode_prepared_source_v2(wire)
    scope = CanonicalValidationScope("tenant", "operation", 1, "fence", "writer")
    with CanonicalEvidenceArena() as arena:
        result = encode_model_prepared_source_v3_result(source, canonical_staging=arena)
        binding = arena.bind_and_seal(scope)
        lease = arena.lookup_sealed(
            binding=binding, scope=scope, canonical_contract_bytes=wire,
            concrete_contract_type=ModelPreparedSourceV3, profile_revision=CANONICAL_PROFILE_REVISION,
            codec_revision=CANONICAL_CODEC_REVISION, domain=result.domain,
        )
        assert lease is not None and lease.result.contract == source
        lease.release()


def test_v3_rejects_substituted_source_policy_or_detector_proof():
    _, source = _source()
    with pytest.raises(ValueError):
        encode_model_prepared_source_v3(source.model_copy(update={"source_digest": "0" * 64}))
    with pytest.raises(ValueError):
        encode_model_prepared_source_v3(source.model_copy(update={"detected_proofs": ()}))
    with pytest.raises(ValueError):
        encode_model_prepared_source_v3(source.model_copy(update={"preparation_policy": _policy(adapter_digest="e" * 64)}))
    with pytest.raises(ValueError):
        decode_model_prepared_source_v3(encode_model_prepared_source_v3(source)[:-4])
