"""Signed historical semantic verification for one exact recovery archive."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    ValidationError,
    field_validator,
    model_serializer,
    model_validator,
)

from memorii.core.memory_evolution.historical_checkpoint_membership import HistoricalCheckpointMembership
from memorii.core.persistence.contracts import canonical_json_digest
from memorii.core.persistence.key_owner import (
    HISTORICAL_SEMANTIC_RECEIPT_SIGNATURE_PURPOSE,
    LocalSigningKeyOwner,
    verify_public_signature,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError, decode_recovery_json

_Identity = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,511}$")]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Signature = Annotated[str, Field(pattern=r"^[0-9a-f]{128}$")]
MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES = 192 << 10


class _ReceiptRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always", strict=True)


class _VersionedReceiptRecord(_ReceiptRecord):
    @field_validator("protocol_version", mode="before", check_fields=False)
    @classmethod
    def require_integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("historical receipt version must be an integer")
        return value


class HistoricalSemanticArchiveBinding(_ReceiptRecord):
    """Archive and exact signed SQLite publication verified by the archive owner."""

    installation_id: _Identity
    repository_id: _Identity
    archive_manifest_digest: _Digest
    publication_digest: _Digest
    publication_signer_fingerprint: _Digest
    generation_id: _Identity
    materialization_digest: _Digest


class HistoricalSemanticReplayBinding(_ReceiptRecord):
    """Replay coordinates derived by the historical verifier from one archive."""

    writer_admission_digest: _Digest
    activation_digest: _Digest
    observation_head_digest: _Digest
    checkpoint_lifecycle_digest: _Digest
    checkpoint_key_id: _Identity
    checkpoint_key_fingerprint: _Digest
    registry_history_digest: _Digest
    graph_state_digest: _Digest
    replay_inventory_digest: _Digest
    checkpoint_membership_digest: _Digest | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        data = serialize(self)
        if self.checkpoint_membership_digest is None:
            data.pop("checkpoint_membership_digest", None)
        return data


class HistoricalSemanticReceiptIssuer(_VersionedReceiptRecord):
    """Public issuer enrollment selected by the independently verified custody owner."""

    protocol_version: Literal[1] = 1
    installation_id: _Identity
    repository_id: _Identity
    custody_id: _Identity
    enrollment_revision: Annotated[int, Field(ge=1)]
    signer_key_id: _Identity
    public_key_hex: _Digest

    @property
    def public_key(self) -> bytes:
        return bytes.fromhex(self.public_key_hex)

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def require_archive_scope(self, archive: HistoricalSemanticArchiveBinding) -> None:
        if (self.installation_id, self.repository_id) != (archive.installation_id, archive.repository_id):
            raise RecoveryAuthorityError("denied: historical receipt issuer belongs to another archive scope")
        if hashlib.sha256(self.public_key).hexdigest() == archive.publication_signer_fingerprint:
            raise RecoveryAuthorityError("denied: historical receipt issuer must be separate from the publication signer")


class HistoricalSemanticVerificationReceipt(_VersionedReceiptRecord):
    protocol_version: Literal[1, 2] = 1
    archive: HistoricalSemanticArchiveBinding
    replay: HistoricalSemanticReplayBinding
    issuer_enrollment_digest: _Digest
    signer_key_id: _Identity
    signature: _Signature
    checkpoint_membership: HistoricalCheckpointMembership | None = None

    @model_validator(mode="after")
    def _require_membership_binding(self) -> HistoricalSemanticVerificationReceipt:
        membership = self.checkpoint_membership
        replay = self.replay
        if self.protocol_version == 1:
            if membership is not None or replay.checkpoint_membership_digest is not None:
                raise ValueError("historical receipt v1 cannot carry checkpoint membership")
        elif membership is None or (
            membership.digest(), membership.key_id, membership.key_fingerprint, membership.lifecycle_digest,
        ) != (
            replay.checkpoint_membership_digest, replay.checkpoint_key_id, replay.checkpoint_key_fingerprint,
            replay.checkpoint_lifecycle_digest,
        ):
            raise ValueError("historical checkpoint membership differs from its receipt binding")
        return self

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        data = serialize(self)
        if self.checkpoint_membership is None:
            data.pop("checkpoint_membership", None)
        return data

    def unsigned_digest(self) -> str:
        return canonical_json_digest({
            "protocol_version": self.protocol_version,
            "archive_digest": canonical_json_digest(self.archive.model_dump(mode="json")),
            "replay_digest": canonical_json_digest(self.replay.model_dump(mode="json")),
            "issuer_enrollment_digest": self.issuer_enrollment_digest,
            "signer_key_id": self.signer_key_id,
        })

    def digest(self) -> str:
        return canonical_json_digest({"unsigned_digest": self.unsigned_digest(), "signature": self.signature})


def issue_historical_semantic_receipt(
    *, archive: HistoricalSemanticArchiveBinding, replay: HistoricalSemanticReplayBinding,
    issuer: HistoricalSemanticReceiptIssuer, signer: LocalSigningKeyOwner,
    checkpoint_membership: HistoricalCheckpointMembership | None = None,
) -> HistoricalSemanticVerificationReceipt:
    """Seal the historical owner's verified result with its independently enrolled key."""
    issuer = HistoricalSemanticReceiptIssuer.model_validate(issuer)
    archive = HistoricalSemanticArchiveBinding.model_validate(archive)
    issuer.require_archive_scope(archive)
    if signer.public_key_bytes(issuer.signer_key_id) != issuer.public_key:
        raise RecoveryAuthorityError("denied: historical receipt signing key differs from its enrollment")
    unsigned = HistoricalSemanticVerificationReceipt(
        protocol_version=1 if checkpoint_membership is None else 2,
        archive=archive, replay=replay, issuer_enrollment_digest=issuer.digest(),
        signer_key_id=issuer.signer_key_id, signature="0" * 128,
        checkpoint_membership=checkpoint_membership,
    )
    return unsigned.model_copy(update={"signature": signer.sign(
        issuer.signer_key_id, HISTORICAL_SEMANTIC_RECEIPT_SIGNATURE_PURPOSE, unsigned.unsigned_digest(),
    )})


def decode_historical_semantic_receipt(data: bytes) -> HistoricalSemanticVerificationReceipt:
    """Decode bounded portable recovery media without accepting duplicate fields."""
    if len(data) > MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES:
        raise RecoveryAuthorityError("resource_exhausted: historical semantic receipt exceeds its byte bound")
    try:
        return HistoricalSemanticVerificationReceipt.model_validate(decode_recovery_json(data))
    except (ValueError, RecursionError) as exc:
        raise RecoveryAuthorityError("integrity_error: historical semantic receipt is malformed") from exc


def authenticate_historical_semantic_receipt(
    receipt: HistoricalSemanticVerificationReceipt,
    *, expected_archive: HistoricalSemanticArchiveBinding, issuer: HistoricalSemanticReceiptIssuer,
) -> HistoricalSemanticReplayBinding:
    """Authenticate against independently selected archive and current issuer evidence."""
    try:
        receipt = HistoricalSemanticVerificationReceipt.model_validate(receipt)
        expected_archive = HistoricalSemanticArchiveBinding.model_validate(expected_archive)
        issuer = HistoricalSemanticReceiptIssuer.model_validate(issuer)
    except ValidationError as exc:
        raise RecoveryAuthorityError("integrity_error: historical semantic receipt or trust is malformed") from exc
    issuer.require_archive_scope(expected_archive)
    if receipt.archive != expected_archive:
        raise RecoveryAuthorityError("integrity_error: historical semantic receipt names another archive")
    if (receipt.signer_key_id, receipt.issuer_enrollment_digest) != (issuer.signer_key_id, issuer.digest()):
        raise RecoveryAuthorityError("denied: historical semantic receipt issuer is not enrolled")
    if not verify_public_signature(
        issuer.public_key, HISTORICAL_SEMANTIC_RECEIPT_SIGNATURE_PURPOSE, receipt.unsigned_digest(), receipt.signature,
    ):
        raise RecoveryAuthorityError("integrity_error: historical semantic receipt signature is invalid")
    return receipt.replay
