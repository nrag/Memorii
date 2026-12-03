"""Verified startup of an isolated governed certification writer and graph reader."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from hashlib import sha256

from memorii.core.memory_evolution.bootstrap_profile import verify_bootstrap_profile
from memorii.core.memory_evolution.delivery_coordinate_migration import (
    DeliveryCoordinateMigrationCheckpoint,
    activate_migration,
    build_migration_plan,
    certify_migration,
)
from memorii.core.memory_evolution.graph_observation_host import (
    ProtectedGraphObservationConfiguration,
    build_host_graph_observation_runtime,
)
from memorii.core.memory_evolution.graph_records import canonical_graph_codec_manifest
from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
from memorii.core.memory_evolution.observation_activation_configuration import (
    ObservationActivationTargetConfiguration,
    VerifiedObservationActivationTarget,
)
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    writer_admission_from_record,
    writer_admission_memory_id,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.provider.factory import build_provider_memory_service_from_env
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.scoped_context.authority import ScopedHostReadAuthority
from memorii.core.semantic_ingestion.capability import (
    BuiltInLocalHostSemanticIngestionCapability,
    build_authorized_local_semantic_runtime,
)
from memorii.core.semantic_ingestion.catalog_authority import ResolvedStructuredSubmissionAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedCapabilityMonitoringAuthority,
    VerifiedProductionHostAuthority,
    capability_monitoring_authority_is_current,
    verified_capability_monitoring_authority_inputs,
    verified_production_authority_inputs,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView

_WRITER_ADMISSION_ID = "memorii-live-certification-writer"
_EVIDENCE_ONLY_ADMISSION_ID = "memorii-provider-semantic-writer-v1"
_INITIAL_MONITOR_RECORD_KINDS = frozenset({
    "semantic_ingestion_capability_authorization_checkpoint",
    "semantic_ingestion_capability_initial_freshness",
    "semantic_ingestion_capability_status",
})


def _admit_verified_writer(store: SemanticWriterAdmissionStore, *, writer_fingerprint: str) -> None:
    graph_schema = canonical_graph_codec_manifest().manifest_fingerprint
    current = store.current()
    if current.active_runtime_mode == "verified_semantic":
        if (
            current.admission_id != _WRITER_ADMISSION_ID
            or current.active_writer_implementation_fingerprint != writer_fingerprint
            or current.accepted_graph_schema_fingerprint != graph_schema
        ):
            raise ValueError("certification writer differs from the selected activation target")
        return
    if (
        current.active_runtime_mode != "evidence_only"
        or current.admission_id != _EVIDENCE_ONLY_ADMISSION_ID
        or current.writer_epoch != 1
        or current.activation_digest is not None
    ):
        raise ValueError("certification writer has an invalid startup predecessor")

    plan = build_migration_plan(
        migration_plan_id="live-certification-empty-writer",
        source_writer_epoch=current.writer_epoch,
        legacy_snapshot_token=sha256(encode_typed_value(())).hexdigest(),
        entries=(),
    )
    checkpoint_fields = {
        "migration_plan_id": plan.migration_plan_id,
        "plan_digest": plan.plan_digest,
        "completed_entry_digests": (),
        "target_generation": plan.target_writer_epoch,
    }
    checkpoint = DeliveryCoordinateMigrationCheckpoint(
        **checkpoint_fields,
        checkpoint_digest=sha256(encode_typed_value(checkpoint_fields)).hexdigest(),
    )
    certificate = certify_migration(
        plan, checkpoint, independent_verifier_fingerprint="memorii-live-certification-empty-delivery-inventory",
    )
    # The writer validates the empty legacy inventory against the retained store.
    store.transition(
        expected=store.commit_binding(current),
        admission_id=_WRITER_ADMISSION_ID,
        runtime_mode="verified_semantic",
        writer_implementation_fingerprint=writer_fingerprint,
        graph_schema_fingerprint=graph_schema,
        migration_activation=activate_migration(plan, certificate),
        migration_plan=plan,
        migration_checkpoint=checkpoint,
        migration_certificate=certificate,
        target_records=(),
    )


def open_live_certification_writer(
    *,
    memory_plane: MemoryPlaneService,
    authority: VerifiedProductionHostAuthority,
    now_provider: Callable[[], datetime],
    scoped_read_authority: ScopedHostReadAuthority,
    graph_configuration: ProtectedGraphObservationConfiguration,
    monitoring_authorities: tuple[VerifiedCapabilityMonitoringAuthority, ...],
    revoked_view: RefreshingRevokedIdentityView,
    structured_grants: tuple[ResolvedStructuredSubmissionAuthority, ...] = (),
) -> ProviderMemoryService:
    """Activate the installed signed writer and attach its own protected reader."""
    capability, material, _ = verified_production_authority_inputs(authority)
    ownership = material.ownership_intake_authority
    if (
        not isinstance(capability, BuiltInLocalHostSemanticIngestionCapability)
        or type(capability.observation_activation_target_configuration) is not ObservationActivationTargetConfiguration
        or ownership is None
        or not ownership.governed_entity_statements
        or ownership.extraction_model is None
        or ownership.extraction_model_release_sha256 is None
    ):
        raise ValueError("certification writer requires signed governed ownership authority")

    profile = verify_bootstrap_profile(material)
    preflight = build_authorized_local_semantic_runtime(
        authorization_bytes=capability.authorization_bytes,
        authorization_verifier=capability.authorization_verifier,
        policy_provider=capability.policy_provider,
    )
    now = now_provider()
    if preflight.verify_authorization(profile=profile, use_point="activation", server_time=now) is None:
        raise ValueError("certification writer deployment authorization is unavailable")
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()).for_extraction_model(
        ownership.extraction_model, release_sha256=ownership.extraction_model_release_sha256,
    )
    fingerprint = CurrentBootstrapV3InstalledLanes(resource_policy=policy).proposal_capability_fingerprint
    policies, _, evidence = verified_capability_monitoring_authority_inputs(monitoring_authorities)
    selected = tuple(
        (monitor, baseline) for monitor, configured_policy, baseline in zip(monitoring_authorities, policies, evidence, strict=True)
        if configured_policy.capability_fingerprint == fingerprint
    )
    if len(selected) != 1:
        raise ValueError("certification writer requires current monitoring for the selected model")
    monitor, baseline = selected[0]
    if not capability_monitoring_authority_is_current(monitor, server_time=now):
        raise ValueError("certification writer requires current monitoring for the selected model")

    _, records = memory_plane.read_write_snapshot()
    writer_record = next((record for record in records if record.memory_id == writer_admission_memory_id()), None)
    if writer_record is None and records:
        raise ValueError("certification writer requires an empty unbound store")
    if writer_record is not None:
        retained, _ = writer_admission_from_record(writer_record)
        if retained.admission_id == _EVIDENCE_ONLY_ADMISSION_ID:
            if (
                retained.active_runtime_mode != "evidence_only" or retained.writer_epoch != 1
                or retained.activation_digest is not None
                or any(
                    record is not writer_record and record.source_kind not in _INITIAL_MONITOR_RECORD_KINDS
                    for record in records
                )
            ):
                raise ValueError("certification writer requires an empty startup predecessor")
        elif retained.admission_id != _WRITER_ADMISSION_ID or retained.active_runtime_mode != "verified_semantic":
            raise ValueError("certification writer cannot open another writer's store")

    service = build_provider_memory_service_from_env(
        memory_plane=memory_plane,
        now_provider=now_provider,
        verified_production_host_authority=authority,
        scoped_read_authority=scoped_read_authority,
        verified_capability_monitoring_authorities=monitoring_authorities,
        revoked_view=revoked_view,
        catalog_read_suppression_view=revoked_view.sample_snapshot,
    )
    runtime = service._composed_semantic_runtime
    if runtime is None:
        raise ValueError("certification writer has no authorized runtime")
    target, history, writer, store = (
        runtime.observation_activation_target, runtime.typed_value_registry_history,
        runtime.writer_admission, runtime.atomic_store,
    )
    normalization = runtime.source_normalization_host_bundle
    if (
        type(target) is not VerifiedObservationActivationTarget or history is None or writer is None or store is None
        or normalization is None or normalization.bootstrap_v3_resource_policy != policy
    ):
        raise ValueError("certification writer runtime differs from the selected activation and model")
    observation = build_host_graph_observation_runtime(
        configuration=graph_configuration,
        memory_plane=memory_plane,
        atomic_store=store,
        registry_history=history,
        activation_target=target,
        now_provider=now_provider,
        revoked_view=revoked_view,
    )
    _admit_verified_writer(writer, writer_fingerprint=target.identity.writer_fingerprint)
    if structured_grants:
        service.ensure_catalog_seed_genesis()
        for grant in structured_grants:
            service.provision_structured_submission_authority(authority=grant)
    binding = service.activate_observation_ledger()
    status = store.current_capability_status(fingerprint)
    if (
        binding.runtime_mode != "verified_semantic" or binding.activation_digest is None
        or status is None or status[0].status != "active"
        or not service._capability_monitor.has_verified_initialization(evidence=baseline)
        or not capability_monitoring_authority_is_current(monitor, server_time=now_provider())
    ):
        raise ValueError("certification writer did not activate with current signed model authority")
    service._graph_observation_runtime = observation
    if not service.has_governed_certification_authority(authority):
        raise ValueError("certification writer authority is incomplete")
    return service
