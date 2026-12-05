"""Recoverable provider ingestion composed with default-on memory evolution."""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import ExitStack
from datetime import datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.stanza_only_execution import StanzaOnlyEnrollment

from memorii.core.memory_evolution.admission import (
    GovernedSourceAdmissionService,
    PreparedSourceAdmission,
    RetainedSourceOperationAccepted,
    SemanticIngestionSourceReplayRequest,
    SourceAdmissionAccepted,
    source_admission_index_record_id,
    source_admission_record_content_digest,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    BootstrapHandoffAccessDenied,
    BootstrapPreparedPublishedAuthorityUnavailable,
    BootstrapRetainedPendingAuthorityUnavailable,
    BootstrapWriterHandoffMarkerV3,
    BootstrapWriterHandoffRequest,
    BootstrapWriterHandoffResult,
    PreplanningOperationControl,
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    StructuredSubmissionGrantRevokedError,
)
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapAdmissionPin,
    BootstrapAuthenticatedLanguageEvidence,
    HostVerifiedBootstrapReleaseEvidence,
    VerifiedBootstrapProfile,
)
from memorii.core.memory_evolution.directory_report import classify_ownership_report, pack_ownership_report
from memorii.core.memory_evolution.directory_source import (
    OWNERSHIP_REPORT_FIELD,
    OWNERSHIP_SOURCE_FIELD,
    OwnershipAliasEvidenceV1,
    VerifiedOwnershipSource,
    ownership_assertion_spans,
    pack_ownership_source,
    read_ownership_source,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    DeliveryIdentity,
    OperationFenceBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_evolution.ingestion_time_clock import IngestionTimeClock
from memorii.core.memory_evolution.models import SourceModality, SourceObservation
from memorii.core.memory_evolution.record_projection import source_observation_from_record
from memorii.core.memory_evolution.source_admission import (
    DeliveryAuthorizationRequest,
    ProviderEventNormalizer,
    SourceAdmissionRequest,
    build_admitted_source_record,
    build_step_one_material_from_governance,
    build_structured_step_one_material_from_governance,
    step_one_source_digest,
)
from memorii.core.memory_evolution.source_governance import derive_source_governance_material
from memorii.core.memory_evolution.writer_admission import (
    CatalogBundleLocator,
    SemanticWriterAdmissionError,
    SemanticWriterAdmissionStore,
    SemanticWriterCommitBinding,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.provider.models import ProviderEvent, ProviderEvolutionOutcome, ProviderSyncResult
from memorii.core.semantic_ingestion.authorization import (
    SemanticAuthorizationAuthorityError,
    SemanticAuthorizationAuthorityRepository,
)
from memorii.core.semantic_ingestion.bootstrap_graph_host import BootstrapGraphAuthorityRequestV3
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import DirectBootstrapV3ProposalProducer
from memorii.core.semantic_ingestion.canonical_evidence_arena import (
    CANONICAL_CODEC_REVISION,
    CANONICAL_PROFILE_REVISION,
    CanonicalEvidenceArena,
    CanonicalEvidenceLease,
    CanonicalValidationScope,
)
from memorii.core.semantic_ingestion.capability import (
    AuthorizedSemanticIngestionRuntime,
)
from memorii.core.semantic_ingestion.catalog_authority import (
    CatalogAuthorityCoordinate,
    CatalogAuthorityError,
    ResolvedStructuredSubmissionAuthority,
    SelectedCatalogAuthorityRepository,
    StructuredSubmissionAuthorityRequest,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import CatalogCapturedTurnPin
from memorii.core.semantic_ingestion.contracts import (
    AuthenticatedSourceIntervalEvidence,
    AuthorizationStageSnapshot,
    AuthorizationUsePoint,
    BootstrapGraphDependentCoordinatorResultV3,
    BootstrapGraphDependentCoordinatorSucceededV3,
    BootstrapGraphDependentPreGraphNonCommitV3,
    BootstrapGraphDurableRetryProgressV3,
    BootstrapGraphFinalizedFailureV3,
    BootstrapGraphTerminalReloadV3,
    BootstrapRecoveryClaimedV3,
    BootstrapRecoveryFoundV3,
    BootstrapRecoveryKeyV3,
    BootstrapRecoveryProbeV3,
    BootstrapRecoveryReplayRecordV3,
    BootstrapSourceNormalizationResultV3,
    GovernanceCarrierArtifact,
    MessageAdmissionCarrierSet,
    PreparedSource,
    ProviderSemanticProposal,
    SegmentGovernanceCarrierSet,
    SemanticArbitrationPolicyBundle,
    SemanticAuthorizationReadSet,
    SemanticPipelinePolicyProvider,
    SemanticTerminalOutcome,
    SourceAuthority,
    SourceAuthorityEvidence,
    SourceSemanticContext,
    SourceSemanticTextProjection,
    SourceSpanReference,
    TimeInterval,
    contract_digest,
    encode_semantic_contract_result,
)
from memorii.core.semantic_ingestion.coverage_observation import (
    CoverageObservation,
    CoverageObservationRepository,
    DiscoveryProcessingState,
    ObserverBindingIdentity,
    confirm_coverage_observation_retention,
    coverage_observation_record,
    delivery_origin_lineage_digest,
    new_coverage_observation,
)
from memorii.core.semantic_ingestion.coverage_observer import CoverageObserverRunner
from memorii.core.semantic_ingestion.coverage_recurrence import CoverageEvidenceIdentity
from memorii.core.semantic_ingestion.coverage_validation import pinned_coverage_relations, selected_coverage_catalog
from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSourceV2
from memorii.core.semantic_ingestion.egress import ProviderEgressDecision
from memorii.core.semantic_ingestion.event_replay import SemanticEventReplayError
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    ModelPreparedSourceV3,
    encode_model_partial_prepared_source_v4_result,
    encode_model_prepared_source_v3_result,
)
from memorii.core.semantic_ingestion.model_source_preparation import ModelSentenceSelectionError
from memorii.core.semantic_ingestion.persistence import (
    SemanticAuthorizationReadSetError,
    SemanticIngestionLeaseSession,
    SemanticTerminalPersistenceService,
)
from memorii.core.semantic_ingestion.source_authority_retention import (
    retain_source_authority_evidence,
)
from memorii.core.semantic_ingestion.source_normalization_execution import (
    BootstrapV3ProposalProducer,
    SourceNormalizationNonCommit,
)
from memorii.core.semantic_ingestion.source_normalization_stage import (
    GraphFreeSourceNormalizationInvocation,
    validate_reloaded_bootstrap_v3_source_normalization_result,
)
from memorii.core.semantic_ingestion.source_preparation import (
    BootstrapDetectedTextPreparationProducer,
    BootstrapTextPreparationProducer,
    DetectedLanguageSelectionError,
    make_text_preparation_request,
    roundtrip_prepared_source,
)
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityView
from memorii.domain.enums import (
    CommitStatus,
    ExtractionRunStatus,
    FinalExtractionSource,
    MemoryDomain,
    MemoryRecordVisibility,
    ProviderAttemptStatus,
)

logger = logging.getLogger(__name__)


class CapturedCatalogPinReference(BaseModel):
    """Immutable catalog witness supplied only by the captured-turn runtime."""

    capture_id: str = Field(min_length=1)
    pin_memory_id: str = Field(min_length=1)
    pin_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    catalog_scope: CatalogAuthorityCoordinate
    catalog_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    selected_version_id: str = Field(min_length=1)
    selected_version_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    runtime_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)


class RetainedStructuredSubmission(BaseModel):
    """Closed Section 5 operation tuple plus parser-verified payload bytes."""

    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    authority: ResolvedStructuredSubmissionAuthority
    captured_pin: CapturedCatalogPinReference | None = None
    exact_source_spans: tuple[SourceSpanReference, ...] = Field(min_length=1)
    raw_proposal_artifact: bytes = Field(min_length=1, max_length=65536)
    raw_proposal_artifact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    protocol_version: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    proposal: ProviderSemanticProposal
    proposal_bytes: bytes = Field(min_length=1, max_length=65536)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_payload(self) -> RetainedStructuredSubmission:
        if self.raw_proposal_artifact_digest != sha256(self.raw_proposal_artifact).hexdigest():
            raise ValueError("structured raw proposal artifact digest is mismatched")
        if self.proposal_bytes != encode_typed_value(self.proposal.model_dump(mode="python")):
            raise ValueError("structured proposal bytes do not match typed proposal")
        if any(span.source_id != self.source_id for span in self.exact_source_spans):
            raise ValueError("structured source span does not join retained source")
        if tuple(span.reference_digest for span in self.exact_source_spans) != tuple(
            sorted(span.reference_digest for span in self.exact_source_spans)
        ):
            raise ValueError("structured source spans are not canonically ordered")
        if self.captured_pin is not None and (
            self.captured_pin.catalog_scope != self.authority.catalog.catalog_scope
            or self.captured_pin.catalog_digest != self.authority.catalog.catalog_digest
        ):
            raise ValueError("captured catalog pin does not bind submission authority")
        return self

    def canonical_envelope(self) -> bytes:
        return encode_typed_value({
            "source_id": self.source_id, "source_digest": self.source_digest,
            "source_grant": self.authority.source_grant.model_dump(mode="python"),
            "exact_source_spans": tuple(span.model_dump(mode="python") for span in self.exact_source_spans),
            "authority": self.authority.model_dump(mode="python"),
            "captured_pin": (
                self.captured_pin.model_dump(mode="python")
                if self.captured_pin is not None else None
            ),
            "raw_proposal_artifact_digest": self.raw_proposal_artifact_digest,
            "provider_model_prompt_provenance_digest": self.authority.provider_model_prompt_provenance_digest,
            "protocol_version": self.protocol_version, "parser_version": self.parser_version,
        })


class StructuredFactSubmissionRequest(BaseModel):
    """Untrusted typed input before the host authority resolver binds it."""

    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    authority_request: StructuredSubmissionAuthorityRequest
    captured_pin: CapturedCatalogPinReference | None = None
    exact_source_spans: tuple[SourceSpanReference, ...] = Field(min_length=1)
    raw_proposal_artifact: bytes = Field(min_length=1, max_length=65536)
    raw_proposal_artifact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    protocol_version: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    proposal: ProviderSemanticProposal
    proposal_bytes: bytes = Field(min_length=1, max_length=65536)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_payload(self) -> StructuredFactSubmissionRequest:
        if self.raw_proposal_artifact_digest != sha256(self.raw_proposal_artifact).hexdigest():
            raise ValueError("structured raw proposal artifact digest is mismatched")
        if self.proposal_bytes != encode_typed_value(self.proposal.model_dump(mode="python")):
            raise ValueError("structured proposal bytes do not match typed proposal")
        if any(span.source_id != self.source_id for span in self.exact_source_spans):
            raise ValueError("structured source span does not join retained source")
        if tuple(span.reference_digest for span in self.exact_source_spans) != tuple(
            sorted(span.reference_digest for span in self.exact_source_spans)
        ):
            raise ValueError("structured source spans are not canonically ordered")
        return self

    def bind_authority(
        self, *, authority: ResolvedStructuredSubmissionAuthority,
    ) -> RetainedStructuredSubmission:
        return RetainedStructuredSubmission(
            source_id=self.source_id,
            source_digest=self.source_digest,
            authority=authority,
            captured_pin=self.captured_pin,
            exact_source_spans=self.exact_source_spans,
            raw_proposal_artifact=self.raw_proposal_artifact,
            raw_proposal_artifact_digest=self.raw_proposal_artifact_digest,
            protocol_version=self.protocol_version,
            parser_version=self.parser_version,
            proposal=self.proposal,
            proposal_bytes=self.proposal_bytes,
        )


class StructuredFactSubmissionResponse(BaseModel):
    """Closed terminal classification for an authenticated structured operation."""

    status: Literal[
        "denied",
        "committed", "abstained", "rejected", "unavailable",
        "authorization_revoked_before_commit",
    ]
    operation_id: str | None = None
    denial_reason: Literal[
        "ingress_unavailable",
        "authority_unavailable",
        "authority_denied",
        "base_catalog_unavailable",
        "retained_source_denied",
        "source_span_denied",
        "authorization_revoked",
    ] | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_status_shape(self) -> StructuredFactSubmissionResponse:
        if self.status == "denied" and (
            self.operation_id is not None or self.denial_reason is None
        ):
            raise ValueError("structured submission denial shape is invalid")
        if self.status in {
            "committed", "abstained", "rejected", "authorization_revoked_before_commit"
        } and (
            self.operation_id is None or self.denial_reason is not None
        ):
            raise ValueError("structured submission terminal shape is invalid")
        if self.status == "unavailable" and (
            self.operation_id is not None or self.denial_reason is not None
        ):
            raise ValueError("structured submission unavailable shape is invalid")
        return self


class StructuredFactSubmissionStatusRequest(BaseModel):
    """Authenticated recovery lookup without proposal or source payload bytes."""

    operation_id: str = Field(min_length=1)
    authority_request: StructuredSubmissionAuthorityRequest

    model_config = ConfigDict(extra="forbid", frozen=True)


class StructuredFactSubmissionStatusResponse(BaseModel):
    """Closed non-disclosing terminal status for one retained operation."""

    status: Literal["unavailable", "denied", "committed", "abstained", "rejected", "authorization_revoked_before_commit"]
    operation_id: str | None = None
    denial_reason: Literal[
        "ingress_unavailable", "authority_unavailable", "authority_denied",
        "authorization_revoked",
    ] | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_status_shape(self) -> StructuredFactSubmissionStatusResponse:
        if self.status == "denied" and self.denial_reason is None:
            raise ValueError("structured status denial shape is invalid")
        if self.status != "denied" and self.denial_reason is not None:
            raise ValueError("structured status disclosure shape is invalid")
        if self.status in {
            "committed", "abstained", "rejected", "authorization_revoked_before_commit"
        } and self.operation_id is None:
            raise ValueError("structured terminal status is missing its operation identity")
        return self


class _SemanticPolicyReadOutage(OSError):
    """A mutable semantic ingestion authorization owner is retryably unavailable."""


class _ProviderAuthorizationReadSet:
    """Re-read all mutable authorization owners for one admitted source."""

    def __init__(
        self,
        *,
        runtime: AuthorizedSemanticIngestionRuntime,
        profile: VerifiedBootstrapProfile,
        policy_provider: SemanticPipelinePolicyProvider,
        source_id: str,
        source_digest: str,
        now_provider: Callable[[], datetime],
        authority_repository: SemanticAuthorizationAuthorityRepository,
        policy_bundle: SemanticArbitrationPolicyBundle | None = None,
    ) -> None:
        self._runtime = runtime
        self._profile = profile
        self._policy_provider = policy_provider
        self._source_id = source_id
        self._source_digest = source_digest
        self._now_provider = now_provider
        self._authority_repository = authority_repository
        self._policy_bundle = policy_bundle
        self._authority_scope_id = authority_repository.scope_id(source_id=source_id, source_digest=source_digest)

    def current_snapshot(
        self,
        *,
        policy_bundle: SemanticArbitrationPolicyBundle,
        use_point: AuthorizationUsePoint,
    ) -> AuthorizationStageSnapshot | None:
        server_now = self._now_provider()
        try:
            current_policy = self._policy_provider.current_policy(
                source_id=self._source_id, source_digest=self._source_digest
            )
        except OSError as exc:
            raise _SemanticPolicyReadOutage("semantic policy is unavailable") from exc
        if current_policy is None or current_policy.arbitration_bundle != policy_bundle:
            return None
        self._policy_bundle = policy_bundle
        deployment_use_point: Literal["stage_start", "post_response", "pre_seal", "pre_commit"]
        if use_point in {"pre_request", "pre_analysis", "recovery_activation"}:
            deployment_use_point = "stage_start"
        elif use_point == "post_response":
            deployment_use_point = "post_response"
        elif use_point == "pre_seal":
            deployment_use_point = "pre_seal"
        else:
            deployment_use_point = "pre_commit"
        try:
            deployment = self._runtime.verify_authorization(
                profile=self._profile,
                use_point=deployment_use_point,
                server_time=server_now,
            )
        except OSError as exc:
            raise _SemanticPolicyReadOutage("deployment authorization is unavailable") from exc
        if deployment is None:
            return None
        read_set = SemanticAuthorizationReadSet.create(
            policy_bundle=policy_bundle,
            deployment_authorization_digest=deployment.authorization_digest,
            deployment_active_epoch=deployment.active_epoch,
            deployment_decision_digest=deployment.decision_digest,
        )
        valid_until = deployment.expires_at
        try:
            precondition = self._authority_repository.observe_verified(
                authority_scope_id=self._authority_scope_id,
                read_set=read_set,
                valid_until=valid_until,
                server_now=server_now,
            )
        except SemanticAuthorizationAuthorityError:
            return None
        return AuthorizationStageSnapshot.create(
            use_point=use_point,
            server_now=server_now,
            read_set=read_set,
            deployment_expires_at=deployment.expires_at,
            authority_record_id=precondition.authority_record_id,
            authority_revision=precondition.expected_authority_revision,
            authority_coordinates_digest=precondition.expected_coordinates_digest,
            authority_record_digest=precondition.expected_record_digest,
        )

    def verify_current(self, read_set: SemanticAuthorizationReadSet, *, use_point: str) -> bool:
        if use_point != "pre_commit":
            return False
        policy_bundle = getattr(self, "_policy_bundle", None)
        snapshot = (
            self.current_snapshot(
                policy_bundle=policy_bundle,
                use_point="pre_commit",
            )
            if policy_bundle is not None
            else None
        )
        self._precommit_snapshot = snapshot
        return snapshot is not None and snapshot.read_set == read_set

    def take_precommit_snapshot(
        self,
        read_set: SemanticAuthorizationReadSet,
    ) -> AuthorizationStageSnapshot | None:
        snapshot = getattr(self, "_precommit_snapshot", None)
        self._precommit_snapshot = None
        return snapshot if snapshot is not None and snapshot.read_set == read_set else None


class ProviderIngestionCoordinator:
    def __init__(
        self,
        *,
        memory_plane: MemoryPlaneService,
        admission_service: GovernedSourceAdmissionService,
        bootstrap_profile: VerifiedBootstrapProfile | None,
        bootstrap_release_evidence: HostVerifiedBootstrapReleaseEvidence | None = None,
        bootstrap_unavailable_reason: str,
        atomic_store: SemanticIngestionAtomicStore,
        writer_admission: SemanticWriterAdmissionStore,
        clock: IngestionTimeClock,
        semantic_policy_provider: SemanticPipelinePolicyProvider | None = None,
        semantic_runtime: AuthorizedSemanticIngestionRuntime | None = None,
        canonical_evidence_arena_factory: Callable[[], CanonicalEvidenceArena] | None = None,
        catalog_selection_repository: SelectedCatalogAuthorityRepository | None = None,
        coverage_observer_runner: CoverageObserverRunner | None = None,
        coverage_observer_authorizer: Callable[
            [AuthenticatedIngressContext, ObserverBindingIdentity], bool
        ]
        | None = None,
        coverage_suppression_view: Callable[[tuple[CanonicalMemoryRecord, ...]], RevokedIdentityView] | None = None,
        coverage_catalog_locator: CatalogBundleLocator | None = None,
        bootstrap_projection_classifier: Callable[..., tuple[str, str | None, str | None]] | None = None,
        stanza_only_enrollment: StanzaOnlyEnrollment | None = None,
    ) -> None:
        self._memory_plane = memory_plane
        self._admission_service = admission_service
        self._bootstrap_profile = bootstrap_profile
        self._bootstrap_release_evidence = bootstrap_release_evidence
        self._bootstrap_unavailable_reason = bootstrap_unavailable_reason
        self._atomic_store = atomic_store
        self._writer_admission = writer_admission
        self._clock = clock
        self._semantic_policy_provider = semantic_policy_provider
        self._semantic_runtime = semantic_runtime
        self._now_provider = clock.now_utc
        self._canonical_evidence_arena_factory = canonical_evidence_arena_factory
        self._catalog_selection_repository = catalog_selection_repository
        self._coverage_observer_runner = coverage_observer_runner
        self._coverage_observer_authorizer = coverage_observer_authorizer
        self._coverage_suppression_view = coverage_suppression_view
        self._coverage_catalog_locator = coverage_catalog_locator
        self._bootstrap_projection_classifier = bootstrap_projection_classifier
        self._stanza_only_enrollment = stanza_only_enrollment
        if (coverage_observer_runner is None) != (
            coverage_observer_authorizer is None
        ):
            raise ValueError(
                "coverage observer runner and authorizer must be configured together"
            )
        self._authorization_repository = SemanticAuthorizationAuthorityRepository(
            atomic_store=atomic_store,
            writer_binding_provider=self._current_writer_binding,
            now_provider=self._now_provider,
        )
        self._semantic_terminal_persistence = SemanticTerminalPersistenceService(
            atomic_store=atomic_store,
            writer_binding_provider=self._current_writer_binding,
            authorization_repository=self._authorization_repository,
        )

    def execute_retained_structured_proposal(
        self,
        *,
        accepted: RetainedSourceOperationAccepted,
        submission: RetainedStructuredSubmission,
        authenticated_ingress: AuthenticatedIngressContext,
        canonical_evidence_arena: CanonicalEvidenceArena,
        writer_binding: SemanticWriterCommitBinding,
        captured_catalog_pin: CatalogCapturedTurnPin | None = None,
    ) -> SemanticTerminalOutcome | None:
        """Run one admitted structured proposal through the native V3 terminal.

        This is an internal bridge for a future authenticated structured port.
        It deliberately has no provider transport and accepts only the fence
        allocated from the exact immutable envelope.
        """
        terminal: SemanticTerminalOutcome | None = None
        canonical_envelope = submission.canonical_envelope()
        envelope_digest = sha256(
            b"memorii.semantic-ingestion.retained-source-envelope.v1\0" + canonical_envelope
        ).hexdigest()
        if (
            envelope_digest != accepted.canonical_envelope_digest
            or submission.source_id != accepted.source_id
            or submission.source_digest != accepted.source_digest
        ):
            return None
        try:
            if self._atomic_store.classify_captured_turn_source(
                source_id=accepted.source_id, source_digest=accepted.source_digest,
            ):
                self._atomic_store.publish_captured_retained_structured_submission(
                    accepted=accepted,
                    canonical_envelope=canonical_envelope,
                    proposal_bytes=submission.proposal_bytes,
                    raw_proposal_artifact=submission.raw_proposal_artifact,
                    writer_binding=writer_binding,
                )
            else:
                self._atomic_store.publish_retained_source_operation(
                    accepted=accepted, writer_binding=writer_binding
                )
                self._atomic_store.publish_retained_structured_submission(
                    accepted=accepted,
                    canonical_envelope=canonical_envelope,
                    proposal_bytes=submission.proposal_bytes,
                    raw_proposal_artifact=submission.raw_proposal_artifact,
                    writer_binding=writer_binding,
                )
            loaded_submission = self._atomic_store.load_retained_structured_submission(accepted=accepted)
            if loaded_submission is None:
                return None
            loaded_envelope, loaded_proposal_bytes, loaded_raw_artifact = loaded_submission
            if loaded_envelope != canonical_envelope or loaded_proposal_bytes != submission.proposal_bytes:
                return None
            proposal = ProviderSemanticProposal.model_validate(decode_typed_value(loaded_proposal_bytes))
            handoff_with_lease = self._bootstrap_prepare_and_handoff(
                prepared_admission=accepted,
                authenticated_ingress=authenticated_ingress,
                canonical_evidence_arena=canonical_evidence_arena,
            )
            if handoff_with_lease is None:
                return None
            if isinstance(handoff_with_lease, ModelAllUnresolvedTerminalV1):
                return None
            handoff, lease = handoff_with_lease
            try:
                direct_producer = self._direct_bootstrap_proposal_producer(
                    proposal=proposal, raw_proposal_artifact=loaded_raw_artifact
                )
                if direct_producer is None:
                    return None
                terminal, guard = self._run_semantic_ingestion(
                    operation_id=accepted.operation_fence_binding.operation_id,
                    observation=self._load_admitted_observation(accepted.operation_fence_binding),
                    authenticated_ingress=authenticated_ingress,
                    lease_session=None,
                    operation_fence=accepted.operation_fence_binding,
                    bootstrap_handoff=handoff,
                    canonical_evidence_arena=canonical_evidence_arena,
                    canonical_evidence_lease=lease,
                    direct_proposal_producer=direct_producer,
                    captured_catalog_pin=captured_catalog_pin,
                )
            finally:
                if lease is not None:
                    lease.release()
            if "bootstrap_graph_terminal_persisted" not in terminal.reason_codes:
                self._persist_semantic_terminal(
                    accepted.operation_fence_binding, terminal, authorization_guard=guard
                )
            return terminal
        except StructuredSubmissionGrantRevokedError:
            return None
        except PreplanningStoreError:
            logger.exception("retained_structured_submission_preplanning_failed")
            return None
        except (OSError, ValueError, SemanticAuthorizationReadSetError):
            logger.exception("retained_structured_submission_execution_failed")
            return None

    def _direct_bootstrap_proposal_producer(
        self, *, proposal: ProviderSemanticProposal, raw_proposal_artifact: bytes,
    ) -> BootstrapV3ProposalProducer | None:
        runtime = self._semantic_runtime
        if runtime is None:
            return None
        bundle = runtime.source_normalization_host_bundle
        if (
            bundle is None
            or bundle.resolve_quote is None
            or bundle.projection_quote_verifier is None
        ):
            return None
        return DirectBootstrapV3ProposalProducer(
            proposal=proposal,
            raw_proposal_artifact=raw_proposal_artifact,
            resolve_quote=bundle.resolve_quote,
            projection_quote_verifier=bundle.projection_quote_verifier,
        )

    def ingest(
        self,
        event: ProviderEvent,
        *,
        defer_assertions: bool = False,
        authenticated_ingress: AuthenticatedIngressContext | None = None,
        canonical_evidence_arena: CanonicalEvidenceArena,
        ingress_is_current: Callable[[], bool] | None = None,
    ) -> tuple[ProviderSyncResult, None, None]:
        result, source_records = self._memory_plane.prepare_provider_event(event)
        metadata_poor = event.operation.value in {"session_end", "pre_compress"}
        if metadata_poor:
            # Metadata-poor events are evidence-only, but still require the
            # same authenticated governed-admission boundary as every governed-source admission input.
            if authenticated_ingress is None:
                return (
                    result.model_copy(
                        update={
                            "transcript_ids": [],
                            "candidate_ids": [],
                            "allowed_candidate_domains": [],
                            "blocked_reasons": {**result.blocked_reasons, "semantic_ingestion": "ingress_unavailable"},
                        }
                    ),
                    None,
                    None,
                )
            raw_sources = tuple(record for record in source_records if record.is_raw_event)
            if len(raw_sources) != 1:
                raise RuntimeError("governed provider admission requires one raw source")
            identity = DeliveryIdentity.create(authenticated_ingress.delivery_principal_binding, event.event_id)
            outcome = "unavailable"
            reason = self._bootstrap_unavailable_reason
            if self._bootstrap_profile is not None:
                if self._bootstrap_profile.enabled:
                    outcome = "abstained"
                    reason = "extractor_abstained"
                else:
                    outcome = "disabled"
                    reason = "operator_disabled"
            # Recovery precedes derivation here as well: an exact redelivery
            # reuses the winner's retained snapshot bytes.  The single
            # protected-clock sample is taken once, outside the writer-retry
            # closure, so retries within one attempt never resample.
            retained_source = self._admission_service.replay_retained_source(
                SemanticIngestionSourceReplayRequest(delivery_identity=identity),
                authenticated_ingress=authenticated_ingress,
            )
            metadata_poor_source = (
                retained_source
                if retained_source is not None
                else _governed_source(
                    raw_sources[0],
                    identity,
                    retained_at=self._clock.now_utc(),
                    metadata_poor=True,
                )
            )
            if retained_source is not None:
                snapshot_bytes = retained_source.content.get("snapshot_utf8_bytes")
                if snapshot_bytes != (event.content or "").encode("utf-8"):
                    raise PreplanningStoreError("atomic admission evidence is partial or mismatched")

            def prepare() -> PreparedSourceAdmission:
                return self._admission_service.prepare_atomic(
                    source=metadata_poor_source,
                    delivery_identity=identity,
                    ingress=authenticated_ingress,
                    operation_id=event.event_id,
                    outcome_kind=outcome,
                    outcome_reason=reason,
                    normalized_input=(event.content or "").encode("utf-8"),
                    evidence_only=True,
                    selection_digest=(self._bootstrap_profile.selection_digest if self._bootstrap_profile else None),
                    verification_digest=(
                        self._bootstrap_profile.verification_digest if self._bootstrap_profile else None
                    ),
                )

            self._admit_with_writer_retry(prepare)
            return (
                result.model_copy(
                    update={
                        "transcript_ids": [f"semantic_ingestion:source:{identity.delivery_key_digest}"],
                        "candidate_ids": [],
                        "allowed_candidate_domains": [],
                        "blocked_reasons": {**result.blocked_reasons, "semantic_ingestion": "source_only"},
                    }
                ),
                None,
                None,
            )
        if authenticated_ingress is None:
            return (
                result.model_copy(
                    update={
                        "transcript_ids": [],
                        "candidate_ids": [],
                        "allowed_candidate_domains": [],
                        "blocked_reasons": {**result.blocked_reasons, "semantic_ingestion": "ingress_unavailable"},
                    }
                ),
                None,
                None,
            )
        if event.content == "":
            # An empty turn has no nonzero verbatim span to govern or prepare.
            # It remains evidence-only at the provider boundary: do not derive
            # a source identity, admit a semantic source, or invoke preparation.
            return (
                result.model_copy(
                    update={
                        "transcript_ids": [],
                        "candidate_ids": [],
                        "allowed_candidate_domains": [],
                        "blocked_reasons": {
                            **result.blocked_reasons,
                            "semantic_ingestion": "source_only",
                        },
                    }
                ),
                None,
                None,
            )
        return self._ingest_semantic_source(
            result,
            event,
            authenticated_ingress=authenticated_ingress,
            canonical_evidence_arena=canonical_evidence_arena,
            ingress_is_current=ingress_is_current,
        )

    def _ingest_semantic_source(
        self,
        result: ProviderSyncResult,
        pipeline_event: ProviderEvent | VerifiedOwnershipSource,
        *,
        authenticated_ingress: AuthenticatedIngressContext,
        canonical_evidence_arena: CanonicalEvidenceArena,
        transaction_precondition: Callable[[], None] | None = None,
        report_alias: OwnershipAliasEvidenceV1 | None = None,
        report_policy_digest: str | None = None,
        stop_after_admission: bool = False,
        ownership_egress: ProviderEgressDecision | None = None,
        governed_entity_ingestion: bool = False,
        ingress_is_current: Callable[[], bool] | None = None,
    ) -> tuple[ProviderSyncResult, None, None]:
        """Run the governed semantic-source pipeline for one delivery.

        Bootstrap V3 related-conflict recovery remains inside the graph
        coordinator's group-CAS boundary. This provider path admits one source
        and never translates generic event-batch replay failures into V3 work.
        """
        replan_arenas = ExitStack()
        try:
            # This is intentionally a single provider pass. V3 group-CAS
            # recovery never loops back into normalization or admission.
            if True:
                delivery_event = pipeline_event if isinstance(pipeline_event, ProviderEvent) else None
                ownership = pipeline_event if isinstance(pipeline_event, VerifiedOwnershipSource) else None
                try:
                    if delivery_event is not None:
                        request = ProviderEventNormalizer(authenticated_ingress).normalize(delivery_event)
                        operation_id = delivery_event.event_id
                        source_reference = operation_id
                    else:
                        if ownership is None or transaction_precondition is None:
                            raise ValueError("ownership source requires current host authorization")
                        proof = ownership.proof
                        identity = proof.delivery_identity
                        operation_id = identity.normalized_delivery_id.value
                        source_reference = proof.retained_message_reference
                        request = SourceAdmissionRequest(
                            delivery_identity=identity,
                            delivery_key_digest=identity.delivery_key_digest,
                            required_outcome_scopes=authenticated_ingress.required_outcome_scopes,
                            source_kind=(
                                "directory_tool_result" if proof.kind == "directory_tool_completion"
                                else "host_observed_source"
                            ),
                            original_text=ownership.text,
                            declared_language=authenticated_ingress.language_declaration,
                        )
                except ValueError as exc:
                    # A snapshot/delegation event without its host-authenticated
                    # envelope is retained only as provider evidence, never guessed
                    # into a semantic source.
                    return (
                        result.model_copy(
                            update={
                                "transcript_ids": [],
                                "candidate_ids": [],
                                "allowed_candidate_domains": [],
                                "blocked_reasons": {**result.blocked_reasons, "semantic_ingestion": str(exc)},
                            }
                        ),
                        None,
                        None,
                    )
                identity = request.delivery_identity
                source_id = f"semantic_ingestion:source:{identity.delivery_key_digest}"
                is_report = ownership is not None and ownership.proof.kind == "anonymous_report"
                is_chat_user_turn = delivery_event is not None and delivery_event.operation.value == "chat_user_turn"
                # Recovery precedes derivation.  Retained governance material
                # embeds the winner's retention time, so an exact redelivery
                # must reuse the winner's retained record and Step-1 material
                # bytes verbatim after the authorized index lookup; a fresh
                # protected-clock sample is permitted only when no winner
                # exists.  The caller-owned event timestamp remains immutable
                # delivery identity (DeliveryIdentity.create), never
                # authenticated server retention time.
                retained_source = self._admission_service.replay_retained_source(
                    SemanticIngestionSourceReplayRequest(delivery_identity=identity),
                    authenticated_ingress=authenticated_ingress,
                )
                include_initial_coverage = retained_source is None
                if retained_source is not None:
                    # Reuse is authorized only for an exact redelivery: the
                    # delivery identity alone does not bind the event bytes, so
                    # a substituted delivery must never silently inherit the
                    # winner's retained admission evidence.
                    if (
                        retained_source.text != request.original_text
                        or read_ownership_source(retained_source) != (ownership.proof if ownership is not None else None)
                    ):
                        raise PreplanningStoreError("atomic admission evidence is partial or mismatched")
                    recovered_observation = source_observation_from_record(retained_source)
                    governed_source = retained_source
                    bootstrap_language_evidence = recovered_observation.bootstrap_language_evidence
                    projection = recovered_observation.semantic_text_projection
                    if projection is None:
                        raise RuntimeError("retained admitted source has no sealed Step-1 material")
                else:
                    # One protected-clock sample per admission supplies,
                    # unchanged in one value: the retained record timestamp and
                    # both governance times (received_at == retained_at).
                    retained_at = self._clock.now_utc()
                    source_digest = step_one_source_digest(
                        source_id=source_id,
                        delivery_key_digest=identity.delivery_key_digest,
                        original_text=request.original_text,
                    )
                    governance_result = derive_source_governance_material(
                        ingress=authenticated_ingress,
                        event=delivery_event,
                        ownership_source=ownership,
                        ownership_egress=ownership_egress,
                        source_id=source_id,
                        source_digest=source_digest,
                        received_at=retained_at,
                        retained_at=retained_at,
                    )
                    if governance_result.kind == "nonpromoting":
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": governance_result.reason_codes[0],
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    assert governance_result.material is not None
                    # The material's contract payloads are annotated as object at the
                    # model boundary (import-cycle isolation); their constructor is the
                    # single derivation owner above, so narrow once for these bindings.
                    assert isinstance(
                        governance_result.material.segment_governance_carriers,
                        SegmentGovernanceCarrierSet,
                    )
                    assert isinstance(
                        governance_result.material.governance_carrier_artifact,
                        GovernanceCarrierArtifact,
                    )
                    assert isinstance(
                        governance_result.material.message_admission_carriers,
                        MessageAdmissionCarrierSet,
                    )
                    request = request.bind_bootstrap_language_evidence(
                        ingress=authenticated_ingress,
                        source_id=source_id,
                        source_digest=source_digest,
                        segment_governance_set_digest=(
                            governance_result.material.segment_governance_carriers.carrier_set_digest
                        ),
                        governance_carrier_artifact_digest=(
                            governance_result.material.governance_carrier_artifact.artifact_digest
                        ),
                        segment_governance_carriers_digest=(
                            governance_result.material.segment_governance_carriers.carrier_set_digest
                        ),
                        message_admission_carriers_digest=(
                            governance_result.material.message_admission_carriers.carrier_set_digest
                        ),
                    )
                    step_one_material = (
                        build_structured_step_one_material_from_governance(
                            source_id=source_id,
                            source_digest=source_digest,
                            original_text=request.original_text,
                            envelope=request.structured_source_envelope,
                            governance=governance_result.material,
                        )
                        if request.structured_source_envelope is not None
                        else build_step_one_material_from_governance(
                            source_id=source_id,
                            source_digest=source_digest,
                            original_text=request.original_text,
                            source_reference=source_reference,
                            governance=governance_result.material,
                        )
                    )
                    task_id = delivery_event.task_id if delivery_event is not None else None
                    if ownership is not None:
                        task_id = ownership.proof.subject.subject.task_id
                    governed_source = build_admitted_source_record(
                        request=request,
                        source_id=source_id,
                        retained_at=retained_at,
                        material=step_one_material,
                        session_id=delivery_event.session_id if delivery_event is not None else None,
                        task_id=task_id,
                        user_id=delivery_event.user_id if delivery_event is not None else (
                            authenticated_ingress.delivery_principal_binding.principal_subject_id
                        ),
                        agent_id=authenticated_ingress.authenticated_agent_id,
                    )
                    governed_source = retain_source_authority_evidence(
                        source=governed_source,
                        source_id=source_id,
                        source_digest=source_digest,
                        ingress=authenticated_ingress,
                    )
                    bootstrap_language_evidence = request.bootstrap_language_evidence
                    projection = step_one_material.semantic_text_projection
                    if ownership is not None:
                        envelope = governed_source.content["source_admission"]
                        if not isinstance(envelope, dict):
                            raise RuntimeError("governed source admission envelope is unavailable")
                        envelope = {**envelope, OWNERSHIP_SOURCE_FIELD: pack_ownership_source(ownership.proof)}
                        if is_report and report_alias is not None and report_policy_digest is not None:
                            if not isinstance(projection, SourceSemanticTextProjection):
                                raise PreplanningStoreError("ownership report has no governed text projection")
                            report = classify_ownership_report(
                                ownership,
                                retained=projection.retained_text_artifact,
                                alias=report_alias,
                                policy_digest=report_policy_digest,
                            )
                            if report is not None:
                                envelope[OWNERSHIP_REPORT_FIELD] = pack_ownership_report(report)
                        governed_source = governed_source.model_copy(update={
                            "content": {**governed_source.content, "source_admission": envelope},
                        })
                def build_coverage_observation(
                    source: CanonicalMemoryRecord,
                ) -> CoverageObservation | None:
                    if not is_chat_user_turn or delivery_event is None or source.source_kind != "semantic_ingestion_source":
                        return None
                    return self.prepare_retained_coverage_observation(
                        source_id=source.memory_id,
                        source_digest=source_admission_source_digest(source),
                        session_id=delivery_event.session_id,
                        observed_at=source.timestamp,
                        ingress=authenticated_ingress, identity=identity,
                    )
                coverage_observation = build_coverage_observation(governed_source) if include_initial_coverage else None
                initial_coverage_record = (
                    coverage_observation_record(coverage_observation)
                    if include_initial_coverage and coverage_observation is not None
                    else None
                )
                outcome = "unavailable"
                reason = self._bootstrap_unavailable_reason
                matched_case_id = None
                if ownership is not None and (
                    is_report or (ownership_assertion_spans(ownership) is None and not governed_entity_ingestion)
                ):
                    outcome, reason = "unsupported_input", "unsupported_grammar"
                elif self._bootstrap_profile is not None:
                    classifier = (self._bootstrap_projection_classifier
                                  or BootstrapTextPreparationProducer.classify_projection_eligibility)
                    outcome, reason, matched_case_id = classifier(
                        profile=self._bootstrap_profile,
                        ingress=authenticated_ingress,
                        projection=projection,
                    )

                def prepare(
                    *,
                    operation_id: str = operation_id,
                    normalized_input: bytes = request.original_text.encode("utf-8"),
                    source: CanonicalMemoryRecord = governed_source,
                    delivery_identity: DeliveryIdentity = identity,
                    outcome_kind: str = outcome,
                    outcome_reason: str | None = reason,
                    matched_case_id: str | None = matched_case_id,
                    bootstrap_language_evidence: BootstrapAuthenticatedLanguageEvidence
                    | None = bootstrap_language_evidence,
                    coverage_record: CanonicalMemoryRecord
                    | None = initial_coverage_record,
                ) -> PreparedSourceAdmission:
                    prepared = self._admission_service.prepare_atomic(
                        source=source,
                        delivery_identity=delivery_identity,
                        ingress=authenticated_ingress,
                        operation_id=operation_id,
                        outcome_kind=outcome_kind,
                        outcome_reason=outcome_reason,
                        normalized_input=normalized_input,
                        matched_corpus_case_id=matched_case_id,
                        selection_digest=(
                            self._bootstrap_profile.selection_digest if self._bootstrap_profile else None
                        ),
                        verification_digest=(
                            self._bootstrap_profile.verification_digest if self._bootstrap_profile else None
                        ),
                        bootstrap_language_evidence=bootstrap_language_evidence,
                    )
                    return (
                        prepared
                        if coverage_record is None
                        else prepared.model_copy(
                            update={
                                "records": (*prepared.records, coverage_record)
                            }
                        )
                    )

                try:
                    prepared_admission = self._admit_with_writer_retry(
                        prepare, transaction_precondition=transaction_precondition,
                    )
                except PreplanningStoreError as exc:
                    if (
                        not include_initial_coverage
                        or str(exc)
                        not in {
                            "atomic admission evidence is partial or mismatched",
                            "atomic admission conflict is not an exact committed retry",
                        }
                    ):
                        raise
                    # Another first-delivery caller may have won admission
                    # after both callers observed no retained source.  Its
                    # catalog-pinned coverage member is not part of the
                    # immutable source tuple for this retry.  Reload through
                    # the authenticated replay contract, then verify and reuse
                    # the winner and preserve this first caller's distinct pin.
                    recovered_source = self._admission_service.replay_retained_source(
                        SemanticIngestionSourceReplayRequest(delivery_identity=identity),
                        authenticated_ingress=authenticated_ingress,
                    )
                    if (
                        recovered_source is None
                        or recovered_source.text != request.original_text
                        or read_ownership_source(recovered_source) != (ownership.proof if ownership is not None else None)
                    ):
                        raise
                    recovered_observation = source_observation_from_record(
                        recovered_source
                    )
                    if recovered_observation.semantic_text_projection is None:
                        raise RuntimeError(
                            "retained admitted source has no sealed Step-1 material"
                        ) from exc
                    governed_source = recovered_source
                    bootstrap_language_evidence = (
                        recovered_observation.bootstrap_language_evidence
                    )
                    projection = recovered_observation.semantic_text_projection
                    prepared_admission = self._admit_with_writer_retry(
                        lambda: prepare(
                            source=recovered_source,
                            bootstrap_language_evidence=bootstrap_language_evidence,
                            coverage_record=None,
                        ),
                        transaction_precondition=transaction_precondition,
                    )
                    if coverage_observation is not None:
                        CoverageObservationRepository(self._memory_plane).create(
                            confirm_coverage_observation_retention(
                                coverage_observation, source_id=recovered_source.memory_id,
                                source_digest=source_admission_source_digest(recovered_source), retained_at=recovered_source.timestamp,
                            )
                        )
                if is_chat_user_turn and governed_source.source_kind == "semantic_ingestion_source":
                    if not include_initial_coverage and (current_observation := build_coverage_observation(governed_source)) is not None:
                        CoverageObservationRepository(self._memory_plane).create(current_observation)
                    self.run_retained_coverage(
                        source_id=governed_source.memory_id,
                        source_digest=source_admission_source_digest(governed_source),
                    )
                if self._stanza_only_enrollment is not None and not stop_after_admission and delivery_event is not None:
                    return self._run_stanza_only_source(
                        result=result, event=delivery_event, admission=prepared_admission,
                        source=governed_source, projection=projection, ingress=authenticated_ingress,
                        ingress_is_current=ingress_is_current,
                    )
                if (self._stanza_only_enrollment is None and delivery_event is not None
                        and delivery_event.operation.value in {"chat_user_turn", "chat_assistant_turn"}
                        and not stop_after_admission):
                    return (result.model_copy(update={"transcript_ids": [governed_source.memory_id],
                        "candidate_ids": [], "allowed_candidate_domains": [],
                        "blocked_reasons": {**result.blocked_reasons,
                                            "semantic_ingestion": "stanza_only_not_configured"}}), None, None)
                if (
                    outcome == "selected_pipeline_pending"
                    and not stop_after_admission
                    and (ownership is None or ownership_egress is not None or governed_entity_ingestion)
                ):
                    handoff_with_lease = self._bootstrap_prepare_and_handoff(
                        prepared_admission=prepared_admission,
                        authenticated_ingress=authenticated_ingress,
                        canonical_evidence_arena=canonical_evidence_arena,
                    )
                    if handoff_with_lease is None:
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [governed_source.memory_id],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": "source_only",
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    if isinstance(handoff_with_lease, ModelAllUnresolvedTerminalV1):
                        return (
                            result.model_copy(update={
                                "transcript_ids": [governed_source.memory_id],
                                "candidate_ids": [], "allowed_candidate_domains": [],
                                "blocked_reasons": {**result.blocked_reasons,
                                                    "semantic_ingestion": "source_preparation_unresolved"},
                            }),
                            None,
                            None,
                        )
                    handoff, canonical_evidence_lease = handoff_with_lease
                    fence = prepared_admission.operation_fence_binding
                    # Every handoff marker is the V3 marker: the atomic store mints
                    # and reloads only that type.  The V3 normalization boundary runs
                    # before any lease session so the recovery probe can linearize
                    # its ready control and claim first.
                    try:
                        terminal, authorization_guard = self._run_semantic_ingestion(
                            operation_id=fence.operation_id,
                            observation=self._load_admitted_observation(fence),
                            authenticated_ingress=authenticated_ingress,
                            lease_session=None,
                            operation_fence=fence,
                            bootstrap_handoff=handoff,
                            canonical_evidence_arena=canonical_evidence_arena,
                            canonical_evidence_lease=canonical_evidence_lease,
                        )
                    except PreplanningStoreError:
                        terminal = SemanticTerminalOutcome.create(
                            operation_id=fence.operation_id,
                            status="evidence_only",
                            reason_codes=("graph_transaction_authority_unavailable",),
                            candidates=(),
                            temporal_closures=(),
                            attempt_count=0,
                        )
                        authorization_guard = None
                    except OSError:
                        terminal = None
                        authorization_guard = None
                    finally:
                        if canonical_evidence_lease is not None:
                            canonical_evidence_lease.release()
                    if terminal is None or "source_alignment_authority_unavailable" in terminal.reason_codes:
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [governed_source.memory_id],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": "source_alignment_authority_unavailable",
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    if "graph_transaction_authority_unavailable" in terminal.reason_codes:
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [governed_source.memory_id],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": "graph_transaction_authority_unavailable",
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    if "bootstrap_graph_terminal_persisted" in terminal.reason_codes:
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [governed_source.memory_id],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": "source_only",
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    if "bootstrap_graph_retry_persisted" in terminal.reason_codes:
                        # The durable retry checkpoint is already persisted; the
                        # caller sees the same fail-closed authority reason the
                        # originating storage failure produced, and recovery reloads
                        # the retained effects without reexecution.
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [governed_source.memory_id],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": "graph_transaction_authority_unavailable",
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    try:
                        self._persist_semantic_terminal(
                            fence,
                            terminal,
                            authorization_guard=authorization_guard,
                        )
                    except (OSError, SemanticAuthorizationReadSetError):
                        return (
                            result.model_copy(
                                update={
                                    "transcript_ids": [governed_source.memory_id],
                                    "candidate_ids": [],
                                    "allowed_candidate_domains": [],
                                    "blocked_reasons": {
                                        **result.blocked_reasons,
                                        "semantic_ingestion": "retryable_outage",
                                    },
                                }
                            ),
                            None,
                            None,
                        )
                    return (
                        result.model_copy(
                            update={
                                "transcript_ids": [governed_source.memory_id],
                                "candidate_ids": [],
                                "allowed_candidate_domains": [],
                                "blocked_reasons": {
                                    **result.blocked_reasons,
                                    "semantic_ingestion": "source_only",
                                },
                            }
                        ),
                        None,
                        None,
                    )
                return (
                    result.model_copy(
                        update={
                            "transcript_ids": [governed_source.memory_id],
                            "candidate_ids": [],
                            "allowed_candidate_domains": [],
                            "blocked_reasons": {**result.blocked_reasons, "semantic_ingestion": "source_only"},
                        }
                    ),
                    None,
                    None,
                )

        finally:
            replan_arenas.close()

    def reconcile_stanza_only(self, *, authority_is_current: Callable[[], bool]) -> bool:
        """Resume identifiable unfinished source journals without losing wire permits.

        Return whether selected work remains pending. An in-flight reservation
        is closed as indeterminate; it is never dispatched a second time.
        """
        from memorii.core.memory_evolution.admission import ProtectedAdmissionIndex
        from memorii.core.semantic_ingestion.stanza_only_publication import (
            StanzaOnlyPublicationV2,
            decode_stanza_only_publication_record,
        )

        enrollment = self._stanza_only_enrollment
        if enrollment is None:
            return False
        pending = False
        for record in self._memory_plane.list_records(source_kind="semantic_ingestion_stanza_only_publication"):
            try:
                publication = decode_stanza_only_publication_record(record)
                if publication.candidate is not None or (
                    isinstance(publication, StanzaOnlyPublicationV2) and publication.terminal is not None
                ):
                    continue
                fence = publication.operation_fence
                if (publication.request.selection_digest != enrollment.selection.selection_digest
                        or not authority_is_current() or not enrollment.is_current()):
                    pending = True
                    continue
                control = self._atomic_store.get_operation(fence)
                if control.lease is not None and control.lease.expires_at > self._now_provider():
                    pending = True
                    continue
                source = self._memory_plane.get_record(fence.source_id)
                index = self._memory_plane.get_record(source_admission_index_record_id(fence.delivery_key_digest))
                if source is None or index is None:
                    pending = True
                    continue
                ingress = self.retained_authenticated_ingress_from_record(source=source, source_digest=fence.source_digest)
                if ingress is None:
                    pending = True
                    continue
                protected = ProtectedAdmissionIndex.model_validate(index.content)
                required = protected.authorize(delivery=fence.delivery_identity, ingress=ingress)
                observation = source_observation_from_record(source)
                if required is None or required != ingress.required_outcome_scopes or observation.semantic_text_projection is None:
                    pending = True
                    continue
                if protected.operation_fence_binding == fence:
                    admission: SourceAdmissionAccepted | RetainedSourceOperationAccepted = SourceAdmissionAccepted(
                        source_id=fence.source_id, source_digest=fence.source_digest, delivery_identity=fence.delivery_identity,
                        required_outcome_scopes=required, admission_index_digest=source_admission_record_content_digest(index),
                        operation_fence_binding=fence, observation=observation)
                else:
                    recovered = self._atomic_store.recover_captured_turn_ordinary_operation(
                        fence=fence, authenticated_ingress=ingress)
                    if recovered is None:
                        pending = True
                        continue
                    admission = recovered
                result, _, _ = self._run_stanza_only_source(result=ProviderSyncResult(), event=None,
                    admission=admission, source=source, projection=observation.semantic_text_projection, ingress=ingress,
                    ingress_is_current=authority_is_current)
                if result.blocked_reasons.get("semantic_ingestion") == "candidate_unavailable":
                    pending = True
            except (OSError, TypeError, ValueError, PreplanningStoreError):
                pending = True
        # A crash can occur after admitted operation publication but before
        # the initial journal. Its retained host classification identifies the
        # selected route without interpreting an unrelated legacy operation.
        for record in self._memory_plane.list_records(source_kind="semantic_ingestion_preplanning_control"):
            try:
                control = PreplanningOperationControl.model_validate(record.content["control"])
                fence = control.operation_fence
                if (control.state != "preplanning" or self._memory_plane.get_record(
                    "semantic_ingestion:stanza-only:" + fence.binding_digest) is not None):
                    continue
                source = self._memory_plane.get_record(fence.source_id)
                index = self._memory_plane.get_record(source_admission_index_record_id(fence.delivery_key_digest))
                if source is None or index is None:
                    continue
                ingress = self.retained_authenticated_ingress_from_record(source=source, source_digest=fence.source_digest)
                if ingress is None:
                    continue
                governance = ingress.semantic_egress_governance
                if (governance is None or governance.classification
                        != "local_level2_stanza_only:v1:" + enrollment.selection.selection_digest):
                    continue
                if (not authority_is_current() or not enrollment.is_current()
                        or (control.lease is not None and control.lease.expires_at > self._now_provider())):
                    pending = True
                    continue
                protected = ProtectedAdmissionIndex.model_validate(index.content)
                required = protected.authorize(delivery=fence.delivery_identity, ingress=ingress)
                observation = source_observation_from_record(source)
                if required is None or required != ingress.required_outcome_scopes or observation.semantic_text_projection is None:
                    pending = True
                    continue
                if protected.operation_fence_binding == fence:
                    admission = SourceAdmissionAccepted(source_id=fence.source_id, source_digest=fence.source_digest,
                        delivery_identity=fence.delivery_identity, required_outcome_scopes=required,
                        admission_index_digest=source_admission_record_content_digest(index),
                        operation_fence_binding=fence, observation=observation)
                else:
                    recovered = self._atomic_store.recover_captured_turn_ordinary_operation(
                        fence=fence, authenticated_ingress=ingress)
                    if recovered is None:
                        pending = True
                        continue
                    admission = recovered
                result, _, _ = self._run_stanza_only_source(result=ProviderSyncResult(), event=None,
                    admission=admission, source=source, projection=observation.semantic_text_projection, ingress=ingress,
                    ingress_is_current=authority_is_current)
                if result.blocked_reasons.get("semantic_ingestion") == "candidate_unavailable":
                    pending = True
            except (KeyError, OSError, TypeError, ValueError):
                pending = True
        return pending

    def reconcile(self, *, allow_new_ordinary_proposals: bool = True) -> list[ProviderEvolutionOutcome]:
        """Complete retained found publications from retained durable records.

        Admission is marker-keyed: a retained V3 handoff marker, its recovery
        index, the loadable prepared source, the current writer binding, and
        typed source authority sealed into the atomically admitted source.
        The original host object is never reconstructed during recovery.
        """
        outcomes: list[ProviderEvolutionOutcome] = []
        for record in self._memory_plane.list_records():
            if record.source_kind == "semantic_ingestion_model_all_unresolved_terminal":
                from memorii.core.semantic_ingestion.model_graph_authority import decode_all_unresolved_terminal

                try:
                    candidate = decode_all_unresolved_terminal(bytes.fromhex(record.content["canonical_hex"]))
                except (KeyError, TypeError, ValueError):
                    continue
                terminal = self._load_model_all_unresolved(candidate.operation_fence_binding)
                if terminal == candidate:
                    outcomes.append(ProviderEvolutionOutcome(
                        operation_id=candidate.operation_fence_binding.operation_id, status="evolution_pending",
                        attempt_count=0, failure_code="source_preparation_unresolved", retryable=False,
                    ))
                continue
            if record.source_kind != "semantic_ingestion_preplanning_control":
                continue
            try:
                control = PreplanningOperationControl.model_validate(record.content["control"])
            except (KeyError, ValueError, TypeError):
                continue
            if control.state in {"terminal", "lease_recovery_exhausted"}:
                continue
            if self._load_model_all_unresolved(control.operation_fence) is not None:
                outcomes.append(ProviderEvolutionOutcome(
                    operation_id=control.operation_fence.operation_id, status="evolution_pending",
                    attempt_count=control.attempt_count, failure_code="source_preparation_unresolved", retryable=False,
                ))
                continue
            terminal = self._semantic_terminal_persistence.recover_terminal_artifact(fence=control.operation_fence)
            if terminal is not None:
                guard = self._authorization_guard_for_terminal(terminal, control.operation_fence)
                try:
                    self._semantic_terminal_persistence.persist(
                        fence=control.operation_fence,
                        terminal=terminal,
                        authorization_verifier=guard,
                    )
                except (SemanticAuthorizationReadSetError, OSError):
                    outcomes.append(self._retryable_outcome(control))
                    continue
                outcomes.append(self._committed_outcome(control, terminal))
                continue
            handoff = self._atomic_store.load_bootstrap_writer_handoff_marker_v3(
                operation_fence_binding=control.operation_fence
            )
            runtime = self._semantic_runtime
            bundle = runtime.source_normalization_host_bundle if runtime is not None else None
            profile_digest = bundle.luna_stanza_profile_digest if bundle is not None else None
            if not allow_new_ordinary_proposals:
                if handoff is None or bundle is None:
                    continue
                found = bundle.recovery_repository.reload_found(
                    recovery_key_digest=handoff.recovery_key_digest,
                )
                if found is None and (
                    profile_digest is None or not self._atomic_store.can_resume_bootstrap_luna_dispatches(
                        recovery_key_digest=handoff.recovery_key_digest, profile_digest=profile_digest,
                    )
                ):
                    # Keep the pending operation for a later capable host.
                    continue
            current = self._writer_admission.current()
            expected_writer = control.writer_binding if handoff is None else handoff.writer_commit_binding
            if (
                expected_writer.admission_digest != current.admission_digest
                or expected_writer.expected_writer_epoch != current.writer_epoch
            ):
                outcomes.append(self._retryable_outcome(control))
                continue
            arena_factory = self._canonical_evidence_arena_factory
            if arena_factory is None:
                outcomes.append(self._retryable_outcome(control))
                continue
            try:
                observation = self._load_admitted_observation(control.operation_fence)
            except RuntimeError:
                outcomes.append(self._retryable_outcome(control))
                continue
            if not self._retained_ordinary_egress_matches_profile(
                observation=observation, profile_digest=profile_digest,
            ) and (
                handoff is None or bundle is None or bundle.recovery_repository.reload_found(
                    recovery_key_digest=handoff.recovery_key_digest,
                ) is None
            ):
                continue
            if (
                handoff is not None and bundle is not None and profile_digest is not None
                and control.lease is not None and control.lease.expires_at <= self._now_provider()
                and (
                    control.lease_recovery_count >= control.max_lease_recoveries
                    or not (
                        self._atomic_store.can_resume_bootstrap_luna_dispatches(
                            recovery_key_digest=handoff.recovery_key_digest, profile_digest=profile_digest,
                            allow_incomplete_batch=allow_new_ordinary_proposals,
                        )
                        or bundle.recovery_repository.reload_found(recovery_key_digest=handoff.recovery_key_digest)
                        is not None
                    )
                )
            ):
                continue
            try:
                with arena_factory() as canonical_evidence_arena:
                    if handoff is None:
                        ingress = self._retained_authenticated_ingress(
                            source_id=observation.source_id,
                            source_digest=observation.source_digest or "",
                        )
                        admission = (
                            None
                            if ingress is None
                            else self._admission_service.recover_pending_admission(
                                operation_fence=control.operation_fence,
                                authenticated_ingress=ingress,
                            )
                        )
                        if admission is None and ingress is not None:
                            admission = self._atomic_store.recover_captured_turn_ordinary_operation(
                                fence=control.operation_fence, authenticated_ingress=ingress,
                            )
                        handoff_with_lease = (
                            None
                            if admission is None or ingress is None
                            else self._bootstrap_prepare_and_handoff(
                                prepared_admission=admission,
                                authenticated_ingress=ingress,
                                canonical_evidence_arena=canonical_evidence_arena,
                                raise_detected_language_failure=True,
                            )
                        )
                        if handoff_with_lease is None:
                            outcomes.append(self._retryable_outcome(control))
                            continue
                        if isinstance(handoff_with_lease, ModelAllUnresolvedTerminalV1):
                            outcomes.append(ProviderEvolutionOutcome(
                                operation_id=control.operation_fence.operation_id, status="evolution_pending",
                                attempt_count=control.attempt_count, failure_code="source_preparation_unresolved",
                                retryable=False,
                            ))
                            continue
                        bootstrap_handoff, lease = handoff_with_lease
                    else:
                        lease = self._stage_recovery_prepared_source(
                            observation=observation,
                            handoff_marker=handoff,
                            canonical_evidence_arena=canonical_evidence_arena,
                        )
                        if canonical_evidence_arena.enabled and lease is None:
                            outcomes.append(self._retryable_outcome(control))
                            continue
                        bootstrap_handoff = BootstrapWriterHandoffResult.create(kind="already_started", marker=handoff)
                    try:
                        terminal, guard = self._run_semantic_ingestion(
                            operation_id=control.operation_fence.operation_id,
                            observation=observation,
                            authenticated_ingress=None,
                            lease_session=None,
                            operation_fence=control.operation_fence,
                            bootstrap_handoff=bootstrap_handoff,
                            canonical_evidence_arena=canonical_evidence_arena,
                            canonical_evidence_lease=lease,
                            allow_new_ordinary_proposals=allow_new_ordinary_proposals,
                        )
                    finally:
                        if lease is not None:
                            lease.release()
            except (DetectedLanguageSelectionError, ModelSentenceSelectionError) as exc:
                outcomes.append(ProviderEvolutionOutcome(
                    operation_id=control.operation_fence.operation_id,
                    status="evolution_pending",
                    attempt_count=control.attempt_count,
                    failure_code=(f"source_language_{exc.status}" if isinstance(exc, DetectedLanguageSelectionError)
                                  else f"source_sentence_{exc.status}"),
                    retryable=False,
                ))
                continue
            except OSError:
                outcomes.append(self._retryable_outcome(control))
                continue
            if {
                "source_alignment_authority_unavailable",
                "authenticated_source_or_deployment_authority_unavailable",
                "graph_transaction_authority_unavailable",
                "bootstrap_graph_retry_persisted",
            }.intersection(terminal.reason_codes):
                # Missing retained prerequisites stay retryable rather than
                # becoming a success-shaped terminal during startup recovery.
                outcomes.append(self._retryable_outcome(control))
                continue
            if "bootstrap_graph_terminal_persisted" in terminal.reason_codes:
                # The graph plane already committed this terminal through its
                # own disjoint grammar; the generic lease session must not
                # re-persist or decode graph generation members.
                outcomes.append(self._committed_outcome(control, terminal))
                continue
            try:
                self._semantic_terminal_persistence.persist(
                    fence=control.operation_fence,
                    terminal=terminal,
                    authorization_verifier=guard,
                )
            except (SemanticAuthorizationReadSetError, OSError):
                outcomes.append(self._retryable_outcome(control))
                continue
            outcomes.append(self._committed_outcome(control, terminal))
        return outcomes

    @staticmethod
    def _retryable_outcome(control: PreplanningOperationControl) -> ProviderEvolutionOutcome:
        return ProviderEvolutionOutcome(
            operation_id=control.operation_fence.operation_id,
            status="evolution_pending",
            attempt_count=max(control.attempt_count, 1),
            failure_code="semantic_ingestion_reconciliation_retryable",
            retryable=True,
        )

    @staticmethod
    def _committed_outcome(
        control: PreplanningOperationControl,
        terminal: SemanticTerminalOutcome,
    ) -> ProviderEvolutionOutcome:
        return ProviderEvolutionOutcome(
            operation_id=control.operation_fence.operation_id,
            status="evolution_committed",
            attempt_count=max(control.attempt_count, 1),
            extraction_status=(
                ExtractionRunStatus.SUCCEEDED if terminal.status == "accepted" else ExtractionRunStatus.ABSTAINED
            ),
            provider_attempt_status=(
                ProviderAttemptStatus.SUCCEEDED
                if terminal.status == "accepted"
                else ProviderAttemptStatus.NOT_ATTEMPTED
            ),
            final_extraction_source=(
                FinalExtractionSource.PRIMARY if terminal.status == "accepted" else FinalExtractionSource.NONE
            ),
        )

    def _authorization_guard_for_terminal(
        self,
        terminal: SemanticTerminalOutcome,
        fence,
    ) -> _ProviderAuthorizationReadSet | None:
        read_set = terminal.authorization_read_set
        if (
            read_set is None
            or terminal.arbitration_policy_bundle is None
            or self._semantic_runtime is None
            or self._bootstrap_profile is None
            or self._semantic_policy_provider is None
        ):
            return None
        return _ProviderAuthorizationReadSet(
            runtime=self._semantic_runtime,
            profile=self._bootstrap_profile,
            policy_provider=self._semantic_policy_provider,
            source_id=fence.source_id,
            source_digest=fence.source_digest,
            now_provider=self._now_provider,
            authority_repository=self._authorization_repository,
            policy_bundle=terminal.arbitration_policy_bundle,
        )

    def _current_writer_binding(self):
        return self._writer_admission.commit_binding(self._writer_admission.current())

    def _run_stanza_only_source(
        self, *, result: ProviderSyncResult, event: ProviderEvent | None,
        admission: SourceAdmissionAccepted | RetainedSourceOperationAccepted,
        source: CanonicalMemoryRecord, projection: object,
        ingress: AuthenticatedIngressContext, ingress_is_current: Callable[[], bool] | None,
    ) -> tuple[ProviderSyncResult, None, None]:
        """Dispatch the selected open-label candidate path after authenticated admission."""
        from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDetectorUnavailable
        from memorii.core.semantic_ingestion.stanza_only_execution import execute_admitted_stanza_only

        enrollment = self._stanza_only_enrollment
        governance = ingress.semantic_egress_governance
        permitted = (
            enrollment is not None and ingress_is_current is not None
            and isinstance(projection, SourceSemanticTextProjection)
            and (event is None or (event.operation.value in {"chat_user_turn", "chat_assistant_turn"}
                                  and source.text == event.content))
            and ingress.structured_source_envelope is None
            and self.retained_authenticated_ingress_from_record(source=source, source_digest=admission.source_digest)
                == ingress
            and governance is not None and governance.provider == "openai" and governance.model == enrollment.selection.model
            and len(projection.segment_governance_carriers.bindings) == 1
            and projection.segment_governance_carriers.bindings[0].egress_disposition == "allow_verbatim"
        )
        run = None
        if permitted and enrollment is not None and ingress_is_current is not None:
            languages = tuple(pack.language for pack in enrollment.selection.stanza_packs)
            try:
                decision = enrollment.detector.detect(source.text, available_languages=languages)
                language = decision.language if decision.status == "selected" else "und"
            except (SourceLanguageDetectorUnavailable, OSError):
                language = "und"
            assert language is not None
            run = execute_admitted_stanza_only(store=self._atomic_store, admission=admission,
                writer=self._current_writer_binding(), source_text=source.text, language=language,
                selection_digest=enrollment.selection.selection_digest, build_runtime=enrollment.build_runtime,
                is_current=lambda: ingress_is_current() and enrollment.is_current(),
                verify_stanza=enrollment.verify_stanza)
        reason = ("candidate_unavailable" if run is None else
                  "candidate_unverified" if run.candidate is not None else "candidate_source_only")
        return (result.model_copy(update={"transcript_ids": [source.memory_id], "candidate_ids": [],
            "allowed_candidate_domains": [], "blocked_reasons": {**result.blocked_reasons,
                "semantic_ingestion": reason}}), None, None)

    def _admit_with_writer_retry(
        self, prepare: Callable[[], PreparedSourceAdmission], *,
        transaction_precondition: Callable[[], None] | None = None,
    ):
        for attempt in range(2):
            prepared = prepare()
            try:
                kwargs = {} if transaction_precondition is None else {
                    "transaction_precondition": transaction_precondition,
                }
                return self._atomic_store.publish_admitted_source(
                    prepared=prepared,
                    writer_binding=self._current_writer_binding(),
                    **kwargs,
                )
            except SemanticWriterAdmissionError as exc:
                if attempt or "atomic admission index binding is mismatched" not in str(exc):
                    raise
        raise AssertionError("unreachable writer retry loop")

    def _load_model_all_unresolved(self, fence: OperationFenceBinding) -> ModelAllUnresolvedTerminalV1 | None:
        """Find an exact retained unresolved outcome without redispatching work."""
        try:
            with self._atomic_store.partial_snapshot_preflight():
                return self._load_model_all_unresolved_preflighted(fence)
        except (OSError, ValueError):
            return None

    def _load_model_all_unresolved_preflighted(self, fence: OperationFenceBinding) -> ModelAllUnresolvedTerminalV1 | None:
        runtime = self._semantic_runtime
        release = self._bootstrap_release_evidence
        if runtime is None or runtime.prepared_source_repository is None or release is None:
            return None
        ingress = self._retained_authenticated_ingress(source_id=fence.source_id, source_digest=fence.source_digest)
        if ingress is None:
            return None
        try:
            source = runtime.prepared_source_repository.load(
                source_id=fence.source_id, source_digest=fence.source_digest, operation_fence_binding=fence,
            )
            if not isinstance(source, ModelPartialPreparedSourceV4) or source.segments:
                return None
            release = self._atomic_store.select_bootstrap_preparation_release(operation_fence=fence, current=release)
            authorization = DeliveryAuthorizationRequest(delivery_identity=fence.delivery_identity, ingress=ingress)
            assertion = self._atomic_store.assert_current_bootstrap_release(
                authorization=authorization, release_evidence=release, assertion_phase="prepared_publication",
            )
            if assertion is None:
                return None
            terminal = self._atomic_store.load_model_all_unresolved_terminal(
                source=source, operation_fence_binding=fence, authorization=authorization,
                release_evidence=release, release_assertion=assertion, writer_binding=self._current_writer_binding(),
            )
            return terminal if isinstance(terminal, ModelAllUnresolvedTerminalV1) else None
        except (PreplanningStoreError, TypeError, ValueError):
            return None

    def _publish_bootstrap_preparation(
        self,
        *,
        prepared_admission: SourceAdmissionAccepted | RetainedSourceOperationAccepted,
        authenticated_ingress: AuthenticatedIngressContext,
        raise_detected_language_failure: bool = False,
    ) -> tuple[
        PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, int, BootstrapAdmissionPin, BootstrapAuthenticatedLanguageEvidence,
        DeliveryAuthorizationRequest, HostVerifiedBootstrapReleaseEvidence,
    ] | None:
        """Publish exact retained Step-1 evidence with the current release fence."""
        profile = self._bootstrap_profile
        release_evidence = self._bootstrap_release_evidence
        runtime = self._semantic_runtime
        if profile is None or release_evidence is None or runtime is None:
            return None
        preparation = runtime.text_preparation_service
        policy = runtime.text_preparation_policy
        if preparation is None or policy is None:
            return None
        admission = prepared_admission
        observation = self._load_admitted_observation(admission.operation_fence_binding)
        language_evidence = observation.bootstrap_language_evidence
        if language_evidence is None:
            return None
        try:
            release_evidence = self._atomic_store.select_bootstrap_preparation_release(
                operation_fence=admission.operation_fence_binding, current=release_evidence,
            )
        except PreplanningStoreError:
            return None
        authorization = DeliveryAuthorizationRequest(
            delivery_identity=admission.delivery_identity,
            ingress=authenticated_ingress,
        )
        publication_assertion = self._atomic_store.assert_current_bootstrap_release(
            authorization=authorization,
            release_evidence=release_evidence,
            assertion_phase="prepared_publication",
        )
        if publication_assertion is None:
            return None
        try:
            preparation_request = make_text_preparation_request(observation=observation, policy=policy)
            prepared = preparation.prepare(preparation_request)
        except (DetectedLanguageSelectionError, ModelSentenceSelectionError):
            if raise_detected_language_failure:
                raise
            return None
        except ValueError:
            return None
        pin = BootstrapAdmissionPin.create(
            coordinate=profile.coordinate,
            profile_digest=profile.artifacts.profile_manifest.profile_digest,
            release_evidence_digest=release_evidence.evidence_digest,
            bootstrap_language_evidence_digest=language_evidence.evidence_digest,
            source_id=admission.source_id,
            source_digest=admission.source_digest,
            operation_fence_binding_digest=admission.operation_fence_binding.binding_digest,
        )
        try:
            published, prepared_generation = self._atomic_store.publish_bootstrap_prepared_source_if_absent(
                prepared_source=prepared,
                authority_pin=pin,
                release_evidence=release_evidence,
                language_evidence=language_evidence,
                segment_proofs=(prepared.detected_proofs if isinstance(prepared, (PreparedSourceV2, ModelPreparedSourceV3, ModelPartialPreparedSourceV4))
                                else prepared.segment_proofs),
                operation_fence_binding=admission.operation_fence_binding,
                authorization=authorization,
                release_assertion=publication_assertion,
            )
        except (PreplanningStoreError, ValueError):
            return None
        if isinstance(published, BootstrapRetainedPendingAuthorityUnavailable | BootstrapPreparedPublishedAuthorityUnavailable):
            return None
        try:
            published_prepared = roundtrip_prepared_source(published)
        except (AttributeError, TypeError, ValueError):
            return None
        if not isinstance(published_prepared, (PreparedSource, ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
            return None
        return published_prepared, prepared_generation, pin, language_evidence, authorization, release_evidence

    def prepare_source_for_replay(
        self, *, source_id: str, source_digest: str, authenticated_ingress: AuthenticatedIngressContext,
    ) -> PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4 | None:
        """Recover exact retained Step-1 authority without starting ordinary extraction."""
        source = self._memory_plane.get_record(source_id)
        if source is None:
            return None
        sealed = self.retained_authenticated_ingress_from_record(source=source, source_digest=source_digest)
        if (
            sealed is None
            or sealed.delivery_principal_binding != authenticated_ingress.delivery_principal_binding
            or sealed.authenticated_agent_id != authenticated_ingress.authenticated_agent_id
            or sealed.required_outcome_scopes != authenticated_ingress.required_outcome_scopes
        ):
            return None
        delivery_key = source.content.get("source_admission", {}).get("delivery_key_digest")
        if not isinstance(delivery_key, str):
            return None
        index = self._memory_plane.get_record(source_admission_index_record_id(delivery_key))
        if index is None:
            return None
        fence = OperationFenceBinding.model_validate(index.content.get("operation_fence_binding"))
        if (fence.source_id, fence.source_digest) != (source_id, source_digest):
            return None
        admission = GovernedSourceAdmissionService(self._memory_plane).recover_pending_admission(
            operation_fence=fence, authenticated_ingress=authenticated_ingress,
        )
        if admission is None:
            return None
        publication = self._publish_bootstrap_preparation(
            prepared_admission=admission, authenticated_ingress=authenticated_ingress,
        )
        return None if publication is None else publication[0]

    def _bootstrap_prepare_and_handoff(
        self,
        *,
        prepared_admission: SourceAdmissionAccepted | RetainedSourceOperationAccepted,
        authenticated_ingress: AuthenticatedIngressContext,
        canonical_evidence_arena: CanonicalEvidenceArena,
        raise_detected_language_failure: bool = False,
    ) -> tuple[BootstrapWriterHandoffResult, CanonicalEvidenceLease | None] | ModelAllUnresolvedTerminalV1 | None:
        """Bridge admitted Step-1 authority to the only writer-start boundary.

        The caller owns the sealed lease for the semantic ingestion pass.
        """
        admission = prepared_admission
        publication = self._publish_bootstrap_preparation(
            prepared_admission=admission, authenticated_ingress=authenticated_ingress,
            raise_detected_language_failure=raise_detected_language_failure,
        )
        if publication is None:
            return None
        published_prepared, prepared_generation, pin, language_evidence, authorization, release_evidence = publication
        if isinstance(published_prepared, ModelPartialPreparedSourceV4) and not published_prepared.segments:
            assertion = self._atomic_store.assert_current_bootstrap_release(
                authorization=authorization, release_evidence=release_evidence, assertion_phase="prepared_publication",
            )
            if assertion is None:
                return None
            try:
                terminal = self._atomic_store.publish_model_all_unresolved_terminal(
                    source=published_prepared, operation_fence_binding=admission.operation_fence_binding,
                    authorization=authorization, release_evidence=release_evidence, release_assertion=assertion,
                    writer_binding=self._current_writer_binding(),
                )
                return terminal if isinstance(terminal, ModelAllUnresolvedTerminalV1) else None
            except (PreplanningStoreError, ValueError):
                return None
        retry_assertion = self._atomic_store.assert_current_bootstrap_release(
            authorization=authorization,
            release_evidence=release_evidence,
            assertion_phase="pre_handoff_retry",
        )
        if retry_assertion is None:
            return None
        current = self._writer_admission.current()
        from memorii.core.semantic_ingestion.detected_source_contracts import (
            PreparedSourceV2,
            encode_prepared_source_v2_result,
        )

        staging = canonical_evidence_arena if canonical_evidence_arena.enabled else None
        if isinstance(published_prepared, ModelPartialPreparedSourceV4):
            staged = encode_model_partial_prepared_source_v4_result(published_prepared, canonical_staging=staging)
        elif isinstance(published_prepared, ModelPreparedSourceV3):
            staged = encode_model_prepared_source_v3_result(published_prepared, canonical_staging=staging)
        elif isinstance(published_prepared, PreparedSourceV2):
            staged = encode_prepared_source_v2_result(published_prepared, canonical_staging=staging)
        else:
            staged = encode_semantic_contract_result(published_prepared, canonical_staging=staging)
        lease = None
        if canonical_evidence_arena.enabled:
            binding = canonical_evidence_arena.bind_and_seal(
                CanonicalValidationScope(
                    tenant=authenticated_ingress.delivery_principal_binding.tenant_partition_id,
                    operation=admission.operation_fence_binding.operation_id,
                    generation=prepared_generation,
                    fence=admission.operation_fence_binding.operation_fence_id,
                    writer=f"{current.admission_digest}:{current.writer_epoch}",
                )
            )
            lease = canonical_evidence_arena.lookup_sealed(
                binding=binding,
                scope=canonical_evidence_arena.scope,
                canonical_contract_bytes=staged.canonical_contract_bytes,
                concrete_contract_type=type(published_prepared),
                profile_revision=CANONICAL_PROFILE_REVISION,
                codec_revision=CANONICAL_CODEC_REVISION,
                domain=staged.domain,
            )
            if lease is None:
                return None
        try:
            handoff = self._atomic_store.bootstrap_writer_handoff(
                BootstrapWriterHandoffRequest.create(
                    source_id=admission.source_id,
                    source_digest=admission.source_digest,
                    prepared_generation=prepared_generation,
                    prepared_source_digest=sha256(staged.canonical_contract_bytes).hexdigest(),
                    authority_pin=pin,
                    release_evidence=release_evidence,
                    bootstrap_language_evidence=language_evidence,
                    delivery_identity=admission.delivery_identity,
                    operation_fence_binding=admission.operation_fence_binding,
                    current_delivery_authorization=authorization,
                    current_release_assertion=retry_assertion,
                    expected_writer_admission_digest=current.admission_digest,
                    expected_writer_epoch=current.writer_epoch,
                ),
                canonical_evidence_lease=lease,
            )
        except BaseException:
            if lease is not None:
                lease.release()
            raise
        if isinstance(handoff, BootstrapHandoffAccessDenied) or handoff.kind not in {
            "started",
            "already_started",
        }:
            if lease is not None:
                lease.release()
            return None
        marker = handoff.marker
        if marker is None or marker.operation_fence_binding != admission.operation_fence_binding:
            if lease is not None:
                lease.release()
            return None
        current = self._writer_admission.current()
        if (
            marker.writer_commit_binding.admission_digest != current.admission_digest
            or marker.writer_commit_binding.expected_writer_epoch != current.writer_epoch
        ):
            if lease is not None:
                lease.release()
            return None
        return handoff, lease

    def _stage_recovery_prepared_source(
        self,
        *,
        observation: SourceObservation,
        handoff_marker,
        canonical_evidence_arena: CanonicalEvidenceArena,
    ) -> CanonicalEvidenceLease | None:
        """Stage one revalidated retained PreparedSource for one recovery owner."""
        runtime = self._semantic_runtime
        if runtime is None or runtime.prepared_source_repository is None:
            return None
        try:
            prepared = runtime.prepared_source_repository.load(
                source_id=observation.source_id,
                source_digest=observation.source_digest or "",
                operation_fence_binding=handoff_marker.operation_fence_binding,
            )
            if prepared is None:
                return None
            prepared = roundtrip_prepared_source(prepared)
        except (AttributeError, TypeError, ValueError):
            return None
        if not isinstance(prepared, (PreparedSource, ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
            return None
        if (
            prepared.source_id != handoff_marker.source_id
            or prepared.source_digest != handoff_marker.source_digest
            or handoff_marker.operation_fence_binding.source_id != observation.source_id
            or handoff_marker.operation_fence_binding.source_digest != observation.source_digest
        ):
            return None
        current = self._writer_admission.current()
        if (
            handoff_marker.writer_commit_binding.admission_digest != current.admission_digest
            or handoff_marker.writer_commit_binding.expected_writer_epoch != current.writer_epoch
        ):
            return None
        from memorii.core.semantic_ingestion.detected_source_contracts import (
            PreparedSourceV2,
            encode_prepared_source_v2_result,
        )

        staging = canonical_evidence_arena if canonical_evidence_arena.enabled else None
        if isinstance(prepared, ModelPartialPreparedSourceV4):
            staged = encode_model_partial_prepared_source_v4_result(prepared, canonical_staging=staging)
        elif isinstance(prepared, ModelPreparedSourceV3):
            staged = encode_model_prepared_source_v3_result(prepared, canonical_staging=staging)
        elif isinstance(prepared, PreparedSourceV2):
            staged = encode_prepared_source_v2_result(prepared, canonical_staging=staging)
        else:
            staged = encode_semantic_contract_result(prepared, canonical_staging=staging)
        if not canonical_evidence_arena.enabled:
            return None
        binding = canonical_evidence_arena.bind_and_seal(
            CanonicalValidationScope(
                tenant=(prepared.governance_carrier_artifact.required_outcome_scopes.tenant_partition_id),
                operation=handoff_marker.operation_fence_binding.operation_id,
                generation=handoff_marker.prepared_generation,
                fence=handoff_marker.operation_fence_binding.operation_fence_id,
                writer=f"{current.admission_digest}:{current.writer_epoch}",
            )
        )
        return canonical_evidence_arena.lookup_sealed(
            binding=binding,
            scope=canonical_evidence_arena.scope,
            canonical_contract_bytes=staged.canonical_contract_bytes,
            concrete_contract_type=type(prepared),
            profile_revision=CANONICAL_PROFILE_REVISION,
            codec_revision=CANONICAL_CODEC_REVISION,
            domain=staged.domain,
        )

    def _run_semantic_ingestion(
        self,
        *,
        operation_id: str,
        observation: SourceObservation,
        authenticated_ingress: AuthenticatedIngressContext | None,
        lease_session: SemanticIngestionLeaseSession | None,
        operation_fence: OperationFenceBinding,
        bootstrap_handoff: BootstrapWriterHandoffResult | None = None,
        canonical_evidence_arena: CanonicalEvidenceArena | None,
        canonical_evidence_lease: CanonicalEvidenceLease | None = None,
        direct_proposal_producer: BootstrapV3ProposalProducer | None = None,
        captured_catalog_pin: CatalogCapturedTurnPin | None = None,
        allow_new_ordinary_proposals: bool = True,
    ) -> tuple[SemanticTerminalOutcome, _ProviderAuthorizationReadSet | None]:
        """Invoke semantic ingestion only with a current server-owned policy snapshot.

        Missing control-plane policy is terminal evidence, never permission to
        serialize a source to a remote transport.  ``authenticated_ingress`` is
        supplied by the live delivery path; the retained-state reconcile door
        passes ``None`` and reloads only the typed source authority sealed into
        the atomically admitted source record.
        """
        if self._semantic_policy_provider is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("semantic_policy_unapproved",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        try:
            policy = self._semantic_policy_provider.current_policy(
                source_id=observation.source_id, source_digest=observation.source_digest or ""
            )
        except OSError as exc:
            raise _SemanticPolicyReadOutage("semantic policy is unavailable") from exc
        if policy is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("semantic_policy_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        if self._semantic_runtime is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("semantic_runtime_unauthorized",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        prepared_repository = self._semantic_runtime.prepared_source_repository
        # The prepared source is published exactly once, by the bootstrap
        # handoff (or by the earlier delivery that retained the marker this
        # recovery re-enters through).  Re-preparing here duplicated the
        # Step-2 lifecycle work; the validated repository load below is the
        # single authority for the prepared source on this path.
        if prepared_repository is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("prepared_source_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        authority = None
        interval = None
        if authenticated_ingress is not None:
            source_evidence = self._authenticated_source_evidence(
                source_id=observation.source_id,
                source_digest=observation.source_digest or "",
                authenticated_ingress=authenticated_ingress,
            )
            if source_evidence is None or self._semantic_runtime is None or self._bootstrap_profile is None:
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("authenticated_source_or_deployment_authority_unavailable",),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
            authority, interval = source_evidence
        else:
            source_evidence = self._retained_source_evidence(
                source_id=observation.source_id,
                source_digest=observation.source_digest or "",
            )
            if source_evidence is None or self._semantic_runtime is None or self._bootstrap_profile is None:
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("authenticated_source_or_deployment_authority_unavailable",),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
            authority, interval = source_evidence
        authorization_guard = _ProviderAuthorizationReadSet(
            runtime=self._semantic_runtime,
            profile=self._bootstrap_profile,
            policy_provider=self._semantic_policy_provider,
            source_id=observation.source_id,
            source_digest=observation.source_digest or "",
            now_provider=self._now_provider,
            authority_repository=self._authorization_repository,
        )
        host_bundle = self._semantic_runtime.source_normalization_host_bundle
        if bootstrap_handoff is None or host_bundle is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        try:
            prepared_source = prepared_repository.load(
                source_id=observation.source_id,
                source_digest=observation.source_digest or "",
                operation_fence_binding=(
                    operation_fence if direct_proposal_producer is not None else None
                ),
            )
        except ValueError:
            prepared_source = None
        expected_text = observation.text
        if isinstance(prepared_source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
            projection = observation.semantic_text_projection
            if not isinstance(projection, SourceSemanticTextProjection) or prepared_source.semantic_text_projection != projection:
                prepared_source = None
            else:
                expected_text = projection.projection_text
        if (
            prepared_source is None
            or (prepared_source.status != "complete" and not (
                isinstance(prepared_source, ModelPartialPreparedSourceV4) and prepared_source.segments
            ))
            or prepared_source.source_id != observation.source_id
            or prepared_source.source_digest != observation.source_digest
            or prepared_source.semantic_text != expected_text
        ):
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        invocation = (
            GraphFreeSourceNormalizationInvocation(
                operation_id=operation_id,
                source=prepared_source,
                source_authority_evidence=authority,
                source_interval_evidence=interval,
                policy_bundle=policy.arbitration_bundle,
                authorization_read_set_provider=authorization_guard,
                operation_fence_binding=operation_fence,
                catalog_runtime_coordinate=(
                    captured_catalog_pin.runtime_coordinate()
                    if captured_catalog_pin is not None else None
                ),
            )
            if authority is not None
            else None
        )
        # Recovery precedes transient authority construction.  A found record
        # is a retained publication, not permission to rebuild analyzer state.
        marker = bootstrap_handoff.marker
        try:
            if marker is None or not hasattr(marker, "recovery_key_digest"):
                raise ValueError("V3 bootstrap handoff marker is required")
            assert isinstance(marker, BootstrapWriterHandoffMarkerV3)
            key_body = {
                "source_id": prepared_source.source_id,
                "source_digest": prepared_source.source_digest,
                "preparation_fingerprint": prepared_source.preparation_fingerprint,
                "operation_id": operation_id,
                "operation_fence_digest": operation_fence.binding_digest,
                "bootstrap_profile_manifest_digest": marker.release_evidence_digest,
                "handoff_request_digest": marker.handoff_request_digest,
            }
            recovery_key = BootstrapRecoveryKeyV3(
                **key_body,
                recovery_key_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-recovery-key.v3", key_body),
            )
            if recovery_key.recovery_key_digest != marker.recovery_key_digest:
                raise ValueError("bootstrap recovery key is substituted")
            probe_body = {
                "recovery_key": recovery_key,
                "handoff_marker_digest": marker.marker_digest,
                "expected_predecessor_operation_generation": marker.expected_predecessor_operation_generation,
                "expected_predecessor_artifact_generation": marker.expected_predecessor_artifact_generation,
                "expected_predecessor_control_digest": marker.expected_predecessor_control_digest,
            }
            probe = BootstrapRecoveryProbeV3(
                **probe_body,
                probe_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-recovery-probe.v3", probe_body),
            )
            recovery = host_bundle.recovery_repository.probe(
                probe=probe,
                server_time=host_bundle.trusted_time.server_time(),
                monotonic_tick=host_bundle.trusted_time.monotonic_tick(),
            )
        except (AttributeError, TypeError, ValueError):
            recovery = None
        if isinstance(recovery, BootstrapRecoveryFoundV3):
            # A found recovery implies the probe block above completed, so the
            # handoff marker already passed its V3 discriminator guard.
            assert isinstance(marker, BootstrapWriterHandoffMarkerV3)
            normalized = host_bundle.recovery_repository.reload_found(recovery_key_digest=recovery.recovery_key_digest)
            if normalized is None:
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("source_alignment_authority_unavailable",),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
            graph_bundle = self._semantic_runtime.bootstrap_graph_host_bundle
            if type(normalized) is BootstrapSourceNormalizationResultV3 and graph_bundle is None:
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("graph_transaction_authority_unavailable",),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
            if graph_bundle is not None:
                replay = None
                try:
                    replay = self._atomic_store.reload_bootstrap_recovery_replay_v3(
                        recovery_key_digest=recovery.recovery_key_digest,
                        canonical_evidence_lease=canonical_evidence_lease,
                        handoff_marker=marker,
                        tenant_partition_id=(
                            prepared_source.governance_carrier_artifact.required_outcome_scopes.tenant_partition_id
                        ),
                    )
                    graph_reload = (
                        graph_bundle.reload_terminal(
                            normalization_replay=replay,
                            required_outcome_scopes=(
                                prepared_source.governance_carrier_artifact.required_outcome_scopes
                            ),
                            operation_fence_binding=operation_fence,
                        )
                        if replay is not None
                        else None
                    )
                except SemanticEventReplayError:
                    raise
                except (AttributeError, TypeError, ValueError, PreplanningStoreError):
                    graph_reload = None
                if graph_reload is not None:
                    assert isinstance(graph_reload, BootstrapGraphTerminalReloadV3)
                    canonical = graph_reload.canonical_source_result.canonical_source_result
                    return SemanticTerminalOutcome.create(
                        operation_id=operation_id,
                        status="evidence_only",
                        reason_codes=(
                            "bootstrap_graph_terminal_persisted",
                            canonical.final_status,
                        ),
                        candidates=(),
                        temporal_closures=(),
                        attempt_count=0,
                    ), authorization_guard
                try:
                    graph_retry = (
                        graph_bundle.reload_retry(
                            normalization_replay=replay,
                            required_outcome_scopes=(
                                prepared_source.governance_carrier_artifact.required_outcome_scopes
                            ),
                            operation_fence_binding=operation_fence,
                        )
                        if replay is not None
                        else None
                    )
                except SemanticEventReplayError:
                    raise
                except (AttributeError, TypeError, ValueError, PreplanningStoreError):
                    return SemanticTerminalOutcome.create(
                        operation_id=operation_id,
                        status="evidence_only",
                        reason_codes=("graph_transaction_authority_unavailable",),
                        candidates=(),
                        temporal_closures=(),
                        attempt_count=0,
                    ), None
                if graph_retry is not None:
                    return self._bootstrap_graph_durable_retry_terminal(
                        operation_id=operation_id,
                        retry=graph_retry,
                    ), None
                # A V3 recovery claim already owns this operation.  Do not
                # replace it with the legacy semantic-pipeline lease.
                if lease_session is not None and lease_session.closed:
                    return SemanticTerminalOutcome.create(
                        operation_id=operation_id,
                        status="evidence_only",
                        reason_codes=("graph_transaction_authority_unavailable",),
                        candidates=(),
                        temporal_closures=(),
                        attempt_count=0,
                    ), None
                verified_replay = replay
                if verified_replay is None:
                    return SemanticTerminalOutcome.create(
                        operation_id=operation_id, status="evidence_only",
                        reason_codes=("graph_transaction_authority_unavailable",),
                        candidates=(), temporal_closures=(), attempt_count=0,
                    ), None
                try:
                    control = self._atomic_store.get_operation(operation_fence)
                    graph_result = self._execute_bootstrap_graph_with_expired_lease_retry(
                        operation_fence=operation_fence,
                        initial_control=control,
                        replay=verified_replay,
                        resume_expired_lease=(
                            self._atomic_store._permits_registered_native_lease_recovery(operation_fence)
                            or self._atomic_store.permits_luna_graph_lease_recovery(
                                recovery_key_digest=recovery.recovery_key_digest, operation_fence=operation_fence,
                            )
                        ),
                        execute=lambda current: graph_bundle.execute(
                            request=BootstrapGraphAuthorityRequestV3(
                                normalization_replay=verified_replay,
                                prepared_source=prepared_source,
                                required_outcome_scopes=(
                                    prepared_source.governance_carrier_artifact.required_outcome_scopes
                                ),
                                operation_fence_binding=operation_fence,
                                operation_lease_binding=self._atomic_store.lease_binding(current),
                                writer_commit_binding=current.writer_binding,
                            )
                        ),
                    )
                except SemanticEventReplayError:
                    raise
                except (AttributeError, TypeError, ValueError, PreplanningStoreError):
                    graph_result = None
                if isinstance(
                    graph_result,
                    (BootstrapGraphDependentCoordinatorSucceededV3, BootstrapGraphFinalizedFailureV3),
                ):
                    canonical = graph_result.terminal_reload.canonical_source_result.canonical_source_result
                    return SemanticTerminalOutcome.create(
                        operation_id=operation_id,
                        status="evidence_only",
                        reason_codes=(
                            "bootstrap_graph_terminal_persisted",
                            canonical.final_status,
                        ),
                        candidates=(),
                        temporal_closures=(),
                        attempt_count=0,
                    ), authorization_guard
                if isinstance(graph_result, BootstrapGraphDurableRetryProgressV3):
                    return self._bootstrap_graph_durable_retry_terminal(
                        operation_id=operation_id,
                        retry=graph_result,
                    ), None
                if isinstance(graph_result, BootstrapGraphDependentPreGraphNonCommitV3):
                    if graph_result.reason == "authority_unavailable":
                        return SemanticTerminalOutcome.create(
                            operation_id=operation_id,
                            status="evidence_only",
                            reason_codes=("graph_transaction_authority_unavailable",),
                            candidates=(),
                            temporal_closures=(),
                            attempt_count=0,
                        ), None
                    return SemanticTerminalOutcome.create(
                        operation_id=operation_id,
                        status="evidence_only",
                        reason_codes=("source_only",),
                        candidates=(),
                        temporal_closures=(),
                        attempt_count=0,
                    ), None
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("graph_transaction_authority_unavailable",),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
            # The recovery repository reloads only native V3 closures, and a
            # V3 closure without a graph host was rejected above.  A foreign
            # result type is rejected as foreign rather than pipelined.
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        resume_without_dispatch = (
            not allow_new_ordinary_proposals and host_bundle.luna_stanza_profile_digest is not None
            and direct_proposal_producer is None
        )
        if (
            invocation is None or not isinstance(recovery, BootstrapRecoveryClaimedV3)
            or (not allow_new_ordinary_proposals and not resume_without_dispatch)
        ):
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        assert isinstance(marker, BootstrapWriterHandoffMarkerV3)
        source_normalization_authority = host_bundle.authority_provider.build(
            invocation=invocation,
            handoff=bootstrap_handoff,
            recovery_claim=recovery.claim,
        )
        if source_normalization_authority is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        normalization_kwargs = {
            "invocation": invocation,
            "handoff": bootstrap_handoff,
            "recovery_claim": recovery.claim,
            "authority": source_normalization_authority,
        }
        if direct_proposal_producer is not None:
            normalization_kwargs["direct_proposal_producer"] = direct_proposal_producer
        if resume_without_dispatch:
            normalization_kwargs["resume_without_dispatch"] = True
        normalized = host_bundle.execution_owner.normalize_after_recovery_claim(**normalization_kwargs)
        if isinstance(normalized, SourceNormalizationNonCommit):
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        if type(normalized) is BootstrapSourceNormalizationResultV3:
            normalized = validate_reloaded_bootstrap_v3_source_normalization_result(
                result=normalized, source=prepared_source
            )
        else:
            # The legacy source-normalization result type is foreign to the
            # retained runtime and is rejected rather than pipelined.
            normalized = None
        if normalized is None:
            return SemanticTerminalOutcome.create(
                operation_id=operation_id,
                status="evidence_only",
                reason_codes=("source_alignment_authority_unavailable",),
                candidates=(),
                temporal_closures=(),
                attempt_count=0,
            ), None
        graph_bundle = self._semantic_runtime.bootstrap_graph_host_bundle
        if type(normalized) is BootstrapSourceNormalizationResultV3:
            if graph_bundle is None:
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("graph_transaction_authority_unavailable",),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
            # The recovery claim is the sole live lease for this V3
            # normalization-to-graph transaction.
            replay = None
            try:
                replay = self._atomic_store.reload_bootstrap_recovery_replay_v3(
                    recovery_key_digest=recovery_key.recovery_key_digest,
                    canonical_evidence_lease=canonical_evidence_lease,
                    handoff_marker=marker,
                    tenant_partition_id=(
                        prepared_source.governance_carrier_artifact.required_outcome_scopes.tenant_partition_id
                    ),
                )
                if replay is None:
                    raise PreplanningStoreError("bootstrap recovery replay is unavailable")
                control = self._atomic_store.get_operation(operation_fence)
                graph_result = self._execute_bootstrap_graph_with_expired_lease_retry(
                    operation_fence=operation_fence,
                    initial_control=control,
                    replay=replay,
                    execute=lambda current: graph_bundle.execute(
                        request=BootstrapGraphAuthorityRequestV3(
                            normalization_replay=replay,
                            prepared_source=prepared_source,
                            required_outcome_scopes=(
                                prepared_source.governance_carrier_artifact.required_outcome_scopes
                            ),
                            operation_fence_binding=operation_fence,
                            operation_lease_binding=self._atomic_store.lease_binding(current),
                            writer_commit_binding=current.writer_binding,
                        )
                    ),
                )
            except SemanticEventReplayError:
                raise
            except StructuredSubmissionGrantRevokedError:
                raise
            except (AttributeError, TypeError, ValueError, PreplanningStoreError):
                logger.exception("bootstrap_graph_authority_execution_failed")
                graph_result = None
            if isinstance(
                graph_result,
                (BootstrapGraphDependentCoordinatorSucceededV3, BootstrapGraphFinalizedFailureV3),
            ):
                canonical = graph_result.terminal_reload.canonical_source_result.canonical_source_result
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=("bootstrap_graph_terminal_persisted", canonical.final_status),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), authorization_guard
            if isinstance(graph_result, BootstrapGraphDurableRetryProgressV3):
                return self._bootstrap_graph_durable_retry_terminal(
                    operation_id=operation_id,
                    retry=graph_result,
                ), None
            if isinstance(graph_result, BootstrapGraphDependentPreGraphNonCommitV3):
                reason = (
                    "graph_transaction_authority_unavailable"
                    if graph_result.reason == "authority_unavailable"
                    else "source_only"
                )
                return SemanticTerminalOutcome.create(
                    operation_id=operation_id,
                    status="evidence_only",
                    reason_codes=(reason,),
                    candidates=(),
                    temporal_closures=(),
                    attempt_count=0,
                ), None
        return SemanticTerminalOutcome.create(
            operation_id=operation_id,
            status="evidence_only",
            reason_codes=("graph_transaction_authority_unavailable",),
            candidates=(),
            temporal_closures=(),
            attempt_count=0,
        ), None

    def _reclaim_expired_bootstrap_graph_lease(
        self,
        *,
        operation_fence: OperationFenceBinding,
    ) -> PreplanningOperationControl | None:
        """Re-enter a retained graph checkpoint only after its recovery lease expires."""
        control = self._atomic_store.get_operation(operation_fence)
        lease = control.lease
        if (
            lease is None
            or lease.owner_id != "bootstrap-v3-recovery"
            or lease.expires_at > self._now_provider()
        ):
            return None
        reclaimed = self._atomic_store.acquire_lease(
            operation_fence=operation_fence,
            writer_binding=control.writer_binding,
            execution_token="bootstrap-v3-graph-retry:" + operation_fence.operation_fence_id,
            owner_id="bootstrap-v3-recovery",
            duration=lease.renewal_interval * 2,
        )
        if reclaimed.state in {"terminal", "lease_recovery_exhausted"} or reclaimed.lease is None:
            return None
        return reclaimed

    def _validate_bootstrap_graph_lease_before_execution(
        self,
        *,
        control: PreplanningOperationControl,
    ) -> PreplanningOperationControl | None:
        """Keep the retained graph lease identity stable across execution and recovery."""
        lease = control.lease
        now = self._now_provider()
        if (
            control.state in {"terminal", "lease_recovery_exhausted"}
            or lease is None
            or lease.owner_id != "bootstrap-v3-recovery"
            or lease.expires_at <= now
        ):
            return None
        return control

    def _execute_bootstrap_graph_with_expired_lease_retry(
        self,
        *,
        operation_fence: OperationFenceBinding,
        initial_control: PreplanningOperationControl,
        replay: BootstrapRecoveryReplayRecordV3 | None,
        execute: Callable[
            [PreplanningOperationControl], BootstrapGraphDependentCoordinatorResultV3 | None
        ],
        resume_expired_lease: bool = False,
    ) -> BootstrapGraphDependentCoordinatorResultV3 | None:
        """Retry one graph execution only from verified replay and reclaimed authority."""
        if replay is None:
            return None
        execution_control = self._validate_bootstrap_graph_lease_before_execution(
            control=initial_control,
        )
        if execution_control is None and resume_expired_lease:
            execution_control = self._reclaim_expired_bootstrap_graph_lease(operation_fence=operation_fence)
        if execution_control is None:
            return None
        try:
            result = execute(execution_control)
        except StructuredSubmissionGrantRevokedError:
            raise
        except (AttributeError, TypeError, ValueError, PreplanningStoreError):
            logger.exception("bootstrap_graph_recovery_execution_failed")
            result = None
        if result is not None:
            return result
        reclaimed = self._reclaim_expired_bootstrap_graph_lease(operation_fence=operation_fence)
        if reclaimed is None:
            return None
        try:
            return execute(reclaimed)
        except StructuredSubmissionGrantRevokedError:
            raise
        except (AttributeError, TypeError, ValueError, PreplanningStoreError):
            logger.exception("bootstrap_graph_reclaimed_execution_failed")
            return None

    def _load_admitted_observation(self, fence: OperationFenceBinding) -> SourceObservation:
        """Reload the immutable source record before a learned stage or replay."""

        record = self._memory_plane.get_record(fence.source_id)
        if record is None:
            raise RuntimeError("admitted source record is unavailable")
        observation = source_observation_from_record(record)
        if (
            not observation.is_governed_admission
            or observation.source_id != fence.source_id
            or observation.source_digest != fence.source_digest
        ):
            raise RuntimeError("admitted source observation is substituted")
        return observation

    def _persist_semantic_terminal(
        self,
        fence,
        terminal: SemanticTerminalOutcome,
        *,
        authorization_guard: _ProviderAuthorizationReadSet | None,
    ) -> None:
        """Publish the closed terminal through semantic ingestion's sole writer-safe preplanning persistence owner."""
        self._semantic_terminal_persistence.persist(
            fence=fence,
            terminal=terminal,
            authorization_verifier=authorization_guard,
        )

    @staticmethod
    def _bootstrap_graph_durable_retry_terminal(
        *,
        operation_id: str,
        retry: BootstrapGraphDurableRetryProgressV3,
    ) -> SemanticTerminalOutcome:
        """Keep V3 retry provenance internal until the outer public mapping."""
        return SemanticTerminalOutcome.create(
            operation_id=operation_id,
            status="evidence_only",
            reason_codes=("bootstrap_graph_retry_persisted", retry.reason),
            candidates=(),
            temporal_closures=(),
            attempt_count=0,
        )

    @staticmethod
    def _authenticated_source_evidence(
        *,
        source_id: str,
        source_digest: str,
        authenticated_ingress: AuthenticatedIngressContext,
    ) -> tuple[SourceAuthorityEvidence, AuthenticatedSourceIntervalEvidence | None] | None:
        metadata = authenticated_ingress.semantic_source_authority
        if metadata is None:
            return None
        authority = SourceAuthorityEvidence.create(
            source_id=source_id,
            source_digest=source_digest,
            authority=SourceAuthority(
                authority_class=metadata.authority_class,
                authenticated_provenance_class=metadata.authenticated_provenance_class,
                governing_principal_id=metadata.governing_principal_id,
                policy_revision=metadata.policy_revision,
            ),
            provenance_digest=metadata.provenance_digest,
        )
        interval_metadata = authenticated_ingress.semantic_source_interval
        if interval_metadata is None:
            return authority, None
        if interval_metadata.policy_revision != metadata.policy_revision:
            return None
        interval = AuthenticatedSourceIntervalEvidence.create(
            source_id=source_id,
            source_digest=source_digest,
            interval=TimeInterval(start=interval_metadata.start, end=interval_metadata.end),
            authority_basis=interval_metadata.authority_basis,
            provenance_digest=interval_metadata.provenance_digest,
            policy_revision=interval_metadata.policy_revision,
            source_authority_evidence_digest=authority.evidence_digest,
        )
        return authority, interval

    def _retained_source_evidence(
        self,
        *,
        source_id: str,
        source_digest: str,
    ) -> tuple[SourceAuthorityEvidence, AuthenticatedSourceIntervalEvidence | None] | None:
        source = self._memory_plane.get_record(source_id)
        if source is None:
            return None
        return self._retained_source_evidence_from_record(source=source, source_digest=source_digest)

    @staticmethod
    def _retained_source_evidence_from_record(
        *, source: CanonicalMemoryRecord, source_digest: str,
    ) -> tuple[SourceAuthorityEvidence, AuthenticatedSourceIntervalEvidence | None] | None:
        """Reload only admission-sealed, digest-valid source authority evidence."""

        if source.source_kind != "semantic_ingestion_source":
            return None
        source_id = source.memory_id
        admission = source.content.get("source_admission")
        if not isinstance(admission, dict):
            return None
        try:
            authority = SourceAuthorityEvidence.model_validate(admission["retained_source_authority_evidence"])
            interval_value = admission.get("retained_source_interval_evidence")
            interval = (
                None if interval_value is None else AuthenticatedSourceIntervalEvidence.model_validate(interval_value)
            )
        except (KeyError, TypeError, ValueError):
            return None
        if (
            authority.source_id != source_id
            or authority.source_digest != source_digest
            or source_admission_source_digest(source) != source_digest
        ):
            return None
        if interval is not None and (
            interval.source_id != source_id
            or interval.source_digest != source_digest
            or interval.source_authority_evidence_digest != authority.evidence_digest
            or interval.policy_revision != authority.authority.policy_revision
        ):
            return None
        return authority, interval

    def _retained_authenticated_ingress(
        self,
        *,
        source_id: str,
        source_digest: str,
    ) -> AuthenticatedIngressContext | None:
        source = self._memory_plane.get_record(source_id)
        if source is None:
            return None
        return self.retained_authenticated_ingress_from_record(source=source, source_digest=source_digest)

    def _retained_ordinary_egress_matches_profile(
        self, *, observation: SourceObservation, profile_digest: str | None,
    ) -> bool:
        from memorii.core.semantic_ingestion.luna_stanza_profile import LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX

        ingress = self._retained_authenticated_ingress(
            source_id=observation.source_id, source_digest=observation.source_digest or "",
        )
        governance = ingress.semantic_egress_governance if ingress is not None else None
        if governance is None or (governance.provider, governance.model) == ("local", "none"):
            return True
        if profile_digest is None:
            return not governance.classification.startswith((
                LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX, "local_level2_open_graph:v2:",
            ))
        producer = getattr(self._bootstrap_projection_classifier, "__self__", None)
        if isinstance(producer, BootstrapDetectedTextPreparationProducer):
            return (
                producer.selection_digest == profile_digest
                and governance.classification == "local_level2_open_graph:v2:" + profile_digest
            )
        return governance.classification == LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX + profile_digest

    @classmethod
    def retained_authenticated_ingress_from_record(
        cls, *, source: CanonicalMemoryRecord, source_digest: str,
    ) -> AuthenticatedIngressContext | None:
        """Verify the exact host ingress sealed on a retained source snapshot."""
        if source.source_kind != "semantic_ingestion_source":
            return None
        admission = source.content.get("source_admission")
        if not isinstance(admission, dict):
            return None
        try:
            ingress = AuthenticatedIngressContext.model_validate(admission["retained_authenticated_ingress"])
        except (KeyError, TypeError, ValueError):
            return None
        evidence = cls._authenticated_source_evidence(
            source_id=source.memory_id,
            source_digest=source_digest,
            authenticated_ingress=ingress,
        )
        retained_evidence = cls._retained_source_evidence_from_record(
            source=source,
            source_digest=source_digest,
        )
        if (
            evidence is None
            or retained_evidence is None
            or evidence != retained_evidence
        ):
            return None
        return ingress

    def recover_coverage_observations(self) -> None:
        """Resume observer work only after revalidating retained source authority."""

        runner = self._coverage_observer_runner
        authorizer = self._coverage_observer_authorizer
        if runner is None or authorizer is None:
            return

        _, records = self._memory_plane.read_snapshot()
        by_id = {record.memory_id: record for record in records}
        suppression = self._coverage_suppression_view(records) if self._coverage_suppression_view else None

        def can_bind_pending(observation: CoverageObservation) -> bool:
            locator = self._coverage_catalog_locator
            if locator is None:
                return False
            try:
                bundle = selected_coverage_catalog(
                    records, principal_id=observation.principal_id, agent_id=observation.agent_id, locator=locator,
                )
            except CatalogAuthorityError:
                return False
            return bundle.catalog.catalog_scope == observation.catalog_scope and bundle.version.version_digest == observation.catalog_digest

        def load_authorized_source(observation: CoverageObservation) -> str | None:
            proof = self.retained_coverage_evidence(observation, by_id, suppression)
            if proof is None or not authorizer(proof[0], runner.binding):
                return None
            if not self._has_exact_coverage_pin(observation, records):
                return None
            return by_id[observation.source_id].text

        runner.recover_interrupted(
            source_loader=load_authorized_source, can_bind_pending=can_bind_pending,
        )

    def run_retained_coverage(self, *, source_id: str, source_digest: str) -> None:
        """Run only the recorded exact-binding observation of an admitted source."""
        runner = self._coverage_observer_runner
        authorizer = self._coverage_observer_authorizer
        if runner is None or authorizer is None:
            return
        _, records = self._memory_plane.read_snapshot()
        by_id = {record.memory_id: record for record in records}
        suppression = self._coverage_suppression_view(records) if self._coverage_suppression_view else None
        for record in records:
            observation = CoverageObservationRepository.from_record(record)
            if (
                observation is not None and observation.source_id == source_id
                and observation.source_digest == source_digest and observation.observer_binding == runner.binding
                and observation.processing_state in {
                    DiscoveryProcessingState.QUEUED, DiscoveryProcessingState.CLASSIFIED,
                    DiscoveryProcessingState.UNAVAILABLE,
                }
                and (proof := self.retained_coverage_evidence(observation, by_id, suppression)) is not None
                and authorizer(proof[0], runner.binding)
                and self._has_exact_coverage_pin(observation, records)
            ):
                runner.run(observation=observation, source_text=by_id[source_id].text)

    def _has_exact_coverage_pin(
        self, observation: CoverageObservation, records: tuple[CanonicalMemoryRecord, ...],
    ) -> bool:
        locator = self._coverage_catalog_locator
        if locator is None:
            return False
        return pinned_coverage_relations(observation, records=records, locator=locator) is not None

    def prepare_retained_coverage_observation(
        self, *, source_id: str, source_digest: str, session_id: str | None, observed_at: datetime,
        ingress: AuthenticatedIngressContext, identity: DeliveryIdentity,
        eligible: bool = True,
    ) -> CoverageObservation | None:
        repository = self._catalog_selection_repository
        locator = self._coverage_catalog_locator
        if repository is None or locator is None:
            return None
        principal_id = ingress.delivery_principal_binding.principal_subject_id
        try:
            repository.resolve_selected_base()
            _, records = self._memory_plane.read_snapshot()
            catalog = selected_coverage_catalog(
                records, principal_id=principal_id, agent_id=ingress.authenticated_agent_id, locator=locator,
            )
        except CatalogAuthorityError:
            logger.warning("catalog_authority_unavailable_for_coverage_observation")
            return None
        runner = self._coverage_observer_runner
        authorizer = self._coverage_observer_authorizer
        origin = ingress.origin_lineage_evidence
        return new_coverage_observation(
            source_id=source_id, source_digest=source_digest, source_span=None,
            source_scope_digest=ingress.required_outcome_scopes.required_scope_set_digest,
            origin_lineage_digest=origin.lineage_digest if origin is not None else delivery_origin_lineage_digest(
                principal_binding_digest=identity.delivery_principal_binding_digest,
                normalized_delivery_id_digest=identity.normalized_delivery_id.normalized_delivery_id_digest,
            ),
            session_id=session_id, principal_id=principal_id,
            agent_id=ingress.authenticated_agent_id, observed_at=observed_at,
            catalog_scope=catalog.catalog.catalog_scope, catalog_digest=catalog.version.version_digest,
            observer_binding=runner.binding if runner is not None and authorizer is not None and authorizer(ingress, runner.binding) else None,
            eligible=eligible,
        )

    @classmethod
    def retained_coverage_evidence(
        cls, observation: CoverageObservation, by_id: dict[str, CanonicalMemoryRecord],
        suppression: RevokedIdentityView | None,
    ) -> tuple[AuthenticatedIngressContext, CoverageEvidenceIdentity] | None:
        source = by_id.get(observation.source_id)
        if (
            source is None or source.domain is not MemoryDomain.TRANSCRIPT or source.status is not CommitStatus.COMMITTED
            or source.agent_id != observation.agent_id or source.session_id != observation.session_id
            or (suppression is not None and (
                suppression.is_revoked_source(source.memory_id) or suppression.is_revoked_record(source.memory_id)
                or (source.task_id is not None and suppression.is_revoked_task(source.task_id))
                or suppression.is_revoked_record(observation.observation_id)
            ))
        ):
            return None
        admission = source.content.get("source_admission")
        if not isinstance(admission, dict) or admission.get("source_kind") != "conversation_turn":
            return None
        try:
            ingress = cls.retained_authenticated_ingress_from_record(source=source, source_digest=observation.source_digest)
            delivery = DeliveryIdentity.model_validate(admission.get("delivery_identity"))
            retained = source_observation_from_record(source)
        except (TypeError, ValueError):
            return None
        carriers = retained.segment_governance_carriers
        if (
            ingress is None or not isinstance(retained.semantic_context, SourceSemanticContext)
            or not isinstance(carriers, SegmentGovernanceCarrierSet)
            or not all(segment.modality is SourceModality.ASSERTION for segment in carriers.bindings)
            or ingress.delivery_principal_binding.principal_subject_id != observation.principal_id
            or ingress.delivery_principal_binding.binding_digest != delivery.delivery_principal_binding_digest
            or source.memory_id != f"semantic_ingestion:source:{delivery.delivery_key_digest}"
            or ingress.authenticated_agent_id != observation.agent_id
            or ingress.required_outcome_scopes.required_scope_set_digest != observation.source_scope_digest
            or not set(ingress.required_outcome_scopes.scopes).issubset(ingress.current_authorized_scopes.scopes)
        ):
            return None
        origin = ingress.origin_lineage_evidence
        lineage = origin.lineage_digest if origin is not None else delivery_origin_lineage_digest(
            principal_binding_digest=delivery.delivery_principal_binding_digest,
            normalized_delivery_id_digest=delivery.normalized_delivery_id.normalized_delivery_id_digest,
        )
        if lineage != observation.origin_lineage_digest:
            return None
        return ingress, CoverageEvidenceIdentity(sha256(source.text.encode("utf-8")).hexdigest(), origin is not None)

    def visible_coverage_evidence(
        self, observations: tuple[CoverageObservation, ...],
    ) -> dict[str, CoverageEvidenceIdentity]:
        _, records = self._memory_plane.read_snapshot()
        by_id = {record.memory_id: record for record in records}
        suppression = self._coverage_suppression_view(records) if self._coverage_suppression_view else None
        authorizer, runner = self._coverage_observer_authorizer, self._coverage_observer_runner
        if authorizer is None or runner is None:
            return {}
        return {
            observation.observation_id: proof[1] for observation in observations
            if (proof := self.retained_coverage_evidence(observation, by_id, suppression)) is not None
            and authorizer(proof[0], runner.binding)
        }


def _governed_source(
    source: CanonicalMemoryRecord,
    identity: DeliveryIdentity,
    *,
    retained_at: datetime,
    metadata_poor: bool = False,
) -> CanonicalMemoryRecord:
    """Copy the raw record under the protected retention sample.

    ``retained_at`` is the single protected-clock sample for this admission:
    it stamps the copied record's timestamp (and thereby the admission index
    timestamp) so metadata-poor evidence never carries caller event time as
    server retention time.
    """
    update: dict[str, object] = {
        "memory_id": f"semantic_ingestion:source:{identity.delivery_key_digest}",
        "source_kind": "semantic_ingestion_source",
        "visibility": MemoryRecordVisibility.INTERNAL_CONTROL,
        "timestamp": retained_at,
    }
    if metadata_poor:
        update.update(
            {
                "source_kind": "semantic_ingestion_metadata_poor_snapshot",
                "text": "",
                "content": {
                    "schema_version": 1,
                    "source_kind": "conversation_snapshot",
                    "snapshot_utf8_bytes": source.text.encode("utf-8"),
                    "hook_kind": source.content.get("operation"),
                    "reason": "missing_message_governance",
                },
                "role": None,
                "session_id": None,
                "task_id": None,
                "user_id": None,
                "language": "und",
            }
        )
    return source.model_copy(update=update)
