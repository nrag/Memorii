"""Canonical user-context operations over separately authorized native observations."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from memorii.core.harness_state.consumer import ManagedSpoolEntry
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.native_source_release import native_source_release_coordinates
from memorii.core.harness_state.native_sources import NativeSourceRequest, resolve_enrolled_runtime_source
from memorii.core.harness_state.write_authority import (
    HostCommandAuthorityError,
    ManagedHostCommandAuthority,
    NativeSourceScope,
)
from memorii.core.memory_evolution.admission import (
    GovernedSourceAdmissionService,
    source_admission_index_record_id,
)
from memorii.core.memory_evolution.ingestion_contracts import DeliveryIdentity, OperationFenceBinding
from memorii.core.memory_evolution.models import EntityType
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import ReadOnlyMemoryPlaneSnapshotStore
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.persistence.runtime_api import RuntimeCommandError, operation_origin_namespace
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.provider.ingestion import ProviderIngestionCoordinator
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.scoped_context.service import record_is_current
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.revoked_identity_view import (
    RefreshingRevokedIdentityView,
    RevokedIdentityServingGate,
)
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.user_context import (
    ConfirmedPreferenceRequest,
    ConfirmedPreferenceSelection,
    PreferenceAccessPolicy,
    PreferenceDelegationRecord,
    PreferenceDelegationRepository,
    PreferenceHolderAuthority,
    PreferenceRecord,
    PreferenceService,
    PreferenceWriteRequest,
    preference_candidate_sentence,
    preference_confirmation_sentence,
)
from memorii.core.user_context.preferences import PreferenceTopicType
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority

NativePreferencePermission = Literal["preference_candidate", "preference_confirm", "preference_read"]

_Coordinate = Annotated[str, Field(min_length=1, max_length=512)]
_TopicId = Annotated[str, Field(min_length=1, max_length=256)]
_Key = Annotated[str, Field(min_length=1, max_length=96)]
_Value = Annotated[str, Field(min_length=1, max_length=512)]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_PreferenceId = Annotated[str, Field(pattern=r"^user-preference:[0-9a-f]{64}$")]
_TOPIC_TYPES = {
    "ProductService": EntityType.PRODUCT_SERVICE,
    "Asset": EntityType.ASSET,
    "Place": EntityType.PLACE,
}


class ResolvedNativePreferenceGrant(BaseModel):
    """One current grant resolved by the independent enrollment and delegation owner."""

    grant_id: _Coordinate
    grant_epoch: int = Field(ge=1)
    installation_id: _Coordinate
    repository_id: _Coordinate
    generation_id: _Coordinate
    task_id: _Coordinate
    source: NativeSourceScope
    principal: _Coordinate
    credential_id: _Coordinate
    agent_id: str = Field(min_length=1, max_length=128)
    holder_authority: PreferenceHolderAuthority
    permission: NativePreferencePermission
    expires_at: AwareDatetime

    model_config = ConfigDict(extra="forbid", frozen=True)


class NativePreferencePermissionResolver(Protocol):
    """Verify separately enrolled native preference scope on the caller's held fence."""

    def __call__(
        self,
        credential: IssuedCredential,
        task_id: str,
        source: NativeSourceScope,
        permission: NativePreferencePermission,
        state: InstallationControlState,
        publication: RuntimePublicationState,
    ) -> ResolvedNativePreferenceGrant: ...


class NativePreferenceTopicResolver(Protocol):
    """Verify one canonical active entity, type, alias and user-scoped fact binding."""

    def __call__(
        self,
        *,
        canonical_entity_id: str,
        asserted_type: str,
        normalized_alias_key: str,
        expected_fact_scope: str,
    ) -> bool: ...


class NativePreferenceCandidateRequest(NativeSourceRequest):
    canonical_topic_id: _TopicId
    topic_type: PreferenceTopicType
    topic_quote: str = Field(min_length=1, max_length=256)
    preference_key: _Key
    value: _Value
    evidence_start: int = Field(ge=0, lt=16384, strict=True)
    valid_until: AwareDatetime | None = None


class NativePreferenceConfirmationRequest(NativeSourceRequest):
    preference_id: _PreferenceId
    preference_key: _Key
    value: _Value
    assertion_source_digest: _Digest
    evidence_start: int = Field(ge=0, lt=16384, strict=True)


class NativePreferenceReadRequest(NativeSourceRequest):
    canonical_topic_id: _TopicId
    preference_key: _Key


class NativeConfirmedPreference(BaseModel):
    preference_id: _PreferenceId
    canonical_topic_id: _TopicId
    preference_key: _Key
    value: _Value
    assertion_source_id: _Coordinate
    confirmation_source_id: _Coordinate

    model_config = ConfigDict(extra="forbid", frozen=True)


@dataclass(frozen=True)
class NativePreferenceRead:
    """Internal witness to recheck at release. Send only the projected value."""

    authority: ResolvedNativePreferenceGrant
    selection: ConfirmedPreferenceSelection
    delegation: PreferenceDelegationRecord | None

    def present(self) -> NativeConfirmedPreference:
        record = self.selection.record
        return NativeConfirmedPreference(
            preference_id=record.preference_id,
            canonical_topic_id=record.canonical_topic_id,
            preference_key=record.preference_key,
            value=record.value,
            assertion_source_id=record.source_id,
            confirmation_source_id=self.selection.confirmation.evidence_source_id,
        )


def _denied() -> RuntimeCommandError:
    return RuntimeCommandError("denied: native preference authority or evidence is unavailable")


class NativePreferenceService:
    """Use canonical preference transitions with exact native intake and source authority."""

    def __init__(
        self,
        administration: StorageAdministrationService,
        *,
        resolve_permission: NativePreferencePermissionResolver,
        resolve_topic: NativePreferenceTopicResolver,
        custody_lease: Callable[[], AbstractContextManager[object]] | None = None,
        live_recovery: LiveRecoveryAuthority | None = None,
    ) -> None:
        if live_recovery is not None and (live_recovery.administration is not administration or custody_lease is not None):
            raise ValueError("native preference custody must match its installation")
        self._administration = administration
        self._resolve_permission = resolve_permission
        self._resolve_topic = resolve_topic
        self._custody_lease = custody_lease
        self._live_recovery = live_recovery
        self._revoked = RefreshingRevokedIdentityView(administration.installation_root / "control")

    def read_in_fence(
        self,
        credential: IssuedCredential,
        request: NativePreferenceReadRequest,
        state: InstallationControlState,
        publication: RuntimePublicationState,
        *,
        revoked: RevokedIdentityServingGate | None = None,
    ) -> NativePreferenceRead | None:
        """Read and revalidate the bounded witness under current publication and custody."""
        authority = self._permission(credential, request, "preference_read", state, publication)
        task = RuntimeStateRepository(self._administration.partition()).get_task(request.task_id)
        if task is None or task.principal != authority.principal:
            raise _denied()
        plane = self._plane()
        owner = self._preference_owner(plane, authority, self._topic_matches)
        gate = self._revoked if revoked is None else revoked
        if gate.is_revoked_task(request.task_id) or gate.is_revoked_entity(request.canonical_topic_id):
            return None
        delegation = self._require_holder_access(plane, authority, gate)
        selected = owner.select_confirmed(
            ConfirmedPreferenceRequest(
                holder_user_id=authority.holder_authority.holder_user_id,
                agent_id=authority.agent_id,
                canonical_topic_id=request.canonical_topic_id,
                preference_key=request.preference_key,
            ),
            verify_evidence=lambda evidence: self._verify_selection(
                plane, evidence, request.task_id, publication, gate
            ),
            legacy_head_exists=self._legacy_head_exists,
        )
        return None if selected is None else NativePreferenceRead(authority, selected, delegation)

    def _legacy_head_exists(self, memory_id: str) -> bool:
        # An existence probe does not decode the legacy head's candidate list.
        with self._administration.partition().transaction(write=False) as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM memory_current_records WHERE memory_id = ?",
                    (memory_id,),
                ).fetchone()
                is not None
            )

    def create_candidate(
        self,
        credential: IssuedCredential,
        entry: ManagedSpoolEntry,
        request: NativePreferenceCandidateRequest,
    ) -> PreferenceRecord | None:
        with self._lease():
            plane = self._plane()

            def prepare(
                state: InstallationControlState,
                publication: RuntimePublicationState,
            ) -> tuple[ResolvedNativePreferenceGrant, PreferenceWriteRequest]:
                authority, source, digest, revoked = self._observe(
                    plane, credential, entry, request, "preference_candidate", state, publication
                )
                sentence = preference_candidate_sentence(
                    topic_quote=request.topic_quote,
                    preference_key=request.preference_key,
                    value=request.value,
                    valid_until=request.valid_until,
                )
                end = self._require_quote(source.text, request.evidence_start, sentence)
                holder = authority.holder_authority.holder_user_id
                if (
                    (request.valid_until is not None and request.valid_until <= datetime.now(UTC))
                    or revoked.is_revoked_entity(request.canonical_topic_id)
                    or not self._topic_matches(holder, request.canonical_topic_id, request.topic_type, request.topic_quote)
                ):
                    raise _denied()
                return authority, PreferenceWriteRequest(
                    holder_user_id=holder,
                    authenticated_author_id=holder,
                    authenticated_source_id=source.memory_id,
                    authenticated_agent_id=authority.agent_id,
                    topic_type=request.topic_type,
                    topic_quote=request.topic_quote,
                    canonical_topic_id=request.canonical_topic_id,
                    preference_key=request.preference_key,
                    value=request.value,
                    source_id=source.memory_id,
                    source_digest=digest,
                    assertion_start=request.evidence_start,
                    assertion_end=end,
                    origin="user_assertion",
                    event_time=source.timestamp,
                    valid_until=request.valid_until,
                )

            with self._administration.verified_operation_context() as context:
                prepared = prepare(*context)
            authority, proposal = prepared

            def require_current() -> None:
                if prepare(*self._administration.current_publication_in_fence()) != prepared:
                    raise _denied()

            owner = self._preference_owner(
                self._plane(validate_authority=require_current),
                authority,
                lambda holder, topic, kind, quote: (
                    (holder, topic, kind, quote)
                    == (proposal.holder_user_id, proposal.canonical_topic_id, proposal.topic_type, proposal.topic_quote)
                ),
            )
            result = owner.create_candidate(proposal)
            if result is not None and (
                result.value,
                result.assertion_start,
                result.assertion_end,
                result.valid_until,
            ) != (
                proposal.value,
                proposal.assertion_start,
                proposal.assertion_end,
                proposal.valid_until,
            ):
                raise RuntimeCommandError("conflict: this observation already recorded a different preference")
            return result

    def confirm(
        self,
        credential: IssuedCredential,
        entry: ManagedSpoolEntry,
        request: NativePreferenceConfirmationRequest,
    ) -> PreferenceRecord | None:
        with self._lease():
            plane = self._plane()

            def prepare(
                state: InstallationControlState,
                publication: RuntimePublicationState,
            ) -> tuple[ResolvedNativePreferenceGrant, PreferenceRecord, tuple[str, str, int, int]]:
                authority, source, digest, revoked = self._observe(
                    plane, credential, entry, request, "preference_confirm", state, publication
                )
                owner = self._preference_owner(plane, authority, self._topic_matches)
                target = owner.load_preference(request.preference_id)
                if (
                    target is None
                    or target.holder_user_id != authority.holder_authority.holder_user_id
                    or target.state not in ("candidate", "confirmed")
                    or (target.valid_until is not None and target.valid_until <= datetime.now(UTC))
                    or (target.preference_key, target.value, target.source_digest)
                    != (request.preference_key, request.value, request.assertion_source_digest)
                    or source.memory_id == target.source_id
                    or digest == target.source_digest
                    or not self._verify_assertion(plane, target, request.task_id, publication, revoked)
                ):
                    raise _denied()
                expected = preference_confirmation_sentence(
                    topic_id=target.canonical_topic_id,
                    preference_key=target.preference_key,
                    value=target.value,
                    source_digest=target.source_digest,
                )
                end = self._require_quote(source.text, request.evidence_start, expected)
                return authority, target, (source.memory_id, digest, request.evidence_start, end)

            with self._administration.verified_operation_context() as context:
                prepared = prepare(*context)
                authority, target, evidence = prepared
                if target.state == "confirmed":
                    owner = self._preference_owner(plane, authority, self._topic_matches)
                    selected = owner.select_confirmed(
                        ConfirmedPreferenceRequest(
                            holder_user_id=target.holder_user_id,
                            agent_id=authority.agent_id,
                            canonical_topic_id=target.canonical_topic_id,
                            preference_key=target.preference_key,
                        ),
                        verify_evidence=lambda selection: self._verify_selection(
                            plane,
                            selection,
                            request.task_id,
                            context[1],
                            self._write_suppressions(),
                        ),
                        legacy_head_exists=self._legacy_head_exists,
                    )
                    if (
                        selected is None
                        or (
                            selected.confirmation.evidence_source_id,
                            selected.confirmation.evidence_source_digest,
                            selected.confirmation.evidence_start,
                            selected.confirmation.evidence_end,
                        )
                        != evidence
                    ):
                        raise _denied()
                    return selected.record

            def require_current() -> None:
                if prepare(*self._administration.current_publication_in_fence()) != prepared:
                    raise _denied()

            owner = self._preference_owner(
                self._plane(validate_authority=require_current),
                authority,
                self._topic_matches,
            )
            return owner.confirm(
                preference_id=target.preference_id,
                holder_user_id=target.holder_user_id,
                agent_id=authority.agent_id,
                preference_key=target.preference_key,
                value=target.value,
                source_digest=target.source_digest,
                approval_evidence=evidence,
            )

    def _lease(self) -> AbstractContextManager[object]:
        if self._live_recovery is not None:
            return self._live_recovery.lease()
        return nullcontext() if self._custody_lease is None else self._custody_lease()

    def _write_suppressions(self) -> RevokedIdentityServingGate:
        if self._live_recovery is None:
            return self._revoked
        # The permission resolver checks the matching sealed suppression digests.
        # Read both journals under the same lease and publication fence as that check.
        return self._revoked.sample_snapshot(())

    def _permission(
        self,
        credential: IssuedCredential,
        request: NativeSourceRequest,
        permission: NativePreferencePermission,
        state: InstallationControlState,
        publication: RuntimePublicationState,
    ) -> ResolvedNativePreferenceGrant:
        if self._live_recovery is None and (
            permission != "preference_read" or self._custody_lease is None
        ):
            self._administration.require_unregistered_recovery()
        resolved = self._resolve_permission(credential, request.task_id, request.source, permission, state, publication)
        if (
            state.mode != "active"
            or self._revoked.is_revoked_task(request.task_id)
            or (resolved.installation_id, resolved.repository_id, resolved.generation_id)
            != (publication.installation_id, publication.repository_id, publication.data_generation_id)
            or (resolved.task_id, resolved.source, resolved.permission) != (request.task_id, request.source, permission)
            or (resolved.principal, resolved.credential_id) != (credential.principal, credential.credential_id)
            or resolved.expires_at <= datetime.now(UTC)
        ):
            raise _denied()
        return resolved

    def _plane(self, *, validate_authority: Callable[[], None] | None = None) -> MemoryPlaneService:
        administration = self._administration
        return MemoryPlaneService(
            record_store=PublishedMemoryPlaneStore(
                administration,
                administration.memory_plane_store(),
                validate_authority=validate_authority,
            )
        )

    @staticmethod
    def _preference_owner(
        plane: MemoryPlaneService,
        authority: ResolvedNativePreferenceGrant,
        topic_matches: Callable[[str, str, PreferenceTopicType, str], bool],
    ) -> PreferenceService:
        delegations = PreferenceDelegationRepository(plane)
        return PreferenceService(
            memory_plane=plane,
            policy=PreferenceAccessPolicy(
                holder_authorities=(authority.holder_authority,),
                grants=(),
                delegation_repository=delegations,
            ),
            topic_identity_is_current=topic_matches,
        )

    @staticmethod
    def _require_holder_access(
        plane: MemoryPlaneService,
        authority: ResolvedNativePreferenceGrant,
        revoked: RevokedIdentityServingGate,
    ) -> PreferenceDelegationRecord | None:
        holder = authority.holder_authority
        if authority.agent_id == holder.primary_agent_id:
            return None
        repository = PreferenceDelegationRepository(plane)
        delegate = repository.load(holder.holder_user_id, authority.agent_id)
        if (
            delegate is None
            or delegate.state != "active"
            or (delegate.holder_user_id, delegate.primary_agent_id, delegate.delegated_agent_id)
            != (holder.holder_user_id, holder.primary_agent_id, authority.agent_id)
            or delegate.evidence_end <= delegate.evidence_start
            or revoked.is_revoked_record(repository.record_id(holder.holder_user_id, authority.agent_id))
            or revoked.is_revoked_source(delegate.evidence_source_id)
            or revoked.is_revoked_record(delegate.evidence_source_id)
        ):
            raise _denied()
        return delegate

    def _observe(
        self,
        plane: MemoryPlaneService,
        credential: IssuedCredential,
        entry: ManagedSpoolEntry,
        request: NativeSourceRequest,
        permission: Literal["preference_candidate", "preference_confirm"],
        state: InstallationControlState,
        publication: RuntimePublicationState,
    ) -> tuple[ResolvedNativePreferenceGrant, CanonicalMemoryRecord, str, RevokedIdentityServingGate]:
        administration = self._administration
        authority = self._permission(credential, request, permission, state, publication)
        origin = entry.operation_origin.coordinate
        holder = authority.holder_authority.holder_user_id
        if (
            origin.principal != holder
            or origin.client_namespace != authority.credential_id
            or entry.delivery.command.task_id != request.task_id
            or open_managed_spool(administration).find(origin) != entry
        ):
            raise _denied()
        revoked = self._write_suppressions()
        self._require_holder_access(plane, authority, revoked)
        try:
            command_grant = ManagedHostCommandAuthority(administration).resolve_persisted_namespace_in_verified_context(
                principal=origin.principal,
                client_namespace=origin.client_namespace,
                request=entry.delivery.command,
                state=state,
                finalized=publication,
            )
            ingress, fence, binding = native_source_release_coordinates(administration, entry, state, publication)
            if (
                command_grant.native_source != request.source
                or binding.provider_session_id != request.source.session_id
                or ingress.authenticated_agent_id != authority.agent_id
            ):
                raise _denied()
            repository = RuntimeStateRepository(administration.partition())
            with repository.partition.transaction(write=False) as connection:
                task = repository.get_task_in(connection, request.task_id)
                if task is None or task.lifecycle != "active" or task.principal != authority.principal:
                    raise _denied()
                committed = repository.get_command_receipt_in(
                    connection, operation_origin_namespace(origin), origin.operation_id,
                )
                if (
                    committed is None or committed.status != "committed"
                    or committed.operation_origin != origin
                    or committed.origin_proof_digest != entry.operation_origin.proof_digest()
                    or committed.source_admission is None
                ):
                    raise _denied()
                receipt = resolve_enrolled_runtime_source(
                    administration,
                    connection,
                    repository,
                    entry.delivery.command,
                    origin,
                    publication,
                )
            if (
                receipt != committed.source_admission
                or (receipt.source_id, receipt.provider_source_digest) != (fence.source_id, fence.source_digest)
            ):
                raise _denied()
        except (HostCommandAuthorityError, RuntimeSourceAuthorityError) as exc:
            raise _denied() from exc
        source = self._retained_source(
            plane,
            fence.source_id,
            fence.source_digest,
            holder,
            authority.agent_id,
            request.task_id,
            publication,
            revoked,
        )
        if source is None:
            raise _denied()
        return authority, source, fence.source_digest, revoked

    def _topic_matches(self, holder: str, topic_id: str, topic_type: PreferenceTopicType, quote: str) -> bool:
        alias = " ".join(unicodedata.normalize("NFKC", quote).casefold().split())
        return bool(alias) and self._resolve_topic(
            canonical_entity_id=topic_id,
            asserted_type=_TOPIC_TYPES[topic_type].value,
            normalized_alias_key=alias,
            expected_fact_scope=f"user:{holder}",
        )

    def _verify_assertion(
        self,
        plane: MemoryPlaneService,
        record: PreferenceRecord,
        task_id: str,
        publication: RuntimePublicationState,
        revoked: RevokedIdentityServingGate,
    ) -> bool:
        if revoked.is_revoked_record(record.preference_id) or revoked.is_revoked_entity(record.canonical_topic_id):
            return False
        source = self._retained_source(
            plane,
            record.source_id,
            record.source_digest,
            record.holder_user_id,
            record.authenticated_agent_id,
            task_id,
            publication,
            revoked,
        )
        if source is None or not 0 <= record.assertion_start < record.assertion_end <= len(source.text):
            return False
        sentence = source.text[record.assertion_start : record.assertion_end]
        prefix = "Preference: "
        suffix = preference_candidate_sentence(
            topic_quote="",
            preference_key=record.preference_key,
            value=record.value,
            valid_until=record.valid_until,
        )[len(prefix) :]
        if not sentence.startswith(prefix) or not sentence.endswith(suffix):
            return False
        topic_quote = sentence[len(prefix) : -len(suffix)]
        return 0 < len(topic_quote) <= 256 and self._topic_matches(
            record.holder_user_id,
            record.canonical_topic_id,
            record.topic_type,
            topic_quote,
        )

    def _verify_selection(
        self,
        plane: MemoryPlaneService,
        selection: ConfirmedPreferenceSelection,
        task_id: str,
        publication: RuntimePublicationState,
        revoked: RevokedIdentityServingGate,
    ) -> bool:
        record, event = selection.record, selection.confirmation
        if (
            revoked.is_revoked_record(event.event_id)
            or event.evidence_source_digest == record.source_digest
            or not self._verify_assertion(plane, record, task_id, publication, revoked)
        ):
            return False
        source = self._retained_source(
            plane,
            event.evidence_source_id,
            event.evidence_source_digest,
            record.holder_user_id,
            event.actor_id,
            task_id,
            publication,
            revoked,
        )
        expected = preference_confirmation_sentence(
            topic_id=record.canonical_topic_id,
            preference_key=record.preference_key,
            value=record.value,
            source_digest=record.source_digest,
        )
        return (
            source is not None
            and event.evidence_end == event.evidence_start + len(expected)
            and source.text[event.evidence_start : event.evidence_end] == expected
        )

    @staticmethod
    def _require_quote(text: str, start: int, expected: str) -> int:
        end = start + len(expected)
        if text[start:end] != expected:
            raise RuntimeCommandError("denied: preference statement is absent from the signed observation")
        return end

    @staticmethod
    def _retained_source(
        plane: MemoryPlaneService,
        source_id: str,
        digest: str,
        holder: str,
        agent: str,
        task_id: str,
        publication: RuntimePublicationState,
        revoked: RevokedIdentityServingGate,
    ) -> CanonicalMemoryRecord | None:
        if (
            revoked.is_revoked_task(task_id)
            or revoked.is_revoked_source(source_id)
            or revoked.is_revoked_record(source_id)
        ):
            return None
        source = plane.get_record(source_id)
        if (
            source is None
            or source.memory_id != source_id
            or source.domain != MemoryDomain.TRANSCRIPT
            or source.status != CommitStatus.COMMITTED
            or source.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or source.source_kind != "semantic_ingestion_source"
            or not source.is_raw_event
            or (source.task_id, source.user_id, source.agent_id) != (task_id, holder, agent)
            or not 0 < len(source.text) <= 16384
            or source.content.get("text") != source.text
            or not record_is_current(source, datetime.now(UTC))
        ):
            return None
        ingress = ProviderIngestionCoordinator.retained_authenticated_ingress_from_record(
            source=source, source_digest=digest
        )
        if ingress is None:
            return None
        principal = ingress.delivery_principal_binding
        authority = ingress.semantic_source_authority
        if (
            (principal.principal_subject_id, principal.tenant_partition_id, ingress.authenticated_agent_id)
            != (holder, publication.installation_id, agent)
            or not principal.provider_identity.startswith("memorii.native-source:")
            or authority is None
            or authority.authenticated_provenance_class != "authenticated_user"
        ):
            return None
        try:
            delivery = DeliveryIdentity.model_validate(source.content["source_admission"]["delivery_identity"])
            index_id = source_admission_index_record_id(delivery.delivery_key_digest)
            index = plane.get_record(index_id)
            if index is None or index.memory_id != index_id or not revoked.keeps_record(index):
                return None
            fence = OperationFenceBinding.model_validate(index.content["operation_fence_binding"])
            if (
                fence.delivery_identity != delivery
                or (fence.source_id, fence.source_digest) != (source_id, digest)
                or not fence.operation_id.startswith("native-source:")
            ):
                return None
            snapshot = MemoryPlaneService(
                record_store=ReadOnlyMemoryPlaneSnapshotStore(
                    write_revision=publication.vector.memory_write_revision,
                    records=(source, index),
                )
            )
            accepted = GovernedSourceAdmissionService(snapshot).recover_pending_admission(
                operation_fence=fence,
                authenticated_ingress=ingress,
            )
        except (KeyError, TypeError, ValueError):
            return None
        return source if accepted is not None and accepted.observation.is_step_one_admitted else None
