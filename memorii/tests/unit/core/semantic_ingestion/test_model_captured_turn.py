"""Captured turns retain the actual source-bound model preparation."""

from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapAdmissionPin,
    BootstrapAuthenticatedLanguageEvidence,
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext, DeliveryPrincipalBinding
from memorii.core.memory_evolution.source_admission import DeliveryAuthorizationRequest
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.semantic_ingestion.contracts import LanguageCandidate, PreparedSegment, SegmentLanguageRouteSet
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    BootstrapDetectedSegmentProof,
)
from memorii.core.semantic_ingestion.hermes_captured_turn import HermesCapturedTurnSourceOwner
from memorii.core.semantic_ingestion.model_prepared_source import ModelPreparedSourceV3
from memorii.core.semantic_ingestion.model_sentence_segmentation import ModelSegmentedSource, ModelSentenceSegmenter
from memorii.core.semantic_ingestion.source_preparation import BootstrapTextPreparationProducer
from tests.fixtures.semantic_ingestion.host_bootstrap_authority import (
    build_test_host_verified_bootstrap_release_evidence,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_bootstrap_detected_route import _generic_route
from tests.unit.core.semantic_ingestion.test_hermes_captured_turn import _capture_fixture, _ledger
from tests.unit.core.semantic_ingestion.test_model_sentence_segmentation import _Model, _policy


def test_capture_replay_and_policy_revocation(tmp_path):
    path = tmp_path / "capture.jsonl"
    initial_plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    plane, atomic, _, admission, binding, legacy_policy = _capture_fixture(tmp_path, plane=initial_plane)
    accepted = admission.accepted
    text = accepted.observation.text
    legacy = build_bootstrap_freeform_prepared_source(
        source_id=accepted.source_id, source_digest=accepted.source_digest, source_text=text,
    )
    projection = legacy.semantic_text_projection
    parent, = projection.segments
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=accepted.source_id, source_digest=accepted.source_digest,
        original_text_digest=sha256(text.encode()).hexdigest(),
        delivery_principal_binding_digest=accepted.operation_fence_binding.delivery_principal_binding_digest,
        segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=legacy.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=legacy.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=legacy.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    admission = admission.model_copy(update={"accepted": accepted.model_copy(update={
        "observation": accepted.observation.model_copy(update={"bootstrap_language_evidence": evidence}),
    })})
    old, = legacy.segment_language_routes.routes
    generic = _generic_route(old, selection="5" * 64, detector="6" * 64)
    fields = {name: getattr(old, name) for name in (
        "source_id", "source_digest", "semantic_projection_id", "semantic_projection_digest",
        "parent_projection_segment_id", "segment_id", "segment_text_artifact_id", "segment_text_artifact_digest",
        "segment_text_content_digest", "prepared_segment_index", "unicode_scalar_start", "unicode_scalar_end",
        "utf8_byte_start", "utf8_byte_end", "raw_segment_digest",
    )}
    route = BootstrapDetectedSegmentLanguageRoute.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_language_route", schema_version=2, **fields,
        profile_selection_digest="5" * 64, source_admission_evidence_digest=evidence.evidence_digest,
        detector_fingerprint="6" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=150_000,
        candidates=(LanguageCandidate(language="fr", probability_ppm=900_000, model_fingerprint="6" * 64),),
        selected_language="fr", manifest_route=generic,
    )
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=route, raw_segment_bytes=text.encode(),
    )
    segment = PreparedSegment.model_validate({**legacy.segments[0].model_dump(mode="python"), "language_route": generic})
    policy = _policy()
    sentence = ModelSentenceSegmenter(policy=policy, model=_Model([0.001] * len(text))).segment(
        projection=projection, parent_segment_id=parent.segment_id,
    )
    span = BootstrapTextPreparationProducer._span(
        legacy.source_id, projection.projection_digest, parent, segment.owned_projection_span, segment.owned_segment_span,
    )
    prepared = ModelPreparedSourceV3.create(
        source_id=legacy.source_id, semantic_text=text, semantic_text_projection=projection,
        source_digest=legacy.source_digest, semantic_context=legacy.semantic_context,
        segment_language_routes=SegmentLanguageRouteSet.create(
            source_id=legacy.source_id, source_digest=legacy.source_digest, routes=(generic,),
        ), segment_governance_carriers=legacy.segment_governance_carriers,
        message_admission_carriers=legacy.message_admission_carriers,
        governance_carrier_artifact=legacy.governance_carrier_artifact, sentence_spans=(span,),
        segments=(segment,), token_spans=legacy.token_spans, detected_proofs=(proof,), preparation_policy=policy,
        segmentation=ModelSegmentedSource.create(projection=projection, parents=(sentence,)),
        status="complete", diagnostics=(),
    )
    verifier = SimpleNamespace(assert_current=lambda **_: None, authorizes_detected_route=lambda item: item == route,
                               authorizes_model_segmentation_policy=lambda item: item == policy)
    atomic._current_bootstrap_release_verifier = verifier
    owner = HermesCapturedTurnSourceOwner(atomic_store=atomic, preparation=SimpleNamespace(prepare=lambda _: prepared),
                                          policy=policy, writer_binding=lambda: binding)
    ledger = _ledger(admission, legacy_policy).model_copy(update={"preparation_fingerprint": prepared.preparation_fingerprint})
    verifier.authorizes_model_segmentation_policy = lambda _: False
    with pytest.raises(PreplanningStoreError, match="model source authority is unavailable"):
        owner.capture(admission=admission, ledger=ledger)
    assert plane.get_record(accepted.source_id) is None
    verifier.authorizes_model_segmentation_policy = lambda item: item == policy
    assert owner.capture(admission=admission, ledger=ledger) == admission.accepted
    assert owner.capture(admission=admission, ledger=ledger) == admission.accepted
    reopened_plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    reopened = SemanticIngestionAtomicStore(
        reopened_plane, SemanticWriterAdmissionStore(reopened_plane, bounded_preplanning_ownership_manifest()),
        current_bootstrap_release_verifier=verifier,
    )
    assert reopened.load_prepared_source(source_id=accepted.source_id, source_digest=accepted.source_digest) == prepared
    assert reopened.load_bootstrap_graph_prepared_view(
        source_id=accepted.source_id, source_digest=accepted.source_digest,
        operation_fence_binding=accepted.operation_fence_binding,
    ) == prepared
    with pytest.raises(PreplanningStoreError, match="fence"):
        reopened.load_bootstrap_graph_prepared_view(
            source_id=accepted.source_id, source_digest=accepted.source_digest,
            operation_fence_binding=accepted.operation_fence_binding.model_copy(update={"binding_digest": "0" * 64}),
        )
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    release_evidence = build_test_host_verified_bootstrap_release_evidence(
        profile=profile, external_root_digest="7" * 64, active_lifecycle_snapshot_digest="8" * 64,
        verified_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    fence = accepted.operation_fence_binding
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest=release_evidence.evidence_digest, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id=accepted.source_id, source_digest=accepted.source_digest,
        operation_fence_binding_digest=fence.binding_digest,
    )
    identity = accepted.delivery_identity
    authorization = DeliveryAuthorizationRequest(
        delivery_identity=identity,
        ingress=AuthenticatedIngressContext(
            delivery_principal_binding=DeliveryPrincipalBinding.create(
                principal_subject_id="principal:hermes-user", tenant_partition_id="tenant:hermes-user",
                provider_identity="hermes:local",
            ),
            required_outcome_scopes=accepted.required_outcome_scopes,
            current_authorized_scopes=accepted.required_outcome_scopes,
        ),
    )
    # Authority-verifier transport is isolated here; the real pin and release are
    # still installed by the ordinary atomic bootstrap publication.
    atomic._bootstrap_assertion_is_valid = lambda **_: True
    atomic._current_bootstrap_access_is_valid = lambda **_: True
    atomic._bootstrap_current_precondition = lambda **_: lambda: None
    assert atomic.publish_bootstrap_prepared_source_if_absent(
        prepared_source=prepared, authority_pin=pin, release_evidence=release_evidence,
        language_evidence=evidence, segment_proofs=(proof,), operation_fence_binding=fence,
        authorization=authorization, release_assertion=None,
    ) == (prepared, 1)
    assert owner.capture(admission=admission, ledger=ledger) == admission.accepted
    upgraded = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    upgraded_atomic = SemanticIngestionAtomicStore(
        upgraded, SemanticWriterAdmissionStore(upgraded, bounded_preplanning_ownership_manifest()),
        current_bootstrap_release_verifier=verifier,
    )
    assert upgraded_atomic.load_bootstrap_graph_prepared_view(
        source_id=accepted.source_id, source_digest=accepted.source_digest, operation_fence_binding=fence,
    ) == prepared
    assert plane.get_record(accepted.source_id) is not None
    verifier.authorizes_model_segmentation_policy = lambda _: False
    with pytest.raises(PreplanningStoreError, match="segmentation authority is unavailable"):
        upgraded_atomic.load_prepared_source(source_id=accepted.source_id, source_digest=accepted.source_digest)
