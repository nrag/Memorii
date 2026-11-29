"""Canonical contracts for the first append after an observation writer recovery.

The current custody seal selects the target and predecessor. This codec joins
their verified coordinates without reopening or changing a Profile 3 artifact.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self, TypeVar

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    SemanticWriterCommitBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_evolution.observation_ledger_contracts import ObservationLedgerEntry, ObservationLedgerHead
from memorii.core.memory_evolution.typed_value_decoder_sources import open_canonical_source_root, read_whole_file
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    canonical_contract_value,
    contract_digest,
    restore_closed_wire_enums,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Identity = Annotated[str, Field(min_length=1, max_length=512)]
_Epoch = Annotated[int, Field(ge=1)]
_ServingMode = Literal["verified_semantic", "evidence_only"]
_MAX_ARTIFACT_BYTES = 64 << 10
_MAX_NATIVE_ARTIFACT_BYTES = (2 << 20) + 4_096
_MAX_NATIVE_ARTIFACT_NODES = 64_128
_MAX_NATIVE_ARTIFACT_DEPTH = 96
_MAX_PACKAGE_FILES = 8_192
_MAX_PACKAGE_BYTES = 256 << 20
_MAX_PACKAGE_FILE_BYTES = 32 << 20
_REQUIRED_PACKAGE_PATHS = frozenset({"__init__.py", "core/memory_evolution/observation_recovery.py"})
RECOVERY_NATIVE_AUTHORITY_SCHEMA_ID = "BootstrapGraphNativeReplayAuthorityEvidenceV4"
RECOVERY_NATIVE_CHECKPOINT_SCHEMA_ID = "BootstrapGraphNativeReplayCheckpointEvidenceV4"
_REGISTERED_SCHEMA_IDS = (
    "GovernanceObservationEntry", "GovernanceObservationResult", "NativeObservationRecoveryEntry", "ObservationRecoveryHead",
    RECOVERY_NATIVE_AUTHORITY_SCHEMA_ID, RECOVERY_NATIVE_CHECKPOINT_SCHEMA_ID,
)
_TARGET_SIGNATURE_DOMAIN = b"memorii.observation-ledger.recovery-target-signature.v1\0"
_DigestValue = TypeAdapter(_Digest)

RECOVERY_ENTRY_SOURCE_KIND = "semantic_ingestion_observation_recovery_governance_entry"
RECOVERY_RESULT_SOURCE_KIND = "semantic_ingestion_observation_recovery_governance_result"
RECOVERY_HEAD_SOURCE_KIND = "semantic_ingestion_observation_recovery_head"
RECOVERY_NATIVE_ENTRY_SOURCE_KIND = "semantic_ingestion_observation_recovery_native_entry"


def observation_recovery_entry_record_id(activation_digest: str) -> str:
    return f"semantic_ingestion:observation-ledger:governance-entry:{_DigestValue.validate_python(activation_digest, strict=True)}"


def observation_recovery_head_record_id(activation_digest: str) -> str:
    return f"semantic_ingestion:observation-ledger:recovery-head:{_DigestValue.validate_python(activation_digest, strict=True)}"


class _RecoveryValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")

    @model_validator(mode="before")
    @classmethod
    def require_integer_version(cls, value: object) -> object:
        if isinstance(value, Mapping) and (
            ("schema_version" in value and type(value["schema_version"]) is not int)
            or ("profile_version" in value and type(value["profile_version"]) is not int)
        ):
            raise ValueError("observation recovery versions must be integers")
        return value


class ObservationRecoveryTarget(_RecoveryValue):
    """Coordinates from the independently selected successor publication."""

    profile_version: Literal[4] = 4
    writer_implementation_fingerprint: _Identity
    graph_schema_fingerprint: _Identity
    registry_publication_digest: _Digest
    observation_schema_fingerprint: _Digest
    ledger_codec_fingerprint: _Digest


class ObservationRecoveryTargetManifest(_RecoveryValue):
    """Exact deployment authority for the first additive observation segment."""

    schema_version: Literal[1] = 1
    profile_version: Literal[4] = 4
    installation_id: _Identity
    repository_id: _Identity
    prior_registry_publication_digest: _Digest
    graph_schema_fingerprint: _Identity
    installed_package_digest: _Digest
    trusted_key_fingerprint: _Digest

    def signature_preimage(self) -> bytes:
        return _TARGET_SIGNATURE_DOMAIN + encode_typed_value(canonical_contract_value(self))

    def target(self) -> ObservationRecoveryTarget:
        schema = contract_digest(
            b"memorii.observation-ledger.recovery-target.schemas.v1",
            (_REGISTERED_SCHEMA_IDS, self.installed_package_digest),
        )
        publication = contract_digest(
            b"memorii.observation-ledger.recovery-target.registry.v1",
            (self.prior_registry_publication_digest, schema, self.installed_package_digest),
        )
        return ObservationRecoveryTarget(
            registry_publication_digest=publication,
            graph_schema_fingerprint=self.graph_schema_fingerprint,
            observation_schema_fingerprint=schema,
            ledger_codec_fingerprint=contract_digest(
                b"memorii.observation-ledger.recovery-target.codec.v1",
                (publication, self.installed_package_digest),
            ),
            writer_implementation_fingerprint=contract_digest(
                b"memorii.observation-ledger.recovery-target.writer.v1",
                (publication, self.graph_schema_fingerprint, self.installed_package_digest),
            ),
        )


class SignedObservationRecoveryTarget(_RecoveryValue):
    manifest: ObservationRecoveryTargetManifest
    signature_hex: Annotated[str, Field(pattern=r"^[0-9a-f]{128}$")]

    def digest(self) -> str:
        return contract_digest(b"memorii.observation-ledger.recovery-signed-target.v1", self)


def verify_observation_recovery_target(
    signed: SignedObservationRecoveryTarget,
    *,
    trusted_public_key: bytes,
    expected_target_digest: str,
    installation_id: str,
    repository_id: str,
    prior_registry_publication_digest: str,
    graph_schema_fingerprint: str,
) -> ObservationRecoveryTarget:
    """Join separately selected deployment trust to the loaded target package."""
    signed = SignedObservationRecoveryTarget.model_validate(signed)
    manifest = signed.manifest
    _DigestValue.validate_python(expected_target_digest, strict=True)
    if signed.digest() != expected_target_digest:
        raise ValueError("observation recovery target differs from the selected target")
    if (
        manifest.installation_id != installation_id
        or manifest.repository_id != repository_id
        or manifest.prior_registry_publication_digest != prior_registry_publication_digest
        or manifest.graph_schema_fingerprint != graph_schema_fingerprint
    ):
        raise ValueError("observation recovery target differs from the selected archive scope")
    if type(trusted_public_key) is not bytes or len(trusted_public_key) != 32 or (
        sha256(trusted_public_key).hexdigest() != manifest.trusted_key_fingerprint
    ):
        raise ValueError("observation recovery target uses a different deployment key")
    try:
        Ed25519PublicKey.from_public_bytes(trusted_public_key).verify(
            bytes.fromhex(signed.signature_hex), manifest.signature_preimage(),
        )
    except InvalidSignature as exc:
        raise ValueError("observation recovery target signature is invalid") from exc
    if manifest.installed_package_digest != installed_observation_recovery_package_digest():
        raise ValueError("observation recovery target differs from the installed package")
    return manifest.target()


def installed_observation_recovery_package_digest() -> str:
    """Measure the exact loaded Memorii package under the deployment owner."""
    import memorii

    package_file = getattr(memorii, "__file__", None)
    if not isinstance(package_file, str):
        raise ValueError("observation recovery package root is unavailable")
    root = Path(package_file).parent
    if Path(__file__).parent != root / "core" / "memory_evolution":
        raise ValueError("observation recovery codec is outside the selected package")
    descriptor = open_canonical_source_root(root)
    try:
        first = _measure_package(descriptor)
        if _measure_package(descriptor) != first:
            raise ValueError("observation recovery package changed during verification")
        return first
    finally:
        os.close(descriptor)


def _measure_package(descriptor: int) -> str:
    inventory: list[tuple[str, int, str]] = []
    total_bytes = 0

    def fail(error: OSError) -> None:
        raise error

    directories = os.fwalk(".", onerror=fail, follow_symlinks=False, dir_fd=descriptor)
    for index, (directory, subdirectories, files, current) in enumerate(directories, start=1):
        if index > _MAX_PACKAGE_FILES:
            raise ValueError("observation recovery package exceeds its bound")
        for name in subdirectories:
            if not stat.S_ISDIR(os.stat(name, dir_fd=current, follow_symlinks=False).st_mode):
                raise ValueError("observation recovery package has an unsafe directory")
        if "__pycache__" in subdirectories:
            subdirectories.remove("__pycache__")
        for name in files:
            mode = os.stat(name, dir_fd=current, follow_symlinks=False).st_mode
            if not stat.S_ISREG(mode) or name.endswith(".pyc"):
                raise ValueError("observation recovery package has an unsafe file")
            relative_path = (Path(directory) / name).as_posix()
            raw = read_whole_file(descriptor, relative_path, _MAX_PACKAGE_FILE_BYTES)
            inventory.append((relative_path, len(raw), sha256(raw).hexdigest()))
            total_bytes += len(raw)
            if len(inventory) > _MAX_PACKAGE_FILES or total_bytes > _MAX_PACKAGE_BYTES:
                raise ValueError("observation recovery package exceeds its bound")
    if not _REQUIRED_PACKAGE_PATHS.issubset(relative_path for relative_path, _, _ in inventory):
        raise ValueError("observation recovery package lacks its codec source")
    return contract_digest(b"memorii.observation-ledger.recovery-package.v1", tuple(sorted(inventory)))


class ObservationRecoveryBoundary(_RecoveryValue):
    """The selected archive and exact Profile 3 predecessor of a new writer."""

    schema_version: Literal[1] = 1
    installation_id: _Identity
    repository_id: _Identity
    archive_manifest_digest: _Digest
    archive_publication_digest: _Digest
    archive_generation_id: _Identity
    archive_materialization_digest: _Digest
    historical_receipt_digest: _Digest
    sealed_custody_head_digest: _Digest
    prior_encoded_head_digest: _Digest
    prior_head: ObservationLedgerHead
    prior_registry_publication_digest: _Digest
    prior_observation_schema_fingerprint: _Digest
    prior_ledger_codec_fingerprint: _Digest
    archived_writer_admission_digest: _Digest
    archived_writer_epoch: _Epoch
    archived_runtime_mode: _ServingMode
    retained_writer_witness_digest: _Digest
    retained_writer_admission_digest: _Digest
    retained_writer_epoch: _Epoch
    retained_runtime_mode: _ServingMode
    successor_writer_epoch: _Epoch
    successor_runtime_mode: _ServingMode
    successor_checkpoint_lifecycle_digest: _Digest
    target: ObservationRecoveryTarget

    @model_validator(mode="after")
    def require_monotone_writer(self) -> Self:
        if self.retained_writer_epoch < self.archived_writer_epoch or (
            self.retained_writer_epoch == self.archived_writer_epoch
            and (
                self.retained_writer_admission_digest != self.archived_writer_admission_digest
                or self.retained_runtime_mode != self.archived_runtime_mode
            )
        ):
            raise ValueError("retained writer is older than or divergent from the archive")
        if self.successor_writer_epoch <= self.retained_writer_epoch:
            raise ValueError("observation recovery writer epoch must advance both predecessors")
        if "evidence_only" in (self.retained_runtime_mode, self.archived_runtime_mode) and (
            self.successor_runtime_mode != "evidence_only"
        ):
            raise ValueError("observation recovery cannot relax an evidence-only writer")
        if (
            self.target.registry_publication_digest == self.prior_registry_publication_digest
            or self.target.observation_schema_fingerprint == self.prior_observation_schema_fingerprint
            or self.target.ledger_codec_fingerprint == self.prior_ledger_codec_fingerprint
        ):
            raise ValueError("observation recovery requires its own registered successor target")
        return self

    def activation_digest(self) -> str:
        return contract_digest(b"memorii.observation-ledger.recovery-activation.v1", self)

    def require_prior_head(self, *, encoded_head: bytes, decoded_head: ObservationLedgerHead) -> None:
        """Join archived bytes and the result of the pinned historical decoder."""
        if not encoded_head or (
            sha256(encoded_head).hexdigest() != self.prior_encoded_head_digest or decoded_head != self.prior_head
        ):
            raise ValueError("observation recovery prior head differs from the verified archive")


class GovernanceSemanticCommitments(_RecoveryValue):
    """Commitments from one complete semantic publication and its materialization."""

    graph_revision: _Identity
    graph_state_digest: _Digest
    event_batch_digest: _Digest | None
    reference_ledger_digest: _Digest | None
    temporal_projection_digest: _Digest | None
    trust_projection_digest: _Digest | None
    conflict_replay_digest: _Digest
    checkpoint_digest: _Digest | None
    replay_authority_digest: _Digest

    @model_validator(mode="after")
    def require_projection_pair(self) -> Self:
        if (self.temporal_projection_digest is None) != (self.trust_projection_digest is None):
            raise ValueError("governance observation requires complete projection pointers")
        return self

    def materialized_semantics(self) -> tuple[str | None, ...]:
        return (
            self.graph_revision, self.graph_state_digest, self.event_batch_digest,
            self.reference_ledger_digest, self.temporal_projection_digest,
            self.trust_projection_digest, self.conflict_replay_digest,
        )


class GovernanceSuppressionApplied(_RecoveryValue):
    kind: Literal["applied"] = "applied"
    event_batch_digest: _Digest
    tombstone_set_digest: _Digest


class GovernanceSuppressionAbsent(_RecoveryValue):
    kind: Literal["target_absent"] = "target_absent"
    absence_proof_digest: _Digest


class GovernanceObservationResult(_RecoveryValue):
    """Immutable result of the reviewed suppression against the selected archive."""

    schema_version: Literal[1] = 1
    activation_digest: _Digest
    sequence: _Epoch
    suppression_id: _Digest
    plan_digest: _Digest
    closure_digest: _Digest
    control_effect_digest: _Digest
    before: GovernanceSemanticCommitments
    after: GovernanceSemanticCommitments
    effect: Annotated[GovernanceSuppressionApplied | GovernanceSuppressionAbsent, Field(discriminator="kind")]

    @model_validator(mode="after")
    def require_closed_effect(self) -> Self:
        if isinstance(self.effect, GovernanceSuppressionAbsent):
            if self.after.materialized_semantics() != self.before.materialized_semantics():
                raise ValueError("an absent suppression target cannot change semantic state")
            checkpoint_changed = self.after.checkpoint_digest != self.before.checkpoint_digest
            aggregate_changed = self.after.replay_authority_digest != self.before.replay_authority_digest
            if checkpoint_changed != aggregate_changed or (
                checkpoint_changed and (self.after.checkpoint_digest is None or self.after.event_batch_digest is None)
            ):
                raise ValueError("an absent suppression target must advance its checkpoint and replay together")
        elif (
            self.effect.event_batch_digest != self.after.event_batch_digest
            or self.after.event_batch_digest == self.before.event_batch_digest
            or self.after.graph_revision == self.before.graph_revision
            or self.after.graph_state_digest == self.before.graph_state_digest
            or self.after.reference_ledger_digest is None
            or self.after.reference_ledger_digest == self.before.reference_ledger_digest
            or self.after.checkpoint_digest is None
            or self.after.checkpoint_digest == self.before.checkpoint_digest
            or self.after.replay_authority_digest == self.before.replay_authority_digest
        ):
            raise ValueError("applied suppression requires a new event, graph, reference ledger, checkpoint and replay")
        return self

    def digest(self) -> str:
        return contract_digest(b"memorii.observation-ledger.governance-result.v1", self)

    def record_id(self) -> str:
        digest = contract_digest(
            b"memorii.observation-ledger.governance-result-id.v1",
            (self.activation_digest, self.sequence, self.suppression_id),
        )
        return f"semantic_ingestion:observation-ledger:governance-result:{digest}"


class GovernanceObservationEntry(_RecoveryValue):
    """The globally ordered first entry of the recovered observation writer."""

    schema_version: Literal[1] = 1
    kind: Literal["governance_suppression"] = "governance_suppression"
    boundary: ObservationRecoveryBoundary
    writer: SemanticWriterCommitBinding
    sequence: _Epoch
    previous_entry_digest: _Digest | None
    result_record_id: _Identity
    result_digest: _Digest

    @model_validator(mode="after")
    def require_successor(self) -> Self:
        boundary = self.boundary
        if (
            self.sequence != boundary.prior_head.sequence + 1
            or self.previous_entry_digest != boundary.prior_head.last_entry_digest
        ):
            raise ValueError("governance observation does not extend the archived global ordering")
        if (
            self.writer.activation_digest != boundary.activation_digest()
            or self.writer.expected_writer_epoch != boundary.successor_writer_epoch
            or self.writer.runtime_mode != boundary.successor_runtime_mode
            or self.writer.writer_implementation_fingerprint != boundary.target.writer_implementation_fingerprint
            or self.writer.graph_schema_fingerprint != boundary.target.graph_schema_fingerprint
        ):
            raise ValueError("governance observation writer does not match its successor target")
        return self

    @classmethod
    def create(
        cls, *, boundary: ObservationRecoveryBoundary, writer: SemanticWriterCommitBinding,
        result: GovernanceObservationResult,
    ) -> Self:
        entry = cls(
            boundary=boundary, writer=writer, sequence=boundary.prior_head.sequence + 1,
            previous_entry_digest=boundary.prior_head.last_entry_digest,
            result_record_id=result.record_id(), result_digest=result.digest(),
        )
        entry.require_result(result)
        return entry

    def require_result(self, result: GovernanceObservationResult) -> None:
        if (
            (result.activation_digest, result.sequence) != (self.boundary.activation_digest(), self.sequence)
            or result.record_id() != self.result_record_id
            or result.digest() != self.result_digest
        ):
            raise ValueError("governance observation result differs from its immutable locator")

    def digest(self) -> str:
        return contract_digest(b"memorii.observation-ledger.governance-entry.v1", self)

    def record_id(self) -> str:
        return observation_recovery_entry_record_id(self.boundary.activation_digest())


class NativeObservationRecoveryEntry(_RecoveryValue):
    """A new Profile 4 envelope around the immutable native result body."""

    schema_version: Literal[1] = 1
    target: ObservationRecoveryTarget
    entry: ObservationLedgerEntry

    @model_validator(mode="after")
    def require_successor_body(self) -> Self:
        if (
            self.entry.sequence < 2
            or self.entry.delta.observation_schema_fingerprint != self.target.observation_schema_fingerprint
        ):
            raise ValueError("recovery native observation is outside its successor segment")
        return self

    @classmethod
    def create(cls, entry: ObservationLedgerEntry, *, target: ObservationRecoveryTarget) -> Self:
        return cls(target=target, entry=entry)

    def digest(self) -> str:
        return contract_digest(b"memorii.observation-ledger.recovery-native-entry.v1", self)

    def record_id(self) -> str:
        return "semantic_ingestion:observation-ledger:entry:" + sha256(
            b"memorii.observation-ledger-entry.v1\0"
            + encode_typed_value((self.entry.repository_id, self.entry.delta.observation_delta_id))
        ).hexdigest()


class ObservationRecoveryHead(_RecoveryValue):
    """The selected head for the globally continuous successor segment."""

    schema_version: Literal[1] = 1
    repository_id: _Identity
    activation_digest: _Digest
    sequence: _Epoch
    observation_revision: _Digest
    last_entry_record_id: _Identity
    last_entry_digest: _Digest
    last_result_record_id: _Identity
    last_result_digest: _Digest
    last_delta_id: _Identity | None = None
    last_delta_digest: _Digest | None = None

    @model_validator(mode="after")
    def require_delta_coordinate(self) -> Self:
        if (self.last_delta_id is None) != (self.last_delta_digest is None):
            raise ValueError("recovery observation head has a partial native delta")
        return self

    @classmethod
    def create(cls, entry: GovernanceObservationEntry) -> Self:
        entry = GovernanceObservationEntry.model_validate(entry)
        return cls(
            repository_id=entry.boundary.prior_head.repository_id,
            activation_digest=entry.boundary.activation_digest(),
            sequence=entry.sequence,
            observation_revision=contract_digest(
                b"memorii.observation-ledger.recovery-revision.v1",
                (entry.boundary.prior_head.observation_revision, entry.sequence, entry.digest()),
            ),
            last_entry_record_id=entry.record_id(),
            last_entry_digest=entry.digest(),
            last_result_record_id=entry.result_record_id,
            last_result_digest=entry.result_digest,
        )

    def require_entry(self, entry: GovernanceObservationEntry) -> None:
        if self != self.create(entry):
            raise ValueError("observation recovery head differs from its governance entry")

    @classmethod
    def advance(cls, *, native: NativeObservationRecoveryEntry, previous: ObservationRecoveryHead) -> Self:
        native = NativeObservationRecoveryEntry.model_validate(native)
        previous = cls.model_validate(previous)
        entry = native.entry
        revision = observation_recovery_successor_revision(
            previous, target=native.target, payload_digest=entry.semantic_payload_digest,
        )
        if (
            entry.repository_id != previous.repository_id
            or entry.activation_digest != previous.activation_digest
            or entry.sequence != previous.sequence + 1
            or entry.previous_entry_digest != previous.last_entry_digest
            or entry.delta.observation_revision_before != previous.observation_revision
            or entry.delta.observation_revision_after != revision
        ):
            raise ValueError("recovery native observation does not extend the exact prior head")
        return cls(
            repository_id=entry.repository_id, activation_digest=entry.activation_digest, sequence=entry.sequence,
            observation_revision=revision, last_entry_record_id=native.record_id(), last_entry_digest=native.digest(),
            last_result_record_id=entry.result_locator.immutable_record_id, last_result_digest=entry.result_digest,
            last_delta_id=entry.delta.observation_delta_id, last_delta_digest=entry.delta.delta_digest,
        )

    def digest(self) -> str:
        return contract_digest(b"memorii.observation-ledger.recovery-head.v1", self)

    def record_id(self) -> str:
        return observation_recovery_head_record_id(self.activation_digest)


def observation_recovery_successor_revision(
    previous: ObservationRecoveryHead, *, target: ObservationRecoveryTarget, payload_digest: str,
) -> str:
    """Derive the native successor revision from the Profile 4 envelope head."""
    return contract_digest(
        b"memorii.observation-ledger.recovery-native-revision.v1",
        (
            previous.repository_id, previous.activation_digest, previous.sequence, previous.last_entry_digest,
            previous.observation_revision, target.registry_publication_digest,
            _DigestValue.validate_python(payload_digest, strict=True),
        ),
    )


_RecoveryArtifact = GovernanceObservationEntry | GovernanceObservationResult | NativeObservationRecoveryEntry | ObservationRecoveryHead
_Artifact = TypeVar(
    "_Artifact", GovernanceObservationEntry, GovernanceObservationResult, NativeObservationRecoveryEntry, ObservationRecoveryHead,
)
_RECOVERY_RECORD_KINDS: Mapping[type[_RecoveryArtifact], str] = {
    GovernanceObservationEntry: RECOVERY_ENTRY_SOURCE_KIND,
    GovernanceObservationResult: RECOVERY_RESULT_SOURCE_KIND,
    NativeObservationRecoveryEntry: RECOVERY_NATIVE_ENTRY_SOURCE_KIND,
    ObservationRecoveryHead: RECOVERY_HEAD_SOURCE_KIND,
}


def encode_governance_observation(value: _RecoveryArtifact) -> bytes:
    """Encode one value registered by the successor profile."""
    artifact = type(value)
    if artifact not in _RECOVERY_RECORD_KINDS:
        raise ValueError("governance observation artifact is not registered")
    validated = type(value).model_validate(value)
    encoded = encode_typed_value({
        "profile_version": 4,
        "schema_id": artifact.__name__,
        "body": canonical_contract_value(validated),
    })
    limit = _MAX_NATIVE_ARTIFACT_BYTES if artifact is NativeObservationRecoveryEntry else _MAX_ARTIFACT_BYTES
    if len(encoded) > limit:
        raise ValueError("governance observation artifact exceeds its byte bounds")
    return encoded


def decode_governance_observation(encoded: bytes, *, artifact: type[_Artifact]) -> _Artifact:
    """Read one exact canonical successor record with bounded decoding."""
    native = artifact is NativeObservationRecoveryEntry
    limit = _MAX_NATIVE_ARTIFACT_BYTES if native else _MAX_ARTIFACT_BYTES
    if not encoded or len(encoded) > limit:
        raise ValueError("governance observation artifact exceeds its byte bounds")
    envelope = decode_typed_value(
        encoded, max_nodes=_MAX_NATIVE_ARTIFACT_NODES if native else 512, max_depth=_MAX_NATIVE_ARTIFACT_DEPTH if native else 24,
    )
    if (
        artifact not in _RECOVERY_RECORD_KINDS
        or not isinstance(envelope, Mapping)
        or set(envelope) != {"profile_version", "schema_id", "body"}
        or type(envelope.get("profile_version")) is not int
        or envelope["profile_version"] != 4
        or envelope["schema_id"] != artifact.__name__
    ):
        raise ValueError("governance observation artifact has an unknown successor binding")
    body = restore_closed_wire_enums(envelope["body"]) if native else envelope["body"]
    value = artifact.model_validate(body)
    if encode_governance_observation(value) != encoded:
        raise ValueError("governance observation artifact is not canonical")
    return value


def encode_observation_recovery_record(value: _RecoveryArtifact, *, timestamp: datetime) -> CanonicalMemoryRecord:
    """Emit the internal canonical row for a registered successor artifact."""
    encoded = encode_governance_observation(value)
    source_kind = _RECOVERY_RECORD_KINDS[type(value)]
    return CanonicalMemoryRecord(
        memory_id=value.record_id(),
        domain=MemoryDomain.SEMANTIC,
        text=source_kind,
        content={"artifact": encoded.decode("utf-8")},
        status=CommitStatus.COMMITTED,
        source_kind=source_kind,
        timestamp=timestamp,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def decode_observation_recovery_record(record: CanonicalMemoryRecord, *, artifact: type[_Artifact]) -> _Artifact:
    """Verify the exact internal row before returning its decoded artifact."""
    encoded = record.content.get("artifact")
    if not isinstance(encoded, str):
        raise ValueError("governance observation record lacks its canonical artifact")
    value = decode_governance_observation(encoded.encode("utf-8"), artifact=artifact)
    if record != encode_observation_recovery_record(value, timestamp=record.timestamp):
        raise ValueError("governance observation record differs from its canonical row")
    return value
