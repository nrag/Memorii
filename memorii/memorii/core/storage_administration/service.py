"""Storage administration owner: initialization, signed publication, verification.

Implements the recoverable two-owner publication protocol between the
owner-only control database and the shared application-data partition.
Data verification — never a committed flag — determines recovery: a prepared
intent with exact-old data aborts, with exact-new data finalizes, and any
third state quarantines. Fresh installation is an explicit owner operation
on a verified empty root, and the intent candidate always equals the tuple
recorded in the data generation.
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NoReturn

from pydantic import ValidationError

from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.memory_plane.store import (
    MemoryPlanePrecondition,
    MemoryPlaneWriteAuthorization,
    NonsemanticSuppressionWriteAuthorization,
    RecordAbsentPrecondition,
    RecordDigestPrecondition,
)
from memorii.core.persistence.contracts import (
    RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE,
    RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
    BatchPosition,
    GenesisPosition,
    InstallationControlJournalEntry,
    InstallationControlState,
    InstallationGenerationChangeIntent,
    PartitionRevisionVector,
    RuntimeMaterializationManifest,
    RuntimePublicationIntent,
    RuntimePublicationState,
    TrustRegistryEntry,
    canonical_json_digest,
    empty_chain_commitment,
    empty_pointer_set_digest,
)
from memorii.core.persistence.key_owner import (
    OPERATION_ORIGIN_SIGNATURE_PURPOSE,
    PARTITION_GENERATION_SIGNATURE_PURPOSE,
    LocalSigningKeyOwner,
)
from memorii.core.persistence.runtime_contracts import OperationOrigin, OperationOriginCoordinate
from memorii.core.persistence.runtime_journal import RuntimeJournalError, verify_runtime_history
from memorii.core.storage_administration.generation_selection import (
    PartitionGenerationSelector,
    read_partition_generation_selector,
    selected_partition_path,
)
from memorii.core.storage_administration.provider_authority_recovery import (
    PROVIDER_AUTHORITY_SOURCE_KINDS,
    read_provider_authority_inventory,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.stores.sqlite.catalog_publication_proof import (
    CATALOG_WITNESS_MATERIALIZATIONS,
    CURRENT_RECORDS,
    PAYLOADS,
    SELECTED_ACTIVATIONS,
    CatalogProofTree,
    CatalogPublicationProof,
    build_catalog_record_projection,
    catalog_record_proof_key,
    discard_catalog_proof_store,
    has_catalog_publication_proof,
    publish_catalog_proof,
    read_catalog_publication_proof,
)
from memorii.stores.sqlite.catalog_selection import (
    CatalogSelectionCapture,
    capture_catalog_selection_changes,
    catalog_selection_row,
    has_catalog_selection_lookup,
    iter_catalog_selection_rows,
    selected_activation_witness_key,
    verify_catalog_selection_lookup,
)
from memorii.stores.sqlite.control import ControlDatabase, ControlJournalChainError
from memorii.stores.sqlite.materialization_accumulator import (
    MaterializationAccumulator,
    MaterializationWitnessCapture,
    MaterializationWitnessDelta,
)
from memorii.stores.sqlite.materialization_sql import (
    MaterializationCapture,
    MaterializationForest,
    materialization_witness_value,
    rebuild_manifest,
)
from memorii.stores.sqlite.partition import PartitionDataRepository, VerificationCookie
from memorii.stores.sqlite.private_storage import (
    PrivateStorageError,
    ensure_private_directory,
    prepare_installation_root,
    require_private_directory,
    require_private_file,
)

if TYPE_CHECKING:
    from memorii.core.memory_evolution.atomic_store import (
        PreparedRecoveredNativeProcessingSourceGrant,
        PreparedRecoveredNativeRecallGrants,
        PreparedStructuredGrantRevocation,
    )
    from memorii.core.memory_evolution.semantic_index import SemanticIndexProjection
    from memorii.core.semantic_ingestion.ontology_index import OntologyIndexProjection
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.native_memory_recovery import RecoveredNativeRecallGrantPublication
    from memorii.core.storage_administration.native_processing_source_recovery import (
        RecoveredNativeProcessingSourceGrantPublication,
    )
    from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
    from memorii.core.storage_administration.structured_grant_recovery import StructuredGrantRecoveryPlan
    from memorii.core.storage_administration.suppression_journal import SuppressionRecord

_CONTROL_FORMAT_VERSION = 1
DEFAULT_SIGNER_KEY_ID = "installation-control"
REPLACEMENT_RECOVERY_QUARANTINE = "replacement recovery pending independent seal"
MODE_RECOVERY_QUARANTINE = "mode recovery pending independent seal"
MODE_RECOVERY_DIRECTORY = "mode-recovery"
MODE_RECOVERY_PENDING = "pending.json"
SUPPRESSION_ENFORCEMENT_RECOVERY_BINDING = "suppression_enforcement_recovery"
_ORDINARY_SOURCE_ADMISSION_KINDS = frozenset({
    "semantic_ingestion_source", "semantic_ingestion_admission_index", "semantic_ingestion_profile_selection",
    "semantic_ingestion_profile_verification", "semantic_ingestion_profile_outcome",
})
_SOURCE_RETENTION_ATTESTATION_KIND = "semantic_ingestion_source_retention_attestation"
_LEARNED_CATALOG_ID_PREFIXES = ("learned-catalog-pointer:", "learned-catalog-version:", "oca_", "ocp_", "ontology-replay:")
_UNINITIALIZED = "uninitialized"
_KNOWN_LAYOUT = frozenset(
    {"control", "partition", ".init.lock", ".publication.lock"}
)


class StorageAdministrationError(RuntimeError):
    """Installation administration operation failed."""


class InstallationQuarantinedError(StorageAdministrationError):
    """The installation is quarantined and refuses data operations."""


class InstallationIntegrityError(StorageAdministrationError):
    """Verification failed; no task-derived output may be released."""


class InstallationPermissionsError(InstallationIntegrityError):
    """Installation storage is not private to its filesystem owner."""


class _RecoveryPublicationMismatch(InstallationIntegrityError):
    """The selected partition disagrees with the exact intent under recovery."""

    def __init__(self, message: str, tuple_digest: str | None) -> None:
        super().__init__(message)
        self.tuple_digest = tuple_digest


class InitializationNotPossibleError(StorageAdministrationError):
    """The root is not absent or safely empty; refusing to initialize."""


@dataclass(frozen=True)
class InitializationReceipt:
    installation_id: str
    repository_id: str
    data_generation_id: str
    receipt_digest: str


@dataclass(frozen=True)
class PublicationOutcome:
    ordinal: int
    write_revision: int
    data_revision: int
    tuple_digest: str


@dataclass(frozen=True)
class PartitionVerificationSnapshot:
    """A Tier-verified view of the partition for released reads."""

    tuple_digest: str
    ordinal: int
    manifest_digest: str
    vector: PartitionRevisionVector


@dataclass(frozen=True)
class Resolution:
    disposition: str  # clean | aborted | aborted_initialization | finalized | quarantined
    tuple_digest: str | None


@dataclass(frozen=True)
class _CatalogProjection:
    records: MaterializationAccumulator
    selected: MaterializationAccumulator


@dataclass(frozen=True)
class _CatalogProofInputs:
    records: MaterializationAccumulator | None
    selected: MaterializationAccumulator
    changes: CatalogSelectionCapture


class StorageAdministrationService:
    """Own installation initialization, publication and verification."""

    def __init__(
        self,
        installation_root: str | Path,
        *,
        signer_key_id: str = DEFAULT_SIGNER_KEY_ID,
        writer_enrollment=None,
        use_registered_writers: bool = False,
    ) -> None:
        self._root = Path(installation_root)
        self._signer_key_id = signer_key_id
        self._writer_enrollment = writer_enrollment
        self._provider_lifetime: ExitStack | None = None
        control_root = self._root / "control"
        try:
            prepare_installation_root(self._root)
            require_private_file(self._root / ".init.lock", allow_missing=True)
            require_private_file(self._root / ".publication.lock", allow_missing=True)
            ensure_private_directory(control_root)
            ensure_private_directory(control_root / "keys")
            self._signing = LocalSigningKeyOwner(control_root / "keys")
            self._control = ControlDatabase(
                control_root / "control.sqlite3",
                journal_verifier=self._verify_journal_signature,
            )
            if use_registered_writers:
                from memorii.core.storage_administration.writer_enrollment import WriterEnrollmentRegistry

                ensure_private_directory(control_root / "writers")
                self._writer_enrollment = WriterEnrollmentRegistry(control_root / "writers")
        except (PrivateStorageError, NotADirectoryError) as exc:
            raise InstallationPermissionsError(
                "unsafe installation permissions; run memorii-operator repair-permissions"
            ) from exc
        try:
            self._control.validate_journal()
        except ControlJournalChainError as exc:
            raise StorageAdministrationError(
                f"control journal validation failed: {exc}"
            ) from exc
        self._partition: PartitionDataRepository | None = None
        self._partition_recovery = threading.local()
        self._verified_tuples: dict[str, VerificationCookie] = {}
        self._catalog_projection: tuple[PartitionDataRepository, VerificationCookie, str, _CatalogProjection] | None = None
        opened_state = self._control.read_control_state()
        self._replacement_activation_pending = (
            opened_state is not None and opened_state.quarantined_reason == REPLACEMENT_RECOVERY_QUARANTINE
        )
        # Wired by the governance enforcement entry: re-emits one journal
        # entry's revocation directive. Until wired, pending enforcements
        # are reported (never silently dropped) by the drain.
        self._forget_enforcement_emitter = None

    def set_forget_enforcement_emitter(self, emitter) -> None:
        """Wire the governance enforcement entry used by the drains.

        The emitter publishes one journal entry's revocation directive;
        the mode-resume and boot drains call it per pending entry with
        retry. Composition roots call this once the semantic runtime and
        its store exist.
        """

        if not callable(emitter):
            raise StorageAdministrationError(
                "invalid_request: enforcement emitter must be callable"
            )
        self._forget_enforcement_emitter = emitter

    # --- layout --------------------------------------------------------

    def pending_forget_enforcements(self) -> tuple[SuppressionRecord, ...]:
        """Journal entries whose enforcement publication has not landed."""

        from memorii.core.storage_administration.suppression_journal import (
            read_suppression_records,
        )

        records = read_suppression_records(self._root / "control")
        if not records:
            return ()
        present: list[SuppressionRecord] = []
        pending: list[SuppressionRecord] = []
        for record in records:
            (
                present if self._forget_enforcement_present(record.suppression_id)
                else pending
            ).append(record)
        return tuple(pending)

    def _forget_enforcement_present(self, suppression_id: str) -> bool:
        """The directive index record the governance publication writes."""

        with self.partition().transaction(write=False) as connection:
            row = connection.execute(
                "SELECT 1 FROM memory_current_records WHERE memory_id = ?",
                (f"semantic_ingestion:revocation:{suppression_id}",),
            ).fetchone()
        return row is not None

    def drain_pending_forget_enforcement(self) -> int:
        """Drain pending forget enforcements; returns the still-pending count.

        Leaving the read-only barrier and boot call this; the emitter (the
        governance enforcement entry) is retried per entry until quiescent.
        """

        pending = self.pending_forget_enforcements()
        if not pending:
            return 0
        emitter = self._forget_enforcement_emitter
        if emitter is None:
            return len(pending)
        remaining = 0
        for record in pending:
            try:
                emitter(record)
            except Exception:
                remaining += 1
        return remaining

    @property
    def installation_root(self) -> Path:
        return self._root

    def control_path(self) -> Path:
        return self._root / "control" / "control.sqlite3"

    def partition_path(self) -> Path:
        self._require_replacement_activation()
        path, _ = self._active_partition_selection()
        return path

    def partition(self) -> PartitionDataRepository:
        self._require_replacement_activation()
        if self._partition is None:
            path, selected = self._active_partition_selection()
            identity = self._partition_file_identity(path) if path.exists() else None

            def reject_publication(repository_id: str, row: sqlite3.Row | None, message: str) -> NoReturn:
                recovering = getattr(self._partition_recovery, "intent", None)
                if recovering is not None and recovering == self._control.read_pending_intent(repository_id):
                    digest = None if row is None else str(row["tuple_digest"])
                    raise _RecoveryPublicationMismatch(message, digest)
                raise InstallationIntegrityError(message)

            def require_current_generation(connection: sqlite3.Connection) -> None:
                self._require_replacement_activation()
                active_path, active = self._active_partition_selection()
                if path != active_path or self._partition_file_identity(path) != identity:
                    raise StorageAdministrationError("unavailable: partition selection changed; reopen the installation")
                named_selection = active is not None
                if active is None:
                    state = self._control.read_control_state()
                    if state is None:
                        return
                    active = self._control.read_publication_state(f"{state.installation_id}:default-partition")
                if active is None:
                    return
                row = partition.read_publication_row(connection)
                if row is None or row["generation_id"] != active.data_generation_id:
                    reject_publication(
                        active.repository_id, row, "partition generation does not match finalized control authority",
                    )
                active_digest = active.payload_digest()
                correct_tuple = row["tuple_digest"] == active_digest
                if named_selection or not correct_tuple:
                    pending = self._control.read_pending_intent(active.repository_id)
                    if pending is not None and pending != getattr(self._partition_recovery, "intent", None):
                        raise InstallationIntegrityError("selected partition requires pending publication recovery")
                else:
                    pending = None
                if not correct_tuple or (named_selection and not self._matches_signed_publication(row, active)):
                    if (
                        pending is None
                        or pending.expected_old_discriminator != active_digest
                        or row["tuple_digest"] != pending.candidate_state.payload_digest()
                        or not self._matches_signed_publication(row, pending.candidate_state)
                    ):
                        reject_publication(
                            active.repository_id, row, "selected partition does not match the finalized publication",
                        )
                    return
                if not named_selection:
                    return
                cookie = partition.verification_cookie(connection)
                if self._verified_tuples.get(active_digest) != cookie:
                    if not self._matches_materialization(connection, active, partition=partition, cookie=cookie):
                        reject_publication(
                            active.repository_id, row, "selected partition materializations are not verified",
                        )
                    self._verified_tuples = {active_digest: cookie}

            try:
                partition = PartitionDataRepository(
                    path, require_existing=selected is not None, transaction_guard=require_current_generation,
                    protected_storage_root=self._root / "partition",
                )
            except (PrivateStorageError, NotADirectoryError) as exc:
                raise InstallationPermissionsError(
                    "unsafe installation permissions; run memorii-operator repair-permissions"
                ) from exc
            try:
                if identity is None:
                    identity = self._partition_file_identity(path)
            except StorageAdministrationError:
                partition.close()
                raise
            self._partition = partition
        return self._partition

    def _active_partition_selection(
        self, *, recovery_publication: RuntimePublicationState | None = None,
    ) -> tuple[Path, RuntimePublicationState | None]:
        """Resolve only a selector signed for the currently finalized generation."""
        partition_root = self._root / "partition"
        try:
            current = self._control.read_control_state()
            if recovery_publication is not None and (
                current is None or current.quarantined_reason not in (None, MODE_RECOVERY_QUARANTINE)
                or current.installation_id != recovery_publication.installation_id
                or recovery_publication.repository_id != f"{current.installation_id}:default-partition"
                or self._control.read_publication_state(recovery_publication.repository_id) != recovery_publication
                or self._control.read_pending_intent(recovery_publication.repository_id) is not None
                or not self._signing.verify(
                    self._signer_key_id, RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
                    recovery_publication.payload_digest(), recovery_publication.signature,
                )
            ):
                raise InstallationIntegrityError("private recovery selection requires the exact signed publication")
            if current is not None:
                if current.quarantined_reason == MODE_RECOVERY_QUARANTINE and recovery_publication is None:
                    raise InstallationQuarantinedError(MODE_RECOVERY_QUARANTINE)
                change = self._control.read_generation_change(f"{current.installation_id}:default-partition")
                if change is not None and change.phase == "prepared":
                    raise InstallationIntegrityError("partition generation change requires recovery")
            selector = read_partition_generation_selector(self._root / "control")
            if selector is None:
                return partition_root / "partition.sqlite3", None
            # The offline recovery caller has already verified the exact
            # control and publication pair. Normal readers always use the gate.
            state = self._require_operational() if recovery_publication is None else current
            assert state is not None
            repository_id = f"{state.installation_id}:default-partition"
            finalized = self._control.read_publication_state(repository_id)
            if (
                finalized is None
                or finalized.installation_id != state.installation_id
                or finalized.repository_id != repository_id
                or finalized.eligibility_epoch != state.eligibility_epoch
                or not self._selector_matches(selector, finalized)
                or not self._signing.verify(
                    self._signer_key_id, RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
                    finalized.payload_digest(), finalized.signature,
                )
            ):
                raise InstallationIntegrityError("partition selector does not match finalized control authority")
            require_private_directory(partition_root)
            require_private_directory(partition_root / "generations")
            return selected_partition_path(partition_root, selector.generation_id), finalized
        except PermissionError as exc:
            raise InstallationPermissionsError(
                "unsafe installation permissions; run memorii-operator repair-permissions"
            ) from exc
        except (OSError, ValueError) as exc:
            raise InstallationIntegrityError("partition generation selection is unavailable") from exc

    def _selector_matches(self, selector: PartitionGenerationSelector, publication: RuntimePublicationState) -> bool:
        return (
            selector.installation_id == publication.installation_id
            and selector.repository_id == publication.repository_id
            and selector.generation_id == publication.data_generation_id
            and self._signing.verify(
                self._signer_key_id, PARTITION_GENERATION_SIGNATURE_PURPOSE,
                selector.unsigned_digest(), selector.signature,
            )
        )

    @staticmethod
    def _partition_file_identity(path: Path) -> tuple[int, int]:
        try:
            info = path.stat()
        except OSError as exc:
            raise StorageAdministrationError("unavailable: partition database identity cannot be read") from exc
        return info.st_dev, info.st_ino

    def memory_plane_store(self) -> SqliteMemoryPlaneStore:
        return SqliteMemoryPlaneStore(self.partition())

    def close(self) -> None:
        if self._partition is not None:
            self._partition.close()
            self._partition = None
        self._control.close()
        if self._provider_lifetime is not None:
            self._provider_lifetime.close()
            self._provider_lifetime = None

    def __enter__(self) -> StorageAdministrationService:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # --- identities ----------------------------------------------------

    def _control_state(self) -> InstallationControlState:
        state = self._control.read_control_state()
        if state is None:
            raise StorageAdministrationError("installation is not initialized")
        return state

    def _require_operational(self) -> InstallationControlState:
        self._require_replacement_activation()
        state = self._control_state()
        if state.quarantined_reason is not None:
            raise InstallationQuarantinedError(state.quarantined_reason)
        return state

    def _require_replacement_activation(self) -> None:
        # The old control model understands quarantine. Keep direct partition
        # access closed as well as normal verified factory and serving reads.
        if self._replacement_activation_pending:
            raise InstallationQuarantinedError(REPLACEMENT_RECOVERY_QUARANTINE)
        if self.mode_recovery_pending():
            raise InstallationQuarantinedError(MODE_RECOVERY_QUARANTINE)

    def mode_recovery_pending(self, state: InstallationControlState | None = None) -> bool:
        """Check the pre-effect guard and the persisted local quarantine."""
        if state is not None and state.quarantined_reason == MODE_RECOVERY_QUARANTINE:
            return True
        mode_recovery = self._root / "control" / MODE_RECOVERY_DIRECTORY
        if mode_recovery.exists() or mode_recovery.is_symlink():
            pending = mode_recovery / MODE_RECOVERY_PENDING
            if pending.exists() or pending.is_symlink():
                return True
            current = self._control.read_control_state() if state is None else state
            return current is not None and current.quarantined_reason == MODE_RECOVERY_QUARANTINE
        return False

    def _repository_id(self) -> str:
        return f"{self._control_state().installation_id}:default-partition"

    # --- initialization ------------------------------------------------

    _CANONICAL_WRITERS = (
        "memory_plane_batch",
        "runtime_change",
        "migrate",
        *(f"runtime_command:{kind}" for kind in (
            "start_task", "resume_task", "record_observation",
            "propose_state_change", "record_action_dispatch",
            "record_action_result", "checkpoint_task", "replan_task",
            "complete_task", "pause_task", "abort_task",
        )),
    )

    def _enroll_canonical_writers(self) -> None:
        """Enroll the installation's own production writers at genesis.

        The runtime command service and the memory-plane publication path
        are the composition roots this installation ships; registering them
        here keeps the all-writer barrier honest without self-authorizing
        foreign bindings (those still fail closed until enrolled).
        """
        from memorii.core.storage_administration.writer_enrollment import (
            WriterEnrollmentRegistry,
        )

        registry = WriterEnrollmentRegistry(self._root / "control" / "writers")
        for writer_id in self._CANONICAL_WRITERS:
            registry.enroll(writer_id, kind="builtin")

    def initialize(self) -> InitializationReceipt:
        """Owner-authorized fresh installation on an absent or safe root."""
        self._reject_foreign_root_content()
        with locked_file(self._root / ".init.lock", exclusive=True, private=True):
            existing_state = self._control.read_control_state()
            if existing_state is not None:
                return self._resume_or_conflict(existing_state)
            if self._partition_holds_data():
                raise InitializationNotPossibleError(
                    "partition data exists without control authority"
                )
            installation_id = uuid.uuid4().hex
            repository_id = f"{installation_id}:default-partition"
            generation_id = uuid.uuid4().hex
            self._stage_initial_intent(
                installation_id=installation_id,
                repository_id=repository_id,
                generation_id=generation_id,
            )
            self._stage_initial_data()
            return self.finalize_installation()

    @staticmethod
    def _effective_epoch(state: InstallationControlState) -> int:
        """The epoch a new tuple signs: base plus unconsumed pending increments."""

        return state.eligibility_epoch + state.pending_epoch_increments

    def _complete_pending_epoch_advance(self) -> bool:
        """Boot completion rule for a crash between tuple and control writes.

        If the finalized tuple already carries base+pending while control
        state still holds the pending counter (a legacy or interrupted
        cut), advance idempotently and journal it. Returns whether an
        advance happened. Callers hold the publication fence: this method
        never takes it (same-descriptor flock would self-deadlock).
        """

        state = self._control_state()
        if state.pending_epoch_increments <= 0:
            return False
        finalized = self._control.read_publication_state(self._repository_id())
        if finalized is None:
            return False
        consumed = finalized.eligibility_epoch - state.eligibility_epoch
        if consumed <= 0 or consumed > state.pending_epoch_increments:
            return False
        self._control.write_control_state(
            state.model_copy(
                update={
                    "control_revision": state.control_revision + 1,
                    "eligibility_epoch": finalized.eligibility_epoch,
                    "pending_epoch_increments": (
                        state.pending_epoch_increments - consumed
                    ),
                }
            ),
            self._journal_entry(
                operation="publication_finalized",
                after_digest=canonical_json_digest(
                    {
                        "epoch": finalized.eligibility_epoch,
                        "pending": state.pending_epoch_increments - consumed,
                    }
                ),
            ),
        )
        return True

    def _resume_or_conflict(
        self, state: InstallationControlState
    ) -> InitializationReceipt:
        # Resolve and resume under the publication fence so a duplicate init
        # cannot abort a live publisher's intent.
        with self._publication_fence():
            resolution = self.resolve_pending_publication()
            finalized = self._control.read_publication_state(self._repository_id())
            if finalized is None and state.quarantined_reason is None:
                if resolution.disposition not in ("clean", "aborted", "aborted_initialization"):
                    raise StorageAdministrationError(
                        "initialization is incomplete and could not be resumed"
                    )
                # Interrupted bootstrap with no committed generation: the
                # owner-authorized retry the design mandates.
                self._retry_interrupted_initialization(state)
                finalized = self._control.read_publication_state(self._repository_id())
            if finalized is not None and state.initialization_receipt_digest is None:
                # Crash between finalize and the receipt write: complete it.
                self._record_initialization_receipt(finalized)
                state = self._control_state()
            self._complete_pending_epoch_advance()
            state = self._control_state()
        # Outside the fence: the enforcement emitter publishes under its own
        # fence, and in read_only it reports instead of force-publishing.
        self.drain_pending_forget_enforcement()
        if finalized is None:
            raise StorageAdministrationError(
                "initialization is incomplete and could not be resumed"
            )
        if state.initialization_receipt_digest is None:
            raise StorageAdministrationError(
                "initialization identity conflicts with this root"
            )
        return InitializationReceipt(
            installation_id=state.installation_id,
            repository_id=self._repository_id(),
            data_generation_id=finalized.data_generation_id,
            receipt_digest=state.initialization_receipt_digest,
        )

    def _retry_interrupted_initialization(
        self, state: InstallationControlState
    ) -> None:
        """Re-stage and complete an interrupted bootstrap from control state."""
        with self._partition_read() as connection:
            row = self.partition().read_publication_row(connection)
            batches = self.partition().read_batch_rows(connection)
        if row is not None or batches:
            raise StorageAdministrationError(
                "partition holds data without a finalized generation; refusing retry"
            )
        self._stage_initial_intent(
            installation_id=state.installation_id,
            repository_id=self._repository_id(),
            generation_id=uuid.uuid4().hex,
            resume=True,
        )
        self._stage_initial_data()
        self.finalize_installation()

    @contextmanager
    def _partition_read(self):
        with self.partition().transaction(write=False) as connection:
            yield connection

    def _reject_foreign_root_content(self) -> None:
        for entry in self._root.iterdir():
            if entry.name not in _KNOWN_LAYOUT:
                raise InitializationNotPossibleError(
                    f"installation root holds foreign content: {entry.name}"
                )
            if entry.is_symlink():
                raise InitializationNotPossibleError(
                    f"installation root entry is a symlink: {entry.name}"
                )
        # Known-layout interior paths must be real directories/files too:
        # a symlinked control database, key directory or partition redirects
        # authority and is rejected before any state is trusted.
        for interior in (
            self._root / "control",
            self._root / "control" / "control.sqlite3",
            self._root / "control" / "keys",
            self._root / "partition",
            self._root / "partition" / "partition.sqlite3",
        ):
            if interior.is_symlink():
                raise InitializationNotPossibleError(
                    f"installation state is a symlink: {interior.name}"
                )

    def _stage_initial_intent(
        self,
        *,
        installation_id: str,
        repository_id: str,
        generation_id: str,
        resume: bool = False,
    ) -> RuntimePublicationState:
        """First control transaction: state, trust, journal, prepared intent.

        With ``resume`` set, control state already exists from an interrupted
        bootstrap and only a fresh prepared intent is written.
        """
        fingerprint = self._ensure_signing_key()
        trust_entry = TrustRegistryEntry(
            key_id=self._signer_key_id,
            public_key_fingerprint=fingerprint,
            purpose=RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
            sequence_interval_start=1,
        )
        partition = self.partition()
        with partition.transaction(write=False) as connection:
            entries = partition.compute_materialization_manifest(connection)
        manifest = RuntimeMaterializationManifest(catalogs=entries)
        unsigned = RuntimePublicationState(
            installation_id=installation_id,
            repository_id=repository_id,
            data_generation_id=generation_id,
            position=GenesisPosition(),
            manifest_digest=manifest.digest(),
            trust_registry_digest=canonical_json_digest(
                {"entries": [trust_entry.model_dump_json()]}
            ),
            eligibility_epoch=1,
            vector=PartitionRevisionVector.genesis(),
            signature="0" * 64,
        )
        candidate = self._sign_state(unsigned)
        state = InstallationControlState(
            installation_id=installation_id,
            format_version=_CONTROL_FORMAT_VERSION,
            control_revision=1,
            eligibility_epoch=1,
            mode="active",
        )
        intent = RuntimePublicationIntent(
            intent_id=uuid.uuid4().hex,
            repository_id=repository_id,
            expected_old_discriminator=_UNINITIALIZED,
            candidate_state=candidate,
            operation_binding="initialize",
            authority_epoch=1,
            fence_token=1,
        )
        journal = self._journal_entry(
            operation="initialize",
            after_digest=canonical_json_digest(
                {"installation_id": installation_id, "intent_id": intent.intent_id}
            ),
        )
        if resume:
            self._control.write_intent(
                intent,
                self._journal_entry(
                    operation="initialize",
                    after_digest=canonical_json_digest(
                        {"intent_id": intent.intent_id, "resumed": True}
                    ),
                ),
            )
        else:
            self._control.initialize_installation(state, trust_entry, intent, journal)
        return candidate

    def _stage_initial_data(self) -> None:
        """Publish the empty data generation from the pending init intent."""
        repository_id = self._repository_id()
        intent = self._control.read_pending_intent(repository_id)
        if intent is None:
            raise StorageAdministrationError("initialization intent is missing")
        candidate = intent.candidate_state
        partition = self.partition()
        with partition.manual_write_transaction() as handle:
            connection = handle.connection
            existing = partition.read_publication_row(connection)
            if existing is not None and str(existing["tuple_digest"]) != (
                candidate.payload_digest()
            ):
                raise StorageAdministrationError(
                    "existing data generation conflicts with initialization"
                )
            if existing is None:
                partition.write_publication_row(
                    connection,
                    ordinal=0,
                    position_kind="genesis",
                    position_sequence=None,
                    position_digest=empty_chain_commitment(),
                    tuple_digest=candidate.payload_digest(),
                    generation_id=candidate.data_generation_id,
                    vector_json=candidate.vector.model_dump_json(),
                    manifest_digest=candidate.manifest_digest,
                )
                if not self._verify_and_seed_catalog_publication_proof(connection, partition, candidate):
                    raise InstallationIntegrityError("initial generation does not replay to its signed tuple")
            handle.commit()

    def finalize_installation(self) -> InitializationReceipt:
        """Finalize the genesis tuple and record the initialization receipt."""
        repository_id = self._repository_id()
        intent = self._control.read_pending_intent(repository_id)
        if intent is None:
            raise StorageAdministrationError("initialization intent is missing")
        candidate = intent.candidate_state
        self._finalize_publication(candidate)
        self._control.write_intent(
            intent.model_copy(update={"phase": "finalized"}),
            self._journal_entry(
                operation="publication_finalized",
                after_digest=candidate.payload_digest(),
            ),
        )
        self._enroll_canonical_writers()
        return self._record_initialization_receipt(candidate)

    def _record_initialization_receipt(
        self, candidate: RuntimePublicationState
    ) -> InitializationReceipt:
        repository_id = self._repository_id()
        receipt_digest = hashlib.sha256(
            ":".join(
                (
                    candidate.installation_id,
                    repository_id,
                    candidate.data_generation_id,
                    candidate.payload_digest(),
                )
            ).encode("ascii")
        ).hexdigest()
        state = self._control_state()
        self._control.write_control_state(
            state.model_copy(
                update={
                    "control_revision": state.control_revision + 1,
                    "initialization_receipt_digest": receipt_digest,
                }
            ),
            self._journal_entry(
                operation="initialize",
                before_digest=canonical_json_digest(
                    {"state": state.model_dump(mode="json")}
                ),
                after_digest=canonical_json_digest({"receipt": receipt_digest}),
            ),
        )
        return InitializationReceipt(
            installation_id=candidate.installation_id,
            repository_id=repository_id,
            data_generation_id=candidate.data_generation_id,
            receipt_digest=receipt_digest,
        )

    def _partition_holds_data(self) -> bool:
        if not self.partition_path().exists():
            return False
        with self._partition_read() as connection:
            row = self.partition().read_publication_row(connection)
            batches = self.partition().read_batch_rows(connection)
        return row is not None or bool(batches)

    # --- publication ---------------------------------------------------

    def publish_memory_plane_batch(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        store: SqliteMemoryPlaneStore | None = None,
        expected_revision: int | None = None,
        expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
        validate_authority: Callable[[], None] | None = None,
        operation_binding: str = "memory_plane_batch",
        derived_semantic_index: SemanticIndexProjection | None = None,
        derived_ontology_index: OntologyIndexProjection | None = None,
        semantic_custody: LiveRecoveryAuthority | None = None,
    ) -> PublicationOutcome:
        """Commit one memory-plane batch and its signed publication atomically.

        ``derived_semantic_index`` and ``derived_ontology_index`` are optional
        :class:`~memorii.core.memory_evolution.semantic_index.SemanticIndexProjection`
        / :class:`~memorii.core.semantic_ingestion.ontology_index.OntologyIndexProjection`
        supplied by their owners from replay authority for the post-batch
        state; each replaces its derived index generation inside the same
        publication transaction so the signed manifest covers the records
        and the derived rows together.

        `validate_authority` runs after verification under the publication
        fence, before the write transaction, so it may read the partition.
        The fence stays held through publication. A recovered semantic
        writer also holds `semantic_custody` from before the fence through
        the local commit, and must provide its source-authority recheck.
        """
        if isinstance(authorization, NonsemanticSuppressionWriteAuthorization):
            raise StorageAdministrationError("denied: suppression publication requires its independent custody owner")
        state = self._require_operational()
        if state.mode == "read_only" and operation_binding != "migrate":
            raise InstallationQuarantinedError(
                "installation is read_only; data publication is denied"
            )
        if self._writer_enrollment is not None:
            # All-writer barrier: an unregistered writer fails closed before
            # any active service, never as best-effort consistency.
            self._writer_enrollment.require_enrolled(operation_binding)
        memory_store = store if store is not None else self.memory_plane_store()
        lease: AbstractContextManager[object] = nullcontext()
        if semantic_custody is not None:
            from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority

            if (
                type(semantic_custody) is not LiveRecoveryAuthority
                or semantic_custody.administration is not self
                or validate_authority is None
                or operation_binding != "memory_plane_batch"
            ):
                raise StorageAdministrationError("denied: semantic publication lacks current custody and source authority")
            lease = semantic_custody.semantic_write_lease()
        with lease, self._publication_fence():
            return self._publish_memory_plane_batch_in_fence(
                records, memory_store=memory_store, expected_revision=expected_revision,
                expected_write_revision=expected_write_revision, preconditions=preconditions,
                authorization=authorization, transaction_precondition=transaction_precondition,
                validate_authority=validate_authority, operation_binding=operation_binding,
                derived_semantic_index=derived_semantic_index, derived_ontology_index=derived_ontology_index,
                semantic_custody=semantic_custody,
            )

    def _publish_nonsemantic_suppression_in_fence(
        self, record: CanonicalMemoryRecord, *,
        custody: IndependentRecoveryCustody,
        authorize_candidate: Callable[[RuntimePublicationState], str],
    ) -> PublicationOutcome:
        from memorii.core.memory_plane.store import record_digest
        from memorii.core.storage_administration.recovery_authority import PendingRecoveryHead

        suppression_id = record.content.get("suppression_id")
        if (
            record.source_kind != "semantic_ingestion_revocation_directive"
            or not isinstance(suppression_id, str)
            or record.memory_id != f"semantic_ingestion:revocation:{suppression_id}"
        ):
            raise StorageAdministrationError("denied: suppression publication requires one exact directive")
        if self._writer_enrollment is not None:
            self._writer_enrollment.require_enrolled("memory_plane_batch")
        directive_digest = record_digest(record)

        def require_pending(candidate: RuntimePublicationState) -> str:
            operation_digest = authorize_candidate(candidate)
            head = custody._read().payload
            prior = self._control.read_publication_state(candidate.repository_id)
            if (
                not isinstance(head, PendingRecoveryHead) or head.operation != "suppression"
                or head.operation_digest != operation_digest or prior is None
                or head.prior_anchor.publication_digest != prior.payload_digest()
                or head.prior_anchor.installation_id != candidate.installation_id
                or head.prior_anchor.repository_id != candidate.repository_id
                or tuple((item.participant_id, item.revision, item.effect_digest) for item in head.participants) != (
                    ("storage-owner", prior.vector.partition_ordinal, candidate.payload_digest()),
                    ("suppression-owner", prior.vector.partition_ordinal, directive_digest),
                )
                or head.participants[0].pre_state_digest != prior.payload_digest()
            ):
                raise StorageAdministrationError("denied: suppression publication lacks exact independent pending authority")
            return operation_digest

        return self._publish_memory_plane_batch_in_fence(
            (record,), memory_store=self.memory_plane_store(), operation_binding=SUPPRESSION_ENFORCEMENT_RECOVERY_BINDING,
            preconditions=(RecordAbsentPrecondition(memory_id=record.memory_id),),
            authorization=NonsemanticSuppressionWriteAuthorization(suppression_id, directive_digest),
            authorize_suppression=require_pending,
        )

    def _publish_structured_grant_revocation_in_fence(
        self, prepared: PreparedStructuredGrantRevocation, *, memory_store: SqliteMemoryPlaneStore,
        custody: IndependentRecoveryCustody, authorize_candidate: Callable[[RuntimePublicationState], StructuredGrantRecoveryPlan],
    ) -> PublicationOutcome:
        from memorii.core.storage_administration.provider_authority_recovery import provider_authority_coordinate
        from memorii.core.storage_administration.recovery_authority import PendingRecoveryHead
        from memorii.core.storage_administration.structured_grant_recovery import STRUCTURED_GRANT_REVOCATION_BINDING

        before, after = (provider_authority_coordinate(record) for record in (prepared.prior, prepared.replacement))
        if not (
            before.terminally_revoked is False and after.terminally_revoked is True
            and (before.record_id_digest, before.grant_scope_digest) == (after.record_id_digest, after.grant_scope_digest)
        ):
            raise StorageAdministrationError("denied: recovery publication must revoke one exact structured grant")
        if self._writer_enrollment is not None:
            self._writer_enrollment.require_enrolled("memory_plane_batch")

        def require_pending(candidate: RuntimePublicationState) -> str:
            plan = authorize_candidate(candidate)
            head = custody._read().payload
            prior = self._control.read_publication_state(candidate.repository_id)
            if (
                not isinstance(head, PendingRecoveryHead) or head.operation != "grant"
                or head.operation_digest != plan.digest() or head.predecessor != plan.predecessor
                or head.participants != (plan.effect.participant(),) or plan.effect.prior != before or plan.effect.revoked != after
                or prior != plan.prior_publication or plan.publication != candidate
                or head.prior_anchor.publication_digest != plan.prior_publication.payload_digest()
                or (head.prior_anchor.installation_id, head.prior_anchor.repository_id) != (candidate.installation_id, candidate.repository_id)
            ):
                raise StorageAdministrationError("denied: structured revocation lacks exact independent pending authority")
            return plan.digest()

        return self._publish_memory_plane_batch_in_fence(
            (prepared.replacement,), memory_store=memory_store, operation_binding=STRUCTURED_GRANT_REVOCATION_BINDING,
            preconditions=prepared.preconditions, authorization=prepared.authorization, authorize_structured_revocation=require_pending,
        )

    def _publish_recovered_native_recall_grants_in_fence(
        self, prepared: PreparedRecoveredNativeRecallGrants, *, memory_store: SqliteMemoryPlaneStore,
        custody: IndependentRecoveryCustody,
        authorize_candidate: Callable[[RuntimePublicationState], RecoveredNativeRecallGrantPublication],
    ) -> PublicationOutcome:
        from memorii.core.storage_administration.native_memory_recovery import NATIVE_RECALL_GRANT_PUBLICATION_BINDING
        from memorii.core.storage_administration.provider_authority_recovery import provider_authority_coordinate
        from memorii.core.storage_administration.recovery_authority import PendingRecoveryHead

        if type(memory_store) is not SqliteMemoryPlaneStore or memory_store.partition is not self.partition() or len(prepared.records) != 2:
            raise StorageAdministrationError("denied: recovered native recall requires its exact managed SQLite grant pair")
        fact, catalog = (provider_authority_coordinate(record) for record in prepared.records)
        if fact.terminally_revoked is not False or catalog.terminally_revoked is not False:
            raise StorageAdministrationError("denied: recovered native recall requires two active structured grants")
        if self._writer_enrollment is not None:
            self._writer_enrollment.require_enrolled("memory_plane_batch")

        def require_pending(candidate: RuntimePublicationState) -> str:
            plan = authorize_candidate(candidate)
            head = custody._read().payload
            prior = self._control.read_publication_state(candidate.repository_id)
            if (
                not isinstance(head, PendingRecoveryHead) or head.operation != "grant"
                or head.operation_digest != plan.digest() or head.predecessor != plan.predecessor
                or head.participants != plan.participants() or plan.issued != (fact, catalog)
                or prior != plan.prior_publication or plan.candidate != candidate
                or head.prior_anchor.publication_digest != plan.prior_publication.payload_digest()
                or (head.prior_anchor.installation_id, head.prior_anchor.repository_id)
                != (candidate.installation_id, candidate.repository_id)
            ):
                raise StorageAdministrationError("denied: native grant publication lacks its exact independent pending authority")
            return plan.digest()

        return self._publish_memory_plane_batch_in_fence(
            prepared.records, memory_store=memory_store, operation_binding=NATIVE_RECALL_GRANT_PUBLICATION_BINDING,
            preconditions=prepared.preconditions, authorization=prepared.authorization, authorize_recovered_native_grants=require_pending,
        )

    def _publish_recovered_native_processing_source_grant_in_fence(
        self, prepared: PreparedRecoveredNativeProcessingSourceGrant, *, memory_store: SqliteMemoryPlaneStore,
        custody: IndependentRecoveryCustody,
        authorize_candidate: Callable[[RuntimePublicationState], RecoveredNativeProcessingSourceGrantPublication],
    ) -> PublicationOutcome:
        from memorii.core.storage_administration.native_processing_source_recovery import (
            NATIVE_PROCESSING_SOURCE_GRANT_PUBLICATION_BINDING,
        )
        from memorii.core.storage_administration.provider_authority_recovery import provider_authority_coordinate
        from memorii.core.storage_administration.recovery_authority import PendingRecoveryHead

        if type(memory_store) is not SqliteMemoryPlaneStore or memory_store.partition is not self.partition():
            raise StorageAdministrationError("denied: native processing source grant requires its exact managed SQLite partition")
        source = provider_authority_coordinate(prepared.record)
        if source.terminally_revoked is not False:
            raise StorageAdministrationError("denied: native processing source grant must be active")
        if self._writer_enrollment is not None:
            self._writer_enrollment.require_enrolled("memory_plane_batch")

        def require_pending(candidate: RuntimePublicationState) -> str:
            plan = authorize_candidate(candidate)
            head = custody._read().payload
            prior = self._control.read_publication_state(candidate.repository_id)
            if (
                not isinstance(head, PendingRecoveryHead) or head.operation != "grant"
                or head.operation_digest != plan.digest() or head.predecessor != plan.predecessor
                or head.participants != (plan.participant(),) or plan.issued != source
                or prior != plan.prior_publication or plan.candidate != candidate
                or head.prior_anchor.publication_digest != plan.prior_publication.payload_digest()
                or (head.prior_anchor.installation_id, head.prior_anchor.repository_id)
                != (candidate.installation_id, candidate.repository_id)
            ):
                raise StorageAdministrationError("denied: source grant publication lacks its exact independent pending authority")
            return plan.digest()

        return self._publish_memory_plane_batch_in_fence(
            (prepared.record,), memory_store=memory_store, operation_binding=NATIVE_PROCESSING_SOURCE_GRANT_PUBLICATION_BINDING,
            preconditions=prepared.preconditions, authorization=prepared.authorization, authorize_recovered_native_grants=require_pending,
        )

    def _publish_memory_plane_batch_in_fence(
        self, records: tuple[CanonicalMemoryRecord, ...], *,
        memory_store: SqliteMemoryPlaneStore, operation_binding: str,
        expected_revision: int | None = None,
        expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
        validate_authority: Callable[[], None] | None = None,
        derived_semantic_index: SemanticIndexProjection | None = None,
        derived_ontology_index: OntologyIndexProjection | None = None,
        authorize_suppression: Callable[[RuntimePublicationState], str] | None = None,
        authorize_structured_revocation: Callable[[RuntimePublicationState], str] | None = None,
        authorize_recovered_native_grants: Callable[[RuntimePublicationState], str] | None = None,
        semantic_custody: LiveRecoveryAuthority | None = None,
    ) -> PublicationOutcome:
        # Mode re-checked under the fence: a writer that passed the
        # entry check before an owner flipped read_only cannot commit
        # across the barrier.
        from memorii.core.memory_evolution.writer_admission import (
            RecoveredNativeProcessingSourceGrantWriteAuthorization,
            RecoveredNativeRecallGrantWriteAuthorization,
        )

        fenced_state = self._require_operational()
        recovered_grant_authorization = isinstance(
            authorization, (RecoveredNativeRecallGrantWriteAuthorization, RecoveredNativeProcessingSourceGrantWriteAuthorization),
        )
        if recovered_grant_authorization != (authorize_recovered_native_grants is not None):
            raise StorageAdministrationError("denied: recovered native grant authorization requires its dedicated publisher")
        authorize_recovery = authorize_suppression or authorize_structured_revocation or authorize_recovered_native_grants
        if fenced_state.mode == "read_only" and operation_binding != "migrate" and authorize_recovery is None:
            raise InstallationQuarantinedError(
                "installation is read_only; data publication is denied"
            )
        registered = self._recovery_registered()
        if authorize_recovery is not None and (not registered or fenced_state.mode != "read_only"):
            raise InstallationQuarantinedError("recovery publication requires registered read-only maintenance")
        if operation_binding == "migrate":
            self.require_unregistered_recovery()
        resolution = self.resolve_pending_publication()
        if resolution.disposition == "quarantined":
            raise InstallationQuarantinedError("pending publication quarantined")
        finalized = self._control.read_publication_state(self._repository_id())
        if finalized is None:
            raise StorageAdministrationError("installation is not initialized")
        # Anchor the publisher on verified state: publication extends the
        # last signed tuple, never unverified rows (anti-laundering rule).
        self._verified_snapshot_locked()
        state = self._require_operational()
        ordinary = registered and authorize_recovery is None
        semantic_revocations = None
        if semantic_custody is not None:
            from memorii.core.storage_administration.semantic_publication import require_sealed_semantic_writer

            if not ordinary or validate_authority is None:
                raise StorageAdministrationError("denied: semantic publication requires registered active custody")
            semantic_revocations = semantic_custody.require_active_native_writer_in_fence(state, finalized)
            require_sealed_semantic_writer(
                semantic_custody, memory_store, records, authorization,
            )
        if validate_authority is not None:
            validate_authority()
        source_admission = (
            ordinary and semantic_custody is None and authorization is not None and validate_authority is not None
            and _is_ordinary_source_admission(memory_store, records, preconditions, authorization)
        )
        if source_admission:
            from memorii.core.storage_administration.replacement_restore import (
                load_replacement_activation_for_authority,
            )

            marker = load_replacement_activation_for_authority(
                self, installation_id=finalized.installation_id, repository_id=finalized.repository_id,
            )
            if marker is not None and marker.semantic_proof is not None:
                raise StorageAdministrationError("denied: recovered source admission requires its live semantic custody")
        if ordinary and (
            state.pending_epoch_increments or state.mode != "active" or type(memory_store) is not SqliteMemoryPlaneStore
            or (semantic_custody is None and (
                (authorization is not None and not source_admission) or transaction_precondition is not None
            ))
            or derived_semantic_index is not None or derived_ontology_index is not None
        ):
            raise StorageAdministrationError("denied: memory publication does not prove ordinary writes")
        partition = self.partition()
        with partition.manual_write_transaction() as handle:
            connection = handle.connection
            self._require_materialization_base(connection, finalized)
            if ordinary and not partition.uses_raw_memory_payloads(connection):
                raise StorageAdministrationError("denied: ordinary publication proof requires v8 verified materialization")
            inventory_before = None
            if semantic_custody is not None:
                from memorii.core.storage_administration.semantic_publication import (
                    require_primary_native_ledger_append,
                    require_semantic_data_members,
                )

                inventory_before = read_provider_authority_inventory(connection, partition)
                semantic_custody.require_provider_authority_inventory(inventory_before.digest())
                primary_native_append = require_primary_native_ledger_append(
                    connection, partition, records, store=memory_store, source=semantic_custody._primary_native_source.get(),
                )
                require_semantic_data_members(
                    connection, partition, records, revoked=semantic_revocations, primary_native_append=primary_native_append,
                )
            if registered and authorize_recovery is None:
                from memorii.core.memory_plane.semantic_control import (
                    SEMANTIC_CONTROL_SOURCE_KINDS,
                    is_semantic_control_record,
                )
                protected = PROVIDER_AUTHORITY_SOURCE_KINDS | {"semantic_ingestion_revocation_directive"}
                for record in records:
                    previous = connection.execute(
                        "SELECT source_kind FROM memory_current_records WHERE memory_id = ?",
                        (record.memory_id,),
                    ).fetchone()
                    prior_kind = None if previous is None else previous["source_kind"]
                    protected_id = record.memory_id.startswith((
                        "catalog-management:", "user-preference-delegation:", *_LEARNED_CATALOG_ID_PREFIXES,
                    ))
                    semantic_prior = prior_kind is not None and (
                        prior_kind in SEMANTIC_CONTROL_SOURCE_KINDS or prior_kind.startswith(("semantic_ingestion_", "semantic_projection_"))
                    )
                    ontology_control = record.source_kind.startswith("learned_ontology_") or (
                        prior_kind is not None and prior_kind.startswith("learned_ontology_")
                    )
                    if (protected_id or record.source_kind in protected or prior_kind in protected
                            or (semantic_custody is None and ontology_control)
                            or (semantic_custody is not None and prior_kind is not None and prior_kind != record.source_kind)
                            or (semantic_custody is None and not source_admission
                                and (semantic_prior or is_semantic_control_record(record)))):
                        raise StorageAdministrationError("unsupported_configuration: mutation requires independent recovery custody")
            with (
                self._capture_catalog_proof_inputs(connection, partition, finalized) as catalog_inputs,
                partition.capture_materialization(
                    connection, finalized.manifest_digest,
                    witness_catalogs=CATALOG_WITNESS_MATERIALIZATIONS if catalog_inputs is not None else frozenset(),
                ) as capture,
            ):
                memory_store.apply_batch_in_transaction(
                    connection,
                    records,
                    expected_revision=expected_revision,
                    expected_write_revision=expected_write_revision,
                    preconditions=preconditions,
                    authorization=authorization,
                    transaction_precondition=transaction_precondition,
                    verified_partition=True,
                    created_at=records[0].timestamp if authorize_recovery is not None else None,
                )
                if derived_semantic_index is not None:
                    index_write_revision, index_data_revision = (
                        partition.read_revision_state(connection)
                    )
                    partition.replace_derived_semantic_index(
                        connection,
                        derived_semantic_index,
                        write_revision=index_write_revision,
                        data_revision=index_data_revision,
                    )
                if derived_ontology_index is not None:
                    partition.replace_derived_ontology_index(
                        connection, derived_ontology_index
                    )
                if inventory_before is not None and inventory_before != read_provider_authority_inventory(connection, partition):
                    raise StorageAdministrationError("denied: ordinary semantic publication changed provider authority")
            forest = None if capture is None else capture.result
            stable_grant_epoch = authorize_structured_revocation is not None or authorize_recovered_native_grants is not None
            epoch = finalized.eligibility_epoch if stable_grant_epoch else self._effective_epoch(state)
            candidate = self._candidate_from_transaction(
                connection,
                generation_id=finalized.data_generation_id,
                epoch=epoch,
                manifest=None if forest is None else forest.manifest,
            )
            partition.write_publication_row(
                connection,
                ordinal=candidate.vector.partition_ordinal,
                position_kind="batch",
                position_sequence=_position_sequence(candidate),
                position_digest=_position_digest(candidate),
                tuple_digest=candidate.payload_digest(),
                generation_id=finalized.data_generation_id,
                vector_json=candidate.vector.model_dump_json(),
                manifest_digest=candidate.manifest_digest,
            )
            catalog_projection = self._write_catalog_publication_proof(
                connection, finalized, candidate, capture, catalog_inputs,
                inventory_digest=None if inventory_before is None else inventory_before.digest(),
                carry_inventory=ordinary,
            )
            intent_id = uuid.uuid4().hex if authorize_recovery is None else authorize_recovery(candidate)
            if authorize_recovery is not None and (len(intent_id) != 64 or any(char not in "0123456789abcdef" for char in intent_id)):
                raise StorageAdministrationError("denied: recovery publication lacks a bound custody digest")
            intent = RuntimePublicationIntent(
                intent_id=intent_id,
                repository_id=self._repository_id(),
                expected_old_discriminator=finalized.payload_digest(),
                candidate_state=candidate,
                operation_binding=operation_binding,
                authority_epoch=epoch,
                fence_token=finalized.vector.partition_ordinal + 1,
            )
            self._prepare_publication(intent, ordinary=ordinary)
            cookie = partition.verification_cookie(connection)
            handle.commit()
            # Partition readers must wait for the matching control state and terminal intent.
            self._commit_publication(intent, ordinary=ordinary)
            if forest is not None:
                partition.cache_manifest_accumulator(cookie, forest)
            self._verified_tuples = {candidate.payload_digest(): cookie}
            self._remember_catalog_projection(partition, cookie, candidate, catalog_projection)
        return PublicationOutcome(
            ordinal=candidate.vector.partition_ordinal,
            write_revision=candidate.vector.memory_write_revision,
            data_revision=candidate.vector.memory_data_revision,
            tuple_digest=candidate.payload_digest(),
        )

    @contextmanager
    def _capture_catalog_proof_inputs(
        self, connection: sqlite3.Connection, partition: PartitionDataRepository, finalized: RuntimePublicationState,
    ) -> Iterator[_CatalogProofInputs | None]:
        if not partition.uses_raw_memory_payloads(connection) or not has_catalog_selection_lookup(connection):
            yield None
            return
        cookie = partition.verification_cookie(connection)
        coordinate = (partition, cookie, finalized.payload_digest())
        cached = self._catalog_projection
        records = None
        if cached is not None and cached[:3] == coordinate:
            records = cached[3].records
            selected = cached[3].selected
        else:
            verify_catalog_selection_lookup(connection)
            selected = self._read_verified_catalog_projection(connection)
        with capture_catalog_selection_changes(connection) as changes:
            yield _CatalogProofInputs(records, selected, changes)

    @staticmethod
    def _read_verified_catalog_projection(connection: sqlite3.Connection) -> MaterializationAccumulator:
        return MaterializationAccumulator.from_sorted_digests(
            (selected_activation_witness_key(*row), materialization_witness_value(row))
            for row in iter_catalog_selection_rows(connection)
        )

    def _verify_and_seed_catalog_publication_proof(
        self, connection: sqlite3.Connection, partition: PartitionDataRepository, candidate: RuntimePublicationState,
        *, forest: MaterializationForest | None = None,
    ) -> bool:
        """Verify the staged image and seed its exact derived witness before data commit."""
        eligible = partition.uses_raw_memory_payloads(connection) and has_catalog_selection_lookup(connection)
        if eligible and forest is None:
            forest = partition.rebuild_manifest_accumulator(connection)
        if not self._matches_materialization(connection, candidate, partition=partition, rebuilt_forest=forest):
            return False
        if not eligible:
            return True
        if forest is None:
            raise InstallationIntegrityError("catalog proof seed requires the complete v8 materialization forest")
        discard_catalog_proof_store(connection)
        selected = self._read_verified_catalog_projection(connection)
        records = build_catalog_record_projection(dict(forest.trees)[CURRENT_RECORDS])
        publish_catalog_proof(
            connection, publication=candidate, forest=forest, current_records=records, selected_activations=selected,
            provider_inventory_digest=self._catalog_provider_inventory_digest(connection, partition),
            sign=lambda purpose, digest: self._signing.sign(self._signer_key_id, purpose, digest),
        )
        return True

    def _catalog_proof_needs_staged_rebuild(
        self, connection: sqlite3.Connection, publication: RuntimePublicationState,
    ) -> bool:
        catalogs = PartitionDataRepository.materialization_catalog_names(connection)
        try:
            proof = read_catalog_publication_proof(
                connection, publication=publication, expected_catalogs=catalogs,
                verify_signature=lambda purpose, digest, signature: self._signing.verify(
                    self._signer_key_id, purpose, digest, signature,
                ),
            )
        except sqlite3.DatabaseError:
            return True
        forest = rebuild_manifest(connection, catalogs)
        verify_catalog_selection_lookup(connection)
        if forest.manifest.digest() != publication.manifest_digest:
            raise InstallationIntegrityError("catalog repair requires the exact verified staging data")
        trees = dict(forest.trees)
        projection: dict[CatalogProofTree, MaterializationAccumulator] = {
            CURRENT_RECORDS: build_catalog_record_projection(trees[CURRENT_RECORDS]),
            PAYLOADS: trees[PAYLOADS],
            SELECTED_ACTIVATIONS: self._read_verified_catalog_projection(connection),
        }
        try:
            return not proof.matches_witness_store(projection)
        except sqlite3.DatabaseError:
            return True

    @staticmethod
    def _catalog_provider_inventory_digest(
        connection: sqlite3.Connection, partition: PartitionDataRepository,
    ) -> str | None:
        try:
            return read_provider_authority_inventory(connection, partition).digest()
        except (RecoveryAuthorityError, ValidationError):
            # A legacy or oversized inventory remains ineligible for scoped custody release.
            return None

    def _catalog_proof_predecessor(
        self, connection: sqlite3.Connection, finalized: RuntimePublicationState,
        trees: dict[str, MaterializationAccumulator], projection: _CatalogProjection,
    ) -> CatalogPublicationProof | None:
        try:
            predecessor = read_catalog_publication_proof(
                connection, publication=finalized, expected_catalogs=frozenset(trees),
                verify_signature=lambda purpose, digest, signature: self._signing.verify(
                    self._signer_key_id, purpose, digest, signature,
                ),
            )
        except sqlite3.DatabaseError:
            # A missing or invalid derived predecessor is rebuilt from the verified publisher state.
            return None
        proof_trees: tuple[tuple[CatalogProofTree, MaterializationAccumulator], ...] = (
            (CURRENT_RECORDS, projection.records), (PAYLOADS, trees[PAYLOADS]), (SELECTED_ACTIVATIONS, projection.selected),
        )
        for catalog, tree in proof_trees:
            root = predecessor.roots[catalog]
            if (
                root.root_digest != tree.root_digest or root.row_count != tree.row_count
                or root.catalog_digest != tree.catalog_digest(catalog)
            ):
                return None
        return predecessor

    def _write_catalog_publication_proof(
        self, connection: sqlite3.Connection, finalized: RuntimePublicationState, candidate: RuntimePublicationState,
        capture: MaterializationCapture | None, inputs: _CatalogProofInputs | None, *,
        inventory_digest: str | None = None, carry_inventory: bool,
    ) -> _CatalogProjection | None:
        if inputs is None:
            return None
        if capture is None or capture.result is None:
            raise InstallationIntegrityError("catalog proof requires verified v8 publication changes")
        try:
            has_catalog_publication_proof(connection)
        except sqlite3.DatabaseError:
            # Keep the canonical publication available for a verified staged repair.
            return None
        trees = dict(capture.base.trees)
        prior_records = inputs.records if inputs.records is not None else build_catalog_record_projection(trees[CURRENT_RECORDS])
        predecessor = self._catalog_proof_predecessor(
            connection, finalized, trees, _CatalogProjection(prior_records, inputs.selected),
        )
        records = MaterializationWitnessCapture(prior_records)
        raw_changes = capture.witness_deltas[CURRENT_RECORDS]
        for key in raw_changes.deleted_keys:
            records.delete(catalog_record_proof_key(key))
        for node in raw_changes.upserts:
            records.upsert_digest(catalog_record_proof_key(node.key), node.value_digest)
        selected = MaterializationWitnessCapture(inputs.selected)
        for key in inputs.changes.changed_keys:
            encoded = selected_activation_witness_key(*key)
            row = catalog_selection_row(connection, key)
            if row is not None:
                selected.upsert_digest(encoded, materialization_witness_value(row))
            elif selected.tree.lookup_digest(encoded) is not None:
                selected.delete(encoded)
        deltas: dict[CatalogProofTree, MaterializationWitnessDelta] | None = None
        if predecessor is not None:
            deltas = {
                CURRENT_RECORDS: records.delta(),
                PAYLOADS: capture.witness_deltas[PAYLOADS],
                SELECTED_ACTIVATIONS: selected.delta(),
            }
            if inventory_digest is None and carry_inventory:
                inventory_digest = predecessor.statement.provider_inventory_digest
        if inventory_digest is None:
            inventory_digest = self._catalog_provider_inventory_digest(connection, self.partition())
        publish_catalog_proof(
            connection, publication=candidate, forest=capture.result,
            current_records=records.tree, selected_activations=selected.tree,
            provider_inventory_digest=inventory_digest, deltas=deltas,
            sign=lambda purpose, digest: self._signing.sign(self._signer_key_id, purpose, digest),
        )
        return _CatalogProjection(records.tree, selected.tree)

    def _remember_catalog_projection(
        self, partition: PartitionDataRepository, cookie: VerificationCookie, candidate: RuntimePublicationState,
        projection: _CatalogProjection | None,
    ) -> None:
        self._catalog_projection = None if projection is None else (partition, cookie, candidate.payload_digest(), projection)

    def _prepare_publication(self, intent: RuntimePublicationIntent, *, ordinary: bool) -> None:
        position = self._control.next_journal_position()
        if ordinary:
            state = self._control_state()
            prior = self._control.read_publication_state(intent.repository_id)
            candidate = intent.candidate_state
            if (
                state.mode != "active" or state.pending_epoch_increments or state.eligibility_epoch != candidate.eligibility_epoch
                or prior is None or prior.payload_digest() != intent.expected_old_discriminator
                or not candidate.is_ordinary_successor_of(prior)
            ):
                raise StorageAdministrationError("denied: ordinary publication cannot change protected authority")
            try:
                self._control.require_ordinary_publication_room(next_revision=position[0])
            except ControlJournalChainError as exc:
                raise StorageAdministrationError("needs_reconciliation: ordinary publication requires a new maintenance seal") from exc
        self._control.write_intent(intent, self._journal_entry(
            operation="ordinary_publication_prepared" if ordinary else "publication_prepared",
            before_digest=intent.expected_old_discriminator,
            after_digest=intent.candidate_state.payload_digest(),
            position=position,
        ))

    def _finish_ordinary_publication(self, intent: RuntimePublicationIntent, *, committed: bool) -> None:
        self._control.finish_ordinary_publication(intent, self._journal_entry(
            operation="ordinary_publication_committed" if committed else "ordinary_publication_aborted",
            before_digest=intent.expected_old_discriminator,
            after_digest=intent.candidate_state.payload_digest(),
        ), committed=committed)

    def _commit_publication(self, intent: RuntimePublicationIntent, *, ordinary: bool) -> None:
        if ordinary:
            self._finish_ordinary_publication(intent, committed=True)
            return
        self._finalize_publication(intent.candidate_state)
        self._control.write_intent(
            intent.model_copy(update={"phase": "finalized"}),
            self._journal_entry(
                operation="publication_finalized",
                before_digest=intent.expected_old_discriminator,
                after_digest=intent.candidate_state.payload_digest(),
            ),
        )

    def resolve_pending_publication(self) -> Resolution:
        """Recover a prepared intent: exact-old aborts, exact-new finalizes."""
        self._require_replacement_activation()
        repository_id = self._repository_id()
        change = self._control.read_generation_change(repository_id)
        if change is not None and change.phase == "prepared":
            return self._recover_generation_change(change)
        intent = self._control.read_pending_intent(repository_id)
        if intent is None:
            return Resolution(disposition="clean", tuple_digest=None)
        ordinary = self._control.read_ordinary_prepare(intent) is not None
        partition = self.partition()
        candidate_digest = intent.candidate_state.payload_digest()
        self._partition_recovery.intent = intent
        try:
            with partition.transaction(write=False) as connection:
                row = partition.read_publication_row(connection)
                data_digest = None if row is None else str(row["tuple_digest"])
                if data_digest in (
                    candidate_digest, intent.expected_old_discriminator,
                ) and partition.supports_runtime_history(connection):
                    expected = (
                        intent.candidate_state if data_digest == candidate_digest
                        else self._control.read_publication_state(repository_id)
                    )
                    if (
                        row is None or expected is None
                        or expected.payload_digest() != data_digest
                        or not self._matches_signed_publication(row, expected)
                        or not self._matches_materialization(connection, expected)
                    ):
                        self._quarantine(intent)
                        return Resolution(disposition="quarantined", tuple_digest=data_digest)
        except _RecoveryPublicationMismatch as exc:
            self._quarantine(intent)
            return Resolution(disposition="quarantined", tuple_digest=exc.tuple_digest)
        finally:
            self._partition_recovery.intent = None
        if intent.operation_binding == "migrate" and data_digest is None:
            # Exact legacy state: adoption recorded, no tuple published.
            # Abort the marker intent and retain migration-only control so
            # the owner plan can resume; never quarantine this cut.
            self._abort_intent(intent)
            return Resolution(
                disposition="aborted_initialization", tuple_digest=None
            )
        if intent.expected_old_discriminator == _UNINITIALIZED:
            if data_digest is None:
                self._abort_intent(intent)
                return Resolution(
                    disposition="aborted_initialization", tuple_digest=None
                )
            if data_digest == candidate_digest:
                self._finalize_publication(intent.candidate_state)
                self._control.write_intent(
                    intent.model_copy(update={"phase": "finalized"}),
                    self._journal_entry(
                        operation="publication_finalized",
                        after_digest=candidate_digest,
                    ),
                )
                return Resolution(disposition="finalized", tuple_digest=candidate_digest)
        else:
            if data_digest == intent.expected_old_discriminator:
                if ordinary:
                    self._finish_ordinary_publication(intent, committed=False)
                else:
                    self._abort_intent(intent)
                return Resolution(disposition="aborted", tuple_digest=data_digest)
            if data_digest == candidate_digest:
                if ordinary:
                    self._finish_ordinary_publication(intent, committed=True)
                    return Resolution(disposition="finalized", tuple_digest=candidate_digest)
                self._finalize_publication(intent.candidate_state)
                self._control.write_intent(
                    intent.model_copy(update={"phase": "finalized"}),
                    self._journal_entry(
                        operation="publication_finalized",
                        after_digest=candidate_digest,
                    ),
                )
                return Resolution(disposition="finalized", tuple_digest=candidate_digest)
        self._quarantine(intent)
        return Resolution(disposition="quarantined", tuple_digest=data_digest)

    def _recover_generation_change(self, intent: InstallationGenerationChangeIntent) -> Resolution:
        """Resolve the cutover from its authenticated physical selector and exact SQLite tuple."""
        partition_root = self._root / "partition"
        old, new = intent.old_publication, intent.candidate_publication
        publication = None
        phase: Literal["aborted", "finalized", "quarantined"] = "quarantined"
        try:
            selector = read_partition_generation_selector(self._root / "control")
            if selector is None and not intent.old_named_selector:
                default_path = partition_root / "partition.sqlite3"
                if not partition_root.is_symlink() and not default_path.is_symlink():
                    publication, path = old, default_path
            elif selector is not None:
                if self._selector_matches(selector, new):
                    publication = new
                elif intent.old_named_selector and self._selector_matches(selector, old):
                    publication = old
                if publication is not None:
                    path = selected_partition_path(partition_root, publication.data_generation_id)
                    require_private_directory(partition_root / "generations")
            if publication is not None:
                require_private_directory(partition_root)
                with PartitionDataRepository(
                    path, require_existing=True, protected_storage_root=partition_root,
                ) as partition, partition.transaction(
                    write=False,
                ) as connection:
                    row = partition.read_publication_row(connection)
                    if (
                        row is not None and row["tuple_digest"] == publication.payload_digest()
                        and self._matches_signed_publication(row, publication)
                        and self._matches_materialization(connection, publication, partition=partition)
                    ):
                        phase = "aborted" if publication == old else "finalized"
        except PermissionError as exc:
            raise InstallationPermissionsError(
                "unsafe installation permissions; run memorii-operator repair-permissions"
            ) from exc
        except (OSError, ValueError, sqlite3.DatabaseError):
            # The selector or its chosen bytes did not authenticate either state.
            publication = None
        terminal = intent.model_copy(update={"phase": phase})
        self._control.write_generation_change(
            terminal,
            self._journal_entry(
                operation=f"generation_change_{phase}",
                before_digest=intent.binding_digest(),
                after_digest=terminal.binding_digest(),
            ),
        )
        selected_digest = None if publication is None or phase == "quarantined" else publication.payload_digest()
        return Resolution(disposition=phase, tuple_digest=selected_digest)

    def acquire_verified_snapshot(self) -> PartitionVerificationSnapshot:
        """Tier A plus Tier B verification of the released partition state.

        The whole verification (recovery resolution, control read, data read,
        manifest comparison) is linearized under the publication fence, so a
        concurrent publisher can never produce a torn old-control/new-data
        view; readers see one coherent finalized tuple.
        """
        with self._publication_fence():
            return self._verified_snapshot_locked()

    @contextmanager
    def verified_operation_context(
        self,
    ) -> Iterator[tuple[InstallationControlState, RuntimePublicationState]]:
        """Hold the publication fence through origin preparation or receipt release."""
        with self._publication_fence():
            self.resolve_pending_publication()
            state = self._require_operational()
            snapshot = self._verified_snapshot_locked()
            finalized = self._control.read_publication_state(self._repository_id())
            if finalized is None or finalized.payload_digest() != snapshot.tuple_digest:
                raise InstallationIntegrityError("verified operation tuple is missing")
            yield state, finalized

    def current_publication_in_fence(self) -> tuple[InstallationControlState, RuntimePublicationState]:
        """Read authority coordinates from a publication fence already held by the caller."""
        state = self._require_operational()
        finalized = self._control.read_publication_state(self._repository_id())
        if finalized is None:
            raise InstallationIntegrityError("current publication tuple is missing")
        return state, finalized

    @contextmanager
    def _verified_recovery_view(
        self, publication: RuntimePublicationState,
    ) -> Iterator[tuple[PartitionDataRepository, sqlite3.Connection]]:
        """Pin a signed SQLite view for a recovery owner holding the publication fence."""
        state = self._control_state()
        canonical = state.quarantined_reason is None and not self.mode_recovery_pending(state)
        if canonical:
            owner = nullcontext(self.partition())
        else:
            path, _ = self._active_partition_selection(recovery_publication=publication)
            owner = PartitionDataRepository(path, require_existing=True, protected_storage_root=self._root / "partition")
        with owner as partition, partition.transaction(write=False) as connection:
            cookie = partition.verification_cookie(connection)
            digest = publication.payload_digest()
            row = partition.read_publication_row(connection)
            already_verified = canonical and self._verified_tuples.get(digest) == cookie
            if (
                row is None or row["tuple_digest"] != digest or not self._matches_signed_publication(row, publication)
                or not already_verified and not self._matches_materialization(
                    connection, publication, partition=partition, cookie=cookie,
                )
            ):
                raise InstallationIntegrityError("recovery publication is unverified")
            yield partition, connection
            if partition.verification_cookie(connection) != cookie:
                raise InstallationIntegrityError("publication changed during recovery verification")
            if (
                canonical and not already_verified and self._partition is partition
                and self._control.read_publication_state(publication.repository_id) == publication
                and self._control.read_pending_intent(publication.repository_id) is None
            ):
                self._verified_tuples = {digest: cookie}

    def require_unregistered_recovery(self) -> None:
        """Deny mutations outside the registered independent recovery owners."""
        if self._recovery_registered():
            raise StorageAdministrationError("unsupported_configuration: mutation requires independent recovery custody")

    def bind_unregistered_provider_lifetime(self) -> None:
        """Retain a shared lease before exposing this administration service to a provider."""
        from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease

        if self._provider_lifetime is None:
            with ExitStack() as lifetime:
                lifetime.enter_context(provider_lifetime_lease(self._root))
                self.require_unregistered_recovery()
                self._provider_lifetime = lifetime.pop_all()

    def _recovery_registered(self) -> bool:
        try:
            return self._control.read_recovery_registration() is not None
        except (ControlJournalChainError, sqlite3.DatabaseError) as exc:
            raise InstallationIntegrityError("installation recovery registration is invalid") from exc

    @contextmanager
    def publication_release_context(
        self, *, blocking: bool = False, deadline: float | None = None,
    ) -> Iterator[tuple[InstallationControlState, RuntimePublicationState]]:
        """Pin current authority for one nonblocking release of already verified bytes."""
        control_budget = nullcontext() if deadline is None else self._control.bounded_transactions(deadline)
        with self._publication_fence(blocking=blocking), control_budget:
            state, finalized = self.current_publication_in_fence()
            change = self._control.read_generation_change(finalized.repository_id)
            if (
                (change is not None and change.phase == "prepared")
                or self._control.read_pending_intent(finalized.repository_id) is not None
            ):
                raise StorageAdministrationError("publication recovery must finish before release")
            yield state, finalized

    def sign_operation_origin(self, coordinate: OperationOriginCoordinate) -> OperationOrigin:
        """Sign a resolved operation coordinate using the installation key owner."""
        return OperationOrigin(
            coordinate=coordinate,
            signature=self._signing.sign(
                self._signer_key_id,
                OPERATION_ORIGIN_SIGNATURE_PURPOSE,
                coordinate.signing_digest(),
            ),
        )

    def verify_operation_origin(self, proof: OperationOrigin) -> bool:
        """Authenticate origin with the configured installation key and purpose."""
        try:
            return self._signing.verify(
                self._signer_key_id,
                OPERATION_ORIGIN_SIGNATURE_PURPOSE,
                proof.coordinate.signing_digest(),
                proof.signature,
            )
        except (PermissionError, ValueError):
            return False

    def _verified_snapshot_locked(self) -> PartitionVerificationSnapshot:
        repository_id = self._repository_id()
        resolution = self.resolve_pending_publication()
        if resolution.disposition == "quarantined":
            raise InstallationQuarantinedError("pending publication quarantined")
        state = self._require_operational()
        finalized = self._control.read_publication_state(repository_id)
        if finalized is None:
            raise StorageAdministrationError("installation is not initialized")
        if finalized.eligibility_epoch != state.eligibility_epoch:
            raise InstallationIntegrityError(
                "finalized tuple epoch does not match control state"
            )
        partition = self.partition()
        manifest_mismatch = False
        with partition.transaction(write=False) as connection:
            cookie = partition.verification_cookie(connection)
            row = partition.read_publication_row(connection)
            if row is None or str(row["tuple_digest"]) != finalized.payload_digest():
                raise InstallationIntegrityError(
                    "partition data does not match the finalized control tuple"
                )
            if partition.supports_runtime_history(connection) and not self._matches_signed_publication(
                row, finalized,
            ):
                raise InstallationIntegrityError("partition metadata does not match the signed publication")
            if self._verified_tuples.get(finalized.payload_digest()) != cookie:
                manifest_mismatch = not self._matches_materialization(connection, finalized, cookie=cookie)
        if manifest_mismatch:
            self._quarantine_manifest_mismatch(finalized)
            raise InstallationIntegrityError(
                "materialization manifest does not match the signed tuple"
            )
        self._verified_tuples = {finalized.payload_digest(): cookie}
        return PartitionVerificationSnapshot(
            tuple_digest=finalized.payload_digest(),
            ordinal=finalized.vector.partition_ordinal,
            manifest_digest=finalized.manifest_digest,
            vector=finalized.vector,
        )

    def _matches_signed_publication(self, row: sqlite3.Row, finalized: RuntimePublicationState) -> bool:
        try:
            return (
                row["generation_id"] == finalized.data_generation_id
                and row["position_kind"] == finalized.position.kind
                and row["position_sequence"] == _position_sequence(finalized)
                and row["position_digest"] == _position_digest(finalized)
                and row["ordinal"] == finalized.vector.partition_ordinal
                and row["manifest_digest"] == finalized.manifest_digest
                and PartitionRevisionVector.model_validate_json(row["vector_json"]) == finalized.vector
                and self._signing.verify(
                    self._signer_key_id, RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
                    finalized.payload_digest(), finalized.signature,
                )
            )
        except (PermissionError, ValidationError):
            return False

    def _matches_materialization(
        self, connection: sqlite3.Connection, finalized: RuntimePublicationState,
        *, partition: PartitionDataRepository | None = None, cookie: VerificationCookie | None = None,
        rebuilt_forest: MaterializationForest | None = None,
    ) -> bool:
        try:
            if partition is None:
                partition = self.partition()
            if partition.supports_runtime_history(connection) and partition.read_revision_state(connection) != (
                finalized.vector.memory_write_revision, finalized.vector.memory_data_revision,
            ):
                return False
            forest = partition.rebuild_manifest_accumulator(connection) if rebuilt_forest is None else rebuilt_forest
            manifest = (
                forest.manifest if forest is not None else RuntimeMaterializationManifest(
                    catalogs=partition.compute_materialization_manifest(connection),
                )
            )
            if manifest.digest() != finalized.manifest_digest:
                return False
            verify_runtime_history(
                connection,
                finalized=finalized,
                verify=lambda purpose, digest, signature: self._signing.verify(
                    self._signer_key_id, purpose, digest, signature,
                ),
                checkpoint_signer_key_id=self._signer_key_id,
                checkpoint_signer_fingerprint=(
                    self._signing.public_key_fingerprint(self._signer_key_id)
                    if finalized.checkpoint_digest is not None else None
                ),
            )
            if cookie is not None:
                if cookie != partition.verification_cookie(connection):
                    return False
                if forest is not None:
                    partition.cache_manifest_accumulator(cookie, forest)
        except (PermissionError, RuntimeJournalError, ValueError, sqlite3.DatabaseError):
            return False
        return True

    def _require_materialization_base(
        self, connection: sqlite3.Connection, finalized: RuntimePublicationState,
    ) -> None:
        """Bind the protected write-side cache inside the SQLite write lock."""
        partition = self.partition()
        row = partition.read_publication_row(connection)
        if (
            row is None or row["tuple_digest"] != finalized.payload_digest()
            or (partition.supports_runtime_history(connection) and not self._matches_signed_publication(row, finalized))
        ):
            raise InstallationIntegrityError("partition pre-state does not match the finalized control tuple")
        cookie = partition.verification_cookie(connection)
        cache_matches = (
            self._verified_tuples.get(finalized.payload_digest()) == cookie
            and partition.has_verified_manifest_base(connection, finalized.manifest_digest)
        )
        if not cache_matches and not self._matches_materialization(connection, finalized, cookie=cookie):
            raise InstallationIntegrityError("materialization base changed before publication")

    # --- internal ------------------------------------------------------

    @contextmanager
    def _publication_fence(self, *, blocking: bool = True):
        with locked_file(self._root / ".publication.lock", exclusive=True, private=True, blocking=blocking):
            yield

    def _ensure_signing_key(self) -> str:
        if not self._signing.has_key(self._signer_key_id):
            self._signing.create_key(self._signer_key_id)
        return self._signing.public_key_fingerprint(self._signer_key_id)

    def _sign_state(self, unsigned: RuntimePublicationState) -> RuntimePublicationState:
        signature = self._signing.sign(
            self._signer_key_id,
            RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
            unsigned.payload_digest(),
        )
        return unsigned.model_copy(update={"signature": signature})

    def _candidate_from_transaction(
        self,
        connection: sqlite3.Connection,
        *,
        generation_id: str,
        epoch: int,
        manifest: RuntimeMaterializationManifest | None = None,
    ) -> RuntimePublicationState:
        partition = self.partition()
        row = partition.read_publication_row(connection)
        prior_ordinal = 0 if row is None else int(row["ordinal"])
        if manifest is None:
            manifest = RuntimeMaterializationManifest(catalogs=partition.compute_materialization_manifest(connection))
        write_revision, data_revision = partition.read_revision_state(connection)
        state = self._control_state()
        previous = self._control.read_publication_state(self._repository_id()) if row is not None else None
        vector = PartitionRevisionVector(
            partition_ordinal=prior_ordinal + 1,
            runtime_position=GenesisPosition() if previous is None else previous.vector.runtime_position,
            memory_write_revision=write_revision,
            memory_data_revision=data_revision,
            semantic_position=GenesisPosition() if previous is None else previous.vector.semantic_position,
            ontology_pointer_digest=(
                empty_pointer_set_digest() if previous is None else previous.vector.ontology_pointer_digest
            ),
        )
        trust_digest = self._trust_registry_digest()
        unsigned = RuntimePublicationState(
            installation_id=state.installation_id,
            repository_id=self._repository_id(),
            data_generation_id=generation_id,
            position=BatchPosition(
                sequence=prior_ordinal + 1, digest=manifest.digest()
            ),
            manifest_digest=manifest.digest(),
            trust_registry_digest=trust_digest,
            eligibility_epoch=epoch,
            vector=vector,
            runtime_history_ancestry=() if previous is None else previous.runtime_history_ancestry,
            checkpoint_digest=(
                previous.checkpoint_digest if previous is not None and previous.trust_registry_digest == trust_digest else None
            ),
            signature="0" * 64,
        )
        return self._sign_state(unsigned)

    def _finalize_publication(self, candidate: RuntimePublicationState) -> None:
        state = self._control_state()
        consumed = candidate.eligibility_epoch - state.eligibility_epoch
        if consumed > 0:
            # The tuple rode pending epoch increments (a barrier-gated
            # revocation): advance the base epoch and decrement the pending
            # counter in the SAME control transaction that writes the tuple,
            # so Tier A equality between tuple and control state never
            # diverges — including across a crash at this exact cut.
            if consumed > state.pending_epoch_increments:
                raise InstallationIntegrityError(
                    "finalized tuple epoch exceeds the recorded pending increments"
                )
            self._control.write_finalized_publication(
                self._repository_id(),
                candidate,
                state.model_copy(
                    update={
                        "control_revision": state.control_revision + 1,
                        "eligibility_epoch": candidate.eligibility_epoch,
                        "pending_epoch_increments": (
                            state.pending_epoch_increments - consumed
                        ),
                    }
                ),
                self._journal_entry(
                    operation="publication_finalized",
                    after_digest=candidate.payload_digest(),
                ),
            )
            return
        self._control.write_publication_state(
            self._repository_id(),
            candidate,
            self._journal_entry(
                operation="publication_finalized",
                after_digest=candidate.payload_digest(),
            ),
        )

    def _abort_intent(self, intent: RuntimePublicationIntent) -> None:
        before = (
            intent.expected_old_discriminator
            if intent.expected_old_discriminator != _UNINITIALIZED
            else None
        )
        self._control.write_intent(
            intent.model_copy(update={"phase": "aborted"}),
            self._journal_entry(
                operation="publication_aborted", before_digest=before
            ),
        )

    def _quarantine(self, intent: RuntimePublicationIntent) -> None:
        reason = "prepared publication intent does not match old or new data state"
        # Quarantine state first: if the process dies between the two control
        # writes, the installation is already fail-closed; the intent record
        # merely documents the decision.
        self._quarantine_state(reason)
        self._control.write_intent(
            intent.model_copy(update={"phase": "quarantined"}),
            self._journal_entry(operation="publication_quarantined"),
        )

    def _quarantine_manifest_mismatch(
        self, finalized: RuntimePublicationState
    ) -> None:
        reason = "partition rows do not match the signed materialization manifest"
        self._quarantine_state(reason, before_digest=finalized.payload_digest())

    def _quarantine_state(self, reason: str, *, before_digest: str | None = None) -> None:
        state = self._control_state()
        self._control.write_control_state(
            state.model_copy(
                update={
                    "control_revision": state.control_revision + 1,
                    "quarantined_reason": reason,
                }
            ),
            self._journal_entry(
                operation="publication_quarantined",
                before_digest=before_digest,
                after_digest=canonical_json_digest({"reason": reason}),
            ),
        )

    def _journal_entry(
        self,
        *,
        operation: str,
        before_digest: str | None = None,
        after_digest: str | None = None,
        position: tuple[int, str] | None = None,
    ) -> InstallationControlJournalEntry:
        revision, prior_digest = self._control.next_journal_position() if position is None else position
        unsigned = InstallationControlJournalEntry(
            revision=revision,
            prior_digest=prior_digest,
            operation=operation,  # type: ignore[arg-type]
            before_digest=before_digest,
            after_digest=after_digest,
            entry_digest="0" * 64,
            signer_key_id=self._signer_key_id,
            signature="0",
        )
        entry_digest = canonical_json_digest(unsigned.unsigned_payload())
        signature = self._signing.sign(
            self._signer_key_id,
            RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE,
            entry_digest,
        )
        return unsigned.model_copy(
            update={"entry_digest": entry_digest, "signature": signature}
        )

    def _trust_registry_digest(self, *, control: ControlDatabase | None = None) -> str:
        entries: Sequence[TrustRegistryEntry] = (self._control if control is None else control).list_trust_entries()
        if not entries:
            return empty_pointer_set_digest()
        return canonical_json_digest(
            {"entries": [entry.model_dump_json() for entry in entries]}
        )

    def _verify_journal_signature(
        self, key_id: str, purpose: str, message: str, signature: str
    ) -> bool:
        try:
            return self._signing.verify(key_id, purpose, message, signature)
        except (PermissionError, ValueError):
            return False


def _position_sequence(candidate: RuntimePublicationState) -> int | None:
    if isinstance(candidate.position, BatchPosition):
        return candidate.position.sequence
    return None


def _is_ordinary_source_admission(
    store: SqliteMemoryPlaneStore, records: tuple[CanonicalMemoryRecord, ...],
    preconditions: tuple[MemoryPlanePrecondition, ...], authorization: MemoryPlaneWriteAuthorization,
) -> bool:
    from memorii.core.memory_evolution.admission import source_admission_index_record_id
    from memorii.core.memory_evolution.atomic_store import source_retention_seal_member_id
    from memorii.core.memory_evolution.writer_admission import (
        SemanticGovernedWritePolicy,
        SemanticWriterWriteAuthorization,
        writer_admission_memory_id,
    )

    if (
        not isinstance(authorization, SemanticWriterWriteAuthorization)
        or not isinstance(store._governed_write_policy, SemanticGovernedWritePolicy)
        or authorization.lease_expires_at is not None
    ):
        return False
    by_kind = {record.source_kind: record for record in records}
    source_kinds = frozenset(by_kind)
    record_ids = frozenset(record.memory_id for record in records)
    if not (
        source_kinds in (_ORDINARY_SOURCE_ADMISSION_KINDS, _ORDINARY_SOURCE_ADMISSION_KINDS | {_SOURCE_RETENTION_ATTESTATION_KIND})
        and len(records) == len(record_ids) == len(source_kinds)
        and len(preconditions) == len(records) + 1
        and frozenset(item.memory_id for item in preconditions if isinstance(item, RecordAbsentPrecondition)) == record_ids
        and any(isinstance(item, RecordDigestPrecondition) and item.memory_id == writer_admission_memory_id() for item in preconditions)
    ):
        return False
    source = by_kind["semantic_ingestion_source"]
    index = by_kind["semantic_ingestion_admission_index"]
    delivery_digest = index.content.get("delivery_key_digest")
    if (
        not isinstance(delivery_digest, str) or len(delivery_digest) != 64
        or any(char not in "0123456789abcdef" for char in delivery_digest)
        or source.memory_id != f"semantic_ingestion:source:{delivery_digest}"
        or index.memory_id != source_admission_index_record_id(delivery_digest)
        or by_kind["semantic_ingestion_profile_outcome"].content.get("kind") != "disabled"
    ):
        return False
    seal = by_kind.get(_SOURCE_RETENTION_ATTESTATION_KIND)
    return (
        (seal is None or seal.memory_id == source_retention_seal_member_id(delivery_digest))
        and all(by_kind[f"semantic_ingestion_profile_{kind}"].memory_id == f"{index.memory_id}:{kind}"
                for kind in ("selection", "verification", "outcome"))
    )


def _position_digest(candidate: RuntimePublicationState) -> str:
    if isinstance(candidate.position, BatchPosition):
        return candidate.position.digest
    return empty_chain_commitment()


__all__ = [
    "InitializationNotPossibleError",
    "InitializationReceipt",
    "InstallationIntegrityError",
    "InstallationQuarantinedError",
    "PartitionVerificationSnapshot",
    "PublicationOutcome",
    "Resolution",
    "StorageAdministrationError",
    "StorageAdministrationService",
]
