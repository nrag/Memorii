"""Source-bound model preparation retains its own policy through reopen."""

from __future__ import annotations

import base64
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
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    BootstrapDetectedSegmentProof,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPreparedSourceV3, encode_model_prepared_source_v3
from memorii.domain.enums import CommitStatus, MemoryDomain
from tests.unit.core.semantic_ingestion.test_model_prepared_source import _source


def _source_and_record(original_text=None):
    _, source = _source()
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=source.source_id, source_digest=source.source_digest,
        original_text_digest=sha256((original_text or source.semantic_text).encode()).hexdigest(),
        delivery_principal_binding_digest="a" * 64, segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=source.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=source.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=source.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    previous = source.detected_proofs[0].route
    values = previous.model_dump(mode="python", exclude={"route_digest", "route_evidence_digest"})
    values.update(source_admission_evidence_digest=evidence.evidence_digest,
                  manifest_route=previous.manifest_route, candidates=previous.candidates)
    route = BootstrapDetectedSegmentLanguageRoute.create(**values)
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=route, raw_segment_bytes=source.detected_proofs[0].raw_segment_bytes,
    )
    body = source.model_dump(mode="python", exclude={"schema_id", "schema_version", "preparation_fingerprint"})
    body["detected_proofs"] = (proof,)
    source = ModelPreparedSourceV3.create(**body)
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest="f" * 64, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id=source.source_id, source_digest=source.source_digest, operation_fence_binding_digest="1" * 64,
    )
    record = CanonicalMemoryRecord(
        memory_id="prepared", domain=MemoryDomain.TRANSCRIPT, text="",
        content={"source_id": source.source_id, "source_digest": source.source_digest,
                 "preparation_fingerprint": source.preparation_fingerprint,
                 "prepared_source_wire": base64.b64encode(encode_model_prepared_source_v3(source)).decode("ascii"),
                 "prepared_source_codec": "model_prepared_source.v3",
                 "bootstrap_authority_pin": pin.model_dump(mode="json"),
                 "bootstrap_language_evidence": evidence.model_dump(mode="json"),
                 "bootstrap_segment_proofs": [item.model_dump(mode="json") for item in source.detected_proofs]},
        status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source",
    )
    return source, record, pin


def test_model_source_load_uses_original_retained_text_not_semantic_projection():
    original_text = "A retained structured transcript whose semantic projection differs."
    source, record, _ = _source_and_record(original_text)
    assert source.semantic_text != original_text
    atomic = object.__new__(SemanticIngestionAtomicStore)
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: SimpleNamespace(text=original_text))
    atomic._current_bootstrap_release_verifier = SimpleNamespace(
        authorizes_detected_route=lambda _: True, authorizes_model_segmentation_policy=lambda _: True,
    )
    assert atomic._load_prepared_source_record(record, source.source_id, source.source_digest) == source
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: SimpleNamespace(text=source.semantic_text))
    with pytest.raises(PreplanningStoreError, match="language authority"):
        atomic._load_prepared_source_record(record, source.source_id, source.source_digest)


def test_model_prepared_source_reopens_with_exact_selected_policy(tmp_path):
    source, record, pin = _source_and_record()
    storage = JsonlMemoryPlaneStore(tmp_path / "records")

    class SeedPolicy:
        def validate(self, records, current, authorization):
            assert not current and records == (record,) and authorization is None

    storage.install_governed_write_policy(SeedPolicy())
    storage.write_records((record,))
    reopened = JsonlMemoryPlaneStore(tmp_path / "records").get_record("prepared")
    assert reopened is not None
    atomic = object.__new__(SemanticIngestionAtomicStore)
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: SimpleNamespace(text=source.semantic_text))
    atomic._current_bootstrap_release_verifier = SimpleNamespace(
        authorizes_detected_route=lambda route: route == source.detected_proofs[0].route,
        authorizes_model_segmentation_policy=lambda policy: policy == source.preparation_policy,
    )
    assert atomic._load_prepared_source_record(reopened, source.source_id, source.source_digest) == source
    atomic.load_prepared_source = lambda **_kwargs: atomic._load_prepared_source_record(
        reopened, source.source_id, source.source_digest,
    )
    atomic._memory_plane = SimpleNamespace(get_record=lambda record_id: (
        reopened if record_id == "prepared" else SimpleNamespace(text=source.semantic_text)
    ))
    atomic._prepared_source_record_id = lambda _source_id, _fence: "prepared"
    assert atomic.load_bootstrap_graph_prepared_view(
        source_id=source.source_id, source_digest=source.source_digest,
        operation_fence_binding=SimpleNamespace(binding_digest=pin.operation_fence_binding_digest),
    ) == source
    atomic._current_bootstrap_release_verifier = SimpleNamespace(authorizes_detected_route=lambda _route: True)
    with pytest.raises(PreplanningStoreError, match="segmentation authority is unavailable"):
        atomic._load_prepared_source_record(reopened, source.source_id, source.source_digest)
    atomic._current_bootstrap_release_verifier.authorizes_model_segmentation_policy = lambda _policy: False
    with pytest.raises(PreplanningStoreError, match="segmentation authority is unavailable"):
        atomic._load_prepared_source_record(reopened, source.source_id, source.source_digest)


def test_model_prepared_source_cas_requires_selected_policy_and_reopens(tmp_path):
    from datetime import UTC, datetime

    from memorii.core.memory_evolution.bootstrap_profile import CurrentBootstrapReleaseAssertion
    from memorii.core.memory_evolution.ingestion_contracts import (
        AuthenticatedIngressContext,
        DeliveryPrincipalBinding,
        RequiredOutcomeScopeSet,
        encode_typed_value,
    )
    from memorii.core.memory_evolution.source_admission import DeliveryAuthorizationRequest
    from memorii.core.memory_evolution.writer_admission import (
        SemanticWriterAdmissionStore,
        bounded_preplanning_ownership_manifest,
    )
    from memorii.core.memory_plane.service import MemoryPlaneService
    from memorii.core.semantic_ingestion.contracts import LanguageCandidate, PreparedSegment, SegmentLanguageRouteSet
    from memorii.core.semantic_ingestion.model_sentence_segmentation import ModelSegmentedSource, ModelSentenceSegmenter
    from memorii.core.semantic_ingestion.source_preparation import BootstrapTextPreparationProducer
    from tests.fixtures.semantic_ingestion.host_bootstrap_authority import (
        build_test_host_verified_bootstrap_release_evidence,
    )
    from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
        build_bootstrap_freeform_prepared_source,
    )
    from tests.unit.core.semantic_ingestion.test_bootstrap_detected_route import _generic_route
    from tests.unit.core.semantic_ingestion.test_model_sentence_segmentation import _Model, _policy
    from tests.unit.core.semantic_ingestion.test_semantic_atomic_store import _handoff

    path = tmp_path / "cas"
    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    writers.create_initial_evidence_only(admission_id="writer", writer_implementation_fingerprint="writer",
                                         graph_schema_fingerprint="schema")
    legacy = build_bootstrap_freeform_prepared_source(
        source_id=admission.source_id, source_digest=admission.source_digest, source_text="source",
    )
    projection = legacy.semantic_text_projection
    parent, = projection.segments
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=admission.source_id, source_digest=admission.source_digest,
        original_text_digest=sha256(b"source").hexdigest(),
        delivery_principal_binding_digest=fence.delivery_identity.delivery_principal_binding_digest,
        segment_governance_set_digest="1" * 64,
        governance_carrier_artifact_digest=legacy.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=legacy.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=legacy.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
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
        route=route, raw_segment_bytes=b"source",
    )
    segment = PreparedSegment.model_validate({**legacy.segments[0].model_dump(mode="python"), "language_route": generic})
    policy = _policy()
    sentence = ModelSentenceSegmenter(policy=policy, model=_Model([0.001] * len("source"))).segment(
        projection=projection, parent_segment_id=parent.segment_id,
    )
    sentence_span = BootstrapTextPreparationProducer._span(
        legacy.source_id, projection.projection_digest, parent, segment.owned_projection_span, segment.owned_segment_span,
    )
    prepared = ModelPreparedSourceV3.create(
        source_id=legacy.source_id, semantic_text=legacy.semantic_text, semantic_text_projection=projection,
        source_digest=legacy.source_digest, semantic_context=legacy.semantic_context,
        segment_language_routes=SegmentLanguageRouteSet.create(
            source_id=legacy.source_id, source_digest=legacy.source_digest, routes=(generic,),
        ), segment_governance_carriers=legacy.segment_governance_carriers,
        message_admission_carriers=legacy.message_admission_carriers,
        governance_carrier_artifact=legacy.governance_carrier_artifact, sentence_spans=(sentence_span,),
        segments=(segment,), token_spans=legacy.token_spans, detected_proofs=(proof,), preparation_policy=policy,
        segmentation=ModelSegmentedSource.create(projection=projection, parents=(sentence,)),
        status="complete", diagnostics=(),
    )
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    release_evidence = build_test_host_verified_bootstrap_release_evidence(
        profile=profile, external_root_digest="7" * 64, active_lifecycle_snapshot_digest="8" * 64,
        verified_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest=release_evidence.evidence_digest, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id=admission.source_id, source_digest=admission.source_digest,
        operation_fence_binding_digest=fence.binding_digest,
    )
    principal = DeliveryPrincipalBinding.create(principal_subject_id="principal:a", tenant_partition_id="tenant:a",
                                                provider_identity="provider:test")
    scopes = RequiredOutcomeScopeSet.create(tenant_partition_id="tenant:a", scopes=set())
    authorization = DeliveryAuthorizationRequest(delivery_identity=fence.delivery_identity, ingress=AuthenticatedIngressContext(
        delivery_principal_binding=principal, required_outcome_scopes=scopes, current_authorized_scopes=scopes,
    ))

    class Verifier:
        enabled = True

        def authorizes_detected_route(self, value):
            return value == route

        def authorizes_model_segmentation_policy(self, value):
            return self.enabled and value == policy

        def assert_current(self, *, authorization, release_evidence, assertion_phase):
            values = dict(coordinate=release_evidence.coordinate, signed_release_digest=release_evidence.signed_release_digest,
                          bootstrap_anchor_digest=release_evidence.bootstrap_anchor_digest,
                          active_lifecycle_snapshot_digest=release_evidence.active_lifecycle_snapshot_digest,
                          assertion_phase=assertion_phase, assertion_nonce="test")
            digest_body = {**values, "coordinate": values["coordinate"].model_dump(mode="python")}
            return CurrentBootstrapReleaseAssertion(**values, assertion_digest=sha256(
                b"memorii.semantic_ingestion.current_bootstrap_release_assertion.v1\0" + encode_typed_value(digest_body),
            ).hexdigest())

    verifier = Verifier()
    atomic = SemanticIngestionAtomicStore(plane, writers, current_bootstrap_release_verifier=verifier)
    assertion = verifier.assert_current(authorization=authorization, release_evidence=release_evidence,
                                        assertion_phase="prepared_publication")
    args = dict(prepared_source=prepared, authority_pin=pin, release_evidence=release_evidence,
                language_evidence=evidence, segment_proofs=(proof,), operation_fence_binding=fence,
                authorization=authorization, release_assertion=assertion)
    verifier.enabled = False
    with pytest.raises(PreplanningStoreError, match="segmentation authority is unavailable"):
        atomic.publish_bootstrap_prepared_source_if_absent(**args)
    assert plane.get_record(atomic._prepared_source_record_id(admission.source_id, fence)) is None
    verifier.enabled = True
    assert atomic.publish_bootstrap_prepared_source_if_absent(**args) == (prepared, 1)
    assert atomic.publish_bootstrap_prepared_source_if_absent(**args) == (prepared, 1)
    reopened_plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    reopened_writers = SemanticWriterAdmissionStore(reopened_plane, bounded_preplanning_ownership_manifest())
    reopened = SemanticIngestionAtomicStore(reopened_plane, reopened_writers, current_bootstrap_release_verifier=verifier)
    assert reopened.load_prepared_source(source_id=admission.source_id, source_digest=admission.source_digest,
                                        operation_fence_binding=fence) == prepared
    assert reopened.load_bootstrap_graph_prepared_view(source_id=admission.source_id, source_digest=admission.source_digest,
                                                      operation_fence_binding=fence) == prepared
    verifier.enabled = False
    with pytest.raises(PreplanningStoreError, match="segmentation authority is unavailable"):
        reopened.load_prepared_source(source_id=admission.source_id, source_digest=admission.source_digest,
                                      operation_fence_binding=fence)
