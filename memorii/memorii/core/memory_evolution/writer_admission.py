"""Store-owned Section 3.13 writer admission for the bounded writer-safe preplanning slice."""

from __future__ import annotations

import base64
import json
import re
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Any, Literal, Protocol

from memorii.core.memory_evolution.delivery_coordinate_migration import (
    DeliveryCoordinateMigrationActivation,
    DeliveryCoordinateMigrationCertificate,
    DeliveryCoordinateMigrationCheckpoint,
    DeliveryCoordinateMigrationPlan,
    DeliveryCoordinateMigrationTargetProjection,
    activate_migration,
    certify_migration,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    SemanticRecordOwnershipManifest,
    SemanticWriterAdmission,
    SemanticWriterCommitBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_evolution.observation_activation_configuration import (
    ObservationActivationTargetConfigurationError,
    VerifiedLocalLevel2ObservationActivationTarget,
    VerifiedObservationActivationTarget,
    VerifiedObservationActivationTargetVariant,
    VerifiedRetainedObservationActivationTarget,
    revalidate_verified_observation_activation_target,
)
from memorii.core.memory_evolution.typed_value_artifact_reader import (
    ProtectedTypedValueArtifactReaderLimits,
)
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    TypedValueRegistryConfigurationError,
)
from memorii.core.memory_evolution.typed_value_registry_history import (
    ProtectedTypedValueRegistryHistory,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.semantic_control import (
    SEMANTIC_PROJECTION_SOURCE_KINDS,
    is_semantic_control_record,
    semantic_control_class,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import (
    MemoryPlanePrecondition,
    MemoryPlaneRevisionConflictError,
    MemoryPlaneWriteAuthorization,
    RecordAbsentPrecondition,
    RecordDigestPrecondition,
    clone_record,
    record_digest,
)
from memorii.core.persistence.key_owner import (
    RECOVERY_WRITER_PUBLICATION_SIGNATURE_PURPOSE,
    LocalSigningKeyOwner,
    verify_public_signature,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.memory_evolution.observation_activation_runtime import (
        ActivatedObservationArtifactProofContext,
    )
    from memorii.core.memory_evolution.observation_ledger_contracts import (
        ObservationLedgerActivation,
        ObservationLedgerEntry,
        ObservationLedgerHead,
    )
    from memorii.core.memory_evolution.observation_recovery import (
        GovernanceObservationEntry,
        GovernanceObservationResult,
        GovernanceSemanticCommitments,
        ObservationRecoveryBoundary,
        SignedObservationRecoveryTarget,
    )
    from memorii.core.semantic_ingestion.catalog_authority import (
        AuthenticatedPrincipalAgent,
        CatalogAuthorityCoordinate,
        CatalogSelectionPointer,
    )
    from memorii.core.semantic_ingestion.catalog_capture_pin import VerifiedCatalogBundle
    from memorii.core.semantic_ingestion.learned_relation import CatalogPointer
    from memorii.core.storage_administration.recovery_authority import (
        IndependentRecoveryCustody,
        InstallationRecoveryHead,
    )
    from memorii.core.storage_administration.suppression_journal import SuppressionRecord


if TYPE_CHECKING:
    ActivatedObservationSnapshotValidator = Callable[
        [
            tuple[CanonicalMemoryRecord, ...],
            tuple[CanonicalMemoryRecord, ...],
            ActivatedObservationArtifactProofContext,
        ],
        bool,
    ]
else:
    ActivatedObservationSnapshotValidator = Callable[..., bool]

_SEMANTIC_PROJECTION_SOURCE_KINDS = SEMANTIC_PROJECTION_SOURCE_KINDS

_KINDS = (
    frozenset(
        {
            "admitted_source",
            "admission_index",
            "profile_selection",
            "profile_verification",
            "profile_outcome",
            "legacy_delivery_record",
            "preplanning_operation_control",
            "preplanning_introduction",
            "preplanning_artifact_index",
            "preplanning_artifact_closure",
            "operation_control",
            "generation_member",
            "generation_manifest",
            "migration_plan",
            "migration_checkpoint",
            "migration_certificate",
            "authorization_authority",
            "semantic_event_batch",
            "semantic_replay_state",
            "reference_integrity_ledger",
            "accepted_identity_operation",
            "graph_identity_reservation",
            "bootstrap_graph_v3_member",
            "bootstrap_graph_v3_manifest",
            "bootstrap_graph_v3_idempotency",
            "bootstrap_graph_v3_epoch",
            "bootstrap_graph_v3_epoch_head",
            "bootstrap_graph_v3_epoch_transition",
            "bootstrap_graph_v3_terminal_locator",
            "bootstrap_graph_v3_terminal_control",
            "bootstrap_graph_v3_terminal_identity",
            "capability_status",
            "capability_initial_freshness",
            "capability_authorization_checkpoint",
            "capability_monitor_decision",
        }
    )
    | _SEMANTIC_PROJECTION_SOURCE_KINDS
)
_METHODS = frozenset(
    {
        "admit_source",
        "checkpoint_source_progress",
        "persist_terminal_group",
        "finalize_source",
        "checkpoint_bootstrap_graph_transaction_v3",
        "transition_or_find_bootstrap_graph_control_epoch_v3",
        "conditionally_write_records",
        "apply_batch",
        "stage_record",
        "upsert_record",
        "write_records",
        "unit_of_work.commit",
    }
)


class SemanticWriterAdmissionError(ValueError):
    pass


@dataclass(frozen=True)
class PreparedRecoveryWriterSuccession:
    """Writer candidate for an independently authorized recovery publication."""

    archived_binding: SemanticWriterCommitBinding
    retained_binding: SemanticWriterCommitBinding
    successor_binding: SemanticWriterCommitBinding
    successor_record: CanonicalMemoryRecord
    archived_precondition: RecordDigestPrecondition


@dataclass(frozen=True)
class RecoveryWriterPublicationIntent:
    """The custody signer's exact statement over one privately staged CAS."""

    predecessor_digest: str
    plan_digest: str
    activation_digest: str
    write_revision: int
    partition_identity: tuple[int, int]
    current_records_digest: str
    effect_records_digest: str
    signer_key_id: str
    signature: str

    def unsigned_digest(self) -> str:
        return sha256(encode_typed_value((
            self.predecessor_digest, self.plan_digest, self.activation_digest, self.write_revision,
            self.partition_identity, self.current_records_digest, self.effect_records_digest, self.signer_key_id,
        ))).hexdigest()


@dataclass(frozen=True)
class _RecoverySuccessionWriteAuthorization(MemoryPlaneWriteAuthorization):
    intent: RecoveryWriterPublicationIntent


@dataclass(frozen=True)
class SemanticWriterWriteAuthorization(MemoryPlaneWriteAuthorization):
    admission: SemanticWriterAdmission
    manifest: SemanticRecordOwnershipManifest
    owner: object | None
    lease_expires_at: datetime | None = None
    server_now: Callable[[], datetime] | None = None


@dataclass(frozen=True)
class RecoveredNativeRecallGrantWriteAuthorization(MemoryPlaneWriteAuthorization):
    """In-process authorization for exactly two absent native recall grant records."""

    writer: SemanticWriterWriteAuthorization
    record_digests: tuple[tuple[str, str], tuple[str, str]]


@dataclass(frozen=True)
class RecoveredNativeProcessingSourceGrantWriteAuthorization(MemoryPlaneWriteAuthorization):
    """In-process authorization for exactly one absent native processing source grant."""

    writer: SemanticWriterWriteAuthorization
    record_digests: tuple[tuple[str, str]]


_RecoveredNativeGrantAuthorization = (
    RecoveredNativeRecallGrantWriteAuthorization | RecoveredNativeProcessingSourceGrantWriteAuthorization
)


@dataclass(frozen=True)
class SemanticConflictAuthorityAdministrationAuthorization(
    MemoryPlaneWriteAuthorization
):
    owner: object


@dataclass(frozen=True)
class SemanticCatalogAuthorityAdministrationAuthorization(
    MemoryPlaneWriteAuthorization
):
    """Permit the catalog repository's one immutable genesis closure."""

    owner: object


@dataclass(frozen=True)
class SemanticConflictAuthorityAdministrationGrant:
    _issuer: object
    _owner: object


@dataclass(frozen=True)
class SemanticCatalogAuthorityAdministrationGrant:
    _issuer: object
    _owner: object


def bounded_preplanning_ownership_manifest() -> SemanticRecordOwnershipManifest:
    """Return the complete writer-safe preplanning governed-write inventory (legacy name retained)."""
    revision = "semantic-generation-v2"
    return SemanticRecordOwnershipManifest(
        manifest_revision=revision,
        governed_record_kinds=_KINDS,
        semantic_store_methods=_METHODS,
        manifest_digest=sha256(
            encode_typed_value(
                {"manifest_revision": revision, "governed_record_kinds": _KINDS, "semantic_store_methods": _METHODS}
            )
        ).hexdigest(),
    )


def capability_monitoring_predecessor_ownership_manifest() -> SemanticRecordOwnershipManifest:
    """The one retained V2 manifest eligible for read and ledger cutover.

    Capability monitoring added four record kinds without changing the V2
    revision label.  Compatibility therefore binds the whole committed
    predecessor body and digest, never the revision label by itself.
    """
    predecessor_kinds = _KINDS - frozenset({
        "capability_status",
        "capability_initial_freshness",
        "capability_authorization_checkpoint",
        "capability_monitor_decision",
    })
    revision = "semantic-generation-v2"
    manifest = SemanticRecordOwnershipManifest(
        manifest_revision=revision,
        governed_record_kinds=predecessor_kinds,
        semantic_store_methods=_METHODS,
        manifest_digest=sha256(encode_typed_value({
            "manifest_revision": revision,
            "governed_record_kinds": predecessor_kinds,
            "semantic_store_methods": _METHODS,
        })).hexdigest(),
    )
    if manifest.manifest_digest != "88acb5940fb93c7807a17ef6af0765df019c6b1f384be2d362b80a15b9f5a104":
        raise AssertionError("capability monitoring predecessor manifest drifted")
    return manifest


def _is_ledger_activation_predecessor_manifest(
    manifest: SemanticRecordOwnershipManifest,
) -> bool:
    return manifest in (
        bounded_preplanning_ownership_manifest(),
        capability_monitoring_predecessor_ownership_manifest(),
    )


def observation_ledger_ownership_manifest() -> SemanticRecordOwnershipManifest:
    """The one compiled successor manifest selected only by ledger activation."""
    old = bounded_preplanning_ownership_manifest()
    revision = "semantic-generation-v3-observation-ledger"
    kinds = old.governed_record_kinds | frozenset({
        "observation_ledger_activation",
        "observation_ledger_head",
        "observation_ledger_entry",
    })
    methods = old.semantic_store_methods | frozenset({"activate_observation_ledger"})
    return SemanticRecordOwnershipManifest(
        manifest_revision=revision,
        governed_record_kinds=kinds,
        semantic_store_methods=methods,
        manifest_digest=sha256(encode_typed_value({"manifest_revision": revision, "governed_record_kinds": kinds, "semantic_store_methods": methods})).hexdigest(),
    )


def writer_admission_memory_id() -> str:
    return "semantic_ingestion:writer_admission:current"


def observation_ledger_head_memory_id(repository_id: str) -> str:
    """Address the mutable head by its CTV-framed repository identity."""
    if not isinstance(repository_id, str) or not repository_id:
        raise SemanticWriterAdmissionError("observation ledger repository identity is invalid")
    return "semantic_ingestion:observation-ledger:head:" + sha256(
        b"memorii.observation-ledger-head.v1\0" + encode_typed_value(repository_id)
    ).hexdigest()


class CatalogBundleLocator(Protocol):
    def locate_selected(
        self,
        records: Sequence[CanonicalMemoryRecord],
        *,
        scope: CatalogAuthorityCoordinate,
        authenticated: AuthenticatedPrincipalAgent | None = None,
    ) -> tuple[VerifiedCatalogBundle, object]: ...
    def locate_historical(
        self,
        records: Sequence[CanonicalMemoryRecord],
        *,
        version_id: str,
        version_digest: str,
        scope: CatalogAuthorityCoordinate | None = None,
        authenticated: AuthenticatedPrincipalAgent | None = None,
    ) -> VerifiedCatalogBundle: ...


class SemanticWriterAdmissionStore:
    def __init__(
        self,
        memory_plane: MemoryPlaneService,
        manifest: SemanticRecordOwnershipManifest,
        *,
        now_provider=lambda: datetime.now(UTC),
        typed_value_registry_history: ProtectedTypedValueRegistryHistory | None = None,
        observation_activation_target: VerifiedObservationActivationTargetVariant | None = None,
        catalog_bundle_locator: CatalogBundleLocator | None = None,
    ) -> None:
        if not _is_ledger_activation_predecessor_manifest(manifest):
            raise SemanticWriterAdmissionError("unsupported semantic ownership manifest")
        self._memory_plane, self._manifest, self._now = memory_plane, manifest, now_provider
        if catalog_bundle_locator is None:
            from memorii.core.semantic_ingestion.catalog_capture_pin import (
                PackageIndexedCatalogBundleLocator,
            )
            catalog_bundle_locator = PackageIndexedCatalogBundleLocator()
        assert catalog_bundle_locator is not None
        self._catalog_bundle_locator = catalog_bundle_locator
        if typed_value_registry_history is not None and type(typed_value_registry_history) is not ProtectedTypedValueRegistryHistory:
            raise TypedValueRegistryConfigurationError("typed value registry history is invalid")
        if observation_activation_target is not None and (
            type(observation_activation_target) not in (
                VerifiedObservationActivationTarget,
                VerifiedLocalLevel2ObservationActivationTarget,
                VerifiedRetainedObservationActivationTarget,
            )
            or typed_value_registry_history is None
            or not any(publication is observation_activation_target.publication for publication in typed_value_registry_history.publications)
        ):
            raise ObservationActivationTargetConfigurationError("writer activation target registry mismatch")
        self._observation_activation_target = observation_activation_target
        self._typed_value_registry_history = typed_value_registry_history
        from memorii.core.memory_evolution.observation_activation_runtime import (
            DEFAULT_OBSERVATION_ARTIFACT_LIMITS,
        )

        self._observation_artifact_limits = DEFAULT_OBSERVATION_ARTIFACT_LIMITS
        self._observation_artifact_limits_configured = False
        self._atomic_owners: set[object] = set()
        self._recovered_observation_writers: dict[object, SemanticWriterCommitBinding] = {}
        self._activated_observation_snapshot_validators: dict[
            object, ActivatedObservationSnapshotValidator
        ] = {}
        self._conflict_authority_administration_owner: object | None = None
        self._conflict_authority_administration_grant: (
            SemanticConflictAuthorityAdministrationGrant | None
        ) = None
        self._catalog_authority_administration_owner: object | None = None
        self._catalog_authority_administration_grant: (
            SemanticCatalogAuthorityAdministrationGrant | None
        ) = None
        self._transition_owner = object()
        self._recovery_succession_authorization: ContextVar[_RecoverySuccessionWriteAuthorization | None] = ContextVar(
            "recovery_succession_authorization", default=None,
        )
        self._prepared_native_grant: _RecoveredNativeGrantAuthorization | None = None
        self._native_grant_authorization: ContextVar[_RecoveredNativeGrantAuthorization | None] = ContextVar(
            "native_grant_authorization", default=None,
        )
        self._memory_plane.install_governed_write_policy(SemanticGovernedWritePolicy(self))

    def _configure_observation_artifact_limits(
        self, limits: ProtectedTypedValueArtifactReaderLimits,
    ) -> None:
        if type(limits) is not ProtectedTypedValueArtifactReaderLimits:
            raise SemanticWriterAdmissionError("observation artifact limits are invalid")
        if self._observation_artifact_limits_configured and self._observation_artifact_limits != limits:
            raise SemanticWriterAdmissionError("observation artifact limits are already configured")
        self._observation_artifact_limits = limits
        self._observation_artifact_limits_configured = True

    @staticmethod
    def _is_supported_manifest(manifest: SemanticRecordOwnershipManifest) -> bool:
        return manifest in (
            bounded_preplanning_ownership_manifest(),
            observation_ledger_ownership_manifest(),
        )

    def observation_ledger_activation_binding(self) -> SemanticWriterCommitBinding:
        """Read the exact retained predecessor only for the ledger cutover."""
        record = self._memory_plane.get_record(writer_admission_memory_id())
        if record is None:
            raise SemanticWriterAdmissionError("semantic writer is unbound")
        admission, manifest = writer_admission_from_record(record)
        if not (
            _is_ledger_activation_predecessor_manifest(manifest)
            or manifest == observation_ledger_ownership_manifest()
        ):
            raise SemanticWriterAdmissionError("semantic writer manifest is not an activation predecessor")
        return self.commit_binding(admission)

    def has_retained_capability_monitoring_predecessor(self) -> bool:
        """Tell composition to defer monitor initialization until the ledger cutover."""
        record = self._memory_plane.get_record(writer_admission_memory_id())
        if record is None:
            return False
        _, manifest = writer_admission_from_record(record)
        return manifest == capability_monitoring_predecessor_ownership_manifest()

    def _require_observation_ledger_activation_predecessor(
        self, binding: SemanticWriterCommitBinding,
    ) -> CanonicalMemoryRecord:
        record = self._memory_plane.get_record(writer_admission_memory_id())
        if record is None:
            raise SemanticWriterAdmissionError("semantic writer is unbound")
        admission, manifest = writer_admission_from_record(record)
        if (
            not _is_ledger_activation_predecessor_manifest(manifest)
            or self.commit_binding(admission) != binding
        ):
            raise SemanticWriterAdmissionError("semantic writer activation predecessor is stale or mismatched")
        return record

    def governed_write_policy(self) -> SemanticGovernedWritePolicy:
        return SemanticGovernedWritePolicy(self)

    def _claim_conflict_authority_administration(
        self, *, owner: object
    ) -> SemanticConflictAuthorityAdministrationGrant:
        if self._conflict_authority_administration_owner is None:
            self._conflict_authority_administration_owner = owner
            self._conflict_authority_administration_grant = (
                SemanticConflictAuthorityAdministrationGrant(
                    _issuer=self, _owner=owner
                )
            )
        elif self._conflict_authority_administration_owner is not owner:
            raise SemanticWriterAdmissionError(
                "conflict authority administration is already owned"
            )
        assert self._conflict_authority_administration_grant is not None
        return self._conflict_authority_administration_grant

    def claim_catalog_authority_administration(
        self, *, owner: object
    ) -> SemanticCatalogAuthorityAdministrationGrant:
        """Bind the immutable catalog genesis writer to this runtime owner."""

        if self._catalog_authority_administration_owner is None:
            self._catalog_authority_administration_owner = owner
            self._catalog_authority_administration_grant = (
                SemanticCatalogAuthorityAdministrationGrant(
                    _issuer=self, _owner=owner
                )
            )
        elif self._catalog_authority_administration_owner is not owner:
            raise SemanticWriterAdmissionError(
                "catalog authority administration is already owned"
            )
        assert self._catalog_authority_administration_grant is not None
        return self._catalog_authority_administration_grant

    def create_initial_evidence_only(
        self, *, admission_id: str, writer_implementation_fingerprint: str, graph_schema_fingerprint: str
    ) -> SemanticWriterAdmission:
        existing = self._memory_plane.get_record(writer_admission_memory_id())
        if existing is not None:
            current, manifest = writer_admission_from_record(existing)
            if not _matches_initial_evidence_only(
                current,
                manifest,
                expected_manifest=self._manifest,
                admission_id=admission_id,
                writer_implementation_fingerprint=writer_implementation_fingerprint,
                graph_schema_fingerprint=graph_schema_fingerprint,
            ):
                raise SemanticWriterAdmissionError("writer admission is already bound differently")
            return current
        at = self._now()
        admission = SemanticWriterAdmission(
            admission_id=admission_id,
            writer_namespace="semantic_ingestion",
            active_runtime_mode="evidence_only",
            active_writer_implementation_fingerprint=writer_implementation_fingerprint,
            accepted_graph_schema_fingerprint=graph_schema_fingerprint,
            writer_epoch=1,
            activated_at=at,
            previous_admission_digest=None,
            admission_digest=_admission_digest(
                admission_id, "evidence_only", writer_implementation_fingerprint, graph_schema_fingerprint, 1, at, None
            ),
        )
        record = _record(admission, self._manifest, at)
        authorization = SemanticWriterWriteAuthorization(
            admission=admission,
            manifest=self._manifest,
            owner=None,
        )
        try:
            self._memory_plane.conditionally_write_records(
                (record,),
                preconditions=(RecordAbsentPrecondition(memory_id=record.memory_id),),
                authorization=authorization,
            )
        except MemoryPlaneRevisionConflictError as exc:
            existing = self._memory_plane.get_record(record.memory_id)
            if existing is None:
                raise
            current, manifest = writer_admission_from_record(existing)
            if not _matches_initial_evidence_only(
                current,
                manifest,
                expected_manifest=self._manifest,
                admission_id=admission_id,
                writer_implementation_fingerprint=writer_implementation_fingerprint,
                graph_schema_fingerprint=graph_schema_fingerprint,
            ):
                raise SemanticWriterAdmissionError("writer admission is already bound differently") from exc
            return current
        return admission

    def commit_binding(self, admission: SemanticWriterAdmission) -> SemanticWriterCommitBinding:
        return SemanticWriterCommitBinding(
            admission_id=admission.admission_id,
            admission_digest=admission.admission_digest,
            writer_namespace=admission.writer_namespace,
            expected_writer_epoch=admission.writer_epoch,
            runtime_mode=admission.active_runtime_mode,
            writer_implementation_fingerprint=admission.active_writer_implementation_fingerprint,
            graph_schema_fingerprint=admission.accepted_graph_schema_fingerprint,
            activation_digest=admission.activation_digest,
        )

    def require_current(self, binding: SemanticWriterCommitBinding) -> CanonicalMemoryRecord:
        record = self._memory_plane.get_record(writer_admission_memory_id())
        if record is None:
            raise SemanticWriterAdmissionError("semantic writer is unbound")
        admission, manifest = writer_admission_from_record(record)
        expected = self.commit_binding(admission)
        if not self._is_supported_manifest(manifest) or binding != expected:
            raise SemanticWriterAdmissionError("semantic writer binding is stale or mismatched")
        return record

    def current(self) -> SemanticWriterAdmission:
        record = self._memory_plane.get_record(writer_admission_memory_id())
        if record is None:
            raise SemanticWriterAdmissionError("semantic writer is unbound")
        admission, manifest = writer_admission_from_record(record)
        if not self._is_supported_manifest(manifest):
            raise SemanticWriterAdmissionError("semantic writer manifest is mismatched")
        return admission

    def prepare_recovery_succession(
        self,
        *,
        snapshot: tuple[CanonicalMemoryRecord, ...],
        retained_writer_record: CanonicalMemoryRecord,
        archived_writer_admission_digest: str,
        archived_activation_digest: str,
        successor_activation_digest: str,
        successor_writer_implementation_fingerprint: str,
        activated_at: datetime,
    ) -> PreparedRecoveryWriterSuccession:
        """Join the verified archive and custody writer without changing either."""
        archived_rows = tuple(record for record in snapshot if record.memory_id == writer_admission_memory_id())
        if len(archived_rows) != 1 or retained_writer_record.memory_id != writer_admission_memory_id():
            raise SemanticWriterAdmissionError("semantic recovery writer inventory is absent or ambiguous")
        archived_record = archived_rows[0]
        archived, archived_manifest = writer_admission_from_record(archived_record)
        retained, retained_manifest = writer_admission_from_record(retained_writer_record)
        manifest = observation_ledger_ownership_manifest()
        if (
            archived.admission_digest != archived_writer_admission_digest
            or archived.activation_digest is None
            or archived.activation_digest != archived_activation_digest
            or retained.activation_digest is None
            or archived_manifest != manifest
            or retained_manifest != manifest
            or archived_record.content.get("draining") is not False
            or retained_writer_record.content.get("draining") is not False
        ):
            raise SemanticWriterAdmissionError("semantic recovery writer does not match the verified activated authority")
        if (
            retained.admission_id != archived.admission_id
            or retained.accepted_graph_schema_fingerprint != archived.accepted_graph_schema_fingerprint
            or retained.writer_epoch < archived.writer_epoch
            or (
                retained.writer_epoch == archived.writer_epoch
                and record_digest(archived_record) != record_digest(retained_writer_record)
            )
        ):
            raise SemanticWriterAdmissionError("retained writer is older than or divergent from the archive")
        if (
            "legacy_pre_cutover" in (archived.active_runtime_mode, retained.active_runtime_mode)
            or activated_at.utcoffset() is None
            or archived.activated_at.utcoffset() is None
            or retained.activated_at.utcoffset() is None
            or activated_at < max(archived.activated_at, retained.activated_at)
            or successor_activation_digest in (archived.activation_digest, retained.activation_digest)
            or any(
                len(value) != 64 or any(character not in "0123456789abcdef" for character in value)
                for value in (successor_activation_digest, successor_writer_implementation_fingerprint)
            )
        ):
            raise SemanticWriterAdmissionError("semantic recovery successor activation is invalid")
        archived_binding = self.commit_binding(archived)
        for record in snapshot:
            if record.source_kind != "semantic_ingestion_preplanning_control":
                continue
            try:
                control = record.content["control"]
                binding = SemanticWriterCommitBinding.model_validate(control["writer_binding"])
                state, lease = control["state"], control["lease"]
            except (KeyError, TypeError, ValueError) as exc:
                raise SemanticWriterAdmissionError("semantic recovery operation inventory is corrupt") from exc
            if (
                binding.expected_writer_epoch > archived.writer_epoch
                or (binding.expected_writer_epoch == archived.writer_epoch and binding != archived_binding)
                or state not in ("terminal", "lease_recovery_exhausted")
                or lease is not None
                or record.mutation_fence is not None
            ):
                raise SemanticWriterAdmissionError("semantic recovery requires the archived writer to be drained")

        mode = "evidence_only" if "evidence_only" in (archived.active_runtime_mode, retained.active_runtime_mode) else "verified_semantic"
        epoch = retained.writer_epoch + 1
        activated_at = activated_at.astimezone(UTC)
        successor = SemanticWriterAdmission(
            admission_id=retained.admission_id,
            writer_namespace=retained.writer_namespace,
            active_runtime_mode=mode,
            active_writer_implementation_fingerprint=successor_writer_implementation_fingerprint,
            accepted_graph_schema_fingerprint=retained.accepted_graph_schema_fingerprint,
            writer_epoch=epoch,
            activated_at=activated_at,
            previous_admission_digest=retained.admission_digest,
            activation_digest=successor_activation_digest,
            admission_digest=_admission_digest(
                retained.admission_id, mode, successor_writer_implementation_fingerprint,
                retained.accepted_graph_schema_fingerprint, epoch, activated_at, retained.admission_digest,
                successor_activation_digest,
            ),
        )
        retained_binding = self.commit_binding(retained)
        return PreparedRecoveryWriterSuccession(
            archived_binding=archived_binding,
            retained_binding=retained_binding,
            successor_binding=self.commit_binding(successor),
            successor_record=_record(successor, manifest, activated_at, activation_predecessor_binding=retained_binding),
            archived_precondition=RecordDigestPrecondition(
                memory_id=archived_record.memory_id, expected_digest=record_digest(archived_record),
            ),
        )

    def sign_recovery_succession_intent(
        self,
        *,
        boundary: ObservationRecoveryBoundary,
        plan_digest: str,
        expected_write_revision: int,
        snapshot: tuple[CanonicalMemoryRecord, ...],
        records: tuple[CanonicalMemoryRecord, ...],
        signer: LocalSigningKeyOwner,
        signer_key_id: str,
    ) -> RecoveryWriterPublicationIntent:
        """Sign the exact proposed effect on this detached partition."""
        if (
            re.fullmatch(r"[0-9a-f]{64}", plan_digest) is None
            or type(expected_write_revision) is not int
            or expected_write_revision < 0
        ):
            raise SemanticWriterAdmissionError("recovery writer plan coordinate is invalid")
        intent = RecoveryWriterPublicationIntent(
            predecessor_digest=boundary.sealed_custody_head_digest,
            plan_digest=plan_digest,
            activation_digest=boundary.activation_digest(),
            write_revision=expected_write_revision,
            partition_identity=self._recovery_partition_identity(),
            current_records_digest=_recovery_record_inventory_digest(snapshot),
            effect_records_digest=_recovery_record_inventory_digest(records, ordered=True),
            signer_key_id=signer_key_id,
            signature="",
        )
        return replace(intent, signature=signer.sign(
            signer_key_id, RECOVERY_WRITER_PUBLICATION_SIGNATURE_PURPOSE, intent.unsigned_digest(),
        ))

    def commit_recovery_succession(
        self,
        *,
        prepared: PreparedRecoveryWriterSuccession,
        records: tuple[CanonicalMemoryRecord, ...],
        intent: RecoveryWriterPublicationIntent,
        boundary: ObservationRecoveryBoundary,
        plan_digest: str,
        custody: IndependentRecoveryCustody,
        predecessor: InstallationRecoveryHead,
        trusted_public_key: bytes,
        signed_target: SignedObservationRecoveryTarget,
        target_trusted_public_key: bytes,
        expected_target_digest: str,
        suppression: SuppressionRecord,
    ) -> int:
        """Apply the one signed writer and governance batch to private staging."""
        from memorii.core.memory_evolution.observation_recovery import verify_observation_recovery_target
        from memorii.core.storage_administration.recovery_authority import SealedRecoveryHead

        anchor = predecessor.payload
        prepared = replace(prepared, successor_record=clone_record(prepared.successor_record))
        records = tuple(clone_record(record) for record in records)
        effects = (prepared.successor_record, *records)
        if (
            not isinstance(anchor, SealedRecoveryHead)
            or intent.predecessor_digest != predecessor.digest()
            or intent.predecessor_digest != boundary.sealed_custody_head_digest
            or intent.activation_digest != boundary.activation_digest()
            or intent.plan_digest != plan_digest
            or (anchor.anchor.installation_id, anchor.anchor.repository_id) != (
                boundary.installation_id, boundary.repository_id,
            )
            or intent.signer_key_id != predecessor.signer_key_id
            or sha256(trusted_public_key).hexdigest() != anchor.anchor.signer_fingerprint
            or intent.effect_records_digest != _recovery_record_inventory_digest(effects, ordered=True)
            or not verify_public_signature(
                trusted_public_key, RECOVERY_WRITER_PUBLICATION_SIGNATURE_PURPOSE,
                intent.unsigned_digest(), intent.signature,
            )
        ):
            raise SemanticWriterAdmissionError("recovery writer intent differs from sealed custody or effects")

        def require_same_partition() -> None:
            if self._recovery_partition_identity() != intent.partition_identity:
                raise SemanticWriterAdmissionError("recovery writer partition differs from reviewed staging")

        with custody.guard_current_seal(predecessor):
            require_same_partition()
            revision, snapshot = self._memory_plane.read_write_snapshot()
            if revision != intent.write_revision or _recovery_record_inventory_digest(snapshot) != intent.current_records_digest:
                raise SemanticWriterAdmissionError("recovery writer snapshot differs from reviewed staging")
            if verify_observation_recovery_target(
                signed_target, trusted_public_key=target_trusted_public_key,
                expected_target_digest=expected_target_digest, installation_id=boundary.installation_id,
                repository_id=boundary.repository_id, prior_registry_publication_digest=boundary.prior_registry_publication_digest,
                graph_schema_fingerprint=prepared.archived_binding.graph_schema_fingerprint,
            ) != boundary.target:
                raise SemanticWriterAdmissionError("recovery writer target differs from the installed successor")
            self._validate_recovery_succession_closure(prepared, records, snapshot, boundary, suppression)
            current = {record.memory_id: record for record in snapshot}
            conditions: list[MemoryPlanePrecondition] = [prepared.archived_precondition]
            for record in records:
                previous = current.get(record.memory_id)
                conditions.append(
                    RecordAbsentPrecondition(memory_id=record.memory_id) if previous is None
                    else RecordDigestPrecondition(memory_id=record.memory_id, expected_digest=record_digest(previous))
                )
            if self._recovery_succession_authorization.get() is not None:
                raise SemanticWriterAdmissionError("recovery writer succession cannot be nested")
            authorization = _RecoverySuccessionWriteAuthorization(intent)
            token = self._recovery_succession_authorization.set(authorization)
            try:
                return self._memory_plane.conditionally_write_records(
                    effects, preconditions=tuple(conditions), expected_write_revision=intent.write_revision,
                    authorization=authorization, transaction_precondition=require_same_partition,
                )
            finally:
                self._recovery_succession_authorization.reset(token)

    def _recovery_partition_identity(self) -> tuple[int, int]:
        from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
        from memorii.stores.sqlite.private_storage import require_private_file

        store = self._memory_plane._records
        if type(store) is not SqliteMemoryPlaneStore:
            raise SemanticWriterAdmissionError("recovery writer requires a detached SQLite partition")
        path = store.partition.database_path
        require_private_file(path)
        identity = path.stat(follow_symlinks=False)
        return identity.st_dev, identity.st_ino

    def _validate_recovery_succession_closure(
        self,
        prepared: PreparedRecoveryWriterSuccession,
        effects: tuple[CanonicalMemoryRecord, ...],
        snapshot: tuple[CanonicalMemoryRecord, ...],
        boundary: ObservationRecoveryBoundary,
        suppression: SuppressionRecord,
    ) -> None:
        from memorii.core.memory_evolution.observation_activation_runtime import validate_registered_artifact
        from memorii.core.memory_evolution.observation_ledger_contracts import ObservationLedgerHead
        from memorii.core.memory_evolution.observation_recovery import (
            RECOVERY_ENTRY_SOURCE_KIND,
            RECOVERY_HEAD_SOURCE_KIND,
            RECOVERY_RESULT_SOURCE_KIND,
            GovernanceObservationEntry,
            GovernanceObservationResult,
            ObservationRecoveryHead,
            decode_observation_recovery_record,
        )

        current = {record.memory_id: record for record in snapshot}
        writer_row = current.get(writer_admission_memory_id())
        if writer_row is None or (
            prepared.archived_precondition.memory_id != writer_row.memory_id
            or prepared.archived_precondition.expected_digest != record_digest(writer_row)
        ):
            raise SemanticWriterAdmissionError("recovery writer does not replace the reviewed archived writer")
        archived, archived_manifest = writer_admission_from_record(writer_row)
        successor, successor_manifest = writer_admission_from_record(prepared.successor_record)
        retained = prepared.retained_binding
        if (
            prepared.successor_record.memory_id != writer_row.memory_id
            or prepared.archived_binding != self.commit_binding(archived)
            or prepared.successor_binding != self.commit_binding(successor)
            or archived_manifest != observation_ledger_ownership_manifest()
            or successor_manifest != archived_manifest
            or successor.admission_id != archived.admission_id
            or successor.accepted_graph_schema_fingerprint != archived.accepted_graph_schema_fingerprint
            or (archived.admission_digest, archived.writer_epoch, archived.active_runtime_mode) != (
                boundary.archived_writer_admission_digest, boundary.archived_writer_epoch, boundary.archived_runtime_mode,
            )
            or (retained.admission_digest, retained.expected_writer_epoch, retained.runtime_mode) != (
                boundary.retained_writer_admission_digest, boundary.retained_writer_epoch, boundary.retained_runtime_mode,
            )
            or successor.previous_admission_digest != retained.admission_digest
            or successor.writer_epoch != retained.expected_writer_epoch + 1
            or prepared.successor_record != _record(
                successor, successor_manifest, successor.activated_at, activation_predecessor_binding=retained,
            )
            or writer_row.content.get("draining") is not False
        ):
            raise SemanticWriterAdmissionError("recovery writer succession differs from its verified boundary")

        history, target = self._typed_value_registry_history, self._observation_activation_target
        head_row = current.get(observation_ledger_head_memory_id(boundary.prior_head.repository_id))
        if history is None or target is None or head_row is None or (
            target.publication.publication_manifest.publication_digest != boundary.prior_registry_publication_digest
            or target.identity.observation_schema_fingerprint != boundary.prior_observation_schema_fingerprint
            or target.identity.ledger_codec_fingerprint != boundary.prior_ledger_codec_fingerprint
            or archived.activation_digest != boundary.prior_head.activation_digest
        ):
            raise SemanticWriterAdmissionError("recovery writer archived ledger authority is unavailable")
        try:
            raw_head = head_row.content["artifact"].encode("utf-8")
            decoded_head = validate_registered_artifact(
                raw_head, schema_id="ObservationLedgerHead", history=history, limits=self._observation_artifact_limits,
            )
            if type(decoded_head) is not ObservationLedgerHead:
                raise SemanticWriterAdmissionError("archived observation head has the wrong type")
            boundary.require_prior_head(encoded_head=raw_head, decoded_head=decoded_head)
            entry_row = _one_recovery_record(effects, RECOVERY_ENTRY_SOURCE_KIND)
            result_row = _one_recovery_record(effects, RECOVERY_RESULT_SOURCE_KIND)
            recovered_head_row = _one_recovery_record(effects, RECOVERY_HEAD_SOURCE_KIND)
            ledger_rows = (entry_row, result_row, recovered_head_row)
            if any(row.memory_id in current for row in ledger_rows):
                raise SemanticWriterAdmissionError("recovery writer cannot overwrite a successor ledger member")
            entry = decode_observation_recovery_record(entry_row, artifact=GovernanceObservationEntry)
            result = decode_observation_recovery_record(result_row, artifact=GovernanceObservationResult)
            head = decode_observation_recovery_record(recovered_head_row, artifact=ObservationRecoveryHead)
            if entry.boundary != boundary or entry.writer != prepared.successor_binding:
                raise SemanticWriterAdmissionError("recovery writer differs from its governance entry")
            entry.require_result(result)
            head.require_entry(entry)
            _validate_recovery_governance_effects(
                tuple(record for record in effects if record not in ledger_rows), snapshot, entry, result, suppression,
            )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise SemanticWriterAdmissionError("recovery writer governance closure is invalid") from exc

    def transition(
        self,
        *,
        expected: SemanticWriterCommitBinding,
        admission_id: str,
        runtime_mode: Literal["verified_semantic", "evidence_only", "legacy_pre_cutover"],
        writer_implementation_fingerprint: str,
        graph_schema_fingerprint: str,
        migration_activation: DeliveryCoordinateMigrationActivation,
        migration_plan: DeliveryCoordinateMigrationPlan,
        migration_certificate: DeliveryCoordinateMigrationCertificate,
        migration_checkpoint: DeliveryCoordinateMigrationCheckpoint,
        target_records: tuple[CanonicalMemoryRecord, ...],
    ) -> SemanticWriterAdmission:
        """Advance writer authority by one epoch after certified drain/activation."""
        if runtime_mode not in {"verified_semantic", "evidence_only"}:
            raise SemanticWriterAdmissionError("legacy writer authority cannot be reissued")
        verified_certificate = certify_migration(
            migration_plan,
            migration_checkpoint,
            independent_verifier_fingerprint=migration_certificate.independent_verifier_fingerprint,
        )
        if verified_certificate != migration_certificate:
            raise SemanticWriterAdmissionError("migration certificate does not verify persisted checkpoint")
        verified_activation = activate_migration(migration_plan, migration_certificate)
        if verified_activation != migration_activation:
            raise SemanticWriterAdmissionError("migration activation is not certified by the supplied plan")
        if (
            migration_activation.source_writer_epoch != expected.expected_writer_epoch
            or migration_activation.target_writer_epoch != expected.expected_writer_epoch + 1
        ):
            raise SemanticWriterAdmissionError("certified migration activation targets another epoch")
        expected_target_digests = sorted(
            digest for entry in migration_plan.entries for digest in entry.migrated_state_digests
        )
        actual_target_digests = sorted(record_digest(record) for record in target_records)
        if expected_target_digests != actual_target_digests or any(
            not record.memory_id.startswith("semantic_ingestion:migrated:")
            or record.source_kind != "semantic_ingestion_migrated_target"
            for record in target_records
        ):
            raise SemanticWriterAdmissionError("migration target generation is incomplete")
        if len({record.memory_id for record in target_records}) != len(target_records):
            raise SemanticWriterAdmissionError("migration target identities collide")
        records_by_digest = {record_digest(record): record for record in target_records}
        expected_projections = []
        target_coordinate_keys: set[tuple[str, int]] = set()
        for entry in migration_plan.entries:
            coordinate_key = (entry.target_delivery_key_digest, migration_certificate.target_generation)
            if coordinate_key in target_coordinate_keys:
                raise SemanticWriterAdmissionError("migration target coordinate collision")
            target_coordinate_keys.add(coordinate_key)
            for target_digest in entry.migrated_state_digests:
                target = records_by_digest.get(target_digest)
                if (
                    target is None
                    or target.content.get("target_delivery_key_digest") != entry.target_delivery_key_digest
                    or target.content.get("target_generation") != migration_certificate.target_generation
                ):
                    raise SemanticWriterAdmissionError("migration target coordinate projection is mismatched")
                values = {
                    "entry_digest": entry.entry_digest,
                    "target_delivery_key_digest": entry.target_delivery_key_digest,
                    "target_generation": migration_certificate.target_generation,
                    "target_record_id": target.memory_id,
                    "target_record_digest": target_digest,
                }
                expected_projections.append(
                    DeliveryCoordinateMigrationTargetProjection(
                        **values, projection_digest=sha256(encode_typed_value(values)).hexdigest()
                    )
                )
        target_projections = tuple(expected_projections)
        legacy_records = sorted(
            (
                record
                for record in self._memory_plane.list_records()
                if record.source_kind == "semantic_ingestion_legacy_delivery_record"
                and record.content.get("source_writer_epoch") == expected.expected_writer_epoch
            ),
            key=lambda record: record.memory_id,
        )
        inventory = tuple((record.memory_id, record_digest(record)) for record in legacy_records)
        planned_inventory = tuple(
            sorted((entry.legacy_record_id, entry.legacy_evidence_digest) for entry in migration_plan.entries)
        )
        if (
            inventory != planned_inventory
            or migration_plan.legacy_snapshot_token != sha256(encode_typed_value(inventory)).hexdigest()
        ):
            raise SemanticWriterAdmissionError("migration plan does not match the complete persisted legacy snapshot")
        current_record = self._memory_plane.get_record(writer_admission_memory_id())
        if current_record is None:
            raise SemanticWriterAdmissionError("semantic writer is unbound")
        current, manifest = writer_admission_from_record(current_record)
        if manifest != self._manifest:
            raise SemanticWriterAdmissionError("semantic writer manifest is mismatched")
        if self.commit_binding(current) != expected:
            if not _matches_completed_transition(
                current,
                expected=expected,
                admission_id=admission_id,
                runtime_mode=runtime_mode,
                writer_implementation_fingerprint=writer_implementation_fingerprint,
                graph_schema_fingerprint=graph_schema_fingerprint,
                migration_activation=migration_activation,
                current_record=current_record,
            ):
                raise SemanticWriterAdmissionError("semantic writer binding is stale or mismatched")
            persisted = _migration_records(
                migration_plan,
                migration_checkpoint,
                migration_certificate,
                migration_activation,
                current.activated_at,
                target_projections,
            )
            if any(
                self._memory_plane.get_record(record.memory_id) != record for record in (*persisted, *target_records)
            ):
                raise SemanticWriterAdmissionError("completed migration generation is partial or mismatched")
            return current
        if not current_record.content.get("draining", False):
            self._memory_plane.conditionally_write_records(
                (_record(current, self._manifest, current_record.timestamp, draining=True),),
                preconditions=(
                    RecordDigestPrecondition(
                        memory_id=current_record.memory_id, expected_digest=record_digest(current_record)
                    ),
                ),
                authorization=SemanticWriterWriteAuthorization(
                    admission=current, manifest=self._manifest, owner=self._transition_owner
                ),
            )
            current_record = self.require_current(expected)
        for record in self._memory_plane.list_records():
            if record.source_kind != "semantic_ingestion_preplanning_control":
                continue
            try:
                control = record.content["control"]
                binding = SemanticWriterCommitBinding.model_validate(control["writer_binding"])
                state = control["state"]
                lease = control.get("lease")
            except (KeyError, TypeError, ValueError) as exc:
                raise SemanticWriterAdmissionError("retiring operation inventory is corrupt") from exc
            if binding.expected_writer_epoch == current.writer_epoch and (
                state not in {"terminal", "lease_recovery_exhausted"} or lease is not None
            ):
                raise SemanticWriterAdmissionError("retiring writer epoch is not drained")
        at = self._now()
        successor = SemanticWriterAdmission(
            admission_id=admission_id,
            writer_namespace="semantic_ingestion",
            active_runtime_mode=runtime_mode,
            active_writer_implementation_fingerprint=writer_implementation_fingerprint,
            accepted_graph_schema_fingerprint=graph_schema_fingerprint,
            writer_epoch=current.writer_epoch + 1,
            activated_at=at,
            previous_admission_digest=current.admission_digest,
            admission_digest=_admission_digest(
                admission_id,
                runtime_mode,
                writer_implementation_fingerprint,
                graph_schema_fingerprint,
                current.writer_epoch + 1,
                at,
                current.admission_digest,
            ),
        )
        authorization = SemanticWriterWriteAuthorization(
            admission=current, manifest=self._manifest, owner=self._transition_owner
        )
        migration_records = _migration_records(
            migration_plan, migration_checkpoint, migration_certificate, migration_activation, at, target_projections
        )
        self._memory_plane.conditionally_write_records(
            (
                _record(
                    successor, self._manifest, at, migration_activation_digest=migration_activation.activation_digest
                ),
                *migration_records,
                *target_records,
            ),
            preconditions=(
                RecordDigestPrecondition(
                    memory_id=current_record.memory_id, expected_digest=record_digest(current_record)
                ),
                *(RecordAbsentPrecondition(memory_id=record.memory_id) for record in migration_records),
                *(RecordAbsentPrecondition(memory_id=record.memory_id) for record in target_records),
            ),
            authorization=authorization,
        )
        return successor

    def advance_policy_epoch(
        self,
        *,
        expected: SemanticWriterCommitBinding,
        policy_activation_digest: str,
        records: tuple[CanonicalMemoryRecord, ...],
        preconditions: tuple[MemoryPlanePrecondition, ...],
    ) -> SemanticWriterAdmission:
        """Fence a policy cutover with the same CAS that advances writer epoch."""

        if (
            len(policy_activation_digest) != 64
            or any(
                character not in "0123456789abcdef"
                for character in policy_activation_digest
            )
        ):
            raise SemanticWriterAdmissionError("policy activation digest is invalid")
        current_record = self._memory_plane.get_record(writer_admission_memory_id())
        if current_record is None:
            raise SemanticWriterAdmissionError("semantic writer is unbound")
        current, manifest = writer_admission_from_record(current_record)
        if manifest != self._manifest or self.commit_binding(current) != expected:
            if (
                current.previous_admission_digest == expected.admission_digest
                and current.writer_epoch == expected.expected_writer_epoch + 1
                and current_record.content.get("policy_activation_digest")
                == policy_activation_digest
            ):
                return current
            raise SemanticWriterAdmissionError(
                "semantic writer binding is stale or mismatched"
            )
        at = self._now()
        successor = SemanticWriterAdmission(
            admission_id=current.admission_id,
            writer_namespace=current.writer_namespace,
            active_runtime_mode=current.active_runtime_mode,
            active_writer_implementation_fingerprint=(
                current.active_writer_implementation_fingerprint
            ),
            accepted_graph_schema_fingerprint=(
                current.accepted_graph_schema_fingerprint
            ),
            writer_epoch=current.writer_epoch + 1,
            activated_at=at,
            previous_admission_digest=current.admission_digest,
            admission_digest=_admission_digest(
                current.admission_id,
                current.active_runtime_mode,
                current.active_writer_implementation_fingerprint,
                current.accepted_graph_schema_fingerprint,
                current.writer_epoch + 1,
                at,
                current.admission_digest,
            ),
        )
        self._memory_plane.conditionally_write_records(
            (
                _record(
                    successor,
                    self._manifest,
                    at,
                    policy_activation_digest=policy_activation_digest,
                ),
                *records,
            ),
            preconditions=(
                RecordDigestPrecondition(
                    memory_id=current_record.memory_id,
                    expected_digest=record_digest(current_record),
                ),
                *preconditions,
            ),
            authorization=SemanticWriterWriteAuthorization(
                admission=current,
                manifest=self._manifest,
                owner=self._transition_owner,
            ),
        )
        return successor

    def demote_capability_monitor(
        self,
        *,
        expected: SemanticWriterCommitBinding,
        status_record: CanonicalMemoryRecord,
        decision_record: CanonicalMemoryRecord,
        expected_status_digest: str,
        monitor_transition_digest: str,
    ) -> SemanticWriterAdmission:
        """Atomically fence every writer after a capability monitor demotion."""
        if (
            not isinstance(expected_status_digest, str)
            or len(expected_status_digest) != 64
            or not isinstance(monitor_transition_digest, str)
            or len(monitor_transition_digest) != 64
        ):
            raise SemanticWriterAdmissionError(
                "capability monitor transition digest is invalid"
            )
        current_record = self.require_current(expected)
        current, manifest = writer_admission_from_record(current_record)
        if not self._is_supported_manifest(manifest):
            raise SemanticWriterAdmissionError("semantic writer manifest is mismatched")
        status_id = status_record.memory_id
        prior_status = self._memory_plane.get_record(status_id)
        if prior_status is None or record_digest(prior_status) != expected_status_digest:
            raise SemanticWriterAdmissionError("capability monitor status is stale")
        activation_predecessor_binding = None
        if current.activation_digest is not None:
            try:
                activation_predecessor_binding = SemanticWriterCommitBinding.model_validate(
                    current_record.content["activation_predecessor_binding"]
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise SemanticWriterAdmissionError(
                    "activated writer predecessor binding is invalid"
                ) from exc
        at = self._now()
        successor = SemanticWriterAdmission(
            admission_id=current.admission_id,
            writer_namespace=current.writer_namespace,
            active_runtime_mode="evidence_only",
            active_writer_implementation_fingerprint=(
                current.active_writer_implementation_fingerprint
            ),
            accepted_graph_schema_fingerprint=(
                current.accepted_graph_schema_fingerprint
            ),
            writer_epoch=current.writer_epoch + 1,
            activated_at=at,
            previous_admission_digest=current.admission_digest,
            activation_digest=current.activation_digest,
            admission_digest=_admission_digest(
                current.admission_id,
                "evidence_only",
                current.active_writer_implementation_fingerprint,
                current.accepted_graph_schema_fingerprint,
                current.writer_epoch + 1,
                at,
                current.admission_digest,
                current.activation_digest,
            ),
        )
        self._memory_plane.conditionally_write_records(
            (
                _record(
                    successor,
                    manifest,
                    at,
                    policy_activation_digest=monitor_transition_digest,
                    activation_predecessor_binding=activation_predecessor_binding,
                ),
                status_record,
                decision_record,
            ),
            preconditions=(
                RecordDigestPrecondition(
                    memory_id=current_record.memory_id,
                    expected_digest=record_digest(current_record),
                ),
                RecordDigestPrecondition(
                    memory_id=status_id,
                    expected_digest=expected_status_digest,
                ),
                RecordAbsentPrecondition(memory_id=decision_record.memory_id),
            ),
            authorization=SemanticWriterWriteAuthorization(
                admission=current,
                manifest=manifest,
                owner=self._transition_owner,
            ),
        )
        return successor

    def _register_atomic_owner(self) -> object:
        capability = object()
        self._atomic_owners.add(capability)
        return capability

    def _register_activated_observation_snapshot_validator(
        self,
        *,
        capability: object,
        validator: ActivatedObservationSnapshotValidator,
    ) -> None:
        if capability not in self._atomic_owners or not callable(validator):
            raise SemanticWriterAdmissionError("activated observation validator is invalid")
        if capability in self._activated_observation_snapshot_validators:
            raise SemanticWriterAdmissionError("activated observation validator is already registered")
        self._activated_observation_snapshot_validators[capability] = validator

    def _authorize_atomic(
        self,
        binding: SemanticWriterCommitBinding,
        *,
        capability: object,
        lease_expires_at: datetime | None = None,
        server_now: Callable[[], datetime] | None = None,
    ) -> SemanticWriterWriteAuthorization:
        if capability not in self._atomic_owners:
            raise SemanticWriterAdmissionError("semantic atomic writer is not registered")
        if self._observation_activation_target is not None:
            history = self._typed_value_registry_history
            if history is None:
                raise SemanticWriterAdmissionError("observation ledger registry authority is not configured")
            try:
                if type(self._observation_activation_target) is VerifiedRetainedObservationActivationTarget:
                    if self._recovered_observation_writers.get(capability) != binding:
                        raise ObservationActivationTargetConfigurationError("detached observation target has no writer authority")
                else:
                    revalidate_verified_observation_activation_target(self._observation_activation_target, history)
            except ObservationActivationTargetConfigurationError as exc:
                raise SemanticWriterAdmissionError(
                    "observation ledger activation target authority is unavailable"
                ) from exc
        record = self.require_current(binding)
        admission, manifest = writer_admission_from_record(record)
        return SemanticWriterWriteAuthorization(
            admission=admission,
            manifest=manifest,
            owner=capability,
            lease_expires_at=lease_expires_at,
            server_now=server_now,
        )

    def _bind_recovered_observation_writer(self, *, capability: object, binding: SemanticWriterCommitBinding) -> None:
        """A detached codec may support only the canonical recovered writer."""
        if capability not in self._atomic_owners or capability in self._recovered_observation_writers:
            raise SemanticWriterAdmissionError("recovered atomic writer ownership is invalid")
        self.require_current(binding)
        self._recovered_observation_writers[capability] = binding

    def _prepare_recovered_native_recall(
        self, records: tuple[CanonicalMemoryRecord, CanonicalMemoryRecord],
        binding: SemanticWriterCommitBinding, *, capability: object,
    ) -> RecoveredNativeRecallGrantWriteAuthorization:
        from memorii.core.semantic_ingestion.catalog_authority import StructuredGrantState

        writer = self._require_recovered_native_grant_writer(records, binding, capability=capability)
        fact, catalog = records
        fact_state, catalog_state = (StructuredGrantState.model_validate(record.content["state"]) for record in records)
        if (
            fact_state.grant_kind != "fact" or catalog_state.grant_kind != "catalog_visibility"
            or not fact_state.active or not catalog_state.active
            or fact_state.grant.authenticated != catalog_state.grant.authenticated
        ):
            raise SemanticWriterAdmissionError("recovered native recall requires one positive fact and catalog pair")
        authorization = RecoveredNativeRecallGrantWriteAuthorization(
            writer=writer,
            record_digests=((fact.memory_id, record_digest(fact)), (catalog.memory_id, record_digest(catalog))),
        )
        self._prepared_native_grant = authorization
        return authorization

    def _prepare_recovered_native_processing_source(
        self, record: CanonicalMemoryRecord, binding: SemanticWriterCommitBinding, *, capability: object,
    ) -> RecoveredNativeProcessingSourceGrantWriteAuthorization:
        from memorii.core.semantic_ingestion.catalog_authority import StructuredGrantState

        writer = self._require_recovered_native_grant_writer((record,), binding, capability=capability)
        state = StructuredGrantState.model_validate(record.content["state"])
        if state.grant_kind != "source" or not state.active:
            raise SemanticWriterAdmissionError("native processing requires one positive source grant")
        authorization = RecoveredNativeProcessingSourceGrantWriteAuthorization(
            writer=writer, record_digests=((record.memory_id, record_digest(record)),),
        )
        self._prepared_native_grant = authorization
        return authorization

    def _require_recovered_native_grant_writer(
        self, records: tuple[CanonicalMemoryRecord, ...], binding: SemanticWriterCommitBinding, *, capability: object,
    ) -> SemanticWriterWriteAuthorization:
        if (
            self._recovered_observation_writers.get(capability) != binding
            or self._native_grant_authorization.get() is not None
            or not _is_structured_grant_state_write(list(records), binding)
        ):
            raise SemanticWriterAdmissionError("native grants require the bound recovered writer")
        writer = self._authorize_atomic(binding, capability=capability)
        if writer.manifest != observation_ledger_ownership_manifest():
            raise SemanticWriterAdmissionError("recovered native grants require the observation writer manifest")
        return writer

    @contextmanager
    def _arm_recovered_native_grant(self, authorization: _RecoveredNativeGrantAuthorization) -> Iterator[None]:
        if authorization is not self._prepared_native_grant or self._native_grant_authorization.get() is not None:
            raise SemanticWriterAdmissionError("recovered native grant publication was not prepared by this writer")
        token = self._native_grant_authorization.set(authorization)
        try:
            yield
        finally:
            self._native_grant_authorization.reset(token)
            self._prepared_native_grant = None

    def _activate_observation_ledger(
        self,
        *,
        expected: SemanticWriterCommitBinding,
        activation: ObservationLedgerActivation,
        snapshot_revision: int,
        snapshot: tuple[CanonicalMemoryRecord, ...],
        max_rescans: int,
    ) -> SemanticWriterAdmission:
        if self._observation_activation_target is None or self._typed_value_registry_history is None:
            raise SemanticWriterAdmissionError("observation ledger activation target authority is not configured")
        if max_rescans <= 0:
            raise SemanticWriterAdmissionError("observation ledger activation retry bound is invalid")
        current_record = self._require_observation_ledger_activation_predecessor(expected)
        current, manifest = writer_admission_from_record(current_record)
        if (
            not _is_ledger_activation_predecessor_manifest(manifest)
            or self.commit_binding(current) != expected
            or not current_record.content.get("draining", False)
        ):
            raise SemanticWriterAdmissionError("semantic writer binding is stale or mismatched")
        if activation.previous_writer_admission_digest != current.admission_digest or activation.target_writer_epoch != current.writer_epoch + 1:
            raise SemanticWriterAdmissionError("observation ledger activation predecessor is mismatched")
        target = self._observation_activation_target.identity
        if (
            activation.writer_implementation_fingerprint != target.writer_fingerprint
            or activation.observation_schema_fingerprint != target.observation_schema_fingerprint
            or activation.ledger_codec_fingerprint != target.ledger_codec_fingerprint
        ):
            raise SemanticWriterAdmissionError("observation ledger activation target is mismatched")
        from memorii.core.memory_evolution.observation_activation_runtime import (
            legacy_terminal_inventory_digest,
            registered_activation_artifact,
            registered_genesis_head_artifact,
        )
        snapshot_writer = tuple(record for record in snapshot if record.memory_id == writer_admission_memory_id())
        if snapshot_writer != (current_record,):
            raise MemoryPlaneRevisionConflictError("observation ledger writer changed since snapshot")
        if activation.legacy_terminal_inventory_digest != legacy_terminal_inventory_digest(snapshot):
            raise SemanticWriterAdmissionError("observation ledger activation inventory is mismatched")
        activation, activation_raw = registered_activation_artifact(activation, history=self._typed_value_registry_history, publication=self._observation_activation_target.publication)
        head, head_raw = registered_genesis_head_artifact(activation, history=self._typed_value_registry_history, publication=self._observation_activation_target.publication)
        at = self._now()
        successor = SemanticWriterAdmission(
            admission_id=current.admission_id, writer_namespace=current.writer_namespace,
            active_runtime_mode=current.active_runtime_mode,
            active_writer_implementation_fingerprint=activation.writer_implementation_fingerprint,
            accepted_graph_schema_fingerprint=current.accepted_graph_schema_fingerprint,
            writer_epoch=current.writer_epoch + 1, activated_at=at,
            previous_admission_digest=current.admission_digest, activation_digest=activation.activation_digest,
            admission_digest=_admission_digest(current.admission_id, current.active_runtime_mode, activation.writer_implementation_fingerprint, current.accepted_graph_schema_fingerprint, current.writer_epoch + 1, at, current.admission_digest, activation.activation_digest),
        )
        activation_record = _observation_activation_record(activation, activation_raw, at)
        head_record = _observation_genesis_head(head, head_raw, at)
        self._memory_plane.conditionally_write_records(
            (_record(successor, observation_ledger_ownership_manifest(), at, activation_predecessor_binding=expected), activation_record, head_record),
            preconditions=(RecordDigestPrecondition(memory_id=current_record.memory_id, expected_digest=record_digest(current_record)), RecordAbsentPrecondition(memory_id=activation_record.memory_id), RecordAbsentPrecondition(memory_id=head_record.memory_id)),
            expected_write_revision=snapshot_revision,
            authorization=SemanticWriterWriteAuthorization(admission=current, manifest=manifest, owner=self._transition_owner),
        )
        return successor

    def _begin_observation_ledger_drain(self, expected: SemanticWriterCommitBinding) -> None:
        if self._observation_activation_target is None:
            raise SemanticWriterAdmissionError("observation ledger activation target authority is not configured")
        current_record = self._require_observation_ledger_activation_predecessor(expected)
        current, manifest = writer_admission_from_record(current_record)
        if not _is_ledger_activation_predecessor_manifest(manifest):
            raise SemanticWriterAdmissionError("semantic writer manifest is mismatched")
        if not current_record.content.get("draining", False):
            frozen = current_record.model_copy(update={"content": {**current_record.content, "draining": True}})
            self._memory_plane.conditionally_write_records(
                (frozen,),
                preconditions=(RecordDigestPrecondition(memory_id=current_record.memory_id, expected_digest=record_digest(current_record)),),
                authorization=SemanticWriterWriteAuthorization(admission=current, manifest=manifest, owner=self._transition_owner),
            )


def _recovery_record_inventory_digest(
    records: tuple[CanonicalMemoryRecord, ...], *, ordered: bool = False,
) -> str:
    entries = tuple((record.memory_id, sha256(record.model_dump_json().encode("utf-8")).hexdigest()) for record in records)
    if len({identity for identity, _ in entries}) != len(entries):
        raise SemanticWriterAdmissionError("recovery writer inventory contains duplicate records")
    return sha256(encode_typed_value(entries if ordered else tuple(sorted(entries)))).hexdigest()


def recovery_governance_tombstone_digest(records: tuple[CanonicalMemoryRecord, ...]) -> str:
    """Commit the exact tombstone inventory independently from mutation order."""
    return _recovery_record_inventory_digest(records)


def _one_recovery_record(records: tuple[CanonicalMemoryRecord, ...], source_kind: str) -> CanonicalMemoryRecord:
    selected = tuple(record for record in records if record.source_kind == source_kind)
    if len(selected) != 1:
        raise SemanticWriterAdmissionError("recovery writer requires one record per governance member")
    return selected[0]


def _recovery_graph_commitments(records: tuple[CanonicalMemoryRecord, ...]) -> GovernanceSemanticCommitments:
    from memorii.core.memory_evolution.observation_recovery import GovernanceSemanticCommitments
    from memorii.core.memory_evolution.reference_integrity import (
        ReferenceEdgeLedgerSnapshot,
        validate_reference_integrity_converse,
    )
    from memorii.core.semantic_ingestion.event_replay import (
        decode_semantic_replay_authority,
        decode_semantic_replay_state,
    )

    aggregate = decode_semantic_replay_authority(
        bytes.fromhex(_one_recovery_record(records, "semantic_ingestion_replay_authority").content["canonical_hex"]),
    )
    state = decode_semantic_replay_state(
        bytes.fromhex(_one_recovery_record(records, "semantic_ingestion_replay_state").content["canonical_hex"]),
    )
    if state != aggregate.graph_state or aggregate.semantic_conflict_replay_binding is None:
        raise SemanticWriterAdmissionError("recovery governance graph authority differs from its aggregate")
    reference = next((record for record in records if record.memory_id == "semantic_ingestion:reference-integrity:ledger"), None)
    ledger_digest = None
    if reference is not None:
        ledger = ReferenceEdgeLedgerSnapshot.model_validate(decode_typed_value(bytes.fromhex(reference.content["canonical_hex"])))
        validate_reference_integrity_converse(ledger, state)
        ledger_digest = ledger.ledger_digest
    pointers = {
        binding.projection_kind: binding.active_pointer_digest for binding in aggregate.projection_history_bindings
    }
    return GovernanceSemanticCommitments(
        graph_revision=state.graph_revision, graph_state_digest=state.state_digest,
        event_batch_digest=state.last_event_batch_digest, reference_ledger_digest=ledger_digest,
        temporal_projection_digest=pointers.get("temporal"), trust_projection_digest=pointers.get("trust"),
        conflict_replay_digest=aggregate.semantic_conflict_replay_binding.binding_digest,
        checkpoint_digest=None if aggregate.latest_checkpoint is None else aggregate.latest_checkpoint.checkpoint.checkpoint_digest,
        replay_authority_digest=aggregate.aggregate_digest,
    )


def _validate_recovery_governance_effects(
    records: tuple[CanonicalMemoryRecord, ...],
    snapshot: tuple[CanonicalMemoryRecord, ...],
    entry: GovernanceObservationEntry,
    result: GovernanceObservationResult,
    suppression: SuppressionRecord,
) -> None:
    from memorii.core.memory_evolution.observation_recovery import (
        GovernanceSuppressionAbsent,
        GovernanceSuppressionApplied,
    )
    from memorii.core.memory_evolution.recovery_suppression_coverage import recovery_suppression_absence_digest
    from memorii.core.semantic_ingestion.event_replay import (
        decode_event_schema_registry_history,
        decode_replay_checkpoint_lifecycle,
        decode_semantic_memory_event_batch,
        decode_semantic_replay_authority,
        replay_semantic_event_batches,
    )
    from memorii.core.storage_administration.operator_governance import (
        build_semantic_forget_directive,
        build_suppression_tombstones,
    )

    if (result.suppression_id, result.plan_digest, result.closure_digest) != (
        suppression.suppression_id, suppression.plan_digest, suppression.closure_digest,
    ):
        raise SemanticWriterAdmissionError("recovery governance result differs from the sealed suppression")
    current = {record.memory_id: record for record in snapshot}
    counts = Counter(record.source_kind for record in records)
    if any(
        (previous := current.get(record.memory_id)) is not None
        and (previous.source_kind != record.source_kind or previous.domain != record.domain)
        for record in records
    ):
        raise SemanticWriterAdmissionError("recovery governance cannot change a retained row's domain or source kind")
    applied = isinstance(result.effect, GovernanceSuppressionApplied)
    if counts["semantic_ingestion_revocation_directive"] != 1:
        raise SemanticWriterAdmissionError("recovery governance requires its exact directive index")
    directive = _one_recovery_record(records, "semantic_ingestion_revocation_directive")
    expected_directive = build_semantic_forget_directive(suppression)
    expected_targets = {
        (coordinate.coordinate_kind, coordinate.coordinate_id)
        for coordinate in suppression.suppressed if coordinate.coordinate_kind in ("entity", "claim", "source")
    }
    indexed_targets = tuple(
        (target["coordinate_kind"], target["coordinate_id"]) for target in directive.content["revoked_targets"]
    )
    if (
        expected_directive is None
        or directive.memory_id != f"semantic_ingestion:revocation:{result.suppression_id}"
        or directive.memory_id in current
        or directive.content.get("suppression_id") != result.suppression_id
        or directive.content.get("plan_digest") != expected_directive.scope_note_digest
        or set(directive.content) != {"suppression_id", "plan_digest", "revoked_targets"}
        or len(indexed_targets) != len(expected_targets)
        or set(indexed_targets) != expected_targets
        or directive.domain != MemoryDomain.SEMANTIC
        or directive.status != CommitStatus.COMMITTED
        or directive.text != f"revoked:{result.suppression_id}"
    ):
        raise SemanticWriterAdmissionError("recovery governance directive index differs from the reviewed suppression")

    lifecycle_kind = "semantic_ingestion_checkpoint_lifecycle"
    aggregate_kind = "semantic_ingestion_replay_authority"
    if not applied and set(counts) - {"semantic_ingestion_revocation_directive", lifecycle_kind, aggregate_kind}:
        raise SemanticWriterAdmissionError("absent recovery suppression cannot write graph effects")
    if applied:
        projection_rows = tuple(record for record in records if record.source_kind in _SEMANTIC_PROJECTION_SOURCE_KINDS)
        conflict_rows = tuple(record for record in records if record.source_kind == "semantic_ingestion_conflict_authority")
        graph_rows = [record for record in records if record not in (*projection_rows, *conflict_rows)]
        if not _is_governance_revocation_write(graph_rows):
            raise SemanticWriterAdmissionError("recovery governance graph batch is incomplete")
        if any(
            not record.memory_id.startswith("semantic_projection:")
            or record.source_kind not in {
                f"semantic_projection_{owner}_{kind}"
                for owner in ("temporal", "trust")
                for kind in ("certificate", "generation", "history_entry", "active_pointer", "projection", "migration_catch_up")
            }
            or (
                record.memory_id in current
                and (not record.source_kind.endswith("_active_pointer") or not record.memory_id.endswith(":active_pointer:active"))
            )
            for record in projection_rows
        ):
            raise SemanticWriterAdmissionError("recovery governance projection batch exceeds the closed publication shape")
        if conflict_rows:
            _validate_conflict_authority_atomic_closure(
                conflict_rows, records, snapshot, directive.timestamp,
            )

    before = _recovery_graph_commitments(snapshot)
    refreshed_checkpoint = result.after.checkpoint_digest != result.before.checkpoint_digest
    if before != result.before or counts[lifecycle_kind] != int(refreshed_checkpoint) or counts[aggregate_kind] != int(refreshed_checkpoint):
        raise SemanticWriterAdmissionError("recovery governance differs from the archived authority or checkpoint effect")
    merged = dict(current)
    merged.update((record.memory_id, record) for record in records)
    if _recovery_graph_commitments(tuple(merged.values())) != result.after:
        raise SemanticWriterAdmissionError("recovery governance effects differ from the declared semantic state")

    if not refreshed_checkpoint:
        raise SemanticWriterAdmissionError("recovery governance must issue a fresh checkpoint")
    lifecycle_row = _one_recovery_record(records, lifecycle_kind)
    prior_lifecycle = decode_replay_checkpoint_lifecycle(
        bytes.fromhex(_one_recovery_record(snapshot, lifecycle_kind).content["canonical_hex"]),
    )
    lifecycle = decode_replay_checkpoint_lifecycle(bytes.fromhex(lifecycle_row.content["canonical_hex"]))
    aggregate = decode_semantic_replay_authority(bytes.fromhex(_one_recovery_record(records, aggregate_kind).content["canonical_hex"]))
    prior_aggregate = decode_semantic_replay_authority(bytes.fromhex(_one_recovery_record(snapshot, aggregate_kind).content["canonical_hex"]))
    checkpoint = aggregate.latest_checkpoint
    prior_checkpoint = prior_aggregate.latest_checkpoint
    if checkpoint is None or prior_checkpoint is None or (
        lifecycle_row.memory_id != "semantic_ingestion:event-authority:checkpoint-lifecycle"
        or lifecycle.authority_digest != entry.boundary.successor_checkpoint_lifecycle_digest
        or lifecycle.predecessor_authority_digest != prior_lifecycle.authority_digest
        or lifecycle.authority_revision != prior_lifecycle.authority_revision + 1
        or checkpoint.checkpoint.writer_epoch != entry.writer.expected_writer_epoch
        or checkpoint.checkpoint.signing_key_id == prior_checkpoint.checkpoint.signing_key_id
        or checkpoint.checkpoint.trust_policy_digest != lifecycle.trust_policy_digest
    ):
        raise SemanticWriterAdmissionError("recovery governance checkpoint is outside the successor lifecycle")
    if isinstance(result.effect, GovernanceSuppressionAbsent):
        references = before.reference_ledger_digest
        if (
            references is None
            or result.effect.absence_proof_digest != recovery_suppression_absence_digest(
                suppression=suppression, boundary=entry.boundary, graph_state=prior_aggregate.graph_state,
                records=snapshot, reference_ledger_digest=references,
            )
            or checkpoint.watermark_batch != prior_checkpoint.watermark_batch
            or aggregate.graph_state != prior_aggregate.graph_state
            or aggregate.observation_bindings != prior_aggregate.observation_bindings
            or aggregate.progress_bindings != prior_aggregate.progress_bindings
            or aggregate.artifact_bindings != prior_aggregate.artifact_bindings
            or aggregate.reconstructed_authority_digest != prior_aggregate.reconstructed_authority_digest
            or aggregate.projection_history_bindings != prior_aggregate.projection_history_bindings
            or aggregate.semantic_conflict_replay_binding != prior_aggregate.semantic_conflict_replay_binding
            or aggregate.aggregate_revision != prior_aggregate.aggregate_revision + 1
        ):
            raise SemanticWriterAdmissionError("absent recovery suppression differs from the exact archive")
        return
    event_row = _one_recovery_record(records, "semantic_ingestion_event_batch")
    history_row = _one_recovery_record(records, "semantic_ingestion_event_schema_registry_history")
    history = decode_event_schema_registry_history(bytes.fromhex(history_row.content["canonical_hex"]))
    archived_history = _one_recovery_record(snapshot, history_row.source_kind)
    event = decode_semantic_memory_event_batch(bytes.fromhex(event_row.content["canonical_hex"]), registry_history=history)
    tombstones = tuple(record for record in records if record.source_kind == "memory_evolution")
    expected_tombstones, _ = build_suppression_tombstones(suppression, snapshot)
    if (
        history_row.memory_id != archived_history.memory_id
        or history_row.content != archived_history.content
        or event_row.memory_id in current
        or event_row.memory_id != f"semantic_ingestion:event-authority:batch:{event.log_position.sequence:020d}"
        or event.source_event_batch_digest != result.effect.event_batch_digest
        or event.writer_epoch != entry.writer.expected_writer_epoch
        or len(event.events) != 1
        or event.events[0].payload.entity.record != expected_directive
        or any(record.memory_id not in current for record in tombstones)
        or tombstones != expected_tombstones
        or recovery_governance_tombstone_digest(tombstones) != result.effect.tombstone_set_digest
        or replay_semantic_event_batches(
            repository_id=event.repository_id, batches=(event,), registry_history=history,
            initial_state=prior_aggregate.graph_state,
        ) != aggregate.graph_state
    ):
        raise SemanticWriterAdmissionError("recovery governance event differs from the exact reviewed graph delta")


class SemanticGovernedWritePolicy:
    """Feature policy supplied to memory_plane without a reverse import."""

    def __init__(self, admissions: SemanticWriterAdmissionStore) -> None:
        self._admissions = admissions

    def required_current_record_ids(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        authorization: MemoryPlaneWriteAuthorization | None,
    ) -> frozenset[str] | None:
        """Scope governed writes that have an exact set of current records."""
        if (
            isinstance(authorization, _RecoveredNativeGrantAuthorization)
            and authorization is self._admissions._native_grant_authorization.get()
            and authorization is self._admissions._prepared_native_grant
        ):
            return frozenset((writer_admission_memory_id(), *(memory_id for memory_id, _ in authorization.record_digests)))
        if (
            not 5 <= len(records) <= 15
            or not isinstance(authorization, SemanticWriterWriteAuthorization)
            or authorization.owner not in self._admissions._atomic_owners
            or authorization.lease_expires_at is not None
            or not all(is_semantic_control_record(record) for record in records)
        ):
            return None
        pending = list(records)
        binding = self._admissions.commit_binding(authorization.admission)
        try:
            captured = _is_hermes_captured_turn_atomic_write(pending, binding, require_exact_members=True)
        except KeyError:
            # The ordinary path validates transaction preconditions before parsing malformed members.
            return None
        if captured:
            return frozenset((writer_admission_memory_id(),))
        if (
            any(record.content.get("semantic_ingestion_kind") == "preplanning_operation_control" for record in pending)
            or not _is_atomic_admission_only_write(pending, binding, require_exact_members=True)
        ):
            return None
        return frozenset((writer_admission_memory_id(),))

    def validate(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        current: tuple[CanonicalMemoryRecord, ...],
        authorization: MemoryPlaneWriteAuthorization | None,
    ) -> None:
        if isinstance(authorization, _RecoveredNativeGrantAuthorization):
            writer = authorization.writer
            bound = self._admissions._recovered_observation_writers.get(writer.owner)
            current_writer = next((record for record in current if record.memory_id == writer_admission_memory_id()), None)
            grant_ids = {memory_id for memory_id, _ in authorization.record_digests}
            if (
                authorization is not self._admissions._native_grant_authorization.get()
                or authorization is not self._admissions._prepared_native_grant
                or bound is None or self._admissions.commit_binding(writer.admission) != bound
                or current_writer is None or writer_admission_from_record(current_writer) != (writer.admission, writer.manifest)
                or tuple((record.memory_id, record_digest(record)) for record in records) != authorization.record_digests
                or any(record.memory_id in grant_ids for record in current)
            ):
                expected = (
                    "exact absent pair" if isinstance(authorization, RecoveredNativeRecallGrantWriteAuthorization)
                    else "exact absent source grant"
                )
                raise SemanticWriterAdmissionError(f"recovered native grant authorization differs from its {expected}")
            return
        if isinstance(authorization, _RecoverySuccessionWriteAuthorization):
            if (
                authorization is not self._admissions._recovery_succession_authorization.get()
                or authorization.intent.current_records_digest != _recovery_record_inventory_digest(current)
                or authorization.intent.effect_records_digest != _recovery_record_inventory_digest(records, ordered=True)
            ):
                raise SemanticWriterAdmissionError("recovery writer authorization does not match the exact staged batch")
            return
        governed = [record for record in records if is_semantic_control_record(record)]
        if not governed:
            return
        conflict_authority_records = [
            record
            for record in governed
            if record.source_kind == "semantic_ingestion_conflict_authority"
        ]
        if isinstance(
            authorization,
            SemanticConflictAuthorityAdministrationAuthorization,
        ):
            persisted_writer = next(
                (record for record in current if record.memory_id == writer_admission_memory_id()),
                None,
            )
            if persisted_writer is not None and writer_admission_from_record(persisted_writer)[0].activation_digest is not None:
                raise SemanticWriterAdmissionError(
                    "activated writer requires a complete observation ledger closure"
                )
            if (
                authorization.owner
                is not self._admissions._conflict_authority_administration_grant
                or len(conflict_authority_records) != len(governed)
            ):
                raise SemanticWriterAdmissionError(
                    "conflict authority administration is not authorized"
                )
            _validate_conflict_authority_administration_write(
                tuple(conflict_authority_records), current
            )
            return
        if isinstance(
            authorization,
            SemanticCatalogAuthorityAdministrationAuthorization,
        ):
            catalog_records = [
                record
                for record in governed
                if record.source_kind
                in {
                    "semantic_ingestion_catalog_version",
                    "semantic_ingestion_catalog_selection_pointer",
                }
            ]
            if (
                authorization.owner
                is not self._admissions._catalog_authority_administration_grant
                or len(catalog_records) != len(governed)
            ):
                raise SemanticWriterAdmissionError(
                    "catalog authority administration is not authorized"
                )
            _validate_catalog_authority_administration_write(
                tuple(catalog_records), current
            )
            return
        if not isinstance(authorization, SemanticWriterWriteAuthorization):
            raise SemanticWriterAdmissionError("governed semantic write is not authorized")
        if not self._admissions._is_supported_manifest(authorization.manifest) and not (
            authorization.owner is self._admissions._transition_owner
            and authorization.manifest == capability_monitoring_predecessor_ownership_manifest()
        ):
            raise SemanticWriterAdmissionError("governed semantic manifest is mismatched")
        if authorization.lease_expires_at is not None and (
            authorization.server_now is None or authorization.lease_expires_at <= authorization.server_now()
        ):
            raise SemanticWriterAdmissionError("semantic write lease expired before storage CAS")
        if conflict_authority_records:
            _validate_conflict_authority_atomic_closure(
                tuple(conflict_authority_records),
                records,
                current,
                (
                    authorization.server_now()
                    if authorization.server_now is not None
                    else self._admissions._now()
                ),
            )
            records = tuple(
                record for record in records if record not in conflict_authority_records
            )
            governed = [
                record for record in governed if record not in conflict_authority_records
            ]
            if not governed:
                return
        had_conflict_authority_records = bool(conflict_authority_records)
        current_record = next(
            (record for record in current if record.memory_id == writer_admission_memory_id()),
            None,
        )
        if current_record is None:
            if authorization.owner is not None:
                raise SemanticWriterAdmissionError("initial writer admission authorization is invalid")
            if len(governed) != 1 or governed[0].source_kind != "semantic_ingestion_writer_admission":
                raise SemanticWriterAdmissionError("initial writer admission is not an isolated write")
            proposed, manifest = writer_admission_from_record(governed[0])
            if proposed != authorization.admission or manifest != authorization.manifest:
                raise SemanticWriterAdmissionError("initial writer admission authorization is mismatched")
            return
        current_admission, current_manifest = writer_admission_from_record(current_record)
        if authorization.owner is self._admissions._transition_owner:
            writer_records = [record for record in governed if record.memory_id == writer_admission_memory_id()]
            if len(writer_records) != 1:
                raise SemanticWriterAdmissionError("writer transition lacks one authority record")
            proposed_record = writer_records[0]
            proposed, manifest = writer_admission_from_record(proposed_record)
            if proposed == current_admission:
                if len(governed) != 1 or not proposed_record.content.get("draining", False):
                    raise SemanticWriterAdmissionError("writer drain freeze is invalid")
                return
            if _is_observation_activation_write(
                tuple(records), current_admission, current_manifest, proposed, manifest,
                self._admissions._typed_value_registry_history,
                current_record=current_record,
                target=self._admissions._observation_activation_target,
            ):
                return
            if (
                proposed_record.content.get("policy_activation_digest") is not None
                and _is_capability_monitor_demotion_write(
                    tuple(records), current_admission, proposed, current_record
                )
            ):
                return
            if current_admission.activation_digest is not None:
                raise SemanticWriterAdmissionError("legacy writer mutation grammar is retired after ledger activation")
            policy_records = tuple(record for record in records if record not in writer_records)
            policy_projection_records = [
                record
                for record in policy_records
                if record.source_kind.startswith("semantic_projection_")
                or record.memory_id.startswith("semantic_projection:")
            ]
            policy_activation_digest = proposed_record.content.get(
                "policy_activation_digest"
            )
            if policy_activation_digest is not None:
                if _is_capability_monitor_demotion_write(
                    tuple(records), current_admission, proposed, current_record
                ):
                    return
                if (
                    not isinstance(policy_activation_digest, str)
                    or manifest != current_manifest
                    or proposed.admission_id != current_admission.admission_id
                    or proposed.writer_epoch != current_admission.writer_epoch + 1
                    or proposed.previous_admission_digest
                    != current_admission.admission_digest
                    or proposed.active_runtime_mode
                    != current_admission.active_runtime_mode
                    or proposed.active_writer_implementation_fingerprint
                    != current_admission.active_writer_implementation_fingerprint
                    or proposed.accepted_graph_schema_fingerprint
                    != current_admission.accepted_graph_schema_fingerprint
                    or not _is_atomic_projection_publication_write(
                        policy_records,
                        policy_projection_records,
                    )
                    or not any(
                        record.source_kind
                        == "semantic_ingestion_projection_publication"
                        and record.content.get("authority_coordinate_digest")
                        == policy_activation_digest
                        and record.content.get("writer_epoch")
                        == proposed.writer_epoch
                        for record in policy_records
                    )
                ):
                    raise SemanticWriterAdmissionError(
                        "policy writer transition is invalid"
                    )
                return
            migration_records = [
                record for record in governed if record.source_kind.startswith("semantic_ingestion_migration")
            ]
            if (
                len(migration_records) < 4
                or manifest != current_manifest
                or proposed.writer_epoch != current_admission.writer_epoch + 1
                or proposed.previous_admission_digest != current_admission.admission_digest
                or proposed.active_runtime_mode == "legacy_pre_cutover"
                or not proposed_record.content.get("migration_activation_digest")
            ):
                raise SemanticWriterAdmissionError("writer transition is invalid")
            return
        if authorization.owner not in self._admissions._atomic_owners:
            raise SemanticWriterAdmissionError("governed semantic writer is not the atomic owner")
        if authorization.admission != current_admission or authorization.manifest != current_manifest:
            raise SemanticWriterAdmissionError("governed semantic authorization is stale")
        recovery_ledger_write = any(record.source_kind.startswith("semantic_ingestion_observation_recovery_") for record in governed)
        if not recovery_ledger_write:
            if (
                _is_capability_monitor_observation_write(governed)
                or is_capability_monitor_status_initialization_write(governed)
            ):
                return
            if _is_hermes_captured_turn_atomic_write(
                governed,
                self._admissions.commit_binding(current_admission),
            ):
                return
            if _is_catalog_captured_turn_pin_write(
                governed, current, self._admissions.commit_binding(current_admission),
                self._admissions._catalog_bundle_locator,
            ):
                return
            if _is_captured_retained_structured_submission_write(
                governed,
                self._admissions.commit_binding(current_admission),
                current,
            ):
                return
            if _is_hermes_captured_turn_completion_write(
                governed,
                self._admissions.commit_binding(current_admission),
                current,
            ):
                return
        if current_admission.activation_digest is not None:
            registered_snapshot_validator = self._admissions._activated_observation_snapshot_validators.get(authorization.owner)
            if (
                _is_activated_observation_ledger_write(
                    governed, current, history=self._admissions._typed_value_registry_history,
                    target=self._admissions._observation_activation_target,
                    limits=self._admissions._observation_artifact_limits,
                    snapshot_validator=registered_snapshot_validator,
                )
                or (not recovery_ledger_write and (
                    _is_activated_preterminal_write(governed, current, admissions=self._admissions)
                    or _is_activated_stanza_only_write(governed, current, admissions=self._admissions,
                        now=authorization.server_now() if authorization.server_now is not None else self._admissions._now())
                    or _is_activated_structured_grant_revocation_write(governed, current)
                    or _is_activated_agent_local_catalog_visibility_grant_write(governed, current)
                ))
            ):
                if authorization.lease_expires_at is not None and (
                    authorization.server_now is None
                    or authorization.lease_expires_at <= authorization.server_now()
                ):
                    raise SemanticWriterAdmissionError("governed semantic writer lease expired during validation")
                return
            raise SemanticWriterAdmissionError(
                "activated writer requires a complete observation ledger closure"
            )
        if recovery_ledger_write:
            raise SemanticWriterAdmissionError("recovery observation ledger requires its activated writer")
        if any(record.source_kind == "semantic_ingestion_writer_admission" for record in governed):
            raise SemanticWriterAdmissionError("writer admission transition lacks transition authority")
        if (
            not is_capability_monitor_status_initialization_write(governed)
            and any(semantic_control_class(record) == "unknown" for record in governed)
        ):
            raise SemanticWriterAdmissionError("unknown semantic control namespace is forbidden")
        projection_records = [
            record
            for record in governed
            if record.source_kind.startswith("semantic_projection_")
            or record.memory_id.startswith("semantic_projection:")
        ]
        _validate_projection_namespace_records(projection_records)
        if all(record.source_kind == "semantic_ingestion_authorization_authority" for record in governed):
            if len(governed) != 1:
                raise SemanticWriterAdmissionError("authorization authority transition is not isolated")
            return
        if _is_retained_structured_submission_write(
            governed, self._admissions.commit_binding(current_admission)
        ):
            return
        if _is_structured_grant_state_write(
            governed, self._admissions.commit_binding(current_admission)
        ):
            return
        controls = [
            record
            for record in governed
            if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
        ]
        if len(controls) != 1:
            if is_capability_monitor_status_initialization_write(governed):
                return
            if _is_capability_monitor_observation_write(governed):
                return
            if _is_atomic_admission_only_write(
                governed,
                self._admissions.commit_binding(current_admission),
            ):
                return
            # A clarification pointer closure is independently validated
            # above. Its replay aggregate is the only additional governed
            # member and must travel in that same write; it is not a free
            # standing replay-authority mutation.
            if (
                had_conflict_authority_records
                and frozenset(record.source_kind for record in governed)
                in {
                    frozenset({"semantic_ingestion_replay_authority"}),
                    frozenset({
                        "semantic_ingestion_conflict_clarification_transaction",
                        "semantic_ingestion_conflict_clarification_receipt",
                        "semantic_ingestion_replay_authority",
                    }),
                }
                and len(governed)
                in {1, 3}
            ):
                return
            if _is_atomic_projection_publication_write(
                records,
                projection_records,
            ):
                return
            if _is_atomic_projection_migration_progress_write(
                records,
                projection_records,
            ):
                return
            if _is_atomic_clarification_projection_write(
                records,
                projection_records,
            ):
                return
            if _is_semantic_integrity_incident_write(governed):
                return
            if _is_semantic_clean_recovery_write(governed):
                return
            if _is_reference_integrity_bootstrap_write(governed):
                return
            if _is_governance_revocation_write(governed):
                return
            if _is_accepted_identity_operation_write(governed):
                return
            if _is_prepared_source_publication_write(governed):
                return
            if _is_bootstrap_authority_terminal_write(governed):
                return
            if _is_model_all_unresolved_terminal_write(governed):
                return
            if _is_bootstrap_v3_recovery_claim_write(governed, current):
                return
            from memorii.core.semantic_ingestion.stanza_only_publication import validates_stanza_only_write

            if validates_stanza_only_write(records=tuple(governed), current=current,
                    now=authorization.server_now() if authorization.server_now is not None else self._admissions._now(),
                    writer_binding=self._admissions.commit_binding(current_admission)):
                return
            if _is_bootstrap_graph_v3_authority_write(governed, current):
                return
            if _is_bootstrap_graph_v3_epoch_transition_write(governed, current):
                return
            raise SemanticWriterAdmissionError("governed semantic write lacks one atomic control record")
        try:
            binding = SemanticWriterCommitBinding.model_validate(controls[0].content["control"]["writer_binding"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SemanticWriterAdmissionError("governed semantic control binding is corrupt") from exc
        if binding != self._admissions.commit_binding(current_admission):
            raise SemanticWriterAdmissionError("governed semantic control binding is mismatched")
        if _is_bootstrap_handoff_write(governed, controls[0], binding, current=current):
            return
        control_body = controls[0].content["control"]
        operation_fence = OperationFenceBinding.model_validate(control_body["operation_fence"])
        operation_namespace = control_body.get("persistence_namespace_id") or operation_fence.operation_id
        control_id = f"semantic_ingestion:operation:{operation_namespace}"
        prior_control = next((record for record in current if record.memory_id == control_id), None)
        if prior_control is None:
            if current_record.content.get("draining", False):
                raise SemanticWriterAdmissionError("retiring writer epoch is frozen to new operations")
            preplanning = [
                record for record in governed if record.source_kind.startswith("semantic_ingestion_preplanning")
            ]
            _validate_initial_preplanning_generation(preplanning, controls[0], operation_fence, operation_namespace)
            admission_records = [record for record in governed if record not in preplanning]
            if admission_records:
                if _is_retained_source_operation_link(admission_records, operation_fence):
                    return
                _validate_atomic_admission_records(admission_records, operation_fence, binding)
            return
        current_generation = [
            record
            for record in current
            if record.memory_id == control_id
            or record.memory_id.startswith(f"semantic_ingestion:artifact:{operation_namespace}:")
        ]
        _validate_initial_preplanning_generation(
            current_generation, prior_control, operation_fence, operation_namespace
        )
        if len(governed) == 1 and controls[0].memory_id == control_id:
            return
        if _is_bootstrap_v3_claim_lease_renewal_write(governed, current):
            return
        from memorii.core.memory_evolution.atomic_store import is_bootstrap_claim_lease_recovery_batch

        if is_bootstrap_claim_lease_recovery_batch(governed, current, prior_control, allow_native=False):
            return
        if _is_bootstrap_v3_ready_claim_write(governed, current):
            return
        if _is_bootstrap_v3_publish_consume_write(governed, current):
            return
        if _is_bootstrap_graph_v3_group_commit_write(governed, current):
            return
        if _is_bootstrap_graph_v3_checkpoint_write(governed, current):
            return
        if _is_bootstrap_graph_v3_terminal_write(governed, current):
            return
        generation_records = [
            record
            for record in governed
            if record.memory_id.startswith(f"semantic_ingestion:generation:{operation_namespace}:")
        ]
        replay_authority_records = [
            record for record in governed if semantic_control_class(record) == "replay_authority"
        ]
        if len(generation_records) != (len(governed) - len(projection_records) - len(replay_authority_records) - 1):
            raise SemanticWriterAdmissionError("generation contains cross-operation governed records")
        manifests = [
            record
            for record in generation_records
            if record.content.get("semantic_ingestion_kind") == "generation_manifest"
        ]
        if len(manifests) != 1:
            raise SemanticWriterAdmissionError("generation requires exactly one manifest")
        member_records = [
            record
            for record in generation_records
            if record.content.get("semantic_ingestion_kind") == "generation_member"
        ]
        manifest_members = manifests[0].content.get("members")
        if not isinstance(manifest_members, (list, tuple)) or len(manifest_members) != len(member_records):
            raise SemanticWriterAdmissionError("generation manifest membership is incomplete")
        expected = {item.get("member_id") for item in manifest_members if isinstance(item, dict)}
        actual = {record.content.get("member", {}).get("member_id") for record in member_records}
        if expected != actual or len(expected) != len(member_records):
            raise SemanticWriterAdmissionError("generation manifest membership is inconsistent")
        if current_admission.active_runtime_mode == "evidence_only" and any(
            record.content.get("member", {}).get("kind") in {"graph_delta", "event_batch"} for record in member_records
        ):
            raise SemanticWriterAdmissionError("evidence-only writer cannot publish graph or event effects")
        if projection_records and not any(
            record.content.get("member", {}).get("kind") == "event_batch" for record in member_records
        ):
            raise SemanticWriterAdmissionError("projection publication lacks its atomic event generation")
        has_event_member = any(
            record.content.get("member", {}).get("kind") == "event_batch" for record in member_records
        )
        if has_event_member:
            _validate_replay_authority_closure(replay_authority_records)
        elif replay_authority_records:
            _validate_non_event_replay_authority_closure(replay_authority_records)


def _validate_catalog_authority_administration_write(
    records: tuple[CanonicalMemoryRecord, ...],
    current: tuple[CanonicalMemoryRecord, ...],
) -> None:
    """Allow seed genesis or the one verified generated default release closure."""

    from memorii.core.semantic_ingestion.catalog_authority import (
        CatalogChildVersionV2,
        CatalogSelectionPointer,
        CatalogVersion,
        catalog_selection_pointer_memory_id,
        catalog_version_memory_id,
    )

    try:
        version_record = next(
            record
            for record in records
            if record.source_kind == "semantic_ingestion_catalog_version"
        )
        pointer_record = next(
            record
            for record in records
            if record.source_kind == "semantic_ingestion_catalog_selection_pointer"
        )
        raw_version = version_record.content["catalog_version"]
        version = (
            CatalogVersion.model_validate(raw_version)
            if raw_version.get("schema_version") == 1
            else CatalogChildVersionV2.model_validate(raw_version)
        )
        pointer = CatalogSelectionPointer.model_validate(
            pointer_record.content["catalog_selection_pointer"]
        )
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError) as exc:
        raise SemanticWriterAdmissionError(
            "catalog authority administration closure is invalid"
        ) from exc
    if len(records) != 2 or (
        version_record.memory_id != catalog_version_memory_id(version)
        or pointer_record.memory_id != catalog_selection_pointer_memory_id(
            pointer.catalog_scope
        )
    ):
        raise SemanticWriterAdmissionError(
            "catalog authority administration closure is invalid"
        )
    if isinstance(version, CatalogVersion):
        valid = (
            pointer.selected_version_id == version.version_id
            and pointer.selected_version_digest == version.version_digest
            and pointer.pointer_revision == 1
            and pointer.predecessor_pointer_digest is None
            and not any(record.source_kind in {
                "semantic_ingestion_catalog_version",
                "semantic_ingestion_catalog_selection_pointer",
            } for record in current)
        )
    else:
        from memorii.core.semantic_ingestion.default_catalog_package import (
            load_packaged_default_catalog_release,
        )
        try:
            release = load_packaged_default_catalog_release()
            current_versions = [
                item for item in current
                if item.source_kind == "semantic_ingestion_catalog_version"
            ]
            current_pointers = [
                item for item in current
                if item.source_kind == "semantic_ingestion_catalog_selection_pointer"
            ]
            seed = CatalogVersion.genesis(catalog_digest=release.catalog_digest)
            seed_pointer = CatalogSelectionPointer.genesis(version=seed)
            valid = (
                version == release.child_version
                and pointer.selected_version_id == version.version_id
                and pointer.selected_version_digest == version.version_digest
                and pointer.pointer_revision == 2
                and pointer.predecessor_pointer_digest == seed_pointer.pointer_digest
                and len(current_versions) == len(current_pointers) == 1
                and CatalogVersion.model_validate(current_versions[0].content["catalog_version"]) == seed
                and CatalogSelectionPointer.model_validate(
                    current_pointers[0].content["catalog_selection_pointer"]
                ) == seed_pointer
            )
        except (KeyError, TypeError, ValueError):
            valid = False
    if not valid:
        raise SemanticWriterAdmissionError(
            "catalog authority administration closure is invalid"
        )


def _validate_conflict_authority_administration_write(
    records: tuple[CanonicalMemoryRecord, ...],
    current: tuple[CanonicalMemoryRecord, ...],
) -> None:
    from memorii.core.memory_evolution.conflict_attention import (
        ActiveSemanticConflictResolverAuthority,
        SemanticConflictResolverAuthority,
    )
    from memorii.core.memory_evolution.projection_history import (
        ProjectionHistoryError,
        decode_conflict_authority_record,
    )

    try:
        decoded = tuple(decode_conflict_authority_record(record) for record in records)
        by_type = {record_type: value for record_type, value, _ in decoded}
        if (
            len(records) != 3
            or set(by_type)
            != {
                "resolver_authority",
                "resolver_pointer_history",
                "resolver_pointer",
            }
        ):
            raise ValueError
        authority = SemanticConflictResolverAuthority.model_validate(
            by_type["resolver_authority"]
        )
        pointer = ActiveSemanticConflictResolverAuthority.model_validate(
            by_type["resolver_pointer"]
        )
        pointer_history = ActiveSemanticConflictResolverAuthority.model_validate(
            by_type["resolver_pointer_history"]
        )
    except (ProjectionHistoryError, TypeError, ValueError) as exc:
        raise SemanticWriterAdmissionError(
            "conflict authority administration closure is invalid"
        ) from exc
    expected_authority_id = (
        "semantic_ingestion:conflict-authority:resolver:"
        f"{authority.authority_record_id}"
    )
    expected_pointer_id = (
        "semantic_ingestion:conflict-authority:resolver-pointer:"
        f"{pointer.tenant_partition_id}:{pointer.renderer_schema}"
    )
    expected_pointer_history_id = (
        "semantic_ingestion:conflict-authority:resolver-pointer-history:"
        f"{pointer.tenant_partition_id}:{pointer.renderer_schema}:"
        f"{pointer.pointer_revision}"
    )
    proposed_ids = {record.memory_id for record in records}
    current_pointer_record = next(
        (record for record in current if record.memory_id == expected_pointer_id), None
    )
    if (
        proposed_ids
        != {
            expected_authority_id,
            expected_pointer_history_id,
            expected_pointer_id,
        }
        or pointer_history != pointer
        or pointer.authority_record_id != authority.authority_record_id
        or pointer.authority_record_digest != authority.authority_record_digest
        or pointer.tenant_partition_id != authority.tenant_partition_id
        or pointer.renderer_schema != authority.renderer_schema
        or (
            current_pointer_record is None
            and (
                authority.authority_revision != 1
                or pointer.pointer_revision != 1
                or pointer.predecessor_pointer_digest is not None
            )
        )
    ):
        raise SemanticWriterAdmissionError(
            "conflict authority administration closure is invalid"
        )
    if current_pointer_record is not None:
        try:
            _, current_value, _ = decode_conflict_authority_record(
                current_pointer_record
            )
            current_pointer = ActiveSemanticConflictResolverAuthority.model_validate(
                current_value
            )
        except (ProjectionHistoryError, ValueError) as exc:
            raise SemanticWriterAdmissionError(
                "current conflict authority pointer is corrupt"
            ) from exc
        if (
            pointer.pointer_revision != current_pointer.pointer_revision + 1
            or pointer.predecessor_pointer_digest != current_pointer.pointer_digest
        ):
            raise SemanticWriterAdmissionError(
                "conflict authority administration revision is invalid"
            )
        current_authority_record = next(
            (
                record
                for record in current
                if record.memory_id
                == "semantic_ingestion:conflict-authority:resolver:"
                f"{current_pointer.authority_record_id}"
            ),
            None,
        )
        if current_authority_record is None:
            raise SemanticWriterAdmissionError(
                "current conflict authority record is absent"
            )
        try:
            _, current_authority_value, _ = decode_conflict_authority_record(
                current_authority_record
            )
            current_authority = SemanticConflictResolverAuthority.model_validate(
                current_authority_value
            )
        except (ProjectionHistoryError, ValueError) as exc:
            raise SemanticWriterAdmissionError(
                "current conflict authority record is corrupt"
            ) from exc
        if (
            authority.authority_revision != current_authority.authority_revision + 1
            or authority.predecessor_authority_record_digest
            != current_authority.authority_record_digest
        ):
            raise SemanticWriterAdmissionError(
                "conflict authority administration revision is invalid"
            )


def _validate_conflict_authority_atomic_closure(
    records: tuple[CanonicalMemoryRecord, ...],
    complete_write: tuple[CanonicalMemoryRecord, ...],
    current: tuple[CanonicalMemoryRecord, ...],
    server_now: datetime,
) -> None:
    from memorii.core.memory_evolution.conflict_attention import (
        ActiveSemanticConflict,
        ActiveSemanticConflictResolverAuthority,
        ConflictClarificationAttempt,
        ConflictClarificationAttemptResult,
        ConflictClarificationProcessingReceipt,
        ConflictClarificationWork,
        SemanticConflictClarificationNonceConsumption,
        SemanticConflictClarificationSubmissionGeneration,
        SemanticConflictClarificationSubmissionOperation,
        SemanticConflictClarificationTransition,
        SemanticConflictClarificationWorkGeneration,
        SemanticConflictLedgerHead,
        SemanticConflictResolverAuthority,
        VerifiedUserConfirmation,
        decode_persisted_conflict_generation,
        verified_user_confirmation_digest,
    )
    from memorii.core.memory_evolution.projection_history import (
        ProjectionHistoryError,
        decode_conflict_authority_record,
    )

    try:
        decoded = tuple(decode_conflict_authority_record(record) for record in records)
        record_types = tuple(value[0] for value in decoded)
        immutable_coordinates = tuple(
            coordinate
            for record_type, _, coordinate in decoded
            if record_type in {"introduction", "transition", "clarification_transition"}
            and coordinate is not None
        )
        heads = tuple(
            SemanticConflictLedgerHead.model_validate(value)
            for record_type, value, _ in decoded
            if record_type == "ledger_head"
        )
    except (ProjectionHistoryError, TypeError, ValueError) as exc:
        raise SemanticWriterAdmissionError(
            "semantic conflict authority closure is invalid"
        ) from exc
    try:
        submissions = tuple(
            decode_persisted_conflict_generation(
                value, SemanticConflictClarificationSubmissionGeneration
            )
            for record_type, value, _ in decoded
            if record_type == "clarification_submission"
        )
        submission_operations = tuple(
            decode_persisted_conflict_generation(
                value, SemanticConflictClarificationSubmissionOperation
            )
            for record_type, value, _ in decoded
            if record_type == "clarification_submission_operation"
        )
        nonce_consumptions = tuple(
            decode_persisted_conflict_generation(
                value, SemanticConflictClarificationNonceConsumption
            )
            for record_type, value, _ in decoded
            if record_type == "clarification_nonce_consumption"
        )
        confirmation_proofs = tuple(
            decode_persisted_conflict_generation(value, VerifiedUserConfirmation)
            for record_type, value, _ in decoded
            if record_type == "clarification_confirmation_proof"
        )
        work_generations = tuple(
            decode_persisted_conflict_generation(
                value, SemanticConflictClarificationWorkGeneration
            )
            for record_type, value, _ in decoded
            if record_type == "clarification_work"
        )
        work_members = tuple(
            decode_persisted_conflict_generation(value, ConflictClarificationWork)
            for record_type, value, _ in decoded
            if record_type == "clarification_work_member"
        )
        attempt_members = tuple(
            decode_persisted_conflict_generation(value, ConflictClarificationAttempt)
            for record_type, value, _ in decoded
            if record_type == "clarification_attempt_member"
        )
        result_members = tuple(
            decode_persisted_conflict_generation(value, ConflictClarificationAttemptResult)
            for record_type, value, _ in decoded
            if record_type == "clarification_attempt_result_member"
        )
    except (TypeError, ValueError) as exc:
        raise SemanticWriterAdmissionError(
            "semantic conflict authority closure is invalid"
        ) from exc
    try:
        for record, (record_type, value, _) in zip(records, decoded, strict=True):
            if record_type == "clarification_work_member":
                member = decode_persisted_conflict_generation(
                    value, ConflictClarificationWork
                )
                expected_id = (
                    "semantic_ingestion:conflict-authority:clarification-work-member:"
                    f"{member.work_digest}"
                )
            elif record_type == "clarification_attempt_member":
                member = decode_persisted_conflict_generation(
                    value, ConflictClarificationAttempt
                )
                expected_id = (
                    "semantic_ingestion:conflict-authority:clarification-attempt-member:"
                    f"{member.attempt_digest}"
                )
            elif record_type == "clarification_attempt_result_member":
                member = decode_persisted_conflict_generation(
                    value, ConflictClarificationAttemptResult
                )
                expected_id = (
                    "semantic_ingestion:conflict-authority:clarification-attempt-result-member:"
                    f"{member.result_digest}"
                )
            elif record_type == "clarification_submission_operation":
                member = decode_persisted_conflict_generation(
                    value, SemanticConflictClarificationSubmissionOperation
                )
                expected_id = (
                    "semantic_ingestion:conflict-authority:clarification-submission-operation:"
                    f"{member.operation_id}"
                )
            elif record_type == "clarification_nonce_consumption":
                member = decode_persisted_conflict_generation(
                    value, SemanticConflictClarificationNonceConsumption
                )
                expected_id = (
                    "semantic_ingestion:conflict-authority:clarification-nonce-consumption:"
                    f"{member.nonce_digest}"
                )
            elif record_type == "clarification_confirmation_proof":
                member = decode_persisted_conflict_generation(
                    value, VerifiedUserConfirmation
                )
                expected_id = (
                    "semantic_ingestion:conflict-authority:clarification-confirmation-proof:"
                    f"{verified_user_confirmation_digest(member)}"
                )
            else:
                continue
            if record.memory_id != expected_id:
                raise ValueError
    except (TypeError, ValueError) as exc:
        raise SemanticWriterAdmissionError(
            "semantic conflict authority closure is invalid"
        ) from exc
    allowed_types = {
        "introduction",
        "transition",
        "clarification_transition",
        "clarification_submission",
        "clarification_submission_operation",
        "clarification_confirmation_proof",
        "clarification_nonce_consumption",
        "clarification_work",
        "clarification_work_member",
        "clarification_attempt_member",
        "clarification_attempt_result_member",
        "pointer_history",
        "active_pointer",
        "ledger_head",
    }
    projection_records = tuple(
        record
        for record in complete_write
        if record.source_kind.startswith("semantic_projection_")
    )
    if work_generations:
        # Claim and renewal append no pointer transition: their complete CAS is
        # one immutable successor keyed by an already durable predecessor.
        # Do not let an arbitrary record type piggyback on that narrow closure.
        if len(work_generations) != 1:
            raise SemanticWriterAdmissionError(
                "semantic conflict authority closure is invalid"
            )
        generation = work_generations[0]
        projection_supersession = (
            generation.transition is None
            and "transition" in record_types
            and not any(
                record.source_kind
                == "semantic_ingestion_conflict_clarification_receipt"
                for record in complete_write
            )
        )
        transitions = tuple(
            decode_persisted_conflict_generation(
                value, SemanticConflictClarificationTransition
            )
            for record_type, value, _ in decoded
            if record_type == "clarification_transition"
        )
        expected_members = (
            1 + (1 if generation.attempt is not None else 0)
            + (1 if generation.attempt_result is not None else 0)
        )
        if (
            len(work_members) != 1
            or work_members[0] != generation.work
            or len(attempt_members) != (1 if generation.attempt is not None else 0)
            or (generation.attempt is not None and attempt_members[0] != generation.attempt)
            or len(result_members) != (1 if generation.attempt_result is not None else 0)
            or (
                generation.attempt_result is not None
                and result_members[0] != generation.attempt_result
            )
            or (
                generation.transition is None
                # Terminal semantic completion appends its ordinary work
                # successor together with receipt/effect records.  Its exact
                # composite closure is checked in the terminal branch below.
                and not any(
                    record.source_kind
                    == "semantic_ingestion_conflict_clarification_receipt"
                    for record in complete_write
                )
                and not projection_supersession
                and len(records) != 1 + expected_members
            )
        ):
            raise SemanticWriterAdmissionError(
                "semantic conflict authority closure is invalid"
            )
        predecessor: ConflictClarificationWork | None = None
        try:
            submissions_by_transition_digest = {}
            successors_by_predecessor_digest = {}
            active_pointer = None
            current_head = None
            for record in current:
                if record.source_kind != "semantic_ingestion_conflict_authority":
                    continue
                record_type, value, _ = decode_conflict_authority_record(record)
                if (
                    record_type == "active_pointer"
                    and record.memory_id
                    == "semantic_ingestion:conflict-authority:pointer:"
                    f"{generation.work.conflict_id}"
                ):
                    active_pointer = ActiveSemanticConflict.model_validate(value)
                    continue
                if record_type == "ledger_head":
                    if current_head is not None:
                        raise ValueError
                    current_head = SemanticConflictLedgerHead.model_validate(value)
                    continue
                if record_type == "clarification_submission":
                    submission = decode_persisted_conflict_generation(
                        value, SemanticConflictClarificationSubmissionGeneration
                    )
                    submissions_by_transition_digest[submission.transition.transition_digest] = submission
                    candidate = submission.work
                elif record_type == "clarification_work":
                    successor = decode_persisted_conflict_generation(
                        value, SemanticConflictClarificationWorkGeneration
                    )
                    if successor.predecessor_work_digest in successors_by_predecessor_digest:
                        raise ValueError
                    successors_by_predecessor_digest[successor.predecessor_work_digest] = successor
                    candidate = successor.work
                else:
                    candidate = None
                if candidate is not None and candidate.work_digest == generation.predecessor_work_digest:
                    if predecessor is not None:
                        raise ValueError
                    predecessor = candidate
            # A queue successor may only extend the submitted generation that
            # is live at this conflict's active pointer.  Historic exhausted
            # chains remain immutable audit data, never writable queue roots.
            if active_pointer is None:
                raise ValueError
            active_submission = submissions_by_transition_digest.get(
                active_pointer.current_record_digest
            )
            if active_submission is None:
                raise ValueError
            current_work = active_submission.work
            seen_work_digests = set()
            while current_work.work_digest in successors_by_predecessor_digest:
                if current_work.work_digest in seen_work_digests:
                    raise ValueError
                seen_work_digests.add(current_work.work_digest)
                current_work = successors_by_predecessor_digest[current_work.work_digest].work
            if current_work.work_digest != generation.predecessor_work_digest:
                raise ValueError
        except (ProjectionHistoryError, TypeError, ValueError) as exc:
            raise SemanticWriterAdmissionError(
                "semantic conflict authority closure is invalid"
            ) from exc
        if (
            predecessor is None
            or generation.work.conflict_id != predecessor.conflict_id
            or generation.work.conflict_revision != predecessor.conflict_revision
            or generation.work.proposal_digest != predecessor.proposal_digest
            or generation.work.processing_operation_id != predecessor.processing_operation_id
            or generation.work.work_revision != predecessor.work_revision + 1
            or (predecessor.owner_token is None and (
                not (
                    projection_supersession
                    and generation.attempt is None
                    and generation.attempt_result is None
                    and generation.work.owner_token is None
                    and generation.work.ownership_epoch == predecessor.ownership_epoch
                    and generation.work.attempt_count == predecessor.attempt_count
                )
                and (
                    generation.attempt is None
                    or generation.attempt_result is not None
                    or generation.work.owner_token is None
                    or generation.work.ownership_epoch != predecessor.ownership_epoch + 1
                    or generation.work.attempt_count != predecessor.attempt_count
                )
            ))
            or (predecessor.owner_token is not None and not (
                # Renewal preserves the attempt and ownership epoch.
                (
                    generation.attempt is None
                    and generation.attempt_result is None
                    and generation.transition is None
                    and generation.work.owner_token == predecessor.owner_token
                    and generation.work.ownership_epoch == predecessor.ownership_epoch
                    and generation.work.attempt_count == predecessor.attempt_count
                )
                # Reclaim closes the expired attempt and starts a fresh epoch.
                or (
                    projection_supersession
                    and generation.attempt is None
                    and generation.attempt_result is not None
                    and generation.attempt_result.outcome.value == "superseded"
                    and generation.work.owner_token is None
                    and generation.work.ownership_epoch == predecessor.ownership_epoch
                    and generation.work.attempt_count == predecessor.attempt_count
                    and generation.attempt_result.downstream_receipt_digest is None
                    and generation.attempt_result.superseded_by_conflict_revision is not None
                )
                or (
                    generation.attempt is not None
                    and generation.attempt_result is not None
                    and generation.attempt_result.outcome.value == "lease_expired"
                    and generation.work.owner_token is not None
                    and generation.work.ownership_epoch == predecessor.ownership_epoch + 1
                    and generation.work.attempt_count == predecessor.attempt_count
                )
                # Failure closes the current attempt and makes work unowned.
                or (
                    generation.attempt is None
                    and generation.attempt_result is not None
                    and generation.attempt_result.outcome.value
                    in {
                        "retryable_failure",
                        "terminal_failure",
                        "accepted",
                        "rejected",
                        "insufficient",
                    }
                    and generation.work.owner_token is None
                    and generation.work.ownership_epoch == predecessor.ownership_epoch
                    and generation.work.attempt_count
                    == predecessor.attempt_count
                    + (
                        1
                        if generation.attempt_result.outcome.value
                        == "retryable_failure"
                        else 0
                    )
                )
            ))
        ):
            raise SemanticWriterAdmissionError(
                "semantic conflict authority closure is invalid"
            )
        if generation.transition is not None:
            # Exhaustion is not a queue-only successor.  It is the same-plane
            # lifecycle CAS that reopens the conflict, so the work generation
            # must carry the exact transition, pointer/history pair, and ledger
            # head which ProjectionHistoryRepository writes atomically.
            transition = generation.transition
            try:
                if (
                    len(transitions) != 1
                    or transitions[0] != transition
                    or current_head is None
                    or transition.conflict_id != generation.work.conflict_id
                    or transition.predecessor_conflict_revision
                    != active_pointer.current_conflict_revision
                    or transition.predecessor_record_digest
                    != active_pointer.current_record_digest
                    or transition.predecessor_status.value
                    != "clarification_submitted"
                    or transition.record_coordinate
                    != current_head.last_record_coordinate + 1
                    or transition.transition_coordinate
                    != active_pointer.pointer_revision + 1
                    or len(records) != 1 + expected_members + 4
                    or record_types.count("clarification_transition") != 1
                    or record_types.count("pointer_history") != 1
                    or record_types.count("active_pointer") != 1
                    or record_types.count("ledger_head") != 1
                ):
                    raise ValueError
                transition_id = (
                    "semantic_ingestion:conflict-authority:clarification-transition:"
                    f"{transition.transition_digest}"
                )
                successor_body = {
                    "conflict_id": transition.conflict_id,
                    "current_conflict_revision": transition.resulting_attention.conflict_revision,
                    "current_record_id": transition_id,
                    "current_record_digest": transition.transition_digest,
                    "pointer_revision": active_pointer.pointer_revision + 1,
                    "predecessor_pointer_digest": active_pointer.pointer_digest,
                }
                successor_pointer = ActiveSemanticConflict(
                    **successor_body,
                    pointer_digest=sha256(
                        b"memorii.semantic-conflict-active-pointer.v1\0"
                        + encode_typed_value(successor_body)
                    ).hexdigest(),
                )
                successor_head = SemanticConflictLedgerHead.create(
                    repository_id=current_head.repository_id,
                    last_record_coordinate=transition.record_coordinate,
                    head_revision=current_head.head_revision + 1,
                    predecessor_head_digest=current_head.head_digest,
                )
                by_type = {
                    record_type: (record, value)
                    for record, (record_type, value, _) in zip(
                        records, decoded, strict=True
                    )
                    if record_type
                    in {"clarification_transition", "pointer_history", "active_pointer", "ledger_head"}
                }
                history_id = (
                    "semantic_ingestion:conflict-authority:pointer-history:"
                    f"{transition.conflict_id}:{successor_pointer.pointer_revision}"
                )
                pointer_id = (
                    "semantic_ingestion:conflict-authority:pointer:"
                    f"{transition.conflict_id}"
                )
                if (
                    by_type["clarification_transition"][0].memory_id != transition_id
                    or by_type["pointer_history"][0].memory_id != history_id
                    or by_type["active_pointer"][0].memory_id != pointer_id
                    or by_type["ledger_head"][0].memory_id
                    != "semantic_ingestion:conflict-authority:ledger-head"
                    or ActiveSemanticConflict.model_validate(by_type["pointer_history"][1])
                    != successor_pointer
                    or ActiveSemanticConflict.model_validate(by_type["active_pointer"][1])
                    != successor_pointer
                    or SemanticConflictLedgerHead.model_validate(by_type["ledger_head"][1])
                    != successor_head
                ):
                    raise ValueError
            except (KeyError, TypeError, ValueError) as exc:
                raise SemanticWriterAdmissionError(
                    "semantic conflict authority closure is invalid"
                ) from exc
        if not any(
            record.source_kind
            == "semantic_ingestion_conflict_clarification_receipt"
            for record in complete_write
        ):
            return
    if submissions:
        # Submission is a pointer transition plus its immutable operation,
        # proposal, and initial unclaimed work.  The generation's strict model
        # validation binds all those members; require the exact transition to
        # be present in this same write before accepting the pointer closure.
        transitions = tuple(
            decode_persisted_conflict_generation(
                value, SemanticConflictClarificationTransition
            )
            for record_type, value, _ in decoded
            if record_type == "clarification_transition"
        )
        if (
            len(submissions) != 1
            or len(transitions) != 1
            or submissions[0].transition != transitions[0]
            or len(submission_operations) != 1
            or submission_operations[0].operation_id != submissions[0].operation_receipt.operation_id
            or submission_operations[0].request_digest != submissions[0].operation_receipt.request_digest
            or submission_operations[0].proposal_digest != submissions[0].operation_receipt.proposal_digest
            or submission_operations[0].operation_receipt_digest != submissions[0].operation_receipt.receipt_digest
            or submission_operations[0].generation_digest != submissions[0].generation_digest
            or submission_operations[0].verified_confirmation_digest != submissions[0].operation_receipt.verified_confirmation_digest
            or len(nonce_consumptions) != (1 if submissions[0].verified_confirmation is not None else 0)
            or len(confirmation_proofs) != (1 if submissions[0].verified_confirmation is not None else 0)
            or (
                submissions[0].verified_confirmation is not None
                and confirmation_proofs[0] != submissions[0].verified_confirmation
            )
            or (submissions[0].verified_confirmation is not None and nonce_consumptions[0].operation_id != submissions[0].operation_receipt.operation_id)
            or len(work_members) != 1
            or work_members[0] != submissions[0].work
            or attempt_members
            or result_members
        ):
            raise SemanticWriterAdmissionError(
                "semantic conflict authority closure is invalid"
            )
    terminal_transitions = tuple(
        decode_persisted_conflict_generation(value, SemanticConflictClarificationTransition)
        for record_type, value, _ in decoded
        if record_type == "clarification_transition"
    )
    if (
        not submissions
        and len(terminal_transitions) == 1
        and terminal_transitions[0].reason.value in {"accepted", "rejected", "insufficient"}
    ):
        # Semantic completion is a composite write, never a loose pointer
        # edge.  The already durable attempt is intentionally not repeated;
        # its terminal work successor and result member bind it to the one
        # receipt carried by the same complete memory-plane write.
        transition = terminal_transitions[0]
        receipts = tuple(
            record
            for record in complete_write
            if record.source_kind == "semantic_ingestion_conflict_clarification_receipt"
        )
        transactions = tuple(
            record
            for record in complete_write
            if record.source_kind == "semantic_ingestion_conflict_clarification_transaction"
        )
        try:
            if len(result_members) != 1:
                raise ValueError
            receipt = (
                ConflictClarificationProcessingReceipt.model_validate_json(
                    json.dumps(receipts[0].content["receipt"])
                )
                if len(receipts) == 1
                else None
            )
            current_attempt = next(
                decode_persisted_conflict_generation(value, ConflictClarificationAttempt)
                for record in current
                if record.memory_id
                == "semantic_ingestion:conflict-authority:clarification-attempt-member:"
                f"{result_members[0].attempt_digest}"
                for record_type, value, _ in (decode_conflict_authority_record(record),)
                if record_type == "clarification_attempt_member"
            )
            if (
                len(transactions) != 1
                or receipt is None
                or len(work_generations) != 1
                or len(work_members) != 1
                or len(result_members) != 1
                or attempt_members
                or transition.resulting_attention.status.value
                != ("resolved" if transition.reason.value == "accepted" else "open")
                or receipt.conflict_id != transition.conflict_id
                or receipt.conflict_revision != transition.resulting_attention.conflict_revision
                or receipt.proposal_digest != transition.proposal_digest
                or receipt.processing_operation_id != transition.processing_operation_id
                or receipt.committed_outcome != transition.reason.value
                or result_members[0].outcome.value != transition.reason.value
                or result_members[0].downstream_receipt_digest != receipt.receipt_digest
                or result_members[0].attempt_digest != current_attempt.attempt_digest
                or result_members[0].processing_operation_id != receipt.processing_operation_id
                or work_members[0].owner_token is not None
                or work_members[0].lease_expires_at is not None
                or work_members[0].downstream_receipt_digest != receipt.receipt_digest
                or work_members[0].predecessor_work_digest is None
                or work_members[0].processing_operation_id != receipt.processing_operation_id
                or work_generations[0].predecessor_work_digest
                != work_members[0].predecessor_work_digest
                or work_generations[0].work != work_members[0]
                or work_generations[0].attempt is not None
                or work_generations[0].attempt_result != result_members[0]
                or work_generations[0].transition is not None
            ):
                raise ValueError
            if transition.reason.value == "accepted" and not any(
                record.source_kind == "semantic_ingestion_event_batch"
                for record in complete_write
            ):
                raise ValueError
            if transition.reason.value != "accepted" and any(
                record.source_kind == "semantic_ingestion_event_batch"
                for record in complete_write
            ):
                raise ValueError
        except (IndexError, KeyError, StopIteration, TypeError, ValueError) as exc:
            raise SemanticWriterAdmissionError(
                "semantic clarification completion closure is invalid"
            ) from exc
    if (
        # Projection publication supplies the ordinary conflict closure.  A
        # clarification lifecycle edge is independently complete: it carries
        # its own pointer/history/head CAS and must not be routed through the
        # resolver-authority administration capability.
        not projection_records
        and not any(record_type == "clarification_transition" for record_type in record_types)
        or not set(record_types) <= allowed_types
        or len(heads) != (1 if immutable_coordinates else 0)
        or record_types.count("pointer_history") != len(immutable_coordinates)
        or record_types.count("active_pointer")
        != len(immutable_coordinates)
        or record_types.count("active_pointer")
        != len(
            {
                record.memory_id
                for record in records
                if record.content.get("authority_record_type") == "active_pointer"
            }
        )
        or (
            immutable_coordinates
            and (
                tuple(sorted(immutable_coordinates))
                != tuple(
                    range(
                        min(immutable_coordinates),
                        max(immutable_coordinates) + 1,
                    )
                )
                or heads[0].last_record_coordinate != max(immutable_coordinates)
            )
        )
    ):
        raise SemanticWriterAdmissionError(
            "semantic conflict authority closure is invalid"
        )
    at = server_now.astimezone(UTC)
    current_by_id = {record.memory_id: record for record in current}
    for record_type, value, _ in decoded:
        if record_type not in {"introduction", "transition"} or not isinstance(
            value, dict
        ):
            continue
        if (
            record_type == "transition"
            and value.get("reason") == "projection_resolved"
        ):
            continue
        display = value.get("display")
        if not isinstance(display, dict):
            raise SemanticWriterAdmissionError(
                "semantic conflict resolver closure is invalid"
            )
        authority_id = (
            "semantic_ingestion:conflict-authority:resolver:"
            f"{display.get('authority_record_id')}"
        )
        pointer_id = (
            "semantic_ingestion:conflict-authority:resolver-pointer:"
            f"{value.get('scope', {}).get('tenant_partition_id')}:"
            f"{display.get('renderer_schema')}"
        )
        authority_record = current_by_id.get(authority_id)
        pointer_record = current_by_id.get(pointer_id)
        if authority_record is None or pointer_record is None:
            raise SemanticWriterAdmissionError(
                "semantic conflict resolver closure is absent"
            )
        try:
            authority = SemanticConflictResolverAuthority.model_validate(
                decode_conflict_authority_record(authority_record)[1]
            )
            pointer = ActiveSemanticConflictResolverAuthority.model_validate(
                decode_conflict_authority_record(pointer_record)[1]
            )
        except (ProjectionHistoryError, ValueError) as exc:
            raise SemanticWriterAdmissionError(
                "semantic conflict resolver closure is corrupt"
            ) from exc
        if (
            authority.status != "active"
            or not authority.valid_from <= at < authority.valid_until
            or authority.authority_record_id != display.get("authority_record_id")
            or authority.authority_record_digest
            != display.get("authority_record_digest")
            or authority.valid_until != display.get("authority_valid_until")
            or pointer.authority_record_id != authority.authority_record_id
            or pointer.authority_record_digest != authority.authority_record_digest
            or pointer.pointer_digest != display.get("authority_pointer_digest")
        ):
            raise SemanticWriterAdmissionError(
                "semantic conflict resolver closure is stale or expired"
            )


def _validate_projection_namespace_records(
    records: list[CanonicalMemoryRecord],
) -> None:
    for record in records:
        if (
            record.source_kind not in _SEMANTIC_PROJECTION_SOURCE_KINDS
            or not record.memory_id.startswith("semantic_projection:")
            or record.content.get("projection_authority_kind")
            not in {
                "certificate",
                "generation",
                "history_entry",
                "active_pointer",
                "projection",
                "decay_command",
                "migration_plan",
                "migration_catch_up",
                "migration_command",
                "migration_result",
                "migration_cutover",
            }
        ):
            raise SemanticWriterAdmissionError("semantic projection namespace or source kind is invalid")


def _is_atomic_projection_publication_write(
    records: tuple[CanonicalMemoryRecord, ...],
    projection_records: list[CanonicalMemoryRecord],
) -> bool:
    envelopes = tuple(
        record
        for record in records
        if record.source_kind == "semantic_ingestion_projection_publication"
    )
    non_projection = tuple(
        record for record in records if record not in projection_records
    )
    replay_kinds = {
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
    }
    if (
        len(envelopes) != 1
        or len(non_projection) != 1 + len(replay_kinds)
        or {record.source_kind for record in non_projection if record not in envelopes}
        != replay_kinds
    ):
        return False
    envelope = envelopes[0]
    expected_fields = {
        "semantic_ingestion_kind",
        "publication_kind",
        "projection_kind",
        "repository_id",
        "operation_id",
        "authority_coordinate_digest",
        "policy_snapshot_digest",
        "active_policy_fingerprint",
        "complete_read_set_digest",
        "writer_epoch",
        "certificate_digest",
        "generation_digest",
        "pointer_digest",
        "pointer_publication_kind",
        "envelope_digest",
    }
    content = envelope.content
    if (
        set(content) != expected_fields
        or content.get("semantic_ingestion_kind") != "projection_publication"
        or content.get("publication_kind")
        not in {
            "trust_decay_schedule",
            "trust_decay_threshold",
            "temporal_policy_migration",
            "trust_policy_migration",
        }
        or content.get("projection_kind") not in {"temporal", "trust"}
        or content.get("pointer_publication_kind")
        not in {"projection_commit", "migration_cutover"}
        or not isinstance(content.get("writer_epoch"), int)
        or content["writer_epoch"] < 1
    ):
        return False
    digest_fields = (
        "authority_coordinate_digest",
        "policy_snapshot_digest",
        "active_policy_fingerprint",
        "complete_read_set_digest",
        "certificate_digest",
        "generation_digest",
        "pointer_digest",
        "envelope_digest",
    )
    if any(
        not isinstance(content.get(field), str)
        or len(content[field]) != 64
        or any(character not in "0123456789abcdef" for character in content[field])
        for field in digest_fields
    ):
        return False
    envelope_body = {key: value for key, value in content.items() if key != "envelope_digest"}
    if (
        content["envelope_digest"] != sha256(encode_typed_value(envelope_body)).hexdigest()
        or envelope.memory_id
        != "semantic_ingestion:projection-publication:"
        + sha256(str(content["operation_id"]).encode()).hexdigest()
        or envelope.domain != MemoryDomain.EXECUTION
        or envelope.status != CommitStatus.COMMITTED
        or envelope.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or envelope.text
    ):
        return False
    projection_kind = content["projection_kind"]
    if any(
        not record.source_kind.startswith(f"semantic_projection_{projection_kind}_")
        for record in projection_records
    ):
        return False
    by_kind: dict[str, list[CanonicalMemoryRecord]] = {}
    for record in projection_records:
        authority_kind = record.content.get("projection_authority_kind")
        if not isinstance(authority_kind, str):
            return False
        by_kind.setdefault(authority_kind, []).append(record)
    if any(len(by_kind.get(kind, ())) != 1 for kind in ("certificate", "generation", "history_entry", "active_pointer")):
        return False
    try:
        certificate = decode_typed_value(
            bytes.fromhex(str(by_kind["certificate"][0].content["canonical_hex"]))
        )
        generation = decode_typed_value(
            bytes.fromhex(str(by_kind["generation"][0].content["canonical_hex"]))
        )
        pointer = decode_typed_value(
            bytes.fromhex(str(by_kind["active_pointer"][0].content["canonical_hex"]))
        )
    except (KeyError, TypeError, ValueError):
        return False
    if not all(isinstance(value, dict) for value in (certificate, generation, pointer)):
        return False
    assert isinstance(certificate, dict)
    assert isinstance(generation, dict)
    assert isinstance(pointer, dict)
    policy_field = (
        "temporal_policy_fingerprint"
        if projection_kind == "temporal"
        else "trust_policy_fingerprint"
    )
    certificate_policy = certificate.get(
        policy_field,
        certificate.get("pending_policy_fingerprint"),
    )
    return bool(
        certificate.get("certificate_digest") == content["certificate_digest"]
        and generation.get("generation_digest") == content["generation_digest"]
        and pointer.get("pointer_digest") == content["pointer_digest"]
        and pointer.get("generation_digest") == content["generation_digest"]
        and pointer.get("publication_certificate_digest")
        == content["certificate_digest"]
        and pointer.get("publication_kind") == content["pointer_publication_kind"]
        and pointer.get("writer_epoch") == content["writer_epoch"]
        and pointer.get("policy_fingerprint") == content["active_policy_fingerprint"]
        and generation.get(policy_field) == content["active_policy_fingerprint"]
        and certificate_policy == content["active_policy_fingerprint"]
    )


def _is_atomic_projection_migration_progress_write(
    records: tuple[CanonicalMemoryRecord, ...],
    projection_records: list[CanonicalMemoryRecord],
) -> bool:
    envelopes = tuple(
        record
        for record in records
        if record.source_kind == "semantic_ingestion_projection_publication"
        and record.content.get("semantic_ingestion_kind")
        == "projection_migration_progress"
    )
    if len(envelopes) != 1 or len(records) != len(projection_records) + 1:
        return False
    envelope = envelopes[0]
    content = envelope.content
    expected_fields = {
        "semantic_ingestion_kind",
        "publication_kind",
        "projection_kind",
        "repository_id",
        "operation_id",
        "migration_plan_digest",
        "catch_up_entry_digests",
        "result_digests",
        "writer_epoch",
        "progress_digest",
        "envelope_digest",
    }
    if (
        set(content) != expected_fields
        or content.get("publication_kind")
        not in {
            "temporal_policy_migration_progress",
            "trust_policy_migration_progress",
        }
        or content.get("projection_kind") not in {"temporal", "trust"}
        or not isinstance(content.get("writer_epoch"), int)
        or content["writer_epoch"] < 1
        or not isinstance(content.get("catch_up_entry_digests"), (list, tuple))
        or not isinstance(content.get("result_digests"), (list, tuple))
    ):
        return False
    digest_fields = ("migration_plan_digest", "progress_digest", "envelope_digest")
    digest_sequences = ("catch_up_entry_digests", "result_digests")
    if any(not _is_lower_hex_digest(content.get(field)) for field in digest_fields):
        return False
    if any(
        tuple(content[field]) != tuple(sorted(set(content[field])))
        or any(not _is_lower_hex_digest(value) for value in content[field])
        for field in digest_sequences
    ):
        return False
    envelope_body = {
        key: value for key, value in content.items() if key != "envelope_digest"
    }
    progress_body = {
        "migration_kind": content["projection_kind"],
        "migration_plan_digest": content["migration_plan_digest"],
        "catch_up_entry_digests": tuple(content["catch_up_entry_digests"]),
        "result_digests": tuple(content["result_digests"]),
        "writer_epoch": content["writer_epoch"],
    }
    if (
        content["envelope_digest"]
        != sha256(encode_typed_value(envelope_body)).hexdigest()
        or content["progress_digest"]
        != sha256(
            b"memorii.policy-migration-plan.v1\0"
            + encode_typed_value(progress_body)
        ).hexdigest()
        or envelope.memory_id
        != "semantic_ingestion:projection-publication:"
        + sha256(str(content["operation_id"]).encode()).hexdigest()
        or envelope.domain != MemoryDomain.EXECUTION
        or envelope.status != CommitStatus.COMMITTED
        or envelope.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or envelope.text
    ):
        return False
    projection_kind = content["projection_kind"]
    if any(
        record.source_kind
        != f"semantic_projection_{projection_kind}_{record.content.get('projection_authority_kind')}"
        for record in projection_records
    ):
        return False
    by_kind: dict[str, list[dict[str, object]]] = {}
    for record in projection_records:
        authority_kind = record.content.get("projection_authority_kind")
        if authority_kind not in {
            "migration_plan",
            "migration_catch_up",
            "migration_command",
            "migration_result",
            "decay_command",
        }:
            return False
        try:
            raw = bytes.fromhex(str(record.content["canonical_hex"]))
            value = decode_typed_value(raw)
        except (KeyError, TypeError, ValueError):
            return False
        if not isinstance(value, dict):
            return False
        if authority_kind == "decay_command":
            command_digest = value.get("command_digest")
            if (
                set(record.content)
                != {"projection_authority_kind", "canonical_hex", "authority_digest"}
                or not _is_lower_hex_digest(command_digest)
                or record.content.get("authority_digest") != sha256(raw).hexdigest()
                or not record.memory_id.endswith(f":{command_digest}")
            ):
                return False
            by_kind.setdefault(str(authority_kind), []).append(value)
            continue
        digest_field = {
            "migration_plan": "plan_digest",
            "migration_catch_up": "entry_digest",
            "migration_command": "command_digest",
            "migration_result": "result_digest",
        }[str(authority_kind)]
        authority_digest = value.get(digest_field)
        if (
            not _is_lower_hex_digest(authority_digest)
            or record.content.get("authority_digest") != authority_digest
            or not record.memory_id.endswith(f":{authority_digest}")
        ):
            return False
        by_kind.setdefault(str(authority_kind), []).append(value)
    plans = by_kind.get("migration_plan", [])
    if len(plans) != 1:
        return False
    plan = plans[0]
    catch_up = by_kind.get("migration_catch_up", [])
    results = by_kind.get("migration_result", [])
    commands = by_kind.get("decay_command", [])
    migration_commands = by_kind.get("migration_command", [])
    expected_command_values: list[str] = []
    for item in results:
        raw_digests = item.get("decay_command_digests", ())
        if not isinstance(raw_digests, (list, tuple)):
            return False
        expected_command_values.extend(str(digest) for digest in raw_digests)
    expected_commands = tuple(sorted(expected_command_values))
    raw_plan_slots = plan.get("slot_plans", ())
    if not isinstance(raw_plan_slots, (list, tuple)) or any(
        not isinstance(item, dict) for item in raw_plan_slots
    ):
        return False
    expected_migration_work_items = (
        {
            *(str(item.get("slot_plan_digest")) for item in raw_plan_slots),
            *(str(item.get("entry_digest")) for item in catch_up),
        }
        if projection_kind == "temporal"
        else set()
    )
    return bool(
        plan.get("migration_kind") == projection_kind
        and plan.get("plan_digest") == content["migration_plan_digest"]
        and plan.get("writer_epoch") == content["writer_epoch"]
        and all(
            item.get("migration_plan_digest") == content["migration_plan_digest"]
            for item in (*catch_up, *results)
        )
        and tuple(sorted(str(item.get("entry_digest")) for item in catch_up))
        == tuple(content["catch_up_entry_digests"])
        and tuple(sorted(str(item.get("result_digest")) for item in results))
        == tuple(content["result_digests"])
        and tuple(sorted(str(item.get("command_digest")) for item in commands))
        == expected_commands
        and {
            str(item.get("migration_work_item_digest"))
            for item in migration_commands
        }
        == expected_migration_work_items
        and len(migration_commands) == len(expected_migration_work_items)
        and all(
            item.get("migration_plan_digest") == content["migration_plan_digest"]
            and item.get("migration_kind") == "temporal"
            for item in migration_commands
        )
        and all(
            item.get("migration_kind") != "temporal"
            or item.get("status") != "committed"
            or item.get("command_digest")
            in {
                command.get("command_digest") for command in migration_commands
            }
            for item in results
        )
    )


def _is_lower_hex_digest(value: object) -> bool:
    return bool(
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _is_atomic_clarification_projection_write(
    records: tuple[CanonicalMemoryRecord, ...],
    projection_records: list[CanonicalMemoryRecord],
) -> bool:
    if (
        not projection_records
        and len(records) == 1
        and records[0].source_kind == "semantic_ingestion_conflict_clarification_context"
        and records[0].memory_id.startswith("semantic_ingestion:clarification:context:")
    ):
        return True
    required = {
        "semantic_ingestion_conflict_clarification_transaction",
        "semantic_ingestion_conflict_clarification_receipt",
        "semantic_ingestion_conflict_clarification_recovery_authority",
        "semantic_ingestion_event_batch",
        "semantic_ingestion_replay_state",
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
    }
    optional = {
        "semantic_ingestion_reference_integrity",
        "semantic_ingestion_graph_identity_reservation",
    }
    non_projection = tuple(record for record in records if record not in projection_records)
    kinds = {record.source_kind for record in non_projection}
    singleton_records = tuple(
        record
        for record in non_projection
        if record.source_kind != "semantic_ingestion_graph_identity_reservation"
    )
    reservation_ids = tuple(
        record.memory_id
        for record in non_projection
        if record.source_kind == "semantic_ingestion_graph_identity_reservation"
    )
    return (
        required.issubset(kinds)
        and kinds.issubset(required | optional)
        and len(singleton_records)
        == len({record.source_kind for record in singleton_records})
        and reservation_ids == tuple(sorted(set(reservation_ids)))
    )


def _is_atomic_clarification_terminal_pair(
    records: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Recognize the exact no-projection clarification transaction closure."""

    from memorii.core.memory_evolution.conflict_attention import (
        ConflictClarificationProcessingReceipt,
    )

    if len(records) != 2:
        return False
    by_kind = {record.source_kind: record for record in records}
    if set(by_kind) != {
        "semantic_ingestion_conflict_clarification_transaction",
        "semantic_ingestion_conflict_clarification_receipt",
    }:
        return False
    transaction_record = by_kind["semantic_ingestion_conflict_clarification_transaction"]
    receipt_record = by_kind["semantic_ingestion_conflict_clarification_receipt"]
    if (
        set(transaction_record.content)
        != {
            "semantic_ingestion_kind",
            "semantic_transaction_id",
            "semantic_transaction_digest",
            "transaction",
        }
        or set(receipt_record.content)
        != {"semantic_ingestion_kind", "receipt"}
        or
        transaction_record.content.get("semantic_ingestion_kind")
        != "conflict_clarification_transaction"
        or receipt_record.content.get("semantic_ingestion_kind")
        != "conflict_clarification_processing_receipt"
    ):
        return False
    body = transaction_record.content.get("transaction")
    try:
        receipt = ConflictClarificationProcessingReceipt.model_validate_json(
            json.dumps(
                receipt_record.content["receipt"],
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
    except (KeyError, TypeError, ValueError):
        return False
    if not isinstance(body, dict):
        return False
    if set(body) != {
        "processing_operation_id",
        "conflict_id",
        "conflict_revision",
        "resulting_conflict_revision",
        "proposal_digest",
        "source_user_event_id",
        "source_user_event_digest",
        "policy_fingerprint",
        "committed_outcome",
        "semantic_result_digest",
        "semantic_terminal_hex",
        "graph_delta_hex",
        "graph_delta_digest",
        "semantic_event_batch_id",
        "semantic_event_batch_digest",
        "graph_revision_before",
        "graph_revision_after",
        "semantic_recovery_authority_generation",
        "semantic_recovery_authority_id",
        "clarification_cas_input_digest",
    }:
        return False
    processing_operation_id = body.get("processing_operation_id")
    committed_outcome = body.get("committed_outcome")
    transaction_id = transaction_record.content.get("semantic_transaction_id")
    transaction_digest = transaction_record.content.get("semantic_transaction_digest")
    if (
        not isinstance(processing_operation_id, str)
        or not processing_operation_id
        or committed_outcome not in {"rejected", "insufficient"}
        or transaction_id != f"clarification-{processing_operation_id}"
        or transaction_digest != sha256(encode_typed_value(body)).hexdigest()
        or transaction_record.memory_id
        != f"semantic_ingestion:clarification:transaction:{processing_operation_id}"
        or receipt_record.memory_id
        != f"semantic_ingestion:clarification:receipt:{processing_operation_id}"
    ):
        return False
    return (
        receipt.processing_operation_id == processing_operation_id
        and receipt.semantic_transaction_id == transaction_id
        and receipt.semantic_transaction_digest == transaction_digest
        and receipt.conflict_id == body.get("conflict_id")
        and receipt.conflict_revision == body.get("resulting_conflict_revision")
        and receipt.proposal_digest == body.get("proposal_digest")
        and receipt.policy_fingerprint == body.get("policy_fingerprint")
        and receipt.semantic_result_digest == body.get("semantic_result_digest")
        and receipt.committed_outcome == committed_outcome
        and isinstance(body.get("source_user_event_id"), str)
        and bool(body["source_user_event_id"])
        and _is_lower_hex_digest(body.get("source_user_event_digest"))
        and (
            body.get("clarification_cas_input_digest") is None
            or _is_lower_hex_digest(body.get("clarification_cas_input_digest"))
        )
    )


def _validate_replay_authority_closure(
    records: list[CanonicalMemoryRecord],
) -> None:
    required = {
        "semantic_ingestion_event_batch",
        "semantic_ingestion_replay_state",
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
    }
    optional = {
        "semantic_ingestion_reference_integrity",
        "semantic_ingestion_graph_identity_reservation",
    }
    kinds = {record.source_kind for record in records}
    singleton_records = tuple(
        record
        for record in records
        if record.source_kind != "semantic_ingestion_graph_identity_reservation"
    )
    reservation_ids = tuple(
        record.memory_id
        for record in records
        if record.source_kind == "semantic_ingestion_graph_identity_reservation"
    )
    if (
        not required.issubset(kinds)
        or not kinds.issubset(required | optional)
        or len(singleton_records) != len({record.source_kind for record in singleton_records})
        or reservation_ids != tuple(sorted(set(reservation_ids)))
    ):
        raise SemanticWriterAdmissionError("semantic replay authority closure is incomplete")


def _validate_non_event_replay_authority_closure(
    records: list[CanonicalMemoryRecord],
) -> None:
    required = {
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
    }
    if len(records) != len(required) or {record.source_kind for record in records} != required:
        raise SemanticWriterAdmissionError("semantic checkpoint authority closure is incomplete")


def _is_semantic_integrity_incident_write(
    records: list[CanonicalMemoryRecord],
) -> bool:
    kinds = tuple(sorted(record.source_kind for record in records))
    return kinds == (
        "semantic_ingestion_replay_integrity_attention",
        "semantic_ingestion_replay_integrity_control",
    ) and all(record.memory_id.startswith("semantic_ingestion:event-authority:integrity-") for record in records)


def _is_governance_revocation_write(records: list[CanonicalMemoryRecord]) -> bool:
    """The closed record shape of one owner revocation enforcement commit.

    Exactly one of each replay-authority member, at least one revocation
    directive index record, and only content-free tombstone rewrites of
    already-governed evolution records as additional members.
    """

    from collections import Counter

    counts = Counter(record.source_kind for record in records)
    if counts.get("semantic_ingestion_event_batch") != 1:
        return False
    for required in (
        "semantic_ingestion_replay_state",
        "semantic_ingestion_reference_integrity",
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
    ):
        if counts.get(required) != 1:
            return False
    if not counts.get("semantic_ingestion_revocation_directive"):
        return False
    index_records = [
        record for record in records
        if record.source_kind == "semantic_ingestion_revocation_directive"
    ]
    if not all(
        record.memory_id.startswith("semantic_ingestion:revocation:")
        for record in index_records
    ):
        return False
    tombstones = [
        record for record in records
        if record.source_kind == "memory_evolution"
    ]
    if len(tombstones) + sum(counts[kind] for kind in (
        "semantic_ingestion_event_batch",
        "semantic_ingestion_replay_state",
        "semantic_ingestion_reference_integrity",
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
        "semantic_ingestion_revocation_directive",
    )) != len(records):
        return False
    return all(
        record.content.get("memory_evolution_kind") in {"claim_state", "entity_link"}
        and (
            record.content.get("claim_state", {}).get("lifecycle_state") == "revoked"
            if record.content.get("memory_evolution_kind") == "claim_state"
            else record.content.get("entity_link", {}).get("lifecycle_state") == "revoked"
        )
        for record in tombstones
    )


def _is_reference_integrity_bootstrap_write(records: list[CanonicalMemoryRecord]) -> bool:
    return (
        len(records) == 1
        and records[0].source_kind == "semantic_ingestion_reference_integrity"
        and records[0].memory_id == "semantic_ingestion:reference-integrity:ledger"
        and records[0].content.get("semantic_ingestion_kind") == "reference_integrity_ledger"
    )


def _is_accepted_identity_operation_write(records: list[CanonicalMemoryRecord]) -> bool:
    plans = tuple(
        record
        for record in records
        if record.source_kind == "semantic_ingestion_accepted_identity_operation"
    )
    reservations = tuple(record for record in records if record not in plans)
    if (
        len(plans) != 1
        or not plans[0].memory_id.startswith("semantic_ingestion:accepted-identity:")
        or plans[0].content.get("semantic_ingestion_kind")
        != "accepted_identity_operation"
    ):
        return False
    operation_id = plans[0].content.get("operation_id")
    return all(
        record.source_kind == "semantic_ingestion_graph_identity_reservation"
        and record.memory_id.startswith("semantic_ingestion:graph-reservation:")
        and record.content.get("semantic_ingestion_kind")
        == "graph_identity_reservation"
        and record.content.get("operation_id") == operation_id
        for record in reservations
    )


def _is_semantic_clean_recovery_write(
    records: list[CanonicalMemoryRecord],
) -> bool:
    if not records or any(semantic_control_class(record) not in {"recovery", "replay_authority"} for record in records):
        return False
    kinds = tuple(sorted(record.source_kind for record in records))
    if kinds == ("semantic_ingestion_clean_recovery_request",):
        return records[0].content.get("semantic_ingestion_kind") == "clean_recovery_request"
    if kinds == (
        "semantic_ingestion_clean_generation",
        "semantic_ingestion_clean_generation_status",
    ):
        request_digests = {record.content.get("request_digest") for record in records}
        return len(request_digests) == 1 and None not in request_digests
    required = {
        "semantic_ingestion_clean_generation_status",
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_replay_state",
    }
    observed = {record.source_kind for record in records}
    allowed = required | {
        "semantic_ingestion_event_batch",
        "semantic_ingestion_retained_corrupt_event_batch_slot",
    }
    return (
        required <= observed
        and observed <= allowed
        and all(sum(record.source_kind == required_kind for record in records) == 1 for required_kind in required)
        and any(record.source_kind == "semantic_ingestion_event_batch" for record in records)
        and next(
            record for record in records if record.source_kind == "semantic_ingestion_clean_generation_status"
        ).content.get("status")
        == "activated"
    )


def _is_prepared_source_publication_write(
    records: list[CanonicalMemoryRecord],
) -> bool:
    """Allow only the isolated Step-2 authority publication before learned work."""
    if len(records) != 1:
        return False
    record = records[0]
    if record.source_kind != "semantic_ingestion_prepared_source":
        return False
    content = record.content
    source_id = content.get("source_id")
    source_digest = content.get("source_digest")
    if (
        not isinstance(source_id, str)
        or not isinstance(source_digest, str)
        or not (
            record.memory_id == "semantic_ingestion:prepared_source:" + sha256(source_id.encode("utf-8")).hexdigest()
            or record.memory_id.startswith(
                "semantic_ingestion:prepared_source:" + sha256(source_id.encode("utf-8")).hexdigest() + ":"
            )
        )
    ):
        return False
    # The atomic-store owner validates and encodes the complete closed
    # PreparedSource before it builds this sealed record.
    return isinstance(content.get("prepared_source_wire"), str) and isinstance(
        content.get("preparation_fingerprint"), str
    )


def _is_bootstrap_authority_terminal_write(records: list[CanonicalMemoryRecord]) -> bool:
    """Allow exactly one sealed bootstrap terminal, never a generic side write."""
    if len(records) != 1:
        return False
    record = records[0]
    if record.source_kind != "semantic_ingestion_bootstrap_authority_unavailable":
        return False
    terminal = record.content.get("terminal")
    if not isinstance(terminal, dict):
        return False
    source_id = terminal.get("source_id")
    source_digest = terminal.get("source_digest")
    kind = terminal.get("kind")
    if (
        not isinstance(source_id, str)
        or not isinstance(source_digest, str)
        or kind not in {"retained_pending", "prepared_published"}
        or record.memory_id
        != "semantic_ingestion:bootstrap-authority-unavailable:"
        + sha256(source_id.encode("utf-8")).hexdigest()
    ):
        return False
    required = {
        "kind", "source_id", "source_digest", "authority_pin_digest",
        "release_evidence_digest", "bootstrap_language_evidence_digest",
        "delivery_identity", "operation_fence_binding", "reason", "terminal_digest",
    }
    if kind == "prepared_published":
        required |= {"prepared_generation", "prepared_source_digest"}
    return set(terminal) == required


def _is_model_all_unresolved_terminal_write(records: list[CanonicalMemoryRecord]) -> bool:
    """Allow only the exact typed all-unresolved source terminal."""
    if len(records) != 1:
        return False
    record = records[0]
    if record.source_kind != "semantic_ingestion_model_all_unresolved_terminal":
        return False
    try:
        from memorii.core.semantic_ingestion.model_graph_authority import decode_all_unresolved_terminal

        value = decode_all_unresolved_terminal(bytes.fromhex(record.content["canonical_hex"]))
        return (
            record.memory_id == "semantic_ingestion:model-all-unresolved:" + value.operation_fence_binding.operation_fence_id
            and record.content.get("terminal_digest") == value.terminal_digest
            and record.content.get("source_id") == value.source.source_id
            and record.content.get("source_digest") == value.source.source_digest
            and set(record.content) == {"canonical_hex", "terminal_digest", "source_id", "source_digest"}
        )
    except (KeyError, TypeError, ValueError):
        return False


def _is_bootstrap_v3_recovery_claim_write(
    records: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...]
) -> bool:
    """Permit a bounded provider attempt, live renewal, or expired reclaim."""
    from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryClaimV3
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
        RECOVERY_DISPATCH_PROGRESS_FIELD,
        is_luna_recovery_dispatch_transition,
    )

    if len(records) != 1:
        return False
    record = records[0]
    if record.source_kind != "semantic_ingestion_bootstrap_v3_recovery_index":
        return False
    previous = next((item for item in current if item.memory_id == record.memory_id), None)
    if previous is None or previous.source_kind != record.source_kind:
        return False
    before, after = previous.content, record.content
    if before.get("state") != "claimed" or after.get("state") != "claimed":
        return False
    claim_names = set(BootstrapRecoveryClaimV3.model_fields)
    if not claim_names.issubset(after):
        return False
    try:
        old = BootstrapRecoveryClaimV3.model_validate_json(json.dumps({name: before[name] for name in claim_names}))
        new = BootstrapRecoveryClaimV3.model_validate_json(json.dumps({name: after[name] for name in claim_names}))
    except (KeyError, TypeError, ValueError):
        return False
    before_attempts = before.get("provider_attempt_count", 0)
    after_attempts = after.get("provider_attempt_count")
    progress_field = RECOVERY_DISPATCH_PROGRESS_FIELD
    provider_attempt = (
        type(before_attempts) is int
        and type(after_attempts) is int
        and progress_field not in before
        and 0 <= before_attempts < 2
        and after_attempts == before_attempts + 1
        and after_attempts <= 2
        and set(after) == set(before) | {"provider_attempt_count"}
        and all(
            after[name] == before[name]
            for name in set(before) - {"provider_attempt_count"}
        )
        and new == old
    )
    if provider_attempt:
        return True
    if (
        new == old
        and before_attempts == 0
        and progress_field in after
        and {key: value for key, value in before.items() if key != progress_field}
        == {key: value for key, value in after.items() if key != progress_field}
        and is_luna_recovery_dispatch_transition(before.get(progress_field), after[progress_field])
    ):
        return True
    if set(after) != set(before):
        return False
    # A live renewal retains its nonce and advances exactly once.  An expired
    # claim may mint a new nonce only against the same sealed ready snapshot;
    # this is the bounded reclaim path after the predecessor has advanced.
    changed = {
        "issued_server_time", "expires_server_time", "issued_monotonic_tick",
        "expires_monotonic_tick", "renewal_count", "claim_nonce", "claim_digest",
    }
    renewal = (
        new.claim_nonce == old.claim_nonce
        and new.renewal_count == old.renewal_count + 1
    )
    reclaim = (
        new.claim_nonce != old.claim_nonce
        and new.renewal_count == 0
        and (
            new.issued_server_time >= old.expires_server_time
            or new.issued_monotonic_tick >= old.expires_monotonic_tick
        )
    )
    return (
        all(after[name] == before[name] for name in set(after) - changed)
        and new.recovery_key_digest == old.recovery_key_digest
        and new.control_snapshot == old.control_snapshot
        and (renewal or reclaim)
        and new.expires_server_time > new.issued_server_time
        and new.expires_monotonic_tick > new.issued_monotonic_tick
        and new.renewal_count <= new.max_claim_renewals
    )


def _is_bootstrap_v3_ready_claim_write(
    records: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...]
) -> bool:
    """Recognize the V3 probe's one control-and-claim linearization.

    Unlike a renewal, the first claim advances the preplanning control to the
    snapshot carried by the claim.  It must therefore be authorized as one
    atomic closure rather than treated as a cross-operation generation write.
    """
    from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryClaimV3

    if len(records) != 2:
        return False
    control = next(
        (record for record in records if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"),
        None,
    )
    index = next(
        (record for record in records if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"),
        None,
    )
    if control is None or index is None:
        return False
    previous = next((record for record in current if record.memory_id == index.memory_id), None)
    if previous is None or previous.content.get("state") != "unclaimed":
        return False
    content = index.content
    claim_names = set(BootstrapRecoveryClaimV3.model_fields)
    if (
        content.get("state") != "claimed" or content.get("schema_version") != 3
        or not claim_names.issubset(content)
        or set(content) != set(previous.content) | claim_names
    ):
        return False
    try:
        claim = BootstrapRecoveryClaimV3.model_validate_json(
            json.dumps({name: content[name] for name in claim_names})
        )
        next_control = control.content["control"]
        snapshot = claim.control_snapshot.control_record
        return (
            control.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
            and snapshot.recovery_key_digest == previous.content["recovery_key_digest"]
            and snapshot.handoff_marker_digest == previous.content["handoff_marker_digest"]
            and snapshot.predecessor_operation_generation
            == previous.content["predecessor_operation_generation"]
            and snapshot.predecessor_artifact_generation
            == previous.content["predecessor_artifact_generation"]
            and snapshot.predecessor_control_digest == previous.content["predecessor_control_digest"]
            and next_control["generation"] == snapshot.operation_generation
            and next_control["operation_fence"]["binding_digest"] == snapshot.operation_fence_digest
            and next_control["writer_binding"] == snapshot.writer_commit_binding.model_dump(mode="json")
        )
    except (KeyError, TypeError, ValueError):
        return False


def _is_bootstrap_v3_publish_consume_write(
    records: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...]
) -> bool:
    """Admit only the claimed V3 snapshot's single generation-three consume CAS."""
    from memorii.core.semantic_ingestion.contracts import (
        BootstrapProposalRunPayloadV3,
        BootstrapRecoveryClaimV3,
        BootstrapRecoveryControlSnapshotV3,
        decode_semantic_contract,
    )
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
        RECOVERY_DISPATCH_PROGRESS_FIELD,
        validate_luna_recovery_publication,
    )

    controls = [
        record for record in records
        if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
    ]
    indexes = [
        record for record in records
        if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
    ]
    manifests = [
        record for record in records
        if record.content.get("semantic_ingestion_kind") == "generation_manifest"
    ]
    members = [
        record for record in records
        if record.content.get("semantic_ingestion_kind") == "generation_member"
    ]
    nominal_publications = [
        record for record in records
        if record.source_kind == "semantic_ingestion_nominal_normalization_publication"
    ]
    event_publications = [
        record for record in records if record.source_kind in {
            "semantic_ingestion_event_state_publication", "semantic_ingestion_event_state_publication_v2",
        }
    ]
    mention_publications = [
        record for record in records if record.source_kind == "semantic_ingestion_mention_publication"
    ]
    syntax_publications = [
        record for record in records if record.source_kind == "semantic_ingestion_syntax_publication"
    ]
    date_publications = [
        record for record in records if record.source_kind in {
            "semantic_ingestion_literal_date_publication", "semantic_ingestion_literal_date_publication_v2",
        }
    ]
    clause_publications = [
        record for record in records if record.source_kind == "semantic_ingestion_source_clause_publication_v1"
    ]
    event_fact_publications = [
        record for record in records if record.source_kind == "semantic_ingestion_source_event_fact_publication_v1"
    ]
    nominal_date_publications = [
        record for record in records if record.source_kind == "semantic_ingestion_nominal_date_publication_v1"
    ]
    if len(controls) != 1 or len(indexes) != 1 or len(manifests) != 1 or not members:
        return False
    control, found = controls[0], indexes[0]
    before = next((record for record in current if record.memory_id == found.memory_id), None)
    if before is None or before.content.get("state") != "claimed":
        return False
    try:
        claim_values = {
            name: before.content[name]
            for name in BootstrapRecoveryClaimV3.model_fields
        }
        claim = BootstrapRecoveryClaimV3.model_validate_json(json.dumps(claim_values))
        snapshot = BootstrapRecoveryControlSnapshotV3.model_validate_json(
            json.dumps(before.content["control_snapshot"])
        )
        next_control = control.content["control"]
        manifest = manifests[0].content
        expected_found = {
            "schema_version", "kind", "state", "recovery_key_digest",
            "consumed_claim_digest", "recovery_control_snapshot_digest",
            "predecessor_operation_generation", "predecessor_artifact_generation",
            "publication_operation_generation", "publication_artifact_generation",
            "namespace_id", "atomic_request_digest", "result_digest",
            "provenance_manifest_digest",
        }
        nominal_marker = "nominal_publication_digest_v1"
        if nominal_marker in found.content:
            if len(nominal_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.nominal_overlay_atomic import decode_nominal_publication_record

            publication = decode_nominal_publication_record(nominal_publications[0])
            if (
                publication.publication_digest != found.content[nominal_marker]
                or publication.recovery_key_digest != claim.recovery_key_digest
                or publication.operation_fence_binding.binding_digest != claim.operation_fence_digest
                or publication.atomic_request_digest != found.content["atomic_request_digest"]
                or publication.atomic_request_digest != manifest.get("request_digest")
                or publication.publication_generation != next_control["generation"]
                or publication.request.members != tuple(
                    AtomicGenerationMember.model_validate_json(json.dumps(item))
                    for item in manifest["members"]
                )
            ):
                return False
            expected_found.add(nominal_marker)
        elif nominal_publications:
            return False
        event_markers = ("event_state_publication_digest_v1", "event_state_publication_digest_v2")
        if sum(marker in found.content for marker in event_markers) > 1:
            return False
        event_marker = event_markers[1] if event_markers[1] in found.content else event_markers[0]
        if event_marker in found.content:
            if len(event_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_event_state_publication import (
                decode_event_state_publication_record,
            )
            from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
                SourceEventStatePublicationV2,
                decode_event_state_publication_record_v2,
            )

            publication = (decode_event_state_publication_record_v2(event_publications[0])
                           if event_marker == event_markers[1] else decode_event_state_publication_record(event_publications[0]))
            if (publication.publication_digest != found.content[event_marker]
                    or publication.recovery_key_digest != claim.recovery_key_digest
                    or publication.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or publication.atomic_request_digest != found.content["atomic_request_digest"]
                    or publication.atomic_request_digest != manifest.get("request_digest")
                    or publication.publication_generation != next_control["generation"]
                    or (isinstance(publication, SourceEventStatePublicationV2)
                        and publication.overlay.journal.model_dump(mode="json") != before.content.get(RECOVERY_DISPATCH_PROGRESS_FIELD))
                    or publication.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(event_marker)
        elif event_publications:
            return False
        mention_marker = "mention_publication_digest_v1"
        if mention_marker in found.content:
            if len(mention_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_mention_publication import decode_mention_publication_record

            publication = decode_mention_publication_record(mention_publications[0])
            if (publication.publication_digest != found.content[mention_marker]
                    or publication.recovery_key_digest != claim.recovery_key_digest
                    or publication.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or publication.atomic_request_digest != found.content["atomic_request_digest"]
                    or publication.atomic_request_digest != manifest.get("request_digest")
                    or publication.publication_generation != next_control["generation"]
                    or publication.overlay.journal.model_dump(mode="json") != before.content.get(RECOVERY_DISPATCH_PROGRESS_FIELD)
                    or publication.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(mention_marker)
        elif mention_publications:
            return False
        syntax_marker = "syntax_publication_digest_v1"
        if syntax_marker in found.content:
            if len(syntax_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_syntax_publication import decode_syntax_publication_record

            publication = decode_syntax_publication_record(syntax_publications[0])
            if (publication.publication_digest != found.content[syntax_marker]
                    or publication.recovery_key_digest != claim.recovery_key_digest
                    or publication.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or publication.atomic_request_digest != found.content["atomic_request_digest"]
                    or publication.atomic_request_digest != manifest.get("request_digest")
                    or publication.publication_generation != next_control["generation"]
                    or publication.overlay.journal.model_dump(mode="json") != before.content.get(RECOVERY_DISPATCH_PROGRESS_FIELD)
                    or publication.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(syntax_marker)
        elif syntax_publications:
            return False
        date_markers = ("literal_date_publication_digest_v1", "literal_date_publication_digest_v2")
        if sum(marker in found.content for marker in date_markers) > 1:
            return False
        date_marker = date_markers[1] if date_markers[1] in found.content else date_markers[0]
        if date_marker in found.content:
            if len(date_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_literal_date_overlay import (
                decode_source_literal_date_publication_record,
            )
            from memorii.core.semantic_ingestion.source_literal_date_overlay_v2 import (
                decode_source_literal_date_publication_record_v2,
            )

            publication = (decode_source_literal_date_publication_record_v2(date_publications[0])
                           if date_marker == date_markers[1] else decode_source_literal_date_publication_record(date_publications[0]))
            if (publication.publication_digest != found.content[date_marker]
                    or publication.recovery_key_digest != claim.recovery_key_digest
                    or publication.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or publication.atomic_request_digest != found.content["atomic_request_digest"]
                    or publication.atomic_request_digest != manifest.get("request_digest")
                    or publication.publication_generation != next_control["generation"]
                    or publication.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(date_marker)
        elif date_publications:
            return False
        clause_marker = "source_clause_publication_digest_v1"
        if clause_marker in found.content:
            if len(clause_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_clause_overlay import decode_source_clause_publication_record_v1

            clause = decode_source_clause_publication_record_v1(clause_publications[0])
            if (clause.publication_digest != found.content[clause_marker]
                    or clause.recovery_key_digest != claim.recovery_key_digest
                    or clause.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or clause.atomic_request_digest != found.content["atomic_request_digest"]
                    or clause.atomic_request_digest != manifest.get("request_digest")
                    or clause.publication_generation != next_control["generation"]
                    or clause.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(clause_marker)
        elif clause_publications:
            return False
        event_fact_marker = "source_event_fact_publication_digest_v1"
        if event_fact_marker in found.content:
            if len(event_fact_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_event_fact_publication import (
                decode_source_event_fact_publication_record_v1,
            )

            event_fact = decode_source_event_fact_publication_record_v1(event_fact_publications[0])
            if (event_fact.publication_digest != found.content[event_fact_marker]
                    or event_fact.recovery_key_digest != claim.recovery_key_digest
                    or event_fact.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or event_fact.atomic_request_digest != found.content["atomic_request_digest"]
                    or event_fact.atomic_request_digest != manifest.get("request_digest")
                    or event_fact.publication_generation != next_control["generation"]
                    or event_fact.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(event_fact_marker)
        elif event_fact_publications:
            return False
        nominal_date_marker = "source_nominal_date_publication_digest_v1"
        if nominal_date_marker in found.content:
            if len(nominal_date_publications) != 1:
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember
            from memorii.core.semantic_ingestion.source_nominal_date_publication import (
                decode_source_nominal_date_publication_record_v1,
            )

            nominal_date = decode_source_nominal_date_publication_record_v1(nominal_date_publications[0])
            if (nominal_date.publication_digest != found.content[nominal_date_marker]
                    or nominal_date.recovery_key_digest != claim.recovery_key_digest
                    or nominal_date.operation_fence_binding.binding_digest != claim.operation_fence_digest
                    or nominal_date.atomic_request_digest != found.content["atomic_request_digest"]
                    or nominal_date.atomic_request_digest != manifest.get("request_digest")
                    or nominal_date.publication_generation != next_control["generation"]
                    or nominal_date.request.members != tuple(
                        AtomicGenerationMember.model_validate_json(json.dumps(item)) for item in manifest["members"]
                    )):
                return False
            expected_found.add(nominal_date_marker)
        elif nominal_date_publications:
            return False
        if RECOVERY_DISPATCH_PROGRESS_FIELD in before.content:
            expected_found.add(RECOVERY_DISPATCH_PROGRESS_FIELD)
            stored = before.content[RECOVERY_DISPATCH_PROGRESS_FIELD]
            if stored != found.content.get(RECOVERY_DISPATCH_PROGRESS_FIELD):
                return False
            from memorii.core.memory_evolution.atomic_store import AtomicGenerationMember

            proposal_members = [
                record.content["member"] for record in members
                if record.content["member"].get("kind") == "bootstrap_proposal_run_payload"
            ]
            if len(proposal_members) != 1:
                return False
            proposal_member = AtomicGenerationMember.model_validate_json(json.dumps(proposal_members[0]))
            payload = decode_semantic_contract(
                proposal_member.canonical_payload, BootstrapProposalRunPayloadV3,
                max_nodes=200_000, max_depth=128,
            )
            if validate_luna_recovery_publication(stored, payload) is None:
                return False
        if (
            set(found.content) != expected_found
            or found.content["schema_version"] != 3
            or found.content["kind"] != "found" or found.content["state"] != "found"
            or found.content["recovery_key_digest"] != claim.recovery_key_digest
            or found.content["consumed_claim_digest"] != claim.claim_digest
            or found.content["recovery_control_snapshot_digest"] != snapshot.snapshot_digest
            or found.content["predecessor_operation_generation"]
            != snapshot.control_record.predecessor_operation_generation
            or found.content["predecessor_artifact_generation"]
            != snapshot.control_record.predecessor_artifact_generation
            or next_control["generation"] != snapshot.control_record.operation_generation + 1
            or found.content["publication_operation_generation"] != next_control["generation"]
            or found.content["publication_artifact_generation"] != next_control["generation"]
            or next_control["operation_fence"]["binding_digest"] != claim.operation_fence_digest
            or manifest.get("generation") != next_control["generation"]
        ):
            return False
        manifest_members = manifest.get("members")
        member_ids = {record.content.get("member", {}).get("member_id") for record in members}
        return (
            isinstance(manifest_members, (list, tuple))
            and {item.get("member_id") for item in manifest_members if isinstance(item, dict)} == member_ids
            and len(member_ids) == len(members)
        )
    except (KeyError, TypeError, ValueError):
        return False
def _is_bootstrap_handoff_write(
    records: list[CanonicalMemoryRecord],
    control: CanonicalMemoryRecord,
    binding: SemanticWriterCommitBinding,
    *,
    current: tuple[CanonicalMemoryRecord, ...] | None = None,
) -> bool:
    """Recognize the one marker-plus-recovery bootstrap bridge atomically."""
    markers = [record for record in records if record.source_kind == "semantic_ingestion_bootstrap_handoff_marker"]
    recoveries = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
    ]
    preplanning = [
        record
        for record in records
        if record.source_kind.startswith("semantic_ingestion_preplanning")
    ]
    existing_control = None
    if current is not None:
        existing_control = next(
            (record for record in current if record.memory_id == control.memory_id), None
        )
    initial_publication = len(preplanning) == 4 and len(records) == 6
    admitted_control = (
        len(preplanning) == 1
        and len(records) == 3
        and existing_control is not None
        and existing_control.content == control.content
    )
    if (
        len(markers) != 1
        or len(recoveries) != 1
        or not (initial_publication or admitted_control)
    ):
        return False
    marker = markers[0]
    value = marker.content.get("marker")
    if not isinstance(value, dict) or value.get("writer_commit_binding") != binding.model_dump(mode="json"):
        return False
    recovery = recoveries[0].content
    if not isinstance(recovery, dict):
        return False
    pending = value.get("pending_operation_id")
    control_value = control.content.get("control")
    return (
        isinstance(pending, str)
        and isinstance(control_value, dict)
        and pending == control_value.get("operation_fence", {}).get("operation_fence_id")
        and marker.memory_id.startswith("semantic_ingestion:bootstrap-handoff:")
        and recoveries[0].memory_id
        == "semantic_ingestion:bootstrap-v3-recovery:" + str(value.get("recovery_key_digest"))
        and recovery.get("schema_version") == 3
        and recovery.get("state") == "unclaimed"
        and recovery.get("recovery_key_digest") == value.get("recovery_key_digest")
        and recovery.get("operation_fence_digest")
        == control_value.get("operation_fence", {}).get("binding_digest")
        and recovery.get("handoff_marker_digest") == value.get("marker_digest")
        and recovery.get("predecessor_operation_generation") == control_value.get("generation")
        and recovery.get("predecessor_artifact_generation") == control_value.get("generation")
        and recovery.get("predecessor_control_digest") == value.get("expected_predecessor_control_digest")
    )


def _validate_initial_preplanning_generation(
    records: list[CanonicalMemoryRecord],
    control: CanonicalMemoryRecord,
    fence: OperationFenceBinding,
    operation_namespace: str,
) -> None:
    introduction = encode_typed_value(
        {
            "kind": "operation_introduction",
            "operation_fence": fence.model_dump(mode="python"),
            "graph_record_ids": (),
            "event_ids": (),
            "terminal_group_ids": (),
        }
    )
    index = encode_typed_value(
        {
            "kind": "artifact_index",
            "members": (("introduction", sha256(introduction).hexdigest()),),
        }
    )
    closure = encode_typed_value(
        {
            "kind": "artifact_closure",
            "members": (
                ("introduction", sha256(introduction).hexdigest()),
                ("index", sha256(index).hexdigest()),
            ),
            "graph_record_ids": (),
            "event_ids": (),
            "terminal_group_ids": (),
        }
    )
    expected_artifacts = {
        f"semantic_ingestion:artifact:{operation_namespace}:{kind}": (
            f"preplanning_{kind}",
            value,
        )
        for kind, value in (
            ("introduction", introduction),
            ("index", index),
            ("closure", closure),
        )
    }
    expected_ids = {f"semantic_ingestion:operation:{operation_namespace}", *expected_artifacts}
    if {record.memory_id for record in records} != expected_ids:
        raise SemanticWriterAdmissionError("preplanning generation membership is incomplete")
    for record in records:
        if record.memory_id == control.memory_id:
            if record.source_kind != "semantic_ingestion_preplanning_control":
                raise SemanticWriterAdmissionError("preplanning control record kind is invalid")
            continue
        kind, value = expected_artifacts[record.memory_id]
        if record.source_kind != "semantic_ingestion_preplanning_artifact" or record.content != {
            "semantic_ingestion_kind": kind,
            "canonical_bytes_base64": base64.b64encode(value).decode("ascii"),
            "digest": sha256(value).hexdigest(),
        }:
            raise SemanticWriterAdmissionError("preplanning artifact closure is invalid")


def _validate_atomic_admission_records(
    records: list[CanonicalMemoryRecord],
    fence: OperationFenceBinding,
    binding: SemanticWriterCommitBinding,
    *,
    require_exact_members: bool = False,
    allow_checked_source_variant: bool = False,
) -> None:
    from memorii.core.memory_evolution.directory_source import (
        DIRECTORY_INVOCATION_RECORD_KIND,
        DirectoryInvocationBindingV1,
        read_ownership_source,
    )

    sources = [
        record
        for record in records
        if record.source_kind in {"semantic_ingestion_source", "semantic_ingestion_metadata_poor_snapshot"}
    ]
    indexes = [record for record in records if record.source_kind == "semantic_ingestion_admission_index"]
    profile_kinds = {
        "semantic_ingestion_profile_selection",
        "semantic_ingestion_profile_verification",
        "semantic_ingestion_profile_outcome",
    }
    profiles = [record for record in records if record.source_kind in profile_kinds]
    seals = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_source_retention_attestation"
    ]
    invocations = [record for record in records if record.source_kind == DIRECTORY_INVOCATION_RECORD_KIND]
    source_count = len(sources)
    if (
        source_count not in {1, 2}
        or len(indexes) != source_count
        or len(profiles) != 3 * source_count
        or any(sum(record.source_kind == kind for record in profiles) != source_count for kind in profile_kinds)
    ):
        raise SemanticWriterAdmissionError("atomic admission generation membership is incomplete")
    # The five retained Step-1 records, plus the optional seal member a
    # seal-minting store writes in the same admission CAS. The member's
    # registered artifact is verified by the atomic store; this authorization
    # boundary pins only its identity, shape and fence binding.
    ordinary_count = len(records) - len(invocations)
    if (
        ordinary_count not in (5 * source_count, 6 * source_count)
        or len(seals) not in {0, source_count}
        or (require_exact_members and ordinary_count != len(sources) + len(indexes) + len(profiles) + len(seals))
        or not any(source.memory_id == fence.source_id for source in sources)
    ):
        raise SemanticWriterAdmissionError("atomic admission source binding is mismatched")
    if seals:
        for seal in seals:
            if (
                seal.domain != MemoryDomain.EXECUTION
                or seal.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
                or seal.status != CommitStatus.COMMITTED
                or set(seal.content) != {"semantic_ingestion_kind", "artifact"}
                or seal.content.get("semantic_ingestion_kind") != "source_retention_attestation"
                or not isinstance(seal.content.get("artifact"), str)
            ):
                raise SemanticWriterAdmissionError("atomic admission seal member is malformed")
    source_ids = {source.memory_id for source in sources}
    source_fences: dict[str, OperationFenceBinding] = {}
    for index in indexes:
        try:
            index_fence = OperationFenceBinding.model_validate(index.content.get("operation_fence_binding"))
        except (TypeError, ValueError) as exc:
            raise SemanticWriterAdmissionError("atomic admission index fence is malformed") from exc
        if (
            index_fence.source_id not in source_ids
            or index.content.get("admitted_writer_epoch") != binding.expected_writer_epoch
            or index.content.get("writer_admission_digest") != binding.admission_digest
        ):
            raise SemanticWriterAdmissionError("atomic admission index binding is mismatched")
        source_fences[index_fence.source_id] = index_fence
    if source_fences.keys() != source_ids:
        raise SemanticWriterAdmissionError("atomic admission indexes must cover every source")
    expected_invocations = []
    ownership_sources = []
    for source in sources:
        ownership = read_ownership_source(source)
        if ownership is None:
            continue
        ownership_sources.append(ownership)
        invocation = DirectoryInvocationBindingV1.from_source(source, source_fences[source.memory_id])
        if invocation is not None:
            expected_invocations.append(invocation.record(timestamp=source.timestamp))
    if invocations != expected_invocations:
        raise SemanticWriterAdmissionError("atomic directory invocation member is mismatched")
    if not ownership_sources:
        return
    ownership = ownership_sources[0]
    report = ownership.kind == "anonymous_report"
    if (
        not allow_checked_source_variant
        or source_count != 1
        or ((report or invocations) and len(seals) != 1)
        or ordinary_count != 5 + len(seals)
    ):
        raise SemanticWriterAdmissionError("checked source admission must be isolated and sealed")
    index = indexes[0]
    index_id = f"semantic_ingestion:admission:{fence.delivery_key_digest}"
    if (
        index.memory_id != index_id
        or source_fences[fence.source_id] != fence
        or ownership.delivery_identity != fence.delivery_identity
        or ownership.required_scope_set_digest != index.content.get("required_scope_set_digest")
        or (seals and seals[0].memory_id != f"{index_id}:retention_attestation")
        or any(record.memory_id != f"{index_id}:{record.source_kind.rsplit('_', 1)[-1]}" for record in profiles)
    ):
        raise SemanticWriterAdmissionError("checked source admission evidence is mismatched")
    if report and not any(
        record.source_kind == "semantic_ingestion_profile_outcome"
        and record.content.get("kind") == "unsupported_input"
        and record.content.get("reason") == "unsupported_grammar"
        for record in profiles
    ):
        raise SemanticWriterAdmissionError("ownership report cannot promote")


def _is_retained_source_operation_link(
    records: list[CanonicalMemoryRecord], fence: OperationFenceBinding
) -> bool:
    """Allow only the atomic-store link for a second retained-source operation."""
    if len(records) != 1:
        return False
    record = records[0]
    expected_id = "semantic_ingestion:retained-source-operation:" + fence.operation_fence_id
    content = record.content
    return (
        record.memory_id == expected_id
        and record.source_kind == "semantic_ingestion_retained_source_operation"
        and record.domain == MemoryDomain.EXECUTION
        and record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
        and record.status == CommitStatus.COMMITTED
        and content.get("source_id") == fence.source_id
        and content.get("source_digest") == fence.source_digest
        and content.get("delivery_key_digest") == fence.delivery_key_digest
        and content.get("operation_fence_binding") == fence.model_dump(mode="json")
        and isinstance(content.get("source_admission_index_digest"), str)
        and isinstance(content.get("required_scope_set_digest"), str)
        and isinstance(content.get("canonical_envelope_digest"), str)
    )


def has_activated_operation_admission(
    *,
    operation_fence: OperationFenceBinding,
    binding: SemanticWriterCommitBinding,
    current: tuple[CanonicalMemoryRecord, ...],
    governed: list[CanonicalMemoryRecord],
) -> bool:
    """Resolve the sole admission that may authorize an activated operation.

    A normal operation carries an admission index under its own fence.  A
    retained-source operation instead proves its distinct fence through the
    persisted link back to the original capture admission.  The latter is a
    complete join, never a source-id lookup: it binds the original index bytes,
    delivery principal/key, required scope set, source digest, and writer epoch.
    """
    from memorii.core.memory_evolution.admission import source_admission_source_digest
    from memorii.core.memory_evolution.ingestion_contracts import RequiredOutcomeScopeSet

    visible = {record.memory_id: record for record in (*current, *governed)}
    current_fence_indexes = [
        record
        for record in visible.values()
        if (
            record.source_kind == "semantic_ingestion_admission_index"
            and record.content.get("operation_fence_binding")
            == operation_fence.model_dump(mode="json")
        )
    ]
    if current_fence_indexes:
        return (
            len(current_fence_indexes) == 1
            and current_fence_indexes[0].content.get("admitted_writer_epoch")
            == binding.expected_writer_epoch
            and current_fence_indexes[0].content.get("writer_admission_digest")
            == binding.admission_digest
        )

    link = visible.get(
        "semantic_ingestion:retained-source-operation:"
        + operation_fence.operation_fence_id
    )
    source = visible.get(operation_fence.source_id)
    index = visible.get(
        "semantic_ingestion:admission:"
        + operation_fence.delivery_identity.delivery_key_digest
    )
    if (
        link is None
        or source is None
        or index is None
        or not _is_retained_source_operation_link([link], operation_fence)
        or index.source_kind != "semantic_ingestion_admission_index"
    ):
        return False
    try:
        original_fence = OperationFenceBinding.model_validate(
            index.content["operation_fence_binding"]
        )
        scopes = RequiredOutcomeScopeSet.create(
            tenant_partition_id=index.content["tenant_partition_id"],
            scopes=tuple(index.content["required_scopes"]),
        )
    except (KeyError, TypeError, ValueError):
        return False
    return (
        source_admission_source_digest(source) == operation_fence.source_digest
        and sha256(encode_typed_value(index.content)).hexdigest()
        == link.content.get("source_admission_index_digest")
        and original_fence.source_id == operation_fence.source_id
        and original_fence.source_digest == operation_fence.source_digest
        and original_fence.delivery_identity == operation_fence.delivery_identity
        and index.content.get("principal_binding_digest")
        == operation_fence.delivery_principal_binding_digest
        and index.content.get("delivery_key_digest")
        == operation_fence.delivery_key_digest
        and index.content.get("tenant_partition_id") == scopes.tenant_partition_id
        and tuple(index.content.get("required_scopes", ())) == scopes.scopes
        and index.content.get("required_scope_set_digest")
        == scopes.required_scope_set_digest
        and link.content.get("required_scope_set_digest")
        == scopes.required_scope_set_digest
        and index.content.get("admitted_writer_epoch") == binding.expected_writer_epoch
        and index.content.get("writer_admission_digest") == binding.admission_digest
    )


# Kept as a private compatibility alias for the existing admission write paths.
_has_activated_operation_admission = has_activated_operation_admission


def _is_retained_structured_submission_write(
    records: list[CanonicalMemoryRecord], binding: SemanticWriterCommitBinding,
) -> bool:
    if len(records) != 1:
        return False
    record = records[0]
    fence = record.content.get("operation_fence_binding")
    if not isinstance(fence, dict):
        return False
    try:
        operation = OperationFenceBinding.model_validate(fence)
    except ValueError:
        return False
    return (
        record.memory_id == "semantic_ingestion:retained-structured-submission:" + operation.operation_fence_id
        and record.source_kind == "semantic_ingestion_retained_structured_submission"
        and record.domain == MemoryDomain.EXECUTION
        and record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
        and record.status == CommitStatus.COMMITTED
        and isinstance(record.content.get("canonical_envelope"), str)
        and isinstance(record.content.get("proposal_bytes"), str)
        and isinstance(record.content.get("raw_proposal_artifact"), str)
        and isinstance(record.content.get("canonical_envelope_digest"), str)
        and isinstance(record.content.get("proposal_bytes_digest"), str)
        and isinstance(record.content.get("raw_proposal_artifact_digest"), str)
    )


def _is_captured_retained_structured_submission_write(
    records: list[CanonicalMemoryRecord], binding: SemanticWriterCommitBinding,
    current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Permit the one-CAS captured-source structured publication shape."""
    controls = [
        record for record in records
        if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
    ]
    links = [record for record in records if record.source_kind == "semantic_ingestion_retained_source_operation"]
    submissions = [record for record in records if record.source_kind == "semantic_ingestion_retained_structured_submission"]
    coordinates = [record for record in records if record.source_kind == "semantic_ingestion_hermes_capture_coordination"]
    if len(controls) != 1 or len(links) != 1 or len(submissions) != 1 or len(coordinates) != 1:
        return False
    try:
        fence = OperationFenceBinding.model_validate(controls[0].content["control"]["operation_fence"])
        control_binding = SemanticWriterCommitBinding.model_validate(controls[0].content["control"]["writer_binding"])
        from memorii.core.semantic_ingestion.hermes_captured_turn import HermesCapturedTurnCoordination
        coordination = HermesCapturedTurnCoordination.model_validate(coordinates[0].content["coordination"])
    except (ImportError, KeyError, TypeError, ValueError):
        return False
    if control_binding != binding or not _is_retained_source_operation_link(links, fence):
        return False
    if not _is_retained_structured_submission_write(submissions, binding):
        return False
    if (
        coordinates[0].memory_id != coordination.memory_id
        or coordinates[0].source_kind != "semantic_ingestion_hermes_capture_coordination"
        or coordinates[0].domain != MemoryDomain.EXECUTION
        or coordinates[0].status != CommitStatus.COMMITTED
        or coordinates[0].visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or coordination.state != "structured_pending"
        or not coordination.first_structured_operation_fence_id
        or coordination.source_id != fence.source_id
        or coordination.source_digest != fence.source_digest
    ):
        return False
    prior_record = next(
        (record for record in current if record.memory_id == coordinates[0].memory_id), None
    )
    try:
        prior = HermesCapturedTurnCoordination.model_validate(
            prior_record.content["coordination"] if prior_record is not None else None
        )
    except (KeyError, TypeError, ValueError):
        return False
    if prior_record is None or prior.memory_id != coordination.memory_id:
        return False
    if prior.state == "captured":
        if (
            prior.first_structured_operation_fence_id is not None
            or coordination.first_structured_operation_fence_id != fence.operation_fence_id
        ):
            return False
    elif prior.state == "structured_pending":
        if coordination != prior:
            return False
    else:
        return False
    operation_namespace = controls[0].content["control"].get("persistence_namespace_id") or fence.operation_id
    try:
        _validate_initial_preplanning_generation(
            [record for record in records if record.source_kind.startswith("semantic_ingestion_preplanning")],
            controls[0], fence, operation_namespace,
        )
    except (SemanticWriterAdmissionError, ValueError, TypeError):
        return False
    return True


def _is_structured_grant_state_write(
    records: list[CanonicalMemoryRecord], binding: SemanticWriterCommitBinding,
) -> bool:
    """Allow only typed same-store grant activation or idempotent revocation."""
    from memorii.core.semantic_ingestion.catalog_authority import StructuredGrantState

    if not records or len(records) > 3:
        return False
    seen: set[str] = set()
    for record in records:
        if (
            record.source_kind != "semantic_ingestion_structured_grant_state"
            or record.domain != MemoryDomain.EXECUTION
            or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.status != CommitStatus.COMMITTED
        ):
            return False
        try:
            state = StructuredGrantState.model_validate(record.content["state"])
        except (KeyError, TypeError, ValueError):
            return False
        expected_id = "semantic_ingestion:structured-grant:" + sha256(
            (state.grant_kind + "\0" + state.grant.grant_id).encode("utf-8")
        ).hexdigest()
        if record.memory_id != expected_id or expected_id in seen:
            return False
        seen.add(expected_id)
    return True


def _is_activated_structured_grant_revocation_write(
    records: list[CanonicalMemoryRecord],
    current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Allow only one typed active-to-revoked grant transition after activation."""
    from memorii.core.semantic_ingestion.catalog_authority import StructuredGrantState

    if len(records) != 1:
        return False
    replacement = records[0]
    if (
        replacement.source_kind != "semantic_ingestion_structured_grant_state"
        or replacement.domain != MemoryDomain.EXECUTION
        or replacement.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or replacement.status != CommitStatus.COMMITTED
    ):
        return False
    try:
        revoked = StructuredGrantState.model_validate(replacement.content["state"])
    except (KeyError, TypeError, ValueError):
        return False
    if revoked.active:
        return False
    expected_id = "semantic_ingestion:structured-grant:" + sha256(
        (revoked.grant_kind + "\0" + revoked.grant.grant_id).encode("utf-8")
    ).hexdigest()
    if replacement.memory_id != expected_id:
        return False
    previous = next((record for record in current if record.memory_id == expected_id), None)
    if previous is None:
        # A tombstone remains the canonical answer when revocation arrives
        # before the factory has provisioned the corresponding grant.
        return True
    if (
        previous.source_kind != replacement.source_kind
        or previous.domain != replacement.domain
        or previous.visibility != replacement.visibility
        or previous.status != replacement.status
    ):
        return False
    try:
        active = StructuredGrantState.model_validate(previous.content["state"])
    except (KeyError, TypeError, ValueError):
        return False
    return active.active and active.model_copy(update={"active": False}) == revoked


def _is_activated_agent_local_catalog_visibility_grant_write(
    records: list[CanonicalMemoryRecord],
    current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Allow one selected agent catalog to add its owner-bound read grant."""
    from memorii.core.semantic_ingestion.catalog_authority import (
        AgentLocalCatalogAuthorityScope,
        CatalogOwnerVisibilityGrant,
        FactScopeGrant,
        SourceScopeGrant,
        StructuredGrantState,
    )

    if len(records) != 1:
        return False
    record = records[0]
    if (
        record.source_kind != "semantic_ingestion_structured_grant_state"
        or record.domain != MemoryDomain.EXECUTION
        or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or record.status != CommitStatus.COMMITTED
    ):
        return False
    try:
        added = StructuredGrantState.model_validate(record.content["state"])
    except (KeyError, TypeError, ValueError):
        return False
    if (
        not added.active
        or added.grant_kind != "catalog_visibility"
        or not isinstance(added.grant, CatalogOwnerVisibilityGrant)
        or not isinstance(added.grant.catalog_scope, AgentLocalCatalogAuthorityScope)
    ):
        return False
    expected_id = "semantic_ingestion:structured-grant:" + sha256(
        (added.grant_kind + "\0" + added.grant.grant_id).encode("utf-8")
    ).hexdigest()
    if record.memory_id != expected_id or any(item.memory_id == expected_id for item in current):
        return False
    owner = added.grant.authenticated
    required_kinds = {"source", "fact"}
    matched: set[str] = set()
    for prior in current:
        if prior.source_kind != "semantic_ingestion_structured_grant_state":
            continue
        try:
            state = StructuredGrantState.model_validate(prior.content["state"])
        except (KeyError, TypeError, ValueError):
            return False
        if state.grant_kind not in required_kinds or not state.active:
            continue
        if not isinstance(state.grant, (SourceScopeGrant, FactScopeGrant)):
            return False
        if state.grant.authenticated == owner:
            matched.add(state.grant_kind)
    return (
        matched == required_kinds
        and added.grant.catalog_scope.principal_id == owner.principal_id
        and added.grant.catalog_scope.agent_id == owner.agent_id
    )


def _is_atomic_admission_only_write(
    records: list[CanonicalMemoryRecord],
    binding: SemanticWriterCommitBinding,
    *,
    require_exact_members: bool = False,
    allow_checked_source_variant: bool = True,
) -> bool:
    """Permit exactly the five retained Step-1 records before bootstrap handoff."""
    index = next(
        (
            record
            for record in records
            if record.source_kind == "semantic_ingestion_admission_index"
        ),
        None,
    )
    if index is None:
        return False
    try:
        fence = OperationFenceBinding.model_validate(
            index.content["operation_fence_binding"]
        )
        _validate_atomic_admission_records(
            records, fence, binding,
            require_exact_members=require_exact_members,
            allow_checked_source_variant=allow_checked_source_variant,
        )
    except (KeyError, TypeError, ValueError, SemanticWriterAdmissionError):
        return False
    return True


def _is_hermes_captured_turn_atomic_write(
    records: list[CanonicalMemoryRecord],
    binding: SemanticWriterCommitBinding,
    *,
    require_exact_members: bool = False,
) -> bool:
    """Permit the closed source-only Hermes capture quartet."""
    prepared_records = [
        record for record in records
        if record.source_kind == "semantic_ingestion_prepared_source"
    ]
    ledgers = [
        record for record in records
        if record.source_kind == "semantic_ingestion_hermes_captured_turn"
    ]
    coordinations = [
        record for record in records
        if record.source_kind == "semantic_ingestion_hermes_capture_coordination"
    ]
    if len(prepared_records) != 1 or len(ledgers) != 1 or len(coordinations) != 1:
        return False
    base = [
        record for record in records
        if record is not prepared_records[0] and record is not ledgers[0] and record is not coordinations[0]
    ]
    if not _is_atomic_admission_only_write(
        base, binding,
        require_exact_members=require_exact_members,
        allow_checked_source_variant=False,
    ):
        return False
    prepared = prepared_records[0]
    ledger_record = ledgers[0]
    content = prepared.content
    source_id = content.get("source_id")
    source_digest = content.get("source_digest")
    fingerprint = content.get("preparation_fingerprint")
    if (
        not isinstance(source_id, str)
        or not isinstance(source_digest, str)
        or not isinstance(fingerprint, str)
        or not isinstance(content.get("prepared_source_wire"), str)
        or prepared.memory_id
        != "semantic_ingestion:prepared_source:" + sha256(source_id.encode("utf-8")).hexdigest()
    ):
        return False
    if content.get("prepared_source_codec") == "stanza_only_captured_source.v1":
        from memorii.core.memory_evolution.admission import source_admission_source_digest
        from memorii.core.semantic_ingestion.stanza_only_capture import decode_stanza_only_capture

        try:
            captured = decode_stanza_only_capture(base64.b64decode(content["prepared_source_wire"], validate=True))
            source = next(item for item in base if item.memory_id == source_id)
        except (KeyError, StopIteration, TypeError, ValueError):
            return False
        if ((captured.source_id, captured.source_digest, captured.preparation_fingerprint)
                != (source_id, source_digest, fingerprint)
                or source_admission_source_digest(source) != source_digest
                or captured.source_text_digest != sha256(source.text.encode("utf-8")).hexdigest()):
            return False
    try:
        from memorii.core.semantic_ingestion.hermes_captured_turn import (
            HermesCapturedTurnCoordination,
            HermesCapturedTurnLedger,
        )

        ledger = HermesCapturedTurnLedger.model_validate(ledger_record.content)
        coordination = HermesCapturedTurnCoordination.model_validate(coordinations[0].content["coordination"])
    except (ImportError, ValueError, TypeError):
        return False
    return (
        ledger_record.memory_id
        == "semantic_ingestion:hermes_captured_turn:"
        + sha256(ledger.capture_id.encode("utf-8")).hexdigest()
        and ledger_record.domain == MemoryDomain.TRANSCRIPT
        and ledger_record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
        and ledger_record.status == CommitStatus.COMMITTED
        and ledger_record.timestamp == ledger.captured_at
        and ledger.source_id == source_id
        and ledger.source_digest == source_digest
        and ledger.preparation_fingerprint == fingerprint
        and coordination == HermesCapturedTurnCoordination.captured(ledger)
        and coordinations[0].memory_id == coordination.memory_id
        and coordinations[0].domain == MemoryDomain.EXECUTION
        and coordinations[0].visibility == MemoryRecordVisibility.INTERNAL_CONTROL
        and coordinations[0].status == CommitStatus.COMMITTED
    )


def _is_catalog_captured_turn_pin_write(
    records: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...],
    binding: SemanticWriterCommitBinding, catalog_bundle_locator: object,
) -> bool:
    """Allow one closed pin only while its captured turn remains eligible."""
    if len(records) != 1:
        return False
    record = records[0]
    if (
        record.source_kind != "semantic_ingestion_catalog_capture_pin"
        or record.domain is not MemoryDomain.EXECUTION
        or record.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
        or record.status is not CommitStatus.COMMITTED
        or record.text != ""
    ):
        return False
    try:
        from memorii.core.semantic_ingestion.catalog_authority import (
            AgentLocalCatalogAuthorityScope,
            AuthenticatedPrincipalAgent,
            CatalogChildVersionV2,
            CatalogSelectionPointer,
            CatalogVersion,
            StructuredGrantState,
            catalog_selection_pointer_memory_id,
            catalog_version_memory_id,
        )
        from memorii.core.semantic_ingestion.catalog_capture_pin import (
            CatalogCapturedTurnPin,
            PackageIndexedCatalogBundleLocator,
        )
        from memorii.core.semantic_ingestion.hermes_captured_turn import (
            HermesCapturedTurnCoordination,
            HermesCapturedTurnLedger,
        )
        from memorii.core.semantic_ingestion.learned_relation import (
            CatalogPointer,
            OntologyCatalogVersion,
        )
        pin = CatalogCapturedTurnPin.model_validate(record.content["catalog_capture_pin"])
        if not isinstance(catalog_bundle_locator, PackageIndexedCatalogBundleLocator):
            return False
        # Paired evaluation deliberately has no selected-catalog pointer.  Its
        # inert candidate bundle is instead revalidated by the atomic owner
        # against the internal evaluation authority before this policy runs.
        # Treat it as a separate, non-selecting write shape so an activated
        # writer can persist the capture pin without admitting a production
        # catalog selection.
        if pin.paired_evaluation_authority_digest is not None:
            return _is_paired_evaluation_catalog_captured_turn_pin_write(
                record=record, pin=pin, current=current,
            )
        bundle, selected_pointer = catalog_bundle_locator.locate_selected(
            current,
            scope=pin.catalog_scope,
            authenticated=(
                AuthenticatedPrincipalAgent(
                    principal_id=pin.catalog_scope.principal_id,
                    agent_id=pin.catalog_scope.agent_id,
                )
                if isinstance(pin.catalog_scope, AgentLocalCatalogAuthorityScope)
                else None
            ),
        )
    except (ImportError, KeyError, TypeError, ValueError):
        return False
    if record.memory_id != pin.memory_id:
        return False
    if pin.capture_id.startswith("retained-source:"):
        from memorii.core.semantic_ingestion.learned_relation import CatalogPointer

        if not isinstance(
            selected_pointer, (CatalogSelectionPointer, CatalogPointer)
        ):
            return False
        return _is_retained_source_catalog_pin_write(
            pin=pin,
            current=current,
            bundle=bundle,
            selected_pointer=selected_pointer,
        )
    by_id = {item.memory_id: item for item in current}
    ledger_record = by_id.get(
        "semantic_ingestion:hermes_captured_turn:" + sha256(pin.capture_id.encode()).hexdigest()
    )
    prepared_record = by_id.get(
        "semantic_ingestion:prepared_source:" + sha256(pin.source_id.encode()).hexdigest()
    )
    coordination_record = by_id.get(HermesCapturedTurnCoordination.memory_id_for_source(pin.source_id))
    source_record = by_id.get(pin.source_id)
    if isinstance(pin.catalog_scope, AgentLocalCatalogAuthorityScope):
        from memorii.core.semantic_ingestion.learned_relation import (
            learned_catalog_pointer_memory_id,
            learned_catalog_version_memory_id,
        )
        if not isinstance(bundle.version, OntologyCatalogVersion) or not isinstance(
            selected_pointer, CatalogPointer
        ):
            return False

        pointer_record = by_id.get(learned_catalog_pointer_memory_id(pin.catalog_scope))
        version_record = by_id.get(learned_catalog_version_memory_id(bundle.version))
    else:
        if isinstance(bundle.version, OntologyCatalogVersion):
            return False
        pointer_record = by_id.get(catalog_selection_pointer_memory_id(pin.catalog_scope))
        version_record = by_id.get(catalog_version_memory_id(bundle.version))
    if any(
        item is None
        for item in (
            ledger_record,
            coordination_record,
            pointer_record,
            version_record,
        )
    ):
        return False
    assert ledger_record is not None
    assert coordination_record is not None
    assert pointer_record is not None
    assert version_record is not None
    try:
        ledger = HermesCapturedTurnLedger.model_validate(ledger_record.content)
        coordination = HermesCapturedTurnCoordination.model_validate(coordination_record.content["coordination"])
        pointer = (
            CatalogPointer.model_validate(pointer_record.content["pointer"])
            if isinstance(selected_pointer, CatalogPointer)
            else CatalogSelectionPointer.model_validate(pointer_record.content["catalog_selection_pointer"])
        )
        if isinstance(bundle.version, OntologyCatalogVersion):
            version = OntologyCatalogVersion.model_validate(version_record.content["version"])
        elif isinstance(bundle.version, CatalogVersion):
            version = CatalogVersion.model_validate(version_record.content["catalog_version"])
        else:
            version = CatalogChildVersionV2.model_validate(version_record.content["catalog_version"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    if (
        ledger.capture_id != pin.capture_id or ledger.source_id != pin.source_id
        or ledger.source_digest != pin.source_digest
        or coordination != HermesCapturedTurnCoordination.captured(ledger)
        or source_record is None or prepared_record is None
        or pointer != selected_pointer
        or version != bundle.version
        or pin.catalog_scope != bundle.catalog.catalog_scope
        or pin.catalog_digest != bundle.catalog.catalog_digest
        or pin.selected_version_id != bundle.version.version_id
        or pin.selected_version_digest != bundle.version.version_digest
        or pin.runtime_bundle_digest != bundle.runtime_bundle_digest
        or pin.selection_pointer_digest != pointer.pointer_digest
        or (
            isinstance(pin.catalog_scope, AgentLocalCatalogAuthorityScope)
            and (
                ledger.principal_id != pin.catalog_scope.principal_id
                or ledger.agent_id != pin.catalog_scope.agent_id
            )
        )
    ):
        return False
    # A pin never makes an inactive or substituted grant usable.  The atomic
    # owner has the same checks and CAS preconditions; policy repeats them
    # against the write snapshot.
    grants = [item for item in current if item.source_kind == "semantic_ingestion_structured_grant_state"]
    try:
        states = tuple(StructuredGrantState.model_validate(item.content["state"]) for item in grants)
    except (KeyError, TypeError, ValueError):
        return False
    matching = tuple(
        state for state in states
        if state.active
        and state.grant.authenticated.principal_id == ledger.principal_id
        and state.grant.authenticated.agent_id == ledger.agent_id
    )
    return {state.grant_kind for state in matching} == {
        "source", "fact", "catalog_visibility",
    }


def _is_retained_source_catalog_pin_write(
    *, pin: object, current: tuple[CanonicalMemoryRecord, ...],
    bundle: VerifiedCatalogBundle,
    selected_pointer: CatalogSelectionPointer | CatalogPointer,
) -> bool:
    """Recognize a generic retained-source pin without a Hermes ledger."""
    try:
        from memorii.core.memory_evolution.admission import (
            source_admission_source_digest,
        )
        from memorii.core.semantic_ingestion.catalog_authority import (
            AgentLocalCatalogAuthorityScope,
            CatalogOwnerVisibilityGrant,
            StructuredGrantState,
        )
        from memorii.core.semantic_ingestion.catalog_capture_pin import CatalogCapturedTurnPin
        from memorii.core.semantic_ingestion.learned_relation import (
            CatalogPointer,
            OntologyCatalogVersion,
            learned_catalog_pointer_memory_id,
            learned_catalog_version_memory_id,
        )
    except ImportError:
        return False
    if not isinstance(pin, CatalogCapturedTurnPin) or (
        not isinstance(pin.catalog_scope, AgentLocalCatalogAuthorityScope)
        or pin.paired_evaluation_authority_digest is not None
    ) or not isinstance(bundle.version, OntologyCatalogVersion) or not isinstance(
        selected_pointer, CatalogPointer
    ):
        return False
    try:
        expected = CatalogCapturedTurnPin.from_retained_source(
            source_id=pin.source_id,
            source_digest=pin.source_digest,
            bundle=bundle,
            selection_pointer_digest=selected_pointer.pointer_digest,
        )
    except (AttributeError, TypeError, ValueError):
        return False
    if pin != expected:
        return False
    by_id = {item.memory_id: item for item in current}
    source = by_id.get(pin.source_id)
    prepared = by_id.get(
        "semantic_ingestion:prepared_source:" + sha256(pin.source_id.encode()).hexdigest()
    )
    pointer_record = by_id.get(learned_catalog_pointer_memory_id(pin.catalog_scope))
    version_record = by_id.get(learned_catalog_version_memory_id(bundle.version))
    if any(item is None for item in (source, prepared, pointer_record, version_record)):
        return False
    assert source is not None and prepared is not None
    assert pointer_record is not None and version_record is not None
    try:
        pointer = CatalogPointer.model_validate(pointer_record.content["pointer"])
        version = OntologyCatalogVersion.model_validate(version_record.content["version"])
        states = tuple(
            StructuredGrantState.model_validate(item.content["state"])
            for item in current
            if item.source_kind == "semantic_ingestion_structured_grant_state"
        )
        source_digest = source_admission_source_digest(source)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    if (
        source.source_kind != "semantic_ingestion_source"
        or source_digest != pin.source_digest
        or prepared.source_kind != "semantic_ingestion_prepared_source"
        or prepared.content.get("source_id") != pin.source_id
        or prepared.content.get("source_digest") != pin.source_digest
        or pointer != selected_pointer
        or version != bundle.version
    ):
        return False
    matching = tuple(
        state
        for state in states
        if state.active
        and state.grant.authenticated.principal_id == pin.catalog_scope.principal_id
        and state.grant.authenticated.agent_id == pin.catalog_scope.agent_id
        and (
            state.grant_kind != "catalog_visibility"
            or (
                isinstance(state.grant, CatalogOwnerVisibilityGrant)
                and state.grant.catalog_scope == pin.catalog_scope
            )
        )
    )
    return {state.grant_kind for state in matching} == {
        "source", "fact", "catalog_visibility",
    }


def _is_paired_evaluation_catalog_captured_turn_pin_write(
    *, record: CanonicalMemoryRecord, pin: object,
    current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Recognize the inert evaluation pin without consulting selection state."""
    try:
        from memorii.core.semantic_ingestion.catalog_authority import (
            AgentLocalCatalogAuthorityScope,
            StructuredGrantState,
        )
        from memorii.core.semantic_ingestion.catalog_capture_pin import CatalogCapturedTurnPin
        from memorii.core.semantic_ingestion.hermes_captured_turn import (
            HermesCapturedTurnCoordination,
            HermesCapturedTurnLedger,
        )
    except ImportError:
        return False
    if not isinstance(pin, CatalogCapturedTurnPin) or (
        not isinstance(pin.catalog_scope, AgentLocalCatalogAuthorityScope)
        or pin.paired_evaluation_authority_digest is None
        or pin.selection_pointer_digest != pin.paired_evaluation_authority_digest
        or record.memory_id != pin.memory_id
    ):
        return False
    by_id = {item.memory_id: item for item in current}
    ledger_record = by_id.get(
        "semantic_ingestion:hermes_captured_turn:" + sha256(pin.capture_id.encode()).hexdigest()
    )
    prepared_record = by_id.get(
        "semantic_ingestion:prepared_source:" + sha256(pin.source_id.encode()).hexdigest()
    )
    coordination_record = by_id.get(
        HermesCapturedTurnCoordination.memory_id_for_source(pin.source_id)
    )
    source_record = by_id.get(pin.source_id)
    if any(item is None for item in (
        ledger_record, prepared_record, coordination_record, source_record,
    )):
        return False
    assert ledger_record is not None and coordination_record is not None
    try:
        ledger = HermesCapturedTurnLedger.model_validate(ledger_record.content)
        coordination = HermesCapturedTurnCoordination.model_validate(
            coordination_record.content["coordination"]
        )
        states = tuple(
            StructuredGrantState.model_validate(item.content["state"])
            for item in current
            if item.source_kind == "semantic_ingestion_structured_grant_state"
        )
    except (KeyError, TypeError, ValueError):
        return False
    if (
        ledger.capture_id != pin.capture_id
        or ledger.source_id != pin.source_id
        or ledger.source_digest != pin.source_digest
        or coordination != HermesCapturedTurnCoordination.captured(ledger)
        or ledger.principal_id != pin.catalog_scope.principal_id
        or ledger.agent_id != pin.catalog_scope.agent_id
    ):
        return False
    matching = tuple(
        state for state in states
        if state.active
        and state.grant.authenticated.principal_id == ledger.principal_id
        and state.grant.authenticated.agent_id == ledger.agent_id
    )
    return {state.grant_kind for state in matching} == {
        "source", "fact", "catalog_visibility",
    }


def _is_hermes_captured_turn_completion_write(
    records: list[CanonicalMemoryRecord], binding: SemanticWriterCommitBinding,
    current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Permit the closed one-CAS assistant admission and capture completion."""
    coordinations = [r for r in records if r.source_kind == "semantic_ingestion_hermes_capture_coordination"]
    ordinary_links = [r for r in records if r.source_kind == "semantic_ingestion_captured_turn_ordinary_operation"]
    operation_links = [r for r in records if r.source_kind == "semantic_ingestion_retained_source_operation"]
    controls = [r for r in records if r.content.get("semantic_ingestion_kind") == "preplanning_operation_control"]
    if len(coordinations) != 1 or len(ordinary_links) > 1 or len(operation_links) > 1 or len(controls) > 1:
        return False
    special_ids = {r.memory_id for r in coordinations + ordinary_links + operation_links + controls}
    artifacts = [r for r in records if r.source_kind == "semantic_ingestion_preplanning_artifact"]
    special_ids.update(r.memory_id for r in artifacts)
    assistant_records = [r for r in records if r.memory_id not in special_ids]
    try:
        from memorii.core.semantic_ingestion.hermes_captured_turn import HermesCapturedTurnCoordination
        coordination = HermesCapturedTurnCoordination.model_validate(coordinations[0].content["coordination"])
        prior_record = next(r for r in current if r.memory_id == coordinations[0].memory_id)
        prior = HermesCapturedTurnCoordination.model_validate(prior_record.content["coordination"])
    except (ImportError, KeyError, StopIteration, TypeError, ValueError):
        return False
    if (
        coordinations[0].memory_id != coordination.memory_id
        or coordinations[0].domain != MemoryDomain.EXECUTION
        or coordinations[0].visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or coordination.state not in {"completed_ordinary", "completed_structured"}
        or prior.state not in {"captured", "structured_pending"}
        or not coordination.completion_digest
        or not coordination.assistant_source_id
        or not coordination.assistant_source_digest
    ):
        return False
    if not _is_atomic_admission_only_write(assistant_records, binding, allow_checked_source_variant=False):
        return False
    source = next((r for r in assistant_records if r.memory_id == coordination.assistant_source_id), None)
    if source is None:
        return False
    if coordination.state == "completed_structured":
        return (
            prior.state == "structured_pending"
            and not ordinary_links and not operation_links and not controls and not artifacts
            and coordination.first_structured_operation_fence_id == prior.first_structured_operation_fence_id
        )
    if (
        prior.state != "captured" or len(ordinary_links) != 1 or len(operation_links) != 1
        or len(controls) != 1 or len(artifacts) != 3 or not coordination.ordinary_operation_fence_id
    ):
        return False
    try:
        fence = OperationFenceBinding.model_validate(controls[0].content["control"]["operation_fence"])
        control_binding = SemanticWriterCommitBinding.model_validate(controls[0].content["control"]["writer_binding"])
    except (KeyError, TypeError, ValueError):
        return False
    if control_binding != binding or fence.operation_fence_id != coordination.ordinary_operation_fence_id:
        return False
    if not _is_retained_source_operation_link(operation_links, fence):
        return False
    link = ordinary_links[0]
    return (
        link.memory_id == "semantic_ingestion:captured-turn-ordinary-operation:" + fence.operation_fence_id
        and link.domain == MemoryDomain.EXECUTION
        and link.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
        and link.status == CommitStatus.COMMITTED
        and link.content.get("capture_id") == coordination.capture_id
        and link.content.get("completion_digest") == coordination.completion_digest
        and link.content.get("operation_fence_binding") == fence.model_dump(mode="json")
    )


def _is_capability_monitor_demotion_write(
    records: tuple[CanonicalMemoryRecord, ...],
    current: SemanticWriterAdmission,
    successor: SemanticWriterAdmission,
    current_record: CanonicalMemoryRecord,
) -> bool:
    """Recognize the monitor's closed status, decision, and writer CAS grammar."""
    writer_records = [
        record
        for record in records
        if record.memory_id == writer_admission_memory_id()
    ]
    status_records = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_capability_status"
    ]
    decision_records = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_capability_monitor_decision"
    ]
    if (
        len(writer_records) != 1
        or len(status_records) != 1
        or len(decision_records) != 1
        or len(records) != 3
    ):
        return False
    status, decision = status_records[0], decision_records[0]
    try:
        from memorii.core.memory_evolution.capability_monitoring import (
            CapabilityEvidenceFreshness,
            CapabilityMonitoringDecision,
            CapabilityStatus,
        )

        status_body = CapabilityStatus.model_validate_json(
            json.dumps(status.content["status"])
        )
        decision_body = CapabilityMonitoringDecision.model_validate_json(
            json.dumps(decision.content["decision"])
        )
        freshness = CapabilityEvidenceFreshness.model_validate_json(
            json.dumps(decision.content["freshness"])
        )
        return (
            current_record.content.get("draining", False) is False
            and successor.admission_id == current.admission_id
            and successor.writer_epoch == current.writer_epoch + 1
            and successor.previous_admission_digest == current.admission_digest
            and successor.active_runtime_mode == "evidence_only"
            and successor.activation_digest == current.activation_digest
            and successor.active_writer_implementation_fingerprint
            == current.active_writer_implementation_fingerprint
            and successor.accepted_graph_schema_fingerprint
            == current.accepted_graph_schema_fingerprint
            and status_body.status == "evidence_only"
            and decision_body.action == "evidence_only"
            and status_body.capability_fingerprint
            == decision_body.capability_fingerprint
            and status_body.monitoring_policy_digest
            == decision_body.monitoring_policy_digest
            and status_body.evidence_freshness_digest == freshness.evidence_digest
            and status.content.get("previous_status_record_digest") is not None
            and decision.content.get("status_record_digest")
            == status.content.get("previous_status_record_digest")
        )
    except (KeyError, TypeError, ValueError):
        return False


def is_capability_monitor_status_initialization_write(
    records: Sequence[CanonicalMemoryRecord],
) -> bool:
    """Validate the complete durable monitor-baseline initialization grammar.

    This owner is shared by governed admission and durable recovery.  Keeping
    the proof here prevents recovery from recognizing a weaker, digest-only
    approximation of a baseline that admission would never have accepted.
    """
    if len(records) not in {2, 3}:
        return False
    status_records = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_capability_status"
    ]
    freshness_records = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_capability_initial_freshness"
    ]
    checkpoint_records = [
        record for record in records
        if record.source_kind == "semantic_ingestion_capability_authorization_checkpoint"
    ]
    if len(status_records) != 1 or len(freshness_records) != 1 or len(checkpoint_records) > 1:
        return False
    record = status_records[0]
    try:
        from memorii.core.memory_evolution.capability_monitoring import (
            CapabilityAuthorizationCheckpoint,
            CapabilityEvidenceFreshness,
            CapabilityStatus,
            MonitoringMetricDecision,
        )

        status = CapabilityStatus.model_validate(record.content["status"])
        valid_status = (
            record.source_kind == "semantic_ingestion_capability_status"
            and record.memory_id
            == "semantic_ingestion:capability-status:" + status.capability_fingerprint
            and record.domain == MemoryDomain.EXECUTION
            and record.status == CommitStatus.COMMITTED
            and record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
            and record.text == ""
            and record.content.get("semantic_ingestion_kind") == "capability_status"
            and set(record.content) == {"semantic_ingestion_kind", "status"}
            and status.schema_version == 2
            and status.status == "active"
            and status.status_revision == 1
        )
        if not valid_status:
            return False
        freshness_record = freshness_records[0]
        freshness = CapabilityEvidenceFreshness.model_validate_json(
            json.dumps(freshness_record.content["freshness"])
        )
        metrics = tuple(
            MonitoringMetricDecision.model_validate_json(json.dumps(value))
            for value in freshness_record.content["metric_decisions"]
        )
        checkpoint_valid = not checkpoint_records and status.authorization_checkpoint_digest is None
        if checkpoint_records:
            checkpoint_record = checkpoint_records[0]
            checkpoint = CapabilityAuthorizationCheckpoint.model_validate_json(
                json.dumps(checkpoint_record.content["checkpoint"])
            )
            checkpoint_valid = (
                checkpoint_record.memory_id
                == "semantic_ingestion:capability-authorization-checkpoint:"
                + checkpoint.capability_fingerprint
                and checkpoint_record.domain == MemoryDomain.EXECUTION
                and checkpoint_record.status == CommitStatus.COMMITTED
                and checkpoint_record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
                and checkpoint_record.text == ""
                and checkpoint_record.content.get("semantic_ingestion_kind")
                == "capability_authorization_checkpoint"
                and set(checkpoint_record.content) == {"semantic_ingestion_kind", "checkpoint"}
                and status.authorization_checkpoint_digest == record_digest(checkpoint_record)
                and checkpoint.capability_fingerprint == status.capability_fingerprint
                and checkpoint.monitoring_policy_digest == status.monitoring_policy_digest
            )
        return (
            freshness_record.memory_id
            == "semantic_ingestion:capability-initial-freshness:" + freshness.evidence_digest
            and freshness_record.domain == MemoryDomain.EXECUTION
            and freshness_record.status == CommitStatus.COMMITTED
            and freshness_record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
            and freshness_record.text == ""
            and set(freshness_record.content)
            == {
                "semantic_ingestion_kind",
                "evidence_window_digest",
                "freshness",
                "metric_decisions",
            }
            and freshness_record.content.get("semantic_ingestion_kind")
            == "capability_initial_freshness"
            and freshness.freshness == "fresh"
            and freshness.status_revision == "1"
            and all(metric.status in {"healthy", "warning"} for metric in metrics)
            and status.capability_fingerprint == freshness.capability_fingerprint
            and status.monitoring_policy_digest == freshness.monitoring_policy_digest
            and status.evidence_freshness_digest == record_digest(freshness_record)
            and checkpoint_valid
        )
    except (KeyError, TypeError, ValueError):
        return False


_is_capability_monitor_status_initialization_write = (
    is_capability_monitor_status_initialization_write
)


def _is_capability_monitor_observation_write(
    records: list[CanonicalMemoryRecord],
) -> bool:
    if len(records) != 2:
        return False
    status_records = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_capability_status"
    ]
    decision_records = [
        record
        for record in records
        if record.source_kind == "semantic_ingestion_capability_monitor_decision"
    ]
    if len(status_records) != 1 or len(decision_records) != 1:
        return False
    status, decision = status_records[0], decision_records[0]
    try:
        from memorii.core.memory_evolution.capability_monitoring import (
            CapabilityEvidenceFreshness,
            CapabilityMonitoringDecision,
            CapabilityStatus,
        )

        status_body = CapabilityStatus.model_validate_json(
            json.dumps(status.content["status"])
        )
        decision_body = CapabilityMonitoringDecision.model_validate_json(
            json.dumps(decision.content["decision"])
        )
        freshness = CapabilityEvidenceFreshness.model_validate_json(
            json.dumps(decision.content["freshness"])
        )
        return (
            status.content.get("semantic_ingestion_kind") == "capability_status"
            and decision.content.get("semantic_ingestion_kind")
            == "capability_monitor_decision"
            and status.content.get("previous_status_record_digest")
            == decision.content.get("status_record_digest")
            and status_body.capability_fingerprint
            == decision_body.capability_fingerprint
            and status_body.monitoring_policy_digest
            == decision_body.monitoring_policy_digest
            and status_body.evidence_freshness_digest == freshness.evidence_digest
            and status_body.status in {"active", "evidence_only"}
        )
    except (KeyError, TypeError, ValueError):
        return False


def _admission_digest(
    admission_id: str, mode: str, writer: str, schema: str, epoch: int, activated_at: datetime,
    previous: str | None, activation_digest: str | None = None,
) -> str:
    values: dict[str, object] = {
        "admission_id": admission_id,
        "writer_namespace": "semantic_ingestion",
        "active_runtime_mode": mode,
        "active_writer_implementation_fingerprint": writer,
        "accepted_graph_schema_fingerprint": schema,
        "writer_epoch": epoch,
        "activated_at": activated_at,
        "previous_admission_digest": previous,
    }
    if activation_digest is not None:
        values["activation_digest"] = activation_digest
    return sha256(
        encode_typed_value(values)
    ).hexdigest()


def _matches_initial_evidence_only(
    admission: SemanticWriterAdmission,
    manifest: SemanticRecordOwnershipManifest,
    *,
    expected_manifest: SemanticRecordOwnershipManifest,
    admission_id: str,
    writer_implementation_fingerprint: str,
    graph_schema_fingerprint: str,
) -> bool:
    return (
        manifest == expected_manifest
        and admission.admission_id == admission_id
        and admission.active_runtime_mode == "evidence_only"
        and admission.active_writer_implementation_fingerprint == writer_implementation_fingerprint
        and admission.accepted_graph_schema_fingerprint == graph_schema_fingerprint
        and admission.writer_epoch == 1
        and admission.previous_admission_digest is None
    )


def _matches_completed_transition(
    admission: SemanticWriterAdmission,
    *,
    expected: SemanticWriterCommitBinding,
    admission_id: str,
    runtime_mode: str,
    writer_implementation_fingerprint: str,
    graph_schema_fingerprint: str,
    migration_activation: DeliveryCoordinateMigrationActivation,
    current_record: CanonicalMemoryRecord,
) -> bool:
    return (
        admission.admission_id == admission_id
        and admission.active_runtime_mode == runtime_mode
        and admission.active_writer_implementation_fingerprint == writer_implementation_fingerprint
        and admission.accepted_graph_schema_fingerprint == graph_schema_fingerprint
        and admission.writer_epoch == expected.expected_writer_epoch + 1
        and admission.previous_admission_digest == expected.admission_digest
        and migration_activation.source_writer_epoch == expected.expected_writer_epoch
        and migration_activation.target_writer_epoch == admission.writer_epoch
        and current_record.content.get("migration_activation_digest") == migration_activation.activation_digest
    )


def _record(
    admission: SemanticWriterAdmission,
    manifest: SemanticRecordOwnershipManifest,
    timestamp: datetime,
    *,
    migration_activation_digest: str | None = None,
    policy_activation_digest: str | None = None,
    activation_predecessor_binding: SemanticWriterCommitBinding | None = None,
    draining: bool = False,
) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=writer_admission_memory_id(),
        domain=MemoryDomain.EXECUTION,
        text="",
        content={
            "semantic_ingestion_kind": "writer_admission",
            "admission": admission.model_dump(mode="json"),
            "manifest": {
                "manifest_revision": manifest.manifest_revision,
                "governed_record_kinds": sorted(manifest.governed_record_kinds),
                "semantic_store_methods": sorted(manifest.semantic_store_methods),
                "manifest_digest": manifest.manifest_digest,
            },
            "migration_activation_digest": migration_activation_digest,
            **(
                {"policy_activation_digest": policy_activation_digest}
                if policy_activation_digest is not None
                else {}
            ),
            **(
                {"activation_predecessor_binding": activation_predecessor_binding.model_dump(mode="json")}
                if activation_predecessor_binding is not None else {}
            ),
            "draining": draining,
        },
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_writer_admission",
        timestamp=timestamp,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def _observation_activation_record(
    activation: ObservationLedgerActivation, artifact: bytes, timestamp: datetime
) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id="semantic_ingestion:observation-ledger:activation:" + activation.activation_digest,
        domain=MemoryDomain.EXECUTION, text="",
        content={"semantic_ingestion_kind": "observation_ledger_activation", "artifact": artifact.decode("utf-8")},
        status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_observation_ledger_activation",
        timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def _observation_genesis_head(
    head: ObservationLedgerHead, artifact: bytes, timestamp: datetime
) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=observation_ledger_head_memory_id(head.repository_id),
        domain=MemoryDomain.EXECUTION, text="",
        content={"semantic_ingestion_kind": "observation_ledger_head", "artifact": artifact.decode("utf-8")},
        status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_observation_ledger_head",
        timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def _is_observation_activation_write(
    records: tuple[CanonicalMemoryRecord, ...],
    current: SemanticWriterAdmission,
    old_manifest: SemanticRecordOwnershipManifest,
    successor: SemanticWriterAdmission,
    successor_manifest: SemanticRecordOwnershipManifest,
    history: ProtectedTypedValueRegistryHistory | None,
    *, current_record: CanonicalMemoryRecord,
    target: VerifiedObservationActivationTargetVariant | None,
) -> bool:
    from memorii.core.memory_evolution.observation_ledger_contracts import (
        ObservationLedgerActivation,
        ObservationLedgerHead,
    )
    if (
        history is None
        or target is None
        or current_record.content.get("draining") is not True
        or not _is_ledger_activation_predecessor_manifest(old_manifest)
        or successor_manifest != observation_ledger_ownership_manifest()
    ):
        return False
    if len(records) != 3:
        return False
    try:
        activation_record = next(item for item in records if item.source_kind == "semantic_ingestion_observation_ledger_activation")
        head_record = next(item for item in records if item.source_kind == "semantic_ingestion_observation_ledger_head")
        from memorii.core.memory_evolution.observation_activation_runtime import validate_registered_artifact
        activation_raw = activation_record.content["artifact"]
        head_raw = head_record.content["artifact"]
        if type(activation_raw) is not str or type(head_raw) is not str:
            return False
        activation = validate_registered_artifact(activation_raw.encode("utf-8"), schema_id="ObservationLedgerActivation", history=history)
        head = validate_registered_artifact(head_raw.encode("utf-8"), schema_id="ObservationLedgerHead", history=history)
        admission_record = next(item for item in records if item.memory_id == writer_admission_memory_id())
        predecessor = SemanticWriterCommitBinding.model_validate(
            admission_record.content["activation_predecessor_binding"]
        )
        if not isinstance(activation, ObservationLedgerActivation) or not isinstance(head, ObservationLedgerHead):
            return False
    except (KeyError, StopIteration, ValueError):
        return False
    return (
        activation_record.memory_id == "semantic_ingestion:observation-ledger:activation:" + activation.activation_digest
        and activation_record.domain is MemoryDomain.EXECUTION
        and activation_record.text == ""
        and activation_record.status is CommitStatus.COMMITTED
        and activation_record.visibility is MemoryRecordVisibility.INTERNAL_CONTROL
        and head_record.memory_id == observation_ledger_head_memory_id(activation.repository_id)
        and head_record.domain is MemoryDomain.EXECUTION
        and head_record.text == ""
        and head_record.status is CommitStatus.COMMITTED
        and head_record.visibility is MemoryRecordVisibility.INTERNAL_CONTROL
        and set(activation_record.content) == {"semantic_ingestion_kind", "artifact"}
        and activation_record.content["semantic_ingestion_kind"] == "observation_ledger_activation"
        and set(head_record.content) == {"semantic_ingestion_kind", "artifact"}
        and head_record.content["semantic_ingestion_kind"] == "observation_ledger_head"
        and admission_record.content.get("draining") is False
        and activation.previous_writer_admission_digest == current.admission_digest
        and activation.target_writer_epoch == current.writer_epoch + 1
        and activation.writer_implementation_fingerprint == target.identity.writer_fingerprint
        and activation.observation_schema_fingerprint == target.identity.observation_schema_fingerprint
        and activation.ledger_codec_fingerprint == target.identity.ledger_codec_fingerprint
        and successor.admission_id == current.admission_id
        and successor.writer_namespace == current.writer_namespace
        and successor.active_runtime_mode == current.active_runtime_mode
        and successor.previous_admission_digest == current.admission_digest
        and predecessor == SemanticWriterCommitBinding(
            admission_id=current.admission_id,
            admission_digest=current.admission_digest,
            writer_namespace=current.writer_namespace,
            expected_writer_epoch=current.writer_epoch,
            runtime_mode=current.active_runtime_mode,
            writer_implementation_fingerprint=current.active_writer_implementation_fingerprint,
            graph_schema_fingerprint=current.accepted_graph_schema_fingerprint,
            activation_digest=current.activation_digest,
        )
        and successor.writer_epoch == current.writer_epoch + 1
        and successor.activation_digest == activation.activation_digest
        and successor.active_writer_implementation_fingerprint == activation.writer_implementation_fingerprint
        and successor.accepted_graph_schema_fingerprint == current.accepted_graph_schema_fingerprint
        and head.repository_id == activation.repository_id
        and head.activation_digest == activation.activation_digest
        and head.sequence == 0
        and head.observation_revision == "genesis"
        and head.last_delta_id is None and head.last_delta_digest is None and head.last_entry_digest is None
    )


def _migration_records(
    plan: DeliveryCoordinateMigrationPlan,
    checkpoint: DeliveryCoordinateMigrationCheckpoint,
    certificate: DeliveryCoordinateMigrationCertificate,
    activation: DeliveryCoordinateMigrationActivation,
    timestamp: datetime,
    target_projections: tuple[DeliveryCoordinateMigrationTargetProjection, ...],
) -> tuple[CanonicalMemoryRecord, ...]:
    values = (
        ("plan", plan.plan_digest, plan.model_dump(mode="json")),
        ("checkpoint", checkpoint.checkpoint_digest, checkpoint.model_dump(mode="json")),
        ("certificate", certificate.certificate_digest, certificate.model_dump(mode="json")),
        ("activation", activation.activation_digest, activation.model_dump(mode="json")),
        *(
            ("target_projection", projection.projection_digest, projection.model_dump(mode="json"))
            for projection in target_projections
        ),
    )
    return tuple(
        CanonicalMemoryRecord(
            memory_id=f"semantic_ingestion:migration:{kind}:{digest}",
            domain=MemoryDomain.EXECUTION,
            text="",
            content={"semantic_ingestion_kind": f"migration_{kind}", kind: value},
            status=CommitStatus.COMMITTED,
            source_kind=f"semantic_ingestion_migration_{kind}",
            timestamp=timestamp,
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        )
        for kind, digest, value in values
    )


def _is_bootstrap_graph_v3_authority_write(
    governed: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Admit only one exact pre-epoch authority record and its reverse index."""
    if len(governed) == 1 and governed[0].source_kind == "semantic_ingestion_bootstrap_canonical_identity_authority_v3":
        try:
            from memorii.core.semantic_ingestion.contracts import (
                BootstrapCanonicalIdentityBindingAllocationReloadV3,
                decode_semantic_contract,
                encode_semantic_contract,
            )
            record = governed[0]
            raw = bytes.fromhex(record.content["canonical_hex"])
            reload = decode_semantic_contract(raw, BootstrapCanonicalIdentityBindingAllocationReloadV3)
            return (
                encode_semantic_contract(reload) == raw
                and record.memory_id == "semantic_ingestion:bootstrap-graph-v3:canonical-identity-authority:" + reload.reload_digest
                and record.content.get("semantic_ingestion_kind") == "bootstrap_canonical_identity_authority_v3"
                and record.content.get("reload_digest") == reload.reload_digest
                and record.memory_id not in {item.memory_id for item in current}
            )
        except (KeyError, TypeError, ValueError):
            return False
    expected = {
        "semantic_ingestion_bootstrap_graph_v3_pre_epoch_authority",
        "semantic_ingestion_bootstrap_graph_v3_authority_index",
    }
    if len(governed) != 2 or {item.source_kind for item in governed} != expected:
        return False
    try:
        from memorii.core.semantic_ingestion.model_graph_authority import (
            decode_graph_authority,
            encode_graph_authority,
        )

        authority = next(
            item for item in governed
            if item.source_kind == "semantic_ingestion_bootstrap_graph_v3_pre_epoch_authority"
        )
        index = next(
            item for item in governed
            if item.source_kind == "semantic_ingestion_bootstrap_graph_v3_authority_index"
        )
        raw = bytes.fromhex(authority.content["canonical_hex"])
        reload = decode_graph_authority(raw)
        projection = reload.publication_core.authority_projection
        projection_digest = projection.authority_projection_digest
        recovery_key_digest = reload.publication_receipt.recovery_key_digest
        authority_id = "semantic_ingestion:bootstrap-graph-v3:authority:" + projection_digest
        index_id = (
            "semantic_ingestion:bootstrap-graph-v3:authority-index:"
            + recovery_key_digest + ":" + projection_digest
        )
        current_ids = {item.memory_id for item in current}
        return (
            encode_graph_authority(reload) == raw
            and authority.memory_id == authority_id
            and authority.content.get("semantic_ingestion_kind")
            == "bootstrap_graph_v3_pre_epoch_authority"
            and authority.content.get("projection_digest") == projection_digest
            and index.memory_id == index_id
            and index.content.get("semantic_ingestion_kind")
            == "bootstrap_graph_v3_pre_epoch_authority_index"
            and index.content.get("recovery_key_digest") == recovery_key_digest
            and index.content.get("projection_digest") == projection_digest
            and index.content.get("authority_record_id") == authority_id
            and authority_id not in current_ids
            and index_id not in current_ids
        )
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _is_bootstrap_graph_v3_epoch_transition_write(
    governed: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Admit only the sealed epoch/head/transition append closure."""
    expected = {
        "semantic_ingestion_bootstrap_graph_v3_epoch",
        "semantic_ingestion_bootstrap_graph_v3_epoch_head",
        "semantic_ingestion_bootstrap_graph_v3_epoch_transition",
    }
    if len(governed) != 3 or {item.source_kind for item in governed} != expected:
        return False
    try:
        epoch_record = next(item for item in governed if item.source_kind.endswith("_epoch"))
        head = next(item for item in governed if item.source_kind.endswith("_epoch_head"))
        transition = next(item for item in governed if item.source_kind.endswith("_epoch_transition"))
        epoch = epoch_record.content["epoch"]
        request = transition.content["transition"]
        # The atomic owner validates the decoded request, current control,
        # lease and writer before emitting these records. Admission checks the
        # immutable three-record join without reinterpreting wire enums.
        return (
            epoch_record.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_epoch"
            and head.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_epoch_head"
            and transition.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_epoch_transition"
            and transition.content.get("epoch") == epoch
            and head.content.get("epoch_digest") == epoch.get("epoch_digest")
            and head.content.get("request_core_digest") == epoch.get("request_core_digest")
            and request.get("transition_digest") == transition.content.get("transition_digest")
        )
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _is_bootstrap_graph_v3_checkpoint_write(
    governed: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Admit the dedicated graph checkpoint closure before generic generations.

    Its member and manifest grammar is intentionally distinct from the legacy
    generation grammar, so it must not be interpreted as an ambient operation
    generation write.
    """
    kinds = [item.content.get("semantic_ingestion_kind") for item in governed]
    retry_count = kinds.count("bootstrap_graph_v3_retry_index")
    retry_recovery_count = kinds.count(
        "bootstrap_graph_v3_retry_recovery_locator"
    )
    if (
        len(governed) < 4
        or kinds.count("bootstrap_graph_v3_manifest") != 1
        or kinds.count("bootstrap_graph_v3_idempotency") != 1
        or retry_count not in {0, 1}
        or retry_recovery_count not in {0, 1}
        or kinds.count("bootstrap_graph_v3_member")
        != len(governed) - 3 - retry_count - retry_recovery_count
        or any(
            kind not in {
                "bootstrap_graph_v3_member", "bootstrap_graph_v3_manifest",
                "bootstrap_graph_v3_idempotency", "bootstrap_graph_v3_retry_index",
                "bootstrap_graph_v3_retry_recovery_locator",
                "preplanning_operation_control",
            }
            for kind in kinds
        )
    ):
        return False
    try:
        import json

        from memorii.core.semantic_ingestion.contracts import (
            BootstrapGraphRetryRecoveryLocatorV3,
        )

        manifest = next(item for item in governed if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_manifest")
        index = next(item for item in governed if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_idempotency")
        control = next(item for item in governed if item.content.get("semantic_ingestion_kind") == "preplanning_operation_control")
        request = manifest.content["request"]
        retry = next(
            (item for item in governed if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_retry_index"),
            None,
        )
        retry_recovery_record = next(
            (
                item
                for item in governed
                if item.content.get("semantic_ingestion_kind")
                == "bootstrap_graph_v3_retry_recovery_locator"
            ),
            None,
        )
        retry_recovery = (
            None
            if retry_recovery_record is None
            else BootstrapGraphRetryRecoveryLocatorV3.model_validate_json(
                json.dumps(retry_recovery_record.content["locator"])
            )
        )
        members = [item.content["member"] for item in governed if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_member"]
        expected_members = request["members"]
        if (
            members != expected_members
            or index.content.get("request_write_digest") != request.get("write_digest")
            or index.content.get("request_digest") != request.get("request_digest")
            or index.content.get("publication_operation_generation")
            != request["predecessor_generation"]["operation_generation"] + 1
            or index.content.get("publication_artifact_generation")
            != request["predecessor_generation"]["artifact_generation"] + 1
            or control.content["control"].get("generation")
            != request["predecessor_generation"]["operation_generation"] + 1
            or (retry is not None) != (request.get("kind") == "bootstrap_graph_retry_checkpoint")
            or (retry_recovery is not None)
            != (request.get("kind") == "bootstrap_graph_retry_checkpoint")
            or (
                retry is not None
                and (
                    retry.content.get("request_digest") != request.get("request_digest")
                    or retry.content.get("write_digest") != request.get("write_digest")
                )
            )
            or (
                retry_recovery is not None
                and (
                    retry_recovery_record is None
                    or retry_recovery_record.source_kind
                    != "semantic_ingestion_bootstrap_graph_v3_retry_recovery_locator"
                    or retry_recovery_record.memory_id
                    != (
                        "semantic_ingestion:bootstrap-graph-v3:retry-recovery:"
                        + request["operation_fence_binding"]["binding_digest"]
                    )
                    or retry_recovery.request_digest != request.get("request_digest")
                    or retry_recovery.checkpoint_write_digest
                    != request.get("write_digest")
                    or retry_recovery.checkpoint_manifest_id != manifest.memory_id
                    or retry_recovery.operation_fence_binding_digest
                    != request["operation_fence_binding"]["binding_digest"]
                    or retry_recovery.normalization_replay_digest
                    != request.get("normalization_replay_digest")
                    or retry_recovery.normalization_result_digest
                    != request.get("normalization_result_digest")
                    or retry_recovery.checkpoint_request.model_dump(mode="json")
                    != request
                )
            )
        ):
            return False
        prior = next((item.content.get("control") for item in current if item.memory_id == control.memory_id), None)
        predecessor = request["predecessor_generation"]
        return (
            isinstance(prior, dict)
            and predecessor.get("operation_generation") == prior.get("generation")
            and predecessor.get("artifact_generation") == prior.get("generation")
            and request["predecessor_generation"]["operation_generation"] == prior.get("generation")
            and request["predecessor_generation"]["artifact_generation"] == prior.get("generation")
            and request.get("operation_fence_binding", {}).get("binding_digest")
            == prior.get("operation_fence", {}).get("binding_digest")
        )
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _is_bootstrap_graph_v3_group_commit_write(
    governed: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Admit only the complete native group-commit CAS closure."""
    from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, scoped_alias_winner_record
    from memorii.core.semantic_ingestion.contracts import (
        BootstrapGraphGroupCommitReloadV3,
        BootstrapGraphGroupCommitRequestV3,
        BootstrapGraphOperationCommitResultV3,
        decode_semantic_contract,
        encode_semantic_contract,
    )
    from memorii.core.semantic_ingestion.event_replay import (
        SemanticMemoryEventBatch,
        decode_semantic_replay_state,
    )

    kinds = [item.content.get("semantic_ingestion_kind") for item in governed]
    if (
        kinds.count("preplanning_operation_control") != 1
        or kinds.count("bootstrap_graph_v3_group_commit_primary") != 1
        or any(
            kind not in {
                "preplanning_operation_control",
                "bootstrap_graph_v3_group_commit_primary",
                "bootstrap_graph_v3_group_commit_fanout",
                "bootstrap_graph_v3_group_commit_effect",
                "semantic_event_batch",
                "semantic_replay_state",
                "reference_integrity_ledger",
                "transaction_group_commit_attestation",
                "structured_claim_catalog_binding",
                "scoped_external_alias_winner",
            }
            for kind in kinds
        )
    ):
        return False
    try:
        control_record = next(
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind")
            == "preplanning_operation_control"
        )
        primary = next(
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind")
            == "bootstrap_graph_v3_group_commit_primary"
        )
        request_raw = bytes.fromhex(primary.content["request_hex"])
        reload_raw = bytes.fromhex(primary.content["reload_hex"])
        request = decode_semantic_contract(
            request_raw, BootstrapGraphGroupCommitRequestV3
        )
        reload = decode_semantic_contract(
            reload_raw, BootstrapGraphGroupCommitReloadV3
        )
        if (
            encode_semantic_contract(request) != request_raw
            or encode_semantic_contract(reload) != reload_raw
            or reload.source_operation_id != request.source_operation_id
            or reload.transaction_group_id != request.transaction_group_id
            or reload.operation_ids != request.operation_ids
            or reload.request_ctv_digest != request.request_ctv_digest
        ):
            return False

        from memorii.core.semantic_ingestion.catalog_authority import (
            StructuredClaimCatalogBinding,
        )
        for item in governed:
            if item.content.get("semantic_ingestion_kind") != "structured_claim_catalog_binding":
                continue
            try:
                binding = StructuredClaimCatalogBinding.model_validate(item.content["binding"])
            except (KeyError, TypeError, ValueError):
                return False
            if (
                item.memory_id
                != "semantic_ingestion:structured-claim-catalog:" + binding.claim_assertion_id
                or item.domain is not MemoryDomain.SEMANTIC
                or item.status is not CommitStatus.COMMITTED
                or item.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
                or set(item.content) != {"semantic_ingestion_kind", "binding"}
            ):
                return False

        # The ingestion-time seal member appears exactly when the persisted
        # core binds its digest (schema 3 committed); a noncommitting or
        # pre-seal schema-1/2 group carries no member. Its registered
        # artifact is verified by the store's mint and reload joins; this
        # boundary pins identity, shape and presence.
        seal_members = [
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind")
            == "transaction_group_commit_attestation"
        ]
        attestation_digest = (
            reload.persisted_result.core.transaction_group_commit_attestation_digest
        )
        if len(seal_members) != (1 if attestation_digest is not None else 0):
            return False
        if seal_members:
            seal = seal_members[0]
            if (
                seal.memory_id != primary.memory_id + ":group_commit_attestation"
                or seal.source_kind
                != "semantic_ingestion_transaction_group_commit_attestation"
                or seal.domain != MemoryDomain.EXECUTION
                or seal.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
                or seal.status != CommitStatus.COMMITTED
                or set(seal.content) != {"semantic_ingestion_kind", "artifact"}
                or not isinstance(seal.content.get("artifact"), str)
            ):
                return False

        operation_ids = request.operation_ids
        fanouts = [
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind")
            == "bootstrap_graph_v3_group_commit_fanout"
        ]
        effects = [
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind")
            == "bootstrap_graph_v3_group_commit_effect"
        ]
        if len(fanouts) != len(operation_ids):
            return False

        primary_key = encode_typed_value(
            (
                request.source_operation_id,
                request.transaction_group_id,
                operation_ids,
                request.request_ctv_digest,
            )
        )
        expected_primary_id = (
            "semantic_ingestion:bootstrap-graph-v3:group-commit:"
            + sha256(primary_key).hexdigest()
        )
        if primary.memory_id != expected_primary_id:
            return False

        fanout_by_operation = {
            item.content.get("member_operation_id"): item for item in fanouts
        }
        if (
            tuple(fanout_by_operation) != operation_ids
        ):
            return False
        effect_by_coordinate = {
            (item.content.get("operation_id"), item.content.get("kind")): item
            for item in effects
        }
        if len(effect_by_coordinate) != len(effects):
            return False
        result_by_operation = {
            item.operation_id: item
            for item in reload.persisted_result.core.ordered_operation_results
        }
        if tuple(result_by_operation) != operation_ids:
            return False
        canonical_event_records = [
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind") == "semantic_event_batch"
        ]
        canonical_replay_records = [
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind") == "semantic_replay_state"
        ]
        canonical_reference_records = [
            item
            for item in governed
            if item.content.get("semantic_ingestion_kind")
            == "reference_integrity_ledger"
        ]
        committed = reload.persisted_result.core.disposition == "committed"
        scoped_alias_winners = [
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "scoped_external_alias_winner"
        ]
        if (
            len(canonical_event_records) != (1 if committed else 0)
            or len(canonical_replay_records) != (1 if committed else 0)
            or len(canonical_reference_records) != (1 if committed else 0)
            or (scoped_alias_winners and not committed)
        ):
            return False
        for operation_id in operation_ids:
            fanout = fanout_by_operation[operation_id]
            expected_fanout_key = encode_typed_value(
                (
                    request.source_operation_id,
                    request.transaction_group_id,
                    operation_id,
                    request.request_ctv_digest,
                )
            )
            if (
                fanout.memory_id
                != "semantic_ingestion:bootstrap-graph-v3:group-commit-fanout:"
                + sha256(expected_fanout_key).hexdigest()
                or fanout.content.get("source_operation_id")
                != request.source_operation_id
                or fanout.content.get("transaction_group_id")
                != request.transaction_group_id
                or tuple(fanout.content.get("operation_ids", ())) != operation_ids
                or fanout.content.get("request_ctv_digest")
                != request.request_ctv_digest
                or fanout.content.get("primary_id") != expected_primary_id
                or fanout.content.get("reload_digest") != reload.reload_digest
            ):
                return False
            result_effect = effect_by_coordinate.get((operation_id, "result"))
            observation_effect = effect_by_coordinate.get(
                (operation_id, "observation_delta")
            )
            if result_effect is None or observation_effect is None:
                return False
            effect = result_effect
            payload = bytes.fromhex(effect.content["payload_hex"])
            result = decode_semantic_contract(
                payload, BootstrapGraphOperationCommitResultV3
            )
            if (
                encode_semantic_contract(result) != payload
                or result != result_by_operation[operation_id]
                or effect.content.get("primary_id") != expected_primary_id
                or effect.content.get("kind") != "result"
                or effect.content.get("payload_digest")
                != sha256(payload).hexdigest()
                or effect.content.get("carrier_digest") != result.result_digest
            ):
                return False
            expected_effect_kinds = {"result", "observation_delta"}
            if result.final_status == "accepted":
                expected_effect_kinds.update({"graph_delta", "event_batch"})
            actual_effect_kinds = {
                kind
                for candidate_operation_id, kind in effect_by_coordinate
                if candidate_operation_id == operation_id
            }
            if actual_effect_kinds != expected_effect_kinds:
                return False
            expected_digests = {
                "graph_delta": result.graph_delta_digest,
                "event_batch": result.event_batch_digest,
                "observation_delta": result.observation_delta_digest,
            }
            for kind in expected_effect_kinds - {"result"}:
                carrier = effect_by_coordinate[(operation_id, kind)]
                carrier_payload = bytes.fromhex(carrier.content["payload_hex"])
                if (
                    carrier.content.get("primary_id") != expected_primary_id
                    or carrier.content.get("payload_digest")
                    != sha256(carrier_payload).hexdigest()
                    or carrier.content.get("carrier_digest")
                    != expected_digests[kind]
                ):
                    return False

        if committed:
            batch_raw = bytes.fromhex(canonical_event_records[0].content["canonical_hex"])
            state_raw = bytes.fromhex(canonical_replay_records[0].content["canonical_hex"])
            batch_envelope = decode_typed_value(batch_raw)
            if (
                not isinstance(batch_envelope, dict)
                or batch_envelope.get("schema")
                != "memorii.semantic-memory-event-batch-envelope.v1"
            ):
                return False
            batch = SemanticMemoryEventBatch.model_validate(
                batch_envelope.get("payload")
            )
            try:
                expected_winner = scoped_alias_winner_record(
                    request=request, batch=batch,
                    source=next((item for item in current if item.memory_id == batch.source_id), None),
                    admission_index=next((
                        item for item in current
                        if item.memory_id == f"semantic_ingestion:admission:{request.operation_fence_binding.delivery_key_digest}"
                    ), None),
                )
            except PreplanningStoreError:
                return False
            if scoped_alias_winners != ([] if expected_winner is None else [expected_winner]) or (
                expected_winner is not None and any(item.memory_id == expected_winner.memory_id for item in current)
            ):
                return False
            state = decode_semantic_replay_state(state_raw)
            from memorii.core.memory_evolution.reference_integrity import (
                ReferenceEdgeLedgerSnapshot,
                validate_reference_integrity_converse,
            )

            reference_snapshot = ReferenceEdgeLedgerSnapshot.model_validate(
                decode_typed_value(bytes.fromhex(
                    canonical_reference_records[0].content["canonical_hex"]
                ))
            )
            validate_reference_integrity_converse(reference_snapshot, state)
            expected_record_digests = tuple(sorted(
                record["record_digest"]
                for operation_id in operation_ids
                for record in decode_typed_value(bytes.fromhex(
                    effect_by_coordinate[(operation_id, "graph_delta")].content[
                        "payload_hex"
                    ]
                ))
            ))
            batch_record_digests = tuple(sorted(
                event.payload.record_digest for event in batch.events
            ))
            if (
                batch.transaction_group_id != request.transaction_group_id
                or batch.operation_fence_id
                != request.operation_fence_binding.operation_fence_id
                or batch.source_id != request.operation_fence_binding.source_id
                or batch.writer_epoch
                != request.writer_commit_binding.expected_writer_epoch
                or batch_record_digests != expected_record_digests
                or state.last_event_batch_digest != batch.event_batch_digest
                or state.graph_revision
                != reload.persisted_result.core.graph_revision_after
                or canonical_event_records[0].content.get("event_batch_digest")
                != batch.event_batch_digest
                or canonical_replay_records[0].content.get("state_digest")
                != state.state_digest
                or canonical_reference_records[0].content.get("ledger_digest")
                != reference_snapshot.ledger_digest
            ):
                return False

        proposed_control = control_record.content["control"]
        prior = next(
            (
                item.content.get("control")
                for item in current
                if item.memory_id == control_record.memory_id
            ),
            None,
        )
        successor = reload.successor_generation
        # The prior control body is untyped persisted JSON (dict[str, Any]);
        # bind the generation lookup once so the arithmetic below checks the
        # exact same value the boolean chain compares.
        prior_generation: Any = prior.get("generation") if isinstance(prior, dict) else None
        return (
            isinstance(prior, dict)
            and request.expected_generation.operation_generation
            == prior_generation
            and request.expected_generation.artifact_generation
            == prior_generation
            and proposed_control.get("generation") == prior_generation + 1
            and successor.operation_generation == proposed_control.get("generation")
            and successor.artifact_generation == proposed_control.get("generation")
            and proposed_control.get("last_request_digest")
            == request.request_ctv_digest
            and proposed_control.get("graph_revision")
            == reload.persisted_result.core.graph_revision_after
            and proposed_control.get("observation_revision")
            == reload.persisted_result.core.observation_revision_after
            and tuple(proposed_control.get("group_result_digests", ()))
            == (*tuple(prior.get("group_result_digests", ())), reload.persisted_result.result_digest)
        )
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _is_bootstrap_graph_v3_terminal_write(
    governed: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Admit only the complete V3 terminal publication closure."""
    kinds = [item.content.get("semantic_ingestion_kind") for item in governed]
    fixed = {
        "preplanning_operation_control",
        "bootstrap_graph_v3_terminal_manifest",
        "bootstrap_graph_v3_terminal_control",
        "bootstrap_graph_v3_terminal_identity",
    }
    if (
        len(governed) < 8
        or any(kinds.count(kind) != 1 for kind in fixed)
        or kinds.count("bootstrap_graph_v3_terminal_locator") != 3
        or kinds.count("bootstrap_graph_v3_member") != len(governed) - len(fixed) - 3
        or any(
            kind not in fixed | {
                "bootstrap_graph_v3_member", "bootstrap_graph_v3_terminal_locator",
            }
            for kind in kinds
        )
    ):
        return False
    try:
        control_record = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
        )
        manifest = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_manifest"
        ).content
        terminal = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_control"
        ).content["terminal_control"]
        identity = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_identity"
        ).content["identity"]
        locator = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_locator"
            and "handoff_digest" in item.content
        ).content
        request_index = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_locator"
            and "coordinator_request_digest" in item.content
        ).content
        recovery_index = next(
            item for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_locator"
            and "normalization_recovery_key_digest" in item.content
        ).content
        members = tuple(
            item.content["member"] for item in governed
            if item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_member"
        )
        control = control_record.content["control"]
        reload = locator.get("reload", {})
        source_observation_members = tuple(
            member for member in members
            if member.get("kind")
            == "bootstrap_graph_source_finalization_observation_delta"
        )
        pre_group_noncommit_members = tuple(
            member for member in members
            if member.get("kind") == "bootstrap_graph_pre_group_noncommit"
        )
        source_observation = reload.get("source_finalization_observation_delta")
        pre_group_noncommit = reload.get("pre_group_noncommit")
        terminal_member_schema_version = reload.get(
            "terminal_member_schema_version", 1
        )
        prior = next(
            (item.content.get("control") for item in current if item.memory_id == control_record.memory_id),
            None,
        )
        return (
            isinstance(prior, dict)
            and control.get("generation") == prior.get("generation", -1) + 1
            and control.get("state") == "terminal"
            and control.get("lease") is None
            and manifest.get("members") == members
            and terminal.get("state") == "terminal_published"
            and terminal.get("publication_operation_generation") == control.get("generation")
            and terminal.get("publication_artifact_generation") == control.get("generation")
            and identity.get("member_manifest_digest") == manifest.get("manifest_digest")
            and identity.get("terminal_control_digest") == terminal.get("terminal_control_digest")
            and identity.get("locator_digest") == terminal.get("locator_digest")
            and locator.get("locator_digest") == terminal.get("locator_digest")
            and locator.get("reload", {}).get("final_write_identity") == identity
            and locator.get("reload", {}).get("terminal_control") == terminal
            and request_index.get("locator_digest") == terminal.get("locator_digest")
            and request_index.get("reload") == locator.get("reload")
            and request_index.get("coordinator_request_digest")
            == terminal.get("request_digest")
            and recovery_index.get("locator_digest") == terminal.get("locator_digest")
            and recovery_index.get("reload") == locator.get("reload")
            and recovery_index.get("normalization_replay_digest")
            == identity.get("normalization_replay_digest")
            and terminal_member_schema_version in {1, 2, 3, 4}
            and (
                terminal_member_schema_version in {1, 4}
                or (
                    len(source_observation_members) == 1
                    and isinstance(source_observation, dict)
                    and control.get("observation_revision")
                    == source_observation.get("observation_revision_after")
                )
            )
            and (
                terminal_member_schema_version != 1
                or (
                    not source_observation_members
                    and source_observation is None
                )
            )
            and (
                terminal_member_schema_version != 3
                or (
                    isinstance(reload.get("ledger_entry_id"), str)
                    and isinstance(reload.get("ledger_entry_digest"), str)
                )
            )
            and (
                terminal_member_schema_version != 4
                or (
                    len(source_observation_members) == 0
                    and source_observation is None
                    and len(pre_group_noncommit_members) == 1
                    and isinstance(pre_group_noncommit, dict)
                    and pre_group_noncommit.get("reason")
                    == "authorization_revoked_before_commit"
                    and pre_group_noncommit.get("request_digest")
                    == terminal.get("request_digest")
                    and pre_group_noncommit.get("operation_fence_binding_digest")
                    == terminal.get("operation_fence_binding_digest")
                    and pre_group_noncommit.get("operation_lease_binding_digest")
                    == terminal.get("completed_lease_binding_digest")
                    and pre_group_noncommit.get("writer_commit_binding_digest")
                    == terminal.get("writer_commit_binding_digest")
                    and pre_group_noncommit.get("control_epoch_digest")
                    == terminal.get("control_epoch_digest")
                )
            )
        )
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _is_activated_observation_ledger_write(
    governed: list[CanonicalMemoryRecord],
    current: tuple[CanonicalMemoryRecord, ...],
    *,
    history: ProtectedTypedValueRegistryHistory | None,
    target: VerifiedObservationActivationTargetVariant | None,
    limits: ProtectedTypedValueArtifactReaderLimits,
    snapshot_validator: ActivatedObservationSnapshotValidator | None,
) -> bool:
    """Accept one verified source/group closure and its single ledger transition."""
    from memorii.core.memory_evolution.observation_ledger_contracts import (
        ObservationGroupResultLocator,
        ObservationSourceResultLocator,
    )
    from memorii.core.memory_evolution.observation_recovery import (
        RECOVERY_HEAD_SOURCE_KIND,
        RECOVERY_NATIVE_ENTRY_SOURCE_KIND,
    )
    from memorii.core.semantic_ingestion.contracts import (
        BootstrapGraphGroupCommitReloadV3,
        BootstrapGraphGroupCommitRequestV3,
        BootstrapGraphTerminalReloadV3,
        decode_semantic_contract,
    )

    if history is None or target is None:
        return False
    entries = [record for record in governed if record.source_kind in (
        "semantic_ingestion_observation_ledger_entry", RECOVERY_NATIVE_ENTRY_SOURCE_KIND,
    )]
    heads = [record for record in governed if record.source_kind in (
        "semantic_ingestion_observation_ledger_head", RECOVERY_HEAD_SOURCE_KIND,
    )]
    if len(entries) != 1 or len(heads) != 1:
        return False
    if snapshot_validator is None:
        return False
    entry_record, head_record = entries[0], heads[0]
    base = [record for record in governed if record not in (entry_record, head_record)]
    unresolved = [record for record in base if record.source_kind == "semantic_ingestion_model_all_unresolved_terminal"]
    if unresolved:
        controls = [record for record in base if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"]
        if (len(base) not in {2, 3} or len(unresolved) != 1 or len(controls) != len(base) - 2
                or not _is_model_all_unresolved_terminal_write(unresolved)):
            return False
        from memorii.core.memory_evolution.graph_effect_contracts import SourceFinalizationObservationDelta
        from memorii.core.semantic_ingestion.model_graph_authority import decode_all_unresolved_terminal
        from memorii.core.semantic_ingestion.model_unresolved_ledger import (
            MODEL_UNRESOLVED_LEDGER_MEMBER,
            decode_unresolved_source_result_record,
        )

        try:
            terminal_record = unresolved[0]
            result_record = next(record for record in base if record is not terminal_record and record not in controls)
            terminal = decode_all_unresolved_terminal(bytes.fromhex(terminal_record.content["canonical_hex"]))
            result = decode_unresolved_source_result_record(result_record)
            writer_record = next(record for record in current if record.memory_id == writer_admission_memory_id())
            admission, manifest = writer_admission_from_record(writer_record)
            binding = SemanticWriterCommitBinding(
                admission_id=admission.admission_id, expected_writer_epoch=admission.writer_epoch,
                admission_digest=admission.admission_digest, writer_namespace=admission.writer_namespace,
                runtime_mode=admission.active_runtime_mode,
                writer_implementation_fingerprint=admission.active_writer_implementation_fingerprint,
                graph_schema_fingerprint=admission.accepted_graph_schema_fingerprint,
                activation_digest=admission.activation_digest,
            )
            if manifest != observation_ledger_ownership_manifest() or admission.activation_digest is None:
                return False
            proofs = _new_activated_observation_artifact_proofs(history=history, target=target, limits=limits)
            entry = (
                _verified_recovery_native_ledger_transition(
                    entry_record, head_record, current, binding=binding, history=history, target=target, limits=limits,
                ) if entry_record.source_kind == RECOVERY_NATIVE_ENTRY_SOURCE_KIND else
                _verified_profile_three_ledger_transition(
                    entry_record, head_record, current, activation_digest=admission.activation_digest, proofs=proofs,
                )
            )
            if (entry is None or not isinstance(entry.result_locator, ObservationSourceResultLocator)
                    or not isinstance(entry.delta, SourceFinalizationObservationDelta)):
                return False
            if controls:
                from memorii.core.memory_evolution.atomic_store import _control_from_record

                next_control = _control_from_record(controls[0])
                before_record = next(record for record in current if record.memory_id == controls[0].memory_id)
                prior_control = _control_from_record(before_record)
                if (prior_control.operation_fence != terminal.operation_fence_binding
                        or prior_control.writer_binding != binding or prior_control.state != "preplanning"
                        or prior_control.generation != 1 or prior_control.lease is not None
                        or prior_control.last_request_digest is not None or prior_control.group_result_digests
                        or prior_control.graph_record_ids or prior_control.event_ids or prior_control.terminal_group_ids
                        or next_control != prior_control.model_copy(update={"state": "terminal", "generation": 2,
                            "last_request_digest": terminal.terminal_digest,
                            "observation_revision": entry.delta.observation_revision_after})
                        or not _has_activated_operation_admission(
                            operation_fence=terminal.operation_fence_binding, binding=binding,
                            current=current, governed=base)):
                    return False
            locator = entry.result_locator
            return (
                result.terminal == terminal and entry.result_digest == result.result_digest
                and entry.delta.source_outcome == result.outcome
                and locator.member_id == MODEL_UNRESOLVED_LEDGER_MEMBER
                and locator.immutable_record_id == result_record.memory_id
                and locator.publication_request_digest == terminal.terminal_digest
                and _validate_activated_observation_snapshot_callback(snapshot_validator, tuple(governed), current, proofs)
            )
        except (AttributeError, KeyError, StopIteration, TypeError, ValueError, SemanticWriterAdmissionError):
            return False
    group_sidecars = [record for record in base if _is_native_group_projection_sidecar(record)]
    group_base = [record for record in base if record not in group_sidecars]
    is_group = _is_bootstrap_graph_v3_group_commit_write(group_base, current)
    is_terminal = _is_bootstrap_graph_v3_terminal_write(base, current)
    if is_group == is_terminal:
        return False
    operation_records = group_base if is_group else base
    try:
        control_record = next(
            record
            for record in operation_records
            if record.content.get("semantic_ingestion_kind")
            == "preplanning_operation_control"
        )
        writer_record = next(
            record
            for record in current
            if record.memory_id == writer_admission_memory_id()
        )
        admission, manifest = writer_admission_from_record(writer_record)
        binding = SemanticWriterCommitBinding.model_validate(
            control_record.content["control"]["writer_binding"]
        )
        operation_fence = OperationFenceBinding.model_validate(
            control_record.content["control"]["operation_fence"]
        )
    except (KeyError, StopIteration, TypeError, ValueError, SemanticWriterAdmissionError):
        return False
    if (
        binding != SemanticWriterCommitBinding(
            admission_id=admission.admission_id,
            expected_writer_epoch=admission.writer_epoch,
            admission_digest=admission.admission_digest,
            writer_namespace=admission.writer_namespace,
            runtime_mode=admission.active_runtime_mode,
            writer_implementation_fingerprint=admission.active_writer_implementation_fingerprint,
            graph_schema_fingerprint=admission.accepted_graph_schema_fingerprint,
            activation_digest=admission.activation_digest,
        )
        or not _has_activated_operation_admission(
            operation_fence=operation_fence,
            binding=binding,
            current=current,
            governed=operation_records,
        )
    ):
        return False
    try:
        proofs = _new_activated_observation_artifact_proofs(
            history=history, target=target, limits=limits,
        )
        if manifest != observation_ledger_ownership_manifest() or admission.activation_digest is None:
            return False
        entry = (
            _verified_recovery_native_ledger_transition(
                entry_record, head_record, current, binding=binding, history=history, target=target, limits=limits,
            )
            if entry_record.source_kind == RECOVERY_NATIVE_ENTRY_SOURCE_KIND
            else _verified_profile_three_ledger_transition(
                entry_record, head_record, current, activation_digest=admission.activation_digest, proofs=proofs,
            )
        )
        if entry is None:
            return False
        if is_group:
            primary = next(record for record in group_base if record.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_group_commit_primary")
            request = decode_semantic_contract(bytes.fromhex(primary.content["request_hex"]), BootstrapGraphGroupCommitRequestV3)
            reload = decode_semantic_contract(bytes.fromhex(primary.content["reload_hex"]), BootstrapGraphGroupCommitReloadV3)
            locator = entry.result_locator
            return (
                _has_complete_native_group_projection_sidecars(
                    group_sidecars,
                    committed=reload.persisted_result.core.disposition == "committed",
                )
                and isinstance(locator, ObservationGroupResultLocator)
                and locator.immutable_record_id == primary.memory_id
                and entry.result_digest == reload.persisted_result.result_digest
                and entry.delta == reload.observation_delta
                and reload.ledger_entry_id == entry_record.memory_id
                and reload.ledger_entry_digest == entry.entry_digest
                and entry.activation_digest == request.writer_commit_binding.activation_digest
                and locator.source_operation_id == request.source_operation_id
                and locator.operation_fence_id == request.operation_fence_binding.operation_fence_id
                and locator.transaction_group_id == request.transaction_group_id
                and locator.operation_ids == request.operation_ids
                and locator.request_ctv_digest == request.request_ctv_digest
                and _validate_activated_observation_snapshot_callback(
                    snapshot_validator, tuple(governed), current, proofs
                )
            )
        locator_record = next(record for record in base if record.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_locator" and "handoff_digest" in record.content)
        reload = BootstrapGraphTerminalReloadV3.model_validate_json(json.dumps(locator_record.content["reload"]), strict=True)
        locator = entry.result_locator
        if not isinstance(locator, ObservationSourceResultLocator):
            return False
        terminal_control_record = next(
            record for record in base
            if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
        )
        terminal_members = [
            record for record in base
            if record.memory_id == locator.immutable_record_id
            and record.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_member"
            and record.content.get("member", {}).get("kind") == "bootstrap_graph_canonical_source_result"
        ]
        return (
            len(terminal_members) == 1
            and entry.result_digest == reload.canonical_source_result.result_digest
            and entry.delta == reload.source_finalization_observation_delta
            and reload.ledger_entry_id == entry_record.memory_id
            and reload.ledger_entry_digest == entry.entry_digest
            and locator.source_operation_id == reload.final_write_identity.operation_id
            and locator.namespace_id == (
                terminal_control_record.content["control"].get("persistence_namespace_id")
                or reload.final_write_identity.operation_id
            )
            and locator.artifact_generation == reload.final_write_identity.publication_artifact_generation
            and locator.member_id == "canonical-source-result"
            and locator.publication_request_digest == reload.final_write_identity.atomic_write_digest
            and _validate_activated_observation_snapshot_callback(
                snapshot_validator, tuple(governed), current, proofs
            )
        )
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _verified_profile_three_ledger_transition(
    entry_record: CanonicalMemoryRecord,
    head_record: CanonicalMemoryRecord,
    current: tuple[CanonicalMemoryRecord, ...],
    *,
    activation_digest: str,
    proofs: ActivatedObservationArtifactProofContext,
) -> ObservationLedgerEntry | None:
    from memorii.core.memory_evolution.observation_ledger_contracts import ObservationLedgerEntry, ObservationLedgerHead

    if (
        entry_record.content.get("semantic_ingestion_kind") != "observation_ledger_entry"
        or head_record.content.get("semantic_ingestion_kind") != "observation_ledger_head"
        or set(entry_record.content) != {"semantic_ingestion_kind", "artifact"}
        or set(head_record.content) != {"semantic_ingestion_kind", "artifact"}
        or type(entry_record.content["artifact"]) is not str
        or type(head_record.content["artifact"]) is not str
    ):
        return None
    entry = proofs.selected_value(entry_record.content["artifact"].encode("utf-8"), schema_id="ObservationLedgerEntry")
    head = proofs.selected_value(head_record.content["artifact"].encode("utf-8"), schema_id="ObservationLedgerHead")
    current_head_record = next(record for record in current if record.source_kind == "semantic_ingestion_observation_ledger_head")
    current_head = proofs.selected_value(current_head_record.content["artifact"].encode("utf-8"), schema_id="ObservationLedgerHead")
    if (
        type(entry) is not ObservationLedgerEntry
        or type(head) is not ObservationLedgerHead
        or type(current_head) is not ObservationLedgerHead
        or current_head.activation_digest != activation_digest
        or entry.activation_digest != activation_digest
        or entry.repository_id != current_head.repository_id
        or head.repository_id != current_head.repository_id
        or head.activation_digest != activation_digest
        or entry.sequence != current_head.sequence + 1
        or entry.previous_entry_digest != current_head.last_entry_digest
        or entry.delta.observation_revision_before != current_head.observation_revision
        or head.sequence != entry.sequence
        or head.observation_revision != entry.delta.observation_revision_after
        or head.last_delta_id != entry.delta.observation_delta_id
        or head.last_delta_digest != entry.delta.delta_digest
        or head.last_entry_digest != entry.entry_digest
        or head_record.memory_id != observation_ledger_head_memory_id(entry.repository_id)
        or entry_record.memory_id != "semantic_ingestion:observation-ledger:entry:" + sha256(
            b"memorii.observation-ledger-entry.v1\0"
            + encode_typed_value((entry.repository_id, entry.delta.observation_delta_id))
        ).hexdigest()
    ):
        return None
    return entry


def _verified_recovery_native_ledger_transition(
    entry_record: CanonicalMemoryRecord,
    head_record: CanonicalMemoryRecord,
    current: tuple[CanonicalMemoryRecord, ...],
    *,
    binding: SemanticWriterCommitBinding,
    history: ProtectedTypedValueRegistryHistory,
    target: VerifiedObservationActivationTargetVariant,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> ObservationLedgerEntry | None:
    from memorii.core.memory_evolution.observation_activation_runtime import (
        emit_registered_observation_artifact,
        registered_semantic_payload,
        semantic_payload_digest,
    )
    from memorii.core.memory_evolution.observation_recovery import (
        GovernanceObservationEntry,
        NativeObservationRecoveryEntry,
        ObservationRecoveryHead,
        decode_observation_recovery_record,
        observation_recovery_entry_record_id,
        observation_recovery_head_record_id,
    )

    activation = binding.activation_digest
    if activation is None:
        return None
    by_id = {record.memory_id: record for record in current}
    if len(by_id) != len(current) or entry_record.memory_id in by_id:
        return None
    native = decode_observation_recovery_record(entry_record, artifact=NativeObservationRecoveryEntry)
    successor = decode_observation_recovery_record(head_record, artifact=ObservationRecoveryHead)
    previous = decode_observation_recovery_record(
        by_id[observation_recovery_head_record_id(activation)], artifact=ObservationRecoveryHead,
    )
    governance = decode_observation_recovery_record(
        by_id[observation_recovery_entry_record_id(activation)], artifact=GovernanceObservationEntry,
    )
    entry = native.entry
    if (
        governance.boundary.activation_digest() != activation
        or native.target != governance.boundary.target
        or native.target.writer_implementation_fingerprint != binding.writer_implementation_fingerprint
        or native.target.graph_schema_fingerprint != binding.graph_schema_fingerprint
        or successor != ObservationRecoveryHead.advance(native=native, previous=previous)
    ):
        return None
    selected_entry = emit_registered_observation_artifact(
        entry, schema_id="ObservationLedgerEntry", history=history, publication=target.publication, limits=limits,
    )
    payload = registered_semantic_payload(entry.delta, history=history, publication=target.publication, limits=limits)
    if (
        selected_entry.value != entry
        or semantic_payload_digest(payload, history=history, publication=target.publication, limits=limits) != entry.semantic_payload_digest
    ):
        return None
    return entry


def _new_activated_observation_artifact_proofs(
    *,
    history: ProtectedTypedValueRegistryHistory,
    target: VerifiedObservationActivationTargetVariant,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> ActivatedObservationArtifactProofContext:
    """Create the one ephemeral proof context for a governed-write validation."""
    from memorii.core.memory_evolution.observation_activation_runtime import (
        ActivatedObservationArtifactProofContext,
    )

    return ActivatedObservationArtifactProofContext(
        history=history, publication=target.publication, limits=limits
    )


def _validate_activated_observation_snapshot_callback(
    validator: ActivatedObservationSnapshotValidator,
    governed: tuple[CanonicalMemoryRecord, ...],
    current: tuple[CanonicalMemoryRecord, ...],
    proofs: ActivatedObservationArtifactProofContext,
) -> bool:
    """Call the registered validator synchronously with admission's exact proof."""
    return validator(governed, current, proofs)


def _is_native_group_projection_sidecar(record: CanonicalMemoryRecord) -> bool:
    return (
        record.source_kind.startswith("semantic_projection_")
        or record.source_kind in {
            "semantic_ingestion_replay_authority",
            "semantic_ingestion_checkpoint_lifecycle",
            "semantic_ingestion_event_schema_registry_history",
            "semantic_ingestion_bootstrap_graph_v3_native_projection_receipt",
            "semantic_ingestion_bootstrap_graph_v3_native_replay_authority_evidence",
            "semantic_ingestion_bootstrap_graph_v3_native_replay_checkpoint_evidence",
            "semantic_ingestion_bootstrap_graph_v3_graph_revision_delta",
        }
    )


def _has_complete_native_group_projection_sidecars(
    records: list[CanonicalMemoryRecord], *, committed: bool,
) -> bool:
    """Require the sidecar member grammar; detached replay proves its contents."""
    kinds = [record.source_kind for record in records]
    required = {
        "semantic_ingestion_replay_authority",
        "semantic_ingestion_checkpoint_lifecycle",
        "semantic_ingestion_event_schema_registry_history",
        "semantic_ingestion_bootstrap_graph_v3_native_projection_receipt",
        "semantic_ingestion_bootstrap_graph_v3_native_replay_authority_evidence",
        "semantic_ingestion_bootstrap_graph_v3_native_replay_checkpoint_evidence",
        "semantic_ingestion_bootstrap_graph_v3_graph_revision_delta",
    }
    if not committed:
        return not records
    singleton_projection_kinds = {
        "semantic_projection_temporal_certificate", "semantic_projection_temporal_generation",
        "semantic_projection_temporal_history_entry", "semantic_projection_temporal_active_pointer",
        "semantic_projection_trust_certificate", "semantic_projection_trust_generation",
        "semantic_projection_trust_history_entry", "semantic_projection_trust_active_pointer",
    }
    return required.issubset(kinds) and all(
        kinds.count(kind) == 1 for kind in required | singleton_projection_kinds
    ) and set(kinds).issubset(required | singleton_projection_kinds | {
        "semantic_projection_temporal_projection", "semantic_projection_trust_projection",
    })


def _is_activated_stanza_only_write(
    governed: list[CanonicalMemoryRecord], current: tuple[CanonicalMemoryRecord, ...], *,
    admissions: SemanticWriterAdmissionStore, now: datetime,
) -> bool:
    """Permit the source-bound candidate journal, never a ledger or graph write."""
    from memorii.core.semantic_ingestion.stanza_only_publication import (
        decode_stanza_only_publication_record,
        validates_stanza_only_write,
    )

    if len(governed) != 1 or governed[0].source_kind != "semantic_ingestion_stanza_only_publication":
        return False
    try:
        publication = decode_stanza_only_publication_record(governed[0])
        current_admission, _ = writer_admission_from_record(next(
            record for record in current if record.memory_id == writer_admission_memory_id()
        ))
        binding = admissions.commit_binding(current_admission)
        return (_has_activated_operation_admission(operation_fence=publication.operation_fence,
                    binding=binding, current=current, governed=governed)
                and validates_stanza_only_write(records=tuple(governed), current=current, now=now,
                                                writer_binding=binding))
    except (StopIteration, TypeError, ValueError, SemanticWriterAdmissionError):
        return False


def _is_activated_preterminal_write(
    governed: list[CanonicalMemoryRecord],
    current: tuple[CanonicalMemoryRecord, ...],
    *,
    admissions: SemanticWriterAdmissionStore,
) -> bool:
    """Reuse only the sealed admission/planning/lease bridge recognizers.

    These records establish the authority required to reach an activated
    source/group terminal.  They cannot carry a ledger mutation and terminal
    writes remain exclusively owned by the coupled-ledger recognizer above.
    """
    from memorii.core.memory_evolution.atomic_store import is_bootstrap_claim_lease_recovery_batch

    if any(record.source_kind.startswith((
        "semantic_ingestion_observation_ledger_", "semantic_ingestion_observation_recovery_",
    )) for record in governed):
        return False
    if _is_reference_integrity_bootstrap_write(governed):
        return True
    controls = [
        record for record in governed
        if record.content.get("semantic_ingestion_kind") == "preplanning_operation_control"
    ]
    if len(controls) != 1:
        try:
            current_admission, _ = writer_admission_from_record(next(
                record for record in current if record.memory_id == writer_admission_memory_id()
            ))
        except (StopIteration, SemanticWriterAdmissionError):
            return False
        binding = admissions.commit_binding(current_admission)
        if _is_retained_structured_submission_write(governed, binding):
            try:
                fence = OperationFenceBinding.model_validate(
                    governed[0].content["operation_fence_binding"]
                )
                control = next(
                    record for record in current
                    if record.memory_id == "semantic_ingestion:operation:" + fence.operation_fence_id
                )
                retained_control = control.content["control"]
                retained_fence = OperationFenceBinding.model_validate(
                    retained_control["operation_fence"]
                )
                retained_binding = SemanticWriterCommitBinding.model_validate(
                    retained_control["writer_binding"]
                )
            except (KeyError, StopIteration, TypeError, ValueError):
                return False
            return (
                retained_fence == fence
                and retained_binding == binding
                and _has_activated_operation_admission(
                    operation_fence=fence, binding=binding,
                    current=current, governed=governed,
                )
            )
        return any((
            _is_atomic_admission_only_write(governed, admissions.commit_binding(current_admission)),
            _is_accepted_identity_operation_write(governed),
            _is_prepared_source_publication_write(governed),
            _is_bootstrap_authority_terminal_write(governed),
            _is_bootstrap_v3_recovery_claim_write(governed, current),
            _is_bootstrap_graph_v3_authority_write(governed, current),
            _is_bootstrap_graph_v3_epoch_transition_write(governed, current),
        ))
    try:
        current_admission, _ = writer_admission_from_record(next(
            record for record in current if record.memory_id == writer_admission_memory_id()
        ))
        binding = SemanticWriterCommitBinding.model_validate(
            controls[0].content["control"]["writer_binding"]
        )
        if binding != admissions.commit_binding(current_admission):
            return False
        operation_fence = OperationFenceBinding.model_validate(
            controls[0].content["control"]["operation_fence"]
        )
        if _is_bootstrap_handoff_write(governed, controls[0], binding, current=current):
            return True
        if not _has_activated_operation_admission(
            operation_fence=operation_fence,
            binding=binding,
            current=current,
            governed=governed,
        ):
            return False
        if _is_bootstrap_handoff_write(governed, controls[0], binding, current=current):
            return True
        namespace = controls[0].content["control"].get("persistence_namespace_id") or operation_fence.operation_id
        control_id = f"semantic_ingestion:operation:{namespace}"
        prior_control = next((record for record in current if record.memory_id == control_id), None)
        if prior_control is None:
            preplanning = [record for record in governed if record.source_kind.startswith("semantic_ingestion_preplanning")]
            _validate_initial_preplanning_generation(preplanning, controls[0], operation_fence, namespace)
            admission_records = [record for record in governed if record not in preplanning]
            if admission_records:
                if _is_retained_source_operation_link(admission_records, operation_fence):
                    return True
                _validate_atomic_admission_records(admission_records, operation_fence, binding)
            return True
        generation = [
            record for record in current
            if record.memory_id == control_id or record.memory_id.startswith(f"semantic_ingestion:artifact:{namespace}:")
        ]
        _validate_initial_preplanning_generation(generation, prior_control, operation_fence, namespace)
        return (
            (len(governed) == 1 and controls[0].memory_id == control_id)
            or _is_bootstrap_v3_claim_lease_renewal_write(governed, current)
            or is_bootstrap_claim_lease_recovery_batch(governed, current, prior_control)
            or _is_bootstrap_v3_ready_claim_write(governed, current)
            or _is_bootstrap_v3_publish_consume_write(governed, current)
            or _is_bootstrap_graph_v3_checkpoint_write(governed, current)
        )
    except (KeyError, StopIteration, TypeError, ValueError, SemanticWriterAdmissionError):
        return False


def _is_bootstrap_v3_claim_lease_renewal_write(
    records: list[CanonicalMemoryRecord],
    current: tuple[CanonicalMemoryRecord, ...],
) -> bool:
    """Recognize one claim renewal coupled to its renewable operation lease."""
    from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryClaimV3

    if len(records) != 2:
        return False
    control = next(
        (
            record
            for record in records
            if record.content.get("semantic_ingestion_kind")
            == "preplanning_operation_control"
        ),
        None,
    )
    index = next(
        (
            record
            for record in records
            if record.source_kind
            == "semantic_ingestion_bootstrap_v3_recovery_index"
        ),
        None,
    )
    if control is None or index is None:
        return False
    prior_control_record = next(
        (record for record in current if record.memory_id == control.memory_id), None
    )
    prior_index = next(
        (record for record in current if record.memory_id == index.memory_id), None
    )
    if prior_control_record is None or prior_index is None:
        return False
    try:
        before = prior_index.content
        after = index.content
        claim_names = set(BootstrapRecoveryClaimV3.model_fields)
        old_claim = BootstrapRecoveryClaimV3.model_validate_json(
            json.dumps({name: before[name] for name in claim_names})
        )
        new_claim = BootstrapRecoveryClaimV3.model_validate_json(
            json.dumps({name: after[name] for name in claim_names})
        )
        prior_control = prior_control_record.content["control"]
        next_control = control.content["control"]
        prior_lease = prior_control["lease"]
        next_lease = next_control["lease"]
        old_ready = old_claim.control_snapshot.control_record
        new_ready = new_claim.control_snapshot.control_record
        changed_claim_fields = {
            "claim_digest",
            "control_snapshot",
            "issued_server_time",
            "expires_server_time",
            "issued_monotonic_tick",
            "expires_monotonic_tick",
            "renewal_count",
        }
        changed_ready_fields = {
            "control_record_digest",
            "operation_lease_binding",
            "progress_digest",
        }
        return (
            before.get("state") == after.get("state") == "claimed"
            and set(after) == set(before)
            and all(
                after[name] == before[name]
                for name in set(before) - changed_claim_fields
            )
            and new_claim.claim_nonce == old_claim.claim_nonce
            and new_claim.recovery_key_digest == old_claim.recovery_key_digest
            and new_claim.renewal_count == old_claim.renewal_count + 1
            and new_claim.renewal_count <= new_claim.max_claim_renewals
            and new_claim.expires_server_time > new_claim.issued_server_time
            and new_claim.expires_monotonic_tick > new_claim.issued_monotonic_tick
            and all(
                next_control[name] == prior_control[name]
                for name in set(prior_control) - {"lease", "state_revision"}
            )
            and next_control["state_revision"] == prior_control["state_revision"] + 1
            and all(
                next_lease[name] == prior_lease[name]
                for name in set(prior_lease) - {"expires_at"}
            )
            # The authoritative monotonic claim clock advances on every
            # renewal.  A valid provider may renew twice in one wall-clock
            # instant, so the wall-clock lease must not regress but need not
            # be strictly later.
            and next_lease["expires_at"] >= prior_lease["expires_at"]
            and all(
                getattr(new_ready, name) == getattr(old_ready, name)
                for name in type(new_ready).model_fields
                if name not in changed_ready_fields
            )
            and new_ready.operation_lease_binding.lease_expires_at
            == datetime.fromisoformat(next_lease["expires_at"])
            and new_ready.operation_lease_binding.state_revision
            == next_control["state_revision"]
            and new_ready.progress_digest != old_ready.progress_digest
        )
    except (KeyError, TypeError, ValueError):
        return False


def writer_admission_from_record(record: CanonicalMemoryRecord) -> tuple[SemanticWriterAdmission, SemanticRecordOwnershipManifest]:
    if (
        record.source_kind != "semantic_ingestion_writer_admission"
        or record.content.get("semantic_ingestion_kind") != "writer_admission"
    ):
        raise SemanticWriterAdmissionError("stored writer admission is corrupt")
    try:
        admission = SemanticWriterAdmission.model_validate(record.content["admission"])
        manifest = SemanticRecordOwnershipManifest.model_validate(record.content["manifest"])
        if admission.admission_digest != _admission_digest(
            admission.admission_id,
            admission.active_runtime_mode,
            admission.active_writer_implementation_fingerprint,
            admission.accepted_graph_schema_fingerprint,
            admission.writer_epoch,
            admission.activated_at,
            admission.previous_admission_digest,
            admission.activation_digest,
        ):
            raise SemanticWriterAdmissionError("stored writer admission digest is corrupt")
        if (
            manifest.manifest_digest
            != sha256(
                encode_typed_value(
                    {
                        "manifest_revision": manifest.manifest_revision,
                        "governed_record_kinds": manifest.governed_record_kinds,
                        "semantic_store_methods": manifest.semantic_store_methods,
                    }
                )
            ).hexdigest()
        ):
            raise SemanticWriterAdmissionError("stored writer manifest digest is corrupt")
        return admission, manifest
    except (KeyError, ValueError) as exc:
        raise SemanticWriterAdmissionError("stored writer admission is corrupt") from exc
