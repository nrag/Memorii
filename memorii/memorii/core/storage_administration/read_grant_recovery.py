"""Live read-grant denial custody for the bounded maintenance recovery profile."""

from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.harness_state.grant_registry import GrantDenial, GrantDenialSnapshot, GrantEpochRegistry
from memorii.core.harness_state.write_authority import (
    CommandGrantDenialSnapshot,
    HostCommandAuthorityError,
    ManagedHostCommandAuthority,
)
from memorii.core.persistence.contracts import (
    InstallationControlJournalEntry,
    InstallationControlState,
    InstalledManagedSpoolBinding,
    RuntimePublicationState,
    canonical_json_digest,
)
from memorii.core.persistence.key_owner import verify_public_signature
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.provider.runtime_source_release import (
    RuntimeSourceReleaseAuthority,
    RuntimeSourceReleaseDenialSnapshot,
)
from memorii.core.storage_administration.active_authority import (
    ActiveAuthorityCommitments,
    read_active_authority_member,
)
from memorii.core.storage_administration.catalog_policy_recovery import (
    CatalogPolicyRecoverySnapshot,
    pin_catalog_policy_snapshot,
)
from memorii.core.storage_administration.control_recovery_export import (
    COMMAND_GRANT_DENIAL_MEMBER,
    MAX_RECOVERY_METADATA_BYTES,
    PROVIDER_AUTHORITY_MEMBER,
    SOURCE_RELEASE_DENIAL_MEMBER,
    export_control_recovery,
    read_historical_receipt_issuer,
    read_recovery_suppressions,
    recovery_suppression_digests,
    require_historical_receipt_issuer_scope,
)
from memorii.core.storage_administration.historical_semantic_receipt import HistoricalSemanticReceiptIssuer
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import (
    backup_lifetime_guard,
    copy_sqlite_backup,
    open_backup_snapshot,
    sqlite_snapshot_digest,
)
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityInventory,
    pin_provider_authority_inventory,
    require_retained_provider_coverage,
)
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationRecoveryAnchor,
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    RetainedRecoveryTrust,
    SealedRecoveryHead,
    decode_recovery_json,
    require_separate_recovery_media,
    sign_recovery_head,
)
from memorii.core.storage_administration.recovery_bundle import open_recovery_bundle, seal_recovery_bundle
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.storage_administration.suppression_journal import SuppressionRecord
from memorii.core.storage_administration.writer_recovery_witness import (
    SemanticWriterRecoveryWitness,
    pin_observed_writer_witness,
    read_writer_witness_member,
)
from memorii.stores.sqlite.control import ControlDatabase, ControlJournalChainError
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

_READ_GRANTS = "read-grants"
RecoveryDigest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
RecoveryIdentity = Annotated[str, Field(min_length=1, max_length=512)]
_Suppressions = tuple[tuple[SuppressionRecord, ...], tuple[SuppressionRecord, ...]]


def open_live_recovery_owner(
    administration: StorageAdministrationService, *, custody_path: Path, trust_path: Path, key_file: Path,
) -> ReadGrantRecoveryOwner:
    """Open an installed owner using the independently retained, private media."""
    require_separate_recovery_media(administration.installation_root, custody_path, trust_path, key_file)
    trust_bytes = read_private_file(trust_path, limit=8193)
    if not 0 < len(trust_bytes) <= 8192:
        raise RecoveryAuthorityError("invalid_request: recovery trust input is empty or oversized")
    trust = RetainedRecoveryTrust.model_validate(decode_recovery_json(trust_bytes))
    recovery_key = read_private_file(key_file, limit=33)
    if len(recovery_key) != 32:
        raise RecoveryAuthorityError("invalid_request: control recovery key has an invalid length")
    return ReadGrantRecoveryOwner(
        administration, custody=trust.open_custody(custody_path), public_key=trust.public_key,
        recovery_key=recovery_key,
    )


class RecoveryWatermark(NamedTuple):
    state: InstallationControlState
    publication: RuntimePublicationState
    position: tuple[int, str]
    suppressions: _Suppressions
    command_denials: CommandGrantDenialSnapshot
    source_release_denials: RuntimeSourceReleaseDenialSnapshot
    provider_authority: ProviderAuthorityInventory | None

    def digest(self) -> str:
        authority = {
            "control": self.state.model_dump(mode="json"),
            "publication": self.publication.payload_digest(),
            "journal": self.position,
            "suppressions": [[record.model_dump(mode="json") for record in owner] for owner in self.suppressions],
        }
        if self.command_denials.tombstones:
            authority["command_denials"] = self.command_denials.digest()
        if self.source_release_denials.denials:
            authority["source_release_denials"] = self.source_release_denials.digest()
        if self.provider_authority is not None and self.provider_authority.records:
            authority["provider_authority"] = self.provider_authority.digest()
        return canonical_json_digest(authority)


class RetainedReadGrantProof(NamedTuple):
    anchor: InstallationRecoveryAnchor
    denial_digest: str
    suppression_digests: tuple[str, str]
    control: InstallationControlState
    command_denial_digest: str | None
    source_release_denial_digest: str | None
    provider_authority_digest: str | None
    publication: RuntimePublicationState
    spool_binding: InstalledManagedSpoolBinding | None
    active_authority: ActiveAuthorityCommitments | None
    writer_witness: SemanticWriterRecoveryWitness | None
    receipt_issuer: HistoricalSemanticReceiptIssuer | None
    replacement_activation: InstallationControlJournalEntry | None
    recovery_registration: InstallationControlJournalEntry | None
    provider_authority: ProviderAuthorityInventory | None = None


class PinnedRecoveryControl(NamedTuple):
    connection: sqlite3.Connection
    active_authority: ActiveAuthorityCommitments | None
    catalog_policy: CatalogPolicyRecoverySnapshot | None
    writer_witness: SemanticWriterRecoveryWitness | None

    def require_current(self, service: StorageAdministrationService, publication: RuntimePublicationState) -> None:
        if self.active_authority is not None:
            self.active_authority.require_current(service, publication)
        if self.catalog_policy is not None and self.catalog_policy != pin_catalog_policy_snapshot(service, publication):
            raise RecoveryAuthorityError("conflict: catalog policy changed during recovery sealing")
        if self.writer_witness is not None and self.writer_witness != _current_writer_witness(service, publication):
            raise RecoveryAuthorityError("conflict: retained writer witness changed during recovery sealing")


def _current_writer_witness(
    service: StorageAdministrationService, publication: RuntimePublicationState,
) -> SemanticWriterRecoveryWitness | None:
    from memorii.core.storage_administration.replacement_restore import (
        load_replacement_activation_for_authority,
        read_replacement_writer_witness,
    )

    marker = load_replacement_activation_for_authority(
        service, installation_id=publication.installation_id, repository_id=publication.repository_id,
    )
    if marker is None:
        return pin_observed_writer_witness(service, publication)
    return read_replacement_writer_witness(service, marker)


class OrdinaryRecoveryPublicationProof(BaseModel):
    """Content-free coordinates for an authenticated, authority-preserving suffix."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    anchor_digest: RecoveryDigest
    publication_digest: RecoveryDigest
    journal_ordinal: Annotated[int, Field(ge=1, strict=True)]
    journal_tip: RecoveryDigest


class ReadGrantRecoveryRevocation(BaseModel):
    """Exact intent for one independently serialized read-grant revocation."""

    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")
    protocol_version: Literal[1] = 1
    operation_id: RecoveryIdentity
    predecessor: RecoveryDigest
    local_authority_digest: RecoveryDigest
    before_digest: RecoveryDigest
    before_count: Annotated[int, Field(ge=0, strict=True)]
    denial: GrantDenial
    effect_digest: RecoveryDigest

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))


class ReadGrantRecoveryOwner:
    """Owner entrypoint for a registered, currently read-only installation.

    This participant profile cannot attest to other live authority owners.
    Installed production registration needs the complete mutation composition.
    """

    def __init__(
        self, service: StorageAdministrationService, *, custody: IndependentRecoveryCustody,
        public_key: bytes, recovery_key: bytes,
    ) -> None:
        root = service.installation_root.resolve()
        custody_root = custody._head_path.parent.resolve()
        if root.is_relative_to(custody_root) or custody_root.is_relative_to(root):
            raise RecoveryAuthorityError("denied: recovery custody must be outside the installation tree")
        if len(recovery_key) != 32 or service._signing.public_key_bytes(service._signer_key_id) != public_key:
            raise RecoveryAuthorityError("denied: recovery key or pinned signer does not match")
        self._service = service
        self._custody = custody
        self._public_key = public_key
        self._key = recovery_key
        self._control = root / "control"
        self._registry = GrantEpochRegistry(self._control / "grants")

    def _sign(self, payload: PendingRecoveryHead | SealedRecoveryHead) -> InstallationRecoveryHead:
        return sign_recovery_head(payload, signer=self._service._signing, signer_key_id=self._service._signer_key_id)

    def _current_suppressions(self) -> _Suppressions:
        return (
            read_recovery_suppressions(self._control / "suppressions"),
            read_recovery_suppressions(self._control / "suppressions-archive"),
        )

    def _current_command_denials(self, publication: RuntimePublicationState) -> CommandGrantDenialSnapshot:
        try:
            return ManagedHostCommandAuthority(self._service).recovery_snapshot(
                installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
        except HostCommandAuthorityError as exc:
            raise RecoveryAuthorityError("integrity_error: command grant inventory could not be verified") from exc

    def _current_source_release_denials(self, publication: RuntimePublicationState) -> RuntimeSourceReleaseDenialSnapshot:
        try:
            return RuntimeSourceReleaseAuthority(self._service).recovery_snapshot(publication)
        except RuntimeSourceAuthorityError as exc:
            raise RecoveryAuthorityError("integrity_error: source release denial inventory could not be verified") from exc

    def _maintenance_watermark(self, capability: OwnerCapability) -> RecoveryWatermark:
        return self._settled_watermark(capability, read_only=True)

    def _settled_watermark(
        self, capability: OwnerCapability, *, read_only: bool,
        native_handoff_head: InstallationRecoveryHead | None = None,
    ) -> RecoveryWatermark:
        service = self._service
        require_owner_capability(service, capability)
        state, publication = service.current_publication_in_fence()
        if read_only and state.mode != "read_only":
            raise RecoveryAuthorityError("conflict: recovery requires settled read-only maintenance")
        return self._watermark_in_fence(state, publication, native_handoff_head=native_handoff_head)

    def _watermark_in_fence(
        self, state: InstallationControlState, publication: RuntimePublicationState,
        *, native_handoff_head: InstallationRecoveryHead | None = None,
        verified_provider_authority: ProviderAuthorityInventory | None = None,
    ) -> RecoveryWatermark:
        service = self._service
        change = service._control.read_generation_change(publication.repository_id)
        if (
            service._control.read_pending_intent(publication.repository_id) is not None
            or (change is not None and change.phase == "prepared")
        ):
            raise RecoveryAuthorityError("conflict: recovery requires settled control and publication")
        position = service._control.next_journal_position()
        return RecoveryWatermark(
            state, publication, position, self._current_suppressions(),
            self._current_command_denials(publication), self._current_source_release_denials(publication),
            verified_provider_authority if verified_provider_authority is not None else self._current_provider_authority(
                publication, native_handoff_head=native_handoff_head,
            ),
        )

    def _current_provider_authority(
        self, publication: RuntimePublicationState, *, native_handoff_head: InstallationRecoveryHead | None = None,
    ) -> ProviderAuthorityInventory | None:
        from memorii.core.storage_administration.replacement_restore import (
            load_replacement_activation_for_authority,
            read_replacement_provider_authority,
        )

        marker = load_replacement_activation_for_authority(
            self._service, installation_id=publication.installation_id, repository_id=publication.repository_id,
        )
        if marker is None:
            return pin_provider_authority_inventory(self._service, publication)
        retained = read_replacement_provider_authority(self._service, marker)
        observed = pin_provider_authority_inventory(self._service, publication)
        if retained is None:
            require_retained_provider_coverage(retained, observed)
            return None
        cutover_ids = {row.record_id_digest for row in retained.records}
        native_deployment = self._control / "native-memory-authority" / "deployment.json"
        if native_deployment.exists() or native_deployment.is_symlink() or any(
            row.record_id_digest not in cutover_ids for row in observed.records
        ):
            return self._sealed_replacement_provider_authority(
                publication, marker.activation_journal, retained, observed, native_handoff_head=native_handoff_head,
            )
        return retained.merge_verified_terminal_denials(observed)

    def _sealed_replacement_provider_authority(
        self, publication: RuntimePublicationState, activation: InstallationControlJournalEntry,
        cutover: ProviderAuthorityInventory, observed: ProviderAuthorityInventory,
        *, native_handoff_head: InstallationRecoveryHead | None,
    ) -> ProviderAuthorityInventory:
        from memorii.core.harness_state.native_memory_authority import NativeMemoryAuthority, NativeMemoryDeployment
        from memorii.core.semantic_ingestion.catalog_authority import structured_grant_state_record_id
        from memorii.core.storage_administration.provider_authority_recovery import (
            pin_native_processing_source_grant_coordinates,
        )

        head = self._custody._read(allow_native_enrollment_handoff=native_handoff_head is not None)
        if native_handoff_head is not None and head != native_handoff_head:
            raise RecoveryAuthorityError("conflict: native enrollment custody changed")
        with tempfile.TemporaryDirectory(prefix=".provider-custody-", dir=self._control) as scratch:
            proof = self._retained_grant_proof(Path(scratch), head)
        sealed = proof.provider_authority
        deployment = NativeMemoryAuthority(self._service)._load("deployment.json")
        if (
            self._custody._read(allow_native_enrollment_handoff=native_handoff_head is not None) != head
            or proof.replacement_activation != activation
            or proof.publication.data_generation_id != publication.data_generation_id
            or proof.publication.trust_registry_digest != publication.trust_registry_digest
            or sealed is None or not isinstance(deployment, NativeMemoryDeployment)
            or (deployment.installation_id, deployment.repository_id, deployment.generation_id)
            != (publication.installation_id, publication.repository_id, publication.data_generation_id)
        ):
            raise RecoveryAuthorityError("needs_reconciliation: replacement provider succession has no matching independent seal")
        cutover_ids = {row.record_id_digest for row in cutover.records}
        new_rows = {row.record_id_digest: row for row in sealed.records if row.record_id_digest not in cutover_ids}
        selected = {row.record_id_digest: row for row in observed.records}
        authority = deployment.structured_read_authority()
        for kind, grant in (("fact", authority.fact_grant), ("catalog_visibility", authority.catalog_visibility_grant)):
            identity = hashlib.sha256(structured_grant_state_record_id(kind, grant.grant_id).encode()).hexdigest()
            issued = new_rows.pop(identity, None)
            actual = selected.get(identity)
            if (
                issued is None or actual is None
                or issued.source_kind != "semantic_ingestion_structured_grant_state"
                or issued.grant_scope_digest != canonical_json_digest(grant.model_dump(mode="json"))
                or (actual != issued and (issued.terminally_revoked or not actual.terminally_revoked))
            ):
                raise RecoveryAuthorityError("needs_reconciliation: exact sealed native provider grant is missing or changed")
        if new_rows:
            sources = pin_native_processing_source_grant_coordinates(self._service, publication, deployment)
            for identity, issued in new_rows.items():
                actual = sources.get(identity)
                if (
                    actual is None or actual != selected.get(identity)
                    or issued.source_kind != actual.source_kind
                    or issued.grant_scope_digest != actual.grant_scope_digest
                    or (actual != issued and (issued.terminally_revoked is not False or actual.terminally_revoked is not True))
                ):
                    raise RecoveryAuthorityError("denied: sealed provider succession contains unrelated grant identities")
        sealed.require_historical_coverage(cutover)
        return sealed.merge_verified_terminal_denials(observed)

    def _pin_control(self, stack: ExitStack, *, include_active: bool = True) -> PinnedRecoveryControl:
        from memorii.core.storage_administration.replacement_restore import load_replacement_activation_for_authority

        connection = stack.enter_context(open_backup_snapshot(self._service.control_path()))
        connection.execute("SELECT id FROM installation_control").fetchone()
        publication = self._service._control.read_publication_state(self._service._repository_id())
        if publication is None:
            raise RecoveryAuthorityError("needs_reconciliation: recovery snapshot has no current publication")
        active = ActiveAuthorityCommitments.capture(self._service, publication) if include_active else None
        marker = load_replacement_activation_for_authority(
            self._service, installation_id=publication.installation_id, repository_id=publication.repository_id,
        )
        catalog_policy = (
            pin_catalog_policy_snapshot(self._service, publication)
            if marker is None or marker.catalog_policy_digest is not None else None
        )
        return PinnedRecoveryControl(connection, active, catalog_policy, _current_writer_witness(self._service, publication))

    def _retain_bundle(
        self, workspace: Path, pinned: PinnedRecoveryControl, watermark: RecoveryWatermark, denials: GrantDenialSnapshot,
        *, receipt_issuer: HistoricalSemanticReceiptIssuer | None, activation: InstallationControlJournalEntry | None = None,
    ) -> InstallationRecoveryAnchor:
        snapshot = workspace / "control.sqlite3"
        copy_sqlite_backup(pinned.connection, snapshot)
        state, publication, _, suppressions, command_denials, source_release_denials, provider_authority = watermark
        if activation is not None:
            with ControlDatabase(snapshot, journal_verifier=self._service._verify_journal_signature) as control:
                control.write_control_state(state, activation)
        sqlite_snapshot_digest(snapshot)
        manifest, paths = export_control_recovery(
            self._service, snapshot=snapshot, state=state, publication=publication, output=workspace,
            custody_id=self._custody._identity[0], suppressions=suppressions, grant_denials=denials,
            command_denials=command_denials,
            source_release_denials=source_release_denials,
            provider_authority=provider_authority,
            active_authority=pinned.active_authority,
            catalog_policy=pinned.catalog_policy,
            writer_witness=pinned.writer_witness,
            receipt_issuer=receipt_issuer,
        )
        anchor = manifest.anchor()
        destination = self._custody.bundle_path(anchor)
        if destination.exists() or destination.is_symlink():
            open_recovery_bundle(
                destination, anchor=anchor, public_key=self._public_key,
                recovery_key=self._key, destination=workspace / "verified-successor",
            )
        else:
            seal_recovery_bundle(manifest, sources=paths, destination=destination, public_key=self._public_key, recovery_key=self._key)
        return anchor

    def register(
        self, *, capability: OwnerCapability, receipt_issuer: HistoricalSemanticReceiptIssuer | None = None,
    ) -> InstallationRecoveryHead:
        """Retain the initial read-grant/suppression snapshot in external custody."""
        from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease

        custody, registry, service = self._custody, self._registry, self._service
        require_owner_capability(service, capability)
        if receipt_issuer is not None:
            receipt_issuer = HistoricalSemanticReceiptIssuer.model_validate(receipt_issuer)
        with (
            provider_lifetime_lease(service.installation_root, exclusive=True),
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".read-grant-recovery-", dir=self._control) as scratch,
            custody._writer_lease(), ExitStack() as stack,
        ):
            workspace = Path(scratch)
            if custody._head_path.exists() or custody._head_path.is_symlink():
                existing = custody._read()
                if not isinstance(existing.payload, SealedRecoveryHead):
                    raise RecoveryAuthorityError("needs_reconciliation: independent authority is pending")
                retained = self._retained_grant_proof(workspace, existing)
                if receipt_issuer is not None and receipt_issuer != retained.receipt_issuer:
                    raise RecoveryAuthorityError("conflict: historical receipt issuer enrollment differs from custody")
                with service._publication_fence(), registry.recovery_lease():
                    registry.require_recovery_custody(custody._identity[0])
                    self._require_retained_watermark(retained, self._maintenance_watermark(capability))
                    if registry.recovery_snapshot().digest() != retained.denial_digest:
                        raise RecoveryAuthorityError("needs_reconciliation: live read grants differ from retained state")
                return existing
            with service.verified_operation_context(), registry.recovery_lease():
                watermark = self._maintenance_watermark(capability)
                if receipt_issuer is not None:
                    require_historical_receipt_issuer_scope(
                        receipt_issuer, installation_id=watermark.publication.installation_id,
                        repository_id=watermark.publication.repository_id, custody_id=custody._identity[0],
                        signer_fingerprint=hashlib.sha256(self._public_key).hexdigest(),
                    )
                denials = registry.recovery_snapshot()
                registry.register_recovery_custody(custody._identity[0])
                self._register_mode_owner(watermark)
                watermark = self._maintenance_watermark(capability)
                pinned = self._pin_control(stack)
            anchor = self._retain_bundle(workspace, pinned, watermark, denials, receipt_issuer=receipt_issuer)
            head = self._sign(SealedRecoveryHead(anchor=anchor, outcome="registered"))
            with service._publication_fence(), registry.recovery_lease():
                if self._maintenance_watermark(capability) != watermark or registry.recovery_snapshot() != denials:
                    raise RecoveryAuthorityError("conflict: authority changed during read-grant recovery registration")
                pinned.require_current(service, watermark.publication)
                custody._register_locked(head)
            return head

    def _register_mode_owner(self, watermark: RecoveryWatermark) -> None:
        service = self._service
        state, publication = watermark.state, watermark.publication
        binding = self._mode_owner_binding(publication)
        registration = service._control.read_recovery_registration()
        if registration is not None:
            if registration.after_digest != binding:
                raise RecoveryAuthorityError("conflict: installation mode is registered to another recovery custodian")
            return
        service._control.write_control_state(
            state.model_copy(update={"control_revision": state.control_revision + 1}),
            service._journal_entry(operation="mode_recovery_registered", before_digest=watermark.digest(), after_digest=binding),
        )

    def _mode_owner_binding(self, publication: RuntimePublicationState) -> str:
        return canonical_json_digest({
            "installation_id": publication.installation_id, "repository_id": publication.repository_id,
            "custody_id": self._custody._identity[0], "signer_fingerprint": hashlib.sha256(self._public_key).hexdigest(),
        })

    def _make_plan(
        self, predecessor: InstallationRecoveryHead, before: GrantDenialSnapshot, watermark: RecoveryWatermark,
        grant_id: str, operation_id: str,
    ) -> ReadGrantRecoveryRevocation:
        denial = GrantDenial(grant_id=grant_id, epoch=before.epochs().get(grant_id, 1) + 1, revoked_at_unix=int(time.time()))
        expected = GrantDenialSnapshot(denials=(*before.denials, denial))
        return ReadGrantRecoveryRevocation(
            operation_id=operation_id, predecessor=predecessor.digest(), local_authority_digest=watermark.digest(),
            before_digest=before.digest(), before_count=len(before.denials),
            denial=denial, effect_digest=expected.digest(),
        )

    def _retained_grant_proof(
        self, workspace: Path, head: InstallationRecoveryHead,
    ) -> RetainedReadGrantProof:
        anchor = head.payload.anchor if isinstance(head.payload, SealedRecoveryHead) else head.payload.prior_anchor
        if hashlib.sha256(self._public_key).hexdigest() != anchor.signer_fingerprint:
            raise RecoveryAuthorityError("denied: historical signer continuity is not established")
        manifest = open_recovery_bundle(
            self._custody.bundle_path(anchor), anchor=anchor, public_key=self._public_key,
            recovery_key=self._key, destination=workspace / "previous",
        )
        members = {(member.owner_id, member.kind): member for member in manifest.members}
        grant_member = members.get((_READ_GRANTS, "deny_state"))
        active = members.get(("active", "suppression"))
        archived = members.get(("archived", "suppression"))
        snapshot = members.get(("storage-owner", "control_snapshot"))
        command_member = members.get(COMMAND_GRANT_DENIAL_MEMBER)
        source_release_member = members.get(SOURCE_RELEASE_DENIAL_MEMBER)
        provider_member = members.get(PROVIDER_AUTHORITY_MEMBER)
        if grant_member is None or active is None or archived is None or snapshot is None or any(
            member.schema_version != 1 for member in (grant_member, active, archived, snapshot)
        ):
            raise RecoveryAuthorityError("unsupported_configuration: retained authority lacks read-grant denial state")
        position = manifest.members.index(snapshot)
        with ControlDatabase(
            workspace / "previous" / f"member-{position:03d}.snapshot", journal_verifier=self._verify_pinned_journal_signature,
        ) as control:
            state = control.read_control_state()
            publication = control.read_publication_state(anchor.repository_id)
            spool_binding = control.read_managed_spool_binding()
            replacement_activation = control.read_latest_replacement_activation()
            recovery_registration = control.read_recovery_registration()
            if (
                state is None or state.installation_id != anchor.installation_id
                or state.quarantined_reason is not None or state.eligibility_epoch != anchor.eligibility_epoch
                or state.control_revision != anchor.control_revision
                or publication is None or publication.installation_id != anchor.installation_id
                or publication.repository_id != anchor.repository_id
                or publication.payload_digest() != anchor.publication_digest
                or publication.trust_registry_digest != manifest.trust_registry_digest
                or self._service._trust_registry_digest(control=control) != manifest.trust_registry_digest
            ):
                raise RecoveryAuthorityError("integrity_error: retained control state differs from independent anchor")
        command_digest = None
        if command_member is not None:
            position = manifest.members.index(command_member)
            if command_member.schema_version != 1:
                raise RecoveryAuthorityError("unsupported_configuration: retained command grant denial schema is unknown")
            content = read_private_file(workspace / "previous" / f"member-{position:03d}.snapshot", limit=command_member.size_bytes)
            command_denials = CommandGrantDenialSnapshot.model_validate(decode_recovery_json(content))
            command_digest = command_denials.digest()
            if command_digest != command_member.source_coordinate:
                raise RecoveryAuthorityError("integrity_error: retained command grant denial coordinate differs")
        source_release_digest = None
        if source_release_member is not None:
            position = manifest.members.index(source_release_member)
            if source_release_member.schema_version != 1:
                raise RecoveryAuthorityError("unsupported_configuration: retained source release denial schema is unknown")
            if source_release_member.size_bytes > MAX_RECOVERY_METADATA_BYTES:
                raise RecoveryAuthorityError("resource_exhausted: retained source release denial inventory exceeds its byte bound")
            content = read_private_file(
                workspace / "previous" / f"member-{position:03d}.snapshot", limit=source_release_member.size_bytes,
            )
            source_release_digest = RuntimeSourceReleaseDenialSnapshot.model_validate(decode_recovery_json(content)).digest()
            if source_release_digest != source_release_member.source_coordinate:
                raise RecoveryAuthorityError("integrity_error: retained source release denial coordinate differs")
        provider_digest = None
        provider_inventory = None
        if provider_member is not None:
            if provider_member.schema_version != 1 or provider_member.size_bytes > MAX_RECOVERY_METADATA_BYTES:
                raise RecoveryAuthorityError("unsupported_configuration: provider authority inventory is unsupported")
            position = manifest.members.index(provider_member)
            content = read_private_file(
                workspace / "previous" / f"member-{position:03d}.snapshot", limit=provider_member.size_bytes,
            )
            provider_inventory = ProviderAuthorityInventory.model_validate(decode_recovery_json(content))
            provider_digest = provider_inventory.digest()
            if provider_digest != provider_member.source_coordinate:
                raise RecoveryAuthorityError("integrity_error: retained provider authority coordinate differs")
        return RetainedReadGrantProof(
            anchor, grant_member.source_coordinate, (active.digest, archived.digest), state, command_digest,
            source_release_digest, provider_digest, publication, spool_binding,
            read_active_authority_member(manifest, workspace / "previous"),
            read_writer_witness_member(manifest, workspace / "previous", provider_inventory),
            read_historical_receipt_issuer(manifest, workspace / "previous"),
            replacement_activation, recovery_registration, provider_inventory,
        )

    def _require_unchanged_authority(
        self, retained: RetainedReadGrantProof, watermark: RecoveryWatermark, *, planned_active_change: bool = False,
    ) -> None:
        if not planned_active_change and retained.active_authority is not None:
            retained.active_authority.require_current(self._service, watermark.publication)
        if retained.writer_witness is not None and retained.writer_witness != _current_writer_witness(self._service, watermark.publication):
            raise RecoveryAuthorityError("needs_reconciliation: live writer witness differs from retained state")
        anchor = retained.anchor
        if retained.command_denial_digest is None:
            if watermark.command_denials.tombstones:
                raise RecoveryAuthorityError("unsupported_configuration: historical custody lacks the live command grant inventory")
        elif retained.command_denial_digest != watermark.command_denials.digest():
            raise RecoveryAuthorityError("needs_reconciliation: live command grants differ from retained state")
        if retained.source_release_denial_digest is None:
            if watermark.source_release_denials.denials:
                raise RecoveryAuthorityError("unsupported_configuration: historical custody lacks the source-release inventory")
        elif retained.source_release_denial_digest != watermark.source_release_denials.digest():
            raise RecoveryAuthorityError("needs_reconciliation: source release denials differ from retained state")
        if retained.provider_authority_digest is None:
            if watermark.provider_authority is not None and watermark.provider_authority.records:
                raise RecoveryAuthorityError("needs_reconciliation: retained recovery bundle lacks live provider authority")
        elif (
            watermark.provider_authority is None or retained.provider_authority_digest != watermark.provider_authority.digest()
        ):
            raise RecoveryAuthorityError("needs_reconciliation: provider authority differs from retained state")
        if (
            anchor.control_revision != watermark.state.control_revision
            or retained.suppression_digests != recovery_suppression_digests(watermark.suppressions)
            or retained.control != watermark.state
        ):
            raise RecoveryAuthorityError("needs_reconciliation: live authority differs from retained control and suppressions")

    def _require_retained_watermark(
        self, retained: RetainedReadGrantProof, watermark: RecoveryWatermark, *, planned_active_change: bool = False,
    ) -> None:
        self._require_unchanged_authority(retained, watermark, planned_active_change=planned_active_change)
        anchor = retained.anchor
        if (
            (anchor.journal_ordinal + 1, anchor.journal_tip) != watermark.position
            or anchor.publication_digest != watermark.publication.payload_digest()
        ):
            raise RecoveryAuthorityError("needs_reconciliation: live authority differs from retained control and suppressions")

    def _require_ordinary_watermark(
        self, retained: RetainedReadGrantProof, watermark: RecoveryWatermark, *, require_read_denials: bool = True,
        planned_active_change: bool = False,
    ) -> None:
        from memorii.core.storage_administration.replacement_restore import require_replacement_live_writer_enrollment

        self._require_unchanged_authority(retained, watermark, planned_active_change=planned_active_change)
        service = self._service
        before, after = retained.publication, watermark.publication
        if watermark.state.mode == "active":
            require_replacement_live_writer_enrollment(service, after)
        registration = service._control.read_recovery_registration()
        if registration is None or registration.after_digest != self._mode_owner_binding(after):
            raise RecoveryAuthorityError("denied: publication suffix lacks the registered custodian")
        if (
            before.data_generation_id != after.data_generation_id
            or before.runtime_history_ancestry != after.runtime_history_ancestry
            or before.trust_registry_digest != after.trust_registry_digest
            or service._trust_registry_digest() != after.trust_registry_digest
            or before.eligibility_epoch != after.eligibility_epoch
            or retained.spool_binding != service._control.read_managed_spool_binding()
            or (require_read_denials and self._registry.recovery_snapshot().digest() != retained.denial_digest)
        ):
            raise RecoveryAuthorityError("needs_reconciliation: publication suffix changed protected authority")
        try:
            service._control.require_ordinary_publication_suffix(
                prior_ordinal=retained.anchor.journal_ordinal, prior_tip=retained.anchor.journal_tip,
                prior_publication_digest=before.payload_digest(), current_position=watermark.position,
                current_publication_digest=after.payload_digest(),
                journal_verifier=self._verify_pinned_journal_signature,
            )
        except ControlJournalChainError as exc:
            raise RecoveryAuthorityError("needs_reconciliation: publication suffix lacks ordinary-write proof") from exc

    def _verify_pinned_journal_signature(self, key_id: str, purpose: str, digest: str, signature: str) -> bool:
        return key_id == self._service._signer_key_id and verify_public_signature(self._public_key, purpose, digest, signature)

    def verify_ordinary_publications(self, *, capability: OwnerCapability) -> OrdinaryRecoveryPublicationProof:
        """Prove signed publication drift without changing or resealing custody."""
        custody, registry, service = self._custody, self._registry, self._service
        require_owner_capability(service, capability)
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".ordinary-recovery-", dir=self._control) as scratch,
        ):
            head = custody.current_sealed()
            retained = self._retained_grant_proof(Path(scratch), head)
            with custody.guard_current_seal(head), service._publication_fence(), registry.recovery_lease():
                custody.require_replacement_cleanup_complete()
                registry.require_recovery_custody(custody._identity[0])
                watermark = self._settled_watermark(capability, read_only=False)
                self._require_ordinary_watermark(retained, watermark)
                service._verified_snapshot_locked()
                ordinal, tip = watermark.position
                return OrdinaryRecoveryPublicationProof(
                    anchor_digest=canonical_json_digest(retained.anchor.model_dump(mode="json")),
                    publication_digest=watermark.publication.payload_digest(),
                    journal_ordinal=ordinal - 1, journal_tip=tip,
                )

    def revoke(
        self, grant_id: str, *, operation_id: str, capability: OwnerCapability, allow_active: bool = False,
    ) -> InstallationRecoveryHead:
        """Apply or finish the matching pending denial and independently seal it."""
        if not grant_id or not 0 < len(operation_id) <= 512:
            raise ValueError("grant id and bounded operation id are required")
        require_owner_capability(self._service, capability)
        custody, registry, service = self._custody, self._registry, self._service
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".read-grant-recovery-", dir=self._control) as scratch,
            custody._writer_lease(), ExitStack() as stack,
        ):
            workspace = Path(scratch)
            current = custody._read()
            retained = self._retained_grant_proof(workspace, current)
            proof = retained.denial_digest
            with service._publication_fence(), registry.recovery_lease():
                watermark = self._settled_watermark(capability, read_only=not allow_active)
                registry.require_recovery_custody(custody._identity[0])
                active = watermark.state.mode == "active"
                if active:
                    if retained.active_authority is None:
                        raise RecoveryAuthorityError("unsupported_configuration: active revocation requires sealed active authority")
                    self._require_ordinary_watermark(
                        retained, watermark, require_read_denials=isinstance(current.payload, SealedRecoveryHead),
                    )
                    service._verified_snapshot_locked()
                else:
                    if watermark.state.mode != "read_only":
                        raise RecoveryAuthorityError("conflict: recovery requires active or read-only mode")
                    self._require_retained_watermark(retained, watermark)
                operations = self._control / "read-grant-recovery"
                ensure_private_directory(operations)
                operation_path = operations / f"{hashlib.sha256(operation_id.encode()).hexdigest()}.json"
                try:
                    plan = ReadGrantRecoveryRevocation.model_validate(decode_recovery_json(
                        read_private_file(operation_path, limit=256 * 1024),
                    ))
                except FileNotFoundError:
                    plan = None
                if plan is not None and (plan.operation_id != operation_id or plan.denial.grant_id != grant_id):
                    raise RecoveryAuthorityError("conflict: operation id identifies a different read-grant denial")
                if isinstance(current.payload, SealedRecoveryHead):
                    before = registry.recovery_snapshot()
                    if before.digest() != proof:
                        raise RecoveryAuthorityError("needs_reconciliation: live read grants differ from retained state")
                    if plan is not None:
                        if current.payload.operation_digest == plan.digest() and current.payload.outcome == "applied":
                            return current
                        if (
                            plan.predecessor != current.digest() or plan.before_digest != before.digest()
                            or plan.before_count != len(before.denials)
                            or plan.local_authority_digest != watermark.digest()
                        ):
                            raise RecoveryAuthorityError("conflict: read-grant recovery operation id was already used")
                    else:
                        plan = self._make_plan(current, before, watermark, grant_id, operation_id)
                        write_private_file(operation_path, plan.model_dump_json().encode("utf-8"), exclusive=True)
                    pending = self._sign(PendingRecoveryHead(
                        predecessor=plan.predecessor, prior_anchor=current.payload.anchor, operation="grant",
                        operation_digest=plan.digest(), participants=(RecoveryParticipantExpectation(
                            participant_id=_READ_GRANTS, revision=plan.before_count, pre_state_digest=plan.before_digest,
                            effect_digest=plan.effect_digest,
                        ),),
                    ))
                    custody._prepare_locked(pending)
                else:
                    pending = current
                    if plan is None:
                        raise RecoveryAuthorityError("needs_reconciliation: pending read-grant operation is unavailable")
                payload = pending.payload
                if not isinstance(payload, PendingRecoveryHead) or (
                    payload.operation != "grant" or payload.operation_digest != plan.digest()
                    or payload.predecessor != plan.predecessor or proof != plan.before_digest
                    or plan.local_authority_digest != watermark.digest()
                    or plan.denial.grant_id != grant_id or payload.participants != (RecoveryParticipantExpectation(
                        participant_id=_READ_GRANTS, revision=plan.before_count, pre_state_digest=plan.before_digest,
                        effect_digest=plan.effect_digest,
                    ),)
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: pending operation is not this read-grant denial")
                denials = registry.apply_recovery_denial(
                    plan.denial, before_digest=plan.before_digest, before_count=plan.before_count,
                    effect_digest=plan.effect_digest, operation_digest=plan.digest(),
                )
                if denials.digest() != plan.effect_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: read-grant denial does not match its planned effect")
                pinned = self._pin_control(stack)
            anchor = self._retain_bundle(workspace, pinned, watermark, denials, receipt_issuer=retained.receipt_issuer)
            successor = self._sign(SealedRecoveryHead(
                anchor=anchor, outcome="applied", predecessor=plan.predecessor,
                pending_digest=pending.digest(), operation_digest=plan.digest(),
            ))
            with service._publication_fence(), registry.recovery_lease():
                if self._settled_watermark(capability, read_only=not allow_active) != watermark or registry.recovery_snapshot() != denials:
                    raise RecoveryAuthorityError("conflict: authority advanced while sealing read-grant denial")
                pinned.require_current(service, watermark.publication)
                custody._seal_locked(successor, effects={_READ_GRANTS: denials.digest()})
            return successor
