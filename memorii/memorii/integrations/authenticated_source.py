"""Framework-neutral adapter for authenticated retained memory sources."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedHostIngress
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.provider.factory import build_provider_memory_service_from_env
from memorii.core.provider.models import ProviderOperation, ProviderSyncResult
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.catalog_inspection import (
    CatalogBrowseResponse,
    CatalogRelationInspectionResponse,
    StructuredRecallDiagnosisResponse,
)
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedCapabilityMonitoringAuthority,
    VerifiedProductionHostAuthority,
)
from memorii.core.semantic_ingestion.structured_fact_read import (
    StructuredFactReadRequest,
    StructuredFactReadResponse,
)
from memorii.core.storage_administration.revoked_identity_view import (
    RevokedIdentityServingGate,
)
from memorii.domain.enums import SourceModality
from memorii.integrations.catalog_read_binding import (
    CatalogReadBinding,
    catalog_read_tool_schemas,
    dispatch_catalog_read,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.learned_entity_subtype import LearnedEntitySubtypeAuthoringRequest
    from memorii.core.semantic_ingestion.learned_relation import (
        LearnedRelationAuthoringRequest,
        OntologyCandidateReceipt,
        OntologyCandidateReview,
    )


class AuthenticatedSourceSubmission(BaseModel):
    operation: ProviderOperation
    content: str = Field(min_length=1)
    operation_id: str = Field(min_length=1)
    role: str | None = None
    target: str | None = None
    action: str | None = None
    session_id: str | None = None
    task_id: str | None = None
    user_id: str | None = None
    language: str = "en"
    speaker_id: str | None = None
    timestamp: datetime | None = None
    source_modality: SourceModality | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)


class AuthenticatedSourceAdapter:
    """Submit one host-authenticated source through the canonical provider root."""

    def __init__(self, service: ProviderMemoryService) -> None:
        self._service = service

    def submit(
        self,
        submission: AuthenticatedSourceSubmission,
        *,
        authenticated_host_ingress: AuthenticatedHostIngress,
    ) -> ProviderSyncResult:
        return self._service.sync_event(
            operation=submission.operation,
            content=submission.content,
            operation_id=submission.operation_id,
            role=submission.role,
            target=submission.target,
            action=submission.action,
            session_id=submission.session_id,
            task_id=submission.task_id,
            user_id=submission.user_id,
            language=submission.language,
            speaker_id=submission.speaker_id,
            timestamp=submission.timestamp,
            source_modality=submission.source_modality,
            authenticated_host_ingress=authenticated_host_ingress,
        )


@dataclass(frozen=True)
class AuthenticatedSourceLearnedOntologyBinding:
    """Host-issued operations for the core-owned learned ontology journey.

    The source adapter never supplies the owner scope, parent or evaluator.
    """

    activate_candidate: Callable[[str], object]
    approve_candidate: Callable[[str], OntologyCandidateReceipt]
    status: Callable[[], object]
    read_structured_facts: Callable[[StructuredFactReadRequest], StructuredFactReadResponse]
    close: Callable[[], None] | None = None
    review_candidate: Callable[[str], OntologyCandidateReview] | None = None
    reject_candidate: Callable[[str], Literal["rejected"]] | None = None
    select_prior_version: Callable[[str], object] | None = None
    prepare_rebase: Callable[[], OntologyCandidateReceipt] | None = None
    author_relation: Callable[[LearnedRelationAuthoringRequest], OntologyCandidateReceipt] | None = None
    author_subtype: Callable[[LearnedEntitySubtypeAuthoringRequest], OntologyCandidateReceipt] | None = None
    retry_refresh: Callable[[], bool] | None = None


class AuthenticatedSourceRuntime:
    """Non-Hermes composition root with a host-owned ingress issuer."""

    def __init__(
        self,
        *,
        adapter: AuthenticatedSourceAdapter,
        issue_ingress: Callable[[AuthenticatedSourceSubmission], AuthenticatedHostIngress],
        learned_ontology: AuthenticatedSourceLearnedOntologyBinding | None = None,
        catalog_read: CatalogReadBinding | None = None,
        bound_user_id: str | None = None,
    ) -> None:
        self._adapter = adapter
        self._issue_ingress = issue_ingress
        self._learned_ontology = learned_ontology
        self._catalog_read = catalog_read
        self._bound_user_id = bound_user_id

    def submit(self, submission: AuthenticatedSourceSubmission) -> ProviderSyncResult:
        ingress = self._issue_ingress(submission)
        if not isinstance(ingress, AuthenticatedHostIngress):
            raise TypeError("authenticated source host returned invalid ingress")
        if self._bound_user_id is not None:
            submission = submission.model_copy(update={"user_id": self._bound_user_id})
        return self._adapter.submit(
            submission,
            authenticated_host_ingress=ingress,
        )

    def activate_learned_candidate(self, proposal_id: str) -> object:
        """Ask the verified owner binding to select an evaluated candidate."""
        if self._learned_ontology is None:
            raise RuntimeError("learned ontology activation is unavailable")
        return self._learned_ontology.activate_candidate(proposal_id)

    def approve_learned_candidate(self, proposal_id: str) -> OntologyCandidateReceipt:
        """Record the signed-in owner's decision before activation."""
        if self._learned_ontology is None:
            raise RuntimeError("learned ontology approval is unavailable")
        return self._learned_ontology.approve_candidate(proposal_id)

    def review_learned_candidate(self, proposal_id: str) -> OntologyCandidateReview:
        if self._learned_ontology is None or self._learned_ontology.review_candidate is None:
            raise RuntimeError("learned ontology review is unavailable")
        return self._learned_ontology.review_candidate(proposal_id)

    def reject_learned_candidate(self, proposal_id: str) -> Literal["rejected"]:
        if self._learned_ontology is None or self._learned_ontology.reject_candidate is None:
            raise RuntimeError("learned ontology rejection is unavailable")
        return self._learned_ontology.reject_candidate(proposal_id)

    def select_prior_learned_version(self, target_version_digest: str) -> object:
        if self._learned_ontology is None or self._learned_ontology.select_prior_version is None:
            raise RuntimeError("learned ontology rollback is unavailable")
        return self._learned_ontology.select_prior_version(target_version_digest)

    def author_learned_relation(self, request: LearnedRelationAuthoringRequest) -> OntologyCandidateReceipt:
        binding = self._learned_ontology
        if binding is None or binding.author_relation is None:
            raise RuntimeError("learned relation authoring is unavailable")
        return binding.author_relation(request)

    def author_learned_entity_subtype(
        self, request: LearnedEntitySubtypeAuthoringRequest,
    ) -> OntologyCandidateReceipt:
        binding = self._learned_ontology
        if binding is None or binding.author_subtype is None:
            raise RuntimeError("learned entity subtype authoring is unavailable")
        return binding.author_subtype(request)

    def prepare_learned_rebase(self) -> OntologyCandidateReceipt:
        if self._learned_ontology is None or self._learned_ontology.prepare_rebase is None:
            raise RuntimeError("learned ontology rebase is unavailable")
        return self._learned_ontology.prepare_rebase()

    def retry_learned_catalog_refresh(self) -> bool:
        if self._learned_ontology is None or self._learned_ontology.retry_refresh is None:
            raise RuntimeError("learned ontology refresh is unavailable")
        return self._learned_ontology.retry_refresh()

    def lookup_learned_ontology_status(self) -> object:
        """Return source-text-free learner status from the installed root."""
        if self._learned_ontology is None:
            return {"status": "unavailable"}
        return self._learned_ontology.status()

    def get_read_tool_schemas(self) -> list[dict[str, object]]:
        return catalog_read_tool_schemas() if self._catalog_read is not None and self._catalog_read.configured else []

    def handle_read_tool_call(self, tool_name: str, arguments: object) -> dict[str, object]:
        if self._catalog_read is None:
            raise ValueError("Memorii catalog read tools are unavailable")
        return dispatch_catalog_read(self._catalog_read, tool_name, arguments)

    def browse_catalog(self, request: object) -> CatalogBrowseResponse:
        if self._catalog_read is None:
            return CatalogBrowseResponse.model_validate({"status": "unavailable"})
        return self._catalog_read.browse_catalog(request)

    def inspect_catalog_relation(self, request: object) -> CatalogRelationInspectionResponse:
        if self._catalog_read is None:
            return CatalogRelationInspectionResponse.model_validate({"status": "unavailable"})
        return self._catalog_read.inspect_catalog_relation(request)

    def diagnose_structured_recall(self, request: object) -> StructuredRecallDiagnosisResponse:
        if self._catalog_read is None:
            return StructuredRecallDiagnosisResponse.model_validate({"status": "unavailable"})
        return self._catalog_read.diagnose_structured_recall(request)

    def read_structured_facts(
        self, request: StructuredFactReadRequest,
    ) -> StructuredFactReadResponse:
        """Release facts only through the factory-issued protected reader."""
        if self._learned_ontology is None:
            return StructuredFactReadResponse(status="unavailable")
        return self._learned_ontology.read_structured_facts(request)

    def close(self) -> None:
        """Release resources owned by the installed learned runtime."""
        learned = self._learned_ontology
        self._learned_ontology = None
        self._catalog_read = None
        if learned is not None and learned.close is not None:
            learned.close()


def build_authenticated_source_runtime(
    *,
    issue_ingress: Callable[
        [AuthenticatedSourceSubmission], AuthenticatedHostIngress
    ],
    verified_production_host_authority: VerifiedProductionHostAuthority | None = None,
    provider_service: ProviderMemoryService | None = None,
    memory_plane: MemoryPlaneService | None = None,
    revoked_view: RevokedIdentityServingGate | None = None,
    now_provider: Callable[[], datetime] | None = None,
    verified_capability_monitoring_authorities: tuple[
        VerifiedCapabilityMonitoringAuthority, ...
    ] = (),
    learned_ontology: AuthenticatedSourceLearnedOntologyBinding | None = None,
    catalog_read: CatalogReadBinding | None = None,
    bound_user_id: str | None = None,
) -> AuthenticatedSourceRuntime:
    """Build the public non-Hermes source root from verified host authority."""

    if provider_service is not None:
        if memory_plane is not None or verified_production_host_authority is not None:
            raise ValueError("authenticated source runtime service composition is ambiguous")
        service = provider_service
    else:
        if verified_production_host_authority is None:
            raise ValueError("authenticated source runtime requires verified host authority")
        if revoked_view is None:
            raise ValueError(
                "revoked_view is required: derive it from the installation"
                " control root (RefreshingRevokedIdentityView) or state an"
                " explicit empty view for ephemeral planes"
            )
        service = build_provider_memory_service_from_env(
            memory_plane=memory_plane,
            revoked_view=revoked_view,
            verified_production_host_authority=verified_production_host_authority,
            verified_capability_monitoring_authorities=(
                verified_capability_monitoring_authorities
            ),
            now_provider=now_provider,
        )
    return AuthenticatedSourceRuntime(
        adapter=AuthenticatedSourceAdapter(service),
        issue_ingress=issue_ingress,
        learned_ontology=learned_ontology,
        catalog_read=catalog_read,
        bound_user_id=bound_user_id,
    )


__all__ = [
    "AuthenticatedSourceAdapter",
    "AuthenticatedSourceLearnedOntologyBinding",
    "AuthenticatedSourceRuntime",
    "AuthenticatedSourceSubmission",
    "build_authenticated_source_runtime",
]
