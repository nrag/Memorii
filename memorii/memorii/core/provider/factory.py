"""Application composition for provider memory services."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path

from memorii.core.decision_state.service import DecisionStateService
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.bootstrap_profile import (
    HostBootstrapCapability,
    HostBootstrapMaterialVerifier,
)
from memorii.core.memory_evolution.conflict_attention import (
    ConflictAttentionObservabilitySink,
)
from memorii.core.memory_evolution.conflict_attention_repository import (
    ConflictClarificationRepository,
)
from memorii.core.memory_evolution.conflict_integrity import (
    PrivilegedSemanticIntegrityLifecycle,
)
from memorii.core.memory_evolution.graph_observation_paging import (
    AuthenticatedGraphObservationPagingRuntime,
)
from memorii.core.memory_evolution.identity_lineage import (
    AtomicStoreScopedIdentityLineageAuditReader,
    GrantBackedIdentityLineageAuditAuthorizer,
    IdentityLineageAuditGrant,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    AuthenticatedIngressContextResolver,
)
from memorii.core.memory_evolution.ingestion_time_clock import IngestionTimeClock
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.scoped_context.authority import ScopedHostReadAuthority
from memorii.core.semantic_ingestion.coverage_observation import ObserverBindingIdentity
from memorii.core.semantic_ingestion.coverage_observer import OntologyObserverCapability
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedCapabilityMonitoringAuthority,
    VerifiedProductionHostAuthority,
    build_installed_capability_monitoring_authorities,
)
from memorii.core.semantic_ingestion.source_normalization_host import SourceNormalizationHostBundleBuilder
from memorii.core.semantic_ingestion.stanza_only_execution import StanzaOnlyEnrollment
from memorii.core.storage_administration.revoked_identity_view import (
    RevokedIdentityServingGate,
    RevokedIdentityView,
)
from memorii.core.work_state.service import WorkStateService

_DEFAULT_DECISION_STATE_SERVICE = object()


def build_provider_memory_service_from_env(
    *,
    memory_plane: MemoryPlaneService | None = None,
    work_state_service: WorkStateService | None = None,
    decision_state_service: DecisionStateService | None | object = _DEFAULT_DECISION_STATE_SERVICE,
    semantic_integrity_lifecycle: PrivilegedSemanticIntegrityLifecycle
    | None = None,
    semantic_integrity_root: Path | None = None,
    identity_lineage_atomic_store: SemanticIngestionAtomicStore | None = None,
    identity_lineage_tenant_partition_id: str | None = None,
    identity_lineage_grant_provider: (
        Callable[[str], IdentityLineageAuditGrant | None] | None
    ) = None,
    authenticated_ingress_resolver: AuthenticatedIngressContextResolver | None = None,
    host_bootstrap_capability: HostBootstrapCapability | None = None,
    host_bootstrap_material_verifier: HostBootstrapMaterialVerifier | None = None,
    source_normalization_host_bundle_builder: SourceNormalizationHostBundleBuilder | None = None,
    verified_production_host_authority: VerifiedProductionHostAuthority | None = None,
    conflict_attention_repository: ConflictClarificationRepository | None = None,
    conflict_attention_enabled: bool = False,
    conflict_attention_observability_sink: ConflictAttentionObservabilitySink
    | None = None,
    conflict_attention_composite: bool = False,
    now_provider: Callable[[], datetime] | None = None,
    clock: IngestionTimeClock | None = None,
    scoped_read_authority: ScopedHostReadAuthority | None = None,
    graph_observation_runtime: AuthenticatedGraphObservationPagingRuntime
    | None = None,
    verified_capability_monitoring_authorities: tuple[
        VerifiedCapabilityMonitoringAuthority, ...
    ] = (),
    installed_capability_monitoring_configuration: object | None = None,
    ontology_observer_capability: OntologyObserverCapability | None = None,
    ontology_observer_authorizer: Callable[[AuthenticatedIngressContext, ObserverBindingIdentity], bool] | None = None,
    revoked_view: RevokedIdentityServingGate,
    catalog_read_suppression_view: Callable[[tuple[CanonicalMemoryRecord, ...]], RevokedIdentityView] | None = None,
    semantic_outcome_read_release: Callable[[], AbstractContextManager[None]] | None = None,
    _stanza_only_enrollment: StanzaOnlyEnrollment | None = None,
) -> ProviderMemoryService:
    """Build the source-only governed-source admission provider composition without ambient model dependencies.

    The revoked-identity serving gate is required: composition roots must
    derive it from the installation control root (RefreshingRevokedIdentityView)
    or state an explicit empty view for ephemeral planes. Absence is a
    composition error that fails closed; it never silently means
    "nothing revoked".
    """

    audit_values = (
        identity_lineage_atomic_store,
        identity_lineage_tenant_partition_id,
        identity_lineage_grant_provider,
        authenticated_ingress_resolver,
    )
    if verified_production_host_authority is not None and any(
        value is not None
        for value in (
            authenticated_ingress_resolver,
            host_bootstrap_capability,
            host_bootstrap_material_verifier,
            source_normalization_host_bundle_builder,
        )
    ):
        raise ValueError("verified production host authority rejects legacy authority injection")
    if any(value is not None for value in audit_values) and not all(
        value is not None for value in audit_values
    ):
        raise ValueError("identity lineage audit composition is incomplete")
    if (
        installed_capability_monitoring_configuration is not None
        and verified_capability_monitoring_authorities
    ):
        raise ValueError("installed monitoring rejects injected authorities")
    if installed_capability_monitoring_configuration is not None:
        protected_now = now_provider or (lambda: datetime.now(UTC))
        verified_capability_monitoring_authorities = (
            build_installed_capability_monitoring_authorities(
                configuration=installed_capability_monitoring_configuration,
                server_time=protected_now(),
                now_provider=protected_now,
            )
        )
    audit_reader = None
    audit_authorizer = None
    if identity_lineage_atomic_store is not None:
        assert identity_lineage_tenant_partition_id is not None
        assert identity_lineage_grant_provider is not None
        audit_authorizer = GrantBackedIdentityLineageAuditAuthorizer(
            identity_lineage_grant_provider
        )
        audit_reader = AtomicStoreScopedIdentityLineageAuditReader(
            identity_lineage_atomic_store,
            revoked_view=revoked_view,
            tenant_partition_id=identity_lineage_tenant_partition_id,
            scope_revalidator=lambda scope, server_time: (
                audit_authorizer.revalidate_identity_lineage_audit_scope(
                    scope, server_time=server_time
                )
            ),
            now_provider=now_provider or (lambda: datetime.now(UTC)),
        )
    return ProviderMemoryService(
        memory_plane=memory_plane,
        work_state_service=work_state_service,
        decision_state_service=None if decision_state_service is _DEFAULT_DECISION_STATE_SERVICE else decision_state_service,
        semantic_integrity_lifecycle=semantic_integrity_lifecycle,
        semantic_integrity_root=semantic_integrity_root,
        authenticated_ingress_resolver=authenticated_ingress_resolver,
        host_bootstrap_capability=host_bootstrap_capability,
        host_bootstrap_material_verifier=host_bootstrap_material_verifier,
        source_normalization_host_bundle_builder=source_normalization_host_bundle_builder,
        verified_production_host_authority=verified_production_host_authority,
        conflict_attention_repository=conflict_attention_repository,
        conflict_attention_enabled=conflict_attention_enabled,
        conflict_attention_observability_sink=conflict_attention_observability_sink,
        conflict_attention_composite=conflict_attention_composite,
        identity_lineage_audit_reader=audit_reader,
        identity_lineage_audit_authorizer=audit_authorizer,
        now_provider=now_provider,
        clock=clock,
        scoped_read_authority=scoped_read_authority,
        graph_observation_runtime=graph_observation_runtime,
        verified_capability_monitoring_authorities=verified_capability_monitoring_authorities,
        ontology_observer_capability=ontology_observer_capability,
        ontology_observer_authorizer=ontology_observer_authorizer,
        revoked_view=revoked_view,
        catalog_read_suppression_view=catalog_read_suppression_view,
        semantic_outcome_read_release=semantic_outcome_read_release,
        _stanza_only_enrollment=_stanza_only_enrollment,
    )


__all__ = ["build_provider_memory_service_from_env"]
