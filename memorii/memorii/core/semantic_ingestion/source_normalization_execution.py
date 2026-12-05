"""Closed, call-scoped execution owner for source-normalization publication.

This module deliberately contains no model, policy, or analyzer discovery.  A
composition root supplies sealed producers and a complete authority bundle.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from datetime import datetime
from threading import RLock
from typing import TYPE_CHECKING, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.atomic_store import (
    BootstrapWriterHandoffMarkerV3,
    BootstrapWriterHandoffResult,
    OperationLeaseBinding,
)
from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding, SemanticWriterCommitBinding
from memorii.core.memory_evolution.semantic_analysis.decision_contracts import SourceNormalizationPublicationCoordinate
from memorii.core.semantic_ingestion.bootstrap_v3_interpreter import BootstrapV3GraphFreeInterpreter
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import RecoverableBootstrapV3ProposalProducer
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapAnalysisRouteBindingSet,
    BootstrapFreeformSegmentLanguageRoute,
    BootstrapProposalRunPayloadV3,
    BootstrapRecoveryAbortedV3,
    BootstrapRecoveryClaimV3,
    BootstrapRecoveryKeyV3,
    BootstrapRecoveryRenewedV3,
    BootstrapSourceNormalizationResultV3,
    LanguageConstructionPolicyAuthorityBundle,
    PrePlanningSourceIngestionProgress,
    SegmentLanguageResourceBinding,
    SegmentLanguageRoute,
    SemanticArbitrationPolicyBundle,
    TemporalPolicySnapshot,
    TrustPolicySnapshot,
    contract_digest,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.source_analysis_phase import source_analysis_phase
from memorii.core.semantic_ingestion.source_normalization_authority import (
    BootstrapPlanningPolicyAuthority,
    BootstrapV3RuntimeAuthority,
    CapabilityRegistrySnapshot,
    ConsensusPolicyAuthority,
    GraphDependentExecutionPolicy,
    ProposalRunProductionAuthority,
)
from memorii.core.semantic_ingestion.source_normalization_lease import SelectedAnalysisLease
from memorii.core.semantic_ingestion.source_normalization_repository import SourceNormalizationStage
from memorii.core.semantic_ingestion.source_normalization_stage import (
    BootstrapV3SourceNormalizationInputs,
    BootstrapV3SourceNormalizationStage,
    GraphFreeSourceNormalizationInvocation,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.contracts import PreparedSource
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
    from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.source_clause_capability import (
        EnrolledSourceClauseCapability,
        SourceClauseContextV1,
    )
    from memorii.core.semantic_ingestion.source_event_capability import (
        EnrolledSourceEventCapability,
        SelectedSourceEventProposal,
    )
    from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
    from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
    from memorii.core.semantic_ingestion.source_literal_date_role_capability import (
        EnrolledSourceLiteralDateRoleCapability,
        SourceDateRoleContextV2,
    )
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
    from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability
    from memorii.core.semantic_ingestion.source_nominal_date_capability import (
        EnrolledSourceNominalDateCapability,
        SourceNominalDateContextV1,
    )
    from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability

logger = logging.getLogger(__name__)

_DIGEST = r"^[0-9a-f]{64}$"


class SourceNormalizationNonCommit(BaseModel):
    """A safe terminal state of exactly one execution phase."""

    phase: Literal[
        "recovery_probe",
        "proposal_sealed",
        "evidence_sealed",
        "publication_linearized",
    ]
    reason: Literal[
        "proposal_run_unavailable",
        "analysis_unavailable",
        "publication_conflict",
        "publication_unavailable",
    ]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=_DIGEST)
    preparation_fingerprint: str = Field(pattern=_DIGEST)
    operation_id: str = Field(min_length=1)
    operation_fence_digest: str = Field(pattern=_DIGEST)
    reason_code_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _phase_reason_is_closed(self) -> SourceNormalizationNonCommit:
        allowed = {
            "recovery_probe": {"publication_unavailable"},
            "proposal_sealed": {"proposal_run_unavailable"},
            "evidence_sealed": {"analysis_unavailable"},
            "publication_linearized": {"publication_conflict", "publication_unavailable"},
        }
        if self.reason not in allowed[self.phase]:
            raise ValueError("source-normalization noncommit phase/reason is invalid")
        body = self.model_dump(mode="python", exclude={"reason_code_digest"})
        if self.reason_code_digest != contract_digest(
            b"memorii.semantic-ingestion.source-normalization-noncommit.v1", body
        ):
            raise ValueError("source-normalization noncommit digest mismatch")
        return self

    @classmethod
    def create(
        cls, *, phase: Literal["recovery_probe", "proposal_sealed", "evidence_sealed", "publication_linearized"],
        reason: Literal["proposal_run_unavailable", "analysis_unavailable", "publication_conflict", "publication_unavailable"],
        invocation: GraphFreeSourceNormalizationInvocation,
    ) -> SourceNormalizationNonCommit:
        body = {
            "phase": phase,
            "reason": reason,
            "source_id": invocation.source.source_id,
            "source_digest": invocation.source.source_digest,
            "preparation_fingerprint": invocation.source.preparation_fingerprint,
            "operation_id": invocation.operation_id,
            "operation_fence_digest": invocation.operation_fence_binding.binding_digest,
        }
        return cls(phase=phase, reason=reason, source_id=invocation.source.source_id,
            source_digest=invocation.source.source_digest, preparation_fingerprint=invocation.source.preparation_fingerprint,
            operation_id=invocation.operation_id, operation_fence_digest=invocation.operation_fence_binding.binding_digest,
            reason_code_digest=contract_digest(b"memorii.semantic-ingestion.source-normalization-noncommit.v1", body))


class SourceNormalizationDerivationAuthority(BaseModel):
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=_DIGEST)
    preparation_fingerprint: str = Field(pattern=_DIGEST)
    proposal_run_authority: ProposalRunProductionAuthority
    bootstrap_v3_runtime_authority: BootstrapV3RuntimeAuthority | None = None
    analyzer_resource_bindings: tuple[SegmentLanguageResourceBinding, ...]
    bootstrap_analysis_routes: BootstrapAnalysisRouteBindingSet
    consensus_policy_authority: ConsensusPolicyAuthority
    language_construction_policies: LanguageConstructionPolicyAuthorityBundle
    temporal_policy: TemporalPolicySnapshot
    trust_policy: TrustPolicySnapshot
    arbitration_as_of: datetime
    capability_registry: CapabilityRegistrySnapshot
    graph_dependent_execution_policy: GraphDependentExecutionPolicy
    bootstrap_planning_policy_authority: BootstrapPlanningPolicyAuthority
    authority_digest: str = Field(pattern=_DIGEST)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validates_complete_authority(self) -> SourceNormalizationDerivationAuthority:
        bindings = tuple(binding.resource_binding_digest for binding in self.analyzer_resource_bindings)
        if bindings != tuple(sorted(set(bindings))):
            raise ValueError("analyzer resource bindings must be canonical and unique")
        if (self.proposal_run_authority.source_id, self.proposal_run_authority.source_digest,
            self.proposal_run_authority.preparation_fingerprint) != (
            self.source_id, self.source_digest, self.preparation_fingerprint,
        ):
            raise ValueError("proposal-run authority does not join source normalization authority")
        if (
            self.bootstrap_analysis_routes.source_id,
            self.bootstrap_analysis_routes.source_digest,
            self.bootstrap_analysis_routes.preparation_fingerprint,
        ) != (self.source_id, self.source_digest, self.preparation_fingerprint):
            raise ValueError("bootstrap analysis route bindings do not join authority")
        bootstrap_runtime = self.bootstrap_v3_runtime_authority
        if bootstrap_runtime is not None and (
            bootstrap_runtime.payload_limit_authority.source_id,
            bootstrap_runtime.payload_limit_authority.source_digest,
            bootstrap_runtime.payload_limit_authority.preparation_fingerprint,
        ) != (self.source_id, self.source_digest, self.preparation_fingerprint):
            raise ValueError("bootstrap V3 runtime authority does not join source normalization authority")
        body = self.model_dump(
            mode="python",
            exclude={"authority_digest"},
            exclude_none=True,
        )
        if self.authority_digest != contract_digest(
            b"memorii.semantic-ingestion.source-normalization-derivation-authority.v1",
            body,
        ):
            raise ValueError("source-normalization derivation authority digest mismatch")
        return self


class SourceNormalizationPublicationAuthority(BaseModel):
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=_DIGEST)
    preparation_fingerprint: str = Field(pattern=_DIGEST)
    operation_id: str = Field(min_length=1)
    publication_coordinate: SourceNormalizationPublicationCoordinate
    progress: PrePlanningSourceIngestionProgress
    operation_fence_binding: OperationFenceBinding
    operation_lease_binding: OperationLeaseBinding
    writer_commit_binding: SemanticWriterCommitBinding
    expected_operation_generation: int = Field(ge=1)
    expected_artifact_generation: int = Field(ge=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validates_current_publication(self) -> SourceNormalizationPublicationAuthority:
        coordinate = self.publication_coordinate
        if (
            coordinate.preparation_fingerprint != self.preparation_fingerprint
            or coordinate.operation_fence_binding != self.operation_fence_binding
            or coordinate.expected_current_artifact_generation != self.expected_artifact_generation
            or self.operation_lease_binding.operation_fence_binding != self.operation_fence_binding
            or self.progress.operation_lease_binding != self.operation_lease_binding
            or (self.progress.source_id, self.progress.source_digest, self.progress.operation_id)
            != (self.source_id, self.source_digest, self.operation_id)
        ):
            raise ValueError("source-normalization publication authority does not close")
        return self


class SourceNormalizationAuthorityBundle(BaseModel):
    derivation: SourceNormalizationDerivationAuthority
    publication: SourceNormalizationPublicationAuthority
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _joins(self) -> SourceNormalizationAuthorityBundle:
        if (self.derivation.source_id, self.derivation.source_digest, self.derivation.preparation_fingerprint) != (
            self.publication.source_id,
            self.publication.source_digest,
            self.publication.preparation_fingerprint,
        ):
            raise ValueError("source-normalization authority source coordinates differ")
        if self.publication.operation_fence_binding != self.publication.publication_coordinate.operation_fence_binding:
            raise ValueError("source-normalization publication fence differs from coordinate")
        return self


class SourceNormalizationAuthorityProvider(Protocol):
    """Host-owned issuer for one fully validated, current authority bundle."""

    def build(
        self,
        *,
        invocation: GraphFreeSourceNormalizationInvocation,
        handoff: BootstrapWriterHandoffResult,
        recovery_claim: BootstrapRecoveryClaimV3,
    ) -> SourceNormalizationAuthorityBundle | None: ...


class StaticSourceNormalizationAuthorityProvider:
    """Explicit host fixture/composition provider over prevalidated bundles.

    It performs no discovery or derivation.  Production hosts may use a more
    dynamic authority owner, but must retain this exact request boundary.
    """

    def __init__(self, *, bundles: tuple[SourceNormalizationAuthorityBundle, ...]) -> None:
        keys = tuple(
            (
                bundle.publication.source_id,
                bundle.publication.source_digest,
                bundle.publication.preparation_fingerprint,
                bundle.publication.operation_id,
                bundle.publication.operation_fence_binding.binding_digest,
            )
            for bundle in bundles
        )
        if len(set(keys)) != len(keys):
            raise ValueError("source-normalization authority bundles must be unique")
        self._bundles = dict(zip(keys, bundles, strict=True))

    def build(
        self,
        *,
        invocation: GraphFreeSourceNormalizationInvocation,
        handoff: BootstrapWriterHandoffResult,
        recovery_claim: BootstrapRecoveryClaimV3,
    ) -> SourceNormalizationAuthorityBundle | None:
        marker = handoff.marker
        if handoff.kind not in {"started", "already_started"} or marker is None:
            return None
        key = (
            invocation.source.source_id,
            invocation.source.source_digest,
            invocation.source.preparation_fingerprint,
            invocation.operation_id,
            invocation.operation_fence_binding.binding_digest,
        )
        bundle = self._bundles.get(key)
        if bundle is None or marker.operation_fence_binding != invocation.operation_fence_binding:
            return None
        control = recovery_claim.control_snapshot.control_record
        if (
            control.operation_fence_digest != invocation.operation_fence_binding.binding_digest
            or control.operation_generation != bundle.publication.expected_operation_generation
            or control.artifact_generation != bundle.publication.expected_artifact_generation
            or control.operation_lease_binding != bundle.publication.operation_lease_binding
            or control.writer_commit_binding != bundle.publication.writer_commit_binding
        ):
            return None
        return bundle


class SourceNormalizationTrustedTime(Protocol):
    def server_time(self) -> datetime: ...
    def monotonic_tick(self) -> int: ...


class InjectedSourceNormalizationTrustedTime:
    """Composition-owned dual clock; callers must inject both trusted sources."""

    def __init__(self, *, server_time: Callable[[], datetime], monotonic_tick: Callable[[], int]) -> None:
        self._server_time = server_time
        self._monotonic_tick = monotonic_tick

    def server_time(self) -> datetime:
        value = self._server_time()
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("trusted server clock returned an invalid value")
        return value

    def monotonic_tick(self) -> int:
        value = self._monotonic_tick()
        if not isinstance(value, int) or value < 0:
            raise ValueError("trusted monotonic clock returned an invalid value")
        return value


class BootstrapV3ProposalProducer(Protocol):
    def produce(self, *, authority: BootstrapV3RuntimeAuthority,
                renew: Callable[[], bool]) -> BootstrapProposalRunPayloadV3 | None: ...


class BootstrapV3EvidenceProducerProtocol(Protocol):
    def produce(self, *, authority: BootstrapV3RuntimeAuthority,
                renew: Callable[[], bool]) -> tuple[BootstrapAnalysisLaneResultV3, ...] | None: ...


class BootstrapRecoveryClaimRepository(Protocol):
    """Owns only the live, fence-bound V3 claim used by this attempt."""

    def renew_or_abort(
        self, *, claim: BootstrapRecoveryClaimV3, server_time: datetime, monotonic_tick: int
    ) -> BootstrapRecoveryRenewedV3 | BootstrapRecoveryAbortedV3 | BootstrapRecoveryClaimV3 | None: ...

    def begin_provider_attempt(self, *, claim: BootstrapRecoveryClaimV3) -> bool: ...

    def read_luna_dispatches(self, *, claim: BootstrapRecoveryClaimV3) -> tuple[bool, object]: ...

    def advance_luna_dispatches(
        self, *, claim: BootstrapRecoveryClaimV3, expected: object, updated: object,
    ) -> bool: ...


@dataclass(frozen=True)
class _ClaimLunaDispatchJournal:
    repository: BootstrapRecoveryClaimRepository
    active_claim: Callable[[], BootstrapRecoveryClaimV3 | None]
    claim_lock: AbstractContextManager[object]

    def read(self) -> tuple[bool, object]:
        with self.claim_lock:
            claim = self.active_claim()
            return (False, None) if claim is None else self.repository.read_luna_dispatches(claim=claim)

    def advance(self, *, expected: object, updated: object) -> bool:
        with self.claim_lock:
            claim = self.active_claim()
            return claim is not None and self.repository.advance_luna_dispatches(
                claim=claim, expected=expected, updated=updated,
            )


class SourceNormalizationExecutionOwnerProtocol(Protocol):
    """The mandatory typed continuation from bootstrap into normalization."""

    def normalize_after_recovery_claim(
        self,
        *,
        invocation: GraphFreeSourceNormalizationInvocation,
        handoff: BootstrapWriterHandoffResult,
        recovery_claim: BootstrapRecoveryClaimV3,
        authority: SourceNormalizationAuthorityBundle,
        direct_proposal_producer: BootstrapV3ProposalProducer | None = None,
        resume_without_dispatch: bool = False,
    ) -> BootstrapSourceNormalizationResultV3 | SourceNormalizationNonCommit: ...


class SourceNormalizationExecutionOwner:
    """The only owner that advances an already-probed V3 recovery claim."""

    def __init__(
        self,
        *,
        trusted_time: SourceNormalizationTrustedTime,
        recovery_repository: BootstrapRecoveryClaimRepository,
        publisher: SourceNormalizationStage,
        bootstrap_v3_proposal_producer: BootstrapV3ProposalProducer | None = None,
        bootstrap_v3_recovery_producer: RecoverableBootstrapV3ProposalProducer | None = None,
        bootstrap_v3_evidence_producer: BootstrapV3EvidenceProducerProtocol | None = None,
        bootstrap_v3_interpreter: BootstrapV3GraphFreeInterpreter | None = None,
        authorization_is_current: Callable[[], bool] | None = None,
        nominal_capability: EnrolledNominalCapability | None = None,
        nominal_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                           Mapping[str, NominalQualificationContext]] | None = None,
        event_state_capability: EnrolledSourceEventCapability | None = None,
        event_state_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                               tuple[SelectedSourceEventProposal, ...]] | None = None,
        mention_capability: EnrolledSourceMentionCapability | None = None,
        mention_material_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                           CurrentBootstrapV3Materialization] | None = None,
        syntax_capability: EnrolledSourceSyntaxCapability | None = None,
        literal_date_lanes: SourceLiteralV3LaneSet | None = None,
        literal_date_selection: SourceLiteralDateSelectionV1 | None = None,
        date_role_capability: EnrolledSourceLiteralDateRoleCapability | None = None,
        date_role_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                             Mapping[str, SourceDateRoleContextV2]] | None = None,
        clause_capability: EnrolledSourceClauseCapability | None = None,
        clause_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                          Mapping[str, SourceClauseContextV1]] | None = None,
        event_fact_capability: EnrolledSourceEventCapability | None = None,
        event_fact_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                              Mapping[str, SourceEventFactContextV1]] | None = None,
        nominal_date_capability: EnrolledSourceNominalDateCapability | None = None,
        nominal_date_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                                Mapping[str, SourceNominalDateContextV1]] | None = None,
    ) -> None:
        if (nominal_capability is None) != (nominal_context_provider is None):
            raise ValueError("nominal normalization requires capability and context provider together")
        if (event_state_capability is None) != (event_state_context_provider is None):
            raise ValueError("event state normalization requires capability and context provider together")
        if (mention_capability is None) != (mention_material_provider is None):
            raise ValueError("mention normalization requires capability and source materialization")
        if syntax_capability is not None and (mention_capability is None or syntax_capability.mentions is not mention_capability):
            raise ValueError("syntax normalization requires its selected mention capability")
        if (literal_date_lanes is None) != (literal_date_selection is None):
            raise ValueError("source date normalization requires selected lanes and capability")
        if (date_role_capability is None) != (date_role_context_provider is None):
            raise ValueError("source date role normalization requires selected capability and context provider")
        if date_role_capability is not None and literal_date_selection is not None:
            raise ValueError("source date normalization requires one selected evidence version")
        if (clause_capability is None) != (clause_context_provider is None):
            raise ValueError("source clause normalization requires selected capability and context provider")
        if (event_fact_capability is None) != (event_fact_context_provider is None):
            raise ValueError("source event fact normalization requires selected capability and context provider")
        if (nominal_date_capability is None) != (nominal_date_context_provider is None):
            raise ValueError("source nominal date normalization requires selected capability and context provider")
        self._nominal_capability = nominal_capability
        self._nominal_context_provider = nominal_context_provider
        self._event_state_capability = event_state_capability
        self._event_state_context_provider = event_state_context_provider
        self._mention_capability = mention_capability
        self._mention_material_provider = mention_material_provider
        self._syntax_capability = syntax_capability
        self._literal_date_lanes = literal_date_lanes
        self._literal_date_selection = literal_date_selection
        self._date_role_capability = date_role_capability
        self._date_role_context_provider = date_role_context_provider
        self._clause_capability = clause_capability
        self._clause_context_provider = clause_context_provider
        self._event_fact_capability = event_fact_capability
        self._event_fact_context_provider = event_fact_context_provider
        self._nominal_date_capability = nominal_date_capability
        self._nominal_date_context_provider = nominal_date_context_provider
        self._trusted_time = trusted_time
        self._recovery_repository = recovery_repository
        self._bootstrap_v3_stage = BootstrapV3SourceNormalizationStage(publisher=publisher)
        self._bootstrap_v3_proposal_producer = bootstrap_v3_proposal_producer
        self._bootstrap_v3_recovery_producer = bootstrap_v3_recovery_producer
        self._bootstrap_v3_evidence_producer = bootstrap_v3_evidence_producer
        self._bootstrap_v3_interpreter = bootstrap_v3_interpreter
        self._authorization_is_current = authorization_is_current or (lambda: True)

    def normalize_after_recovery_claim(
        self,
        *,
        invocation: GraphFreeSourceNormalizationInvocation,
        handoff: BootstrapWriterHandoffResult,
        recovery_claim: BootstrapRecoveryClaimV3,
        authority: SourceNormalizationAuthorityBundle,
        direct_proposal_producer: BootstrapV3ProposalProducer | None = None,
        resume_without_dispatch: bool = False,
    ) -> BootstrapSourceNormalizationResultV3 | SourceNormalizationNonCommit:
        # Probe/found/unavailable handling belongs to the coordinator.  This
        # boundary receives only its one live claim and cannot retry a probe.
        try:
            self._validate_authority(invocation=invocation, handoff=handoff, authority=authority)
        except (AttributeError, TypeError, ValueError):
            return SourceNormalizationNonCommit.create(
                phase="recovery_probe", reason="publication_unavailable", invocation=invocation
            )
        if not self._claim_joins(
            claim=recovery_claim, invocation=invocation, handoff=handoff, authority=authority
        ):
            return SourceNormalizationNonCommit.create(
                phase="recovery_probe", reason="publication_unavailable", invocation=invocation
            )
        if authority.derivation.bootstrap_v3_runtime_authority is None:
            # The V3 runtime authority is the only derivation this owner runs;
            # its absence is a fail-closed non-commit, never a legacy fallback.
            return SourceNormalizationNonCommit.create(
                phase="proposal_sealed", reason="proposal_run_unavailable", invocation=invocation
            )
        return self._normalize_bootstrap_v3(
            invocation=invocation, handoff=handoff, claim=recovery_claim, authority=authority,
            direct_proposal_producer=direct_proposal_producer,
            resume_without_dispatch=resume_without_dispatch,
        )

    @staticmethod
    def _validate_authority(
        *,
        invocation: GraphFreeSourceNormalizationInvocation,
        handoff: BootstrapWriterHandoffResult,
        authority: SourceNormalizationAuthorityBundle,
    ) -> None:
        publication = authority.publication
        if (
            (authority.derivation.source_id, authority.derivation.source_digest, authority.derivation.preparation_fingerprint)
            != (invocation.source.source_id, invocation.source.source_digest, invocation.source.preparation_fingerprint)
            or (publication.source_id, publication.source_digest, publication.preparation_fingerprint, publication.operation_id)
            != (invocation.source.source_id, invocation.source.source_digest, invocation.source.preparation_fingerprint, invocation.operation_id)
            or publication.operation_fence_binding != invocation.operation_fence_binding
        ):
            raise ValueError("authority does not join invocation")
        from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSourceV2

        bootstrap_routes = tuple(
            route for route in invocation.source.segment_language_routes.routes
            if isinstance(route, BootstrapFreeformSegmentLanguageRoute)
            or isinstance(invocation.source, PreparedSourceV2 | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4)
            and isinstance(route, SegmentLanguageRoute)
        )
        bootstrap_bindings = authority.derivation.bootstrap_analysis_routes.bindings
        supplied_bindings = tuple(
            binding.resource_binding_digest
            for binding in authority.derivation.analyzer_resource_bindings
        )
        expected_bindings = tuple(
            sorted({binding.resource_binding_digest for binding in bootstrap_bindings})
        )
        if supplied_bindings != expected_bindings:
            raise ValueError("authority analyzer resources do not close current route bindings")
        if (
            tuple(binding.segment_id for binding in bootstrap_bindings)
            != tuple(route.segment_id for route in bootstrap_routes)
            or any(
                (
                    binding.source_id, binding.source_digest,
                    binding.preparation_fingerprint, binding.segment_id,
                    binding.parent_projection_segment_id,
                    binding.bootstrap_route_digest,
                    binding.segment_text_artifact_id,
                    binding.segment_text_artifact_digest,
                    binding.segment_text_content_digest,
                    binding.selected_language,
                )
                != (
                    route.source_id, route.source_digest,
                    invocation.source.preparation_fingerprint, route.segment_id,
                    route.parent_projection_segment_id, route.route_digest,
                    route.segment_text_artifact_id, route.segment_text_artifact_digest,
                    route.segment_text_content_digest,
                    route.selected_language if isinstance(route, SegmentLanguageRoute) else route.declared_language,
                )
                for binding, route in zip(bootstrap_bindings, bootstrap_routes, strict=True)
            )
        ):
            raise ValueError("bootstrap analysis bindings do not biject with current routes")
        if authority.derivation.proposal_run_authority.route_set_digest != invocation.source.segment_language_routes.route_set_digest:
            raise ValueError("proposal-run authority does not bind source route set")
        marker = handoff.marker
        if marker is None or (
            publication.operation_fence_binding != marker.operation_fence_binding
            or publication.writer_commit_binding != marker.writer_commit_binding
        ):
            raise ValueError("publication authority does not join bootstrap handoff")

    def _renew(self, *, claim: BootstrapRecoveryClaimV3) -> BootstrapRecoveryClaimV3 | None:
        result = self._recovery_repository.renew_or_abort(
            claim=claim,
            server_time=self._trusted_time.server_time(),
            monotonic_tick=self._trusted_time.monotonic_tick(),
        )
        if isinstance(result, BootstrapRecoveryRenewedV3):
            return result.claim
        if isinstance(result, BootstrapRecoveryClaimV3):
            return result
        return None

    @staticmethod
    def _recovery_key(*, invocation: GraphFreeSourceNormalizationInvocation, handoff: BootstrapWriterHandoffResult) -> BootstrapRecoveryKeyV3:
        marker = handoff.marker
        if not isinstance(marker, BootstrapWriterHandoffMarkerV3):
            raise ValueError("V3 bootstrap handoff marker is required")
        body = {
            "source_id": invocation.source.source_id,
            "source_digest": invocation.source.source_digest,
            "preparation_fingerprint": invocation.source.preparation_fingerprint,
            "operation_id": invocation.operation_id,
            "operation_fence_digest": invocation.operation_fence_binding.binding_digest,
            "bootstrap_profile_manifest_digest": marker.release_evidence_digest,
            "handoff_request_digest": marker.handoff_request_digest,
        }
        key = BootstrapRecoveryKeyV3(**body, recovery_key_digest=contract_digest(
            b"memorii.semantic-ingestion.bootstrap-recovery-key.v3", body
        ))
        if key.recovery_key_digest != marker.recovery_key_digest:
            raise ValueError("bootstrap recovery key does not join handoff marker")
        return key

    @classmethod
    def _claim_joins(cls, *, claim: BootstrapRecoveryClaimV3,
                     invocation: GraphFreeSourceNormalizationInvocation,
                     handoff: BootstrapWriterHandoffResult,
                     authority: SourceNormalizationAuthorityBundle) -> bool:
        try:
            return (
                claim.recovery_key_digest == cls._recovery_key(invocation=invocation, handoff=handoff).recovery_key_digest
                and claim.operation_fence_digest == invocation.operation_fence_binding.binding_digest
                and claim.expected_operation_generation == authority.publication.expected_operation_generation
                and claim.expected_artifact_generation == authority.publication.expected_artifact_generation
            )
        except (AttributeError, TypeError, ValueError):
            return False

    def _normalize_bootstrap_v3(
        self,
        *,
        invocation: GraphFreeSourceNormalizationInvocation,
        handoff: BootstrapWriterHandoffResult,
        claim: BootstrapRecoveryClaimV3,
        authority: SourceNormalizationAuthorityBundle,
        direct_proposal_producer: BootstrapV3ProposalProducer | None,
        resume_without_dispatch: bool,
    ) -> BootstrapSourceNormalizationResultV3 | SourceNormalizationNonCommit:
        """Run the strictly V3-native branch; generic V2 producers never enter it."""
        runtime = authority.derivation.bootstrap_v3_runtime_authority
        producer = direct_proposal_producer or self._bootstrap_v3_proposal_producer
        recovery = self._bootstrap_v3_recovery_producer if direct_proposal_producer is None else None
        if (
            runtime is None
            or (producer is None and recovery is None)
            or (resume_without_dispatch and recovery is None)
            or self._bootstrap_v3_evidence_producer is None
            or self._bootstrap_v3_interpreter is None
        ):
            return SourceNormalizationNonCommit.create(
                phase="proposal_sealed", reason="proposal_run_unavailable", invocation=invocation
            )
        current = claim
        claim_lock = RLock()

        def current_claim() -> BootstrapRecoveryClaimV3:
            with claim_lock:
                return current

        def renew() -> bool:
            nonlocal current
            with claim_lock:
                if not self._authorization_is_current():
                    return False
                renewed = self._renew(claim=current)
                if renewed is None:
                    return False
                current = renewed
                return True

        def active_claim() -> BootstrapRecoveryClaimV3 | None:
            return current if self._authorization_is_current() and renew() else None

        try:
            payload = None
            if recovery is not None:
                # Provider qualification can run selected local analyzers after
                # reserving a dispatch. Keep that same fenced claim live until
                # the result is journaled; never replace the reservation.
                with (source_analysis_phase(), SelectedAnalysisLease(current=current_claim, renew=renew,
                                           now=self._trusted_time.server_time) as dispatch_lease):
                    payload = recovery.produce(
                        requests=runtime.proposal_requests, payload_limit_authority=runtime.payload_limit_authority,
                        journal=_ClaimLunaDispatchJournal(self._recovery_repository, active_claim, claim_lock),
                        allow_dispatch=not resume_without_dispatch,
                    )
                    if dispatch_lease.finish() is None:
                        payload = None
            elif producer is not None:
                for _attempt in range(2):
                    if active_claim() is None or not self._recovery_repository.begin_provider_attempt(claim=current):
                        break
                    payload = producer.produce(authority=runtime, renew=renew)
                    if payload is not None:
                        break
            if payload is None or not renew():
                return SourceNormalizationNonCommit.create(
                    phase="proposal_sealed", reason="proposal_run_unavailable", invocation=invocation
                )
            lanes = self._bootstrap_v3_evidence_producer.produce(authority=runtime, renew=renew)
            if lanes is None or not renew():
                return SourceNormalizationNonCommit.create(
                    phase="evidence_sealed", reason="analysis_unavailable", invocation=invocation
                )
            interpreted = self._bootstrap_v3_interpreter.interpret(
                proposal_payload=payload, lane_results=lanes,
                payload_limit_authority=runtime.payload_limit_authority,
            )
            if not self._authorization_is_current() or not renew():
                raise ValueError("bootstrap claim expired before publication")
            stage_inputs = BootstrapV3SourceNormalizationInputs(
                proposal_payload=payload, lane_results=lanes, interpretation_bundle=interpreted.bundle,
                source_alignment=interpreted.alignment, payload_limit_authority=runtime.payload_limit_authority,
                capability_registry=authority.derivation.capability_registry,
                graph_dependent_execution_policy=(
                    authority.derivation.graph_dependent_execution_policy
                ),
                bootstrap_recovery_key=self._recovery_key(invocation=invocation, handoff=handoff),
                bootstrap_recovery_claim=current, operation_fence_binding=authority.publication.operation_fence_binding,
                prepared_source=invocation.source,
                source_authority_evidence=invocation.source_authority_evidence,
                source_interval_evidence=invocation.source_interval_evidence,
                policy_bundle=SemanticArbitrationPolicyBundle.create(
                    trust_policy=authority.derivation.trust_policy,
                    temporal_policy=authority.derivation.temporal_policy,
                    arbitration_as_of=authority.derivation.arbitration_as_of,
                ),
                planning_policy_authority=authority.derivation.bootstrap_planning_policy_authority,
                operation_lease_binding=(
                    current.control_snapshot.control_record.operation_lease_binding
                ),
                writer_commit_binding=authority.publication.writer_commit_binding,
                expected_operation_generation=authority.publication.expected_operation_generation,
                expected_artifact_generation=authority.publication.expected_artifact_generation,
            )
            if (self._nominal_capability is None and self._event_state_capability is None
                    and self._mention_capability is None and self._literal_date_selection is None
                    and self._date_role_capability is None and self._clause_capability is None
                    and self._event_fact_capability is None and self._nominal_date_capability is None):
                return self._bootstrap_v3_stage.normalize(stage_inputs)
            from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable

            with (source_analysis_phase(), SelectedAnalysisLease(current=current_claim, renew=renew,
                                       now=self._trusted_time.server_time) as lease):
                try:
                    contexts = (self._nominal_context_provider(invocation.source)
                                if self._nominal_context_provider is not None else None)
                    event_candidates = (self._event_state_context_provider(invocation.source)
                                        if self._event_state_context_provider is not None else None)
                    mention_material = (self._mention_material_provider(invocation.source)
                                        if self._mention_material_provider is not None else None)
                    date_role_contexts = (self._date_role_context_provider(invocation.source)
                                          if self._date_role_context_provider is not None else None)
                    clause_contexts = (self._clause_context_provider(invocation.source)
                                       if self._clause_context_provider is not None else None)
                    event_fact_contexts = (self._event_fact_context_provider(invocation.source)
                                           if self._event_fact_context_provider is not None else None)
                    nominal_date_contexts = (self._nominal_date_context_provider(invocation.source)
                                             if self._nominal_date_context_provider is not None else None)
                    mention_journal = None
                    if self._mention_capability is not None:
                        from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
                            LunaRecoveryDispatchBatchV3,
                            LunaRecoveryDispatchProgressV3,
                            validate_luna_recovery_publication,
                        )

                        with claim_lock:
                            readable, stored = self._recovery_repository.read_luna_dispatches(claim=current)
                        if not readable:
                            raise ValueError("mention dispatch journal is unavailable")
                        mention_journal = validate_luna_recovery_publication(stored, payload)
                        if not isinstance(mention_journal, LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3):
                            raise ValueError("mention dispatch journal has a foreign version")
                except (OSError, ValueError, LinguisticAdapterUnavailable):
                    logger.warning("selected_source_context_unavailable", exc_info=True)
                    return SourceNormalizationNonCommit.create(
                        phase="evidence_sealed", reason="analysis_unavailable", invocation=invocation
                    )
                selected_claim = current_claim()
                stage_inputs = replace(stage_inputs, bootstrap_recovery_claim=selected_claim,
                                       operation_lease_binding=selected_claim.control_snapshot.control_record.operation_lease_binding)
                date_options = ({"literal_date_lanes": self._literal_date_lanes,
                                 "literal_date_selection": self._literal_date_selection}
                                if self._literal_date_selection is not None else {})
                if self._date_role_capability is not None:
                    date_options = {"date_role_capability": self._date_role_capability,
                                    "date_role_contexts": date_role_contexts}
                if self._clause_capability is not None:
                    date_options.update({"clause_capability": self._clause_capability,
                                         "clause_contexts": clause_contexts})
                if self._event_fact_capability is not None:
                    date_options.update({"event_fact_capability": self._event_fact_capability,
                                         "event_fact_contexts": event_fact_contexts})
                if self._nominal_date_capability is not None:
                    date_options.update({"nominal_date_capability": self._nominal_date_capability,
                                         "nominal_date_contexts": nominal_date_contexts})
                if self._mention_capability is not None:
                    return self._bootstrap_v3_stage.normalize(stage_inputs, nominal_capability=self._nominal_capability,
                        nominal_contexts=contexts, event_state_capability=self._event_state_capability,
                        event_state_candidates=event_candidates, mention_capability=self._mention_capability,
                        mention_material=mention_material, mention_journal=mention_journal,
                        syntax_capability=self._syntax_capability, finish_claim=lease.finish, **date_options)
                return self._bootstrap_v3_stage.normalize(stage_inputs, nominal_capability=self._nominal_capability,
                    nominal_contexts=contexts, event_state_capability=self._event_state_capability,
                    event_state_candidates=event_candidates, finish_claim=lease.finish, **date_options)
        except ValueError:
            logger.warning("bootstrap_v3_normalization_publication_rejected", exc_info=True)
            return SourceNormalizationNonCommit.create(
                phase="publication_linearized", reason="publication_conflict", invocation=invocation
            )



__all__ = [name for name in globals() if name.startswith(("SourceNormalization", "Sealed", "Consumed", "Static"))]
