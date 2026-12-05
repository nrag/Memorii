"""Atomic rederivation obtains fresh raw lanes from selected host capability."""
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.nominal_overlay_rederivation import rederive_selected_nominal_overlay
from tests.unit.core.semantic_ingestion.test_nominal_recovery_stage import _fixture


def test_rederivation_reruns_both_selected_analyzers_and_binds_exact_request(monkeypatch):
    _, _, proposal, _, source, context = _fixture()
    capability = context.enrollment
    capability._lanes = object()
    capability.label_language = lambda language: language
    calls = []
    def capture_pair(*, stanza_request, spacy_request):
        calls.append((stanza_request, spacy_request))
        return object(), object(), context.bundle
    capability.capture_pair = capture_pair
    route = BootstrapDetectedSegmentLanguageRoute.model_construct(selected_language="en")
    segment = SimpleNamespace(segment_id=proposal.segment_id,
                              bootstrap_projection=SimpleNamespace(bootstrap_route=route))
    proposal_request = SimpleNamespace(segment=segment)
    material = SimpleNamespace(source=source, runtime_authority=SimpleNamespace(proposal_requests=(proposal_request,)),
                               linguistic_request=lambda request, lane: lane)
    inputs = SimpleNamespace(prepared_source=source)
    request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_construct()
    monkeypatch.setattr(BootstrapSourceNormalizationAtomicWriteRequestV3, "model_validate", classmethod(lambda cls, _: request))
    monkeypatch.setattr(BootstrapSourceNormalizationAtomicWriteRequestV3, "model_dump", lambda self, **kwargs: {})
    overlay = object()
    def build(inputs, *, selected_lanes, capability, contexts):
        assert selected_lanes is context.enrollment.base_lanes
        assert contexts[proposal.segment_id].bundle == context.bundle
        return request, overlay
    monkeypatch.setattr("memorii.core.semantic_ingestion.nominal_overlay_rederivation.build_selected_nominal_overlay", build)
    assert rederive_selected_nominal_overlay(inputs=inputs, expected_request=request, materialization=material,
                                              capability=capability, is_current=lambda: True) is overlay
    assert calls == [("stanza", "spacy")]
    with pytest.raises(ValueError, match="current source authority"):
        rederive_selected_nominal_overlay(inputs=inputs, expected_request=request, materialization=material,
                                           capability=capability, is_current=lambda: False)
    foreign = SimpleNamespace(source=object(), runtime_authority=material.runtime_authority,
                              linguistic_request=material.linguistic_request)
    with pytest.raises(ValueError, match="current source authority"):
        rederive_selected_nominal_overlay(inputs=inputs, expected_request=request, materialization=foreign,
                                           capability=capability, is_current=lambda: True)


def test_host_rematerializer_requires_current_selected_open_source():
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
        CurrentBootstrapV3DynamicAuthorityProvider,
    )

    provider = object.__new__(CurrentBootstrapV3DynamicAuthorityProvider)
    source = object()
    material = SimpleNamespace(source=source)
    provider._open_lane_set = object()
    provider._authorization_is_current = lambda: True
    provider._materializer = SimpleNamespace(materialize=lambda **kwargs: material)
    assert provider.rematerialize_retained_open_source(source) is material
    provider._authorization_is_current = lambda: False
    with pytest.raises(ValueError, match="unavailable"):
        provider.rematerialize_retained_open_source(source)
    provider._authorization_is_current = lambda: True
    provider._materializer = SimpleNamespace(materialize=lambda **kwargs: SimpleNamespace(source=object()))
    with pytest.raises(ValueError, match="no longer current"):
        provider.rematerialize_retained_open_source(source)


@pytest.mark.parametrize("version", ["detected-v2", "model-v3"])
def test_reconstruction_preserves_detected_proofs_through_canonical_source_codec(monkeypatch, version):
    from memorii.core.semantic_ingestion.contracts import contract_digest
    from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSegmentV2, PreparedSourceV2
    from memorii.core.semantic_ingestion.nominal_overlay_rederivation import reconstruct_nominal_normalization_inputs
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from tests.unit.core.semantic_ingestion.test_model_prepared_source import _source

    legacy, model = _source()
    if version == "model-v3":
        source = model
    else:
        segment = PreparedSegmentV2.model_validate({**legacy.segments[0].model_dump(mode="python"),
                                                     "language_route": model.segment_language_routes.routes[0]})
        body = legacy.model_dump(mode="python", exclude={"preparation_fingerprint"})
        body.update(segments=(segment,), segment_language_routes=model.segment_language_routes, segment_proofs=())
        source = PreparedSourceV2(**body, detected_proofs=model.detected_proofs,
            preparation_fingerprint=contract_digest(b"memorii.semantic-ingestion.prepared-source.v1", body))
    if version == "detected-v2":
        assert "detected_proofs" not in source.model_dump(mode="python")
    key = SimpleNamespace(source_id=source.source_id, source_digest=source.source_digest,
                          preparation_fingerprint=source.preparation_fingerprint, operation_fence_digest="a" * 64)
    core = SimpleNamespace(proposal_payload=object(), lane_results=(), interpretation_bundle=object(),
                           source_alignment=object(), payload_limit_authority=object(), recovery_key=key)
    reduction = SimpleNamespace(capability_registry=object(), execution_policy=object())
    request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_construct(
        bootstrap_recovery_key=key, normalization_request_core=core, semantic_reduction_authority=reduction,
        bootstrap_recovery_claim=object(), operation_fence_binding=object(), operation_lease_binding=object(),
        writer_commit_binding=object(), expected_operation_generation=1, expected_artifact_generation=1)
    planning = NominalPlanningContextV1.model_construct(source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint, operation_fence_digest=key.operation_fence_digest,
        source_authority_evidence=object(), source_interval_evidence=None, policy_bundle=object(),
        planning_policy_authority=object())
    monkeypatch.setattr(BootstrapSourceNormalizationAtomicWriteRequestV3, "model_validate", classmethod(lambda cls, _: request))
    monkeypatch.setattr(BootstrapSourceNormalizationAtomicWriteRequestV3, "model_dump", lambda self, **kwargs: {})
    monkeypatch.setattr(NominalPlanningContextV1, "model_validate", classmethod(lambda cls, _: planning))
    monkeypatch.setattr(NominalPlanningContextV1, "model_dump", lambda self, **kwargs: {})
    result = reconstruct_nominal_normalization_inputs(source=source, request=request, planning_context=planning,
        retained_source=object(), authenticate=lambda actual, *_: actual is source)
    assert result.prepared_source == source
    assert result.prepared_source.detected_proofs == source.detected_proofs
    with pytest.raises(ValueError, match="not authenticated"):
        reconstruct_nominal_normalization_inputs(source=source, request=request, planning_context=planning,
            retained_source=object(), authenticate=lambda *_: False)
    forged = source.model_copy(update={"detected_proofs": ()})
    with pytest.raises(ValueError):
        reconstruct_nominal_normalization_inputs(source=forged, request=request, planning_context=planning,
            retained_source=object(), authenticate=lambda *_: True)
