"""The model-backed preparer uses a distinct policy and lossless source ranges."""

from __future__ import annotations

from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapAuthenticatedLanguageEvidence,
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.models import SourceObservation
from memorii.core.semantic_ingestion.contracts import (
    LanguageCandidate,
    ProjectionTextSpan,
    SegmentLocalTextSpan,
    TextPreparationPolicy,
    TextPreparationRequest,
    encode_semantic_contract,
)
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    ModelPreparedSourceV3,
    ModelTextPreparationRequest,
    decode_model_partial_prepared_source_v4,
    decode_model_prepared_source_v3,
    encode_model_partial_prepared_source_v4,
    encode_model_partial_prepared_source_v4_result,
    encode_model_prepared_source_v3,
)
from memorii.core.semantic_ingestion.model_sentence_segmentation import ModelSentenceSegmenter
from memorii.core.semantic_ingestion.model_source_preparation import (
    ModelSentenceSelectionError,
    ModelTextPreparationProducer,
)
from memorii.core.semantic_ingestion.source_language_detection import (
    FastTextSourceLanguageDetector,
    SourceLanguageDecision,
)
from memorii.core.semantic_ingestion.source_preparation import (
    BootstrapTextPreparationProducer,
    InMemoryPreparedSourceRepository,
    TextPreparationService,
    make_text_preparation_request,
)
from memorii.domain.enums import SourceType
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_model_sentence_profile import _selection
from tests.unit.core.semantic_ingestion.test_model_sentence_segmentation import _Model, _structured_observation


def _producer(tmp_path, monkeypatch, text, scores):
    digest = sha256(text.encode()).hexdigest()
    source = build_bootstrap_freeform_prepared_source(source_id="source", source_digest=digest, source_text=text)
    projection = source.semantic_text_projection
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=source.source_id, source_digest=digest, original_text_digest=digest,
        delivery_principal_binding_digest="a" * 64, segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=source.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=source.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=source.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    observation = SourceObservation(
        source_id="source", source_digest=digest, text=text, source_type=SourceType.USER, delivery_key_digest="c" * 64,
        retained_text_artifact=projection.retained_text_artifact, required_outcome_scopes=projection.required_outcome_scopes,
        semantic_context=source.semantic_context, semantic_text_projection=projection,
        segment_governance_carriers=source.segment_governance_carriers, message_admission_carriers=source.message_admission_carriers,
        governance_carrier_artifact=source.governance_carrier_artifact, admission_scope_authorization_proof=object(),
        bootstrap_language_evidence=evidence,
    )
    class Predictor:
        def predict(self, text, *, k):
            return (("__label__en",), (0.95,))
    detector = FastTextSourceLanguageDetector(
        predictor=Predictor(), model_fingerprint="d" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=150_000,
    )
    base = SimpleNamespace(language_pairs=(SimpleNamespace(language="en"),), selection_digest="a" * 64,
                           minimum_probability_ppm=500_000, minimum_margin_ppm=150_000)
    lane = SimpleNamespace(proposal_capability_fingerprint="1" * 64,
                           stanza_manifest=SimpleNamespace(manifest_digest="2" * 64),
                           spacy_manifest=SimpleNamespace(manifest_digest="3" * 64),
                           predicate_manifest=SimpleNamespace(manifest_digest="4" * 64),
                           temporal_manifest=SimpleNamespace(manifest_digest="5" * 64))
    lanes = SimpleNamespace(selection=base, detector_fingerprint=detector.model_fingerprint, for_language=lambda _tag: lane)
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    sentence_selection = _selection(tmp_path, monkeypatch)
    model = _Model(scores)
    for field in ("model_digest", "tokenizer_digest", "runtime_digest", "adapter_digest"):
        setattr(model, field, getattr(sentence_selection.policy, field))
    producer = ModelTextPreparationProducer(
        profile=profile, detector=detector, selection=base, lanes=lanes,
        sentence_selection=sentence_selection, segmenter=ModelSentenceSegmenter(policy=sentence_selection.policy, model=model),
        asset_root=tmp_path, enable_partial=True,
    )
    return source, observation, producer


def test_partial_source_keeps_supported_sibling_and_unresolved_language(tmp_path, monkeypatch):
    text = "Lina repaired Orion.  NonEnglish text."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.99
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    original = producer._source_language_decision

    def detect(child):
        if "NonEnglish" not in child:
            return original(child)
        return SourceLanguageDecision(
            "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
            (LanguageCandidate(language="fr", probability_ppm=950000, model_fingerprint="d" * 64),),
        )

    monkeypatch.setattr(producer, "_source_language_decision", detect)
    producer._enable_partial = False
    assert producer.classify_detected_projection(
        profile=producer.profile, ingress=None, projection=observation.semantic_text_projection,
    )[0] == "abstained"
    with pytest.raises(ValueError, match="partial model source publication is not enabled"):
        producer.prepare(ModelTextPreparationRequest.create(
            observation=observation, policy=producer.model_preparation_policy,
        ))
    producer._enable_partial = True
    assert producer.classify_detected_projection(
        profile=producer.profile, ingress=None, projection=observation.semantic_text_projection,
    )[0] == "selected_pipeline_pending"
    result = producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))
    assert isinstance(result, ModelPartialPreparedSourceV4)
    assert result.status == "partial" and len(result.segments) == 1
    assert len(result.unresolved) == 1 and result.unresolved[0].reason == "language_unsupported"
    assert result.unresolved[0].candidates[0].language == "fr"
    assert decode_model_partial_prepared_source_v4(encode_model_partial_prepared_source_v4(result)) == result
    repository = InMemoryPreparedSourceRepository()
    service = TextPreparationService(producer=producer, repository=repository)
    assert service.prepare_and_publish(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    )) == result
    assert repository.load(source_id=result.source_id, source_digest=result.source_digest) == result
    body = result.model_dump(mode="python", exclude={"preparation_fingerprint"})
    body["unresolved"] = ()
    with pytest.raises(ValueError):
        ModelPartialPreparedSourceV4.create(**body)


def test_partial_source_retains_whole_unresolved_message_without_inventing_sentences(tmp_path, monkeypatch):
    projection, observation, texts = _structured_observation()
    _, _, producer = _producer(tmp_path, monkeypatch, "placeholder", [0.001] * len("placeholder"))

    class DynamicModel(_Model):
        def predict_probabilities(self, text):
            result = [0.001] * len(text)
            if text == texts[0]:
                result[1] = 0.1
            return result

    model = DynamicModel([])
    for field in ("model_digest", "tokenizer_digest", "runtime_digest", "adapter_digest"):
        setattr(model, field, getattr(producer.model_preparation_policy, field))
    producer._segmenter = ModelSentenceSegmenter(policy=producer.model_preparation_policy, model=model)
    result = producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))
    assert isinstance(result, ModelPartialPreparedSourceV4)
    assert result.unresolved[0].reason == "sentence_uncertain"
    assert result.unresolved[0].parent_segment_id == projection.segments[0].segment_id
    assert result.segments[0].parent_projection_segment_id == projection.segments[1].segment_id
    assert decode_model_partial_prepared_source_v4(encode_model_partial_prepared_source_v4(result)) == result


def test_all_unresolved_source_retains_selection_without_inventing_a_route(tmp_path, monkeypatch):
    text = "Texte inconnu."
    _, observation, producer = _producer(tmp_path, monkeypatch, text, [0.001] * len(text))
    monkeypatch.setattr(producer, "_source_language_decision", lambda child: SourceLanguageDecision(
        "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
        (LanguageCandidate(language="fr", probability_ppm=950000, model_fingerprint="d" * 64),),
    ))
    assert producer.classify_detected_projection(
        profile=producer.profile, ingress=None, projection=observation.semantic_text_projection,
    )[0] == "selected_pipeline_pending"
    result = producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))
    assert isinstance(result, ModelPartialPreparedSourceV4)
    assert not result.segments and not result.segment_language_routes.routes and not result.detected_proofs
    assert result.source_selection_digest == "a" * 64 and result.detector_fingerprint == "d" * 64
    assert result.unresolved[0].reason == "language_unsupported"
    assert decode_model_partial_prepared_source_v4(encode_model_partial_prepared_source_v4(result)) == result
    assert encode_model_partial_prepared_source_v4_result(result).canonical_contract_bytes == encode_model_partial_prepared_source_v4(result)
    repository = InMemoryPreparedSourceRepository()
    service = TextPreparationService(producer=producer, repository=repository)
    assert service.prepare_and_publish(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    )) == result
    assert repository.load(source_id=result.source_id, source_digest=result.source_digest) == result


def test_selected_boundaries_create_real_model_prepared_source_and_preserve_v1(tmp_path, monkeypatch):
    text = "Lina repaired Orion.  Ada reviewed it."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.99
    legacy, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    old_wire = encode_semantic_contract(legacy)
    assert producer.classify_detected_projection(
        profile=producer.profile, ingress=None, projection=observation.semantic_text_projection,
    )[0] == "selected_pipeline_pending"
    request = ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy)
    assert make_text_preparation_request(observation=observation, policy=producer.model_preparation_policy) == request
    assert isinstance(make_text_preparation_request(observation=observation, policy=legacy.preparation_policy), TextPreparationRequest)
    with pytest.raises(ValueError, match="unknown"):
        make_text_preparation_request(observation=observation, policy=object())
    source = producer.prepare(request)
    assert [text[item.owned_projection_span.start:item.owned_projection_span.end] for item in source.segments] == [
        "Lina repaired Orion.", "  Ada reviewed it.",
    ]
    first, second = source.segments
    assert first.language_route.segment_id == first.segment_id
    assert second.language_route.segment_id == second.segment_id
    assert first.segment_id != second.segment_id
    assert first.language_route.segment_text_artifact_digest == second.language_route.segment_text_artifact_digest
    assert tuple(proof.route.manifest_route for proof in source.detected_proofs) == tuple(
        segment.language_route for segment in source.segments
    )
    for segment, proof in zip(source.segments, source.detected_proofs, strict=True):
        start, end = segment.owned_projection_span.start, segment.owned_projection_span.end
        assert (proof.route.unicode_scalar_start, proof.route.unicode_scalar_end) == (start, end)
        assert (proof.route.utf8_byte_start, proof.route.utf8_byte_end) == (
            len(text[:start].encode()), len(text[:end].encode()),
        )
        assert proof.raw_segment_bytes == text[start:end].encode()
    assert all(item.boundary_flags == frozenset({"sentence", "model_sentence"}) for item in source.segments)
    assert decode_model_prepared_source_v3(encode_model_prepared_source_v3(source)) == source
    assert encode_semantic_contract(legacy) == old_wire
    assert source.preparation_policy == producer.model_preparation_policy
    assert source.preparation_fingerprint != legacy.preparation_fingerprint
    with pytest.raises(ValueError):
        TextPreparationRequest(observation=observation, policy=source.preparation_policy)
    assert isinstance(legacy.preparation_policy, TextPreparationPolicy)
    repository = InMemoryPreparedSourceRepository()
    service = TextPreparationService(producer=producer, repository=repository)
    published = service.prepare_and_publish(request)
    assert published == source
    assert repository.load(source_id="source", source_digest=source.source_digest) == source
    # A token whose source span crosses siblings must not be assigned to the
    # last route merely because both children share one parent artifact.
    parent = source.semantic_text_projection.segments[0]
    start, end = first.owned_projection_span.end - 1, second.owned_projection_span.start + 2
    digest = sha256(text[start:end].encode()).hexdigest()
    crossing = BootstrapTextPreparationProducer._span(
        source.source_id, source.semantic_text_projection.projection_digest, parent,
        ProjectionTextSpan.create(artifact=source.semantic_text_projection.projection_text_artifact,
                                  start=start, end=end, substring_digest=digest),
        SegmentLocalTextSpan.create(artifact=parent.segment_text_artifact, start=start, end=end, substring_digest=digest),
    )
    body = source.model_dump(mode="python", exclude={"preparation_fingerprint"})
    body["token_spans"] = (crossing,)
    with pytest.raises(ValueError, match="one exact source child"):
        ModelPreparedSourceV3.create(**body)


def test_ambiguous_boundary_withholds_preparation_instead_of_inventing_a_split(tmp_path, monkeypatch):
    text = "Mme. Dupont dirige Orion. Lina confirme."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.1
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    producer._enable_partial = False
    assert producer.classify_detected_projection(
        profile=producer.profile, ingress=None, projection=observation.semantic_text_projection,
    ) == ("abstained", "extractor_abstained", None)
    with pytest.raises(ModelSentenceSelectionError, match="uncertain"):
        producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))


def test_classifier_and_producer_use_the_same_model_boundaries_not_v1_regex(tmp_path, monkeypatch):
    text = "Dr. Wu arrived. Lina left."
    scores = [0.001] * len(text)
    scores[text.index(".", text.index("arrived"))] = 0.99
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    original = producer._source_language_decision
    observed = []
    def detect(value):
        observed.append(value)
        return original(value)
    producer._source_language_decision = detect
    assert producer.classify_detected_projection(
        profile=producer.profile, ingress=None, projection=observation.semantic_text_projection,
    )[0] == "selected_pipeline_pending"
    assert observed == ["Dr. Wu arrived.", " Lina left."]
    observed.clear()
    source = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    assert observed == ["Dr. Wu arrived.", " Lina left."]
    assert [source.semantic_text[segment.owned_projection_span.start:segment.owned_projection_span.end]
            for segment in source.segments] == observed


def test_producer_preserves_two_real_message_governance_parents_and_raw_identity(tmp_path, monkeypatch):
    projection, observation, texts = _structured_observation()
    _, _, producer = _producer(tmp_path, monkeypatch, "placeholder", [0.001] * len("placeholder"))

    class DynamicModel(_Model):
        def predict_probabilities(self, text):
            return [0.001] * len(text)

    model = DynamicModel([])
    for field in ("model_digest", "tokenizer_digest", "runtime_digest", "adapter_digest"):
        setattr(model, field, getattr(producer.model_preparation_policy, field))
    producer._segmenter = ModelSentenceSegmenter(policy=producer.model_preparation_policy, model=model)
    request = ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy)
    source = producer.prepare(request)
    assert source.source_digest == projection.retained_source_digest
    assert source.source_digest != sha256(source.semantic_text.encode()).hexdigest()
    assert source.semantic_text == "\n".join(texts)
    assert tuple(segment.parent_projection_segment_id for segment in source.segments) == tuple(
        parent.segment_id for parent in projection.segments
    )
    assert tuple(source.semantic_text[item.owned_projection_span.start:item.owned_projection_span.end]
                 for item in source.segments) == texts
    first, second = source.segments
    assert source.semantic_text[first.owned_projection_span.end:second.owned_projection_span.start] == "\n"
    assert tuple(segment.segment_governance for segment in source.segments) == tuple(
        parent.segment_governance for parent in projection.segments
    )
    assert decode_model_prepared_source_v3(encode_model_prepared_source_v3(source)) == source
    service = TextPreparationService(producer=producer, repository=InMemoryPreparedSourceRepository())
    assert service.prepare(request) == source
