"""Provider-oriented memory service for Hermes-style hooks."""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from threading import RLock
from typing import TYPE_CHECKING, Any, Protocol, cast, overload

from pydantic import ValidationError

from memorii.core.decision_state.service import DecisionStateService
from memorii.core.decision_state.summary import DecisionStateSummary
from memorii.core.llm_decision.trace import LLMDecisionTraceStore
from memorii.core.memory_evolution import (
    GraphAuditRequest,
    MemoryEvolutionResult,
    MemoryEvolutionService,
    MemoryExtractor,
    MemoryQueryRequest,
    MemoryScope,
    ProductionRetrievalDecision,
    QueryAnalyzer,
    QueryTemporalKind,
    RetrievalPurpose,
    RetrievalView,
)
from memorii.core.memory_evolution.admission import (
    GovernedSourceAdmissionService,
    RetainedSourceOperationRequest,
    SemanticIngestionOutcomeLookupRequest,
    SemanticIngestionOutcomeLookupResponse,
    SemanticIngestionPartialOutcomeLookupResponse,
    source_admission_source_bytes,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    PreplanningOperationMismatchError,
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    StructuredSubmissionGrantRevokedError,
)
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileVerificationError,
    HostBootstrapCapability,
    HostBootstrapMaterialVerifier,
    InstalledHostBootstrapCapabilityProvider,
    VerifiedBootstrapProfile,
    verify_bootstrap_profile,
)
from memorii.core.memory_evolution.capability_monitoring import (
    CapabilityEvidenceWindow,
    CapabilityEvidenceWindowProvider,
    CapabilityMonitor,
    CapabilityMonitoringPolicy,
    CapabilityMonitorTickResult,
)
from memorii.core.memory_evolution.composite_conflict_listing import (
    CompositeConflictListingRepository,
)
from memorii.core.memory_evolution.conflict_attention import (
    AuthorizedUserEventProof,
    ClarificationSubmissionOutcome,
    ConflictAccessContext,
    ConflictAttentionObservabilityEvent,
    ConflictAttentionObservabilitySink,
    ConflictAttentionPage,
    ConflictClarificationSemanticPipeline,
    ConflictClarificationSubmissionResult,
    ConflictKind,
    ConflictListRequest,
    ConflictListRequestError,
    ConflictResolutionRequest,
    ConflictResolutionRequestError,
    ConflictStatus,
    SourceUserEventVerifier,
    UserConfirmationReceiptVerifier,
    UserConfirmationVerificationContext,
    VerifiedUserConfirmation,
    build_agent_clarification_proposal,
    conflict_resolution_request_digest,
    parse_conflict_list_request,
    parse_conflict_resolution_request,
)
from memorii.core.memory_evolution.conflict_attention_repository import (
    AtomicStoreConflictClarificationProcessingRepository,
    ConflictAttentionReadError,
    ConflictClarificationError,
    ConflictClarificationProcessor,
    ConflictClarificationRepository,
    FileConflictAttentionRepository,
)
from memorii.core.memory_evolution.conflict_integrity import (
    FileConflictIntegrityRepository,
    PrivilegedSemanticIntegrityLifecycle,
)
from memorii.core.memory_evolution.directory_source import (
    DirectoryToolCompletionV1,
    HostObservedSourceV1,
    OwnershipSourceDenied,
    OwnershipSourceProof,
    OwnershipSourceVerifier,
    VerifiedOwnershipSource,
    has_ownership_report,
    ownership_assertion_spans,
    ownership_source_authority_class,
)
from memorii.core.memory_evolution.governed_execution import ScopedExecutionContinuation
from memorii.core.memory_evolution.graph_observation_contracts import (
    GraphObservationCohortSelector,
    GraphObservationFailure,
)
from memorii.core.memory_evolution.graph_observation_paging import (
    AuthenticatedGraphObservationPagingRuntime,
)
from memorii.core.memory_evolution.graph_observation_public_contracts import (
    GraphObservationRequest,
    GraphObservationResponse,
    IngestionTimeAttestationRequest,
    IngestionTimeAttestationResponse,
)
from memorii.core.memory_evolution.graph_records import (
    EntityRevision,
)
from memorii.core.memory_evolution.identity_lineage import (
    IdentityLineageAuditScopeSnapshot,
    IdentityLineageAuditView,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedIngressContext,
    AuthenticatedIngressContextResolver,
    AuthenticatedIngressResolutionError,
    DeliveryIdentity,
    SemanticWriterCommitBinding,
    decode_typed_value,
)
from memorii.core.memory_evolution.ingestion_time_clock import (
    PRODUCTION_INGESTION_TIME_CLOCK_IDENTITY,
    IngestionTimeClock,
)
from memorii.core.memory_evolution.observation_activation_configuration import (
    ObservationActivationTargetConfigurationError,
)
from memorii.core.memory_evolution.operation_store import (
    EvolutionOperationRepository,
)
from memorii.core.memory_evolution.source_admission import step_one_source_digest
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    TypedValueRegistryConfigurationError,
)
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
    writer_admission_memory_id,
)
from memorii.core.memory_plane import MemoryPlaneService
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import MemoryPlaneCorruptionError
from memorii.core.next_step import NextStepEngine
from memorii.core.promotion.provider import PromotionAssessmentProvider
from memorii.core.promotion.rule_provider import RuleBasedPromotionAssessmentProvider
from memorii.core.provider.attention_models import (
    ProviderPrefetchAttentionEnvelope,
    ProviderToolAttentionEnvelope,
)
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest, read_catalog_workflow
from memorii.core.provider.classifier import make_event
from memorii.core.provider.directory_read import RankedOwnershipEvidenceRequestV1
from memorii.core.provider.ingestion import (
    CapturedCatalogPinReference,
    ProviderIngestionCoordinator,
    StructuredFactSubmissionRequest,
    StructuredFactSubmissionResponse,
    StructuredFactSubmissionStatusRequest,
    StructuredFactSubmissionStatusResponse,
)
from memorii.core.provider.models import (
    ProviderEvent,
    ProviderEvolutionOutcome,
    ProviderOperation,
    ProviderPrefetchResult,
    ProviderStoredRecord,
    ProviderSyncResult,
    ProviderWriteDecision,
    RetrievalChannelAuthority,
    RetrievalChannelResult,
    RetrievalChannelStatus,
)
from memorii.core.provider.retrieval_composition import (
    arbitrate_retrieval_channels,
    build_evolution_channel_result,
    format_evolution_claim_decision,
    format_evolution_execution_decision,
)
from memorii.core.provider.tool_dispatch import ProviderToolDispatcher
from memorii.core.provider.tool_schemas import provider_tool_schemas, provider_tool_schemas_with_attention
from memorii.core.provider.tools import ProviderToolCallResult
from memorii.core.provider.work_state_projection import WorkStateMemoryProjector
from memorii.core.recall import RecallStateBundle, WorkStateSummary, summarize_work_states
from memorii.core.scoped_context.authority import ScopedHostReadAuthority
from memorii.core.scoped_context.contracts import ScopedContextActivation, ScopedContextRequest, ScopedContextStatus
from memorii.core.scoped_context.service import (
    ScopedContextAssembler,
    ScopedSnapshotBackendError,
    ScopedSnapshotDecodeError,
    catalog_visibility_current_at_release,
    catalog_visibility_recheck_required,
)
from memorii.core.semantic_ingestion.bootstrap_graph_host import BootstrapGraphHostBundleBuilder
from memorii.core.semantic_ingestion.canonical_evidence_arena import (
    CanonicalEvidenceArena,
    RetainingCanonicalClosureObservabilityDispatcher,
)
from memorii.core.semantic_ingestion.capability import (
    AuthorizedSemanticIngestionRuntime,
    BuiltInLocalHostSemanticIngestionCapability,
    HostSemanticIngestionRuntimeBuilder,
)
from memorii.core.semantic_ingestion.catalog_authority import (
    SelectedCatalogAuthorityRepository,
    StructuredClaimCatalogBinding,
    StructuredFactReadAuthority,
    StructuredSubmissionAuthorityRequest,
    StructuredSubmissionAuthorityResolver,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import CatalogCapturedTurnPin
from memorii.core.semantic_ingestion.catalog_inspection import (
    CatalogBrowseResponse,
    CatalogRelationInspectionResponse,
    StructuredRecallDiagnosisResponse,
)
from memorii.core.semantic_ingestion.contracts import (
    ClaimAssertion,
    PreparedSource,
    ProviderSemanticProposal,
    TrustPolicySnapshot,
)
from memorii.core.semantic_ingestion.coverage_observation import (
    CoverageObservationRepository,
    CoverageObservationStatus,
    CoverageObservationStatusResponse,
    ObserverBindingIdentity,
)
from memorii.core.semantic_ingestion.coverage_observer import (
    CoverageDiscoveryStatus,
    CoverageObserverRunner,
    LocalDirectRelationObserver,
    OntologyObservationResultRepository,
    OntologyObserverCapability,
    project_coverage_discovery,
)
from memorii.core.semantic_ingestion.coverage_recurrence import (
    CoverageRecurrenceRepository,
    VerifiedCoverageGapRepository,
)
from memorii.core.semantic_ingestion.coverage_validation import CoreCoverageGapValidator
from memorii.core.semantic_ingestion.egress import (
    EgressPolicyProvider,
    ProviderEgressBinding,
    ProviderEgressDecision,
    verify_current_egress,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedCapabilityMonitoringAuthority,
    VerifiedProductionHostAuthority,
    capability_monitoring_authority_checkpoint,
    capability_monitoring_authority_current_use,
    capability_monitoring_authority_is_current,
    verified_capability_monitoring_authority_inputs,
    verified_production_authority_inputs,
    verified_production_structured_submission_authority_resolver,
)
from memorii.core.semantic_ingestion.source_analysis_phase import source_analysis_phase
from memorii.core.semantic_ingestion.source_normalization_host import (
    SourceNormalizationHostBundleBuilder,
)
from memorii.core.semantic_ingestion.structured_fact_read import (
    StructuredFactReadRequest,
    StructuredFactReadResponse,
    read_structured_facts_from_snapshot,
)
from memorii.core.solver.frontier import SolverFrontierPlanner
from memorii.core.storage_administration.revoked_identity_view import (
    RevokedIdentityServingGate,
    RevokedIdentityView,
)
from memorii.core.work_state.models import WorkStateKind, WorkStateRecord, WorkStateStatus
from memorii.core.work_state.selector import WorkStateSelector
from memorii.core.work_state.service import WorkStateService
from memorii.domain.enums import SourceModality
from memorii.stores.base.interfaces import OverlayStore, SolverGraphStore


def _scoped_empty(status: ScopedContextStatus) -> ScopedContextActivation:
    return ScopedContextActivation(
        status=status,
        request_task_id=None,
        request_state_id=None,
        authority_binding_receipt=None,
        memory_snapshot_revision=None,
        mandatory_items=(),
        optional_items=(),
        omissions=(),
        structured_outcome=None,
    )


class ScopedIdentityLineageAuditReader(Protocol):
    def read_identity_lineage(
        self,
        *,
        request: GraphAuditRequest,
        scope: IdentityLineageAuditScopeSnapshot,
        system_time: datetime | None = None,
    ) -> IdentityLineageAuditView: ...


class IdentityLineageAuditAuthorizer(Protocol):
    def authorize_identity_lineage_audit(
        self,
        *,
        ingress: AuthenticatedIngressContext,
        request: GraphAuditRequest,
        server_time: datetime,
    ) -> IdentityLineageAuditScopeSnapshot | None: ...


if TYPE_CHECKING:
    from memorii.core.provider.directory_read import RankedOwnershipEvidenceResponseV1
    from memorii.core.semantic_ingestion.stanza_only_execution import StanzaOnlyEnrollment


@dataclass(frozen=True)
class OwnershipEvidenceReadIngress:
    authenticated_host_ingress: AuthenticatedHostIngress
    host_read_request: CatalogReadHostRequest


class ProviderMemoryService:
    """Thin provider adapter over the canonical MemoryPlaneService."""

    _DEFAULT_DECISION_STATE_SERVICE = object()
    _DEFAULT_PROMOTION_DECISION_PROVIDER = object()
    _SCENARIO_TEST_CONSTRUCTION = object()

    @classmethod
    def _from_scenario_test_host(
        cls,
        *,
        host_bootstrap_capability: HostBootstrapCapability,
        host_bootstrap_material_verifier: HostBootstrapMaterialVerifier,
        bootstrap_graph_host_bundle_builder: BootstrapGraphHostBundleBuilder | None = None,
        **kwargs: Any,
    ) -> ProviderMemoryService:
        """Private fixture composition path; ordinary construction is production-only."""
        if bootstrap_graph_host_bundle_builder is not None:
            if not isinstance(
                host_bootstrap_capability,
                BuiltInLocalHostSemanticIngestionCapability,
            ):
                raise ValueError(
                    "scenario graph host bundle requires the built-in local capability"
                )
            host_bootstrap_capability = replace(
                host_bootstrap_capability,
                bootstrap_graph_host_bundle_builder=(
                    bootstrap_graph_host_bundle_builder
                ),
            )
        return cls(
            host_bootstrap_capability=host_bootstrap_capability,
            host_bootstrap_material_verifier=host_bootstrap_material_verifier,
            _host_construction=cls._SCENARIO_TEST_CONSTRUCTION,
            **kwargs,
        )

    def __init__(
        self,
        memory_plane: MemoryPlaneService | None = None,
        work_state_service: WorkStateService | None = None,
        decision_state_service: DecisionStateService | None | object = _DEFAULT_DECISION_STATE_SERVICE,
        promotion_decision_provider: PromotionAssessmentProvider | None | object = _DEFAULT_PROMOTION_DECISION_PROVIDER,
        llm_decision_trace_store: LLMDecisionTraceStore | None = None,
        solver_frontier_planner: SolverFrontierPlanner | None = None,
        solver_store: SolverGraphStore | None = None,
        overlay_store: OverlayStore | None = None,
        emit_work_state_event_candidates: bool = True,
        memory_evolution_extractor: MemoryExtractor | None = None,
        memory_evolution_query_analyzer: QueryAnalyzer | None = None,
        memory_evolution_operation_repository: EvolutionOperationRepository | None = None,
        now_provider: Callable[[], datetime] | None = None,
        clock: IngestionTimeClock | None = None,
        scoped_read_authority: ScopedHostReadAuthority | None = None,
        conflict_attention_repository: ConflictClarificationRepository | None = None,
        conflict_attention_enabled: bool = False,
        conflict_attention_observability_sink: ConflictAttentionObservabilitySink
        | None = None,
        conflict_attention_composite: bool = False,
        authenticated_ingress_resolver: AuthenticatedIngressContextResolver | None = None,
        source_user_event_verifier: SourceUserEventVerifier | None = None,
        user_confirmation_receipt_verifier: UserConfirmationReceiptVerifier | None = None,
        conflict_clarification_pipeline: ConflictClarificationSemanticPipeline | None = None,
        semantic_integrity_lifecycle: PrivilegedSemanticIntegrityLifecycle
        | None = None,
        semantic_integrity_root: Path | None = None,
        identity_lineage_audit_reader: ScopedIdentityLineageAuditReader | None = None,
        identity_lineage_audit_authorizer: IdentityLineageAuditAuthorizer | None = None,
        host_bootstrap_capability: HostBootstrapCapability | None = None,
        host_bootstrap_material_verifier: HostBootstrapMaterialVerifier | None = None,
        source_normalization_host_bundle_builder: SourceNormalizationHostBundleBuilder | None = None,
        verified_production_host_authority: VerifiedProductionHostAuthority | None = None,
        canonical_evidence_enabled: bool | None = None,
        graph_observation_runtime: AuthenticatedGraphObservationPagingRuntime
        | None = None,
        capability_monitoring_policies: tuple[CapabilityMonitoringPolicy, ...] = (),
        capability_monitoring_evidence_provider: CapabilityEvidenceWindowProvider
        | None = None,
        verified_capability_monitoring_authorities: tuple[
            VerifiedCapabilityMonitoringAuthority, ...
        ] = (),
        structured_submission_authority_resolver: StructuredSubmissionAuthorityResolver | None = None,
        revoked_view: RevokedIdentityServingGate | None = None,
        catalog_read_suppression_view: Callable[[tuple[CanonicalMemoryRecord, ...]], RevokedIdentityView] | None = None,
        semantic_outcome_read_release: Callable[[], AbstractContextManager[None]] | None = None,
        ontology_observer_capability: OntologyObserverCapability | None = None,
        ontology_observer_authorizer: Callable[
            [AuthenticatedIngressContext, ObserverBindingIdentity], bool
        ]
        | None = None,
        _host_construction: object | None = None,
        _ownership_source_verifier: OwnershipSourceVerifier | None = None,
        _ownership_report_policy_digest: str | None = None,
        _ownership_admit_only: bool = False,
        _ownership_egress_policy: EgressPolicyProvider | None = None,
        _ownership_read_trust_policy: TrustPolicySnapshot | None = None,
        _governed_entity_statements: bool = False,
        _stanza_only_enrollment: StanzaOnlyEnrollment | None = None,
    ) -> None:
        if (
            _ownership_source_verifier is not None
            or _ownership_report_policy_digest is not None
            or _ownership_admit_only
            or _ownership_egress_policy is not None
            or _ownership_read_trust_policy is not None
            or _governed_entity_statements
        ) and (
            _host_construction is not self._SCENARIO_TEST_CONSTRUCTION
            or _ownership_source_verifier is None
        ):
            raise ValueError("ownership source intake requires a verified diagnostic host")
        self._ownership_source_verifier = _ownership_source_verifier
        self._ownership_report_policy_digest = _ownership_report_policy_digest
        self._ownership_admit_only = _ownership_admit_only
        self._ownership_egress_policy = _ownership_egress_policy
        self._ownership_extraction_model: str | None = None
        self._ownership_extraction_model_release_sha256: str | None = None
        self._ownership_read_trust_policy = _ownership_read_trust_policy
        self._governed_entity_statements = _governed_entity_statements
        self._memory_plane = memory_plane or MemoryPlaneService()
        self._bootstrap_release_evidence = None
        self._revoked_view = revoked_view
        self._catalog_read_suppression_view = catalog_read_suppression_view
        self._semantic_outcome_read_release = semantic_outcome_read_release
        self._scoped_read_authority = scoped_read_authority
        self._structured_submission_authority_resolver = structured_submission_authority_resolver
        self._canonical_evidence_requested = canonical_evidence_enabled
        observer_configuration = (
            ontology_observer_capability,
            ontology_observer_authorizer,
        )
        if any(item is None for item in observer_configuration) and any(
            item is not None for item in observer_configuration
        ):
            raise ValueError(
                "ontology observer capability and authorizer must be configured together"
            )
        verified_material = None
        verified_ingress_resolver = None
        monitoring_initializations: tuple[CapabilityEvidenceWindow, ...] = ()
        self._verified_capability_monitoring_authorities = verified_capability_monitoring_authorities
        if (
            structured_submission_authority_resolver is not None
            and _host_construction is not self._SCENARIO_TEST_CONSTRUCTION
        ):
            raise ValueError(
                "structured submission authority resolver is restricted to a verified host authority"
            )
        if verified_capability_monitoring_authorities:
            if (
                capability_monitoring_policies
                or capability_monitoring_evidence_provider is not None
            ):
                raise ValueError(
                    "verified capability monitoring authority rejects direct monitor inputs"
                )
            (
                capability_monitoring_policies,
                capability_monitoring_evidence_provider,
                monitoring_initializations,
            ) = verified_capability_monitoring_authority_inputs(
                verified_capability_monitoring_authorities
            )
        if verified_production_host_authority is not None:
            if any(
                value is not None
                for value in (
                    authenticated_ingress_resolver,
                    host_bootstrap_capability,
                    host_bootstrap_material_verifier,
                    source_normalization_host_bundle_builder,
                    structured_submission_authority_resolver,
                )
            ) or _host_construction is not None:
                raise ValueError(
                    "verified production host authority rejects legacy authority injection"
                )
            (
                host_bootstrap_capability,
                verified_material,
                verified_ingress_resolver,
            ) = verified_production_authority_inputs(
                verified_production_host_authority
            )
            structured_submission_authority_resolver = cast(
                StructuredSubmissionAuthorityResolver | None,
                verified_production_structured_submission_authority_resolver(
                    verified_production_host_authority
                ),
            )
            self._structured_submission_authority_resolver = (
                structured_submission_authority_resolver
            )
            ownership = verified_material.ownership_intake_authority
            if ownership is not None:
                self._ownership_source_verifier = ownership.source_verifier
                self._governed_entity_statements = ownership.governed_entity_statements
                self._ownership_egress_policy = ownership.egress_policy
                self._ownership_extraction_model = ownership.extraction_model
                self._ownership_extraction_model_release_sha256 = ownership.extraction_model_release_sha256
                self._ownership_report_policy_digest = ownership.report_policy_digest
                self._ownership_read_trust_policy = ownership.trust_policy
        elif host_bootstrap_capability is None:
            capability_provider = InstalledHostBootstrapCapabilityProvider()
            try:
                host_bootstrap_capability = capability_provider.load()
            except (ImportError, OSError, RuntimeError, TypeError, ValueError):
                host_bootstrap_capability = None
        if source_normalization_host_bundle_builder is not None:
            if not isinstance(host_bootstrap_capability, BuiltInLocalHostSemanticIngestionCapability):
                raise ValueError("source normalization host bundle requires the built-in local host capability")
            if host_bootstrap_capability.source_normalization_host_bundle_builder is not None:
                raise ValueError("source normalization host bundle is already configured")
            host_bootstrap_capability = replace(
                host_bootstrap_capability,
                source_normalization_host_bundle_builder=source_normalization_host_bundle_builder,
            )
        if (
            isinstance(
                host_bootstrap_capability,
                BuiltInLocalHostSemanticIngestionCapability,
            )
            and host_bootstrap_capability.bootstrap_graph_host_bundle_builder
            is not None
            and _host_construction is not self._SCENARIO_TEST_CONSTRUCTION
        ):
            raise ValueError(
                "bootstrap graph host injection is restricted to the scenario-test harness"
            )
        if (
            verified_production_host_authority is None
            and (
            host_bootstrap_capability is not None
            and host_bootstrap_material_verifier is not None
            )
        ):
            try:
                presentation = host_bootstrap_capability.load_bootstrap_material_presentation()
                required_bootstrap_domain = (
                    "local_level2"
                    if getattr(host_bootstrap_capability, "execution_class", None)
                    == "local_level2"
                    else "scenario_test"
                    if _host_construction is self._SCENARIO_TEST_CONSTRUCTION
                    else "production"
                )
                verified_material = (
                    host_bootstrap_material_verifier.verify(
                        presentation=presentation,
                        required_trust_domain=required_bootstrap_domain,
                        server_time=(now_provider or (lambda: datetime.now(UTC)))(),
                    )
                    if presentation is not None
                    else None
                )
            except (ImportError, OSError, RuntimeError, TypeError, ValueError):
                verified_material = None
        required_domain = (
            "local_level2"
            if getattr(host_bootstrap_capability, "execution_class", None)
            == "local_level2"
            else "scenario_test"
            if _host_construction is self._SCENARIO_TEST_CONSTRUCTION
            else "production"
        )
        if (
            verified_material is not None
            and (
                verified_material.trust_domain != required_domain
                or verified_material.release_evidence.trust_domain != required_domain
            )
        ):
            verified_material = None
        if _stanza_only_enrollment is not None and verified_material is None:
            raise ValueError("Stanza-only extraction requires a verified host")
        self._canonical_evidence_enabled = False
        self._canonical_closure_dispatcher = RetainingCanonicalClosureObservabilityDispatcher()
        self._authenticated_ingress_resolver = None
        self._bootstrap_profile: VerifiedBootstrapProfile | None = None
        self._bootstrap_unavailable_reason = "invalid_config"
        if verified_material is not None:
            self._authenticated_ingress_resolver = (
                verified_ingress_resolver
                if verified_ingress_resolver is not None
                else cast(
                    AuthenticatedIngressContextResolver,
                    verified_material.authenticated_ingress_resolver,
                )
            )
            # Local Level 2 uses the same verified material presentation for
            # its structured-fact resolver as it does for ingress.  A public
            # constructor argument remains forbidden; an unsealed resolver is
            # never promoted from this host path.
            local_structured_resolver = (
                verified_material.structured_submission_authority_resolver
            )
            local_structured_resolver_digest = (
                verified_material.structured_submission_authority_resolver_binding_digest
            )
            if local_structured_resolver is not None:
                if (
                    not hasattr(local_structured_resolver, "resolve_submission_authority")
                    or not isinstance(local_structured_resolver_digest, str)
                    or getattr(local_structured_resolver, "resolver_binding_digest", None)
                    != local_structured_resolver_digest
                ):
                    self._bootstrap_unavailable_reason = "invalid_structured_submission_authority"
                else:
                    self._structured_submission_authority_resolver = cast(
                        StructuredSubmissionAuthorityResolver, local_structured_resolver
                    )
            try:
                self._bootstrap_profile = verify_bootstrap_profile(verified_material)
                self._bootstrap_release_evidence = verified_material.release_evidence
                # The canonical-evidence substitution is the default for every
                # verified runtime; an explicit request is the only way off
                # (parity proofs and rollback).
                self._canonical_evidence_enabled = (
                    True
                    if self._canonical_evidence_requested is None
                    else self._canonical_evidence_requested
                )
            except BootstrapProfileVerificationError as exc:
                self._bootstrap_profile = None
                self._bootstrap_unavailable_reason = exc.reason.value
            except ValueError:
                self._bootstrap_profile = None
                self._bootstrap_unavailable_reason = "invalid_manifest"
        # One protected clock instance is the single ingestion-time authority:
        # the provider raw-source construction sites sample through it and the
        # atomic store's now_provider is its own now_utc, so group-CAS instants
        # and lease arithmetic share the same authority (never an ambient wall
        # clock or a caller-supplied event timestamp).
        self._clock = clock or IngestionTimeClock(
            identity=PRODUCTION_INGESTION_TIME_CLOCK_IDENTITY,
            now_provider=now_provider or (lambda: datetime.now(UTC)),
        )
        self._now_provider = self._clock.now_utc
        if conflict_attention_enabled and conflict_attention_repository is None:
            raise ValueError("conflict attention is enabled without a repository")
        self._conflict_attention_repository = conflict_attention_repository
        self._conflict_attention_enabled = conflict_attention_enabled
        self._conflict_attention_composite = conflict_attention_composite
        self._composite_attention_repository_instance: (
            CompositeConflictListingRepository | None
        ) = None
        self._conflict_attention_observability_sink = (
            conflict_attention_observability_sink
        )
        self._identity_lineage_audit_reader = identity_lineage_audit_reader
        self._identity_lineage_audit_authorizer = identity_lineage_audit_authorizer
        self._source_user_event_verifier = source_user_event_verifier
        self._user_confirmation_receipt_verifier = user_confirmation_receipt_verifier
        if semantic_integrity_lifecycle is not None and semantic_integrity_root is not None:
            raise ValueError("semantic integrity lifecycle and root are mutually exclusive")
        if (
            semantic_integrity_lifecycle is not None
            and semantic_integrity_lifecycle.repository_id != "semantic_ingestion"
        ):
            raise ValueError(
                "semantic integrity lifecycle does not bind the provider event authority"
            )
        if authenticated_ingress_resolver is not None:
            self._authenticated_ingress_resolver = authenticated_ingress_resolver
        if semantic_integrity_lifecycle is None and semantic_integrity_root is not None:
            integrity_repository = FileConflictIntegrityRepository(
                semantic_integrity_root / "integrity.jsonl",
                repository_id="semantic_ingestion",
                snapshot_provider=lambda: self._semantic_atomic_store.semantic_integrity_snapshot(),
                clean_replay_verifier=(
                    lambda repaired, retained, authority: self._semantic_atomic_store.prepare_semantic_clean_recovery(
                        repaired,
                        retained,
                        authority,
                    )
                ),
                now_provider=self._now_provider,
            )
            semantic_integrity_lifecycle = PrivilegedSemanticIntegrityLifecycle(
                integrity_repository,
                attention_repository=(
                    conflict_attention_repository
                    if isinstance(conflict_attention_repository, FileConflictAttentionRepository)
                    else None
                ),
                clean_recovery_request_retainer=(
                    lambda request: self._semantic_atomic_store.retain_semantic_clean_recovery_request(request)
                ),
                clean_recovery_activator=(
                    lambda request: self._semantic_atomic_store.activate_semantic_clean_recovery(request)
                ),
                clean_recovery_reconciler=(
                    lambda released: self._semantic_atomic_store.reconcile_semantic_clean_recovery(released)
                ),
            )
        semantic_runtime: AuthorizedSemanticIngestionRuntime | None = None
        runtime_builder = cast(
            HostSemanticIngestionRuntimeBuilder | None, host_bootstrap_capability
        )
        if (
            self._bootstrap_profile is not None
            and runtime_builder is not None
            and hasattr(runtime_builder, "build_semantic_ingestion_runtime")
        ):
            try:
                if isinstance(
                    host_bootstrap_capability,
                    BuiltInLocalHostSemanticIngestionCapability,
                ) and verified_material is not None:
                    semantic_runtime = (
                        host_bootstrap_capability.build_semantic_ingestion_runtime(
                        memory_plane=self._memory_plane,
                        now_provider=self._now_provider,
                        bootstrap_profile=self._bootstrap_profile,
                        verified_material=verified_material,
                        semantic_integrity_lifecycle=semantic_integrity_lifecycle,
                        )
                    )
                else:
                    semantic_runtime = runtime_builder.build_semantic_ingestion_runtime(
                        memory_plane=self._memory_plane,
                        now_provider=self._now_provider,
                        bootstrap_profile=self._bootstrap_profile,
                    )
            except (TypedValueRegistryConfigurationError, ObservationActivationTargetConfigurationError):
                raise
            except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
                if getattr(host_bootstrap_capability, "execution_class", None) == "local_level2":
                    # A verified local activation target must never be silently
                    # reduced to a source-only provider.  Preserve the causal
                    # construction error for the sole installed Level 2 root.
                    raise ObservationActivationTargetConfigurationError(
                        "local Level 2 semantic runtime construction failed"
                    ) from exc
                if isinstance(host_bootstrap_capability, BuiltInLocalHostSemanticIngestionCapability) and host_bootstrap_capability.observation_activation_target_configuration is not None:
                    raise ObservationActivationTargetConfigurationError("configured activation target runtime construction failed") from exc
                semantic_runtime = None
        if isinstance(host_bootstrap_capability, BuiltInLocalHostSemanticIngestionCapability) and host_bootstrap_capability.observation_activation_target_configuration is not None and semantic_runtime is None:
            raise ObservationActivationTargetConfigurationError("configured activation target requires an available semantic runtime")
        if self._ownership_extraction_model is not None:
            bundle = semantic_runtime.source_normalization_host_bundle if semantic_runtime is not None else None
            policy = bundle.bootstrap_v3_resource_policy if bundle is not None else None
            if policy is None or (
                policy.provider_model, policy.provider_model_release_sha256,
            ) != (self._ownership_extraction_model, self._ownership_extraction_model_release_sha256):
                raise ValueError("installed normalization does not use the authorized ownership extraction model release")
        # Post-ingress runtime validation reads this stored composition
        # reference instead of reaching into the coordinator's privates.
        self._composed_semantic_runtime = semantic_runtime
        self._production_host_authority = verified_production_host_authority
        # Structural observation is a host-held protected capability: without an
        # explicitly composed paging runtime every public observation request
        # fails closed without reading the memory plane.
        self._graph_observation_runtime = graph_observation_runtime
        self._work_state_service = work_state_service
        self._work_state_selector = WorkStateSelector(work_state_service)
        self._solver_frontier_planner = solver_frontier_planner
        self._solver_store = solver_store
        self._overlay_store = overlay_store
        if decision_state_service is self._DEFAULT_DECISION_STATE_SERVICE:
            self._decision_state_service: DecisionStateService | None = DecisionStateService()
        else:
            self._decision_state_service = cast(DecisionStateService | None, decision_state_service)
        if promotion_decision_provider is self._DEFAULT_PROMOTION_DECISION_PROVIDER:
            self._promotion_decision_provider: PromotionAssessmentProvider | None = (
                RuleBasedPromotionAssessmentProvider()
            )
        else:
            self._promotion_decision_provider = cast(PromotionAssessmentProvider | None, promotion_decision_provider)
        self._llm_decision_trace_store = llm_decision_trace_store
        self._next_step_engine = NextStepEngine(
            work_state_service=work_state_service,
            decision_state_service=self._decision_state_service,
            solver_frontier_planner=solver_frontier_planner,
            solver_store=solver_store,
            overlay_store=overlay_store,
        )
        self._emit_work_state_event_candidates = emit_work_state_event_candidates
        self._memory_evolution_service: MemoryEvolutionService | None = None
        self._semantic_ingestion_admission = GovernedSourceAdmissionService(self._memory_plane)
        runtime_writer = semantic_runtime.writer_admission if semantic_runtime is not None else None
        runtime_store = semantic_runtime.atomic_store if semantic_runtime is not None else None
        # Runtime composition may provide the canonical store, but durable
        # admission initialization is always deferred to resolved ingress.
        self._owns_writer_admission_record = True
        self._writer_admission_record_initialized = False
        if runtime_writer is None:
            self._semantic_writer_admission = SemanticWriterAdmissionStore(
                self._memory_plane, bounded_preplanning_ownership_manifest(), now_provider=self._now_provider
            )
        else:
            # Active semantic composition is explicit: the host supplies the
            # canonical writer owner. Its durable admission is validated only
            # after authenticated ingress, never during construction.
            self._semantic_writer_admission = runtime_writer
        self._catalog_selection_repository = SelectedCatalogAuthorityRepository(
            self._memory_plane,
            self._semantic_writer_admission,
            catalog_bundle_locator=self._semantic_writer_admission._catalog_bundle_locator,
        )
        self._semantic_integrity_lifecycle = semantic_integrity_lifecycle
        integrity_attention_publisher: Callable[[str, datetime], None] | None = None
        if isinstance(conflict_attention_repository, FileConflictAttentionRepository):
            def publish_integrity_attention(digest: str, recorded_at: datetime) -> None:
                conflict_attention_repository.append_sanitized_storage_integrity_incident(
                    repository_id="semantic_ingestion",
                    incident_evidence_digest=digest,
                    frozen_scope_ids=("global",),
                    recorded_at=recorded_at,
                )

            integrity_attention_publisher = publish_integrity_attention
        self._semantic_atomic_store = runtime_store or SemanticIngestionAtomicStore(
            self._memory_plane,
            self._semantic_writer_admission,
            now_provider=self._now_provider,
            ingestion_time_clock=self._clock,
            semantic_freeze_guard=(
                semantic_integrity_lifecycle.freeze_guard
                if semantic_integrity_lifecycle is not None
                else None
            ),
            semantic_integrity_incident_reporter=(
                semantic_integrity_lifecycle.incident_reporter
                if semantic_integrity_lifecycle is not None
                else None
            ),
            semantic_integrity_attention_publisher=integrity_attention_publisher,
            semantic_integrity_linearization=(
                semantic_integrity_lifecycle.linearization
                if semantic_integrity_lifecycle is not None
                else None
            ),
        )
        self._catalog_bundle_locator = self._semantic_atomic_store._catalog_bundle_locator
        if (
            runtime_store is not None
            and semantic_integrity_lifecycle is not None
            and runtime_store.semantic_integrity_linearization
            is not semantic_integrity_lifecycle.linearization
        ):
            raise ValueError(
                "semantic runtime store and integrity lifecycle are not linearized together"
            )
        if semantic_integrity_lifecycle is not None:
            semantic_integrity_lifecycle.reconcile_pending_recovery()
        coverage_observer_runner = (
            CoverageObserverRunner(
                observation_repository=CoverageObservationRepository(
                    self._memory_plane
                ),
                gap_repository=VerifiedCoverageGapRepository(self._memory_plane),
                recurrence_repository=CoverageRecurrenceRepository(
                    self._memory_plane
                ),
                result_repository=OntologyObservationResultRepository(
                    self._memory_plane
                ),
                capability=ontology_observer_capability,
                gap_validator=CoreCoverageGapValidator(self._memory_plane, self._catalog_bundle_locator),
            )
            if ontology_observer_capability is not None
            else None
        )
        self._coverage_observer_runner = coverage_observer_runner
        self._provider_ingestion = ProviderIngestionCoordinator(
            memory_plane=self._memory_plane,
            admission_service=self._semantic_ingestion_admission,
            bootstrap_profile=self._bootstrap_profile,
            bootstrap_release_evidence=self._bootstrap_release_evidence,
            bootstrap_unavailable_reason=self._bootstrap_unavailable_reason,
            atomic_store=self._semantic_atomic_store,
            writer_admission=self._semantic_writer_admission,
            clock=self._clock,
            semantic_policy_provider=semantic_runtime.policy_provider if semantic_runtime is not None else None,
            semantic_runtime=semantic_runtime,
            bootstrap_projection_classifier=(
                semantic_runtime.bootstrap_projection_classifier if semantic_runtime is not None else None
            ),
            canonical_evidence_arena_factory=self._new_canonical_evidence_arena,
            catalog_selection_repository=self._catalog_selection_repository,
            coverage_observer_runner=coverage_observer_runner,
            coverage_observer_authorizer=ontology_observer_authorizer,
            coverage_suppression_view=self._catalog_read_suppression_view,
            coverage_catalog_locator=self._catalog_bundle_locator,
            stanza_only_enrollment=_stanza_only_enrollment,
        )
        if coverage_observer_runner is not None:
            if isinstance(ontology_observer_capability, LocalDirectRelationObserver):
                coverage_observer_runner.set_visible_evidence_validator(self._provider_ingestion.visible_coverage_evidence)
            else:
                self._provider_ingestion.recover_coverage_observations()
        self._capability_monitor = CapabilityMonitor(
            writers=self._semantic_writer_admission,
            now=self._clock.now_utc,
            policies=capability_monitoring_policies,
            authorization_checkpoints=tuple(
                capability_monitoring_authority_checkpoint(item)
                for item in verified_capability_monitoring_authorities
            ),
        )
        self._capability_monitoring_evidence_provider = (
            capability_monitoring_evidence_provider
        )
        self._pending_capability_monitoring_initializations = monitoring_initializations
        self._capability_monitoring_initialization_lock = RLock()
        if verified_capability_monitoring_authorities:
            self._semantic_atomic_store.install_capability_authorization_guard(
                self._require_current_capability_authorizations_for_group
            )
        if (
            monitoring_initializations
            and not self._semantic_writer_admission.has_retained_capability_monitoring_predecessor()
        ):
            self._ensure_writer_admission_record()
            self._initialize_pending_capability_monitoring()
        self._semantic_runtime_validated_after_ingress = False
        self._conflict_clarification_processor: ConflictClarificationProcessor | None = None
        if self._conflict_attention_enabled and conflict_clarification_pipeline is not None:
            # Clarification processing requires an explicitly supplied host
            # pipeline; without one, submitted clarifications stay pending.
            self._conflict_clarification_processor = ConflictClarificationProcessor(
                AtomicStoreConflictClarificationProcessingRepository(
                    self._semantic_atomic_store
                ),
                conflict_clarification_pipeline,
            )
        self._work_state_memory_projector = WorkStateMemoryProjector(
            memory_plane=self._memory_plane,
            work_state_service=self._work_state_service,
            promotion_provider=self._promotion_decision_provider,
            trace_store=self._llm_decision_trace_store,
            emit_candidates=self._emit_work_state_event_candidates,
        )
        self._tool_dispatcher = ProviderToolDispatcher(
            decision_state_service=self._decision_state_service,
            work_state_service=self._work_state_service,
            work_state_selector=self._work_state_selector,
            next_step_engine=self._next_step_engine,
            work_state_memory_projector=self._work_state_memory_projector,
        )
        self._last_memory_evolution_result: MemoryEvolutionResult | None = None
        self._last_recall_bundle: RecallStateBundle | None = None
        self._last_prefetch_result: ProviderPrefetchResult[ProductionRetrievalDecision] | None = None

    def install_eligible_recurrence_candidate_admitter(self, admitter: object) -> None:
        """Bind a host-owned learned-candidate action after runtime construction."""
        runner = self._coverage_observer_runner
        if runner is None:
            raise ValueError("coverage observation is unavailable")
        setter = getattr(runner, "set_candidate_admitter", None)
        if not callable(setter):
            raise ValueError("coverage observation is unavailable")
        setter(admitter)

    def wire_forget_enforcement(self, administration) -> None:
        """Connect the administration's enforcement drain to this runtime.

        The design makes the mode-resume and boot drains the only
        production trigger for the revocation publication: wiring the
        governance enforcement entry here means a forget applied through
        the operator CLI completes when the read-only barrier lifts, with
        no separate publish step. Idempotent; safe to call once per
        composition.
        """

        from memorii.core.storage_administration.operator import (
            StorageAdministrationOperator,
        )
        from memorii.core.storage_administration.operator_governance import (
            GovernanceOperator,
        )

        governance = GovernanceOperator(StorageAdministrationOperator(administration))
        store = self._semantic_atomic_store
        administration.set_forget_enforcement_emitter(
            lambda _record: governance.enforce_forget(store=store)
        )

    def activate_observation_ledger(self) -> SemanticWriterCommitBinding:
        """Explicit trusted-host cutover; never exposed as a provider tool."""
        if self._composed_semantic_runtime is None:
            raise PreplanningStoreError("observation ledger activation target authority is not configured")
        # Runtime validation installs any host-owned resolver authority while
        # the writer is still evidence-only.  Its administration path is
        # intentionally unavailable after this cutover.
        self._validate_semantic_runtime_after_ingress()
        activated = self._composed_semantic_runtime.activate_observation_ledger()
        self._writer_admission_record_initialized = True
        self._initialize_pending_capability_monitoring()
        return activated

    def verify_retained_observation_ledger(self) -> None:
        """Open the existing protected ledger while ordinary extraction is unconfigured."""
        self._validate_semantic_runtime_after_ingress()
        writer = self._semantic_writer_admission
        self._semantic_atomic_store.verify_retained_observation_ledger(
            writer_binding=writer.commit_binding(writer.current()),
        )

    def _initialize_pending_capability_monitoring(self) -> None:
        """Persist signed monitor status only after any retained cutover succeeds."""
        with self._capability_monitoring_initialization_lock:
            authorities_by_fingerprint = {
                authority._policy.capability_fingerprint: authority
                for authority in self._verified_capability_monitoring_authorities
            }
            while self._pending_capability_monitoring_initializations:
                initial_evidence = self._pending_capability_monitoring_initializations[0]
                authority = authorities_by_fingerprint[initial_evidence.capability_fingerprint]
                retained_status = self._semantic_atomic_store.current_capability_status(
                    initial_evidence.capability_fingerprint
                )
                if (
                    retained_status is not None
                    and retained_status[0].schema_version == 1
                ):
                    # Historical monitor state remains fenced until the normal
                    # monitor tick deterministically promotes or demotes it.
                    self._pending_capability_monitoring_initializations = (
                        self._pending_capability_monitoring_initializations[1:]
                    )
                    continue
                if self._capability_monitor.has_verified_initialization(evidence=initial_evidence):
                    self._pending_capability_monitoring_initializations = (
                        self._pending_capability_monitoring_initializations[1:]
                    )
                    continue
                # Active status/checkpoint creation is a durable authority write.
                # Hold the same host revocation linearizer used by the group CAS.
                with capability_monitoring_authority_current_use(
                    authority, server_time=self._clock.now_utc()
                ) as current:
                    if current:
                        # An exception leaves this item and its suffix pending;
                        # completed prefixes have already been consumed.
                        self._capability_monitor.initialize_active_from_verified_evidence(
                            evidence=initial_evidence,
                        )
                # Consume after success or the intentional non-current skip.
                self._pending_capability_monitoring_initializations = (
                    self._pending_capability_monitoring_initializations[1:]
                )

    def run_capability_monitor_tick(
        self,
        *,
        evidence: CapabilityEvidenceWindow,
    ) -> CapabilityMonitorTickResult:
        """Run one bounded host-scheduled monitor evaluation without ingest traffic."""
        demotions = self._revalidate_capability_monitoring_authorities()
        for demotion in demotions:
            if demotion.status.capability_fingerprint == evidence.capability_fingerprint:
                return demotion
        return self._capability_monitor.tick(evidence=evidence)

    def process_capability_monitoring(
        self, *, max_items: int = 1
    ) -> tuple[CapabilityMonitorTickResult, ...]:
        """Run one bounded no-ingest scheduler pass over host evidence windows."""

        if max_items < 1:
            raise ValueError("max_items must be positive")
        initial_demotions = self._revalidate_capability_monitoring_authorities()
        results_by_capability = {
            result.status.capability_fingerprint: result for result in initial_demotions
        }
        provider = self._capability_monitoring_evidence_provider
        fingerprints = self._capability_monitor.configured_capability_fingerprints
        limit = max(max_items, len(fingerprints))
        windows: tuple[CapabilityEvidenceWindow, ...] = ()
        provider_failure_reason: str | None = None
        if provider is not None:
            try:
                candidate = provider.load_evidence_windows(max_items=limit)
            except (OSError, RuntimeError, TypeError, ValueError):
                provider_failure_reason = "provider_failure_known_exception"
            except Exception:
                # The external evidence-provider port is fail-closed.  Do not
                # expose exception messages or permit an unaccounted poll.
                provider_failure_reason = "provider_failure_unexpected_exception"
            else:
                if not isinstance(candidate, tuple):
                    provider_failure_reason = "provider_failure_non_tuple"
                elif len(candidate) > limit:
                    provider_failure_reason = "provider_failure_oversized_result"
                else:
                    by_capability: dict[str, CapabilityEvidenceWindow] = {}
                    for window in candidate:
                        if not isinstance(window, CapabilityEvidenceWindow):
                            provider_failure_reason = "provider_failure_non_window"
                            break
                        if window.capability_fingerprint not in fingerprints:
                            provider_failure_reason = "provider_failure_unknown_capability"
                            break
                        if window.capability_fingerprint in by_capability:
                            provider_failure_reason = "provider_failure_duplicate_capability"
                            break
                        by_capability[window.capability_fingerprint] = window
                    if provider_failure_reason is None:
                        windows = candidate
        by_capability = (
            {window.capability_fingerprint: window for window in windows}
            if provider_failure_reason is None
            else {}
        )
        for fingerprint in fingerprints:
            if fingerprint in results_by_capability:
                continue
            window = by_capability.get(fingerprint)
            if window is not None:
                results_by_capability[fingerprint] = self._capability_monitor.tick(
                    evidence=window
                )
                continue
            missing = self._capability_monitor.tick_missing_window(
                capability_fingerprint=fingerprint,
                provider_failure=provider_failure_reason is not None,
                provider_failure_reason=provider_failure_reason,
            )
            if missing is not None:
                results_by_capability[fingerprint] = missing
        return tuple(
            results_by_capability[fingerprint]
            for fingerprint in fingerprints
            if fingerprint in results_by_capability
        )

    def has_governed_certification_authority(self, authority: VerifiedProductionHostAuthority) -> bool:
        """Require the same production authority and the protected write/read ports."""
        return (
            self._production_host_authority is authority
            and self._governed_entity_statements
            and self._ownership_extraction_model is not None
            and self._composed_semantic_runtime is not None
            and self._scoped_read_authority is not None
            and self._graph_observation_runtime is not None
            and self._catalog_read_suppression_view is not None
        )

    def observe_graph(
        self,
        *,
        host_ingress: AuthenticatedHostIngress,
        request: GraphObservationRequest,
    ) -> GraphObservationResponse:
        """Return one registered graph-observation page or a non-disclosing failure."""
        runtime = self._graph_observation_runtime
        if runtime is None:
            return self._observation_denial(cursor=request.cursor)
        return runtime.observe_graph(host_ingress=host_ingress, request=request)

    def resolve_execution_continuation(
        self,
        *,
        host_ingress: AuthenticatedHostIngress,
        task_scope: MemoryScope,
        cohort_selector: GraphObservationCohortSelector,
        expected_graph_revision: str,
        expected_observation_revision: str,
        reference_time: datetime | None = None,
    ) -> ScopedExecutionContinuation | GraphObservationFailure:
        """Resolve continuation through the protected native graph read owner."""
        runtime = self._graph_observation_runtime
        if runtime is None:
            return self._observation_denial(cursor=None)
        return runtime.resolve_execution_continuation(
            host_ingress=host_ingress, task_scope=task_scope, cohort_selector=cohort_selector,
            expected_graph_revision=expected_graph_revision,
            expected_observation_revision=expected_observation_revision, reference_time=reference_time,
        )

    def observe_ingestion_time_attestations(
        self,
        *,
        host_ingress: AuthenticatedHostIngress,
        request: IngestionTimeAttestationRequest,
    ) -> IngestionTimeAttestationResponse:
        """Return one ingestion-time attestation page or a non-disclosing failure."""
        runtime = self._graph_observation_runtime
        if runtime is None:
            return self._observation_denial(cursor=request.cursor)
        return runtime.observe_ingestion_time_attestations(
            host_ingress=host_ingress, request=request,
        )

    @staticmethod
    def _observation_denial(*, cursor: str | None) -> GraphObservationFailure:
        """Exact non-disclosing denial for an unavailable protected runtime."""
        return GraphObservationFailure(
            reason="denied" if cursor is None else "revoked_access",
            request_correlation_token=token_urlsafe(24),
        )

    @overload
    def retrieve_context(
        self,
        request: ScopedContextRequest,
        *,
        opaque_host_ingress: object,
    ) -> ScopedContextActivation: ...

    @overload
    def retrieve_context(
        self,
        request: RankedOwnershipEvidenceRequestV1,
        *,
        opaque_host_ingress: object,
    ) -> RankedOwnershipEvidenceResponseV1: ...

    def retrieve_context(
        self,
        request: ScopedContextRequest | RankedOwnershipEvidenceRequestV1,
        *,
        opaque_host_ingress: object,
    ) -> ScopedContextActivation | RankedOwnershipEvidenceResponseV1:
        """Activate explicit host context from one authority-bound record snapshot."""

        if type(request) is RankedOwnershipEvidenceRequestV1:
            return self._retrieve_ranked_ownership(request, opaque_host_ingress=opaque_host_ingress)

        try:
            request = ScopedContextRequest.model_validate(request.model_dump(mode="python"))
        except (AttributeError, ValidationError):
            return _scoped_empty(ScopedContextStatus.INVALID_REQUEST)
        authority = self._scoped_read_authority
        if authority is None:
            return _scoped_empty(ScopedContextStatus.DENIED)
        grant = authority.resolve(opaque_host_ingress, task_id=request.host_task_id, state_id=request.host_state_id)
        if grant is None:
            return _scoped_empty(ScopedContextStatus.DENIED)
        try:
            revision, records = self._memory_plane.read_snapshot()
            if self._revoked_view is not None:
                records = self._revoked_view.filter_records(records)
            activation = ScopedContextAssembler(
                legacy_bootstrap_v3_projection_verifier=self._semantic_atomic_store,
                catalog_bundle_locator=self._catalog_bundle_locator,
            ).assemble(request=request, revision=revision, records=records, grant=grant)
        except (
            ScopedSnapshotBackendError,
            ScopedSnapshotDecodeError,
            MemoryPlaneCorruptionError,
            OSError,
        ):
            return _scoped_empty(ScopedContextStatus.UNAVAILABLE)

        def release_current_grants(
            _revision: int, release_records: tuple[CanonicalMemoryRecord, ...],
        ) -> ScopedContextActivation:
            # This callback has no write or recursive store access. The
            # durable grant-state proof and host receipt share the store lock,
            # so a cross-process revoke serializes before this snapshot or
            # after its completed release.
            if not catalog_visibility_current_at_release(
                records=release_records, original_records=records,
                grant=grant, activation=activation,
                catalog_bundle_locator=self._catalog_bundle_locator,
            ):
                return _scoped_empty(ScopedContextStatus.DENIED)
            receipt = authority.authorize_release(grant)
            if receipt is None:
                return _scoped_empty(ScopedContextStatus.DENIED)
            if activation.status not in {
                ScopedContextStatus.COMPLETE,
                ScopedContextStatus.PARTIAL_OPTIONAL,
            }:
                return activation
            return ScopedContextActivation.model_validate(
                activation.model_dump(mode="python") | {
                    "authority_binding_receipt": receipt,
                }
            )

        if not catalog_visibility_recheck_required(records=records, activation=activation):
            receipt = authority.authorize_release(grant)
            if receipt is None:
                return _scoped_empty(ScopedContextStatus.DENIED)
            if activation.status not in {
                ScopedContextStatus.COMPLETE,
                ScopedContextStatus.PARTIAL_OPTIONAL,
            }:
                return activation
            return ScopedContextActivation.model_validate(
                activation.model_dump(mode="python") | {
                    "authority_binding_receipt": receipt,
                }
            )
        try:
            result = self._memory_plane.read_snapshot_linearized(release_current_grants)
            if not isinstance(result, ScopedContextActivation):
                return _scoped_empty(ScopedContextStatus.UNAVAILABLE)
            return result
        except (
            ScopedSnapshotBackendError,
            ScopedSnapshotDecodeError,
            MemoryPlaneCorruptionError,
            OSError,
        ):
            return _scoped_empty(ScopedContextStatus.UNAVAILABLE)

    def _ensure_writer_admission_record(self) -> None:
        if not self._owns_writer_admission_record:
            return
        if self._writer_admission_record_initialized:
            return
        # A profile-less reopened service owns no replacement identity.  An
        # existing durable record is authoritative only after `current()`
        # revalidates its closed admission and ownership manifest.
        if self._memory_plane.get_record(writer_admission_memory_id()) is not None:
            self._semantic_writer_admission.current()
            self._writer_admission_record_initialized = True
            return
        self._semantic_writer_admission.create_initial_evidence_only(
            admission_id="memorii-provider-semantic-writer-v1",
            writer_implementation_fingerprint="memorii-provider-semantic-evidence-only-v1",
            graph_schema_fingerprint="memorii-semantic-graph-preactivation-v1",
        )
        self._writer_admission_record_initialized = True

    def _new_canonical_evidence_arena(self) -> CanonicalEvidenceArena:
        """Create one private owner per provider invocation or recovery item."""
        return CanonicalEvidenceArena(
            enabled=self._canonical_evidence_enabled,
            observability_dispatcher=self._canonical_closure_dispatcher,
        )

    def sync_event(
        self,
        *,
        operation: ProviderOperation,
        content: str,
        operation_id: str,
        role: str | None = None,
        target: str | None = None,
        action: str | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        user_id: str | None = None,
        language: str = "en",
        speaker_id: str | None = None,
        timestamp: datetime | None = None,
        source_modality: SourceModality | None = None,
        authenticated_host_ingress: AuthenticatedHostIngress | None = None,
    ) -> ProviderSyncResult:
        with CanonicalEvidenceArena(enabled=self._canonical_evidence_enabled, observability_dispatcher=self._canonical_closure_dispatcher) as canonical_evidence_arena:
            event = make_event(
                event_id=operation_id,
                operation=operation,
                content=content,
                role=role,
                target=target,
                action=action,
                session_id=session_id,
                task_id=task_id,
                user_id=user_id,
                language=language,
                speaker_id=speaker_id,
                timestamp=timestamp or self._now_provider(),
                source_modality=source_modality,
            )
            return self._ingest_event(
                event,
                authenticated_host_ingress=authenticated_host_ingress,
                canonical_evidence_arena=canonical_evidence_arena,
            )

    def _sync_composite_event(
        self,
        *,
        operation: ProviderOperation,
        content: str,
        composite_operation_id: str,
        role: str | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        user_id: str | None = None,
        authenticated_host_ingress: AuthenticatedHostIngress | None = None,
    ) -> ProviderSyncResult:
        """Internal-only typed composite coordinate path used by Hermes fan-out."""

        if not composite_operation_id.startswith("composite:v1:"):
            raise ValueError("internal composite event requires a composite coordinate")
        # This path is not exposed through ProviderEvent validation or any
        # caller-selectable API.  The adapter obtains the value only from the
        # canonical domain-separated coordinate constructor.
        event = ProviderEvent.model_construct(
            event_id=composite_operation_id,
            operation=operation,
            content=content,
            role=role,
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            language="en",
            timestamp=self._now_provider(),
        )
        with CanonicalEvidenceArena(enabled=self._canonical_evidence_enabled, observability_dispatcher=self._canonical_closure_dispatcher) as canonical_evidence_arena:
            return self._ingest_event(
                event,
                authenticated_host_ingress=authenticated_host_ingress,
                canonical_evidence_arena=canonical_evidence_arena,
            )

    def _ingest_event(
        self,
        event: ProviderEvent,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress | None,
        canonical_evidence_arena: CanonicalEvidenceArena,
    ) -> ProviderSyncResult:
        ingress = self._preflight_ingress(authenticated_host_ingress)
        result, _, evolution_result = self._provider_ingestion.ingest(
            event,
            defer_assertions=event.operation
            in {
                ProviderOperation.CHAT_USER_TURN,
                ProviderOperation.CHAT_ASSISTANT_TURN,
            },
            authenticated_ingress=ingress,
            canonical_evidence_arena=canonical_evidence_arena,
            ingress_is_current=lambda: ingress is not None and self._resolve_ingress(authenticated_host_ingress) == ingress,
        )
        self._last_memory_evolution_result = evolution_result
        return result

    def _resolve_ingress(self, host_ingress: AuthenticatedHostIngress | None):
        if host_ingress is None or self._authenticated_ingress_resolver is None:
            return None
        try:
            return self._authenticated_ingress_resolver.resolve(host_ingress, self._now_provider())
        except AuthenticatedIngressResolutionError:
            return None

    def _preflight_ingress(self, host_ingress: AuthenticatedHostIngress | None):
        """Resolve ingress before the sole durable writer-admission boundary."""
        ingress = self._resolve_ingress(host_ingress)
        if ingress is not None:
            self._ensure_writer_admission_record()
            self._revalidate_capability_monitoring_authorities()
            self._validate_semantic_runtime_after_ingress()
        return ingress

    def submit_tool_result(
        self, *,
        proof: DirectoryToolCompletionV1,
        original_bytes: bytes,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> ProviderSyncResult:
        """Accept an enrolled directory invocation over the host-only port."""
        if not isinstance(proof, DirectoryToolCompletionV1):
            return ProviderSyncResult(blocked_reasons={"semantic_ingestion": "ownership_source_denied"})
        return self._submit_ownership_source(proof, original_bytes, authenticated_host_ingress)

    def submit_observed_source(
        self, *,
        proof: HostObservedSourceV1,
        original_bytes: bytes,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> ProviderSyncResult:
        """Accept a direct assertion or unverified report from the same scoped host."""
        if not isinstance(proof, HostObservedSourceV1):
            return ProviderSyncResult(blocked_reasons={"semantic_ingestion": "ownership_source_denied"})
        return self._submit_ownership_source(proof, original_bytes, authenticated_host_ingress)

    def _submit_ownership_source(
        self, proof: OwnershipSourceProof, original_bytes: bytes, host_ingress: AuthenticatedHostIngress,
    ) -> ProviderSyncResult:
        verifier = self._ownership_source_verifier
        denied = ProviderSyncResult(blocked_reasons={"semantic_ingestion": "ownership_source_denied"})
        runtime, profile = self._composed_semantic_runtime, self._bootstrap_profile
        if verifier is None or runtime is None or profile is None:
            return denied
        ingress = self._resolve_ingress(host_ingress)
        if ingress is None:
            return denied
        egress_binding: ProviderEgressBinding | None = None
        egress_decision: ProviderEgressDecision | None = None

        def check_current() -> None:
            now = self._now_provider()
            current = self._resolve_ingress(host_ingress)
            if current is None or current != ingress:
                raise OwnershipSourceDenied("ownership source authority changed")
            if runtime.verify_authorization(profile=profile, use_point="pre_commit", server_time=now) is None:
                raise OwnershipSourceDenied("ownership source deployment authority is unavailable")
            verifier.verify(proof=proof, original_bytes=original_bytes, ingress=current, server_time=now)
            if egress_binding is not None and egress_decision is not None and verify_current_egress(
                self._ownership_egress_policy, binding=egress_binding, at=now,
            ) != egress_decision:
                raise OwnershipSourceDenied("ownership source egress authority changed")

        try:
            text = verifier.verify(proof=proof, original_bytes=original_bytes, ingress=ingress, server_time=self._now_provider())
            verified_source = VerifiedOwnershipSource(proof, text)
            governance = ingress.semantic_egress_governance
            eligible_assertion = ownership_assertion_spans(verified_source) is not None
            governed_entity_ingestion = False
            if self._governed_entity_statements:
                from memorii.core.memory_evolution.governed_entity_statements import governed_entity_statements

                governed_entity_ingestion = bool(governed_entity_statements(verified_source))
            if not self._ownership_admit_only and (eligible_assertion or governed_entity_ingestion):
                source_authority = ingress.semantic_source_authority
                interval = ingress.semantic_source_interval
                if (
                    source_authority is None
                    or source_authority.authority_class != ownership_source_authority_class(proof)
                    or interval is None
                    or interval.start != proof.source_time
                ):
                    return denied
            if (
                not self._ownership_admit_only
                and self._ownership_egress_policy is not None
                and governance is not None
                and eligible_assertion
            ):
                if self._ownership_extraction_model is not None and (
                    governance.provider != "openai" or governance.model != self._ownership_extraction_model
                ):
                    return denied
                source_id = f"semantic_ingestion:source:{proof.delivery_identity.delivery_key_digest}"
                egress_binding = ProviderEgressBinding(
                    tenant_id=ingress.delivery_principal_binding.tenant_partition_id,
                    source_id=source_id, segment_id="segment-0",
                    source_digest=step_one_source_digest(
                        source_id=source_id, delivery_key_digest=proof.delivery_identity.delivery_key_digest,
                        original_text=text,
                    ),
                    **governance.model_dump(mode="python"),
                )
                egress_decision = verify_current_egress(
                    self._ownership_egress_policy, binding=egress_binding, at=self._now_provider(),
                )
            # Verify the whole proof before the preflight can initialize a writer.
            if self._preflight_ingress(host_ingress) != ingress:
                return denied
            alias = None
            if proof.kind == "anonymous_report" and self._ownership_report_policy_digest is not None:
                from memorii.core.memory_evolution.atomic_store import ownership_alias_evidence_from_detached
                from memorii.core.memory_evolution.directory_source import OwnershipAliasEvidenceV1

                def resolve_alias(
                    write_revision: int, records: tuple[CanonicalMemoryRecord, ...],
                ) -> OwnershipAliasEvidenceV1 | None:
                    check_current()
                    snapshot = self._semantic_atomic_store.read_detached_observation_authority(
                        write_revision=write_revision, records=records,
                        snapshot_created_at=self._clock.now_utc(),
                    )
                    return ownership_alias_evidence_from_detached(snapshot, subject=proof.subject.subject)

                selected = self._memory_plane.read_verified_write_snapshot_linearized(resolve_alias)
                if isinstance(selected, OwnershipAliasEvidenceV1):
                    alias = selected
            with self._new_canonical_evidence_arena() as arena:
                result, _, _ = self._provider_ingestion._ingest_semantic_source(
                    ProviderSyncResult(), verified_source,
                    authenticated_ingress=ingress, canonical_evidence_arena=arena,
                    transaction_precondition=check_current,
                    report_alias=alias,
                    report_policy_digest=self._ownership_report_policy_digest,
                    stop_after_admission=self._ownership_admit_only,
                    ownership_egress=egress_decision,
                    governed_entity_ingestion=governed_entity_ingestion,
                )
            return result
        except (OSError, ValueError, PreplanningStoreError):
            return denied

    def _revalidate_capability_monitoring_authorities(
        self,
    ) -> tuple[CapabilityMonitorTickResult, ...]:
        """Run retained live deployment-trust checks before monitor or learned use."""
        now = self._clock.now_utc()
        demotions: list[CapabilityMonitorTickResult] = []
        for authority in self._verified_capability_monitoring_authorities:
            if not capability_monitoring_authority_is_current(authority, server_time=now):
                result = self._capability_monitor.demote_untrusted_authority(
                    capability_fingerprint=authority._policy.capability_fingerprint
                )
                if result is not None:
                    demotions.append(result)
        return tuple(demotions)

    @contextmanager
    def _require_current_capability_authorizations_for_group(
        self, fingerprints: tuple[str, ...]
    ) -> Iterator[None]:
        """Hold host revocation linearizers through the group write CAS."""
        now = self._clock.now_utc()
        authorities = {
            authority._policy.capability_fingerprint: authority
            for authority in self._verified_capability_monitoring_authorities
        }
        if len(authorities) != len(self._verified_capability_monitoring_authorities) or any(
            fingerprint not in authorities for fingerprint in fingerprints
        ):
            raise PreplanningStoreError("capability deployment authorization is unavailable")
        unavailable: list[str] = []
        with ExitStack() as stack:
            for fingerprint in fingerprints:
                if not stack.enter_context(
                    capability_monitoring_authority_current_use(
                        authorities[fingerprint], server_time=now
                    )
                ):
                    unavailable.append(fingerprint)
            if not unavailable:
                yield
                return
        for fingerprint in unavailable:
            self._capability_monitor.demote_untrusted_authority(
                capability_fingerprint=fingerprint
            )
        raise PreplanningStoreError("capability deployment authorization is not current")

    def _validate_semantic_runtime_after_ingress(self) -> None:
        if self._semantic_runtime_validated_after_ingress:
            return
        runtime = self._composed_semantic_runtime
        if runtime is None or self._bootstrap_profile is None:
            return
        runtime.validate(profile=self._bootstrap_profile, server_time=self._now_provider())
        self._semantic_runtime_validated_after_ingress = True

    def lookup_semantic_ingestion_outcome(
        self,
        request: SemanticIngestionOutcomeLookupRequest,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> SemanticIngestionOutcomeLookupResponse:
        """Use the sole authenticated, intentionally non-disclosing result path."""

        release = self._semantic_outcome_read_release if self._memory_plane.uses_jsonl_store else None

        def resolve_current_ingress():
            return self._resolve_ingress(authenticated_host_ingress)

        try:
            with release() if release is not None else nullcontext():
                ingress = resolve_current_ingress()
                if ingress is None:
                    return SemanticIngestionOutcomeLookupResponse()
                return self._semantic_ingestion_admission.lookup(
                    request,
                    authenticated_ingress=ingress,
                    atomic_store=self._semantic_atomic_store,
                    sample_revocations=self._catalog_read_suppression_view,
                    resolve_current_ingress=resolve_current_ingress if release is not None else None,
                    verified_profile=self._bootstrap_profile,
                )
        except (OSError, ValueError):
            return SemanticIngestionOutcomeLookupResponse()

    def lookup_partial_semantic_ingestion_outcome(
        self,
        request: SemanticIngestionOutcomeLookupRequest,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> SemanticIngestionPartialOutcomeLookupResponse:
        """Read a partial source result without interpreting it as fully committed."""
        release = self._semantic_outcome_read_release if self._memory_plane.uses_jsonl_store else None

        def resolve_current_ingress():
            return self._resolve_ingress(authenticated_host_ingress)

        try:
            with release() if release is not None else nullcontext():
                ingress = resolve_current_ingress()
                if ingress is None:
                    return SemanticIngestionPartialOutcomeLookupResponse()
                return self._semantic_ingestion_admission.lookup_partial(
                    request, authenticated_ingress=ingress, atomic_store=self._semantic_atomic_store,
                    sample_revocations=self._catalog_read_suppression_view,
                    resolve_current_ingress=resolve_current_ingress if release is not None else None,
                    verified_profile=self._bootstrap_profile,
                )
        except (OSError, ValueError):
            return SemanticIngestionPartialOutcomeLookupResponse()

    def submit_structured_fact(
        self,
        request: StructuredFactSubmissionRequest,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> StructuredFactSubmissionResponse:
        """Run an authenticated no-key fact through the retained V3 terminal."""

        try:
            ingress = self._preflight_ingress(authenticated_host_ingress)
        except MemoryPlaneCorruptionError:
            # A newly composed service validates durable writer admission
            # before catalog selection.  Keep this public no-key boundary
            # fail-closed when that JSONL image cannot be decoded.
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="base_catalog_unavailable"
            )
        resolver = self._structured_submission_authority_resolver
        if ingress is None:
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="ingress_unavailable"
            )
        if resolver is None:
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="authority_unavailable"
            )
        try:
            authority = resolver.resolve_submission_authority(
                authenticated_ingress=ingress,
                request=request.authority_request,
            )
        except (OSError, ValueError):
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="authority_unavailable"
            )
        if authority is None:
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="authority_denied"
            )
        if (
            authority.authenticated != request.authority_request.authenticated
            or authority.source_grant != request.authority_request.source_grant
            or authority.fact_grant != request.authority_request.fact_grant
            or authority.catalog_visibility_grant
            != request.authority_request.catalog_visibility_grant
        ):
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="authority_denied"
            )
        source = self._memory_plane.get_record(request.source_id)
        try:
            if source is not None and has_ownership_report(source):
                return StructuredFactSubmissionResponse(status="denied", denial_reason="authority_denied")
        except ValueError:
            return StructuredFactSubmissionResponse(status="denied", denial_reason="authority_denied")
        captured_pin = request.captured_pin
        pin = None
        try:
            captured_source = self._semantic_atomic_store.classify_captured_turn_source(
                source_id=request.source_id, source_digest=request.source_digest,
            )
        except (OSError, ValueError, PreplanningStoreError):
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="retained_source_denied"
            )
        if captured_source:
            if not isinstance(captured_pin, CapturedCatalogPinReference):
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="retained_source_denied"
                )
            try:
                ledger, _coordination_record, _coordination = (
                    self._semantic_atomic_store._load_captured_turn_coordination(
                        source_id=request.source_id, source_digest=request.source_digest,
                    )
                )
                pin = self._semantic_atomic_store.load_captured_turn_catalog_pin(
                    ledger=ledger, authority=authority,
                )
            except (OSError, ValueError, PreplanningStoreError):
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="retained_source_denied"
                )
            if (
                pin is None
                or pin.capture_id != captured_pin.capture_id
                or pin.memory_id != captured_pin.pin_memory_id
                or pin.pin_digest != captured_pin.pin_digest
                or pin.catalog_scope != captured_pin.catalog_scope
                or pin.catalog_digest != captured_pin.catalog_digest
                or pin.selected_version_id != captured_pin.selected_version_id
                or pin.selected_version_digest != captured_pin.selected_version_digest
                or pin.runtime_bundle_digest != captured_pin.runtime_bundle_digest
                or authority.catalog.catalog_scope != pin.catalog_scope
                or authority.catalog.catalog_digest != pin.catalog_digest
            ):
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="retained_source_denied"
                )
        elif captured_pin is not None:
            try:
                pin = self._semantic_atomic_store.pin_retained_source_catalog(
                    source_id=request.source_id,
                    source_digest=request.source_digest,
                    authority=authority,
                    writer_binding=self._provider_ingestion._current_writer_binding(),
                )
            except (OSError, ValueError, PreplanningStoreError):
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="retained_source_denied"
                )
            if (
                pin.capture_id != captured_pin.capture_id
                or pin.memory_id != captured_pin.pin_memory_id
                or pin.pin_digest != captured_pin.pin_digest
                or pin.catalog_scope != captured_pin.catalog_scope
                or pin.catalog_digest != captured_pin.catalog_digest
                or pin.selected_version_id != captured_pin.selected_version_id
                or pin.selected_version_digest != captured_pin.selected_version_digest
                or pin.runtime_bundle_digest != captured_pin.runtime_bundle_digest
            ):
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="retained_source_denied"
                )
        else:
            try:
                seed = self._catalog_selection_repository.resolve_selected_base(
                    expected_catalog_digest=request.authority_request.expected_catalog_digest
                )
            except (MemoryPlaneCorruptionError, OSError, ValueError):
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="base_catalog_unavailable"
                )
            if authority.catalog != seed:
                return StructuredFactSubmissionResponse(
                    status="denied", denial_reason="authority_denied"
                )
        try:
            submission = request.bind_authority(authority=authority)
            self._validate_structured_source_spans(submission)
        except (OSError, ValueError):
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="source_span_denied"
            )
        try:
            # Allocate one writer binding with the retained operation.  The
            # replay cannot later switch to a predecessor binding while it
            # persists grants, controls, and its terminal.
            writer_binding = self._provider_ingestion._current_writer_binding()
            accepted = GovernedSourceAdmissionService(
                self._memory_plane
            ).allocate_retained_source_operation(
                request=RetainedSourceOperationRequest(
                    source_id=submission.source_id,
                    source_digest=submission.source_digest,
                    canonical_envelope=submission.canonical_envelope(),
                ),
                authenticated_ingress=ingress,
            )
            self._activate_structured_submission_authority(
                accepted=accepted, authority=authority, writer_binding=writer_binding,
            )
        except StructuredSubmissionGrantRevokedError:
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="authorization_revoked"
            )
        except (OSError, ValueError, PreplanningStoreError):
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="retained_source_denied"
            )
        try:
            terminal = self._semantic_atomic_store.recover_retained_structured_terminal(
                accepted=accepted, authority=authority,
            )
        except StructuredSubmissionGrantRevokedError:
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="authorization_revoked"
            )
        except (OSError, ValueError, PreplanningStoreError):
            return StructuredFactSubmissionResponse(
                status="denied", denial_reason="retained_source_denied"
            )
        if terminal is not None:
            return self._structured_submission_response(
                terminal=terminal, operation_id=accepted.operation_fence_binding.operation_id,
            )
        try:
            with self._new_canonical_evidence_arena() as arena:
                self._provider_ingestion.execute_retained_structured_proposal(
                    accepted=accepted, submission=submission, authenticated_ingress=ingress,
                    canonical_evidence_arena=arena, writer_binding=writer_binding,
                    captured_catalog_pin=pin,
                )
            persisted = self._semantic_atomic_store.recover_retained_structured_terminal(
                accepted=accepted, authority=authority,
            )
        except StructuredSubmissionGrantRevokedError:
            return StructuredFactSubmissionResponse(status="denied", denial_reason="authorization_revoked")
        except (OSError, ValueError, PreplanningStoreError):
            return StructuredFactSubmissionResponse(status="unavailable")
        if persisted is None:
            return StructuredFactSubmissionResponse(status="unavailable")
        return self._structured_submission_response(
            terminal=persisted, operation_id=accepted.operation_fence_binding.operation_id,
        )

    @staticmethod
    def _structured_submission_response(*, terminal, operation_id: str) -> StructuredFactSubmissionResponse:
        if (
            terminal.terminal_member_schema_version == 4
            and terminal.pre_group_noncommit is not None
            and terminal.pre_group_noncommit.reason == "authorization_revoked_before_commit"
        ):
            return StructuredFactSubmissionResponse(status="authorization_revoked_before_commit", operation_id=operation_id)
        final_status = terminal.canonical_source_result.canonical_source_result.final_status
        if final_status in {"fully_committed", "partially_committed"}:
            return StructuredFactSubmissionResponse(status="committed", operation_id=operation_id)
        if final_status in {"unresolved", "evidence_only"}:
            return StructuredFactSubmissionResponse(status="abstained", operation_id=operation_id)
        if final_status == "rejected":
            return StructuredFactSubmissionResponse(status="rejected", operation_id=operation_id)
        return StructuredFactSubmissionResponse(status="unavailable")

    def lookup_structured_fact_status(
        self,
        request: StructuredFactSubmissionStatusRequest,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> StructuredFactSubmissionStatusResponse:
        """Return a protected native terminal classification for one operation."""
        ingress = self._preflight_ingress(authenticated_host_ingress)
        resolver = self._structured_submission_authority_resolver
        if ingress is None:
            return StructuredFactSubmissionStatusResponse(
                status="denied", denial_reason="ingress_unavailable"
            )
        if resolver is None:
            return StructuredFactSubmissionStatusResponse(
                status="denied", denial_reason="authority_unavailable"
            )
        try:
            authority = resolver.resolve_submission_authority(
                authenticated_ingress=ingress, request=request.authority_request,
            )
        except (OSError, ValueError):
            return StructuredFactSubmissionStatusResponse(
                status="denied", denial_reason="authority_unavailable"
            )
        if authority is None:
            return StructuredFactSubmissionStatusResponse(
                status="denied", denial_reason="authority_denied"
            )
        try:
            terminal = self._semantic_atomic_store.recover_retained_structured_terminal_by_operation(
                operation_id=request.operation_id, authority=authority,
            )
        except StructuredSubmissionGrantRevokedError:
            return StructuredFactSubmissionStatusResponse(
                status="denied", denial_reason="authorization_revoked"
            )
        except (OSError, ValueError, PreplanningStoreError):
            return StructuredFactSubmissionStatusResponse(status="unavailable")
        if terminal is not None:
            submission = self._structured_submission_response(
                terminal=terminal, operation_id=request.operation_id,
            )
            if submission.status != "unavailable":
                return StructuredFactSubmissionStatusResponse(
                    status=submission.status, operation_id=request.operation_id,
                )
        return StructuredFactSubmissionStatusResponse(status="unavailable")

    def list_ontology_coverage_statuses(
        self,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> CoverageObservationStatusResponse:
        """Return source-text-free discovery state within the caller's exact scope."""

        ingress = self._preflight_ingress(authenticated_host_ingress)
        if ingress is None:
            return CoverageObservationStatusResponse(status="denied")
        principal_id = ingress.delivery_principal_binding.principal_subject_id
        agent_id = ingress.authenticated_agent_id
        source_scope_digest = (
            ingress.required_outcome_scopes.required_scope_set_digest
        )
        try:
            observations = tuple(
                CoverageObservationStatus.from_observation(observation)
                for observation in CoverageObservationRepository(
                    self._memory_plane
                ).all()
                if observation.principal_id == principal_id
                and observation.agent_id == agent_id
                and observation.source_scope_digest == source_scope_digest
                and (
                    self._revoked_view is None
                    or not self._revoked_view.is_revoked_source(observation.source_id)
                )
            )
        except (OSError, ValueError):
            return CoverageObservationStatusResponse(status="unavailable")
        return CoverageObservationStatusResponse(
            status="ok", observations=observations
        )

    def read_local_ontology_discovery(
        self, *, tenant_partition_id: str, principal_id: str, agent_id: str,
    ) -> CoverageDiscoveryStatus:
        """Project retained evidence for a factory-authenticated installation owner."""
        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> CoverageDiscoveryStatus:
            if self._catalog_read_suppression_view is None:
                return CoverageDiscoveryStatus(status="unavailable")
            suppression = self._catalog_read_suppression_view(records)
            by_id = {record.memory_id: record for record in records}
            observations = tuple(
                item for record in records if (item := CoverageObservationRepository.from_record(record)) is not None
                and (item.principal_id, item.agent_id) == (principal_id, agent_id)
            )
            identities = {
                item.observation_id: proof[1] for item in observations
                if (proof := self._provider_ingestion.retained_coverage_evidence(item, by_id, suppression)) is not None
                and proof[0].delivery_principal_binding.tenant_partition_id == tenant_partition_id
            }
            return project_coverage_discovery(records, observations=observations, identities=identities)

        try:
            result = self._memory_plane.read_snapshot_linearized(read)
        except (OSError, ValueError):
            return CoverageDiscoveryStatus(status="unavailable")
        return result if isinstance(result, CoverageDiscoveryStatus) else CoverageDiscoveryStatus(status="unavailable")

    def _retrieve_ranked_ownership(
        self, request: RankedOwnershipEvidenceRequestV1, *, opaque_host_ingress: object,
    ) -> RankedOwnershipEvidenceResponseV1:
        from memorii.core.provider.directory_read import (
            RankedOwnershipEvidenceResponseV1,
            read_ranked_ownership_evidence,
        )

        if type(opaque_host_ingress) is not OwnershipEvidenceReadIngress:
            return RankedOwnershipEvidenceResponseV1(status="denied")
        trust_policy, report_policy_digest = self._ownership_read_trust_policy, self._ownership_report_policy_digest
        runtime, profile = self._composed_semantic_runtime, self._bootstrap_profile
        if trust_policy is None or report_policy_digest is None or runtime is None or profile is None:
            return RankedOwnershipEvidenceResponseV1(status="unavailable")
        try:
            request = RankedOwnershipEvidenceRequestV1.model_validate(request.model_dump(mode="python"))
        except ValidationError:
            return RankedOwnershipEvidenceResponseV1(status="denied")

        def resolve_current_ingress() -> AuthenticatedIngressContext | None:
            try:
                current = runtime.verify_authorization(
                    profile=profile, use_point="pre_commit", server_time=self._now_provider(),
                )
            except (OSError, ValueError):
                return None
            if current is None:
                return None
            return self._resolve_catalog_read_ingress(opaque_host_ingress.authenticated_host_ingress)

        return read_ranked_ownership_evidence(
            request, ingress=resolve_current_ingress(), resolve_current_ingress=resolve_current_ingress,
            host_request=opaque_host_ingress.host_read_request, host_authority=self._scoped_read_authority,
            memory_plane=self._memory_plane, atomic_store=self._semantic_atomic_store, verified_profile=profile,
            trust_policy=trust_policy, report_policy_digest=report_policy_digest,
            suppression_view=self._catalog_read_suppression_view, now_provider=self._now_provider,
        )

    def _resolve_catalog_read_ingress(self, host_ingress: AuthenticatedHostIngress | None):
        try:
            return self._resolve_ingress(host_ingress)
        except (TypeError, ValueError):
            return None

    def browse_catalog(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ) -> CatalogBrowseResponse:
        return read_catalog_workflow(
            request, operation="browse", ingress=self._resolve_catalog_read_ingress(authenticated_host_ingress),
            host_request=host_read_request, host_authority=self._scoped_read_authority,
            memory_plane=self._memory_plane, locator=self._catalog_bundle_locator,
            now_provider=self._now_provider, legacy_verifier=self._semantic_atomic_store,
            suppression_view=self._catalog_read_suppression_view,
        )

    def inspect_catalog_relation(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ) -> CatalogRelationInspectionResponse:
        return read_catalog_workflow(
            request, operation="inspect", ingress=self._resolve_catalog_read_ingress(authenticated_host_ingress),
            host_request=host_read_request, host_authority=self._scoped_read_authority,
            memory_plane=self._memory_plane, locator=self._catalog_bundle_locator,
            now_provider=self._now_provider, legacy_verifier=self._semantic_atomic_store,
            suppression_view=self._catalog_read_suppression_view,
        )

    def diagnose_structured_recall(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ) -> StructuredRecallDiagnosisResponse:
        return read_catalog_workflow(
            request, operation="diagnose", ingress=self._resolve_catalog_read_ingress(authenticated_host_ingress),
            host_request=host_read_request, host_authority=self._scoped_read_authority,
            memory_plane=self._memory_plane, locator=self._catalog_bundle_locator,
            now_provider=self._now_provider, legacy_verifier=self._semantic_atomic_store,
            suppression_view=self._catalog_read_suppression_view,
        )

    @source_analysis_phase()
    def read_open_graph(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ):
        """Read committed source-bound graph claims under the current host scope."""
        from memorii.core.provider.open_graph_read import (
            OpenGraphReadRequest,
            OpenGraphReadResponse,
            read_open_graph_snapshot,
        )
        from memorii.domain.enums import MemoryDomain

        denied = OpenGraphReadResponse(status="denied")
        unavailable = OpenGraphReadResponse(status="unavailable")
        authority = self._scoped_read_authority
        ingress = self._resolve_catalog_read_ingress(authenticated_host_ingress)
        host = host_read_request
        if authority is None:
            return unavailable
        if ingress is None or host is None:
            return denied
        principal, authenticated = ingress.delivery_principal_binding, host.authenticated
        if (
            principal.principal_subject_id != authenticated.principal_id
            or principal.tenant_partition_id != host.installation_partition_id
            or ingress.authenticated_agent_id != authenticated.agent_id
            or host.fact_scope not in ingress.current_authorized_scopes.scopes
            or f"session:{host.session_id}" not in ingress.required_outcome_scopes.scopes
            or not host.binding_is_current()
        ):
            return denied
        grant = authority.resolve(host.handle, task_id=host.task_id, state_id=host.state_id)
        if grant is None or not grant.rows or any(
            row.domain is not MemoryDomain.SEMANTIC
            or row.user_id != authenticated.principal_id
            or row.task_id not in (None, host.task_id)
            or row.agent_id not in (None, authenticated.agent_id)
            or row.session_id not in (None, host.session_id)
            for row in grant.rows
        ):
            return denied
        from memorii.core.provider.source_scoped_read_authority import ActiveSourceReadGrant

        active_grant = ActiveSourceReadGrant(
            authority=authority, host=host, grant=grant,
            ingress_is_current=lambda: self._resolve_catalog_read_ingress(authenticated_host_ingress) == ingress,
        )
        try:
            query = OpenGraphReadRequest.model_validate(request)
        except ValidationError:
            return denied

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]):
            from memorii.core.memory_plane.store import record_digest

            if not active_grant.authorized():
                return denied, (), ()
            sampler = self._catalog_read_suppression_view
            view = sampler(records) if sampler is not None else self._revoked_view

            def allowed(record: CanonicalMemoryRecord) -> bool:
                if view is None:
                    return True
                source_id = record.content.get("source_id")
                return bool(view.filter_records((record,))) and not (
                    isinstance(source_id, str)
                    and (view.is_revoked_source(source_id) or view.is_revoked_record(source_id))
                )

            date_ids: set[str] = set()
            clause_ids: set[str] = set()
            event_fact_ids: set[str] = set()
            result = read_open_graph_snapshot(
                records=records, request=query, grant=active_grant.grant, verifier=self._semantic_atomic_store,
                now=self._now_provider(), record_allowed=allowed, literal_date_evidence_ids=date_ids,
                source_clause_evidence_ids=clause_ids,
                source_event_fact_evidence_ids=event_fact_ids,
            )
            if not active_grant.authorized():
                return denied, (), ()
            by_id = {row.memory_id: row for row in records}
            if any(key not in by_id for key in date_ids | clause_ids | event_fact_ids):
                return unavailable, (), ()
            evidence = tuple(sorted((key, record_digest(by_id[key])) for key in date_ids | clause_ids | event_fact_ids))
            date_prefixes = ("semantic_ingestion:literal-date-publication:",
                             "semantic_ingestion:literal-date-publication-v2:")
            selected_keys = tuple(sorted(
                [("date", key.removeprefix(prefix)) for key in date_ids for prefix in date_prefixes if key.startswith(prefix)]
                + [("nominal_date", key.removeprefix("semantic_ingestion:nominal-date-publication-v1:")) for key in date_ids
                   if key.startswith("semantic_ingestion:nominal-date-publication-v1:")]
                + [("clause", key.removeprefix("semantic_ingestion:source-clause-publication-v1:")) for key in clause_ids
                   if key.startswith("semantic_ingestion:source-clause-publication-v1:")]
                + [("event_fact", key.removeprefix("semantic_ingestion:source-event-fact-publication-v1:")) for key in event_fact_ids
                   if key.startswith("semantic_ingestion:source-event-fact-publication-v1:")]
            ))
            return result, evidence, selected_keys

        try:
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def read_checked(revision, rows):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, rows):
                        return unavailable, (), ()
                    return read(revision, rows)

                captured = self._memory_plane.read_snapshot_linearized(read_checked)
                if not isinstance(captured, tuple) or len(captured) != 3:
                    return unavailable
                result, _evidence, selected_keys = captured
                if not selected_keys:
                    return result
                for kind, recovery_key in selected_keys:
                    loader = (self._semantic_atomic_store.reload_selected_literal_date_operation_inputs if kind == "date"
                              else self._semantic_atomic_store.reload_selected_source_nominal_date_operation_inputs if kind == "nominal_date"
                              else self._semantic_atomic_store.reload_selected_source_clause_operation_inputs if kind == "clause"
                              else self._semantic_atomic_store.reload_selected_source_event_fact_operation_inputs)
                    if loader(recovery_key_digest=recovery_key) is None:
                        return unavailable

                def release(revision, rows):
                    if any(kind == "date" for kind, _ in selected_keys):
                        self._semantic_atomic_store._require_current_literal_date_selection()
                    if any(kind == "nominal_date" for kind, _ in selected_keys):
                        self._semantic_atomic_store._require_current_source_nominal_date_selection()
                    if any(kind == "clause" for kind, _ in selected_keys):
                        self._semantic_atomic_store._require_current_source_clause_selection()
                    if any(kind == "event_fact" for kind, _ in selected_keys):
                        self._semantic_atomic_store._require_current_source_event_fact_selection()
                    return result if read_checked(revision, rows) == captured else unavailable

                return self._memory_plane.read_snapshot_linearized(release)
        except (OSError, RuntimeError, ValueError):
            return unavailable

    @source_analysis_phase()
    def read_source_event_states(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ):
        """Release requalified event states after a protected snapshot recheck."""
        from memorii.core.memory_evolution.admission import (
            ProtectedAdmissionIndex,
            is_protected_admission_record,
            matches_source_admission_profile_evidence,
            source_admission_index_record_id,
            source_admission_record_content_digest,
        )
        from memorii.core.memory_evolution.atomic_store import source_retention_seal_member_id
        from memorii.core.memory_evolution.bootstrap_profile import (
            GovernedSourceAdmissionFact,
            ProfileSelectedPipelinePending,
        )
        from memorii.core.semantic_ingestion.source_event_state_publication import SourceEventStatePublicationV1
        from memorii.core.semantic_ingestion.source_event_state_publication_v2 import SourceEventStatePublicationV2
        from memorii.core.semantic_ingestion.source_event_state_read import (
            SourceEventStateReadRequest,
            SourceEventStateReadResult,
            event_state_terminal_joins,
            read_source_event_states,
            read_source_event_states_v2,
        )
        from memorii.core.semantic_ingestion.source_event_state_rederivation import InstalledEventStateRederiver
        from memorii.core.semantic_ingestion.source_event_state_rederivation_v2 import InstalledEventStateRederiverV2
        from memorii.domain.enums import MemoryDomain

        unavailable = SourceEventStateReadResult(status="unavailable")
        authority = self._scoped_read_authority
        ingress = self._resolve_catalog_read_ingress(authenticated_host_ingress)
        host = host_read_request
        profile = self._bootstrap_profile
        sampler = self._catalog_read_suppression_view
        if authority is None or ingress is None or host is None or profile is None or sampler is None:
            return unavailable
        principal, authenticated = ingress.delivery_principal_binding, host.authenticated
        if (principal.principal_subject_id != authenticated.principal_id
                or principal.tenant_partition_id != host.installation_partition_id
                or ingress.authenticated_agent_id != authenticated.agent_id
                or host.fact_scope not in ingress.current_authorized_scopes.scopes
                or f"session:{host.session_id}" not in ingress.required_outcome_scopes.scopes
                or not host.binding_is_current()):
            return unavailable
        grant = authority.resolve(host.handle, task_id=host.task_id, state_id=host.state_id)
        if grant is None or not grant.rows:
            return unavailable
        from memorii.core.provider.source_scoped_read_authority import ActiveSourceReadGrant

        active_grant = ActiveSourceReadGrant(
            authority=authority, host=host, grant=grant,
            ingress_is_current=lambda: self._resolve_catalog_read_ingress(authenticated_host_ingress) == ingress,
        )
        try:
            query = SourceEventStateReadRequest.model_validate(request)
        except ValidationError:
            return unavailable

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]):
            snapshot = {record.memory_id: record for record in records}
            if len(snapshot) != len(records):
                return unavailable
            selected = self._semantic_atomic_store.reload_selected_event_state_publication(
                recovery_key_digest=query.recovery_key_digest, snapshot_records=snapshot)
            if selected is None:
                return unavailable
            publication, selected_ids = selected
            if not isinstance(publication, SourceEventStatePublicationV1 | SourceEventStatePublicationV2):
                return unavailable
            if isinstance(publication, SourceEventStatePublicationV2):
                indexes = tuple(snapshot.get(item) for item in selected_ids
                                if snapshot.get(item) is not None
                                and snapshot[item].source_kind == "semantic_ingestion_bootstrap_v3_recovery_index")
                if (len(indexes) != 1 or indexes[0] is None
                        or indexes[0].content.get("luna_recovery_dispatch_progress")
                        != publication.overlay.journal.model_dump(mode="json")):
                    return unavailable
            fence = publication.operation_fence_binding
            source = snapshot.get(fence.source_id)
            index_id = source_admission_index_record_id(fence.delivery_key_digest)
            index = snapshot.get(index_id)
            outcome = snapshot.get(index_id + ":outcome")
            if (source is None or index is None or outcome is None
                    or not is_protected_admission_record(index, record_id=index_id,
                        source_kind="semantic_ingestion_admission_index")
                    or not is_protected_admission_record(outcome, record_id=index_id + ":outcome",
                        source_kind="semantic_ingestion_profile_outcome")):
                return unavailable
            protected = ProtectedAdmissionIndex.model_validate(index.content)
            required = protected.authorize(delivery=fence.delivery_identity, ingress=ingress)
            if (required is None or required != ingress.required_outcome_scopes
                    or protected.operation_fence_binding != fence
                    or not any(row.domain is MemoryDomain.SEMANTIC and row.task_id == source.task_id
                        and row.session_id is None and row.user_id == source.user_id and row.agent_id == source.agent_id
                        and row.execution_node_id is None and row.solver_run_id is None and row.allowed_record_ids is None
                        for row in active_grant.grant.rows)):
                return unavailable
            selected_profile = ProfileSelectedPipelinePending.model_validate(outcome.content)
            fact = GovernedSourceAdmissionFact(source_id=fence.source_id, source_digest=fence.source_digest,
                delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
                delivery_key_digest=fence.delivery_key_digest, required_scope_set_digest=required.required_scope_set_digest,
                admission_index_digest=source_admission_record_content_digest(index))
            if (selected_profile.source_admission != fact or not matches_source_admission_profile_evidence(
                    index_id=index_id, profile=selected_profile, verified=profile, lookup=snapshot.get)):
                return unavailable
            terminal = self._semantic_atomic_store.reload_admitted_source_terminal_v3(
                operation_fence=fence, source=source, required_scopes=required, snapshot=snapshot, verified_profile=profile)
            if (terminal is None or terminal.terminal_member_schema_version != 3
                    or terminal.canonical_source_result.canonical_source_result.final_status not in {"fully_committed", "evidence_only"}):
                return unavailable
            replay = self._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                recovery_key_digest=query.recovery_key_digest, snapshot_records=snapshot)
            if replay is None or not event_state_terminal_joins(publication=publication, terminal=terminal, replay=replay):
                return unavailable
            terminal_records = self._semantic_atomic_store.admitted_source_terminal_evidence_records(
                operation_fence=fence, terminal=terminal, snapshot=snapshot)
            prepared_id = self._semantic_atomic_store._prepared_source_record_id(
                source.memory_id, fence, snapshot_records=snapshot)
            prepared_record = snapshot.get(prepared_id)
            if prepared_record is None:
                return unavailable
            prepared = self._semantic_atomic_store._load_prepared_source_record(
                prepared_record, source.memory_id, fence.source_digest, snapshot_records=snapshot)
            ids = {*selected_ids, *(item.memory_id for item in terminal_records), source.memory_id, index_id,
                   index_id + ":outcome", index_id + ":selection", index_id + ":verification", prepared_id,
                   source_retention_seal_member_id(fence.delivery_key_digest)}
            if any(item not in snapshot for item in ids):
                return unavailable
            closure = tuple(snapshot[item] for item in sorted(ids))
            rederiver = (getattr(self._semantic_atomic_store, "_event_state_rederiver_v2", None)
                         if isinstance(publication, SourceEventStatePublicationV2)
                         else self._semantic_atomic_store._event_state_rederiver)
            if not isinstance(rederiver, InstalledEventStateRederiver | InstalledEventStateRederiverV2):
                return unavailable
            if ((isinstance(publication, SourceEventStatePublicationV2) and not isinstance(rederiver, InstalledEventStateRederiverV2))
                    or (isinstance(publication, SourceEventStatePublicationV1) and not isinstance(rederiver, InstalledEventStateRederiver))):
                return unavailable
            current = rederiver.is_current

            view = sampler(records)
            if (view.is_revoked_source(source.memory_id) or view.is_revoked_record(source.memory_id)
                    or (source.task_id is not None and view.is_revoked_task(source.task_id))
                    or not all(view.keeps_record(item) for item in closure)
                    or self._resolve_catalog_read_ingress(authenticated_host_ingress) != ingress
                    or protected.authorize(delivery=fence.delivery_identity, ingress=ingress) != required
                    or not host.binding_is_current() or not current() or not active_grant.authorized()):
                return unavailable
            return publication, source, prepared, closure

        try:
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def capture_checked(revision, records):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, records):
                        return unavailable
                    return read(revision, records)

                captured = self._memory_plane.read_snapshot_linearized(capture_checked)
            if not isinstance(captured, tuple) or len(captured) != 4:
                return unavailable
            publication, source, prepared, _closure = captured
            if isinstance(publication, SourceEventStatePublicationV2):
                rederiver_v2 = getattr(self._semantic_atomic_store, "_event_state_rederiver_v2", None)
                if not isinstance(rederiver_v2, InstalledEventStateRederiverV2):
                    return unavailable
                candidate = read_source_event_states_v2(publication=publication, request=publication.request,
                    retained_source=prepared, retained_source_record=source, rederive=rederiver_v2,
                    authorize=lambda _publication, _retained: active_grant.authorized(), is_current=rederiver_v2.is_current)
            else:
                rederiver_v1 = self._semantic_atomic_store._event_state_rederiver
                if not isinstance(rederiver_v1, InstalledEventStateRederiver):
                    return unavailable
                candidate = read_source_event_states(publication=publication, request=publication.request,
                    retained_source=prepared, retained_source_record=source, rederive=rederiver_v1,
                    authorize=lambda _publication, _retained: active_grant.authorized(), is_current=rederiver_v1.is_current)
            if candidate.status != "ok":
                return unavailable
            # Model inference must not hold the store lock. Reacquire it to
            # recheck the entire evidence closure, suppression and authority.
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def release(revision: int, records: tuple[CanonicalMemoryRecord, ...]):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, records):
                        return unavailable
                    return candidate if read(revision, records) == captured else unavailable

                return self._memory_plane.read_snapshot_linearized(release)
        except (OSError, RuntimeError, TypeError, ValueError):
            return unavailable

    @source_analysis_phase()
    def read_stanza_only_candidates(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ):
        """Read source-bound candidates under the caller's current source scope."""
        from memorii.core.memory_evolution.admission import (
            ProtectedAdmissionIndex,
            is_protected_admission_record,
            source_admission_index_record_id,
            source_admission_source_digest,
        )
        from memorii.core.memory_evolution.atomic_store import _control_from_record, _control_id
        from memorii.core.memory_evolution.writer_admission import has_activated_operation_admission
        from memorii.core.provider.source_scoped_read_authority import ActiveSourceReadGrant
        from memorii.core.semantic_ingestion.stanza_only_candidate import (
            create_stanza_only_candidate,
            verify_stanza_only_candidate,
        )
        from memorii.core.semantic_ingestion.stanza_only_publication import (
            StanzaOnlyPublicationV1,
            StanzaOnlyPublicationV2,
            decode_stanza_only_publication_record,
            stanza_only_publication_record,
        )
        from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadRequest, StanzaOnlyReadResult
        from memorii.domain.enums import MemoryDomain

        unavailable = StanzaOnlyReadResult(status="unavailable")
        authority, host = self._scoped_read_authority, host_read_request
        ingress = self._resolve_catalog_read_ingress(authenticated_host_ingress)
        sampler = self._catalog_read_suppression_view
        enrollment = self._provider_ingestion._stanza_only_enrollment
        if authority is None or host is None or ingress is None or sampler is None or enrollment is None:
            return unavailable
        principal, authenticated = ingress.delivery_principal_binding, host.authenticated
        if (principal.principal_subject_id != authenticated.principal_id
                or principal.tenant_partition_id != host.installation_partition_id
                or ingress.authenticated_agent_id != authenticated.agent_id
                or host.fact_scope not in ingress.current_authorized_scopes.scopes
                or f"session:{host.session_id}" not in ingress.required_outcome_scopes.scopes
                or not host.binding_is_current()):
            return unavailable
        grant = authority.resolve(host.handle, task_id=host.task_id, state_id=host.state_id)
        if grant is None or not grant.rows:
            return unavailable
        active_grant = ActiveSourceReadGrant(authority=authority, host=host, grant=grant,
            ingress_is_current=lambda: self._resolve_catalog_read_ingress(authenticated_host_ingress) == ingress)
        try:
            query = StanzaOnlyReadRequest.model_validate(request)
        except ValidationError:
            return unavailable

        def capture(_revision: int, records: tuple[CanonicalMemoryRecord, ...]):
            snapshot = {record.memory_id: record for record in records}
            if len(snapshot) != len(records):
                return None
            if query.source_id is not None:
                matches = tuple(item for item in records if item.source_kind == "semantic_ingestion_stanza_only_publication"
                                and item.source_record_ids == [query.source_id])
                record = matches[0] if len(matches) == 1 else None
            else:
                record = snapshot.get(f"semantic_ingestion:stanza-only:{query.operation_fence_digest}")
            if record is None:
                return None
            publication = decode_stanza_only_publication_record(record)
            fence = publication.operation_fence
            source = snapshot.get(fence.source_id)
            index_id = source_admission_index_record_id(fence.delivery_key_digest)
            index = snapshot.get(index_id)
            if ((query.operation_fence_digest is not None and fence.binding_digest != query.operation_fence_digest)
                    or (query.source_id is not None and fence.source_id != query.source_id)
                    or source is None or index is None
                    or publication.request.selection_digest != enrollment.selection.selection_digest
                    or not is_protected_admission_record(index, record_id=index_id,
                        source_kind="semantic_ingestion_admission_index")
                    or source_admission_source_digest(source) != fence.source_digest
                    or stanza_only_publication_record(publication=publication, source=source) != record):
                return None
            protected = ProtectedAdmissionIndex.model_validate(index.content)
            required = protected.authorize(delivery=fence.delivery_identity, ingress=ingress)
            related = ()
            if protected.operation_fence_binding != fence:
                control = snapshot.get(_control_id(fence))
                link = snapshot.get("semantic_ingestion:retained-source-operation:" + fence.operation_fence_id)
                if control is None or link is None or not has_activated_operation_admission(
                    operation_fence=fence, binding=_control_from_record(control).writer_binding,
                    current=records, governed=[],
                ):
                    return None
                related = (control, link)
            if (required is None or required != ingress.required_outcome_scopes
                    or not any(row.domain is MemoryDomain.SEMANTIC and row.task_id == source.task_id
                        and row.session_id is None and row.user_id == source.user_id and row.agent_id == source.agent_id
                        and row.execution_node_id is None and row.solver_run_id is None and row.allowed_record_ids is None
                        for row in active_grant.grant.rows)):
                return None
            closure = (source, index, record, *related)
            view = sampler(records)
            if (view.is_revoked_source(source.memory_id) or view.is_revoked_record(source.memory_id)
                    or (source.task_id is not None and view.is_revoked_task(source.task_id))
                    or not all(view.keeps_record(item) for item in closure)
                    or not enrollment.is_current() or not host.binding_is_current() or not active_grant.authorized()):
                return None
            return publication, source, closure

        try:
            captured = self._memory_plane.read_snapshot_linearized(capture)
            if not isinstance(captured, tuple) or len(captured) != 3:
                return unavailable
            publication, source, _closure = captured
            if not isinstance(publication, (StanzaOnlyPublicationV1, StanzaOnlyPublicationV2)) or not isinstance(source, CanonicalMemoryRecord):
                return unavailable
            candidate = publication.candidate
            attempts = len(publication.progress.dispatches)
            lower = attempts - int(publication.progress.dispatches[-1:] == ("reserved",))
            if candidate is not None:
                if (not verify_stanza_only_candidate(candidate=candidate, source_text=source.text)
                        or (candidate.origin == "stanza" and not enrollment.verify_stanza(candidate, source.text))):
                    return unavailable
                if candidate.origin == "luna":
                    evidence = publication.progress.primary_evidence
                    if evidence is None or candidate != create_stanza_only_candidate(
                        source_id=publication.request.source_id, source_digest=publication.request.source_digest,
                        source_text=source.text, source_start=0, source_end=len(source.text),
                        language=publication.request.language, selection_digest=publication.request.selection_digest,
                        origin="luna", proposal=evidence.proposal,
                    ):
                        return unavailable
                result = StanzaOnlyReadResult(status="ok", candidate=candidate,
                    provider_attempts_lower_bound=lower, provider_attempts_upper_bound=attempts)
            else:
                terminal = publication.terminal if isinstance(publication, StanzaOnlyPublicationV2) else None
                if terminal == "source_only":
                    result = StanzaOnlyReadResult(status="source_only", provider_attempts_lower_bound=lower,
                                                  provider_attempts_upper_bound=attempts)
                elif terminal == "indeterminate":
                    result = StanzaOnlyReadResult(status="indeterminate", provider_attempts_lower_bound=lower,
                                                  provider_attempts_upper_bound=attempts)
                else:
                    result = StanzaOnlyReadResult(status="pending", provider_attempts_lower_bound=lower,
                                                  provider_attempts_upper_bound=attempts)
            if not active_grant.authorized():
                return unavailable
            return self._memory_plane.read_snapshot_linearized(lambda revision, records:
                result if capture(revision, records) == captured else unavailable)
        except (OSError, RuntimeError, TypeError, ValueError):
            return unavailable

    def read_stanza_only_graph(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ):
        """Return a graph-shaped view using the existing candidate read grant."""
        from memorii.core.semantic_ingestion.stanza_only_graph import StanzaCandidateGraphResult, candidate_graph_view
        from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadResult

        read = self.read_stanza_only_candidates(request, authenticated_host_ingress=authenticated_host_ingress,
                                                 host_read_request=host_read_request)
        if not isinstance(read, StanzaOnlyReadResult):
            return StanzaCandidateGraphResult(status="unavailable")
        try:
            return candidate_graph_view(read)
        except (TypeError, ValueError):
            return StanzaCandidateGraphResult(status="unavailable")

    def read_source_mentions(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ):
        """Release requalified source mentions after a protected snapshot recheck."""
        from memorii.core.memory_evolution.admission import (
            ProtectedAdmissionIndex,
            is_protected_admission_record,
            matches_source_admission_profile_evidence,
            source_admission_index_record_id,
            source_admission_record_content_digest,
        )
        from memorii.core.memory_evolution.atomic_store import source_retention_seal_member_id
        from memorii.core.memory_evolution.bootstrap_profile import (
            GovernedSourceAdmissionFact,
            ProfileSelectedPipelinePending,
        )
        from memorii.core.semantic_ingestion.source_mention_publication import SourceMentionPublicationV1
        from memorii.core.semantic_ingestion.source_mention_read import (
            SourceMentionReadRequest,
            SourceMentionReadResult,
            mention_terminal_joins,
            read_source_mentions,
        )
        from memorii.core.semantic_ingestion.source_mention_rederivation import InstalledSourceMentionRederiver
        from memorii.domain.enums import MemoryDomain

        unavailable = SourceMentionReadResult(status="unavailable")
        authority = self._scoped_read_authority
        ingress = self._resolve_catalog_read_ingress(authenticated_host_ingress)
        host = host_read_request
        profile = self._bootstrap_profile
        sampler = self._catalog_read_suppression_view
        if authority is None or ingress is None or host is None or profile is None or sampler is None:
            return unavailable
        principal, authenticated = ingress.delivery_principal_binding, host.authenticated
        if (principal.principal_subject_id != authenticated.principal_id
                or principal.tenant_partition_id != host.installation_partition_id
                or ingress.authenticated_agent_id != authenticated.agent_id
                or host.fact_scope not in ingress.current_authorized_scopes.scopes
                or f"session:{host.session_id}" not in ingress.required_outcome_scopes.scopes
                or not host.binding_is_current()):
            return unavailable
        grant = authority.resolve(host.handle, task_id=host.task_id, state_id=host.state_id)
        if grant is None or not grant.rows:
            return unavailable
        from memorii.core.provider.source_scoped_read_authority import ActiveSourceReadGrant

        active_grant = ActiveSourceReadGrant(
            authority=authority, host=host, grant=grant,
            ingress_is_current=lambda: self._resolve_catalog_read_ingress(authenticated_host_ingress) == ingress,
        )
        try:
            query = SourceMentionReadRequest.model_validate(request)
        except ValidationError:
            return unavailable

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]):
            snapshot = {record.memory_id: record for record in records}
            if len(snapshot) != len(records):
                return unavailable
            selected = self._semantic_atomic_store.reload_selected_mention_publication(
                recovery_key_digest=query.recovery_key_digest, snapshot_records=snapshot)
            if selected is None:
                return unavailable
            publication, selected_ids = selected
            if not isinstance(publication, SourceMentionPublicationV1):
                return unavailable
            indexes = tuple(snapshot.get(item) for item in selected_ids
                            if snapshot.get(item) is not None
                            and snapshot[item].source_kind == "semantic_ingestion_bootstrap_v3_recovery_index")
            if (len(indexes) != 1 or indexes[0] is None
                    or indexes[0].content.get("luna_recovery_dispatch_progress")
                    != publication.overlay.journal.model_dump(mode="json")):
                return unavailable
            fence = publication.operation_fence_binding
            source = snapshot.get(fence.source_id)
            index_id = source_admission_index_record_id(fence.delivery_key_digest)
            index = snapshot.get(index_id)
            outcome = snapshot.get(index_id + ":outcome")
            if (source is None or index is None or outcome is None
                    or not is_protected_admission_record(index, record_id=index_id,
                        source_kind="semantic_ingestion_admission_index")
                    or not is_protected_admission_record(outcome, record_id=index_id + ":outcome",
                        source_kind="semantic_ingestion_profile_outcome")):
                return unavailable
            protected = ProtectedAdmissionIndex.model_validate(index.content)
            required = protected.authorize(delivery=fence.delivery_identity, ingress=ingress)
            if (required is None or required != ingress.required_outcome_scopes
                    or protected.operation_fence_binding != fence
                    or not any(row.domain is MemoryDomain.SEMANTIC and row.task_id == source.task_id
                        and row.session_id is None and row.user_id == source.user_id and row.agent_id == source.agent_id
                        and row.execution_node_id is None and row.solver_run_id is None and row.allowed_record_ids is None
                        for row in active_grant.grant.rows)):
                return unavailable
            selected_profile = ProfileSelectedPipelinePending.model_validate(outcome.content)
            fact = GovernedSourceAdmissionFact(source_id=fence.source_id, source_digest=fence.source_digest,
                delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
                delivery_key_digest=fence.delivery_key_digest, required_scope_set_digest=required.required_scope_set_digest,
                admission_index_digest=source_admission_record_content_digest(index))
            if (selected_profile.source_admission != fact or not matches_source_admission_profile_evidence(
                    index_id=index_id, profile=selected_profile, verified=profile, lookup=snapshot.get)):
                return unavailable
            terminal = self._semantic_atomic_store.reload_admitted_source_terminal_v3(
                operation_fence=fence, source=source, required_scopes=required, snapshot=snapshot, verified_profile=profile)
            if (terminal is None or terminal.terminal_member_schema_version != 3
                    or terminal.canonical_source_result.canonical_source_result.final_status not in {"fully_committed", "evidence_only"}):
                return unavailable
            replay = self._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                recovery_key_digest=query.recovery_key_digest, snapshot_records=snapshot)
            if replay is None or not mention_terminal_joins(publication=publication, terminal=terminal, replay=replay):
                return unavailable
            terminal_records = self._semantic_atomic_store.admitted_source_terminal_evidence_records(
                operation_fence=fence, terminal=terminal, snapshot=snapshot)
            prepared_id = self._semantic_atomic_store._prepared_source_record_id(
                source.memory_id, fence, snapshot_records=snapshot)
            prepared_record = snapshot.get(prepared_id)
            if prepared_record is None:
                return unavailable
            prepared = self._semantic_atomic_store._load_prepared_source_record(
                prepared_record, source.memory_id, fence.source_digest, snapshot_records=snapshot)
            ids = {*selected_ids, *(item.memory_id for item in terminal_records), source.memory_id, index_id,
                   index_id + ":outcome", index_id + ":selection", index_id + ":verification", prepared_id,
                   source_retention_seal_member_id(fence.delivery_key_digest)}
            if any(item not in snapshot for item in ids):
                return unavailable
            closure = tuple(snapshot[item] for item in sorted(ids))
            rederiver = self._semantic_atomic_store._mention_rederiver
            if not isinstance(rederiver, InstalledSourceMentionRederiver):
                return unavailable
            current = rederiver.is_current

            view = sampler(records)
            if (view.is_revoked_source(source.memory_id) or view.is_revoked_record(source.memory_id)
                    or (source.task_id is not None and view.is_revoked_task(source.task_id))
                    or not all(view.keeps_record(item) for item in closure)
                    or self._resolve_catalog_read_ingress(authenticated_host_ingress) != ingress
                    or protected.authorize(delivery=fence.delivery_identity, ingress=ingress) != required
                    or not host.binding_is_current() or not current() or not active_grant.authorized()):
                return unavailable
            return publication, source, prepared, closure

        try:
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def capture_checked(revision, records):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, records):
                        return unavailable
                    return read(revision, records)

                captured = self._memory_plane.read_snapshot_linearized(capture_checked)
            if not isinstance(captured, tuple) or len(captured) != 4:
                return unavailable
            publication, source, prepared, _closure = captured
            rederiver = self._semantic_atomic_store._mention_rederiver
            if not isinstance(rederiver, InstalledSourceMentionRederiver):
                return unavailable
            candidate = read_source_mentions(publication=publication, request=publication.request,
                retained_source=prepared, retained_source_record=source, rederive=rederiver,
                authorize=lambda _publication, _retained: active_grant.authorized(), is_current=rederiver.is_current)
            if candidate.status != "ok":
                return unavailable
            # Model inference must not hold the store lock. Reacquire it to
            # recheck the entire evidence closure, suppression and authority.
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def release(revision: int, records: tuple[CanonicalMemoryRecord, ...]):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, records):
                        return unavailable
                    return candidate if read(revision, records) == captured else unavailable

                return self._memory_plane.read_snapshot_linearized(release)
        except (OSError, RuntimeError, TypeError, ValueError):
            return unavailable

    @source_analysis_phase()
    def read_source_syntax(
        self, request: object, *, authenticated_host_ingress: AuthenticatedHostIngress | None = None,
        host_read_request: CatalogReadHostRequest | None = None,
    ):
        """Release requalified source syntax after a protected snapshot recheck."""
        from memorii.core.memory_evolution.admission import (
            ProtectedAdmissionIndex,
            is_protected_admission_record,
            matches_source_admission_profile_evidence,
            source_admission_index_record_id,
            source_admission_record_content_digest,
        )
        from memorii.core.memory_evolution.atomic_store import source_retention_seal_member_id
        from memorii.core.memory_evolution.bootstrap_profile import (
            GovernedSourceAdmissionFact,
            ProfileSelectedPipelinePending,
        )
        from memorii.core.semantic_ingestion.source_syntax_publication import SourceSyntaxPublicationV1
        from memorii.core.semantic_ingestion.source_syntax_read import (
            SourceSyntaxReadRequest,
            SourceSyntaxReadResult,
            read_source_syntax,
            syntax_terminal_joins,
        )
        from memorii.core.semantic_ingestion.source_syntax_rederivation import InstalledSourceSyntaxRederiver
        from memorii.domain.enums import MemoryDomain

        unavailable = SourceSyntaxReadResult(status="unavailable")
        authority = self._scoped_read_authority
        ingress = self._resolve_catalog_read_ingress(authenticated_host_ingress)
        host = host_read_request
        profile = self._bootstrap_profile
        sampler = self._catalog_read_suppression_view
        if authority is None or ingress is None or host is None or profile is None or sampler is None:
            return unavailable
        principal, authenticated = ingress.delivery_principal_binding, host.authenticated
        if (principal.principal_subject_id != authenticated.principal_id
                or principal.tenant_partition_id != host.installation_partition_id
                or ingress.authenticated_agent_id != authenticated.agent_id
                or host.fact_scope not in ingress.current_authorized_scopes.scopes
                or f"session:{host.session_id}" not in ingress.required_outcome_scopes.scopes
                or not host.binding_is_current()):
            return unavailable
        grant = authority.resolve(host.handle, task_id=host.task_id, state_id=host.state_id)
        if grant is None or not grant.rows:
            return unavailable
        from memorii.core.provider.source_scoped_read_authority import ActiveSourceReadGrant

        active_grant = ActiveSourceReadGrant(
            authority=authority, host=host, grant=grant,
            ingress_is_current=lambda: self._resolve_catalog_read_ingress(authenticated_host_ingress) == ingress,
        )
        try:
            query = SourceSyntaxReadRequest.model_validate(request)
        except ValidationError:
            return unavailable

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]):
            snapshot = {record.memory_id: record for record in records}
            if len(snapshot) != len(records):
                return unavailable
            selected = self._semantic_atomic_store.reload_selected_syntax_publication(
                recovery_key_digest=query.recovery_key_digest, snapshot_records=snapshot)
            if selected is None:
                return unavailable
            publication, selected_ids = selected
            if not isinstance(publication, SourceSyntaxPublicationV1):
                return unavailable
            indexes = tuple(snapshot.get(item) for item in selected_ids
                            if snapshot.get(item) is not None
                            and snapshot[item].source_kind == "semantic_ingestion_bootstrap_v3_recovery_index")
            if (len(indexes) != 1 or indexes[0] is None
                    or indexes[0].content.get("luna_recovery_dispatch_progress")
                    != publication.overlay.journal.model_dump(mode="json")):
                return unavailable
            fence = publication.operation_fence_binding
            source = snapshot.get(fence.source_id)
            index_id = source_admission_index_record_id(fence.delivery_key_digest)
            index = snapshot.get(index_id)
            outcome = snapshot.get(index_id + ":outcome")
            if (source is None or index is None or outcome is None
                    or not is_protected_admission_record(index, record_id=index_id,
                        source_kind="semantic_ingestion_admission_index")
                    or not is_protected_admission_record(outcome, record_id=index_id + ":outcome",
                        source_kind="semantic_ingestion_profile_outcome")):
                return unavailable
            protected = ProtectedAdmissionIndex.model_validate(index.content)
            required = protected.authorize(delivery=fence.delivery_identity, ingress=ingress)
            if (required is None or required != ingress.required_outcome_scopes
                    or protected.operation_fence_binding != fence
                    or not any(row.domain is MemoryDomain.SEMANTIC and row.task_id == source.task_id
                        and row.session_id is None and row.user_id == source.user_id and row.agent_id == source.agent_id
                        and row.execution_node_id is None and row.solver_run_id is None and row.allowed_record_ids is None
                        for row in active_grant.grant.rows)):
                return unavailable
            selected_profile = ProfileSelectedPipelinePending.model_validate(outcome.content)
            fact = GovernedSourceAdmissionFact(source_id=fence.source_id, source_digest=fence.source_digest,
                delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
                delivery_key_digest=fence.delivery_key_digest, required_scope_set_digest=required.required_scope_set_digest,
                admission_index_digest=source_admission_record_content_digest(index))
            if (selected_profile.source_admission != fact or not matches_source_admission_profile_evidence(
                    index_id=index_id, profile=selected_profile, verified=profile, lookup=snapshot.get)):
                return unavailable
            terminal = self._semantic_atomic_store.reload_admitted_source_terminal_v3(
                operation_fence=fence, source=source, required_scopes=required, snapshot=snapshot, verified_profile=profile)
            if (terminal is None or terminal.terminal_member_schema_version != 3
                    or terminal.canonical_source_result.canonical_source_result.final_status not in {"fully_committed", "evidence_only"}):
                return unavailable
            replay = self._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                recovery_key_digest=query.recovery_key_digest, snapshot_records=snapshot)
            if replay is None or not syntax_terminal_joins(publication=publication, terminal=terminal, replay=replay):
                return unavailable
            terminal_records = self._semantic_atomic_store.admitted_source_terminal_evidence_records(
                operation_fence=fence, terminal=terminal, snapshot=snapshot)
            prepared_id = self._semantic_atomic_store._prepared_source_record_id(
                source.memory_id, fence, snapshot_records=snapshot)
            prepared_record = snapshot.get(prepared_id)
            if prepared_record is None:
                return unavailable
            prepared = self._semantic_atomic_store._load_prepared_source_record(
                prepared_record, source.memory_id, fence.source_digest, snapshot_records=snapshot)
            ids = {*selected_ids, *(item.memory_id for item in terminal_records), source.memory_id, index_id,
                   index_id + ":outcome", index_id + ":selection", index_id + ":verification", prepared_id,
                   source_retention_seal_member_id(fence.delivery_key_digest)}
            if any(item not in snapshot for item in ids):
                return unavailable
            closure = tuple(snapshot[item] for item in sorted(ids))
            rederiver = self._semantic_atomic_store._syntax_rederiver
            if not isinstance(rederiver, InstalledSourceSyntaxRederiver):
                return unavailable
            current = rederiver.is_current

            view = sampler(records)
            if (view.is_revoked_source(source.memory_id) or view.is_revoked_record(source.memory_id)
                    or (source.task_id is not None and view.is_revoked_task(source.task_id))
                    or not all(view.keeps_record(item) for item in closure)
                    or self._resolve_catalog_read_ingress(authenticated_host_ingress) != ingress
                    or protected.authorize(delivery=fence.delivery_identity, ingress=ingress) != required
                    or not host.binding_is_current() or not current() or not active_grant.authorized()):
                return unavailable
            return publication, source, prepared, closure

        try:
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def capture_checked(revision, records):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, records):
                        return unavailable
                    return read(revision, records)

                captured = self._memory_plane.read_snapshot_linearized(capture_checked)
            if not isinstance(captured, tuple) or len(captured) != 4:
                return unavailable
            publication, source, prepared, _closure = captured
            rederiver = self._semantic_atomic_store._syntax_rederiver
            if not isinstance(rederiver, InstalledSourceSyntaxRederiver):
                return unavailable
            candidate = read_source_syntax(publication=publication, request=publication.request,
                retained_source=prepared, retained_source_record=source, rederive=rederiver,
                authorize=lambda _publication, _retained: active_grant.authorized(), is_current=rederiver.is_current)
            if candidate.status != "ok":
                return unavailable
            # Model inference must not hold the store lock. Reacquire it to
            # recheck the entire evidence closure, suppression and authority.
            with self._semantic_atomic_store.partial_snapshot_preflight() as candidates:
                def release(revision: int, records: tuple[CanonicalMemoryRecord, ...]):
                    if candidates is not None and not self._semantic_atomic_store.partial_snapshot_matches(candidates, records):
                        return unavailable
                    return candidate if read(revision, records) == captured else unavailable

                return self._memory_plane.read_snapshot_linearized(release)
        except (OSError, RuntimeError, TypeError, ValueError):
            return unavailable

    def read_structured_facts(
        self,
        request: StructuredFactReadRequest,
        *,
        authority_request: StructuredSubmissionAuthorityRequest,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> StructuredFactReadResponse:
        """Release structured facts only from one current, protected snapshot."""
        ingress = self._preflight_ingress(authenticated_host_ingress)
        resolver = self._structured_submission_authority_resolver
        if ingress is None or resolver is None:
            return StructuredFactReadResponse(status="denied")
        try:
            resolved = resolver.resolve_submission_authority(
                authenticated_ingress=ingress, request=authority_request,
            )
        except (OSError, ValueError):
            return StructuredFactReadResponse(status="unavailable")
        if resolved is None:
            return StructuredFactReadResponse(status="denied")
        read_authority = StructuredFactReadAuthority(
            authenticated=resolved.authenticated,
            fact_grant=resolved.fact_grant,
            catalog_visibility_grant=resolved.catalog_visibility_grant,
            paired_evaluation_authority=resolved.paired_evaluation_authority,
            paired_evaluation_bundle=resolved.paired_evaluation_bundle,
        )

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> StructuredFactReadResponse:
            sampler = self._catalog_read_suppression_view
            view = sampler(records) if sampler is not None else self._revoked_view
            if view is not None:
                records = tuple(
                    record for record in view.filter_records(records)
                    if not (
                        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
                        and isinstance(source_id := record.content.get("source_id"), str)
                        and (view.is_revoked_source(source_id) or view.is_revoked_record(source_id))
                    )
                )
            return read_structured_facts_from_snapshot(
                records=records, request=request, authority=read_authority, now=self._now_provider(),
            )

        try:
            result = self._memory_plane.read_snapshot_linearized(read)
        except (MemoryPlaneCorruptionError, OSError, ValueError):
            return StructuredFactReadResponse(status="unavailable")
        return result if isinstance(result, StructuredFactReadResponse) else StructuredFactReadResponse(status="unavailable")

    def _activate_structured_submission_authority(
        self, *, accepted, authority, writer_binding,
    ) -> None:
        """Persist only an authority issued by the configured trusted host resolver.

        The untrusted proposal executor deliberately cannot call this boundary;
        it only reuses the current same-store grants at final V3 commit.
        """
        self._semantic_atomic_store.publish_structured_submission_grant_states(
            accepted=accepted,
            authority=authority,
            writer_binding=writer_binding,
        )

    def provision_structured_submission_authority(self, *, authority: object) -> None:
        """Publish a factory-verified local grant trio before tool advertisement."""
        self._semantic_atomic_store.provision_structured_submission_grant_states(
            authority=authority,
            writer_binding=self._provider_ingestion._current_writer_binding(),
        )

    def pin_captured_turn_catalog(
        self, *, ledger: object, authority_request: StructuredSubmissionAuthorityRequest,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> CatalogCapturedTurnPin | None:
        """Authorize and persist a captured-turn catalog witness before egress."""
        ingress = self._preflight_ingress(authenticated_host_ingress)
        resolver = self._structured_submission_authority_resolver
        if ingress is None or resolver is None:
            return None
        try:
            authority = resolver.resolve_submission_authority(
                authenticated_ingress=ingress, request=authority_request,
            )
        except (OSError, ValueError):
            return None
        if (
            authority is None
            or authority.authenticated != authority_request.authenticated
            or authority.source_grant != authority_request.source_grant
            or authority.fact_grant != authority_request.fact_grant
            or authority.catalog_visibility_grant != authority_request.catalog_visibility_grant
        ):
            return None
        try:
            return self._semantic_atomic_store.pin_captured_turn_catalog(
                ledger=ledger, authority=authority,
                writer_binding=self._provider_ingestion._current_writer_binding(),
            )
        except (MemoryPlaneCorruptionError, OSError, ValueError, PreplanningStoreError):
            return None

    def pin_retained_source_catalog(
        self,
        *,
        source_id: str,
        source_digest: str,
        authority_request: StructuredSubmissionAuthorityRequest,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> CatalogCapturedTurnPin | None:
        """Authorize and pin a generic retained source for learned replay."""
        ingress = self._preflight_ingress(authenticated_host_ingress)
        resolver = self._structured_submission_authority_resolver
        if ingress is None or resolver is None:
            return None
        try:
            authority = resolver.resolve_submission_authority(
                authenticated_ingress=ingress,
                request=authority_request,
            )
        except (OSError, ValueError):
            return None
        if (
            authority is None
            or authority.authenticated != authority_request.authenticated
            or authority.source_grant != authority_request.source_grant
            or authority.fact_grant != authority_request.fact_grant
            or authority.catalog_visibility_grant
            != authority_request.catalog_visibility_grant
        ):
            return None
        try:
            return self._semantic_atomic_store.pin_retained_source_catalog(
                source_id=source_id,
                source_digest=source_digest,
                authority=authority,
                writer_binding=self._provider_ingestion._current_writer_binding(),
            )
        except (MemoryPlaneCorruptionError, OSError, ValueError, PreplanningStoreError):
            return None

    def load_retained_prepared_source(
        self, *, source_id: str, source_digest: str, authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4 | None:
        """Load exact prepared evidence for a provider-owned retained replay."""
        runtime = self._provider_ingestion._semantic_runtime
        repository = None if runtime is None else runtime.prepared_source_repository
        if repository is None:
            return None
        try:
            prepared = repository.load(
                source_id=source_id,
                source_digest=source_digest,
            )
            if prepared is None:
                ingress = self._preflight_ingress(authenticated_host_ingress)
                if ingress is not None:
                    prepared = self._provider_ingestion.prepare_source_for_replay(
                        source_id=source_id, source_digest=source_digest, authenticated_ingress=ingress,
                    )
        except (OSError, ValueError):
            return None
        if (
            prepared is None
            or prepared.source_id != source_id
            or prepared.source_digest != source_digest
        ):
            return None
        return prepared

    def retained_source_session_id(
        self, *, source_id: str, source_digest: str,
    ) -> str | None:
        """Return the immutable source session after exact retained-source join."""
        try:
            source = self._memory_plane.get_record(source_id)
            if (
                source is None
                or source.source_kind != "semantic_ingestion_source"
                or source_admission_source_digest(source) != source_digest
                or not isinstance(source.session_id, str)
            ):
                return None
        except (OSError, TypeError, ValueError):
            return None
        return source.session_id

    def load_captured_turn_catalog_pin(
        self, *, ledger: object, authority_request: StructuredSubmissionAuthorityRequest,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> CatalogCapturedTurnPin | None:
        """Authorize and verify an already-emitted captured-turn catalog pin."""
        ingress = self._preflight_ingress(authenticated_host_ingress)
        resolver = self._structured_submission_authority_resolver
        if ingress is None or resolver is None:
            return None
        try:
            authority = resolver.resolve_submission_authority(
                authenticated_ingress=ingress, request=authority_request,
            )
        except (OSError, ValueError):
            return None
        if (
            authority is None
            or authority.authenticated != authority_request.authenticated
            or authority.source_grant != authority_request.source_grant
            or authority.fact_grant != authority_request.fact_grant
            or authority.catalog_visibility_grant != authority_request.catalog_visibility_grant
        ):
            return None
        try:
            return self._semantic_atomic_store.load_captured_turn_catalog_pin(
                ledger=ledger, authority=authority,
            )
        except (MemoryPlaneCorruptionError, OSError, ValueError, PreplanningStoreError):
            return None

    def resolve_captured_turn_catalog_dispatch(
        self, *, pin: CatalogCapturedTurnPin,
    ) -> str | None:
        """Resolve tool grammar through the same verified historical bundle locator."""
        try:
            return self._semantic_atomic_store.resolve_captured_turn_catalog_dispatch(pin=pin)
        except (MemoryPlaneCorruptionError, OSError, ValueError, PreplanningStoreError):
            return None

    def ensure_catalog_seed_genesis(self) -> None:
        """Establish the exact selected seed after writer admission.

        This is an installation action for verified host composition.  It
        cannot select a child catalog or make a package artifact active.
        """
        self._ensure_writer_admission_record()
        self._catalog_selection_repository.ensure_seed_genesis()

    def ensure_default_catalog_release(self) -> None:
        """Install the verified generated catalog before captured tool egress."""
        self._ensure_writer_admission_record()
        self._catalog_selection_repository.install_default_catalog_release()

    def current_semantic_entity_matches(
        self,
        *,
        canonical_entity_id: str,
        asserted_type: str,
        normalized_alias_key: str,
        expected_fact_scope: str,
    ) -> bool:
        """Verify one active typed entity and alias in canonical graph state."""
        if self._revoked_view is not None and (
            self._revoked_view.is_revoked_entity(canonical_entity_id)
        ):
            return False
        snapshot = self._semantic_atomic_store.graph_state_snapshot()
        entities = [
            record.payload
            for record in snapshot.records
            if isinstance(record.payload, EntityRevision)
            and record.payload.logical_entity_id == canonical_entity_id
            and record.payload.lifecycle == "active"
        ]
        if len(entities) != 1:
            return False
        claims = [
            record.payload
            for record in snapshot.records
            if isinstance(record.payload, ClaimAssertion)
            and record.payload.claim_identity is not None
            and record.payload.source_authority_evidence is not None
            and canonical_entity_id
            in {
                record.payload.claim_identity.subject_assertion_ref.logical_entity_id_at_assertion,
                (
                    record.payload.claim_identity.object_assertion_ref.logical_entity_id_at_assertion
                    if record.payload.claim_identity.object_assertion_ref is not None
                    else None
                ),
            }
        ]
        expected_type_key = asserted_type.replace("_", "").casefold()
        # Bounded candidate selection: only retained structured submissions can
        # match; the store-level filter keeps the scan bounded on the shared
        # partition while the source/digest eligibility checks below are
        # unchanged.
        records = tuple(
            self._memory_plane.list_records(
                source_kind="semantic_ingestion_retained_structured_submission"
            )
        )
        for claim in claims:
            identity = claim.claim_identity
            source_authority = claim.source_authority_evidence
            assert identity is not None and source_authority is not None
            binding_record = self._memory_plane.get_record(
                "semantic_ingestion:structured-claim-catalog:" + claim.claim_assertion_id
            )
            if binding_record is None:
                continue
            try:
                binding = StructuredClaimCatalogBinding.model_validate(binding_record.content["binding"])
            except (KeyError, TypeError, ValueError):
                continue
            if (
                binding.claim_record_digest != claim.record_digest
                or binding.fact_scope != expected_fact_scope
            ):
                continue
            retained = [
                record
                for record in records
                if record.source_kind == "semantic_ingestion_retained_structured_submission"
                and record.content.get("operation_fence_binding", {}).get("source_id")
                == source_authority.source_id
                and record.content.get("operation_fence_binding", {}).get("source_digest")
                == source_authority.source_digest
            ]
            if len(retained) != 1:
                continue
            try:
                proposal_bytes = base64.b64decode(
                    retained[0].content["proposal_bytes"], validate=True
                )
                if retained[0].content.get("proposal_bytes_digest") != sha256(proposal_bytes).hexdigest():
                    continue
                proposal = ProviderSemanticProposal.model_validate(decode_typed_value(proposal_bytes))
            except (KeyError, TypeError, ValueError):
                continue
            predicate_id = identity.assertion_key_at_recording.slot.predicate_id
            facts = [fact for fact in proposal.facts if fact.predicate_id == predicate_id]
            if len(facts) != 1:
                continue
            fact = facts[0]
            if identity.subject_assertion_ref.logical_entity_id_at_assertion == canonical_entity_id:
                local_id = fact.subject_entity_ref
            elif fact.object.kind == "entity":
                local_id = fact.object.entity_ref
            else:
                continue
            mentions = [mention for mention in proposal.mentions if mention.local_id == local_id]
            if len(mentions) != 1:
                continue
            mention = mentions[0]
            proposed_type = mention.proposed_type
            if proposed_type is None:
                continue
            type_key = proposed_type.replace("_", "").casefold()
            quote_key = " ".join(mention.mention_quote.casefold().split())
            if type_key == expected_type_key and quote_key == normalized_alias_key:
                return True
        return False

    def revoke_structured_submission_authority_grant(
        self, *, grant_kind: str, grant: object,
    ) -> None:
        """Expose the typed durable revocation owner to a verified factory issuer."""
        self._semantic_atomic_store.revoke_structured_submission_grant(
            grant_kind=grant_kind,
            grant=grant,
            writer_binding=self._provider_ingestion._current_writer_binding(),
        )

    def _validate_structured_source_spans(self, submission) -> None:
        """Require each submitted span to be one exact retained preparation span."""
        runtime = self._provider_ingestion._semantic_runtime
        if runtime is None or runtime.prepared_source_repository is None:
            raise ValueError("structured source preparation authority is unavailable")
        prepared = runtime.prepared_source_repository.load(
            source_id=submission.source_id, source_digest=submission.source_digest,
        )
        if prepared is None:
            raise ValueError("structured source preparation authority is unavailable")
        retained = {
            span.reference_digest: span
            for span in (*prepared.sentence_spans, *prepared.token_spans)
        }
        if any(retained.get(span.reference_digest) != span for span in submission.exact_source_spans):
            raise ValueError("structured source span is not an exact retained source span")

    @property
    def memory_evolution_service(self) -> MemoryEvolutionService:
        """Return the runtime evolution service used by provider operations."""
        if self._memory_evolution_service is None:
            raise RuntimeError(
                "memory evolution is unavailable in the governed-source admission source-only configuration"
            )
        return self._memory_evolution_service

    @property
    def semantic_integrity_lifecycle(self) -> PrivilegedSemanticIntegrityLifecycle:
        """Return the host-owned privileged repair/release boundary."""

        if self._semantic_integrity_lifecycle is None:
            raise RuntimeError("semantic integrity recovery is unavailable")
        return self._semantic_integrity_lifecycle

    def retrieve_evolution_decision(
        self,
        request: MemoryQueryRequest,
    ) -> ProductionRetrievalDecision:
        """Return the structured evolution decision without rendering it.

        Provider integrations that need machine-readable retrieval context can
        consume this typed decision directly.  Text rendering remains an
        adapter concern in :meth:`prefetch`.
        """

        return self.memory_evolution_service.retrieve(request)

    def read_identity_lineage(
        self,
        request: GraphAuditRequest,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
        system_time: datetime | None = None,
    ) -> IdentityLineageAuditView:
        """Return typed lineage only through the explicit graph-audit surface."""

        # Resolve and authorize before consulting the lineage reader. Every
        # denial intentionally has the same non-disclosing result.
        ingress = self._resolve_ingress(authenticated_host_ingress)
        authorizer = self._identity_lineage_audit_authorizer
        now = self._now_provider()
        scope = (
            authorizer.authorize_identity_lineage_audit(
                ingress=ingress,
                request=request,
                server_time=now,
            )
            if request.purpose == RetrievalPurpose.GRAPH_AUDIT
            and ingress is not None
            and authorizer is not None
            else None
        )
        if scope is None or self._identity_lineage_audit_reader is None:
            raise ValueError("identity_lineage_audit_denied")
        scope.require_current(now)
        final_ingress = self._resolve_ingress(authenticated_host_ingress)
        final_now = self._now_provider()
        final_scope = (
            authorizer.authorize_identity_lineage_audit(
                ingress=final_ingress,
                request=request,
                server_time=final_now,
            )
            if final_ingress is not None and authorizer is not None
            else None
        )
        if (
            final_scope is None
            or final_scope.tenant_partition_id != scope.tenant_partition_id
            or final_scope.principal_binding_digest
            != scope.principal_binding_digest
            or final_scope.authorized_scope_ids != scope.authorized_scope_ids
            or final_scope.scope_mode != scope.scope_mode
        ):
            raise ValueError("identity_lineage_audit_denied")
        final_scope.require_current(final_now)
        return self._identity_lineage_audit_reader.read_identity_lineage(
            request=request,
            scope=final_scope,
            system_time=system_time,
        )

    def apply_memory_write(
        self,
        *,
        operation: ProviderOperation,
        content: str,
        session_id: str | None,
        task_id: str | None,
        user_id: str | None,
        action: str,
        target: str,
        operation_id: str,
        language: str = "en",
        timestamp: datetime | None = None,
        source_modality: SourceModality | None = None,
        authenticated_host_ingress: AuthenticatedHostIngress | None = None,
    ) -> ProviderWriteDecision:
        event = make_event(
            event_id=operation_id,
            operation=operation,
            content=content,
            action=action,
            target=target,
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            language=language,
            timestamp=timestamp or self._now_provider(),
            source_modality=source_modality,
        )
        with CanonicalEvidenceArena(enabled=self._canonical_evidence_enabled, observability_dispatcher=self._canonical_closure_dispatcher) as canonical_evidence_arena:
            sync_result, _, evolution_result = self._provider_ingestion.ingest(
                event,
                authenticated_ingress=self._preflight_ingress(authenticated_host_ingress),
                canonical_evidence_arena=canonical_evidence_arena,
            )
        self._last_memory_evolution_result = evolution_result
        decision = ProviderWriteDecision(
            blocked_domains=sync_result.blocked_domains,
            allowed_candidate_domains=sync_result.allowed_candidate_domains,
            committed_domains=[],
            blocked_reasons=sync_result.blocked_reasons,
            candidate_ids=sync_result.candidate_ids,
            raw_append_domains=sync_result.raw_append_domains,
            blocked_commit_domains=sync_result.blocked_commit_domains,
            evolution_outcomes=list(sync_result.evolution_outcomes),
        )
        return decision

    def prefetch(
        self,
        query: str,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        user_id: str | None = None,
        top_k: int = 6,
        query_language: str = "en",
        reference_time: datetime | None = None,
        purpose: RetrievalPurpose = RetrievalPurpose.ANSWER,
        include_context: bool = False,
        include_conflicts: bool = False,
    ) -> str:
        return self.prefetch_result(
            query,
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            top_k=top_k,
            query_language=query_language,
            reference_time=reference_time,
            purpose=purpose,
            include_context=include_context,
            include_conflicts=include_conflicts,
        ).context

    def prefetch_result(
        self,
        query: str,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        user_id: str | None = None,
        top_k: int = 6,
        query_language: str = "en",
        reference_time: datetime | None = None,
        purpose: RetrievalPurpose = RetrievalPurpose.ANSWER,
        include_context: bool = False,
        include_conflicts: bool = False,
    ) -> ProviderPrefetchResult[ProductionRetrievalDecision]:
        """Return final context together with inspectable channel arbitration."""

        memory_context = self._memory_plane.prefetch_provider_context(
            query,
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            top_k=top_k,
        )
        evolution_context, evolution_decision = self._format_evolution_retrieval(
            query=query,
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            top_k=top_k,
            query_language=query_language,
            reference_time=reference_time or self._now_provider(),
            purpose=purpose,
            include_context=include_context,
            include_conflicts=include_conflicts,
        )
        canonical_trace = self._memory_plane.last_provider_prefetch_trace()
        canonical_ids = (
            [item.memory_id for item in canonical_trace.ranked_items[:top_k]] if canonical_trace is not None else []
        )
        canonical_records = [
            record for record_id in canonical_ids if (record := self._memory_plane.get_record(record_id)) is not None
        ]
        canonical_is_authoritative = any(not record.is_raw_event for record in canonical_records)
        canonical_channel = RetrievalChannelResult(
            channel="canonical",
            status=(RetrievalChannelStatus.ANSWER if canonical_ids else RetrievalChannelStatus.NO_MATCH),
            authority=(
                RetrievalChannelAuthority.AUTHORITATIVE
                if canonical_is_authoritative
                else RetrievalChannelAuthority.SUPPLEMENTAL
                if canonical_ids
                else RetrievalChannelAuthority.NONE
            ),
            context=memory_context,
            selected_record_ids=canonical_ids,
            reason=None if canonical_ids else "no_canonical_records_matched",
        )
        evolution_channel = build_evolution_channel_result(
            context=evolution_context,
            decision=evolution_decision,
        )
        selected_channel, memory_context = arbitrate_retrieval_channels(
            canonical=canonical_channel,
            evolution=evolution_channel,
        )
        has_execution_selection = (
            evolution_decision is not None
            and evolution_decision.temporal_frame.temporal_kind == QueryTemporalKind.EXECUTION
            and not evolution_decision.abstained
            and bool(evolution_decision.selected_record_ids)
        )
        selected_work_states = (
            []
            if has_execution_selection
            else self._work_state_selector.select_recall_work_states(
                session_id=session_id,
                task_id=task_id,
                user_id=user_id,
            )
        )
        work_state_summaries = summarize_work_states(
            selected_work_states,
            events_by_state_id=self._tool_dispatcher.list_events_by_work_state_id(selected_work_states),
            decision_summary_by_state_id=self._tool_dispatcher.decision_summary_by_work_state_id(selected_work_states),
        )
        bundle = RecallStateBundle(
            query=query,
            memory_context=memory_context,
            work_states=work_state_summaries,
            trace={
                "work_state_count": len(work_state_summaries),
                "work_state_ids": [state.work_state_id for state in work_state_summaries],
                "included_statuses": sorted({state.status.value for state in work_state_summaries}),
                "evolution_retrieval": (
                    evolution_decision.model_dump(mode="json") if evolution_decision is not None else None
                ),
                "retrieval_channels": {
                    "canonical": canonical_channel.model_dump(mode="json"),
                    "evolution": evolution_channel.model_dump(mode="json"),
                    "selected": selected_channel,
                },
            },
        )
        self._last_recall_bundle = bundle
        final_context = (
            memory_context
            if not work_state_summaries
            else f"{memory_context}\n\n{self._format_work_state_section(work_state_summaries[:3])}"
        )
        result = ProviderPrefetchResult[ProductionRetrievalDecision](
            context=final_context,
            selected_channel=selected_channel,
            canonical=canonical_channel,
            evolution=evolution_channel,
            evolution_decision=evolution_decision,
        )
        self._last_prefetch_result = result
        return result

    def _format_evolution_retrieval(
        self,
        *,
        query: str,
        session_id: str | None,
        task_id: str | None,
        user_id: str | None,
        top_k: int,
        query_language: str,
        reference_time: datetime,
        purpose: RetrievalPurpose,
        include_context: bool,
        include_conflicts: bool,
    ) -> tuple[str, ProductionRetrievalDecision | None]:
        """Render only the production evolution decision into provider context."""

        if self._memory_evolution_service is None:
            return "", None

        scope = MemoryScope(
            task_id=task_id,
            session_id=session_id,
            user_id=user_id,
        )
        request: MemoryQueryRequest
        if purpose == RetrievalPurpose.GRAPH_AUDIT:
            request = GraphAuditRequest(
                query=query,
                query_language=query_language,
                reference_time=reference_time,
                scope=scope,
                top_k=top_k,
                include_context=include_context,
                include_conflicts=include_conflicts,
                purpose=purpose,
            )
        else:
            request = MemoryQueryRequest(
                query=query,
                query_language=query_language,
                reference_time=reference_time,
                scope=scope,
                top_k=top_k,
                include_context=include_context,
                include_conflicts=include_conflicts,
                purpose=purpose,
            )
        decision = self.retrieve_evolution_decision(request)
        if decision.abstained or not decision.selected_record_ids:
            if decision.temporal_frame.temporal_kind == QueryTemporalKind.EXECUTION:
                return (
                    "Evolution execution (production retrieval):\n"
                    f"- No active continuation branch selected ({decision.abstention_reason or 'abstained'}).",
                    decision,
                )
            return (
                "Evolution memory (production retrieval):\n"
                f"- No lifecycle-valid memory selected ({decision.abstention_reason or 'no_match'}).",
                decision,
            )
        if decision.temporal_frame.temporal_kind == QueryTemporalKind.EXECUTION:
            return format_evolution_execution_decision(decision), decision
        states = {
            state.claim_id: state
            for state in self.memory_evolution_service.retrieve_claim_states(
                view=RetrievalView.ALL_VERSIONS,
            )
        }
        return format_evolution_claim_decision(decision, states=states, top_k=top_k), decision

    def get_tool_schemas(self) -> list[dict[str, object]]:
        return provider_tool_schemas()

    def get_tool_schemas_with_attention(self) -> list[dict[str, object]]:
        return provider_tool_schemas_with_attention()

    def handle_tool_call(self, tool_name: str, arguments: dict[str, object]) -> ProviderToolCallResult:
        return self._tool_dispatcher.handle(tool_name, arguments)

    def prefetch_with_attention(
        self,
        query: str,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
        session_id: str | None = None,
        task_id: str | None = None,
        user_id: str | None = None,
        query_language: str = "en",
        reference_time: datetime | None = None,
        defer_observability: bool = False,
    ) -> ProviderPrefetchAttentionEnvelope[ProductionRetrievalDecision]:
        legacy = self.prefetch_result(
            query,
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            query_language=query_language,
            reference_time=reference_time,
        )
        access = self._conflict_access(authenticated_host_ingress)
        page = self._attention_page(access, ConflictListRequest(page_size=3))
        envelope = ProviderPrefetchAttentionEnvelope(
            legacy_result=legacy, attention_required=page
        )
        if not defer_observability:
            self.publish_conflict_attention_observability(page)
        return envelope

    def handle_tool_call_with_attention(
        self,
        tool_name: str,
        arguments: dict[str, object],
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> ProviderToolAttentionEnvelope:
        ingress = self._resolve_ingress(authenticated_host_ingress)
        access = self._conflict_access_from_ingress(ingress)
        if tool_name == "memorii_list_conflicts":
            try:
                request = parse_conflict_list_request(arguments)
                page = self._attention_page(access, request, explicit=True)
                legacy = ProviderToolCallResult(tool_name=tool_name, ok=True, result=page.model_dump(mode="json"))
                self.publish_conflict_attention_observability(page)
            except (ConflictAttentionReadError, ConflictListRequestError) as exc:
                legacy = ProviderToolCallResult(tool_name=tool_name, ok=False, error=str(exc))
            # The complete page is the tool result. The embedded side channel remains capped at three.
            attention = ConflictAttentionPage(total_pending=0)
        elif tool_name == "memorii_resolve_conflict":
            try:
                request = parse_conflict_resolution_request(arguments)
                result = self._resolve_conflict(
                    access,
                    request,
                    authenticated_ingress=ingress,
                )
                legacy = ProviderToolCallResult(tool_name=tool_name, ok=True, result=result.model_dump(mode="json"))
            except (ConflictClarificationError, ConflictResolutionRequestError) as exc:
                legacy = ProviderToolCallResult(tool_name=tool_name, ok=False, error=str(exc))
            attention = ConflictAttentionPage(total_pending=0)
        else:
            legacy = self.handle_tool_call(tool_name, arguments)
            attention = self._attention_page(access, ConflictListRequest(page_size=3))
        envelope = ProviderToolAttentionEnvelope(
            legacy_result=legacy, attention_required=attention
        )
        if tool_name not in {
            "memorii_list_conflicts",
            "memorii_resolve_conflict",
        }:
            self.publish_conflict_attention_observability(attention)
        return envelope

    def publish_conflict_attention_observability(
        self, page: ConflictAttentionPage
    ) -> None:
        """Emit only safe dimensions after a page or render succeeds."""

        sink = self._conflict_attention_observability_sink
        if sink is None:
            return
        for item in page.items:
            sink.emit_conflict_attention_event(
                ConflictAttentionObservabilityEvent(
                    conflict_id=item.conflict_id,
                    kind=item.kind,
                    status=item.status,
                    scope_digest=item.scope_digest,
                )
            )

    def _resolve_conflict(
        self,
        access: ConflictAccessContext | None,
        request: ConflictResolutionRequest,
        *,
        authenticated_ingress: AuthenticatedIngressContext | None,
    ) -> ConflictClarificationSubmissionResult:
        if not self._conflict_attention_enabled:
            raise ConflictClarificationError("conflict_attention_unavailable")
        if access is None:
            raise ConflictClarificationError("conflict_attention_authorization_required")
        # An integrity-kind attention may exist precisely because canonical
        # conflict state is corrupt or absent, so the attention repository is
        # consulted before any canonical lookup: operator action is the only
        # resolution path for detected storage corruption.  The file target is
        # kept: a conflict absent from canonical state resolves through the
        # attention ledger's display projection instead.
        file_target = None
        if self._conflict_attention_repository is not None:
            try:
                file_target = (
                    self._conflict_attention_repository.get_resolution_target(
                        access, request.conflict_id
                    )
                )
            except ConflictClarificationError:
                file_target = None
            if (
                file_target is not None
                and file_target.kind == ConflictKind.STORAGE_INTEGRITY
            ):
                raise ConflictClarificationError("operator_action_required")
        request_digest = conflict_resolution_request_digest(request)
        try:
            retained = self._semantic_atomic_store.canonical_clarification_operation_receipt(
                operation_id=request.operation_id, request_digest=request_digest
            )
            if retained is not None:
                self._semantic_atomic_store.authorize_canonical_conflict_scopes(
                    conflict_id=retained.conflict_id,
                    authorized_scope_ids=access.authorized_scope_ids,
                )
                return ConflictClarificationSubmissionResult(
                    outcome=ClarificationSubmissionOutcome.IDEMPOTENT,
                    operation_receipt=retained,
                )
            target = self._semantic_atomic_store.canonical_conflict_attention(request.conflict_id)
            if target is not None:
                self._semantic_atomic_store.authorize_canonical_conflict_scopes(
                    conflict_id=request.conflict_id,
                    authorized_scope_ids=access.authorized_scope_ids,
                )
        except PreplanningOperationMismatchError:
            raise ConflictClarificationError("conflict_operation_mismatch") from None
        except PreplanningStoreError:
            raise ConflictClarificationError("conflict_resolution_unavailable") from None
        if target is None:
            # Without canonical conflict state the attention ledger is the
            # only resolution authority; its submission is a display
            # projection that must never become canonical work.
            if file_target is None:
                raise ConflictClarificationError("conflict_resolution_unavailable")
        else:
            if target.kind == ConflictKind.STORAGE_INTEGRITY:
                raise ConflictClarificationError("operator_action_required")
            if target.status != ConflictStatus.OPEN or target.conflict_revision != request.expected_conflict_revision:
                return ConflictClarificationSubmissionResult(
                    outcome=ClarificationSubmissionOutcome.STALE_REVISION,
                    attention=target,
                )
            candidates = {option.candidate_id for option in target.options}
            if not set(request.selected_candidate_ids) <= candidates:
                raise ConflictClarificationError("invalid_conflict_resolution")
        verifier = self._source_user_event_verifier
        if verifier is None:
            raise ConflictClarificationError("source_user_event_verification_unavailable")
        if authenticated_ingress is None:
            raise ConflictClarificationError("invalid_source_user_event")
        source_record = self._memory_plane.get_record(
            f"tx:{request.source_user_event_id}"
        )
        if source_record is None:
            identity = DeliveryIdentity.create(
                authenticated_ingress.delivery_principal_binding,
                request.source_user_event_id,
            )
            source_record = self._memory_plane.get_record(
                f"semantic_ingestion:source:{identity.delivery_key_digest}"
            )
        if source_record is None:
            raise ConflictClarificationError("invalid_source_user_event")
        resolution_target = target if target is not None else file_target
        assert resolution_target is not None
        resolution_scope_digest = resolution_target.scope_digest
        canonical_source_bytes = source_admission_source_bytes(source_record)
        try:
            source = verifier.verify_user_event(
                tenant_id=access.tenant_id,
                principal_id=access.principal_id,
                scope_digest=resolution_scope_digest,
                source_user_event_id=request.source_user_event_id,
            )
            source = AuthorizedUserEventProof.model_validate(
                source.model_dump(mode="python")
            )
        except (AttributeError, TypeError, ValueError):
            raise ConflictClarificationError("invalid_source_user_event") from None
        if not isinstance(source, AuthorizedUserEventProof) or (
            source.tenant_id != access.tenant_id
            or source.principal_id != access.principal_id
            or source.scope_digest != resolution_scope_digest
            or source.source_user_event_id != request.source_user_event_id
            or source.source_user_event_digest
            != sha256(canonical_source_bytes).hexdigest()
            or source.canonical_source_bytes != canonical_source_bytes
        ):
            raise ConflictClarificationError("invalid_source_user_event")
        predecessor_record = None
        if target is not None:
            # The user event is the ANSWER's evidence; the canonical commit's
            # supersession discipline keys on the contested assertion's
            # source.  Bind the proposal to that predecessor so the accepted
            # answer commits at record version 2 over the predecessor's
            # version-1 assertion instead of fabricating a new record from a
            # non-asserting transcript event.
            try:
                (
                    predecessor_source_id,
                    predecessor_source_digest,
                ) = self._semantic_atomic_store.canonical_conflict_predecessor(
                    request.conflict_id
                )
            except PreplanningStoreError:
                raise ConflictClarificationError("conflict_resolution_unavailable") from None
            # The binding is already a full record id: candidate sources come
            # from admitted evidence, never the bare request vocabulary.
            predecessor_record = self._memory_plane.get_record(predecessor_source_id)
            if predecessor_record is None:
                raise ConflictClarificationError("conflict_resolution_unavailable")
            proposal = build_agent_clarification_proposal(
                request,
                source_user_event_digest=predecessor_source_digest,
                agent_principal_id=access.principal_id,
                scope_digest=target.scope_digest,
                predecessor_source_user_event_id=predecessor_source_id,
                answering_user_event_digest=source.source_user_event_digest,
            )
        else:
            assert file_target is not None
            proposal = build_agent_clarification_proposal(
                request,
                source_user_event_digest=source.source_user_event_digest,
                agent_principal_id=access.principal_id,
                scope_digest=file_target.scope_digest,
            )
        verified = None
        if request.user_confirmation_receipt is not None:
            receipt_verifier = self._user_confirmation_receipt_verifier
            if receipt_verifier is None:
                raise ConflictClarificationError("user_confirmation_verification_unavailable")
            expected = UserConfirmationVerificationContext(
                principal_id=access.principal_id,
                scope_digest=resolution_scope_digest,
                conflict_id=request.conflict_id,
                conflict_revision=request.expected_conflict_revision,
                action=request.action,
                request_digest=request_digest,
                source_user_event_id=request.source_user_event_id,
                source_user_event_digest=source.source_user_event_digest,
            )
            try:
                verification_time = self._now_provider()
                verified = receipt_verifier.verify(
                    request.user_confirmation_receipt,
                    expected=expected,
                    server_time=verification_time,
                )
                verified = VerifiedUserConfirmation.model_validate(
                    verified.model_dump(mode="python")
                )
                if (
                    verified.principal_id != expected.principal_id
                    or verified.scope_digest != expected.scope_digest
                    or verified.conflict_id != expected.conflict_id
                    or verified.conflict_revision != expected.conflict_revision
                    or verified.action != expected.action
                    or verified.request_digest != expected.request_digest
                    or verified.source_user_event_id
                    != expected.source_user_event_id
                    or verified.source_user_event_digest
                    != expected.source_user_event_digest
                    or verified.issued_at > verification_time
                    or verified.expires_at <= verification_time
                ):
                    raise ValueError("confirmation receipt binding mismatch")
            except (AttributeError, TypeError, ValueError):
                raise ConflictClarificationError("invalid_user_confirmation_receipt") from None
        if target is None:
            # File-only conflicts terminate at the display projection: no
            # retained context, no canonical generation, no claim work.
            assert self._conflict_attention_repository is not None
            return self._conflict_attention_repository.submit_clarification(
                access,
                request,
                request_digest,
                proposal,
                verified,
            )
        if self._conflict_clarification_processor is None:
            raise ConflictClarificationError("conflict_resolution_processing_unavailable")
        try:
            retained_context = (
                self._semantic_atomic_store.retain_conflict_clarification_context(
                    proposal=proposal,
                    authorized_source=source,
                    source_record=predecessor_record
                    if predecessor_record is not None
                    else source_record,
                    authenticated_ingress=authenticated_ingress,
                )
            )
        except (OSError, PreplanningStoreError):
            raise ConflictClarificationError(
                "conflict_resolution_processing_unavailable"
            ) from None
        if not retained_context:
            raise ConflictClarificationError("invalid_source_user_event")
        try:
            submitted = self._semantic_atomic_store.submit_canonical_conflict_clarification(
                request=request,
                request_digest=request_digest,
                proposal=proposal,
                verified_confirmation=verified,
            )
        except PreplanningOperationMismatchError:
            raise ConflictClarificationError("conflict_operation_mismatch") from None
        except PreplanningStoreError:
            raise ConflictClarificationError("conflict_resolution_unavailable") from None
        if submitted.outcome == ClarificationSubmissionOutcome.SUBMITTED:
            self.process_pending_conflict_clarifications(max_items=1)
        return submitted

    def _conflict_access(self, host_ingress: AuthenticatedHostIngress) -> ConflictAccessContext | None:
        return self._conflict_access_from_ingress(self._resolve_ingress(host_ingress))

    @staticmethod
    def _conflict_access_from_ingress(
        ingress: AuthenticatedIngressContext | None,
    ) -> ConflictAccessContext | None:
        if ingress is None:
            return None
        binding = ingress.delivery_principal_binding
        scopes = ingress.current_authorized_scopes
        if not scopes.scopes:
            return None
        return ConflictAccessContext(
            tenant_id=binding.tenant_partition_id,
            principal_id=binding.principal_subject_id,
            principal_binding_digest=binding.binding_digest,
            authorized_scope_ids=scopes.scopes,
            scope_digest=scopes.required_scope_set_digest,
            authorization_snapshot_digest=scopes.required_scope_set_digest,
        )

    def _attention_page(
        self, access: ConflictAccessContext | None, request: ConflictListRequest, *, explicit: bool = False
    ) -> ConflictAttentionPage:
        if not self._conflict_attention_enabled:
            if explicit:
                raise ConflictAttentionReadError("conflict_attention_unavailable")
            return ConflictAttentionPage(total_pending=0)
        if access is None:
            if explicit:
                raise ConflictAttentionReadError("conflict_attention_authorization_required")
            return ConflictAttentionPage(total_pending=0)
        if self._conflict_attention_repository is None:
            raise RuntimeError("conflict attention repository configuration is unavailable")
        if request.cursor is None and request.scope_ids is not None and not set(request.scope_ids) <= set(
            access.authorized_scope_ids
        ):
            raise ConflictAttentionReadError("invalid_conflict_scope")
        repository = self._conflict_attention_repository
        if self._conflict_attention_composite:
            # The composite owner pages one frozen (semantic, integrity)
            # snapshot through v2 cursors instead of the direct child ledger.
            if not isinstance(repository, FileConflictAttentionRepository):
                raise RuntimeError(
                    "composite conflict attention requires the file ledger child"
                )
            repository = self._composite_attention_repository(repository)
        return repository.list_conflicts(access, request)

    def _composite_attention_repository(
        self, ledger: FileConflictAttentionRepository
    ) -> CompositeConflictListingRepository:
        cached = self._composite_attention_repository_instance
        if cached is not None and cached._ledger is ledger:
            return cached
        # The ledger owns cursor-key time. A provider's general-purpose clock
        # must not replace it for composite listing composition.
        built = CompositeConflictListingRepository(ledger)
        self._composite_attention_repository_instance = built
        return built

    def seed_committed_record(self, record: ProviderStoredRecord) -> None:
        self._memory_plane.seed_provider_committed_record(record)

    def candidate_records(self) -> list[ProviderStoredRecord]:
        return self._memory_plane.provider_candidate_records()

    def transcript_records(self) -> list[ProviderStoredRecord]:
        return self._memory_plane.provider_transcript_records()

    def last_prefetch_trace(self):
        return self._memory_plane.last_provider_prefetch_trace()

    def last_recall_bundle(self) -> RecallStateBundle | None:
        return self._last_recall_bundle

    def last_memory_evolution_result(self) -> MemoryEvolutionResult | None:
        return self._last_memory_evolution_result

    def list_work_states(
        self,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        user_id: str | None = None,
        kinds: list[WorkStateKind] | None = None,
        statuses: list[WorkStateStatus] | None = None,
    ) -> list[WorkStateRecord]:
        if self._work_state_service is None:
            return []
        return self._work_state_service.list_states(
            session_id=session_id,
            task_id=task_id,
            user_id=user_id,
            kinds=kinds,
            statuses=statuses,
        )

    def reconcile_memory_evolution(self, *, allow_new_ordinary_proposals: bool = True) -> list[ProviderEvolutionOutcome]:
        """Retry pending and retryable failed evolution operations."""

        self.process_capability_monitoring(max_items=16)
        self.process_pending_conflict_clarifications(max_items=16)
        if allow_new_ordinary_proposals:
            return self._provider_ingestion.reconcile()
        return self._provider_ingestion.reconcile(allow_new_ordinary_proposals=False)

    def process_pending_conflict_clarifications(self, *, max_items: int = 1) -> int:
        """Run a bounded scheduler tick over durable clarification work."""

        if max_items < 1 or max_items > 256:
            raise ValueError("max_items must be between 1 and 256")
        processor = self._conflict_clarification_processor
        if processor is None:
            return 0
        completed = 0
        while completed < max_items and processor.process_next():
            completed += 1
        return completed

    @staticmethod
    def _format_work_state_section(work_states: list[WorkStateSummary]) -> str:
        lines = ["Current work state:"]
        for state in work_states:
            lines.append(f"- [{state.kind.value}:{state.status.value}] {state.title}")
            lines.append(f"  Summary: {state.summary}")
            if state.latest_progress:
                lines.append(f"  Latest progress: {state.latest_progress}")
            if state.latest_outcome:
                lines.append(f"  Latest outcome: {state.latest_outcome}")
            if state.decision_state is not None:
                lines.extend(ProviderMemoryService._format_decision_state_section(state.decision_state))
            lines.append(f"  Confidence: {state.confidence:.2f}")
        return "\n".join(lines)

    @staticmethod
    def _format_decision_state_section(decision_summary: DecisionStateSummary) -> list[str]:
        lines = [
            "  Decision state:",
            f"  Question: {decision_summary.question}",
            f"  Status: {decision_summary.status}",
        ]
        if decision_summary.option_labels:
            lines.append("  Options:")
            lines.extend([f"  - {option_label}" for option_label in decision_summary.option_labels])
        if decision_summary.criteria_labels:
            lines.append("  Criteria:")
            lines.extend([f"  - {criteria_label}" for criteria_label in decision_summary.criteria_labels])
        if decision_summary.recommendation is not None:
            lines.extend(["  Current recommendation:", f"  {decision_summary.recommendation}"])
        if decision_summary.unresolved_questions:
            lines.append("  Unresolved questions:")
            lines.extend([f"  - {question}" for question in decision_summary.unresolved_questions])
        if decision_summary.final_decision is not None:
            lines.extend(["  Final decision:", f"  {decision_summary.final_decision}"])
        return lines
