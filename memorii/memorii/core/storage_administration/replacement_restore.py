"""Offline managed cutover against an independently retained recovery head."""

from __future__ import annotations

import base64
import hashlib
import os
import shutil
import sqlite3
import stat
import tempfile
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, TypeAdapter, model_serializer

from memorii.core.harness_state.grant_registry import GrantDenialSnapshot, GrantEpochRegistry
from memorii.core.harness_state.write_authority import (
    CommandGrantDenialSnapshot,
    HostCommandAuthorityError,
    ManagedHostCommandAuthority,
)
from memorii.core.memory_evolution.writer_admission import writer_admission_from_record
from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.contracts import (
    InstallationControlJournalEntry,
    InstallationControlState,
    InstalledManagedSpoolBinding,
    PublicationPosition,
    RuntimePublicationState,
    canonical_json_digest,
)
from memorii.core.persistence.key_owner import (
    INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE,
    verify_public_signature,
)
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.provider.runtime_source_release import (
    RuntimeSourceReleaseAuthority,
    RuntimeSourceReleaseDenialSnapshot,
)
from memorii.core.storage_administration.active_authority import (
    ACTIVE_AUTHORITY_MEMBER,
    ActiveAuthorityCommitments,
    read_active_authority_member,
)
from memorii.core.storage_administration.backup_cipher import decrypt_backup_participant
from memorii.core.storage_administration.catalog_policy_recovery import (
    CATALOG_POLICY_MEMBER,
    CatalogPolicyRecoverySnapshot,
    read_catalog_policy_snapshot,
)
from memorii.core.storage_administration.control_recovery_export import (
    COMMAND_GRANT_DENIAL_MEMBER,
    HISTORICAL_RECEIPT_ISSUER_MEMBER,
    MAX_RECOVERY_METADATA_BYTES,
    PROVIDER_AUTHORITY_MEMBER,
    SOURCE_RELEASE_DENIAL_MEMBER,
    export_control_recovery,
    read_historical_receipt_issuer,
    read_recovery_suppressions,
    require_historical_receipt_issuer_scope,
)
from memorii.core.storage_administration.historical_semantic_receipt import (
    HistoricalSemanticArchiveBinding,
    HistoricalSemanticReceiptIssuer,
    HistoricalSemanticVerificationReceipt,
    authenticate_historical_semantic_receipt,
)
from memorii.core.storage_administration.operator import StorageAdministrationOperator
from memorii.core.storage_administration.operator_backup import (
    BackupRestoreOperator,
    InstallationBackupManifest,
    copy_private_restore_media,
    copy_sqlite_backup,
    digest_suppression_snapshot,
    fsync_directory,
    open_backup_snapshot,
    sqlite_snapshot_digest,
    validate_backup_participant,
    verify_recovery_backup,
    verify_staged_backup,
)
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityInventory,
    provider_authority_coordinate,
    read_provider_authority_inventory,
    require_retained_provider_coverage,
    stage_structured_grant_denials,
)
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationControlRecoveryBundle,
    InstallationRecoveryAnchor,
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    decode_recovery_json,
    sign_recovery_head,
)
from memorii.core.storage_administration.recovery_bundle import open_recovery_bundle, seal_recovery_bundle
from memorii.core.storage_administration.replacement_semantics import (
    ReplacementSemanticConfiguration,
    ReplacementSemanticProof,
    stage_replacement_semantic_transition,
)
from memorii.core.storage_administration.service import (
    REPLACEMENT_RECOVERY_QUARANTINE,
    StorageAdministrationService,
)
from memorii.core.storage_administration.suppression_journal import SuppressionRecord
from memorii.core.storage_administration.writer_enrollment import WriterEnrollmentError, WriterEnrollmentRegistry
from memorii.core.storage_administration.writer_recovery_witness import (
    SEMANTIC_WRITER_MEMBER,
    SemanticWriterRecoveryWitness,
    read_observed_writer_record,
    read_retained_writer_witness,
    read_writer_witness_member,
)
from memorii.stores.sqlite.control import ControlDatabase
from memorii.stores.sqlite.partition import PartitionDataRepository
from memorii.stores.sqlite.private_storage import (
    ensure_private_directory,
    read_private_file,
    require_private_directory,
    require_private_file,
    write_private_file,
)

if TYPE_CHECKING:
    from memorii.core.memory_evolution.observation_activation_configuration import (
        VerifiedObservationActivationTargetVariant,
    )
    from memorii.core.memory_evolution.typed_value_registry_history import ProtectedTypedValueRegistryHistory
    from memorii.core.storage_administration.replacement_semantics import VerifiedReplacementSemanticProof

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_ACTIVATION_FILE = "replacement-activation.json"
_CLEANUP_NONCE = ".replacement-cleanup-proof"
_CAP_BYTES = 256 * 1024
_SUPPRESSION_RECORDS = TypeAdapter(tuple[SuppressionRecord, ...])
_PUBLICATION_RECORDS = TypeAdapter(tuple[RuntimePublicationState, ...])


class PriorHostIsolationAttestation(BaseModel):
    """The owner attests fencing outside the authority of the lost host."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    installation_id: str = Field(min_length=1, max_length=512)
    repository_id: str = Field(min_length=1, max_length=512)
    method: Literal["decommissioned", "verified_isolation"]
    evidence_digest: _Digest

    def require_authority(self, anchor: InstallationRecoveryAnchor) -> None:
        if (self.installation_id, self.repository_id) != (anchor.installation_id, anchor.repository_id):
            raise RecoveryAuthorityError("denied: prior-host isolation names a different installation or repository")


class ReplacementRestorePlan(BaseModel):
    """Owner review of exact inputs and acknowledged loss before cutover."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    archive_digest: _Digest
    predecessor: _Digest
    custody_id: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    signer_fingerprint: _Digest
    isolation_attestation: PriorHostIsolationAttestation
    data_loss_acknowledged: Literal[True]
    historical_receipt_digest: _Digest | None = None
    require_historical_replay: Literal[True] | None = None
    semantic_target_digest: _Digest | None = None
    semantic_target_key_fingerprint: _Digest | None = None
    semantic_suppression_id: _Digest | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        data = serialize(self)
        if self.historical_receipt_digest is None:
            data.pop("historical_receipt_digest", None)
        if self.require_historical_replay is None:
            data.pop("require_historical_replay", None)
        if self.semantic_target_digest is None:
            data.pop("semantic_target_digest", None)
        if self.semantic_target_key_fingerprint is None:
            data.pop("semantic_target_key_fingerprint", None)
        if self.semantic_suppression_id is None:
            data.pop("semantic_suppression_id", None)
        return data

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))


class AnchoredDataWatermark(BaseModel):
    """Data coordinates verified against the current independently sealed bundle."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    publication_digest: _Digest
    generation_id: str
    partition_ordinal: int
    runtime_position: PublicationPosition
    memory_write_revision: int
    memory_data_revision: int


class ReplacementRestorePreview(BaseModel):
    """The exact data watermark available to the operator for review."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plan: ReplacementRestorePlan
    plan_digest: _Digest
    archive_runtime_revision: int
    archive_memory_write_revision: int
    archive_control_revision: int
    current_control_revision: int
    latest_anchored_data: AnchoredDataWatermark
    latest_publication_differs_from_archive: bool
    post_anchor_history: Literal["unknown"] = "unknown"


def _require_separate_replacement_locations(destination: Path, custody: IndependentRecoveryCustody, *inputs: Path) -> None:
    if destination.absolute() != destination.resolve():
        raise RecoveryAuthorityError("denied: replacement destination must use its canonical path")
    resolved = (custody.directory.resolve(), *(path.resolve() for path in inputs))
    if any(destination.is_relative_to(path) or path.is_relative_to(destination) for path in resolved):
        raise RecoveryAuthorityError("denied: replacement destination overlaps recovery inputs")
    if any(custody.directory.resolve().is_relative_to(path) or path.is_relative_to(custody.directory.resolve())
           for path in resolved[1:]):
        raise RecoveryAuthorityError("denied: recovery custody overlaps other recovery inputs")


def plan_replacement_restore(
    *, archive: Path, destination: Path, custody: IndependentRecoveryCustody, trust_key: bytes,
    isolation_attestation: PriorHostIsolationAttestation, data_loss_acknowledged: Literal[True],
    control_recovery_key: bytes,
    historical_receipt: HistoricalSemanticVerificationReceipt | None = None,
    require_historical_replay: bool = False,
    semantic_target_digest: str | None = None,
    semantic_target_key_fingerprint: str | None = None,
    semantic_suppression_id: str | None = None,
) -> ReplacementRestorePreview:
    """Bind the reviewed source and isolated destination to independent authority."""
    require_private_directory(destination.parent)
    _require_separate_replacement_locations(destination, custody, archive)
    custody.require_replacement_cleanup_complete()
    if destination.exists() or destination.is_symlink():
        raise RecoveryAuthorityError("conflict: replacement requires an absent destination")
    predecessor = custody.current_sealed()
    assert isinstance(predecessor.payload, SealedRecoveryHead)
    anchor = predecessor.payload.anchor
    isolation_attestation.require_authority(anchor)
    if hashlib.sha256(trust_key).hexdigest() != anchor.signer_fingerprint:
        raise RecoveryAuthorityError("denied: review trust does not match independent authority")
    manifest = verify_recovery_backup(archive, public_key=trust_key)
    if (
        manifest.installation_id != anchor.installation_id
        or manifest.publication_digest is None
        or manifest.control_revision > anchor.control_revision
        or manifest.eligibility_epoch > anchor.eligibility_epoch
    ):
        raise RecoveryAuthorityError("denied: archive is outside the selected recovery authority")
    if historical_receipt is not None:
        historical_receipt = HistoricalSemanticVerificationReceipt.model_validate(historical_receipt)
        if (
            historical_receipt.archive.installation_id != anchor.installation_id
            or historical_receipt.archive.repository_id != anchor.repository_id
            or historical_receipt.archive.archive_manifest_digest != manifest.manifest_digest
            or historical_receipt.archive.publication_digest != manifest.publication_digest
            or historical_receipt.archive.publication_signer_fingerprint != anchor.signer_fingerprint
        ):
            raise RecoveryAuthorityError("integrity_error: historical semantic receipt names another archive")
    if len({value is None for value in (semantic_target_digest, semantic_target_key_fingerprint, semantic_suppression_id)}) != 1:
        raise RecoveryAuthorityError("invalid_request: semantic recovery requires a target, deployment key and suppression")
    if semantic_target_key_fingerprint == anchor.signer_fingerprint:
        raise RecoveryAuthorityError("denied: semantic deployment approval requires a distinct key")
    require_historical_replay = require_historical_replay or semantic_target_digest is not None
    if require_historical_replay and (historical_receipt is None or historical_receipt.checkpoint_membership is None):
        raise RecoveryAuthorityError("denied: historical replay requires a checkpoint membership receipt")
    plan = ReplacementRestorePlan(
        archive_digest=manifest.manifest_digest, predecessor=predecessor.digest(),
        custody_id=anchor.custody_id, destination=str(destination), signer_fingerprint=anchor.signer_fingerprint,
        isolation_attestation=isolation_attestation, data_loss_acknowledged=data_loss_acknowledged,
        historical_receipt_digest=None if historical_receipt is None else historical_receipt.digest(),
        require_historical_replay=True if require_historical_replay else None,
        semantic_target_digest=semantic_target_digest, semantic_target_key_fingerprint=semantic_target_key_fingerprint,
        semantic_suppression_id=semantic_suppression_id,
    )
    with tempfile.TemporaryDirectory(prefix=".replacement-preview-", dir=destination.parent) as scratch:
        verified = Path(scratch) / "authority"
        bundle = open_recovery_bundle(
            custody.bundle_path(anchor), anchor=anchor, public_key=trust_key, recovery_key=control_recovery_key,
            destination=verified,
        )
        if historical_receipt is not None:
            issuer = read_historical_receipt_issuer(bundle, verified)
            if issuer is None:
                raise RecoveryAuthorityError("denied: historical semantic receipt issuer is not enrolled")
            authenticate_historical_semantic_receipt(
                historical_receipt, expected_archive=historical_receipt.archive, issuer=issuer,
            )
        if semantic_suppression_id is not None:
            matches = tuple(
                entry for index, member in enumerate(bundle.members)
                if member.kind == "suppression" and member.owner_id in ("active", "archived")
                for entry in _SUPPRESSION_RECORDS.validate_python(_bounded_record(verified / f"member-{index:03d}.snapshot"))
                if entry.suppression_id == semantic_suppression_id
            )
            if len(matches) != 1:
                raise RecoveryAuthorityError("denied: reviewed semantic suppression is absent or ambiguous in custody")
        for index, member in enumerate(bundle.members):
            if (member.owner_id, member.kind) == ("storage-owner", "finalized_publications"):
                publications = _PUBLICATION_RECORDS.validate_python(
                    _bounded_record(verified / f"member-{index:03d}.snapshot"),
                )
                break
        else:
            raise RecoveryAuthorityError("integrity_error: independently anchored data watermark is missing")
    if (
        len(publications) != 1 or publications[0].payload_digest() != anchor.publication_digest
        or (publications[0].installation_id, publications[0].repository_id, publications[0].data_generation_id)
        != (anchor.installation_id, anchor.repository_id, bundle.generation_id)
    ):
        raise RecoveryAuthorityError("integrity_error: independently anchored data watermark does not match")
    if custody.current() != predecessor:
        raise RecoveryAuthorityError("conflict: independent authority changed during review")
    latest = publications[0]
    return ReplacementRestorePreview(
        plan=plan, plan_digest=plan.digest(), archive_runtime_revision=manifest.runtime_revision,
        archive_memory_write_revision=manifest.memory_write_revision, archive_control_revision=manifest.control_revision,
        current_control_revision=anchor.control_revision,
        latest_anchored_data=AnchoredDataWatermark(
            publication_digest=anchor.publication_digest, generation_id=latest.data_generation_id,
            partition_ordinal=latest.vector.partition_ordinal, runtime_position=latest.vector.runtime_position,
            memory_write_revision=latest.vector.memory_write_revision, memory_data_revision=latest.vector.memory_data_revision,
        ),
        latest_publication_differs_from_archive=manifest.publication_digest != anchor.publication_digest,
    )


class InstallationRecoveryActivation(BaseModel):
    """Signed local link from an inert root to the planned independent seal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    plan: ReplacementRestorePlan
    pending_head: InstallationRecoveryHead
    publication: RuntimePublicationState
    suppression_snapshots: tuple[_Digest, _Digest]
    managed_spool_digest: _Digest | None = None
    read_grant_denials_digest: _Digest | None = None
    command_grant_denials_digest: _Digest | None = None
    source_release_denials_digest: _Digest | None = None
    provider_authority_digest: _Digest | None = None
    writer_enrollment_digest: _Digest | None = None
    catalog_policy_digest: _Digest | None = None
    semantic_writer_witness_digest: _Digest | None = None
    receipt_issuer: HistoricalSemanticReceiptIssuer | None = None
    historical_receipt: HistoricalSemanticVerificationReceipt | None = None
    semantic_proof: ReplacementSemanticProof | None = None
    activation_state: InstallationControlState
    activation_journal: InstallationControlJournalEntry
    signer_key_id: str = Field(min_length=1)
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        data = serialize(self)
        if self.semantic_writer_witness_digest is None:
            data.pop("semantic_writer_witness_digest", None)
        if self.receipt_issuer is None:
            data.pop("receipt_issuer", None)
        if self.historical_receipt is None:
            data.pop("historical_receipt", None)
        if self.semantic_proof is None:
            data.pop("semantic_proof", None)
        return data

    def unsigned_digest(self) -> str:
        excluded = {"signature"}
        if self.command_grant_denials_digest is None:
            excluded.add("command_grant_denials_digest")
        if self.source_release_denials_digest is None:
            excluded.add("source_release_denials_digest")
        if self.provider_authority_digest is None:
            excluded.add("provider_authority_digest")
        if self.writer_enrollment_digest is None:
            excluded.add("writer_enrollment_digest")
        if self.catalog_policy_digest is None:
            excluded.add("catalog_policy_digest")
        return canonical_json_digest(self.model_dump(mode="json", exclude=excluded))


class _ReplacementCleanupClaim(BaseModel):
    """Authenticate the specific unpublished directory across partial cleanup."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    plan_digest: _Digest
    pending_digest: _Digest
    device: int = Field(ge=0)
    inode: int = Field(gt=0)
    nonce_digest: _Digest
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    def unsigned_digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json", exclude={"signature"}))


def _bounded_record(path: Path, *, limit: int = MAX_RECOVERY_METADATA_BYTES) -> object:
    raw = read_private_file(path, limit=limit + 1)
    if len(raw) > limit:
        raise RecoveryAuthorityError("resource_exhausted: recovery record exceeds limit")
    return decode_recovery_json(raw)


def _materialize_suppressions(source: Path, directory: Path) -> None:
    records = _SUPPRESSION_RECORDS.validate_python(_bounded_record(source))
    identities = {record.suppression_id for record in records}
    if len(identities) != len(records):
        raise RecoveryAuthorityError("integrity_error: duplicate suppression record")
    if any(record.authority_capability_digest is not None for record in records):
        raise RecoveryAuthorityError("denied: recovery suppression contains reusable owner authority")
    ensure_private_directory(directory)
    for record in records:
        write_private_file(
            directory / f"forget-{record.suppression_id}.json",
            record.model_dump_json().encode("utf-8"), exclusive=True,
        )


def _stage_archive(
    owner: BackupRestoreOperator, archive: Path, temporary: Path, *, recovery_key: bytes,
) -> InstallationBackupManifest:
    require_private_directory(archive)
    require_private_file(archive / "backup-complete.json")
    manifest = owner.verify_backup(archive_root=archive)
    if manifest.control_tip_digest is None or manifest.publication_digest is None or len(recovery_key) != 32:
        raise RecoveryAuthorityError("invalid_request: managed replacement requires an exact signed archive")
    key = AESGCM(recovery_key).decrypt(
        base64.b64decode(manifest.key_wrap_nonce, validate=True),
        base64.b64decode(manifest.wrapped_content_key, validate=True),
        None,
    )
    for participant in manifest.participants:
        source = archive / validate_backup_participant(participant)
        require_private_file(source)
        decrypt_backup_participant(
            source, temporary / f"{participant.participant_id}.sqlite3", key=key,
            nonce=base64.b64decode(participant.nonce, validate=True),
            expected_digest=participant.sha256, expected_size=participant.size_bytes,
        )
    return manifest


def _restore_spool(
    binding: InstalledManagedSpoolBinding | None, manifest: InstallationBackupManifest, source: Path, destination: Path,
    publication: RuntimePublicationState,
) -> str | None:
    from memorii.core.harness_state.managed_spool_store import SqliteManagedSpool, managed_spool_store_path

    watermark = manifest.managed_spool
    if (binding is None) != (watermark is None) or (
        binding is not None and watermark is not None and binding.store_id != watermark.store_id
    ):
        raise RecoveryAuthorityError("integrity_error: archived spool differs from independent registration")
    if watermark is None:
        return None
    spool = destination / "spool" / "managed"
    ensure_private_directory(spool.parent)
    ensure_private_directory(spool)
    path = managed_spool_store_path(spool, watermark.store_id)
    copy_private_restore_media(source / "managed-spool.sqlite3", path)
    selected = SqliteManagedSpool(spool, watermark.store_id)
    selected.hold_prior_generation(
        installation_id=publication.installation_id, repository_id=publication.repository_id,
        generation_id=publication.data_generation_id,
    )
    fsync_directory(spool)
    fsync_directory(spool.parent)
    return sqlite_snapshot_digest(path)


def _read_activation(root: Path, trust_key: bytes) -> InstallationRecoveryActivation:
    marker = InstallationRecoveryActivation.model_validate(_bounded_record(root / "control" / _ACTIVATION_FILE, limit=_CAP_BYTES))
    if hashlib.sha256(trust_key).hexdigest() != marker.plan.signer_fingerprint or not verify_public_signature(
        trust_key, INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE, marker.unsigned_digest(), marker.signature,
    ):
        raise RecoveryAuthorityError("integrity_error: replacement activation marker is invalid")
    pending = marker.pending_head.payload
    if not isinstance(pending, PendingRecoveryHead):
        raise RecoveryAuthorityError("integrity_error: replacement activation lacks its pending authority")
    operation = "mode_changed" if marker.writer_enrollment_digest is None else "replacement_activated"
    if (
        marker.activation_journal.operation != operation
        or marker.activation_journal.after_digest
        != _activation_effect_digest(
            marker.activation_state, marker.writer_enrollment_digest,
            marker.catalog_policy_digest, marker.semantic_writer_witness_digest, marker.receipt_issuer, marker.semantic_proof,
        )
    ):
        raise RecoveryAuthorityError("integrity_error: signed replacement activation differs from its state")
    marker.plan.isolation_attestation.require_authority(pending.prior_anchor)
    if marker.receipt_issuer is not None:
        require_historical_receipt_issuer_scope(
            marker.receipt_issuer, installation_id=marker.publication.installation_id,
            repository_id=marker.publication.repository_id, custody_id=marker.plan.custody_id,
            signer_fingerprint=marker.plan.signer_fingerprint,
        )
    receipt = marker.historical_receipt
    if (marker.semantic_proof is None) != (marker.plan.semantic_target_digest is None) or (
        marker.semantic_proof is not None and (
            marker.semantic_proof.target.digest() != marker.plan.semantic_target_digest
            or hashlib.sha256(bytes.fromhex(marker.semantic_proof.target_public_key_hex)).hexdigest()
            != marker.plan.semantic_target_key_fingerprint
            or marker.plan.semantic_suppression_id is None
            or receipt is None
        )
    ):
        raise RecoveryAuthorityError("integrity_error: replacement semantic proof differs from reviewed recovery")
    if (None if receipt is None else receipt.digest()) != marker.plan.historical_receipt_digest:
        raise RecoveryAuthorityError("integrity_error: retained historical semantic receipt differs from the reviewed plan")
    if receipt is not None:
        if marker.receipt_issuer is None:
            raise RecoveryAuthorityError("denied: historical semantic receipt issuer is not enrolled")
        authenticate_historical_semantic_receipt(
            receipt, issuer=marker.receipt_issuer,
            expected_archive=receipt.archive.model_copy(update={
                "installation_id": pending.prior_anchor.installation_id,
                "repository_id": pending.prior_anchor.repository_id,
                "archive_manifest_digest": marker.plan.archive_digest,
                "publication_signer_fingerprint": marker.plan.signer_fingerprint,
            }),
        )
    return marker


def load_replacement_activation_for_authority(
    service: StorageAdministrationService, *, installation_id: str, repository_id: str,
) -> InstallationRecoveryActivation | None:
    root = service.installation_root
    try:
        require_private_file(root / "control" / _ACTIVATION_FILE)
    except FileNotFoundError:
        if service._control.read_latest_replacement_activation() is not None:
            raise RecoveryAuthorityError("integrity_error: signed replacement activation marker is missing") from None
        return None
    marker = _read_activation(root, service._signing.public_key_bytes(service._signer_key_id))
    current = service._control.read_publication_state(repository_id)
    if (
        (marker.publication.installation_id, marker.publication.repository_id) != (installation_id, repository_id)
        or current is None or current.data_generation_id != marker.publication.data_generation_id
    ):
        raise RecoveryAuthorityError("integrity_error: replacement denial proof belongs to different authority")
    return marker


def read_staged_replacement_archive(destination: Path, *, public_key: bytes) -> HistoricalSemanticArchiveBinding:
    """Return the original archive from the authenticated inert replacement."""
    require_private_directory(destination)
    marker = _read_activation(destination, public_key)
    if marker.historical_receipt is None:
        raise RecoveryAuthorityError("denied: staged replacement has no verified historical receipt")
    return marker.historical_receipt.archive


def expected_replacement_command_denials(
    service: StorageAdministrationService, *, installation_id: str, repository_id: str,
) -> str | None:
    """Bind restored command tombstones to their signed replacement, not only its signer."""
    marker = load_replacement_activation_for_authority(service, installation_id=installation_id, repository_id=repository_id)
    return None if marker is None else marker.command_grant_denials_digest


def expected_replacement_source_release_denials(
    service: StorageAdministrationService, publication: RuntimePublicationState,
) -> str | None:
    marker = load_replacement_activation_for_authority(
        service, installation_id=publication.installation_id, repository_id=publication.repository_id,
    )
    return None if marker is None else marker.source_release_denials_digest


def _activation_effect_digest(
    state: InstallationControlState, writer_enrollment_digest: str | None, catalog_policy_digest: str | None = None,
    semantic_writer_witness_digest: str | None = None,
    receipt_issuer: HistoricalSemanticReceiptIssuer | None = None,
    semantic_proof: ReplacementSemanticProof | None = None,
) -> str:
    state_payload = state.model_dump(mode="json")
    if all(value is None for value in (
        writer_enrollment_digest, catalog_policy_digest, semantic_writer_witness_digest, receipt_issuer, semantic_proof,
    )):
        return canonical_json_digest(state_payload)
    effect = {"state": state_payload, "writer_enrollment_digest": writer_enrollment_digest}
    if catalog_policy_digest is not None:
        effect["catalog_policy_digest"] = catalog_policy_digest
    if semantic_writer_witness_digest is not None:
        effect["semantic_writer_witness_digest"] = semantic_writer_witness_digest
    if receipt_issuer is not None:
        effect["receipt_issuer_digest"] = receipt_issuer.digest()
    if semantic_proof is not None:
        effect["semantic_recovery_proof_digest"] = semantic_proof.digest()
    return canonical_json_digest(effect)


def _require_replacement_writer_enrollment(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> None:
    if marker.writer_enrollment_digest is None:
        return
    try:
        WriterEnrollmentRegistry.require_builtin_replacement(
            service.installation_root / "control" / "writers", service._CANONICAL_WRITERS, marker.writer_enrollment_digest,
        )
    except WriterEnrollmentError as exc:
        raise RecoveryAuthorityError("integrity_error: replacement writer enrollment differs from staging") from exc


def require_replacement_live_writer_enrollment(
    service: StorageAdministrationService, publication: RuntimePublicationState,
) -> None:
    """Keep replacements without a sealed built-in writer registry in read-only maintenance."""
    marker = load_replacement_activation_for_authority(
        service, installation_id=publication.installation_id, repository_id=publication.repository_id,
    )
    if marker is not None:
        if marker.writer_enrollment_digest is None:
            raise RecoveryAuthorityError("unsupported_configuration: replacement lacks sealed built-in writer enrollment")
        if service._control.read_latest_replacement_activation() != marker.activation_journal:
            raise RecoveryAuthorityError("integrity_error: replacement writer enrollment lacks its signed activation")
        _require_replacement_writer_enrollment(service, marker)


def _require_inert_root(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> CatalogPolicyRecoverySnapshot | None:
    state = service._control_state()
    expected = marker.activation_state
    publication = marker.publication
    if (
        state.quarantined_reason != REPLACEMENT_RECOVERY_QUARANTINE
        or state.control_revision + 1 != expected.control_revision
        or state.model_copy(update={"quarantined_reason": None, "control_revision": expected.control_revision}) != expected
        or service._control.read_publication_state(publication.repository_id) != publication
        or service._control.next_journal_position() != (marker.activation_journal.revision, marker.activation_journal.prior_digest)
        or marker.activation_journal.before_digest != canonical_json_digest(state.model_dump(mode="json"))
        or marker.activation_journal.after_digest
        != _activation_effect_digest(
            expected, marker.writer_enrollment_digest, marker.catalog_policy_digest,
            marker.semantic_writer_witness_digest, marker.receipt_issuer, marker.semantic_proof,
        )
    ):
        raise RecoveryAuthorityError("integrity_error: inert replacement control changed since staging")
    return _require_replacement_data(service, marker)


def _require_replacement_data(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> CatalogPolicyRecoverySnapshot | None:
    from memorii.core.harness_state.managed_spool_store import managed_spool_store_path

    publication = marker.publication
    if service._control.read_publication_state(publication.repository_id) != publication:
        raise RecoveryAuthorityError("integrity_error: replacement publication changed since staging")
    _require_replacement_writer_enrollment(service, marker)
    control = service.installation_root / "control"
    if marker.read_grant_denials_digest is not None:
        registry = GrantEpochRegistry(control / "grants")
        with registry.recovery_lease():
            registry.require_recovery_custody(marker.plan.custody_id)
            if registry.recovery_snapshot().digest() != marker.read_grant_denials_digest:
                raise RecoveryAuthorityError("integrity_error: replacement read denials changed since staging")
    _replacement_command_denials(service, marker)
    if marker.suppression_snapshots != (
        digest_suppression_snapshot(control / "suppressions"), digest_suppression_snapshot(control / "suppressions-archive"),
    ):
        raise RecoveryAuthorityError("integrity_error: inert replacement suppression changed since staging")
    binding = service._control.read_managed_spool_binding()
    if (binding is None) != (marker.managed_spool_digest is None) or (
        binding is not None and marker.managed_spool_digest != sqlite_snapshot_digest(
            managed_spool_store_path(service.installation_root / "spool" / "managed", binding.store_id),
        )
    ):
        raise RecoveryAuthorityError("integrity_error: inert replacement spool changed since staging")
    root = service.installation_root / "partition"
    with (
        PartitionDataRepository(root / "partition.sqlite3", require_existing=True, protected_storage_root=root) as partition,
        partition.transaction(write=False) as connection,
    ):
        row = partition.read_publication_row(connection)
        if (
            row is None or row["tuple_digest"] != publication.payload_digest()
            or not service._matches_signed_publication(row, publication)
            or not service._matches_materialization(connection, publication, partition=partition)
        ):
            raise RecoveryAuthorityError("integrity_error: inert replacement partition changed since staging")
        try:
            _require_source_release_history(
                _replacement_source_release_denials(service, marker),
                RuntimeSourceReleaseAuthority.recovery_rows_in(connection, partition, publication), publication=publication,
            )
        except RuntimeSourceAuthorityError as exc:
            raise RecoveryAuthorityError("integrity_error: replacement source release inventory is invalid") from exc
        provider = read_replacement_provider_authority(service, marker)
        require_retained_provider_coverage(provider, read_provider_authority_inventory(connection, partition))
        writer = read_replacement_writer_witness(service, marker)
        if marker.semantic_proof is None:
            _require_archived_writer(
                connection, partition, repository_id=publication.repository_id,
                witness=writer, receipt=marker.historical_receipt,
            )
        elif writer is None or (
            writer.record != read_observed_writer_record(connection, partition)
            or writer.admission.activation_digest != marker.semantic_proof.activation_digest
        ):
            raise RecoveryAuthorityError("integrity_error: restored writer differs from sealed semantic succession")
        if marker.catalog_policy_digest is None:
            return None
        catalog_policy = read_catalog_policy_snapshot(connection, partition, repository_id=publication.repository_id)
        if catalog_policy is None or catalog_policy.digest() != marker.catalog_policy_digest:
            raise RecoveryAuthorityError("integrity_error: replacement catalog policy differs from custody")
        catalog_policy.require_inventory(provider)
        return catalog_policy


def _require_archived_writer(
    connection: sqlite3.Connection, partition: PartitionDataRepository, *,
    repository_id: str, witness: SemanticWriterRecoveryWitness | None,
    receipt: HistoricalSemanticVerificationReceipt | None,
) -> None:
    if witness is None and receipt is None:
        return
    archived_writer = read_observed_writer_record(connection, partition)
    if witness is not None:
        witness.require_historical_coverage(archived_writer, repository_id=repository_id)
    if receipt is not None:
        if archived_writer is None:
            raise RecoveryAuthorityError("integrity_error: historical semantic receipt lacks its archived writer")
        admission, _ = writer_admission_from_record(archived_writer)
        if (admission.admission_digest, admission.activation_digest) != (
            receipt.replay.writer_admission_digest, receipt.replay.activation_digest,
        ):
            raise RecoveryAuthorityError("integrity_error: historical semantic receipt differs from the archived writer")


def _provider_authority_path(root: Path) -> Path:
    return root / "control" / "retained-provider-authority.json"


def read_replacement_provider_authority(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> ProviderAuthorityInventory | None:
    path = _provider_authority_path(service.installation_root)
    expected = marker.provider_authority_digest
    try:
        contents = _bounded_record(path)
    except FileNotFoundError as exc:
        if expected is None:
            return None
        raise RecoveryAuthorityError("integrity_error: retained provider authority is missing") from exc
    inventory = ProviderAuthorityInventory.model_validate(contents)
    if inventory.digest() != expected:
        raise RecoveryAuthorityError("integrity_error: retained provider authority differs from the replacement proof")
    return inventory


def _read_provider_authority_member(
    manifest: InstallationControlRecoveryBundle, directory: Path,
) -> ProviderAuthorityInventory | None:
    for position, member in enumerate(manifest.members):
        if (member.owner_id, member.kind) == PROVIDER_AUTHORITY_MEMBER:
            if member.schema_version != 1:
                raise RecoveryAuthorityError("unsupported_configuration: provider authority inventory codec is unknown")
            inventory = ProviderAuthorityInventory.model_validate(
                _bounded_record(directory / f"member-{position:03d}.snapshot"),
            )
            if member.source_coordinate != inventory.digest():
                raise RecoveryAuthorityError("integrity_error: anchored provider authority differs from its coordinate")
            return inventory
    return None


def _writer_witness_path(root: Path) -> Path:
    return root / "control" / "retained-semantic-writer.json"


def read_replacement_writer_witness(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> SemanticWriterRecoveryWitness | None:
    expected = marker.semantic_writer_witness_digest
    try:
        witness = read_retained_writer_witness(_writer_witness_path(service.installation_root))
    except FileNotFoundError as exc:
        if expected is None:
            return None
        raise RecoveryAuthorityError("integrity_error: retained writer witness is missing") from exc
    if witness.digest() != expected:
        raise RecoveryAuthorityError("integrity_error: retained writer witness differs from replacement proof")
    witness.require_inventory(marker.publication.repository_id, read_replacement_provider_authority(service, marker))
    return witness


def _require_source_release_history(
    retained: RuntimeSourceReleaseDenialSnapshot | None, observed: RuntimeSourceReleaseDenialSnapshot,
    *, publication: RuntimePublicationState,
) -> None:
    if retained is not None:
        retained.require_historical_coverage(observed, new_generation_id=publication.data_generation_id)
    elif observed.denials:
        raise RecoveryAuthorityError("unsupported_configuration: historical custody lacks the archived source-release inventory")


def _replacement_source_release_denials(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> RuntimeSourceReleaseDenialSnapshot | None:
    try:
        return RuntimeSourceReleaseAuthority(service).retained_recovery_snapshot(
            expected_digest=marker.source_release_denials_digest,
        )
    except RuntimeSourceAuthorityError as exc:
        raise RecoveryAuthorityError("integrity_error: replacement source release denials are invalid") from exc


def _replacement_command_denials(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
) -> CommandGrantDenialSnapshot | None:
    expected = marker.command_grant_denials_digest
    if expected is None:
        return None
    try:
        denials = ManagedHostCommandAuthority(service).recovery_snapshot(
            installation_id=marker.publication.installation_id, repository_id=marker.publication.repository_id,
            require_deny_only=True,
        )
    except HostCommandAuthorityError as exc:
        raise RecoveryAuthorityError("integrity_error: replacement command grant inventory is invalid") from exc
    if denials.digest() != expected:
        raise RecoveryAuthorityError("integrity_error: replacement command grant denials changed since staging")
    return denials


def _publish_replacement(
    candidate: Path, destination: Path, marker: InstallationRecoveryActivation, custody: IndependentRecoveryCustody,
) -> None:
    custody.require_replacement_cleanup_complete()
    if destination.exists() or destination.is_symlink():
        raise RecoveryAuthorityError("conflict: replacement destination appeared before publish")
    current = custody.current()
    if current.digest() == marker.plan.predecessor:
        custody.prepare(marker.pending_head)
    elif current != marker.pending_head:
        raise RecoveryAuthorityError("conflict: different independent recovery transition")
    os.rename(candidate, destination)
    fsync_directory(destination.parent)


@dataclass(frozen=True)
class HistoricalReplayConfiguration:
    """Independently configured verifier for the archived observation target."""

    registry_history: ProtectedTypedValueRegistryHistory
    activation_target: VerifiedObservationActivationTargetVariant

    @classmethod
    def from_signed_native_deployment(
        cls, raw: bytes, *, public_key: bytes, archive: HistoricalSemanticArchiveBinding,
    ) -> HistoricalReplayConfiguration:
        """Verify the original native deployment against the selected archive."""
        from memorii.core.harness_state.native_memory_authority import (
            NativeMemoryAuthorityError,
            verify_signed_native_deployment,
        )
        from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
            verify_native_historical_observation_configuration,
        )

        if hashlib.sha256(public_key).hexdigest() != archive.publication_signer_fingerprint:
            raise RecoveryAuthorityError("denied: historical native deployment trust differs from the archive signer")
        try:
            deployment = verify_signed_native_deployment(raw, public_key=public_key)
        except NativeMemoryAuthorityError as error:
            raise RecoveryAuthorityError("denied: historical native deployment could not be authenticated") from error
        if (deployment.installation_id, deployment.repository_id, deployment.generation_id) != (
            archive.installation_id, archive.repository_id, archive.generation_id,
        ):
            raise RecoveryAuthorityError("denied: historical native deployment belongs to a different archive")
        history, target = verify_native_historical_observation_configuration(deployment)
        return cls(history, target)

    def verify(
        self, archived_partition: Path, *, archive: HistoricalSemanticArchiveBinding,
        receipt: HistoricalSemanticVerificationReceipt, issuer: HistoricalSemanticReceiptIssuer,
        write_revision: int,
    ) -> None:
        from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
        from memorii.core.memory_evolution.writer_admission import (
            SemanticWriterAdmissionStore,
            bounded_preplanning_ownership_manifest,
        )
        from memorii.core.memory_plane.service import MemoryPlaneService
        from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore

        def require_read_only(connection: sqlite3.Connection) -> None:
            connection.execute("PRAGMA query_only = ON")

        with PartitionDataRepository(
            archived_partition, require_existing=True, protected_storage_root=archived_partition.parent,
            transaction_guard=require_read_only,
        ) as partition:
            plane = MemoryPlaneService(record_store=SqliteMemoryPlaneStore(partition))
            writers = SemanticWriterAdmissionStore(
                plane, bounded_preplanning_ownership_manifest(),
                typed_value_registry_history=self.registry_history,
                observation_activation_target=self.activation_target,
            )
            store = SemanticIngestionAtomicStore(
                plane, writers, typed_value_registry_history=self.registry_history,
                observation_activation_target=self.activation_target,
            )
            store.verify_historical_archived_replay(
                receipt=receipt, expected_archive=archive, issuer=issuer,
                expected_write_revision=write_revision,
            )


def _replacement_suppressions_materialized(
    connection: sqlite3.Connection, data: PartitionDataRepository, suppressions: tuple[SuppressionRecord, ...],
) -> bool:
    """Check that each independently retained closure has its exact directive."""
    from memorii.core.storage_administration.operator_governance import build_semantic_forget_directive
    from memorii.domain.enums import CommitStatus, MemoryDomain

    for suppression in suppressions:
        memory_id = f"semantic_ingestion:revocation:{suppression.suppression_id}"
        row = data.read_current_record_row(connection, memory_id)
        if row is None:
            return False
        record = CanonicalMemoryRecord.model_validate_json(row["record_json"])
        semantic = build_semantic_forget_directive(suppression)
        expected_targets = {
            (target.coordinate_kind, target.coordinate_id)
            for target in suppression.suppressed
            if semantic is None or target.coordinate_kind in {"claim", "entity", "source"}
        }
        plan_digest = suppression.plan_digest if semantic is None else semantic.scope_note_digest
        try:
            targets = tuple((target["coordinate_kind"], target["coordinate_id"]) for target in record.content["revoked_targets"])
            if len(targets) != len(expected_targets) or set(targets) != expected_targets:
                return False
        except (KeyError, TypeError):
            return False
        if (
            record.memory_id != memory_id or record.source_kind != "semantic_ingestion_revocation_directive"
            or record.domain is not MemoryDomain.SEMANTIC or record.status is not CommitStatus.COMMITTED
            or record.content.get("suppression_id") != suppression.suppression_id
            or record.content.get("plan_digest") != plan_digest
        ):
            return False
    return True


def stage_replacement_restore(
    plan: ReplacementRestorePlan, *, custody: IndependentRecoveryCustody,
    archive: Path, bundle: Path, destination: Path, trust_key: bytes,
    retained_signing_keys: Path, data_recovery_key: bytes, control_recovery_key: bytes,
    historical_receipt: HistoricalSemanticVerificationReceipt | None = None,
    historical_replay: HistoricalReplayConfiguration | None = None,
    semantic_recovery: ReplacementSemanticConfiguration | None = None,
) -> InstallationRecoveryActivation:
    """Publish an inert root. A separate verified independent seal gates activation."""
    require_private_directory(destination.parent)
    require_private_directory(retained_signing_keys)
    _require_separate_replacement_locations(destination, custody, archive, retained_signing_keys)
    custody.require_replacement_cleanup_complete()
    if historical_receipt is not None:
        historical_receipt = HistoricalSemanticVerificationReceipt.model_validate(historical_receipt)
    if (None if historical_receipt is None else historical_receipt.digest()) != plan.historical_receipt_digest:
        raise RecoveryAuthorityError("conflict: historical semantic receipt differs from reviewed replacement")
    if (historical_replay is not None) != (plan.require_historical_replay is True):
        raise RecoveryAuthorityError("conflict: historical replay configuration differs from reviewed replacement")
    if historical_replay is not None and (historical_receipt is None or historical_receipt.checkpoint_membership is None):
        raise RecoveryAuthorityError("denied: historical replay requires a checkpoint membership receipt")
    if (None if semantic_recovery is None else semantic_recovery.target.digest()) != plan.semantic_target_digest:
        raise RecoveryAuthorityError("conflict: semantic recovery target differs from reviewed replacement")
    if (None if semantic_recovery is None else hashlib.sha256(semantic_recovery.target_public_key).hexdigest()) != (
        plan.semantic_target_key_fingerprint
    ):
        raise RecoveryAuthorityError("conflict: semantic deployment key differs from reviewed replacement")
    if (semantic_recovery is None) != (plan.semantic_suppression_id is None):
        raise RecoveryAuthorityError("conflict: semantic suppression differs from reviewed replacement")
    if str(destination.absolute()) != plan.destination:
        raise RecoveryAuthorityError("conflict: replacement differs from the reviewed destination")
    if destination.exists() or destination.is_symlink():
        require_private_directory(destination)
        with locked_file(destination.parent / ".replacement-publish.lock", exclusive=True, private=True):
            marker = _read_activation(destination, trust_key)
            if marker.plan != plan:
                raise RecoveryAuthorityError("conflict: published replacement differs from review")
            current = custody.current()
            if current != marker.pending_head:
                _require_activation_seal(current, marker)
            with StorageAdministrationService(destination, signer_key_id=marker.signer_key_id) as service:
                _require_inert_root(service, marker)
        return marker
    prepared = destination.parent / f".replacement-{plan.digest()}"
    if prepared.exists() or prepared.is_symlink():
        require_private_directory(prepared)
        with locked_file(destination.parent / ".replacement-publish.lock", exclusive=True, private=True):
            marker = _read_activation(prepared, trust_key)
            if marker.plan != plan:
                raise RecoveryAuthorityError("conflict: prepared replacement differs from review")
            with StorageAdministrationService(prepared, signer_key_id=marker.signer_key_id) as service:
                _require_inert_root(service, marker)
            _publish_replacement(prepared, destination, marker, custody)
        return marker
    predecessor = custody.current_sealed()
    assert isinstance(predecessor.payload, SealedRecoveryHead)
    anchor = predecessor.payload.anchor
    plan.isolation_attestation.require_authority(anchor)
    if (
        plan.predecessor != predecessor.digest()
        or plan.custody_id != anchor.custody_id
        or plan.signer_fingerprint != anchor.signer_fingerprint
        or hashlib.sha256(trust_key).hexdigest() != anchor.signer_fingerprint
        or bundle.absolute() != custody.bundle_path(anchor).absolute()
    ):
        raise RecoveryAuthorityError("conflict: independent authority changed since review")
    try:
        with ExitStack() as media:
            scratch = media.enter_context(tempfile.TemporaryDirectory(prefix=".managed-replacement-", dir=destination.parent))
            workspace = Path(scratch)
            authority_root = workspace / "authority"
            authority = open_recovery_bundle(
                bundle, anchor=anchor, public_key=trust_key, recovery_key=control_recovery_key,
                destination=authority_root,
            )
            sources = {
                (record.owner_id, record.kind): authority_root / f"member-{position:03d}.snapshot"
                for position, record in enumerate(authority.members)
            }
            # This first reader supports the exact current-format local deny
            # participants. A future owner codec must be explicit. Never ignore
            # a signed authority member that this reader cannot apply.
            recognized = {
                ("storage-owner", "control_snapshot"), ("storage-owner", "control_journal"),
                ("storage-owner", "public_trust"), ("storage-owner", "finalized_publications"),
                ("storage-owner", "participant_inventory"), ("active", "suppression"),
                ("archived", "suppression"),
            }
            read_denial_key = ("read-grants", "deny_state")
            optional_members = {
                read_denial_key, COMMAND_GRANT_DENIAL_MEMBER, SOURCE_RELEASE_DENIAL_MEMBER, PROVIDER_AUTHORITY_MEMBER,
                ACTIVE_AUTHORITY_MEMBER, CATALOG_POLICY_MEMBER, SEMANTIC_WRITER_MEMBER, HISTORICAL_RECEIPT_ISSUER_MEMBER,
            }
            if set(sources) - optional_members != recognized or any(
                member.schema_version != 1 for member in authority.members
            ):
                raise RecoveryAuthorityError("unsupported_configuration: replacement authority codecs are incomplete")
            # The archive authenticates predecessor commitments, but active
            # grants and enrollments must never cross the generation boundary.
            read_active_authority_member(authority, authority_root)
            working = workspace / "replacement"
            control = working / "control"
            keys = control / "keys"
            ensure_private_directory(working)
            ensure_private_directory(control)
            ensure_private_directory(keys)
            copy_private_restore_media(sources["storage-owner", "control_snapshot"], control / "control.sqlite3")
            key_name = f"{authority.signer_key_id}.key"
            if Path(key_name).name != key_name or key_name.startswith("."):
                raise RecoveryAuthorityError("invalid_request: retained signer identity is invalid")
            copy_private_restore_media(retained_signing_keys / key_name, keys / key_name)
            _materialize_suppressions(sources["active", "suppression"], control / "suppressions")
            _materialize_suppressions(sources["archived", "suppression"], control / "suppressions-archive")
            read_denials = None
            if read_denial_key in sources:
                read_denials = GrantDenialSnapshot.model_validate(_bounded_record(sources[read_denial_key]))
                member = next(item for item in authority.members if (item.owner_id, item.kind) == read_denial_key)
                if member.source_coordinate != read_denials.digest():
                    raise RecoveryAuthorityError("integrity_error: anchored read deny state does not match its coordinate")
                GrantEpochRegistry(control / "grants").restore_recovery_snapshot(read_denials, custody_id=anchor.custody_id)
            command_denials = None
            if COMMAND_GRANT_DENIAL_MEMBER in sources:
                command_denials = CommandGrantDenialSnapshot.model_validate(_bounded_record(sources[COMMAND_GRANT_DENIAL_MEMBER]))
                member = next(item for item in authority.members if (item.owner_id, item.kind) == COMMAND_GRANT_DENIAL_MEMBER)
                if member.source_coordinate != command_denials.digest():
                    raise RecoveryAuthorityError("integrity_error: anchored command grant denials do not match their coordinate")
            source_release_denials = None
            if SOURCE_RELEASE_DENIAL_MEMBER in sources:
                source_release_denials = RuntimeSourceReleaseDenialSnapshot.model_validate(
                    _bounded_record(sources[SOURCE_RELEASE_DENIAL_MEMBER]),
                )
                member = next(item for item in authority.members if (item.owner_id, item.kind) == SOURCE_RELEASE_DENIAL_MEMBER)
                if member.source_coordinate != source_release_denials.digest():
                    raise RecoveryAuthorityError("integrity_error: anchored source release denials do not match their coordinate")
            provider_authority = _read_provider_authority_member(authority, authority_root)
            writer_witness = read_writer_witness_member(authority, authority_root, provider_authority)
            receipt_issuer = read_historical_receipt_issuer(authority, authority_root)
            catalog_policy = None
            if CATALOG_POLICY_MEMBER in sources:
                catalog_policy = CatalogPolicyRecoverySnapshot.model_validate(_bounded_record(sources[CATALOG_POLICY_MEMBER]))
                member = next(item for item in authority.members if (item.owner_id, item.kind) == CATALOG_POLICY_MEMBER)
                if member.source_coordinate != catalog_policy.digest():
                    raise RecoveryAuthorityError("integrity_error: anchored catalog policy differs from its coordinate")
                catalog_policy.require_partition(anchor.repository_id)
                catalog_policy.require_inventory(provider_authority)
            staged_archive = workspace / "archive"
            ensure_private_directory(staged_archive)
            with StorageAdministrationService(working, signer_key_id=authority.signer_key_id) as service:
                if service._signing.public_key_bytes(authority.signer_key_id) != trust_key:
                    raise RecoveryAuthorityError("denied: retained signer does not match independent authority")
                state = service._control_state()
                journal = service._control.read_journal()
                current = service._control.read_publication_state(anchor.repository_id)
                binding = service._control.read_managed_spool_binding()
                if (
                    current is None or state.quarantined_reason is not None
                    or state.installation_id != anchor.installation_id
                    or state.control_revision != anchor.control_revision
                    or state.eligibility_epoch != anchor.eligibility_epoch
                    or (len(journal), journal[-1].entry_digest if journal else "") != (anchor.journal_ordinal, anchor.journal_tip)
                    or current.payload_digest() != anchor.publication_digest
                    or current.data_generation_id != authority.generation_id
                    or service._trust_registry_digest() != authority.trust_registry_digest
                    or service._control.read_pending_intent(anchor.repository_id) is not None
                    or _bounded_record(sources["storage-owner", "control_journal"]) != [item.model_dump(mode="json") for item in journal]
                    or _bounded_record(sources["storage-owner", "public_trust"])
                    != [item.model_dump(mode="json") for item in service._control.list_trust_entries()]
                    or _bounded_record(sources["storage-owner", "finalized_publications"]) != [current.model_dump(mode="json")]
                    or _bounded_record(sources["storage-owner", "participant_inventory"])
                    != {"managed_spool": None if binding is None else binding.model_dump(mode="json")}
                ):
                    raise RecoveryAuthorityError("integrity_error: current control differs from its anchored inventory")
                generation_change = service._control.read_generation_change(anchor.repository_id)
                if generation_change is not None and generation_change.phase == "prepared":
                    raise RecoveryAuthorityError("needs_reconciliation: independent generation transition is unresolved")

                operator = BackupRestoreOperator(StorageAdministrationOperator(service))
                source_manifest = _stage_archive(operator, archive, staged_archive, recovery_key=data_recovery_key)
                if source_manifest.manifest_digest != plan.archive_digest:
                    raise RecoveryAuthorityError("conflict: archive differs from reviewed replacement")
                source = verify_staged_backup(service, staged_archive, source_manifest)
                if (
                    source.publication.repository_id != anchor.repository_id
                    or source.publication.vector.partition_ordinal > current.vector.partition_ordinal
                    or source_manifest.control_revision > anchor.control_revision
                    or all(item.entry_digest != source.control_tip_digest for item in journal)
                ):
                    raise RecoveryAuthorityError("integrity_error: archive control is not an ancestor of the anchored root")
                if historical_receipt is not None:
                    if receipt_issuer is None:
                        raise RecoveryAuthorityError("denied: historical semantic receipt issuer is not enrolled")
                    archive_binding = HistoricalSemanticArchiveBinding(
                        installation_id=source.publication.installation_id,
                        repository_id=source.publication.repository_id,
                        archive_manifest_digest=source_manifest.manifest_digest,
                        publication_digest=source.publication.payload_digest(),
                        publication_signer_fingerprint=anchor.signer_fingerprint,
                        generation_id=source.publication.data_generation_id,
                        materialization_digest=source.publication.manifest_digest,
                    )
                    authenticate_historical_semantic_receipt(
                        historical_receipt, issuer=receipt_issuer, expected_archive=archive_binding,
                    )
                    if historical_replay is not None and semantic_recovery is None:
                        historical_replay.verify(
                            staged_archive / "partition.sqlite3", archive=archive_binding,
                            receipt=historical_receipt, issuer=receipt_issuer,
                            write_revision=source.publication.vector.memory_write_revision,
                        )
                partition_root = working / "partition"
                ensure_private_directory(partition_root)
                target = partition_root / "partition.sqlite3"
                copy_private_restore_media(staged_archive / "partition.sqlite3", target)
                semantic_proof = None
                settled_suppression_epochs = 0
                if semantic_recovery is not None:
                    if (
                        receipt_issuer is None or historical_receipt is None or historical_replay is None
                        or writer_witness is None or provider_authority is None
                    ):
                        raise RecoveryAuthorityError("denied: semantic succession lacks its archived custody evidence")
                    with (
                        PartitionDataRepository(target, require_existing=True, protected_storage_root=partition_root) as data,
                        data.transaction(write=False) as connection,
                    ):
                        _require_archived_writer(
                            connection, data, repository_id=source.publication.repository_id,
                            witness=writer_witness, receipt=historical_receipt,
                        )
                    retained_suppressions = tuple(
                        item for directory in (control / "suppressions", control / "suppressions-archive")
                        for item in read_recovery_suppressions(directory)
                    )
                    suppressions = tuple(
                        item for item in retained_suppressions if item.suppression_id == plan.semantic_suppression_id
                    )
                    if len(suppressions) != 1:
                        raise RecoveryAuthorityError("denied: exactly one reviewed suppression must be in current custody")
                    suppression = suppressions[0]
                    journal_matches = tuple(
                        item for item in journal
                        if item.revision == suppression.control_journal_position and item.operation == "logical_forget_applied"
                    )
                    if len(journal_matches) != 1:
                        raise RecoveryAuthorityError("denied: suppression effect is absent from the sealed journal")
                    semantic_proof = stage_replacement_semantic_transition(
                        target, service=service, plan=plan, archive=historical_receipt.archive,
                        receipt=historical_receipt, issuer=receipt_issuer,
                        archive_write_revision=source.publication.vector.memory_write_revision,
                        historical=historical_replay, configuration=semantic_recovery,
                        retained_writer=writer_witness, suppression=suppression, suppression_effect=journal_matches[0],
                        custody=custody, predecessor=predecessor, trust_key=trust_key,
                    )
                    with (
                        PartitionDataRepository(target, require_existing=True, protected_storage_root=partition_root) as data,
                        data.transaction(write=False) as connection,
                    ):
                        successor_record = read_observed_writer_record(connection, data)
                        # Pending increments count logical-forget effects. Only
                        # settle them when this generation covers every retained
                        # suppression, including effects outside the new append.
                        if (
                            0 < state.pending_epoch_increments <= len({item.suppression_id for item in retained_suppressions})
                            and _replacement_suppressions_materialized(connection, data, retained_suppressions)
                        ):
                            settled_suppression_epochs = state.pending_epoch_increments
                    if successor_record is None:
                        raise RecoveryAuthorityError("integrity_error: semantic successor writer is absent")
                    writer_witness = SemanticWriterRecoveryWitness(repository_id=anchor.repository_id, record=successor_record)
                    coordinate = provider_authority_coordinate(successor_record)
                    provider_authority = ProviderAuthorityInventory(records=tuple(
                        coordinate if item.record_id_digest == coordinate.record_id_digest else item
                        for item in provider_authority.records
                    ))
                    writer_witness.require_inventory(anchor.repository_id, provider_authority)
                    with PartitionDataRepository(
                        target, require_existing=True, protected_storage_root=partition_root,
                    ) as data:
                        stage_structured_grant_denials(data, provider_authority)
                publication = operator._prepare_restored_generation(
                    target, source=source.publication, live=current, preview_digest=plan.digest(),
                    require_upgrade=False, raw_payloads=False, catalog_policy=catalog_policy,
                    settled_suppression_epochs=settled_suppression_epochs,
                )
                spool_digest = _restore_spool(binding, source_manifest, staged_archive, working, publication)
                with (
                    PartitionDataRepository(target, require_existing=True, protected_storage_root=partition_root) as data,
                    data.transaction(write=False) as connection,
                ):
                    if not service._matches_materialization(connection, publication, partition=data):
                        raise RecoveryAuthorityError("integrity_error: replacement data closure is invalid")
                    _require_source_release_history(
                        source_release_denials,
                        RuntimeSourceReleaseAuthority.recovery_rows_in(connection, data, publication), publication=publication,
                    )
                    require_retained_provider_coverage(
                        provider_authority, read_provider_authority_inventory(connection, data),
                    )
                    if semantic_proof is None:
                        _require_archived_writer(
                            connection, data, repository_id=publication.repository_id,
                            witness=writer_witness, receipt=historical_receipt,
                        )
                    if catalog_policy is not None and read_catalog_policy_snapshot(
                        connection, data, repository_id=publication.repository_id,
                    ) != catalog_policy:
                        raise RecoveryAuthorityError("integrity_error: restored catalog policy differs from custody")
                candidate = state.model_copy(update={
                    "mode": "read_only", "control_revision": state.control_revision + 1,
                    "eligibility_epoch": publication.eligibility_epoch,
                    "pending_epoch_increments": state.pending_epoch_increments - settled_suppression_epochs,
                    "quarantined_reason": REPLACEMENT_RECOVERY_QUARANTINE,
                })
                service._control.write_finalized_publication(
                    anchor.repository_id, publication, candidate,
                    service._journal_entry(
                        operation="publication_finalized", before_digest=current.payload_digest(),
                        after_digest=publication.payload_digest(),
                    ),
                )
                if command_denials is not None:
                    ManagedHostCommandAuthority(service).restore_recovery_snapshot(
                        command_denials, installation_id=anchor.installation_id, repository_id=anchor.repository_id,
                    )
                if source_release_denials is not None:
                    RuntimeSourceReleaseAuthority(service).restore_recovery_snapshot(source_release_denials)
                if provider_authority is not None:
                    write_private_file(
                        _provider_authority_path(working), provider_authority.model_dump_json().encode(), exclusive=True,
                    )
                if writer_witness is not None:
                    write_private_file(
                        _writer_witness_path(working), writer_witness.model_dump_json().encode(), exclusive=True,
                    )
                writer_enrollment_digest = WriterEnrollmentRegistry.stage_builtin_replacement(
                    control / "writers", service._CANONICAL_WRITERS,
                )
                ready = candidate.model_copy(update={
                    "control_revision": candidate.control_revision + 1, "quarantined_reason": None,
                })
                catalog_policy_digest = None if catalog_policy is None else catalog_policy.digest()
                writer_witness_digest = None if writer_witness is None else writer_witness.digest()
                entry = service._journal_entry(
                    operation="replacement_activated", before_digest=canonical_json_digest(candidate.model_dump(mode="json")),
                    after_digest=_activation_effect_digest(
                        ready, writer_enrollment_digest, catalog_policy_digest, writer_witness_digest, receipt_issuer, semantic_proof,
                    ),
                )
                pending = sign_recovery_head(
                    PendingRecoveryHead(
                        predecessor=plan.predecessor, prior_anchor=anchor, operation="generation",
                        operation_digest=plan.digest(), participants=(RecoveryParticipantExpectation(
                            participant_id="storage-owner", revision=state.control_revision, pre_state_digest=anchor.journal_tip,
                            effect_digest=entry.entry_digest,
                        ),),
                    ),
                    signer=service._signing, signer_key_id=authority.signer_key_id,
                )
                activation = InstallationRecoveryActivation(
                    plan=plan, pending_head=pending, publication=publication, activation_state=ready,
                    suppression_snapshots=(
                        digest_suppression_snapshot(control / "suppressions"),
                        digest_suppression_snapshot(control / "suppressions-archive"),
                    ), managed_spool_digest=spool_digest,
                    read_grant_denials_digest=None if read_denials is None else read_denials.digest(),
                    command_grant_denials_digest=None if command_denials is None else command_denials.digest(),
                    source_release_denials_digest=None if source_release_denials is None else source_release_denials.digest(),
                    provider_authority_digest=None if provider_authority is None else provider_authority.digest(),
                    writer_enrollment_digest=writer_enrollment_digest,
                    catalog_policy_digest=catalog_policy_digest,
                    semantic_writer_witness_digest=writer_witness_digest,
                    receipt_issuer=receipt_issuer,
                    historical_receipt=historical_receipt,
                    semantic_proof=semantic_proof,
                    activation_journal=entry, signer_key_id=authority.signer_key_id, signature="0" * 128,
                )
                activation = activation.model_copy(update={"signature": service._signing.sign(
                    authority.signer_key_id, INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE, activation.unsigned_digest(),
                )})
                activation_bytes = activation.model_dump_json().encode("utf-8")
                if len(activation_bytes) > _CAP_BYTES:
                    raise RecoveryAuthorityError("resource_exhausted: replacement activation exceeds its byte bound")
                write_private_file(control / _ACTIVATION_FILE, activation_bytes, exclusive=True)

            sqlite_snapshot_digest(control / "control.sqlite3")
            fsync_directory(control)
            fsync_directory(partition_root)
            fsync_directory(working)
            with locked_file(destination.parent / ".replacement-publish.lock", exclusive=True, private=True):
                if prepared.exists() or prepared.is_symlink():
                    raise RecoveryAuthorityError("conflict: a prepared replacement already exists")
                os.rename(working, prepared)
                fsync_directory(destination.parent)
                # No decrypted source or authority workspace may survive the
                # independent prepare or public-root rename crash cuts.
                media.close()
                _publish_replacement(prepared, destination, activation, custody)
            return activation
    except (HostCommandAuthorityError, InvalidTag, OSError, RuntimeSourceAuthorityError, ValueError) as exc:
        raise RecoveryAuthorityError("integrity_error: replacement inputs could not be verified") from exc


def _read_cleanup_claim(
    path: Path, *, plan_digest: str, pending_digest: str | None, trust_key: bytes,
) -> _ReplacementCleanupClaim | None:
    try:
        claim = _ReplacementCleanupClaim.model_validate(_bounded_record(path, limit=_CAP_BYTES))
    except FileNotFoundError:
        return None
    if claim.plan_digest != plan_digest or claim.pending_digest != pending_digest or not verify_public_signature(
        trust_key, INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE, claim.unsigned_digest(), claim.signature,
    ):
        raise RecoveryAuthorityError("integrity_error: replacement cleanup claim does not match this abort")
    return claim


def _claim_cleanup_clone(
    path: Path, *, prepared: Path, marker: InstallationRecoveryActivation, service: StorageAdministrationService,
) -> _ReplacementCleanupClaim:
    proof = prepared / _CLEANUP_NONCE
    try:
        nonce = read_private_file(proof, limit=33)
    except FileNotFoundError:
        nonce = os.urandom(32)
        # Both the destination and custody leases are held. Atomic replacement
        # avoids leaving a two-link handoff when the writer is interrupted.
        write_private_file(proof, nonce)
    if len(nonce) != 32:
        raise RecoveryAuthorityError("integrity_error: replacement cleanup proof is invalid")
    # Retry can find a nonce whose rename completed before the directory fsync.
    fsync_directory(prepared)
    identity = prepared.lstat()
    claim = _ReplacementCleanupClaim(
        plan_digest=marker.plan.digest(), pending_digest=marker.pending_head.digest(),
        device=identity.st_dev, inode=identity.st_ino, nonce_digest=hashlib.sha256(nonce).hexdigest(),
        signature="0" * 128,
    )
    claim = claim.model_copy(update={"signature": service._signing.sign(
        marker.signer_key_id, INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE, claim.unsigned_digest(),
    )})
    write_private_file(path, claim.model_dump_json().encode("utf-8"))
    return claim


def _require_cleanup_identity(identity: os.stat_result, claim: _ReplacementCleanupClaim) -> None:
    if (identity.st_dev, identity.st_ino) != (claim.device, claim.inode):
        raise RecoveryAuthorityError("integrity_error: unpublished replacement cleanup directory was substituted")


def _discard_replacement_clone(path: Path, claim: _ReplacementCleanupClaim) -> None:
    require_private_directory(path)
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _require_cleanup_identity(os.fstat(descriptor), claim)
        children = os.listdir(descriptor)
        if children:
            proof = os.open(_CLEANUP_NONCE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
            with os.fdopen(proof, "rb") as nonce_file:
                if not stat.S_ISREG(os.fstat(nonce_file.fileno()).st_mode) or (
                    hashlib.sha256(nonce_file.read(33)).hexdigest() != claim.nonce_digest
                ):
                    raise RecoveryAuthorityError("integrity_error: unpublished replacement cleanup proof was substituted")
            if not shutil.rmtree.avoids_symlink_attacks:
                raise RecoveryAuthorityError("unsupported_configuration: secure descriptor-relative cleanup is unavailable")
            for child in children:
                if child == _CLEANUP_NONCE:
                    continue
                child_stat = os.stat(child, dir_fd=descriptor, follow_symlinks=False)
                if stat.S_ISDIR(child_stat.st_mode):
                    shutil.rmtree(child, dir_fd=descriptor)
                else:
                    os.unlink(child, dir_fd=descriptor)
            os.fsync(descriptor)
            os.unlink(_CLEANUP_NONCE, dir_fd=descriptor)
            os.fsync(descriptor)
        _require_cleanup_identity(path.lstat(), claim)
        path.rmdir()
        fsync_directory(path.parent)
    finally:
        os.close(descriptor)


def abort_unpublished_replacement(
    plan: ReplacementRestorePlan, *, destination: Path, custody: IndependentRecoveryCustody,
    trust_key: bytes, control_recovery_key: bytes,
) -> InstallationRecoveryHead:
    """Seal an exact no-effect abort and discard only the unpublished clone."""
    require_private_directory(destination.parent)
    _require_separate_replacement_locations(destination, custody)
    if str(destination.absolute()) != plan.destination:
        raise RecoveryAuthorityError("conflict: replacement differs from the reviewed destination")
    prepared = destination.parent / f".replacement-{plan.digest()}"
    discarded = destination.parent / f".replacement-aborted-{plan.digest()}"
    with (
        locked_file(destination.parent / ".replacement-publish.lock", exclusive=True, private=True),
        custody._writer_lease(),
    ):
        if destination.exists() or destination.is_symlink():
            raise RecoveryAuthorityError("conflict: published replacement requires forward reconciliation")
        current = custody._read()
        payload = current.payload
        if isinstance(payload, SealedRecoveryHead) and (
            payload.outcome == "aborted" and payload.predecessor == plan.predecessor
            and payload.operation_digest == plan.digest()
        ):
            prior, successor, pending_digest = payload.anchor, current, payload.pending_digest
        elif isinstance(payload, PendingRecoveryHead) and (
            payload.operation == "generation" and payload.predecessor == plan.predecessor
            and payload.operation_digest == plan.digest()
        ):
            prior, successor, pending_digest = payload.prior_anchor, None, current.digest()
        else:
            raise RecoveryAuthorityError("conflict: replacement is not the exact pending cutover")
        claim_path = custody.replacement_cleanup_path
        claim = _read_cleanup_claim(
            claim_path, plan_digest=plan.digest(), pending_digest=pending_digest, trust_key=trust_key,
        )
        plan.isolation_attestation.require_authority(prior)
        with tempfile.TemporaryDirectory(prefix=".replacement-abort-", dir=destination.parent) as scratch:
            open_recovery_bundle(
                custody.bundle_path(prior), anchor=prior, public_key=trust_key, recovery_key=control_recovery_key,
                destination=Path(scratch) / "verified",
            )
        if prepared.exists() or prepared.is_symlink() or successor is None:
            require_private_directory(prepared)
            if claim is not None:
                _require_cleanup_identity(prepared.lstat(), claim)
            elif successor is not None:
                raise RecoveryAuthorityError("integrity_error: aborted replacement cleanup claim is missing")
            marker = _read_activation(prepared, trust_key)
            if marker.plan != plan or marker.pending_head.digest() != pending_digest:
                raise RecoveryAuthorityError("conflict: prepared replacement differs from review")
            if discarded.exists() or discarded.is_symlink():
                raise RecoveryAuthorityError("conflict: replacement cleanup destination already exists")
            with StorageAdministrationService(prepared, signer_key_id=marker.signer_key_id) as service:
                _require_inert_root(service, marker)
                if successor is None:
                    if claim is None:
                        claim = _claim_cleanup_clone(claim_path, prepared=prepared, marker=marker, service=service)
                    successor = sign_recovery_head(
                        SealedRecoveryHead(
                            anchor=prior, predecessor=plan.predecessor, pending_digest=pending_digest,
                            operation_digest=plan.digest(), outcome="aborted",
                        ),
                        signer=service._signing, signer_key_id=marker.signer_key_id,
                    )
                    custody._seal_locked(successor, effects={})
            os.rename(prepared, discarded)
            fsync_directory(destination.parent)
        if discarded.exists() or discarded.is_symlink():
            if claim is None:
                raise RecoveryAuthorityError("integrity_error: aborted replacement cleanup claim is missing")
            _discard_replacement_clone(discarded, claim)
        if claim is not None:
            claim_path.unlink()
            fsync_directory(custody.directory)
        assert successor is not None
        return successor


def _require_activation_seal(
    sealed: InstallationRecoveryHead, marker: InstallationRecoveryActivation,
) -> SealedRecoveryHead:
    if not isinstance(sealed.payload, SealedRecoveryHead):
        raise RecoveryAuthorityError("needs_reconciliation: replacement authority is pending")
    successor = sealed.payload
    anchor = successor.anchor
    expected = marker.activation_state
    publication = marker.publication
    if (
        successor.outcome != "applied" or successor.pending_digest != marker.pending_head.digest()
        or successor.predecessor != marker.plan.predecessor or successor.operation_digest != marker.plan.digest()
        or anchor.custody_id != marker.plan.custody_id or anchor.signer_fingerprint != marker.plan.signer_fingerprint
        or anchor.installation_id != publication.installation_id or anchor.repository_id != publication.repository_id
        or anchor.publication_digest != publication.payload_digest() or anchor.control_revision != expected.control_revision
        or anchor.eligibility_epoch != expected.eligibility_epoch
        or marker.activation_journal.after_digest
        != _activation_effect_digest(
            expected, marker.writer_enrollment_digest, marker.catalog_policy_digest,
            marker.semantic_writer_witness_digest, marker.receipt_issuer, marker.semantic_proof,
        )
        or (anchor.journal_ordinal, anchor.journal_tip)
        != (marker.activation_journal.revision, marker.activation_journal.entry_digest)
    ):
        raise RecoveryAuthorityError("conflict: independent seal differs from the prepared replacement")
    return successor


def _snapshot_successor(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation, scratch: Path,
    catalog_policy: CatalogPolicyRecoverySnapshot | None,
) -> tuple[InstallationControlRecoveryBundle, tuple[Path, ...]]:
    destination = scratch / "control.sqlite3"
    with open_backup_snapshot(service.control_path()) as source:
        source.execute("SELECT id FROM installation_control").fetchone()
        copy_sqlite_backup(source, destination)
    with ControlDatabase(destination, journal_verifier=service._verify_journal_signature) as control:
        control.write_control_state(marker.activation_state, marker.activation_journal)
        control.validate_journal()
    sqlite_snapshot_digest(destination)
    root = service.installation_root / "control"
    denials = None
    if marker.read_grant_denials_digest is not None:
        registry = GrantEpochRegistry(root / "grants")
        with registry.recovery_lease():
            denials = registry.recovery_snapshot()
    return export_control_recovery(
        service, snapshot=destination, state=marker.activation_state, publication=marker.publication,
        custody_id=marker.plan.custody_id, output=scratch, grant_denials=denials,
        command_denials=_replacement_command_denials(service, marker),
        source_release_denials=_replacement_source_release_denials(service, marker),
        provider_authority=read_replacement_provider_authority(service, marker),
        catalog_policy=catalog_policy,
        writer_witness=read_replacement_writer_witness(service, marker),
        receipt_issuer=marker.receipt_issuer,
        active_authority=ActiveAuthorityCommitments.capture_inert_replacement(service, marker.publication),
        suppressions=(
            read_recovery_suppressions(root / "suppressions"),
            read_recovery_suppressions(root / "suppressions-archive"),
        ),
    )


def _verify_successor_authority(
    *, custody: IndependentRecoveryCustody, anchor: InstallationRecoveryAnchor,
    trust_key: bytes, control_recovery_key: bytes, destination: Path,
    marker: InstallationRecoveryActivation,
) -> ActiveAuthorityCommitments | None:
    manifest = open_recovery_bundle(
        custody.bundle_path(anchor), anchor=anchor, public_key=trust_key,
        recovery_key=control_recovery_key, destination=destination,
    )
    inventory = _read_provider_authority_member(manifest, destination)
    writer = read_writer_witness_member(manifest, destination, inventory)
    if (writer.digest() if writer is not None else None) != marker.semantic_writer_witness_digest:
        raise RecoveryAuthorityError("integrity_error: sealed successor writer witness differs from the replacement proof")
    if read_historical_receipt_issuer(manifest, destination) != marker.receipt_issuer:
        raise RecoveryAuthorityError("integrity_error: sealed successor historical receipt issuer differs from the replacement proof")
    return read_active_authority_member(manifest, destination)


def verify_replacement_marker_semantics(
    service: StorageAdministrationService, marker: InstallationRecoveryActivation,
    historical: HistoricalReplayConfiguration | None, trust_key: bytes,
    *, current_publication: RuntimePublicationState | None = None,
) -> VerifiedReplacementSemanticProof | None:
    """Reconstruct the semantic context selected by an authenticated replacement marker."""
    from memorii.core.storage_administration.replacement_semantics import verify_replacement_semantic_proof

    proof = marker.semantic_proof
    if proof is None:
        return
    receipt, issuer = marker.historical_receipt, marker.receipt_issuer
    if historical is None or receipt is None or issuer is None:
        raise RecoveryAuthorityError("denied: semantic activation requires the verified historical replay configuration")
    control = service.installation_root / "control"
    suppressions = tuple(
        item for directory in (control / "suppressions", control / "suppressions-archive")
        for item in read_recovery_suppressions(directory)
        if item.suppression_id == marker.plan.semantic_suppression_id
    )
    if len(suppressions) != 1:
        raise RecoveryAuthorityError("integrity_error: reviewed suppression is missing from the sealed generation")
    suppression = suppressions[0]
    effects = tuple(
        item for item in service._control.read_journal()
        if item.revision == suppression.control_journal_position and item.operation == "logical_forget_applied"
    )
    if len(effects) != 1:
        raise RecoveryAuthorityError("integrity_error: historical suppression control effect is absent")
    return verify_replacement_semantic_proof(
        service.installation_root / "partition" / "partition.sqlite3", proof=proof, plan=marker.plan, receipt=receipt, issuer=issuer,
        historical=historical, trust_key=trust_key, suppression=suppression, suppression_effect=effects[0],
        activation_write_revision=marker.publication.vector.memory_write_revision,
        current_write_revision=None if current_publication is None else current_publication.vector.memory_write_revision,
    )


def seal_staged_replacement(
    destination: Path, *, custody: IndependentRecoveryCustody, trust_key: bytes, control_recovery_key: bytes,
    historical_replay: HistoricalReplayConfiguration | None = None,
) -> InstallationRecoveryHead:
    """Retain the exact successor bundle before recording the independent seal."""
    require_private_directory(destination)
    marker = _read_activation(destination, trust_key)
    if marker.plan.destination != str(destination.absolute()):
        raise RecoveryAuthorityError("conflict: replacement root differs from reviewed destination")
    with (
        tempfile.TemporaryDirectory(prefix=".replacement-successor-", dir=destination.parent) as scratch,
        custody._writer_lease(),
        StorageAdministrationService(destination, signer_key_id=marker.signer_key_id) as service,
        service._publication_fence(),
    ):
        current = custody._read()
        verified = Path(scratch) / "verified-successor"
        if current != marker.pending_head:
            anchor = _require_activation_seal(current, marker).anchor
            _require_replacement_writer_enrollment(service, marker)
            read_replacement_writer_witness(service, marker)
            if marker.semantic_proof is not None:
                _require_replacement_data(service, marker)
                verify_replacement_marker_semantics(service, marker, historical_replay, trust_key)
            _verify_successor_authority(
                custody=custody, anchor=anchor, trust_key=trust_key, control_recovery_key=control_recovery_key,
                destination=verified, marker=marker,
            )
            return current
        catalog_policy = _require_inert_root(service, marker)
        verify_replacement_marker_semantics(service, marker, historical_replay, trust_key)
        manifest, sources = _snapshot_successor(service, marker, Path(scratch), catalog_policy)
        anchor = manifest.anchor()
        path = custody.bundle_path(anchor)
        if not (path.exists() or path.is_symlink()):
            seal_recovery_bundle(
                manifest, sources=sources, destination=path,
                recovery_key=control_recovery_key, public_key=trust_key,
            )
        _verify_successor_authority(
            custody=custody, anchor=anchor, trust_key=trust_key, control_recovery_key=control_recovery_key,
            destination=verified, marker=marker,
        )
        successor = sign_recovery_head(
            SealedRecoveryHead(
                anchor=anchor, predecessor=marker.plan.predecessor, pending_digest=marker.pending_head.digest(),
                operation_digest=marker.plan.digest(), outcome="applied",
            ),
            signer=service._signing, signer_key_id=marker.signer_key_id,
        )
        custody._seal_locked(successor, effects={"storage-owner": marker.activation_journal.entry_digest})
        return successor


def activate_sealed_replacement(
    destination: Path, *, custody: IndependentRecoveryCustody, trust_key: bytes, control_recovery_key: bytes,
    historical_replay: HistoricalReplayConfiguration | None = None,
) -> None:
    """Make the exact inert generation read-only once its sealed successor exists."""
    require_private_directory(destination)
    marker = _read_activation(destination, trust_key)
    if marker.plan.destination != str(destination.absolute()):
        raise RecoveryAuthorityError("conflict: replacement root differs from reviewed destination")
    sealed = custody.current_sealed()
    anchor = _require_activation_seal(sealed, marker).anchor
    with tempfile.TemporaryDirectory(prefix=".replacement-verify-", dir=destination.parent) as scratch:
        active = _verify_successor_authority(
            custody=custody, anchor=anchor, trust_key=trust_key, control_recovery_key=control_recovery_key,
            destination=Path(scratch) / "verified", marker=marker,
        )
    expected = marker.activation_state
    with (
        custody.guard_current_seal(sealed),
        StorageAdministrationService(destination, signer_key_id=marker.signer_key_id) as service,
        service._publication_fence(),
    ):
        if (
            service._control_state() == expected
            and service._control.next_journal_position() == (anchor.journal_ordinal + 1, anchor.journal_tip)
        ):
            _require_replacement_data(service, marker)
            verify_replacement_marker_semantics(service, marker, historical_replay, trust_key)
            if active is not None:
                active.require_current(service, marker.publication)
            return
        _require_inert_root(service, marker)
        verify_replacement_marker_semantics(service, marker, historical_replay, trust_key)
        if active is not None:
            active.require_current(service, marker.publication)
        service._control.write_control_state(expected, marker.activation_journal)
