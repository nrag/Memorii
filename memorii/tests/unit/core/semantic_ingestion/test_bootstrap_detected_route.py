import base64
from hashlib import sha256
from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.contracts import (
    IngestionExecutionManifest,
    LanguageCandidate,
    PrePlanningSourceIngestionProgress,
    SegmentLanguageResourceBinding,
    SegmentLanguageRoute,
    SegmentLanguageRouteSet,
    contract_digest,
)
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    BootstrapDetectedSegmentProof,
    PreparedSegmentV2,
    PreparedSourceV2,
    decode_prepared_source_v2,
    encode_prepared_source_v2,
    encode_prepared_source_v2_result,
    validated_v1_graph_view,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def _generic_route(old, *, selection, detector, language="fr"):
    candidate = LanguageCandidate(language=language, probability_ppm=900_000, model_fingerprint=detector)
    resource = SegmentLanguageResourceBinding.create(
        selected_language=language, proposal_capability_fingerprint="1" * 64,
        stanza_analyzer_manifest_digest="2" * 64, spacy_analyzer_manifest_digest="3" * 64,
        predicate_event_manifest_digest="4" * 64, temporal_resolver_manifest_digest="5" * 64,
    )
    return SegmentLanguageRoute.create(
        source_id=old.source_id, source_digest=old.source_digest, segment_id=old.segment_id,
        parent_projection_segment_id=old.parent_projection_segment_id,
        segment_text_artifact_id=old.segment_text_artifact_id,
        segment_text_artifact_digest=old.segment_text_artifact_digest,
        segment_text_content_digest=old.segment_text_content_digest,
        declared_language=None, candidates=(candidate,), code_switch_spans=(), selected_language=language,
        decision="selected", minimum_probability_ppm=500_000, minimum_margin_ppm=150_000,
        routing_policy_fingerprint=selection, router_manifest_fingerprint=detector, resource_binding=resource,
    )


def test_retained_v2_egress_is_bound_to_the_selected_open_profile():
    from memorii.core.provider.ingestion import ProviderIngestionCoordinator
    from memorii.core.semantic_ingestion.luna_stanza_profile import LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX
    from memorii.core.semantic_ingestion.source_preparation import BootstrapDetectedTextPreparationProducer

    digest = "a" * 64
    producer = object.__new__(BootstrapDetectedTextPreparationProducer)
    producer._selection = SimpleNamespace(selection_digest=digest)
    coordinator = object.__new__(ProviderIngestionCoordinator)
    coordinator._bootstrap_projection_classifier = producer.classify_detected_projection
    governance = SimpleNamespace(provider="openai", model="model", classification="local_level2_open_graph:v2:" + digest)
    coordinator._retained_authenticated_ingress = lambda **_kwargs: SimpleNamespace(semantic_egress_governance=governance)
    source = SimpleNamespace(source_id="source", source_digest="b" * 64)
    assert coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest=digest)
    assert not coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest="c" * 64)
    governance.classification = LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX + digest
    assert not coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest=digest)
    coordinator._bootstrap_projection_classifier = None
    assert coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest=digest)
    assert not coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest=None)
    governance.classification = "local_level2_open_graph:v2:" + digest
    assert not coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest=None)
    governance.classification = "ordinary_unclassified"
    assert coordinator._retained_ordinary_egress_matches_profile(observation=source, profile_digest=None)


def test_detected_route_roundtrips_exact_source_and_cannot_change_detection():
    text = "Amira pilote le projet."
    prepared = build_bootstrap_freeform_prepared_source(source_id="source", source_digest=sha256(text.encode()).hexdigest(),
                                                        source_text=text)
    old = prepared.segment_language_routes.routes[0]
    generic = _generic_route(old, selection="a" * 64, detector="c" * 64)
    route = BootstrapDetectedSegmentLanguageRoute.create(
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
        candidates=(LanguageCandidate(language="fr", probability_ppm=900_000, model_fingerprint="c" * 64),),
        selected_language="fr", manifest_route=generic,
    )
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=route, raw_segment_bytes=text.encode(),
    )
    segment = PreparedSegmentV2.model_validate({**prepared.segments[0].model_dump(mode="python"), "language_route": generic})
    routes = SegmentLanguageRouteSet.create(source_id=prepared.source_id, source_digest=prepared.source_digest,
                                            routes=(generic,))
    body = prepared.model_dump(mode="python", exclude={"preparation_fingerprint"})
    body.update(segments=(segment,), segment_language_routes=routes, segment_proofs=())
    source = PreparedSourceV2(**body, detected_proofs=(proof,),
                              preparation_fingerprint=contract_digest(b"memorii.semantic-ingestion.prepared-source.v1", body))
    assert decode_prepared_source_v2(encode_prepared_source_v2(source)) == source
    assert encode_prepared_source_v2_result(source).canonical_contract_bytes == encode_prepared_source_v2(source)
    view = validated_v1_graph_view(source)
    assert view.preparation_fingerprint == source.preparation_fingerprint and view.segment_proofs == ()
    forged = source.model_copy(update={"detected_proofs": (proof.model_copy(update={"proof_digest": "0" * 64}),)})
    with pytest.raises(ValueError):
        encode_prepared_source_v2(forged)
    with pytest.raises(ValueError):
        validated_v1_graph_view(forged)
    from memorii.core.semantic_ingestion.canonical_evidence_arena import (
        CANONICAL_CODEC_REVISION,
        CANONICAL_PROFILE_REVISION,
        CanonicalEvidenceArena,
        CanonicalValidationScope,
    )
    scope = CanonicalValidationScope("tenant", "operation", 1, "fence", "writer")
    with CanonicalEvidenceArena() as arena:
        result = encode_prepared_source_v2_result(source, canonical_staging=arena)
        binding = arena.bind_and_seal(scope)
        lease = arena.lookup_sealed(binding=binding, scope=scope, canonical_contract_bytes=result.canonical_contract_bytes,
                                    concrete_contract_type=PreparedSourceV2, profile_revision=CANONICAL_PROFILE_REVISION,
                                    codec_revision=CANONICAL_CODEC_REVISION, domain=result.domain)
        assert lease is not None and lease.result.contract == source and lease.result.member_evidence
        lease.release()
    with pytest.raises(ValueError):
        BootstrapDetectedSegmentLanguageRoute.model_validate({**route.model_dump(), "selected_language": "en"})
    with pytest.raises(ValueError):
        BootstrapDetectedSegmentProof.model_validate({**proof.model_dump(), "raw_segment_bytes": b"changed"})

    from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
    from tests.unit.core.semantic_ingestion.test_execution_lineage_models import _manifest, _preplanning_progress

    baseline = _manifest()
    old_route = baseline.segment_language_routes.routes[0]
    detected_route = _generic_route(old_route, selection="a" * 64, detector="c" * 64)
    detected_routes = SegmentLanguageRouteSet.create(source_id=old_route.source_id, source_digest=old_route.source_digest,
                                                      routes=(detected_route,))
    outcomes = []
    for outcome in baseline.source_outcomes:
        if outcome.instance.scope == "segment":
            instance = outcome.instance.model_copy(update={"segment_language_route_digest": detected_route.route_digest})
            outcome = outcome.model_copy(update={"instance": instance})
        outcomes.append(outcome)
    outcomes = tuple(sorted(outcomes, key=lambda item: encode_typed_value(item.model_dump(mode="python"))))
    manifest_values = baseline.model_dump(mode="python", exclude={"manifest_digest"})
    manifest_values.update(segment_language_routes=detected_routes, source_outcomes=outcomes, capability_bindings=())
    manifest = IngestionExecutionManifest.create(**manifest_values)
    assert IngestionExecutionManifest.model_validate(manifest.model_dump(mode="python")) == manifest
    assert IngestionExecutionManifest.model_validate_json(manifest.model_dump_json()) == manifest
    progress_values = _preplanning_progress().model_dump(mode="python", exclude={"progress_digest", "kind"})
    progress_values["execution_manifest"] = manifest
    progress = PrePlanningSourceIngestionProgress.create(**progress_values)
    assert PrePlanningSourceIngestionProgress.model_validate(progress.model_dump(mode="python")) == progress
    assert PrePlanningSourceIngestionProgress.model_validate_json(progress.model_dump_json()) == progress


@pytest.mark.parametrize("language", ["en", "es", "fr"])
def test_detected_producer_retains_source_bound_language_without_host_declaration(language, tmp_path, monkeypatch):
    from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
    from memorii.core.memory_evolution.bootstrap_profile import (
        BootstrapAdmissionPin,
        BootstrapAuthenticatedLanguageEvidence,
        BootstrapProfileReleaseBuilder,
        BootstrapProfileReleaseVerifier,
    )
    from memorii.core.memory_evolution.models import SourceObservation
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
    from memorii.core.semantic_ingestion.contracts import TextPreparationRequest, encode_semantic_contract
    from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector
    from memorii.core.semantic_ingestion.source_preparation import (
        BootstrapDetectedTextPreparationProducer,
        DetectedLanguageSelectionError,
    )
    from memorii.domain.enums import CommitStatus, MemoryDomain, SourceType

    text = "Amira pilote le projet."
    digest = sha256(text.encode()).hexdigest()
    source = build_bootstrap_freeform_prepared_source(source_id="source", source_digest=digest, source_text=text)
    projection = source.semantic_text_projection
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id="source", source_digest=digest, original_text_digest=digest,
        delivery_principal_binding_digest="a" * 64, segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=source.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=source.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=source.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    observation = SourceObservation(
        source_id="source", source_digest=digest, text=text, source_type=SourceType.USER, delivery_key_digest="c" * 64,
        retained_text_artifact=projection.retained_text_artifact,
        required_outcome_scopes=projection.required_outcome_scopes, semantic_context=source.semantic_context,
        semantic_text_projection=projection, segment_governance_carriers=source.segment_governance_carriers,
        message_admission_carriers=source.message_admission_carriers,
        governance_carrier_artifact=source.governance_carrier_artifact, admission_scope_authorization_proof=object(),
        bootstrap_language_evidence=evidence,
    )
    class Predictor:
        def predict(self, text, *, k):
            return ((f"__label__{language}",), (0.95,))
    detector = FastTextSourceLanguageDetector(predictor=Predictor(), model_fingerprint="d" * 64,
                                              minimum_probability_ppm=500_000, minimum_margin_ppm=150_000)
    selection = SimpleNamespace(language_pairs=(SimpleNamespace(language=language),), selection_digest="e" * 64,
                                minimum_probability_ppm=500_000, minimum_margin_ppm=150_000)
    lane = SimpleNamespace(proposal_capability_fingerprint="1" * 64,
                           stanza_manifest=SimpleNamespace(manifest_digest="2" * 64),
                           spacy_manifest=SimpleNamespace(manifest_digest="3" * 64),
                           predicate_manifest=SimpleNamespace(manifest_digest="4" * 64),
                           temporal_manifest=SimpleNamespace(manifest_digest="5" * 64))
    lanes = SimpleNamespace(selection=selection, detector_fingerprint=detector.model_fingerprint,
                            for_language=lambda selected: lane)
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest="f" * 64, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id="source", source_digest=digest, operation_fence_binding_digest="a" * 64,
    )
    producer = BootstrapDetectedTextPreparationProducer(profile=profile, detector=detector, selection=selection, lanes=lanes)
    assert producer.classify_detected_projection(profile=profile, ingress=None, projection=projection)[0] == "selected_pipeline_pending"
    prepared = producer(TextPreparationRequest(observation=observation, policy=profile.artifacts.profile_manifest.preparation_policy))
    class UnsupportedPredictor:
        def predict(self, text, *, k):
            return (("__label__it",), (0.95,))
    original_predictor = detector._predictor
    detector._predictor = UnsupportedPredictor()
    with pytest.raises(DetectedLanguageSelectionError, match="source language selection: unsupported"):
        producer(TextPreparationRequest(observation=observation, policy=profile.artifacts.profile_manifest.preparation_policy))
    from memorii.core.provider import ingestion as ingestion_module
    from memorii.core.semantic_ingestion.source_preparation import (
        InMemoryPreparedSourceRepository,
        TextPreparationService,
    )
    coordinator = object.__new__(ingestion_module.ProviderIngestionCoordinator)
    coordinator._bootstrap_profile = profile
    coordinator._bootstrap_release_evidence = object()
    coordinator._semantic_runtime = SimpleNamespace(
        text_preparation_service=TextPreparationService(producer=producer, repository=InMemoryPreparedSourceRepository()),
        text_preparation_policy=profile.artifacts.profile_manifest.preparation_policy,
    )
    coordinator._load_admitted_observation = lambda _fence: observation
    coordinator._atomic_store = SimpleNamespace(
        select_bootstrap_preparation_release=lambda **kwargs: kwargs["current"],
        assert_current_bootstrap_release=lambda **_kwargs: object(),
    )
    monkeypatch.setattr(ingestion_module, "DeliveryAuthorizationRequest", lambda **_kwargs: object())
    admission = SimpleNamespace(operation_fence_binding=object(), delivery_identity=object())
    assert coordinator._publish_bootstrap_preparation(prepared_admission=admission, authenticated_ingress=object()) is None
    with pytest.raises(DetectedLanguageSelectionError, match="source language selection: unsupported"):
        coordinator._publish_bootstrap_preparation(
            prepared_admission=admission, authenticated_ingress=object(), raise_detected_language_failure=True,
        )
    detector._predictor = original_predictor
    route, = prepared.segment_language_routes.routes
    assert isinstance(prepared, PreparedSourceV2) and route.selected_language == language
    assert route.declared_language is None
    assert prepared.detected_proofs[0].route.source_admission_evidence_digest == evidence.evidence_digest
    assert decode_prepared_source_v2(encode_prepared_source_v2(prepared)) == prepared
    from memorii.core.semantic_ingestion.source_preparation import (
        InMemoryPreparedSourceRepository,
        roundtrip_prepared_source,
    )

    assert roundtrip_prepared_source(prepared) == prepared
    assert roundtrip_prepared_source(source) == source
    repository = InMemoryPreparedSourceRepository()
    assert repository.publish(prepared) == prepared
    assert repository.load(source_id="source", source_digest=digest) == prepared
    def record(name, prepared_source, wire, *, detected):
        content = {"source_id": "source", "source_digest": digest,
                   "preparation_fingerprint": prepared_source.preparation_fingerprint,
                   "prepared_source_wire": base64.b64encode(wire).decode("ascii")}
        if detected:
            content.update(prepared_source_codec="detected_prepared_source.v2",
                           bootstrap_language_evidence=evidence.model_dump(mode="json"),
                           bootstrap_authority_pin=pin.model_dump(mode="json"),
                           bootstrap_segment_proofs=[item.model_dump(mode="json") for item in prepared.detected_proofs])
        return CanonicalMemoryRecord(memory_id=name, domain=MemoryDomain.TRANSCRIPT, text="", content=content,
                                     status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source")

    store = JsonlMemoryPlaneStore(tmp_path / "records")
    class FixtureSeedPolicy:
        def validate(self, records, current, authorization):
            assert not current and len(records) == 2 and authorization is None
    store.install_governed_write_policy(FixtureSeedPolicy())
    store.write_records((record("legacy", source, encode_semantic_contract(source), detected=False),
                         record("detected", prepared, encode_prepared_source_v2(prepared), detected=True)))
    reopened = JsonlMemoryPlaneStore(tmp_path / "records")
    verifier = SemanticIngestionAtomicStore.__new__(SemanticIngestionAtomicStore)
    verifier._current_bootstrap_release_verifier = SimpleNamespace(
        authorizes_detected_route=lambda item: item == prepared.detected_proofs[0].route,
    )
    assert verifier._load_prepared_source_record(reopened.get_record("legacy"), "source", digest) == source
    assert verifier._load_prepared_source_record(reopened.get_record("detected"), "source", digest) == prepared
    from memorii.core.semantic_ingestion.canonical_evidence_arena import (
        CANONICAL_CODEC_REVISION,
        CANONICAL_PROFILE_REVISION,
        CanonicalEvidenceArena,
        CanonicalValidationScope,
    )

    verifier._memory_plane = SimpleNamespace(get_record=lambda key: reopened.get_record("detected"))
    verifier._writers = SimpleNamespace(current=lambda: SimpleNamespace(admission_digest="9" * 64, writer_epoch=1))
    scope = CanonicalValidationScope("tenant", "operation", 1, "fence", f"{'9' * 64}:1")
    marker = SimpleNamespace(
        source_id="source", source_digest=digest,
        operation_fence_binding=SimpleNamespace(operation_id="operation", operation_fence_id="fence"),
        prepared_generation=1, writer_commit_binding=SimpleNamespace(admission_digest="9" * 64, expected_writer_epoch=1),
        prepared_source_digest=sha256(encode_prepared_source_v2(prepared)).hexdigest(),
    )
    with CanonicalEvidenceArena() as arena:
        staged = encode_prepared_source_v2_result(prepared, canonical_staging=arena)
        binding = arena.bind_and_seal(scope)
        lease = arena.lookup_sealed(binding=binding, scope=scope, canonical_contract_bytes=staged.canonical_contract_bytes,
                                    concrete_contract_type=PreparedSourceV2, profile_revision=CANONICAL_PROFILE_REVISION,
                                    codec_revision=CANONICAL_CODEC_REVISION, domain=staged.domain)
        assert lease is not None
        assert verifier._validate_recovery_prepared_lease(
            canonical_evidence_lease=lease, handoff_marker=marker, tenant_partition_id="tenant",
        )
        lease.release()
    verifier._current_bootstrap_release_verifier = SimpleNamespace(authorizes_detected_route=lambda item: False)
    with pytest.raises(PreplanningStoreError):
        verifier._load_prepared_source_record(reopened.get_record("detected"), "source", digest)
    assert verifier._load_prepared_source_record(reopened.get_record("legacy"), "source", digest) == source


def test_detected_source_is_published_atomically_and_reopened(tmp_path):
    from datetime import UTC, datetime

    from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
    from memorii.core.memory_evolution.bootstrap_profile import (
        BootstrapAdmissionPin,
        BootstrapAuthenticatedLanguageEvidence,
        BootstrapProfileReleaseBuilder,
        BootstrapProfileReleaseVerifier,
        CurrentBootstrapReleaseAssertion,
    )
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
    from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
    from tests.fixtures.semantic_ingestion.host_bootstrap_authority import (
        build_test_host_verified_bootstrap_release_evidence,
    )
    from tests.unit.core.semantic_ingestion.test_semantic_atomic_store import _handoff

    root = tmp_path / "cas"
    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(root))
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    writers.create_initial_evidence_only(admission_id="writer", writer_implementation_fingerprint="writer",
                                         graph_schema_fingerprint="schema")
    base = build_bootstrap_freeform_prepared_source(source_id=admission.source_id, source_digest=admission.source_digest,
                                                    source_text="source")
    old = base.segment_language_routes.routes[0]
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=admission.source_id, source_digest=admission.source_digest,
        original_text_digest=sha256(b"source").hexdigest(),
        delivery_principal_binding_digest=fence.delivery_identity.delivery_principal_binding_digest,
        segment_governance_set_digest="1" * 64,
        governance_carrier_artifact_digest=base.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=base.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=base.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    common = {name: getattr(old, name) for name in (
        "source_id", "source_digest", "semantic_projection_id", "semantic_projection_digest",
        "parent_projection_segment_id", "segment_id", "segment_text_artifact_id", "segment_text_artifact_digest",
        "segment_text_content_digest", "prepared_segment_index", "unicode_scalar_start", "unicode_scalar_end",
        "utf8_byte_start", "utf8_byte_end", "raw_segment_digest",
    )}
    generic = _generic_route(old, selection="5" * 64, detector="6" * 64)
    route = BootstrapDetectedSegmentLanguageRoute.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_language_route", schema_version=2, **common,
        profile_selection_digest="5" * 64, source_admission_evidence_digest=evidence.evidence_digest,
        detector_fingerprint="6" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=150_000,
        candidates=(LanguageCandidate(language="fr", probability_ppm=900_000, model_fingerprint="6" * 64),),
        selected_language="fr", manifest_route=generic,
    )
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=route, raw_segment_bytes=b"source",
    )
    segment = PreparedSegmentV2.model_validate({**base.segments[0].model_dump(mode="python"), "language_route": generic})
    route_set = SegmentLanguageRouteSet.create(source_id=base.source_id, source_digest=base.source_digest, routes=(generic,))
    body = base.model_dump(mode="python", exclude={"preparation_fingerprint"})
    body.update(segments=(segment,), segment_language_routes=route_set, segment_proofs=())
    prepared = PreparedSourceV2(**body, detected_proofs=(proof,),
                                preparation_fingerprint=contract_digest(b"memorii.semantic-ingestion.prepared-source.v1", body))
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
            return self.enabled and value == route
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
    store = SemanticIngestionAtomicStore(plane, writers, current_bootstrap_release_verifier=verifier)
    assertion = verifier.assert_current(authorization=authorization, release_evidence=release_evidence,
                                        assertion_phase="prepared_publication")
    args = dict(prepared_source=prepared, authority_pin=pin, release_evidence=release_evidence,
                language_evidence=evidence, segment_proofs=(proof,), operation_fence_binding=fence,
                authorization=authorization, release_assertion=assertion)
    verifier.enabled = False
    with pytest.raises(PreplanningStoreError, match="selected language authority"):
        store.publish_bootstrap_prepared_source_if_absent(**args)
    assert plane.get_record(store._prepared_source_record_id(admission.source_id, fence)) is None
    verifier.enabled = True
    assert store.publish_bootstrap_prepared_source_if_absent(**args) == (prepared, 1)
    assert store.publish_bootstrap_prepared_source_if_absent(**args) == (prepared, 1)
    reopened_plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(root))
    reopened_writers = SemanticWriterAdmissionStore(reopened_plane, bounded_preplanning_ownership_manifest())
    reopened = SemanticIngestionAtomicStore(reopened_plane, reopened_writers, current_bootstrap_release_verifier=verifier)
    assert reopened.load_prepared_source(source_id=admission.source_id, source_digest=admission.source_digest,
                                        operation_fence_binding=fence) == prepared
    view = reopened.load_bootstrap_graph_prepared_view(
        source_id=admission.source_id, source_digest=admission.source_digest, operation_fence_binding=fence,
    )
    assert view is not None and type(view).__name__ == "PreparedSource"
    assert view.preparation_fingerprint == prepared.preparation_fingerprint and view.segment_proofs == ()
    verifier.enabled = False
    with pytest.raises(PreplanningStoreError, match="authority is unavailable"):
        reopened.load_prepared_source(source_id=admission.source_id, source_digest=admission.source_digest,
                                      operation_fence_binding=fence)
