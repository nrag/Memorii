"""Partial preparations preserve unresolved source ranges through storage."""

import base64
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapAdmissionPin,
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    OperationFenceBinding,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.semantic_ingestion.bootstrap_graph_terminal_preparation import (
    build_bootstrap_graph_execution_stage_outcomes,
)
from memorii.core.semantic_ingestion.contracts import (
    CANONICAL_INGESTION_EXECUTION_GRAPH,
    IngestionExecutionManifest,
    LanguageCandidate,
)
from memorii.core.semantic_ingestion.model_graph_authority import (
    ModelGraphPreparedSourceAuthority,
    ModelPartialGraphTerminalHostAuthorityV4,
    validate_partial_terminal_coverage,
)
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    ModelTextPreparationRequest,
    encode_model_partial_prepared_source_v4,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from memorii.domain.enums import CommitStatus, MemoryDomain
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def test_partial_source_reopens_with_unresolved_coverage_and_selected_policy(tmp_path, monkeypatch):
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
            (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),),
        )

    monkeypatch.setattr(producer, "_source_language_decision", detect)
    source = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    assert isinstance(source, ModelPartialPreparedSourceV4)
    evidence = observation.bootstrap_language_evidence
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest="f" * 64, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id=source.source_id, source_digest=source.source_digest, operation_fence_binding_digest="1" * 64,
    )
    record = CanonicalMemoryRecord(
        memory_id="prepared", domain=MemoryDomain.TRANSCRIPT, text="", content={
            "source_id": source.source_id, "source_digest": source.source_digest,
            "preparation_fingerprint": source.preparation_fingerprint,
            "prepared_source_wire": base64.b64encode(encode_model_partial_prepared_source_v4(source)).decode("ascii"),
            "prepared_source_codec": "model_partial_prepared_source.v4",
            "bootstrap_authority_pin": pin.model_dump(mode="json"),
            "bootstrap_language_evidence": evidence.model_dump(mode="json"),
            "bootstrap_segment_proofs": [proof.model_dump(mode="json") for proof in source.detected_proofs],
        }, status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source",
    )
    storage = JsonlMemoryPlaneStore(tmp_path / "records")

    class SeedPolicy:
        def validate(self, records, current, authorization):
            assert not current and records == (record,) and authorization is None

    storage.install_governed_write_policy(SeedPolicy())
    storage.write_records((record,))
    retained = JsonlMemoryPlaneStore(tmp_path / "records").get_record("prepared")
    atomic = object.__new__(SemanticIngestionAtomicStore)
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: SimpleNamespace(text=text))
    atomic._current_bootstrap_release_verifier = SimpleNamespace(
        authorizes_detected_route=lambda route: route == source.detected_proofs[0].route,
        authorizes_model_segmentation_policy=lambda policy: policy == source.preparation_policy,
        authorizes_model_partial_source=lambda value: value == source,
    )
    loaded = atomic._load_prepared_source_record(retained, source.source_id, source.source_digest)
    assert loaded == source and loaded.unresolved[0].reason == "language_unsupported"
    terminal = ModelGraphPreparedSourceAuthority.create(
        prepared_source=loaded, execution_graph=CANONICAL_INGESTION_EXECUTION_GRAPH,
    )
    assert terminal.prepared_source.unresolved == source.unresolved
    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test",
    ), "delivery")
    fence = OperationFenceBinding.create(
        operation_id="operation", source_id=source.source_id, source_digest=source.source_digest,
        delivery_identity=identity,
    )
    host = ModelPartialGraphTerminalHostAuthorityV4.create(
        source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint,
        delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
        delivery_key_digest=fence.delivery_key_digest,
        execution_graph_fingerprint=CANONICAL_INGESTION_EXECUTION_GRAPH.graph_fingerprint,
        source_retention_attestation_digest=None, segment_language_routes=source.segment_language_routes,
        segment_governance_carriers=source.segment_governance_carriers,
        message_admission_carriers=source.message_admission_carriers,
        governance_carrier_artifact=source.governance_carrier_artifact, capability_bindings=(),
        required_outcome_scopes=source.governance_carrier_artifact.required_outcome_scopes,
        operation_fence_binding=fence, partial_source=source,
    )
    assert host.schema_version == 4 and host.partial_source == source
    replay = SimpleNamespace(
        replay_digest="2" * 64,
        source_normalization_request=SimpleNamespace(proposal_run=SimpleNamespace(
            proposal_payload=SimpleNamespace(normalized_proposals=()),
        )),
    )
    request = SimpleNamespace(request_digest="3" * 64, normalization_replay=replay, source_dependency_groups=())
    epoch = SimpleNamespace(
        epoch_digest="4" * 64, source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint, issued_server_time=datetime(2026, 1, 1, tzinfo=UTC),
    )
    attempt = SimpleNamespace(request_digest=request.request_digest, normalization_replay_digest=replay.replay_digest,
                              attempt_digest="5" * 64)
    lineage = SimpleNamespace(entries=(), latest_entry_by_group=(), request_digest=request.request_digest,
                              control_epoch_digest=epoch.epoch_digest, lineage_digest="6" * 64)
    outcomes, groups, blockers = build_bootstrap_graph_execution_stage_outcomes(
        request=request, control_epoch=epoch, host_authority=host, final_attempt=attempt,
        complete_lineage=lineage, group_constructions=(),
    )
    summary, = (item for item in outcomes if item.instance.stage == "source_summary_persistence")
    assert summary.status == "unresolved" and summary.reason_codes == ("partial_source_unresolved",)
    assert summary.artifact_digest == source.preparation_fingerprint
    assert not groups and not blockers
    manifest = SimpleNamespace(segment_language_routes=source.segment_language_routes,
                               source_outcomes=outcomes, transaction_group_outcomes=groups)
    validate_partial_terminal_coverage(source=source, manifest=manifest, final_status="unresolved")
    with pytest.raises(ValueError, match="coverage is incomplete"):
        validate_partial_terminal_coverage(source=source, manifest=manifest, final_status="fully_committed")
    committed = SimpleNamespace(instance=SimpleNamespace(stage="transaction_group_persistence"), status="committed")
    mixed_manifest = SimpleNamespace(segment_language_routes=source.segment_language_routes,
                                     source_outcomes=outcomes, transaction_group_outcomes=(("group", (committed,)),))
    validate_partial_terminal_coverage(source=source, manifest=mixed_manifest, final_status="partially_committed")
    with pytest.raises(ValueError, match="coverage is incomplete"):
        validate_partial_terminal_coverage(source=source, manifest=mixed_manifest, final_status="unresolved")
    atomic._prepared_source_record_id = lambda *_: "prepared"
    retained_for_fence = retained.model_copy(update={"content": {
        **retained.content, "prepared_source_codec": "model_captured_partial_source.v4",
        "capture_operation_fence": fence.model_dump(mode="json"),
    }})
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: retained_for_fence)
    original_loader = atomic._load_prepared_source_record
    atomic._load_prepared_source_record = lambda *_args, **_kwargs: source
    typed_manifest = IngestionExecutionManifest.model_construct(
        segment_language_routes=source.segment_language_routes, source_outcomes=outcomes,
        transaction_group_outcomes=groups,
    )
    assert atomic._require_partial_source_terminal_coverage(
        operation_fence=fence, manifest=typed_manifest, final_status="unresolved",
    ) == retained_for_fence
    with pytest.raises(PreplanningStoreError, match="terminal coverage is invalid"):
        atomic._require_partial_source_terminal_coverage(
            operation_fence=fence, manifest=typed_manifest, final_status="fully_committed",
        )
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: SimpleNamespace(text=text))
    atomic._load_prepared_source_record = original_loader
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: (_ for _ in ()).throw(AssertionError("live store read")))
    assert atomic._load_prepared_source_record(
        retained, source.source_id, source.source_digest,
        snapshot_records={source.source_id: SimpleNamespace(text=text)},
    ) == source
    base_id = "semantic_ingestion:prepared_source:" + sha256(source.source_id.encode()).hexdigest()
    atomic._load_prepared_source_record = lambda *_args, **_kwargs: source
    assert atomic._require_partial_source_terminal_coverage(
        operation_fence=fence, manifest=typed_manifest, final_status="unresolved",
        snapshot_records={base_id: retained_for_fence},
    ) == retained_for_fence
    atomic._load_prepared_source_record = original_loader
    atomic._memory_plane = SimpleNamespace(get_record=lambda _: SimpleNamespace(text=text))
    atomic._current_bootstrap_release_verifier.authorizes_model_segmentation_policy = lambda _: False
    with pytest.raises(PreplanningStoreError, match="segmentation authority is unavailable"):
        atomic._load_prepared_source_record(retained, source.source_id, source.source_digest)
