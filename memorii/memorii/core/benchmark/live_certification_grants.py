"""Signed machine authority for one isolated live certification scenario."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from typing import Annotated, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from memorii.core.benchmark.directory_checkpoint_transport import DirectoryCheckpointEgressSource
from memorii.core.benchmark.memory_evolution_runtime.native_session import (
    NativeActionDelivery,
    NativeContinuationAccess,
    NativeSessionAccess,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointReadRequest,
    RuntimeObservation,
    RuntimeScenarioInputs,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureArchiveEntry,
    DirectoryFixtureSource,
)
from memorii.core.memory_evolution.atomic_store import DetachedSemanticObservationAuthority
from memorii.core.memory_evolution.deployment_authorization import DeploymentAuthorizationSigner
from memorii.core.memory_evolution.directory_source import (
    HostOwnershipIntakeAuthority,
    OwnershipSourceProof,
    OwnershipSubjectV1,
)
from memorii.core.memory_evolution.graph_observation_contracts import GraphObservationCohortSelector
from memorii.core.memory_evolution.graph_observation_public_contracts import GraphObservationRequest
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedIngressContext,
    AuthenticatedIngressContextResolver,
    DeliveryIdentity,
    encode_typed_value,
)
from memorii.core.memory_evolution.models import MemoryScope
from memorii.core.memory_evolution.source_admission import step_one_source_digest
from memorii.core.memory_evolution.source_governance import semantic_required_outcome_scopes_for_retained_source
from memorii.core.provider.service import OwnershipEvidenceReadIngress, ProviderMemoryService
from memorii.core.semantic_ingestion.catalog_authority import ResolvedStructuredSubmissionAuthority
from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.egress import verify_current_egress
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatch

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Index = Annotated[int, Field(ge=0)]
_Model = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}$")]
_GRANT_DOMAIN = b"memorii.benchmark.live-certification.scenario-grant.v1\0"
_VERIFICATION = object()


class CertificationScenarioGrantBody(BaseModel):
    """Coordinates an independently configured machine issuer is allowed to sign."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    schema_version: Literal[1] = 1
    seed: int
    replicate: _Index
    scenario_index: _Index
    partition: str = Field(min_length=1)
    visible_inputs_digest: _Digest
    ports_digest: _Digest
    execution_identity_digest: _Digest
    extraction_model: _Model
    extraction_model_release_sha256: _Digest
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    query_model: _Model | None = None
    query_checkpoint_indices: tuple[_Index, ...] = ()

    @model_validator(mode="after")
    def _validate_authority(self) -> CertificationScenarioGrantBody:
        if not _is_utc(self.issued_at) or not _is_utc(self.expires_at) or self.issued_at >= self.expires_at:
            raise ValueError("scenario grant requires a positive UTC validity window")
        indices = self.query_checkpoint_indices
        if (self.query_model is None) != (not indices) or indices != tuple(sorted(set(indices))):
            raise ValueError("scenario grant requires exact, ordered query coordinates and model")
        return self

    def signed_bytes(self) -> bytes:
        return _GRANT_DOMAIN + encode_typed_value(self.model_dump(mode="python"))


class SignedCertificationScenarioGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    body: CertificationScenarioGrantBody
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")


@dataclass(frozen=True)
class CertificationSourceGrant:
    position: int
    proof: OwnershipSourceProof
    ingress: AuthenticatedHostIngress


@dataclass(frozen=True)
class CertificationActionGrant:
    position: int
    delivery: NativeActionDelivery


@dataclass(frozen=True)
class CertificationOwnershipGrant:
    checkpoint_index: int
    subject: OwnershipSubjectV1
    access: OwnershipEvidenceReadIngress


@dataclass(frozen=True)
class CertificationContinuationGrant:
    checkpoint_index: int
    access: NativeContinuationAccess


@dataclass(frozen=True)
class CertificationGraphGrant:
    scope: MemoryScope
    ingress: AuthenticatedHostIngress
    source_positions: tuple[int, ...]
    page_size: int


@dataclass(frozen=True)
class CertificationScenarioPorts:
    """Current host capabilities tied to one signed scenario grant projection."""

    sources: tuple[CertificationSourceGrant, ...]
    actions: tuple[CertificationActionGrant, ...] = ()
    ownership: tuple[CertificationOwnershipGrant, ...] = ()
    continuations: tuple[CertificationContinuationGrant, ...] = ()
    graph: tuple[CertificationGraphGrant, ...] = ()
    egress_sources: tuple[DirectoryCheckpointEgressSource, ...] = ()
    structured_grants: tuple[ResolvedStructuredSubmissionAuthority, ...] = ()
    authorize_query_egress: Callable[[RuntimeCheckpointReadRequest, str], bool] | None = None


def certification_visible_digest(entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs) -> str:
    """Commit the exact visible inputs with their signed fixture declaration."""
    return contract_digest(b"memorii.benchmark.live-certification.visible-inputs.v1", (
        entry, tuple(asdict(row) for row in visible.observations), tuple(asdict(row) for row in visible.checkpoints),
    ))


def _ingress_binding(ingress: AuthenticatedHostIngress) -> tuple[object, ...]:
    handles = (ingress.principal_handle, ingress.session_handle)
    if any(not isinstance(value, (str, bytes)) or not value for value in handles):
        raise ValueError("scenario grants require stable authenticated host handles")
    return ingress.provider_identity, *handles, ingress.received_at


def _ownership_binding(row: CertificationOwnershipGrant) -> tuple[object, ...]:
    request = row.access.host_read_request
    # The provider resolves the process-local handle against these signed coordinates.
    return (
        row.checkpoint_index, row.subject, _ingress_binding(row.access.authenticated_host_ingress),
        request.task_id, request.state_id, request.installation_partition_id, request.session_id,
        request.authenticated, request.fact_scope,
    )


def _scope_coordinates(scopes: Iterable[MemoryScope]) -> frozenset[tuple[int, str]]:
    return frozenset((axis, value) for scope in scopes for axis, value in enumerate(scope.identity) if value is not None)


def certification_ports_digest(ports: CertificationScenarioPorts) -> str:
    """Commit scope, delivery and egress bindings without serializing runtime objects."""
    return contract_digest(b"memorii.benchmark.live-certification.scenario-ports.v1", (
        tuple((row.position, row.proof.receipt_digest(), _ingress_binding(row.ingress)) for row in ports.sources),
        tuple((row.position, row.delivery.delivery, row.delivery.task_id, _ingress_binding(row.delivery.ingress))
              for row in ports.actions),
        tuple(_ownership_binding(row) for row in ports.ownership),
        tuple((row.checkpoint_index, row.access.task_scope, _ingress_binding(row.access.ingress))
              for row in ports.continuations),
        tuple((row.scope, _ingress_binding(row.ingress), row.source_positions, row.page_size) for row in ports.graph),
        tuple((row.binding, row.original_bytes, row.delivery_principal_binding_digest) for row in ports.egress_sources),
        ports.structured_grants,
    ))


@dataclass(frozen=True)
class VerifiedCertificationScenario:
    body: CertificationScenarioGrantBody
    entry: DirectoryFixtureArchiveEntry
    visible: RuntimeScenarioInputs
    ports: CertificationScenarioPorts
    _source_ids: dict[int, str] = field(repr=False)
    _verification: object = field(repr=False)

    def __post_init__(self) -> None:
        if self._verification is not _VERIFICATION:
            raise ValueError("scenario grant has not been verified")

    @property
    def egress_sources(self) -> tuple[DirectoryCheckpointEgressSource, ...]:
        return self.ports.egress_sources

    def is_current(self, now: datetime) -> bool:
        return _is_utc(now) and self.body.issued_at <= now < self.body.expires_at

    def verify_source_enrollment(
        self, *, authority: HostOwnershipIntakeAuthority, ingress: AuthenticatedIngressContextResolver, now: datetime,
    ) -> None:
        """Join the machine's signed projection to current production source authority."""
        if not self.is_current(now):
            raise ValueError("scenario grant is no longer current")
        contexts: dict[str, AuthenticatedIngressContext] = {}
        for row in self.ports.sources:
            context = ingress.resolve(row.ingress, now)
            authority.source_verifier.verify(
                proof=row.proof, original_bytes=self.visible.observations[row.position].text.encode("utf-8"),
                ingress=context, server_time=now,
            )
            contexts[self._source_ids[row.position]] = context
        graph_scopes = {position: row.scope for row in self.ports.graph for position in row.source_positions}
        continuation_scopes = tuple(_scope_coordinates((row.access.task_scope,)) for row in self.ports.continuations)
        for row in self.ports.actions:
            context = ingress.resolve(row.delivery.ingress, now)
            scopes = context.required_outcome_scopes.scopes
            if (
                row.delivery.delivery.delivery_principal_binding_digest != context.delivery_principal_binding.binding_digest
                or f"task:{row.delivery.task_id}" not in scopes
                or not set(scopes).issubset(context.current_authorized_scopes.scopes)
            ):
                raise ValueError("scenario action does not have current production task authority")
            required = semantic_required_outcome_scopes_for_retained_source(context.required_outcome_scopes)
            if required is None or any(
                not graph_scopes[row.position].can_read(scope) for scope in required.scopes
            ):
                raise ValueError("scenario graph scope does not cover the retained action")
            required_coordinates = _scope_coordinates(required.scopes)
            if any(scope != required_coordinates for scope in continuation_scopes):
                raise ValueError("scenario continuation scope differs from the retained action")
            contexts[self._source_ids[row.position]] = context
        for egress in self.egress_sources:
            context = contexts[egress.binding.source_id]
            governance = context.semantic_egress_governance
            binding = egress.binding
            if (
                governance is None
                or context.delivery_principal_binding.tenant_partition_id != binding.tenant_id
                or any(getattr(binding, field) != value for field, value in governance.model_dump(mode="python").items())
                or verify_current_egress(authority.egress_policy, binding=binding, at=now) is None
            ):
                raise ValueError("scenario egress does not have current production authority")

    def bind_access(
        self, *, provider: ProviderMemoryService, extraction_attempts: Callable[[], tuple[ProjectAssertionDispatch, ...]],
        now_provider: Callable[[], datetime], authorization_is_current: Callable[[], bool],
    ) -> NativeSessionAccess:
        """Open native callbacks that only use authorized, unaltered scenario inputs."""
        fixture = self.entry.inputs
        directory = fixture.invocation().source
        sources = {row.position: row for row in self.ports.sources}
        actions = {row.position: row.delivery for row in self.ports.actions}
        ownership = {(row.checkpoint_index, row.subject.binding_digest()): row.access for row in self.ports.ownership}
        continuations = {
            row.checkpoint_index: replace(row.access, task_scope=row.access.task_scope.model_copy(deep=True))
            for row in self.ports.continuations
        }
        graph = tuple((replace(row, scope=row.scope.model_copy(deep=True)),
                       frozenset(self._source_ids[position] for position in row.source_positions)) for row in self.ports.graph)

        def current() -> bool:
            return self.is_current(now_provider()) and authorization_is_current()

        def require_current() -> None:
            if not current():
                raise ValueError("scenario grant is no longer current")

        def observation_bytes(position: int) -> bytes:
            return self.visible.observations[position].text.encode("utf-8")

        def observe_source(source: DirectoryFixtureSource, raw: bytes) -> tuple[OwnershipSourceProof, AuthenticatedHostIngress]:
            require_current()
            position = source.observation_index
            row = sources.get(position)
            if (
                row is None or source != fixture.source_at(position, self.visible.observations[position])
                or raw != observation_bytes(position)
            ):
                raise ValueError("scenario source is outside its signed grant")
            return row.proof, row.ingress

        def directory_connector(subject_reference: str) -> bytes:
            require_current()
            if subject_reference != directory.external_subject_reference:
                raise ValueError("directory subject is outside the signed scenario")
            return observation_bytes(directory.observation_index)

        def admit_action(position: int, observation: RuntimeObservation) -> NativeActionDelivery | None:
            require_current()
            if not 0 <= position < len(self.visible.observations) or self.visible.observations[position] != observation:
                raise ValueError("scenario action input differs from its signed observation")
            return actions.get(position)

        def checkpoint_index(request: RuntimeCheckpointReadRequest) -> int | None:
            index = request.checkpoint_index
            if type(index) is not int or not 0 <= index < len(self.visible.checkpoints) or request != self.visible.checkpoints[index]:
                return None
            return index

        def checkpoint(request: RuntimeCheckpointReadRequest) -> int:
            require_current()
            index = checkpoint_index(request)
            if index is None:
                raise ValueError("checkpoint differs from its signed query or scope")
            return index

        def ownership_access(request: RuntimeCheckpointReadRequest, subject: OwnershipSubjectV1) -> OwnershipEvidenceReadIngress | None:
            return ownership.get((checkpoint(request), subject.binding_digest()))

        def continuation_access(request: RuntimeCheckpointReadRequest) -> NativeContinuationAccess | None:
            return continuations.get(checkpoint(request))

        def authorize_query_egress(request: RuntimeCheckpointReadRequest, model: str) -> bool:
            if not current() or model != self.body.query_model:
                return False
            if checkpoint_index(request) not in self.body.query_checkpoint_indices:
                return False
            authorize = self.ports.authorize_query_egress
            return authorize is not None and authorize(request, model) is True and current()

        def graph_requests(source_ids: tuple[str, ...], authority: DetachedSemanticObservationAuthority) -> tuple[
            tuple[AuthenticatedHostIngress, GraphObservationRequest], ...
        ]:
            require_current()
            requested = frozenset(source_ids)
            if not requested or len(requested) != len(source_ids) or not requested.issubset(self._source_ids.values()):
                raise ValueError("scenario graph source lies outside signed grants")
            now = now_provider()
            return tuple((row.ingress, GraphObservationRequest(
                scope_constraint=row.scope.model_copy(deep=True), cohort_selector=GraphObservationCohortSelector(
                    seed_source_ids=tuple(sorted(selected)), seed_operation_ids=(), include_referenced_boundary_entities=True,
                ), view="current", expected_graph_revision=authority.graph.graph_revision,
                expected_observation_revision=authority.observation.head.observation_revision,
                valid_at=None, system_as_of=now, total_page_size=row.page_size, cursor=None,
            )) for row, allowed in graph if (selected := allowed & requested))

        require_current()
        if self.body.ports_digest != certification_ports_digest(self.ports):
            raise ValueError("scenario ports changed after grant verification")
        return NativeSessionAccess(
            provider=provider, fixture=fixture, observe_source=observe_source, directory_connector=directory_connector,
            admit_action=admit_action, graph_requests=graph_requests, ownership_access=ownership_access,
            continuation_access=continuation_access, extraction_attempts=extraction_attempts,
            authorize_query_egress=authorize_query_egress, require_current_grant=require_current,
        )


def verify_scenario_grant(
    grant: SignedCertificationScenarioGrant, *, key: Ed25519PublicKey, ports: CertificationScenarioPorts,
    seed: int, replicate: int, index: int, entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs,
    execution_identity_digest: str, extraction_model: str, extraction_model_release_sha256: str, now: datetime,
) -> VerifiedCertificationScenario:
    """Authenticate and correlate the complete applicable grant before opening storage."""
    grant = SignedCertificationScenarioGrant.model_validate(grant.model_dump(mode="python"))
    body = grant.body
    try:
        key.verify(bytes.fromhex(grant.signature), body.signed_bytes())
    except InvalidSignature as error:
        raise ValueError("scenario grant signature is invalid") from error
    if (
        (body.seed, body.replicate, body.scenario_index, body.partition) != (seed, replicate, index, entry.inputs.partition)
        or (body.execution_identity_digest, body.extraction_model, body.extraction_model_release_sha256)
        != (execution_identity_digest, extraction_model, extraction_model_release_sha256)
        or not _is_utc(now) or not body.issued_at <= now < body.expires_at
        or body.visible_inputs_digest != certification_visible_digest(entry, visible)
        or body.ports_digest != certification_ports_digest(ports)
    ):
        raise ValueError("scenario grant does not match the current verified scenario and model")
    if entry.receipt is None or entry.receipt.invocation != entry.inputs.invocation():
        raise ValueError("scenario grant requires the enrolled directory invocation receipt")
    return VerifiedCertificationScenario(body, entry, visible, ports, _verify_ports(body, entry, visible, ports), _VERIFICATION)


def issue_scenario_grant(
    *, signer: DeploymentAuthorizationSigner, verification_key: Ed25519PublicKey,
    fixture_key: Ed25519PublicKey, source_authority: HostOwnershipIntakeAuthority,
    ingress: AuthenticatedIngressContextResolver, entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs,
    ports: CertificationScenarioPorts, seed: int, replicate: int, index: int, execution_identity_digest: str,
    extraction_model: str, extraction_model_release_sha256: str, issued_at: datetime, expires_at: datetime,
    query_model: str | None = None, query_checkpoint_indices: tuple[int, ...] = (),
) -> SignedCertificationScenarioGrant:
    """Issue one public grant on the release machine using its protected signer."""
    invocation = entry.inputs.invocation()
    position = invocation.source.observation_index
    if entry.receipt is None:
        raise ValueError("scenario issuance requires the enrolled directory invocation receipt")
    entry.receipt.verify(
        enrollment_key=fixture_key, expected=invocation, observation=_observation_at(visible, position),
        observation_index=position,
    )
    if (source_authority.extraction_model, source_authority.extraction_model_release_sha256) != (
        extraction_model, extraction_model_release_sha256,
    ):
        raise ValueError("scenario issuance model differs from the enrolled source authority")
    body = CertificationScenarioGrantBody(
        seed=seed, replicate=replicate, scenario_index=index, partition=entry.inputs.partition,
        visible_inputs_digest=certification_visible_digest(entry, visible), ports_digest=certification_ports_digest(ports),
        execution_identity_digest=execution_identity_digest, extraction_model=extraction_model,
        extraction_model_release_sha256=extraction_model_release_sha256, issued_at=issued_at, expires_at=expires_at,
        query_model=query_model, query_checkpoint_indices=query_checkpoint_indices,
    )
    source_ids = _verify_ports(body, entry, visible, ports)
    scenario = VerifiedCertificationScenario(body, entry, visible, ports, source_ids, _VERIFICATION)
    scenario.verify_source_enrollment(authority=source_authority, ingress=ingress, now=issued_at)
    preimage = body.signed_bytes()
    grant = SignedCertificationScenarioGrant(body=body, signature=signer.sign(preimage))
    try:
        verification_key.verify(bytes.fromhex(grant.signature), preimage)
    except InvalidSignature as error:
        raise ValueError("scenario issuer signer differs from its enrolled verification key") from error
    return grant


def _verify_ports(
    body: CertificationScenarioGrantBody, entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs,
    ports: CertificationScenarioPorts,
) -> dict[int, str]:
    from memorii.core.benchmark.directory_checkpoint import verify_fixture_delivery

    source_ids: dict[int, str] = {}
    deliveries: dict[str, tuple[DeliveryIdentity, RuntimeObservation]] = {}

    def add(position: int, delivery: DeliveryIdentity, observation: RuntimeObservation) -> None:
        source_id = f"semantic_ingestion:source:{delivery.delivery_key_digest}"
        if position in source_ids or source_id in deliveries:
            raise ValueError("scenario grant repeats a source position or delivery")
        source_ids[position] = source_id
        deliveries[source_id] = (delivery, observation)

    fixture = entry.inputs
    if {row.position for row in ports.sources} != {source.observation_index for source in fixture.sources}:
        raise ValueError("scenario grants do not cover exactly the directory fixture sources")
    for row in ports.sources:
        observation = _observation_at(visible, row.position)
        declaration = fixture.source_at(row.position, observation)
        if declaration is None or row.proof.subject.subject.task_id != observation.task_id:
            raise ValueError("scenario source grant differs from the authored source scope")
        verify_fixture_delivery(declaration, row.proof)
        add(row.position, row.proof.delivery_identity, observation)
    for row in ports.actions:
        observation = _observation_at(visible, row.position)
        if (
            (observation.source_type, observation.modality) != ("user", "assertion")
            or row.delivery.task_id != fixture.execution_task_id()
            or row.delivery.delivery.normalized_delivery_id.value != fixture.action_delivery_reference(row.position)
        ):
            raise ValueError("scenario action grant differs from its authored delivery")
        add(row.position, row.delivery.delivery, observation)

    _verify_read_ports(body, entry, visible, ports, source_ids)
    visited_egress: set[str] = set()
    for row in ports.egress_sources:
        binding = row.binding
        matched = deliveries.get(binding.source_id)
        if matched is None or binding.source_id in visited_egress:
            raise ValueError("scenario egress grant is outside its authorized deliveries")
        delivery, observation = matched
        if (
            row.original_bytes != observation.text.encode("utf-8")
            or row.delivery_principal_binding_digest != delivery.delivery_principal_binding_digest
            or binding.model != body.extraction_model
            or binding.source_digest != step_one_source_digest(
                source_id=binding.source_id, delivery_key_digest=delivery.delivery_key_digest, original_text=observation.text,
            )
        ):
            raise ValueError("scenario egress grant differs from the exact signed source and model")
        visited_egress.add(binding.source_id)
    return source_ids


def _verify_read_ports(
    body: CertificationScenarioGrantBody, entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs,
    ports: CertificationScenarioPorts, source_ids: dict[int, str],
) -> None:
    checkpoint_count = len(visible.checkpoints)
    if (
        tuple(item.checkpoint_index for item in visible.checkpoints) != tuple(range(checkpoint_count))
        or any(index >= checkpoint_count for index in body.query_checkpoint_indices)
        or bool(body.query_checkpoint_indices) != (ports.authorize_query_egress is not None)
    ):
        raise ValueError("scenario query grants differ from their authored checkpoint coordinates")
    graph_positions = [position for row in ports.graph for position in row.source_positions]
    if (
        len(graph_positions) != len(set(graph_positions)) or set(graph_positions) != set(source_ids)
        or any(type(row.page_size) is not int or row.page_size <= 0 or not row.source_positions for row in ports.graph)
    ):
        raise ValueError("scenario graph grants must assign every delivery exactly one scope")
    subjects = {row.proof.subject.subject.binding_digest() for row in ports.sources}
    ownership = {(row.checkpoint_index, row.subject.binding_digest()) for row in ports.ownership}
    if len(ownership) != len(ports.ownership) or any(
        not 0 <= row.checkpoint_index < checkpoint_count or row.subject.binding_digest() not in subjects
        or row.subject.task_id != visible.checkpoints[row.checkpoint_index].task_id
        or row.subject.fact_scope != row.access.host_read_request.fact_scope
        or row.subject.tenant_partition_id != row.access.host_read_request.installation_partition_id
        for row in ports.ownership
    ):
        raise ValueError("scenario ownership grant differs from its signed subject and scope")
    structured_scopes = {(grant.authenticated, grant.fact_grant.fact_scope) for grant in ports.structured_grants}
    if any((row.access.host_read_request.authenticated, row.subject.fact_scope) not in structured_scopes for row in ports.ownership):
        raise ValueError("scenario ownership access lacks its signed structured fact authority")
    continuation = {row.checkpoint_index for row in ports.continuations}
    task_id = entry.inputs.execution_task_id()
    if len(continuation) != len(ports.continuations) or any(
        not 0 <= row.checkpoint_index < checkpoint_count or row.access.task_scope.task_id != task_id
        or visible.checkpoints[row.checkpoint_index].task_id not in (None, task_id)
        for row in ports.continuations
    ):
        raise ValueError("scenario continuation grant differs from its authored task")


def _observation_at(visible: RuntimeScenarioInputs, position: int) -> RuntimeObservation:
    if type(position) is not int or not 0 <= position < len(visible.observations):
        raise ValueError("scenario grant source position lies outside the authored observations")
    return visible.observations[position]


def _is_utc(value: datetime) -> bool:
    return value.tzinfo is not None and value.utcoffset() == UTC.utcoffset(value)
