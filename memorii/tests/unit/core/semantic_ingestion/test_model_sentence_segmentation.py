"""Source-bound model segmentation remains separate from V1 preparation."""

from __future__ import annotations

from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.model_sentence_segmentation import (
    ModelSentenceSegmenter,
    ModelSegmentedSource,
    SentenceSegmentationPolicy,
    SentenceSegmentationProof,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


class _Model:
    model_digest = "a" * 64
    tokenizer_digest = "b" * 64
    runtime_digest = "c" * 64
    adapter_digest = "d" * 64

    def __init__(self, scores: list[float]) -> None:
        self.scores = scores
        self.calls: list[str] = []

    def predict_probabilities(self, text: str):
        self.calls.append(text)
        return self.scores


def _policy(**changes):
    return SentenceSegmentationPolicy.create(**({
        "model_digest": "a" * 64, "tokenizer_digest": "b" * 64,
        "runtime_digest": "c" * 64, "adapter_digest": "d" * 64,
        "split_threshold_ppm": 500_000, "uncertainty_floor_ppm": 25_000,
        "max_parent_characters": 1_000, "max_sentence_characters": 1_000,
    } | changes))


def _projection(text: str):
    return build_bootstrap_freeform_prepared_source(
        source_id="source", source_digest=sha256(text.encode()).hexdigest(), source_text=text,
    ).semantic_text_projection


def test_exact_unicode_ranges_and_whitespace_roundtrip():
    source = "🌿Dr. Wu llegó.  李华来了。"
    projection = _projection(source)
    parent = source
    scores = [0.001] * len(parent)
    scores[parent.index(".", parent.index("llegó"))] = 0.97
    scores[-1] = 0.99
    model = _Model(scores)
    result = ModelSentenceSegmenter(policy=_policy(), model=model).segment(
        projection=projection, parent_segment_id=projection.segments[0].segment_id,
    )
    assert result.outcome == "selected"
    assert [source[item.scalar_start:item.scalar_end] for item in result.ranges] == ["🌿Dr. Wu llegó.", "  李华来了。"]
    assert "".join(source[item.scalar_start:item.scalar_end] for item in result.ranges) == parent
    for item in result.ranges:
        assert item.byte_start == len(source[:item.scalar_start].encode())
        assert item.byte_end == len(source[:item.scalar_end].encode())
        assert item.text_digest == sha256(source[item.scalar_start:item.scalar_end].encode()).hexdigest()
    assert SentenceSegmentationProof.model_validate_json(result.model_dump_json()) == result
    result.verify_projection(projection)
    assert model.calls == [parent]


def test_uncertain_internal_boundary_withholds_ranges():
    text = "Mme. Dupont dirige Orion. Lina confirme."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.16
    scores[text.index(".", text.index("Orion"))] = 0.97
    projection = _projection(text)
    result = ModelSentenceSegmenter(policy=_policy(), model=_Model(scores)).segment(
        projection=projection, parent_segment_id=projection.segments[0].segment_id,
    )
    assert result.outcome == "uncertain" and result.ranges == ()
    result.verify_projection(projection)


def test_long_parent_does_not_run_model_and_long_sentence_is_not_split():
    text = "Lina repaired Orion."
    projection = _projection(text)
    model = _Model([])
    over_parent = ModelSentenceSegmenter(policy=_policy(max_parent_characters=5), model=model).segment(
        projection=projection, parent_segment_id=projection.segments[0].segment_id,
    )
    assert over_parent.outcome == "too_long" and not model.calls and not over_parent.ranges
    model = _Model([0.001] * len(text))
    over_sentence = ModelSentenceSegmenter(policy=_policy(max_sentence_characters=5), model=model).segment(
        projection=projection, parent_segment_id=projection.segments[0].segment_id,
    )
    assert over_sentence.outcome == "uncertain" and not over_sentence.ranges


@pytest.mark.parametrize("scores", ([0.1], [float("nan")] * 3, [1.01] * 3, [-0.01] * 3))
def test_model_must_return_finite_source_aligned_probabilities(scores):
    projection = _projection("abc")
    with pytest.raises(ValueError, match="probabilities"):
        ModelSentenceSegmenter(policy=_policy(), model=_Model(scores)).segment(
            projection=projection, parent_segment_id=projection.segments[0].segment_id,
        )


def test_model_identity_and_source_tampering_fail_closed():
    text = "A. B."
    model = _Model([0.001] * len(text))
    model.adapter_digest = "e" * 64
    with pytest.raises(ValueError, match="selected policy"):
        ModelSentenceSegmenter(policy=_policy(), model=model)
    model.adapter_digest = "d" * 64
    projection = _projection(text)
    proof = ModelSentenceSegmenter(policy=_policy(), model=model).segment(
        projection=projection, parent_segment_id=projection.segments[0].segment_id,
    )
    with pytest.raises(ValueError, match="differs"):
        proof.verify_projection(_projection("A. C."))
    forged = proof.model_copy(update={"outcome": "uncertain", "ranges": ()})
    with pytest.raises(ValueError, match="digest"):
        forged.verify_projection(projection)


def test_multiple_parents_bind_the_same_source_and_remain_independently_unresolved():
    from tests.unit.core.semantic_ingestion.test_prepared_source_parent_closure import _prepared

    projection = _prepared().semantic_text_projection
    first_parent, second_parent = projection.segments
    first = ModelSentenceSegmenter(policy=_policy(), model=_Model([0.001] * len(first_parent.semantic_text))).segment(
        projection=projection, parent_segment_id=first_parent.segment_id,
    )
    scores = [0.001] * len(second_parent.semantic_text)
    scores[2] = 0.1
    second = ModelSentenceSegmenter(policy=_policy(), model=_Model(scores)).segment(
        projection=projection, parent_segment_id=second_parent.segment_id,
    )
    source_result = ModelSegmentedSource.create(projection=projection, parents=(first, second))
    assert [parent.outcome for parent in source_result.parents] == ["selected", "uncertain"]
    assert ModelSegmentedSource.model_validate_json(source_result.model_dump_json()) == source_result
    source_result.verify_projection(projection)
    with pytest.raises(ValueError, match="ordered"):
        ModelSegmentedSource.create(projection=projection, parents=(second, first))
    with pytest.raises(ValueError, match="source and policy"):
        ModelSegmentedSource.create(projection=_projection("other"), parents=(first, second))
    with pytest.raises(ValueError, match="each governed"):
        ModelSegmentedSource.create(projection=projection, parents=(first,))


def _structured_observation():
    import json
    from datetime import UTC, datetime

    from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedStructuredSourceEnvelope
    from memorii.core.memory_evolution.source_admission import (
        GovernedConversationSnapshotInput,
        GovernedMessageSemanticContext,
        ProviderEnvelopeMessage,
        ProviderEventNormalizer,
        build_admitted_source_record,
        build_structured_step_one_material_from_governance,
        step_one_source_digest,
    )
    from memorii.core.memory_evolution.bootstrap_profile import BootstrapAuthenticatedLanguageEvidence
    from memorii.core.memory_evolution.record_projection import source_observation_from_record
    from memorii.core.memory_evolution.source_governance import derive_source_governance_material
    from memorii.core.provider.models import ProviderEvent, ProviderOperation
    from tests.unit.core.semantic_ingestion.test_step_one_source_ingestion import _governed_ingress

    texts = ("🌿Lina repaired Orion.", "María revisó el sistema.")
    contexts = tuple(
        GovernedMessageSemanticContext.create(
            message_id=f"message-{index}", source_reference=f"ref:{index}", effective_scope="session:one",
            authority_digest=f"{index + 1:x}" * 64, data_classification="internal", modality="assertion",
            remote_egress_eligible=True,
        )
        for index in range(len(texts))
    )
    envelope = GovernedConversationSnapshotInput(
        kind="conversation_snapshot", schema_version=1, session_id="session:one",
        messages=tuple(ProviderEnvelopeMessage(
            message_id=f"message-{index}", sequence_number=index, role="user", content=text,
            source_reference=f"ref:{index}",
        ) for index, text in enumerate(texts)),
        message_contexts=contexts, snapshot_source_reference="snapshot:one",
    )
    content = json.dumps(envelope.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    ingress = _governed_ingress().model_copy(update={
        "structured_source_envelope": AuthenticatedStructuredSourceEnvelope.create(
            event_id="snapshot-event", operation="session_end", canonical_envelope_json=content,
        ),
    })
    event = ProviderEvent(event_id="snapshot-event", operation=ProviderOperation.SESSION_END, content=content)
    request = ProviderEventNormalizer(ingress).normalize(event)
    source_id = f"semantic_ingestion:source:{request.delivery_identity.delivery_key_digest}"
    source_digest = step_one_source_digest(
        source_id=source_id, delivery_key_digest=request.delivery_identity.delivery_key_digest, original_text=content,
    )
    now = datetime(2026, 1, 1, tzinfo=UTC)
    governance = derive_source_governance_material(
        ingress=ingress, event=event, source_id=source_id, source_digest=source_digest,
        received_at=now, retained_at=now,
    )
    assert governance.kind == "governed" and governance.material is not None
    material = build_structured_step_one_material_from_governance(
        source_id=source_id, source_digest=source_digest, original_text=content,
        envelope=request.structured_source_envelope, governance=governance.material,
    )
    projection = material.semantic_text_projection
    record = build_admitted_source_record(request=request, source_id=source_id, retained_at=now, material=material,
                                          session_id="session:one")
    observation = source_observation_from_record(record)
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=source_id, source_digest=source_digest, original_text_digest=sha256(content.encode()).hexdigest(),
        delivery_principal_binding_digest="a" * 64, segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=material.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=material.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=material.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    return projection, observation.model_copy(update={"bootstrap_language_evidence": evidence}), texts


def test_real_multi_message_projection_preserves_retained_identity_and_separator_gaps():
    projection, observation, texts = _structured_observation()
    source_digest = observation.source_digest
    assert projection.projection_text == "\n".join(texts)
    assert projection.retained_source_digest != projection.projection_text_artifact.content_digest
    proofs = tuple(
        ModelSentenceSegmenter(policy=_policy(), model=_Model([0.001] * len(parent.semantic_text))).segment(
            projection=projection, parent_segment_id=parent.segment_id,
        )
        for parent in projection.segments
    )
    segmented = ModelSegmentedSource.create(projection=projection, parents=proofs)
    segmented.verify_projection(projection)
    assert segmented.source_digest == source_digest
    assert segmented.projection_digest == projection.projection_digest
    assert tuple(
        projection.projection_text[parent.ranges[0].scalar_start:parent.ranges[0].scalar_end]
        for parent in segmented.parents
    ) == texts
    first, second = segmented.parents
    assert projection.projection_text[first.parent_end:second.parent_start] == "\n"
    assert tuple(item.parent_segment_id for item in segmented.parents) == tuple(
        item.segment_id for item in projection.segments
    )
