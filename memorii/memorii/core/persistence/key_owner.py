"""Opaque local signing-key owner for installation control authority.

Keys live in an owner-only directory outside replaceable application-data
generations, are never persisted inside the data or control databases, and
every signature is domain-separated by purpose so a signature over one
surface cannot be replayed onto another.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)

from memorii.core.persistence.contracts import (
    CATALOG_PROOF_SIGNATURE_PURPOSE,
    RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE,
    RUNTIME_EVENT_BATCH_SIGNATURE_PURPOSE,
    RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
)
from memorii.stores.sqlite.private_storage import read_private_file

INSTALLATION_BACKUP_MANIFEST_SIGNATURE_PURPOSE = (
    "memorii.installation-backup-manifest.v1"
)
RESTORE_STAGING_SIGNATURE_PURPOSE = "memorii.restore-staging.v1"
PARTITION_GENERATION_SIGNATURE_PURPOSE = "memorii.partition-generation.v1"

RUNTIME_CHECKPOINT_SIGNATURE_PURPOSE = "memorii.runtime-checkpoint.v1"

OPERATION_ORIGIN_SIGNATURE_PURPOSE = "memorii.operation-origin.v1"

INSTALLATION_CONTROL_RECOVERY_SIGNATURE_PURPOSE = "memorii.installation-control-recovery.v1"
INSTALLATION_RECOVERY_HEAD_SIGNATURE_PURPOSE = "memorii.installation-recovery-head.v1"
INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE = "memorii.installation-recovery-activation.v1"
COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE = "memorii.command-grant-tombstones.v1"
NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE = "memorii.native-memory-authority.v1"
HISTORICAL_SEMANTIC_RECEIPT_SIGNATURE_PURPOSE = "memorii.historical-semantic-verification-receipt.v1"
RECOVERY_WRITER_PUBLICATION_SIGNATURE_PURPOSE = "memorii.recovery-writer-publication.v1"

_SUPPORTED_PURPOSES = (
    CATALOG_PROOF_SIGNATURE_PURPOSE,
    RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
    RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE,
    INSTALLATION_BACKUP_MANIFEST_SIGNATURE_PURPOSE,
    RESTORE_STAGING_SIGNATURE_PURPOSE,
    PARTITION_GENERATION_SIGNATURE_PURPOSE,
    RUNTIME_CHECKPOINT_SIGNATURE_PURPOSE,
    OPERATION_ORIGIN_SIGNATURE_PURPOSE,
    RUNTIME_EVENT_BATCH_SIGNATURE_PURPOSE,
    INSTALLATION_CONTROL_RECOVERY_SIGNATURE_PURPOSE,
    INSTALLATION_RECOVERY_HEAD_SIGNATURE_PURPOSE,
    INSTALLATION_RECOVERY_ACTIVATION_SIGNATURE_PURPOSE,
    COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE,
    NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
    HISTORICAL_SEMANTIC_RECEIPT_SIGNATURE_PURPOSE,
    RECOVERY_WRITER_PUBLICATION_SIGNATURE_PURPOSE,
)
_KEY_FILE_MODE = 0o600


def _domain_separator(purpose: str) -> bytes:
    return purpose.encode("ascii") + b"\x00"


def verify_public_signature(public_key: bytes, purpose: str, message: str, signature: str) -> bool:
    """Verify a domain-separated signature using only a trusted raw Ed25519 key."""
    LocalSigningKeyOwner._validate_purpose(purpose)
    try:
        verifier = Ed25519PublicKey.from_public_bytes(public_key)
        verifier.verify(bytes.fromhex(signature), _domain_separator(purpose) + message.encode("utf-8"))
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


class LocalSigningKeyOwner:
    """File-backed Ed25519 signer/verifier for one installation owner."""

    def __init__(self, keys_directory: str | Path) -> None:
        self._keys_directory = Path(keys_directory)
        self._keys_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self._keys_directory, 0o700)
        self._private_keys: dict[str, Ed25519PrivateKey] = {}

    def create_key(self, key_id: str) -> str:
        """Provision a new signing key and return its public fingerprint."""
        if not key_id or "/" in key_id or key_id.startswith("."):
            raise ValueError("signing key id must be a plain nonempty label")
        key_path = self._private_key_path(key_id)
        if key_path.exists():
            raise FileExistsError(f"signing key already exists: {key_id}")
        private_key = Ed25519PrivateKey.generate()
        descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _KEY_FILE_MODE)
        try:
            pem = private_key.private_bytes(
                Encoding.PEM,
                PrivateFormat.PKCS8,
                NoEncryption(),
            )
            os.write(descriptor, pem)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        self._private_keys[key_id] = private_key
        return self.public_key_fingerprint(key_id)

    def has_key(self, key_id: str) -> bool:
        return self._private_key_path(key_id).exists()

    def public_key_fingerprint(self, key_id: str) -> str:
        return hashlib.sha256(self.public_key_bytes(key_id)).hexdigest()

    def public_key_bytes(self, key_id: str) -> bytes:
        return self._public_bytes(self._load_private_key(key_id))

    def sign(self, key_id: str, purpose: str, message: str) -> str:
        self._validate_purpose(purpose)
        private_key = self._load_private_key(key_id)
        signature = private_key.sign(_domain_separator(purpose) + message.encode("utf-8"))
        return signature.hex()

    def verify(self, key_id: str, purpose: str, message: str, signature: str) -> bool:
        self._validate_purpose(purpose)
        try:
            public_key = self._load_public_key(key_id)
            public_key.verify(
                bytes.fromhex(signature),
                _domain_separator(purpose) + message.encode("utf-8"),
            )
        except (InvalidSignature, ValueError, TypeError):
            return False
        return True

    def _load_private_key(self, key_id: str) -> Ed25519PrivateKey:
        cached = self._private_keys.get(key_id)
        if cached is not None:
            return cached
        key_path = self._private_key_path(key_id)
        try:
            pem = read_private_file(key_path, limit=8192)
        except OSError as exc:
            raise PermissionError(f"signing key is unavailable: {key_id}") from exc
        try:
            key = load_pem_private_key(pem, password=None)
        except ValueError as exc:
            raise PermissionError(f"signing key is unreadable: {key_id}") from exc
        if not isinstance(key, Ed25519PrivateKey):
            raise PermissionError(f"signing key is not Ed25519: {key_id}")
        self._private_keys[key_id] = key
        return key

    def _load_public_key(self, key_id: str) -> Ed25519PublicKey:
        return self._load_private_key(key_id).public_key()

    def _private_key_path(self, key_id: str) -> Path:
        return self._keys_directory / f"{key_id}.key"

    @staticmethod
    def _public_bytes(private_key: Ed25519PrivateKey) -> bytes:
        return private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    @staticmethod
    def _validate_purpose(purpose: str) -> None:
        if purpose not in _SUPPORTED_PURPOSES:
            raise ValueError(f"unsupported signature purpose: {purpose}")


__all__ = ["LocalSigningKeyOwner"]
