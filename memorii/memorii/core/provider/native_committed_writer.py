"""Owner-authorized, local-only submission of a native fact or correction."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import TYPE_CHECKING

from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.native_memory_authority import NativeMemoryAuthority
from memorii.core.harness_state.native_processing_authority import NativeProcessingAuthority, NativeProcessingGrant
from memorii.core.harness_state.native_sources import native_source_ingress
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedIngressContext,
    AuthenticatedIngressResolutionError,
    encode_typed_value,
)
from memorii.core.memory_evolution.observation_activation_configuration import (
    ObservationActivationTargetConfigurationError,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.provider.factory import build_provider_memory_service_from_env
from memorii.core.provider.ingestion import (
    ProviderIngestionCoordinator,
    StructuredFactSubmissionRequest,
    StructuredFactSubmissionResponse,
)
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.catalog_authority import (
    ResolvedStructuredSubmissionAuthority,
    StructuredSubmissionAuthorityRequest,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphTerminalReloadV3,
    ProviderSemanticProposal,
    VerbatimTextArtifactMappingProof,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    CurrentBootstrapV3AuthorityError,
    CurrentReleaseBootstrapV3HostMaterialBuilder,
    native_local_bootstrap_authorization,
)
from memorii.core.semantic_ingestion.native_project_assertions import (
    NATIVE_PROJECT_ASSERTION_PARSER,
    propose_native_project_assertion,
)
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.harness_state.native_memory_authority import NativeMemoryDeployment
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.service import StorageAdministrationService


class NativeStructuredWriteError(ValueError):
    """The exact native source, writer authority, or commit witness is unavailable."""


@dataclass(frozen=True)
class NativeStructuredCommit:
    response: StructuredFactSubmissionResponse
    projection_ids: tuple[str, ...] = ()


class _ExactNativeSubmissionAuthority:
    """One verified ingress and its exact, separately issued grant coordinates."""

    def __init__(
        self, *, ingress: AuthenticatedIngressContext, authority: ResolvedStructuredSubmissionAuthority,
        authority_is_current: Callable[[], bool],
    ) -> None:
        self.ingress = ingress
        self.authority = authority
        self.authority_is_current = authority_is_current
        self.host_ingress = AuthenticatedHostIngress(
            provider_identity=ingress.delivery_principal_binding.provider_identity,
            principal_handle=object(), session_handle=object(), received_at=datetime.now(UTC),
        )
        self.request = StructuredSubmissionAuthorityRequest(
            authenticated=authority.authenticated,
            source_grant=authority.source_grant,
            fact_grant=authority.fact_grant,
            catalog_visibility_grant=authority.catalog_visibility_grant,
            expected_catalog_digest=authority.catalog.catalog_digest,
        )
        self.resolver_binding_digest = contract_digest(
            b"memorii.native-structured-submission-resolver.v1",
            {"ingress": ingress.model_dump(mode="python"), "request": self.request.model_dump(mode="python")},
        )

    def resolve(self, host_ingress: AuthenticatedHostIngress, server_time: datetime) -> AuthenticatedIngressContext:
        egress = self.ingress.semantic_egress_governance
        if (
            host_ingress is not self.host_ingress or server_time.utcoffset() is None
            or egress is None or egress.provider != "local" or egress.model != "none"
            or not self.authority_is_current()
        ):
            raise AuthenticatedIngressResolutionError("native structured source authority is unavailable")
        return self.ingress

    def resolve_submission_authority(
        self, *, authenticated_ingress: AuthenticatedIngressContext, request: StructuredSubmissionAuthorityRequest,
    ) -> ResolvedStructuredSubmissionAuthority | None:
        if authenticated_ingress != self.ingress or request != self.request or not self.authority_is_current():
            return None
        return self.authority


def _native_writer(
    *, plane: MemoryPlaneService, revoked: RefreshingRevokedIdentityView, deployment: NativeMemoryDeployment,
    ingress: AuthenticatedIngressContext, authority_is_current: Callable[[], bool],
    live_recovery: LiveRecoveryAuthority | None = None,
) -> tuple[ProviderMemoryService, _ExactNativeSubmissionAuthority]:
    native_authorization = native_local_bootstrap_authorization(deployment)
    resolver = _ExactNativeSubmissionAuthority(
        ingress=ingress, authority=deployment.structured_submission_authority(ingress),
        authority_is_current=authority_is_current,
    )
    capability, verifier = CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(
        authorization=native_authorization, now=datetime.now(UTC), authenticated_ingress_resolver=resolver,
        structured_submission_authority_resolver=resolver, authorization_is_current=authority_is_current,
        native_writer_custody=live_recovery,
    )
    return build_provider_memory_service_from_env(
        memory_plane=plane, host_bootstrap_capability=capability, host_bootstrap_material_verifier=verifier,
        revoked_view=revoked, catalog_read_suppression_view=revoked.sample_snapshot,
    ), resolver


def initialize_native_structured_writer(
    *, administration: StorageAdministrationService, deployment: NativeMemoryDeployment,
    ingress: AuthenticatedIngressContext, authority_is_current: Callable[[], bool],
    validate_write_authority: Callable[[], None],
) -> None:
    """Activate the exact native writer before any source is eligible for processing."""
    administration.require_unregistered_recovery()
    revoked = RefreshingRevokedIdentityView(administration.installation_root / "control")

    def require_current_task() -> None:
        validate_write_authority()
        administration.require_unregistered_recovery()
        if revoked.is_revoked_task(deployment.task_id):
            raise NativeStructuredWriteError("native structured task is unavailable")

    plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(
        administration, administration.memory_plane_store(), validate_authority=require_current_task,
    ))
    service, resolver = _native_writer(
        plane=plane, revoked=revoked, deployment=deployment, ingress=ingress, authority_is_current=authority_is_current,
    )
    service.ensure_catalog_seed_genesis()
    # The activated ledger accepts exact retained operations, but its bootstrap
    # grant creation belongs to the predecessor manifest.
    service.provision_structured_submission_authority(authority=resolver.authority)
    service.activate_observation_ledger()


def submit_native_structured_fact(
    *, administration: StorageAdministrationService, deployment: NativeMemoryDeployment,
    ingress: AuthenticatedIngressContext, source_id: str, source_digest: str,
    authority_is_current: Callable[[], bool], validate_write_authority: Callable[[], None],
    proposal: ProviderSemanticProposal, evidence_quote: str, automatic: bool = False,
    live_recovery: LiveRecoveryAuthority | None = None, processing_grant: NativeProcessingGrant | None = None,
) -> NativeStructuredCommit:
    """Commit through the installed writer under the verified native owner boundary.

    The installed owner resolves a signed capture and current deployment before
    calling this function. Every publication rechecks both, under the existing
    publisher fence. The explicit typed proposal never uses a model transport.
    """
    if live_recovery is None:
        administration.require_unregistered_recovery()
        if processing_grant is not None:
            raise NativeStructuredWriteError("registered native processing grant has no live custody")
    elif (
        not automatic or type(processing_grant) is not NativeProcessingGrant
        or processing_grant.deployment != deployment or live_recovery.administration is not administration
        or not live_recovery.has_native_processing_writer or not live_recovery._holds_current_lease()
        or (
            not live_recovery.has_recovered_semantics
            and live_recovery._primary_native_source.get() != (source_id, source_digest)
        )
    ):
        raise NativeStructuredWriteError("registered native processing requires its exact active execution grant")
    if not authority_is_current():
        raise NativeStructuredWriteError("native structured write authority is unavailable")
    if (
        proposal.abstained or len(proposal.facts) + len(proposal.corrections) != 1
        or proposal.retractions or proposal.action_states or proposal.identity_operations
    ):
        raise NativeStructuredWriteError("native structured submission requires one fact or correction")
    operation_quotes = {evidence_quote}
    if proposal.corrections:
        correction = proposal.corrections[0]
        assertion = correction.assertion_quote
        operation_quotes.update((correction.corrected_fact.assertion_quote, correction.replacement_fact.assertion_quote))
    else:
        assertion = proposal.facts[0].assertion_quote
    if assertion != evidence_quote or any(
        not any(mention.mention_context_quote in quote for quote in operation_quotes)
        for mention in proposal.mentions
    ):
        raise NativeStructuredWriteError("native structured submission is outside its quoted evidence")
    revoked = RefreshingRevokedIdentityView(administration.installation_root / "control")

    def require_current_source() -> None:
        if live_recovery is None:
            administration.require_unregistered_recovery()
        else:
            assert processing_grant is not None
            state, publication = administration.current_publication_in_fence()
            command = NativeMemoryAuthority(administration)._resolve_command(
                IssuedCredential(principal=deployment.principal, credential_id=processing_grant.credential_id),
                deployment.task_id, state, publication,
            )
            current = NativeProcessingAuthority(administration, live_recovery=live_recovery).resolve_in_fence(
                command, deployment.task_id, state, publication,
            )
            if current != processing_grant or native_source_ingress(command, deployment.task_id) != ingress:
                raise NativeStructuredWriteError("registered native processing source authority changed")
        validate_write_authority()
        if revoked.is_revoked_task(deployment.task_id) or revoked.is_revoked_source(source_id) or revoked.is_revoked_record(source_id):
            raise NativeStructuredWriteError("native structured source is unavailable")

    if live_recovery is not None:
        with administration.publication_release_context(blocking=True):
            require_current_source()
    store = PublishedMemoryPlaneStore(
        administration, administration.memory_plane_store(), validate_authority=require_current_source,
        semantic_custody=live_recovery,
    )
    plane = MemoryPlaneService(record_store=store)
    source = plane.get_record(source_id)
    if (
        source is None or source.task_id != deployment.task_id or source.user_id != deployment.principal
        or source.agent_id != deployment.agent_id
        or ProviderIngestionCoordinator.retained_authenticated_ingress_from_record(
            source=source, source_digest=source_digest,
        ) != ingress
    ):
        raise NativeStructuredWriteError("native structured source does not match its sealed ingress")
    if live_recovery is not None and propose_native_project_assertion(source.text) != (proposal, evidence_quote):
        raise NativeStructuredWriteError("registered native proposal differs from the enrolled local producer")

    try:
        service, resolver = _native_writer(
            plane=plane, revoked=revoked, deployment=deployment, ingress=ingress, authority_is_current=authority_is_current,
            live_recovery=live_recovery,
        )
        if live_recovery is not None and live_recovery.has_recovered_semantics:
            store.bind_active_semantic_runtime(service._semantic_atomic_store)
        service.verify_retained_observation_ledger()
        prepared = service.load_retained_prepared_source(
            source_id=source_id, source_digest=source_digest, authenticated_host_ingress=resolver.host_ingress,
        )
    except (CurrentBootstrapV3AuthorityError, ObservationActivationTargetConfigurationError, PreplanningStoreError) as exc:
        raise NativeStructuredWriteError("native structured writer activation is unavailable") from exc
    if prepared is None:
        raise NativeStructuredWriteError("native structured source preparation is unavailable")
    matches = {}
    for span in prepared.sentence_spans:
        if not isinstance(span.text_mapping_proof, VerbatimTextArtifactMappingProof):
            continue
        quote = prepared.semantic_text[span.projection_span.start:span.projection_span.end]
        if quote in operation_quotes:
            if quote in matches:
                raise NativeStructuredWriteError("native structured source sentence is ambiguous")
            matches[quote] = span
    if set(matches) != operation_quotes:
        raise NativeStructuredWriteError("native structured source sentence is absent")
    source_spans = tuple(sorted(matches.values(), key=lambda span: span.reference_digest))
    raw = encode_typed_value({"source_quote": evidence_quote, "proposal": proposal.model_dump(mode="python")})
    response = service.submit_structured_fact(
        StructuredFactSubmissionRequest(
            source_id=source_id, source_digest=source_digest, authority_request=resolver.request,
            exact_source_spans=source_spans, raw_proposal_artifact=raw, raw_proposal_artifact_digest=sha256(raw).hexdigest(),
            protocol_version="memorii.native.structured-submission.v1",
            parser_version=(
                NATIVE_PROJECT_ASSERTION_PARSER if automatic else "memorii.native.retained-sentence.v1"
            ),
            proposal=proposal, proposal_bytes=encode_typed_value(proposal.model_dump(mode="python")),
        ),
        authenticated_host_ingress=resolver.host_ingress,
    )
    if response.status != "committed" or response.operation_id is None:
        return NativeStructuredCommit(response)
    if not authority_is_current():
        raise NativeStructuredWriteError("native structured write authority is unavailable")
    terminal = service._semantic_atomic_store.recover_retained_structured_terminal_by_operation(
        operation_id=response.operation_id, authority=resolver.authority,
    )
    if not isinstance(terminal, BootstrapGraphTerminalReloadV3):
        raise NativeStructuredWriteError("native structured terminal witness is unavailable")
    outcome = terminal.canonical_source_result.canonical_source_result
    if outcome.source_id != source_id or outcome.source_digest != source_digest:
        raise NativeStructuredWriteError("native structured terminal witness is substituted")
    projections = tuple(sorted(
        record.memory_id for record in plane.list_records(
            status=CommitStatus.COMMITTED, domains=[MemoryDomain.SEMANTIC], source_kind="memory_evolution",
        )
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        and record.content.get("source_id") == source_id and record.content.get("source_digest") == source_digest
        and record.visibility is MemoryRecordVisibility.RUNTIME_CONTEXT
        and record.task_id == deployment.task_id and record.user_id == deployment.principal
        and record.agent_id == deployment.agent_id and record.source_candidate_id in outcome.operation_ids
    ))
    if len(projections) != 1:
        raise NativeStructuredWriteError("native structured committed fact projection is unavailable or ambiguous")
    return NativeStructuredCommit(response, projections)
