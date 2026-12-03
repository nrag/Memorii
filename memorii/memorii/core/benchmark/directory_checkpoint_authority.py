"""Launcher-authorized diagnostic writer startup; never a production trust root."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.bootstrap_profile import (
    CurrentBootstrapReleaseAssertion,
    HostBootstrapMaterialPresentation,
    HostVerifiedBootstrapMaterial,
    HostVerifiedBootstrapReleaseEvidence,
    verify_bootstrap_profile,
)
from memorii.core.memory_evolution.capability_monitoring import (
    CAPABILITY_MONITOR_SEQUENTIAL_IMPLEMENTATION_FINGERPRINT,
    CapabilityAuthorizationCheckpoint,
    CapabilityEvidenceWindow,
    CapabilityMonitor,
    CapabilityMonitoringPolicy,
    SequentialTestManifest,
)
from memorii.core.memory_evolution.delivery_coordinate_migration import (
    DeliveryCoordinateMigrationCheckpoint,
    activate_migration,
    build_migration_plan,
    certify_migration,
)
from memorii.core.memory_evolution.deployment_authorization import Ed25519DeploymentAuthorizationKeyring
from memorii.core.memory_evolution.directory_source import OwnershipSourceVerifier
from memorii.core.memory_evolution.ingestion_contracts import decode_artifact, decode_typed_value, encode_typed_value
from memorii.core.memory_evolution.observation_activation_configuration import (
    ObservationActivationTargetConfiguration,
    VerifiedObservationActivationTarget,
    resolve_verified_observation_activation_target,
)
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    verify_configured_typed_value_registry_history,
)
from memorii.core.memory_evolution.typed_value_registry_history import ProtectedTypedValueRegistryHistory
from memorii.core.memory_evolution.writer_admission import SemanticWriterAdmissionStore, writer_admission_memory_id
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.scoped_context.authority import ScopedHostReadAuthority
from memorii.core.semantic_ingestion.capability import (
    BuiltInLocalHostSemanticIngestionCapability,
    SemanticDeploymentAuthorizationUse,
    SemanticIngestionRuntimeAuthorization,
)
from memorii.core.semantic_ingestion.contracts import TrustPolicySnapshot, contract_digest
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.egress import EgressPolicyProvider
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.tools.semantic_ingestion_acceptance_watermark_store import TraceabilityReleaseWatermarkStore
from memorii.tools.semantic_ingestion_traceability_registry import TraceabilityRegistry
from memorii.tools.semantic_ingestion_traceability_release import (
    TraceabilityGateAuthorized,
    VerifierHeldTrustMaterial,
    verify_release_gate,
)

if TYPE_CHECKING:
    from memorii.core.memory_evolution.graph_observation_paging import AuthenticatedGraphObservationPagingRuntime


class DiagnosticActivationAssertion(BaseModel):
    """Signed by the launcher, with verifier key provisioned separately."""

    purpose: Literal["directory_checkpoint"]
    wheel_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    fixture_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    storage_path: str = Field(min_length=1)
    target_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    release_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    profile_manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    profile_verification_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    bootstrap_evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    issued_at: datetime
    expires_at: datetime
    signing_key_reference: str = Field(min_length=1)
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_interval(self) -> DiagnosticActivationAssertion:
        if (
            self.issued_at.utcoffset() is None
            or self.expires_at.utcoffset() is None
            or self.expires_at <= self.issued_at
        ):
            raise ValueError("diagnostic activation interval is invalid")
        return self

    def signing_preimage(self) -> bytes:
        digest = contract_digest(
            b"memorii.directory-checkpoint.activation.v1", self.model_dump(mode="python", exclude={"signature"})
        )
        return b"memorii.directory-checkpoint.activation.signature.v1\0" + digest.encode("ascii")


@dataclass(frozen=True)
class DiagnosticReleaseInputs:
    registry: TraceabilityRegistry
    bootstrap_artifact: bytes
    recovery_artifact: bytes
    lifecycle_artifact: bytes
    release_artifact: bytes
    active_pointer_artifact: bytes
    release_history_artifact: bytes
    verifier_material: VerifierHeldTrustMaterial
    watermark_store: TraceabilityReleaseWatermarkStore
    historical_release_artifacts: tuple[bytes, ...] = ()
    recovery_artifacts: tuple[bytes, ...] | None = None
    expected_release_roots: dict[str, str] | None = None


@dataclass(frozen=True)
class DiagnosticCheckpointAuthority:
    """Protected launcher inputs; no signing key or trust anchor is shipped."""

    assertion_bytes: bytes
    public_keys: dict[str, bytes]
    verified_wheel_sha256: str
    verified_fixture_sha256: str
    storage_path: Path
    release: DiagnosticReleaseInputs


class _Verifier:
    def __init__(
        self, authority: DiagnosticCheckpointAuthority, capability: BuiltInLocalHostSemanticIngestionCapability
    ) -> None:
        self.authority = authority
        self.capability = capability
        self.assertion = DiagnosticActivationAssertion.model_validate_json(authority.assertion_bytes)
        self.keys = Ed25519DeploymentAuthorizationKeyring(authority.public_keys)
        self._verified_registry: ProtectedTypedValueRegistryHistory | None = None

    def check(self, server_time: datetime) -> HostVerifiedBootstrapMaterial:
        a, c = self.authority, self.capability
        s = self.assertion
        if server_time.utcoffset() is None or not (s.issued_at <= server_time < s.expires_at):
            raise ValueError("diagnostic activation is not current")
        if not self.keys.verify(
            signing_key_reference=s.signing_key_reference, preimage=s.signing_preimage(), signature=s.signature
        ):
            raise ValueError("diagnostic activation signature is invalid")
        if (
            not a.storage_path.is_absolute()
            or a.storage_path.resolve() != a.storage_path
            or s.storage_path != str(a.storage_path)
        ):
            raise ValueError("diagnostic storage path mismatch")
        if s.wheel_sha256 != a.verified_wheel_sha256 or s.fixture_sha256 != a.verified_fixture_sha256:
            raise ValueError("diagnostic launcher binding mismatch")
        target = c.observation_activation_target_configuration
        if (
            type(target) is not ObservationActivationTargetConfiguration
            or target.selected_manifest_sha256 != s.target_manifest_sha256
            or c.typed_value_registry_configuration is None
        ):
            raise ValueError("diagnostic target configuration mismatch")
        history = self._verified_registry
        if history is None:
            history = verify_configured_typed_value_registry_history(c.typed_value_registry_configuration)
        verified_target = resolve_verified_observation_activation_target(target, history)
        if (
            type(verified_target) is not VerifiedObservationActivationTarget
            or verified_target.manifest.memorii_wheel_sha256 != s.wheel_sha256
        ):
            raise ValueError("diagnostic target wheel mismatch")
        # The signed target rehashes the entire installed Memorii payload on
        # each use. Reuse only a compiled registry whose sources it rechecks.
        publication_inputs = c.typed_value_registry_configuration.publications
        if (
            self._verified_registry is None
            and len(publication_inputs) == 1
            and publication_inputs[0].source_package_root == target.deployment_configuration.installation_root
            and all(
                row.relative_path.startswith("memorii/")
                for row in verified_target.publication.verified_decoder_sources.manifest.files
            )
        ):
            self._verified_registry = history
        r = a.release
        result = verify_release_gate(
            registry=r.registry,
            bootstrap_artifact=r.bootstrap_artifact,
            recovery_artifact=r.recovery_artifact,
            lifecycle_artifact=r.lifecycle_artifact,
            release_artifact=r.release_artifact,
            verifier_material=r.verifier_material,
            active_pointer_artifact=r.active_pointer_artifact,
            release_history_artifact=r.release_history_artifact,
            historical_release_artifacts=r.historical_release_artifacts,
            recovery_artifacts=r.recovery_artifacts,
            watermark_store=r.watermark_store,
            expected_release_roots=r.expected_release_roots,
            now=server_time,
        )
        if not isinstance(result, TraceabilityGateAuthorized) or result.release_digest != s.release_digest:
            raise ValueError("diagnostic release authorization unavailable")
        material = c.bootstrap_material_presentation.material
        if material.trust_domain != "scenario_test" or material.release_evidence.trust_domain != "scenario_test":
            raise ValueError("diagnostic bootstrap trust domain mismatch")
        profile = verify_bootstrap_profile(material)
        # The legacy traceability gate pins its own v1 profile coordinate.
        # The launcher separately signs the installed v2 profile and joins
        # both authorities; the legacy gate alone does not authorize v2.
        gate_profile = r.verifier_material.bootstrap_profile_coordinate
        lifecycle = decode_typed_value(decode_artifact(r.lifecycle_artifact).canonical_value_bytes)
        evidence = material.release_evidence
        if (
            not profile.enabled
            or profile.verification_digest != s.profile_verification_digest
            or profile.artifacts.profile_manifest.profile_digest != s.profile_manifest_digest
            or evidence.evidence_digest != s.bootstrap_evidence_digest
            or evidence.bootstrap_anchor_digest != profile.artifacts.profile_manifest.component_root_digest
            or evidence.external_root_digest != r.verifier_material.bootstrap_profile_trust_anchor_digest
            or not isinstance(gate_profile, dict)
            or gate_profile.get("profile_id") != profile.coordinate.profile_id
            or not isinstance(lifecycle, dict)
            or evidence.active_lifecycle_snapshot_digest != lifecycle.get("lifecycle_root_digest")
        ):
            raise ValueError("diagnostic bootstrap profile mismatch")
        return material

    def verify(
        self,
        *,
        presentation: HostBootstrapMaterialPresentation,
        required_trust_domain: Literal["production", "local_level2", "scenario_test"],
        server_time: datetime,
    ) -> HostVerifiedBootstrapMaterial | None:
        if required_trust_domain != "scenario_test" or presentation != self.capability.bootstrap_material_presentation:
            return None
        return self.check(server_time)


class _DeploymentVerifier:
    def __init__(self, verifier: _Verifier) -> None:
        self.verifier = verifier

    def verify(
        self, *, authorization_bytes: bytes, use: SemanticDeploymentAuthorizationUse, server_time: datetime
    ) -> SemanticIngestionRuntimeAuthorization | None:
        v = self.verifier
        if authorization_bytes != v.authority.assertion_bytes:
            return None
        material = v.check(server_time)
        profile = verify_bootstrap_profile(material)
        if (
            use.profile_manifest_digest != profile.artifacts.profile_manifest.profile_digest
            or use.verified_bootstrap_release_digest != profile.verification_digest
        ):
            return None
        s = v.assertion
        body = {
            "authorization_digest": sha256(authorization_bytes).hexdigest(),
            "target_profile_manifest_digest": use.profile_manifest_digest,
            "verified_bootstrap_release_digest": use.verified_bootstrap_release_digest,
            "deployment_artifact_digest": s.target_manifest_sha256,
            "authority_snapshot_digest": s.release_digest,
            "active_epoch": 1,
            "expires_at": s.expires_at,
            "signer_id": s.signing_key_reference,
        }
        return SemanticIngestionRuntimeAuthorization(
            **body,
            decision_digest=contract_digest(b"memorii.semantic-ingestion.verified-deployment-authorization.v1", body),
        )


class _CurrentReleaseVerifier:
    """Revalidate the diagnostic release at each bootstrap write use."""

    def __init__(self, verifier: _Verifier, now_provider: Callable[[], datetime]) -> None:
        self._verifier = verifier
        self._now_provider = now_provider

    def assert_current(
        self,
        *,
        authorization: object,
        release_evidence: HostVerifiedBootstrapReleaseEvidence,
        assertion_phase: Literal["prepared_publication", "pre_handoff_retry", "writer_handoff"],
    ) -> CurrentBootstrapReleaseAssertion:
        material = self._verifier.check(self._now_provider())
        if release_evidence != material.release_evidence:
            raise ValueError("diagnostic bootstrap release evidence mismatch")
        body = {
            "coordinate": release_evidence.coordinate.model_dump(mode="python"),
            "signed_release_digest": release_evidence.signed_release_digest,
            "bootstrap_anchor_digest": release_evidence.bootstrap_anchor_digest,
            "active_lifecycle_snapshot_digest": release_evidence.active_lifecycle_snapshot_digest,
            "assertion_phase": assertion_phase,
            "assertion_nonce": token_hex(16),
        }
        return CurrentBootstrapReleaseAssertion(
            **body,
            assertion_digest=sha256(
                b"memorii.semantic_ingestion.current_bootstrap_release_assertion.v1\0" + encode_typed_value(body)
            ).hexdigest(),
        )


class _InitialWriterActivation:
    def activate_initial_writer(self, *, writers: object, now_provider: Callable[[], datetime]) -> None:
        if not isinstance(writers, SemanticWriterAdmissionStore):
            raise TypeError("diagnostic writer authority is invalid")
        current = writers.current()
        if current.active_runtime_mode == "verified_semantic":
            return
        if current.active_runtime_mode != "evidence_only":
            raise ValueError("diagnostic writer predecessor is invalid")
        _, records = writers._memory_plane.read_write_snapshot()
        if len(records) != 1 or records[0].memory_id != writer_admission_memory_id():
            raise ValueError("diagnostic initial writer requires an empty predecessor")
        plan = build_migration_plan(
            migration_plan_id="directory-checkpoint-initial-writer",
            source_writer_epoch=current.writer_epoch,
            legacy_snapshot_token=sha256(encode_typed_value(())).hexdigest(),
            entries=(),
        )
        body = {
            "migration_plan_id": plan.migration_plan_id,
            "plan_digest": plan.plan_digest,
            "completed_entry_digests": (),
            "target_generation": current.writer_epoch + 1,
        }
        checkpoint = DeliveryCoordinateMigrationCheckpoint(
            **body, checkpoint_digest=sha256(encode_typed_value(body)).hexdigest()
        )
        certificate = certify_migration(
            plan, checkpoint, independent_verifier_fingerprint="directory-checkpoint-empty-writer"
        )
        writers.transition(
            expected=writers.commit_binding(current),
            admission_id="scenario-semantic-writer",
            runtime_mode="verified_semantic",
            writer_implementation_fingerprint="scenario-local-semantic-runtime",
            graph_schema_fingerprint="memorii-semantic-graph-v1",
            migration_activation=activate_migration(plan, certificate),
            migration_plan=plan,
            migration_checkpoint=checkpoint,
            migration_certificate=certificate,
            target_records=(),
        )


def _initialize_verified_checkpoint_capability(
    *, verifier: _Verifier, writers: SemanticWriterAdmissionStore, now_provider: Callable[[], datetime],
    resource_policy: VerifiedBootstrapV3ResourcePolicy | None,
) -> None:
    """Authorize controlled extraction on the already verified diagnostic deployment."""
    verifier.check(now_provider())
    assertion = verifier.assertion
    if resource_policy is None:
        resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    fingerprint = CurrentBootstrapV3InstalledLanes(resource_policy=resource_policy).proposal_capability_fingerprint
    implementation = CAPABILITY_MONITOR_SEQUENTIAL_IMPLEMENTATION_FINGERPRINT
    policy = CapabilityMonitoringPolicy.create(
        capability_fingerprint=fingerprint,
        monitoring_policy_revision="directory-checkpoint-verified-installation-v1",
        maximum_independent_label_age=timedelta(days=1),
        maximum_canary_success_age=timedelta(days=1),
        minimum_labeled_clusters_per_window=1,
        label_window=timedelta(days=1),
        paused_traffic_grace_period=timedelta(hours=1),
        label_pipeline_outage_grace_period=timedelta(hours=1),
        stale_evidence_action="evidence_only",
        metric_gates=(),
        family_wise_alpha_budget="0.05",
        sequential_test_manifest=SequentialTestManifest.create(
            method="time_uniform_confidence_sequence",
            bounded_value_lower="0", bounded_value_upper="1",
            spending_rule_id="inverse_quadratic_union_bound_v1", implementation_fingerprint=implementation,
        ),
        breach_action="evidence_only",
        activation_mode="verified_installation",
    )
    evidence = CapabilityEvidenceWindow.create(
        capability_fingerprint=fingerprint,
        monitoring_policy_digest=policy.policy_digest,
        sequential_implementation_fingerprint=implementation,
        observations=(), latest_independent_label_at=None, latest_canary_success_at=None,
        traffic_state="active", traffic_state_changed_at=assertion.issued_at,
        label_pipeline_state="healthy", label_pipeline_state_changed_at=assertion.issued_at,
    )
    body = {
        "capability_fingerprint": fingerprint,
        "monitoring_policy_digest": policy.policy_digest,
        "deployment_authorization_digest": sha256(assertion.signing_preimage()).hexdigest(),
        "deployment_artifact_raw_digest": sha256(verifier.authority.assertion_bytes).hexdigest(),
        "target_artifact_digest": assertion.target_manifest_sha256,
        "approval_release_digest": assertion.release_digest,
        "expires_at": assertion.expires_at,
        "signer_subject_id": "directory-checkpoint-launcher",
        "signing_key_reference": assertion.signing_key_reference,
        "authority_snapshot_digest": assertion.bootstrap_evidence_digest,
        "active_epoch": 1,
    }
    checkpoint = CapabilityAuthorizationCheckpoint(
        **body,
        checkpoint_digest=contract_digest(b"memorii.semantic-ingestion.capability-authorization-checkpoint.v1", body),
    )
    CapabilityMonitor(
        writers=writers, now=now_provider, policies=(policy,), authorization_checkpoints=(checkpoint,),
    ).initialize_active_from_verified_evidence(evidence=evidence)


def open_directory_checkpoint_writer(
    *,
    authority: DiagnosticCheckpointAuthority,
    capability: BuiltInLocalHostSemanticIngestionCapability,
    now_provider: Callable[[], datetime],
    source_verifier: OwnershipSourceVerifier | None = None,
    source_only: bool = False,
    egress_policy: EgressPolicyProvider | None = None,
    report_policy_digest: str | None = None,
    scoped_read_authority: ScopedHostReadAuthority | None = None,
    ownership_trust_policy: TrustPolicySnapshot | None = None,
    provision_scoped_read: Callable[[ProviderMemoryService], None] | None = None,
    governed_entity_statements: bool = False,
    graph_observation_runtime_factory: Callable[[ProviderMemoryService], AuthenticatedGraphObservationPagingRuntime] | None = None,
) -> ProviderMemoryService:
    """Verify all provisioned authority before opening or creating the store."""
    verifier = _Verifier(authority, capability)
    verifier.check(now_provider())
    reopening = authority.storage_path.exists()
    if provision_scoped_read is not None and (source_only or scoped_read_authority is None or reopening):
        raise ValueError("directory read authority requires a fresh ranked writer")
    capability = replace(
        capability,
        authorization_bytes=authority.assertion_bytes,
        authorization_verifier=_DeploymentVerifier(verifier),
        current_bootstrap_release_verifier=_CurrentReleaseVerifier(verifier, now_provider),
        initial_writer_activation=_InitialWriterActivation(),
        verified_typed_value_registry_history=None,
    )
    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(authority.storage_path))
    suppression = RefreshingRevokedIdentityView(authority.storage_path / "control")
    service = ProviderMemoryService._from_scenario_test_host(
        memory_plane=plane,
        host_bootstrap_capability=capability,
        host_bootstrap_material_verifier=verifier,
        now_provider=now_provider,
        scoped_read_authority=scoped_read_authority,
        revoked_view=suppression,
        catalog_read_suppression_view=suppression.sample_snapshot,
        _ownership_source_verifier=source_verifier,
        _ownership_admit_only=source_only,
        _ownership_egress_policy=egress_policy,
        _ownership_report_policy_digest=report_policy_digest,
        _ownership_read_trust_policy=ownership_trust_policy,
        _governed_entity_statements=governed_entity_statements,
    )
    if provision_scoped_read is not None:
        provision_scoped_read(service)
    if reopening:
        service.verify_retained_observation_ledger()
    else:
        service.activate_observation_ledger()
    if not source_only and capability.source_normalization_host_bundle_builder is not None and egress_policy is not None:
        runtime = service._composed_semantic_runtime
        normalization = None if runtime is None else runtime.source_normalization_host_bundle
        if normalization is None:
            raise ValueError("directory checkpoint normalization is unavailable")
        _initialize_verified_checkpoint_capability(
            verifier=verifier, writers=service._semantic_writer_admission, now_provider=now_provider,
            resource_policy=normalization.bootstrap_v3_resource_policy,
        )
    if graph_observation_runtime_factory is not None:
        verifier.check(now_provider())
        service._graph_observation_runtime = graph_observation_runtime_factory(service)
    return service
