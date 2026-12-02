from __future__ import annotations

from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.directory_checkpoint_transport import (
    build_directory_checkpoint_arbitration_policy,
    build_governed_live_normalization,
)
from memorii.core.benchmark.live_certification_writer import open_live_certification_writer
from memorii.core.memory_evolution.directory_source import HostOwnershipIntakeAuthority, OwnershipSourceVerifier
from memorii.core.memory_evolution.graph_observation_host import ProtectedGraphObservationConfiguration
from memorii.core.memory_evolution.graph_observation_paging import ObservationRetentionBudget
from memorii.core.memory_evolution.observation_activation_runtime import DEFAULT_OBSERVATION_ARTIFACT_LIMITS
from memorii.core.memory_evolution.typed_value_artifact_integrity import TrustedTypedValueArtifactVerificationKey
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    verify_configured_typed_value_registry_history,
)
from memorii.core.memory_evolution.writer_admission import writer_admission_from_record, writer_admission_memory_id
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority
from memorii.core.semantic_ingestion.catalog_authority import (
    AuthenticatedPrincipalAgent,
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    ResolvedStructuredSubmissionAuthority,
    SourceScopeGrant,
    ThreePredicateSeedCatalogAuthorityRepository,
    structured_grant_state_record_id,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.production_authority import build_verified_production_host_authority
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from tests.fixtures.semantic_ingestion.host_bootstrap_authority import (
    DeterministicTestHostBootstrapMaterialVerifier,
    present_authenticated_host_bootstrap_material,
)
from tests.integration.test_observation_ledger_activation import _registry_configuration, _signed_monitoring_authority
from tests.unit.core.memory_evolution.test_observation_activation_configuration import _signed_package
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import TEST_NOW, _built_in_local_capability


class _NoEgress:
    def current(self, *, binding, at):
        return None


class _NoGraphGrants:
    def resolve(self, *, host_ingress, server_time):
        return None

    def authorize(self, *, context, purpose, scope_constraint, cohort_selector, server_time):
        return None


def test_publisher_opens_and_reopens_signed_writer_with_independent_reader(tmp_path, monkeypatch):
    def now():
        return TEST_NOW

    registry = _registry_configuration(tmp_path, complete=True)
    target, _, _ = _signed_package(tmp_path, monkeypatch, verify_configured_typed_value_registry_history(registry))
    egress = _NoEgress()
    base_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    model, model_release = "gpt-6-luna", "1" * 64
    policy = base_policy.for_extraction_model(model, release_sha256=model_release)
    monitoring = _signed_monitoring_authority(
        fingerprint=CurrentBootstrapV3InstalledLanes(resource_policy=policy).proposal_capability_fingerprint,
    )
    normalization = build_governed_live_normalization(
        resource_policy=base_policy, extraction_model=model, extraction_model_release_sha256=model_release,
        egress_policy=egress, sources=(), credential_resolver=lambda: pytest.fail("writer startup accessed credentials"),
        authorization_is_current=lambda: True, now_provider=now,
    )
    capability = _built_in_local_capability()
    material = replace(
        capability.bootstrap_material_presentation.material,
        ownership_intake_authority=HostOwnershipIntakeAuthority(
            source_verifier=OwnershipSourceVerifier(lambda _id, _ingress, _now: None),
            egress_policy=egress,
            trust_policy=build_directory_checkpoint_arbitration_policy(TEST_NOW).trust_policy,
            enrollment_authority_digest="2" * 64, egress_authority_digest="3" * 64,
            report_policy_digest=normalization.policy_digest, governed_entity_statements=True,
            extraction_model=model, extraction_model_release_sha256=model_release,
        ),
    )
    capability = replace(
        capability, bootstrap_material_presentation=present_authenticated_host_bootstrap_material(material),
        observation_activation_target_configuration=target, typed_value_registry_configuration=registry,
        source_normalization_host_bundle_builder_factory=lambda _plane: normalization.new_normalization_builder(),
    )
    authority = build_verified_production_host_authority(
        host_bootstrap_capability=capability,
        host_bootstrap_material_verifier=DeterministicTestHostBootstrapMaterialVerifier(),
        server_time=TEST_NOW,
    )
    assert authority is not None
    key = Ed25519PrivateKey.generate()
    deny = _NoGraphGrants()
    graph = ProtectedGraphObservationConfiguration(
        context_resolver=deny, authorizer=deny, cursor_signing_key=key,
        cursor_verification_key=TrustedTypedValueArtifactVerificationKey(key.public_key().public_bytes_raw()),
        reader_limits=DEFAULT_OBSERVATION_ARTIFACT_LIMITS,
        retention_budget=ObservationRetentionBudget(
            maximum_stream_records=1_000, maximum_snapshot_bytes=10_000_000,
            maximum_retained_snapshots=10, maximum_retained_bytes=40_000_000,
            maximum_tenant_snapshots=10, maximum_tenant_bytes=40_000_000,
        ),
    )
    catalog = ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
    caller = AuthenticatedPrincipalAgent(principal_id="test-principal", agent_id="test-agent")
    grant = ResolvedStructuredSubmissionAuthority(
        authenticated=caller, catalog=catalog,
        source_grant=SourceScopeGrant(grant_id="source", grant_version=1, source_scope="task:test", authenticated=caller),
        fact_grant=FactScopeGrant(grant_id="fact", grant_version=1, fact_scope="task:test", authenticated=caller),
        catalog_visibility_grant=CatalogOwnerVisibilityGrant(
            grant_id="catalog", grant_version=1, catalog_scope=catalog.catalog_scope,
            authenticated=caller, purpose="visibility_status",
        ),
    )
    path = tmp_path / "scenario"

    def open_writer(plane, authorities, *, scenario_path=path):
        return open_live_certification_writer(
            memory_plane=plane, authority=authority, now_provider=now,
            scoped_read_authority=InProcessScopedReadAuthority(now_provider=now), graph_configuration=graph,
            monitoring_authorities=authorities, structured_grants=(grant,),
            revoked_view=RefreshingRevokedIdentityView(scenario_path / "control"),
        )

    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    with pytest.raises(ValueError, match="current monitoring"):
        open_writer(plane, ())
    assert plane.read_write_snapshot() == (0, ())

    writer = open_writer(plane, (monitoring,))
    assert writer.has_governed_certification_authority(authority)
    binding = writer._semantic_writer_admission.commit_binding(writer._semantic_writer_admission.current())
    assert binding.runtime_mode == "verified_semantic"
    assert binding.activation_digest is not None
    assert plane.get_record(structured_grant_state_record_id("fact", "fact")) is not None
    assert writer._graph_observation_runtime is not None
    assert writer._graph_observation_runtime._cohort_provider._atomic_store is writer._semantic_atomic_store

    before = plane.read_write_snapshot()
    reopened = open_writer(MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path)), (monitoring,))
    assert reopened.has_governed_certification_authority(authority)
    assert reopened._semantic_writer_admission.commit_binding(reopened._semantic_writer_admission.current()) == binding
    assert plane.read_write_snapshot() == before

    interrupted_path = tmp_path / "interrupted"
    interrupted_plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(interrupted_path))

    def interrupt_before_cutover(_service):
        raise RuntimeError("interrupted before ledger cutover")

    with monkeypatch.context() as patch:
        patch.setattr(ProviderMemoryService, "activate_observation_ledger", interrupt_before_cutover)
        with pytest.raises(RuntimeError, match="interrupted before ledger cutover"):
            open_writer(interrupted_plane, (monitoring,), scenario_path=interrupted_path)
    pending_writer = interrupted_plane.get_record(writer_admission_memory_id())
    assert pending_writer is not None
    pending, _ = writer_admission_from_record(pending_writer)
    assert pending.active_runtime_mode == "verified_semantic"
    assert pending.activation_digest is None

    recovered = open_writer(
        MemoryPlaneService(record_store=JsonlMemoryPlaneStore(interrupted_path)),
        (monitoring,), scenario_path=interrupted_path,
    )
    assert recovered._semantic_writer_admission.current().activation_digest is not None
    assert recovered._semantic_atomic_store is not writer._semantic_atomic_store
    assert plane.read_write_snapshot() == before
