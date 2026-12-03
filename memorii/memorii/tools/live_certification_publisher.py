"""Compose the installed native publisher from protected machine inputs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from os import getenv
from pathlib import Path
from tempfile import mkdtemp

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.directory_checkpoint_transport import (
    DirectoryCheckpointPolicyProvider,
    build_directory_checkpoint_arbitration_policy,
    build_governed_live_normalization,
)
from memorii.core.benchmark.governed_execution_evidence import GovernedExecutionIdentity, governed_execution_identity
from memorii.core.benchmark.live_certification_grants import (
    CertificationScenarioPorts,
    SignedCertificationScenarioGrant,
    verify_scenario_grant,
)
from memorii.core.benchmark.live_certification_writer import open_live_certification_writer
from memorii.core.benchmark.memory_evolution_runtime.native_session import NativeSessionAccess
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import RuntimeScenarioInputs
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import DirectoryFixtureArchiveEntry
from memorii.core.memory_evolution.bootstrap_profile import HostBootstrapMaterialVerifier
from memorii.core.memory_evolution.graph_observation_host import ProtectedGraphObservationConfiguration
from memorii.core.memory_evolution.observation_activation_configuration import (
    ObservationActivationTargetConfiguration,
    VerifiedObservationActivationTarget,
    resolve_verified_observation_activation_target,
)
from memorii.core.memory_evolution.observation_activation_target import (
    DeploymentConfiguration,
    DeploymentVerificationReceipt,
)
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    verify_configured_typed_value_registry_history,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.scoped_context.authority import ScopedHostReadAuthority
from memorii.core.semantic_ingestion.capability import BuiltInLocalHostSemanticIngestionCapability
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedCapabilityMonitoringAuthority,
    build_verified_production_host_authority,
    verified_production_authority_inputs,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_normalization_host import SourceNormalizationHostBundleBuilder
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.tools.benchmark_suites.runtime_dependencies import DirectoryFixtureEnrollment
from memorii.tools.live_certification_policy import LiveCertificationRuntimeInputs


@dataclass(frozen=True)
class LiveCertificationScenarioMachineInputs:
    """Preissued grants and protected read configuration for one scenario."""

    grant: SignedCertificationScenarioGrant
    ports: CertificationScenarioPorts
    scoped_read_authority: ScopedHostReadAuthority
    graph_configuration: ProtectedGraphObservationConfiguration
    monitoring_authorities: tuple[VerifiedCapabilityMonitoringAuthority, ...]


@dataclass(frozen=True)
class LiveCertificationPublisherConfiguration:
    """Returned by the pinned deployment module after installed bootstrap."""

    capability: BuiltInLocalHostSemanticIngestionCapability
    bootstrap_verifier: HostBootstrapMaterialVerifier
    fixture_enrollment: DirectoryFixtureEnrollment
    scenario_verification_key: Ed25519PublicKey
    scenario_grants: Callable[
        [int, int, int, DirectoryFixtureArchiveEntry, RuntimeScenarioInputs], LiveCertificationScenarioMachineInputs
    ]


@dataclass(frozen=True)
class PreparedLiveCertificationPublisher:
    runtime: LiveCertificationRuntimeInputs
    execution_identity: GovernedExecutionIdentity


def _server_now() -> datetime:
    return datetime.now(UTC)


def build_live_certification_publisher(
    installed: LiveCertificationPublisherConfiguration,
    *,
    configuration: DeploymentConfiguration,
    receipt: DeploymentVerificationReceipt,
    extraction_model: str,
    extraction_model_release_sha256: str,
) -> PreparedLiveCertificationPublisher:
    """Verify one deployment and open only signed scenario stores under it."""
    if type(installed) is not LiveCertificationPublisherConfiguration:
        raise TypeError("live certification publisher configuration is unavailable")
    if not isinstance(installed.scenario_verification_key, Ed25519PublicKey):
        raise TypeError("live certification requires a machine scenario verification key")
    capability = installed.capability
    if not isinstance(capability, BuiltInLocalHostSemanticIngestionCapability):
        raise TypeError("live certification requires a built-in installed host capability")
    target = capability.observation_activation_target_configuration
    registry = capability.typed_value_registry_configuration
    if (
        type(target) is not ObservationActivationTargetConfiguration
        or target.deployment_configuration != configuration
        or target.deployment_verification_receipt != receipt
        or registry is None
    ):
        raise ValueError("live certification publisher differs from the measured deployment")
    if (
        capability.source_normalization_host_bundle_builder is not None
        or capability.source_normalization_host_bundle_builder_factory is not None
        or capability.initial_writer_activation is not None
        or capability.capability_status_activation is not None
        or capability.bootstrap_graph_host_bundle_builder is not None
    ):
        raise ValueError("live certification publisher owns the scenario writer and normalization")
    history = verify_configured_typed_value_registry_history(registry)
    activation = resolve_verified_observation_activation_target(target, history)
    if type(activation) is not VerifiedObservationActivationTarget:
        raise ValueError("live certification requires signed observation activation")
    wheel = next((row for row in receipt.distributions if row.normalized_name == "memorii"), None)
    if wheel is None or activation.manifest.memorii_wheel_sha256 != wheel.wheel_sha256:
        raise ValueError("live certification signed activation differs from the installed wheel")

    normalizers: dict[MemoryPlaneService, SourceNormalizationHostBundleBuilder] = {}

    def select_normalizer(plane: MemoryPlaneService) -> SourceNormalizationHostBundleBuilder:
        builder = normalizers.pop(plane, None)
        if builder is None:
            raise ValueError("live certification scenario normalization is unavailable")
        return builder

    # The verified capability keeps the exact policy shared by the scenario
    # writer and the normalization authority throughout the replicate.
    policy_at = _server_now()
    scenario_capability = replace(
        capability,
        source_normalization_host_bundle_builder_factory=select_normalizer,
        verified_typed_value_registry_history=history,
        policy_provider=DirectoryCheckpointPolicyProvider(build_directory_checkpoint_arbitration_policy(
            policy_at, governed_entity_statements=True, governed_branch_actions=True,
        )),
    )
    authority = build_verified_production_host_authority(
        host_bootstrap_capability=scenario_capability,
        host_bootstrap_material_verifier=installed.bootstrap_verifier,
        server_time=policy_at,
    )
    if authority is None:
        raise ValueError("live certification production host verification failed")
    _, material, ingress = verified_production_authority_inputs(authority)
    ownership = material.ownership_intake_authority
    if ownership is None or (
        ownership.extraction_model, ownership.extraction_model_release_sha256,
    ) != (extraction_model, extraction_model_release_sha256):
        raise ValueError("live certification extraction model differs from production authority")
    identity = governed_execution_identity(authority, activation)
    resources = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())

    def open_scenario(
        seed: int, replicate: int, storage: Path, index: int, entry: DirectoryFixtureArchiveEntry,
        visible: RuntimeScenarioInputs,
    ) -> NativeSessionAccess:
        invocation = entry.inputs.invocation()
        position = invocation.source.observation_index
        if entry.receipt is None or position >= len(visible.observations):
            raise ValueError("live certification scenario lacks its enrolled directory delivery")
        entry.receipt.verify(
            enrollment_key=installed.fixture_enrollment.verification_key, expected=invocation,
            observation=visible.observations[position], observation_index=position,
        )
        inputs = installed.scenario_grants(seed, replicate, index, entry, visible)
        if type(inputs) is not LiveCertificationScenarioMachineInputs:
            raise TypeError("live certification machine scenario inputs are unavailable")
        scenario = verify_scenario_grant(
            inputs.grant, key=installed.scenario_verification_key, ports=inputs.ports,
            seed=seed, replicate=replicate, index=index, entry=entry, visible=visible,
            execution_identity_digest=identity.digest(), extraction_model=extraction_model,
            extraction_model_release_sha256=extraction_model_release_sha256, now=_server_now(),
        )

        def authorization_is_current() -> bool:
            now = _server_now()
            return scenario.is_current(now) and installed.bootstrap_verifier.verify(
                presentation=scenario_capability.bootstrap_material_presentation,
                required_trust_domain="production", server_time=now,
            ) == material

        if not authorization_is_current():
            raise ValueError("live certification scenario authority is no longer current")
        scenario.verify_source_enrollment(authority=ownership, ingress=ingress, now=_server_now())
        normalization = build_governed_live_normalization(
            resource_policy=resources, extraction_model=extraction_model,
            extraction_model_release_sha256=extraction_model_release_sha256,
            egress_policy=ownership.egress_policy, sources=scenario.egress_sources,
            credential_resolver=lambda: getenv("OPENAI_API_KEY"),
            authorization_is_current=authorization_is_current, now_provider=_server_now, policy_at=policy_at,
        )
        if normalization.policy_digest != ownership.report_policy_digest:
            raise ValueError("live certification report policy differs from production authority")
        storage.mkdir(parents=True, exist_ok=True)
        scenario_root = Path(mkdtemp(prefix=f"scenario-{seed}-{replicate}-{index}-", dir=storage))
        revoked_view = RefreshingRevokedIdentityView(scenario_root / "control")
        plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(scenario_root), revoked_view=revoked_view)
        normalizers[plane] = normalization.new_normalization_builder()
        try:
            provider = open_live_certification_writer(
                memory_plane=plane, authority=authority, now_provider=_server_now,
                scoped_read_authority=inputs.scoped_read_authority, graph_configuration=inputs.graph_configuration,
                monitoring_authorities=inputs.monitoring_authorities, revoked_view=revoked_view,
                structured_grants=inputs.ports.structured_grants,
            )
        finally:
            normalizers.pop(plane, None)
        return scenario.bind_access(
            provider=provider, extraction_attempts=normalization.attempts,
            now_provider=_server_now, authorization_is_current=authorization_is_current,
        )

    return PreparedLiveCertificationPublisher(
        runtime=LiveCertificationRuntimeInputs(
            authority=authority, supported_families=frozenset(DEFAULT_LIVE_CERTIFICATION_POLICY.required_families),
            fixture_enrollment=installed.fixture_enrollment, grant_access=open_scenario,
        ),
        execution_identity=identity,
    )
