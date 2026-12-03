"""Fail-closed factory for managed persistent partitions.

Composes the verified installation control authority with the shared SQLite
partition and its memory-plane view. Managed startup never guesses: an
uninitialized root refuses with an explicit reason, a recognized-but-
unmigrated legacy layout reports migration-required (never creating a fresh
database beside old memory, whatever the spelling), and mixed or unknown
layouts are unsupported configurations. No JSONL or in-memory fallback
exists on managed roots.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.query import DEFAULT_CURSOR_LIFETIME, MemoryPlanePage, MemoryPlaneQuery
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.memory_plane.store import (
    CatalogMetadataSnapshot,
    CheckpointSignatureAuthority,
    GovernedWritePolicy,
    JsonlMemoryPlaneStore,
    MemoryPlanePrecondition,
    MemoryPlaneTimedWriteSnapshot,
    MemoryPlaneWriteAuthorization,
)
from memorii.core.storage_administration.catalog_release import (
    CATALOG_RELEASE_SECONDS,
    catalog_publication_view_in_fence,
)
from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityServingGate, RevokedIdentityView
from memorii.core.storage_administration.service import (
    StorageAdministrationError,
    StorageAdministrationService,
)
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.catalog_publication_proof import CatalogPublicationProof

if TYPE_CHECKING:
    from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
    from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority

_CONTROL_DATABASE = Path("control") / "control.sqlite3"
_PARTITION_DATABASE = Path("partition") / "partition.sqlite3"

# Closed legacy layout inventory: exactly the directory conventions current
# composition roots produce. The hyphen and underscore spellings are distinct
# layouts; neither is assumed from the other.
_LEGACY_LAYOUTS = (
    ("hermes-host-memory-plane", "memory-plane"),
    ("filesystem-bundle-memory-plane", "memory_plane"),
)
_LEGACY_PLANE_MARKER = "memory_records.jsonl"


class ManagedPartitionError(RuntimeError):
    """Managed partition startup refused; the detail carries the reason."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class PublishedMemoryPlaneStore:
    """Repository-scoped memory-plane view whose every write is published.

    Domain owners receive this view on managed roots: conditional and
    unconditional writes commit through the signed publication protocol
    (intent, atomic data commit, finalize), while reads and authority claims
    delegate to the shared partition store. Durable mode admits no
    independent append path that could leave rows outside the signed
    materialization manifest.
    """

    def __init__(
        self,
        administration: StorageAdministrationService,
        inner: SqliteMemoryPlaneStore,
        *,
        validate_authority: Callable[[], None] | None = None,
        semantic_custody: LiveRecoveryAuthority | None = None,
    ) -> None:
        self._administration = administration
        self._inner = inner
        self._validate_authority = validate_authority
        self._semantic_custody = semantic_custody
        self._active_catalog_proof: ContextVar[tuple[int, CatalogPublicationProof] | None] = ContextVar(
            "active_catalog_proof", default=None,
        )

    @property
    def durable(self) -> bool:
        return True

    def load_or_create_protected_secret(self, *, purpose: str, length: int) -> bytes:
        return self._inner.load_or_create_protected_secret(purpose=purpose, length=length)

    def _claim_semantic_checkpoint_signature_authority(
        self, *, owner: object, existing_only: bool = False, recovery_id: str | None = None,
    ) -> CheckpointSignatureAuthority:
        if recovery_id is None:
            return self._inner._claim_semantic_checkpoint_signature_authority(owner=owner, existing_only=existing_only)
        return self._inner._claim_semantic_checkpoint_signature_authority(
            owner=owner, existing_only=existing_only, recovery_id=recovery_id,
        )

    def install_governed_write_policy(self, policy: GovernedWritePolicy) -> None:
        self._inner.install_governed_write_policy(policy)

    def bind_active_semantic_runtime(self, atomic_store: SemanticIngestionAtomicStore) -> None:
        """Bind this store's canonical writer to the verified replacement."""
        recovery = self._semantic_custody
        if recovery is None or atomic_store._memory_plane._records is not self:
            raise ManagedPartitionError("unsupported_configuration", "semantic recovery authority is unavailable")
        context = recovery.recovered_semantic_context
        with (
            recovery.semantic_write_lease(),
            self._administration.publication_release_context(blocking=True) as (state, publication),
        ):
            recovery.require_active_semantic_in_fence(state, publication)
            atomic_store.bind_recovered_observation_runtime(
                prefix=context.prefix, governance=context.governance, recovery_id=recovery.recovered_plan_digest,
            )

    def prepare_active_native_source(
        self, atomic_store: SemanticIngestionAtomicStore,
    ) -> tuple[SemanticWriterCommitBinding, str]:
        """Resolve the Step-1 writer and the current graph revision from custody."""
        from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, semantic_event_batch_record_id
        from memorii.core.semantic_ingestion.event_replay import decode_semantic_memory_event_batch

        recovery = self._semantic_custody
        if recovery is None or atomic_store._memory_plane._records is not self:
            raise ManagedPartitionError("unsupported_configuration", "semantic recovery authority is unavailable")
        governance = recovery.recovered_semantic_context.governance
        binding = governance.writer
        with (
            recovery.semantic_write_lease(),
            self._administration.publication_release_context(blocking=True) as (state, publication),
        ):
            recovery.require_active_semantic_in_fence(state, publication)
            with self._administration._verified_recovery_view(publication) as (partition, connection):
                # Batch IDs encode a zero-padded sequence in lexical order.
                row = partition.read_last_current_record_row(
                    connection, first_id=semantic_event_batch_record_id(1), last_id=semantic_event_batch_record_id(10**20 - 1),
                )
            atomic_store.bind_recovered_native_source_writer(binding)
        if row is None:
            raise PreplanningStoreError("recovered semantic event watermark is absent")
        try:
            record = CanonicalMemoryRecord.model_validate_json(row["record_json"])
            batch = decode_semantic_memory_event_batch(
                bytes.fromhex(record.content["canonical_hex"]), registry_history=atomic_store._event_schema_registry_history,
            )
            if (
                record.memory_id != row["memory_id"] or record.memory_id != semantic_event_batch_record_id(batch.log_position.sequence)
                or record.source_kind != "semantic_ingestion_event_batch"
                or record.content.get("event_batch_digest") != batch.source_event_batch_digest
                or batch.repository_id != governance.boundary.prior_head.repository_id
            ):
                raise ValueError("semantic event batch coordinate is invalid")
        except (KeyError, TypeError, ValueError) as exc:
            raise PreplanningStoreError("recovered semantic event watermark is invalid") from exc
        return binding, batch.events[-1].payload.graph_revision_after

    def stage_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None:
        self.write_records((record,), authorization=authorization)

    def upsert_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None:
        self.write_records((record,), authorization=authorization)

    def write_records(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> int:
        return self._administration.publish_memory_plane_batch(
            records,
            store=self._inner,
            expected_revision=None,
            authorization=authorization,
            validate_authority=self._validate_authority,
            semantic_custody=self._semantic_authority(authorization),
        ).data_revision

    def apply_batch(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        expected_revision: int | None,
        expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
    ) -> int:
        return self._administration.publish_memory_plane_batch(
            records,
            store=self._inner,
            expected_revision=expected_revision,
            expected_write_revision=expected_write_revision,
            preconditions=preconditions,
            authorization=authorization,
            transaction_precondition=transaction_precondition,
            validate_authority=self._validate_authority,
            semantic_custody=self._semantic_authority(authorization),
        ).data_revision

    def _semantic_authority(self, authorization: MemoryPlaneWriteAuthorization | None) -> LiveRecoveryAuthority | None:
        if self._semantic_custody is None or authorization is None:
            return None
        from memorii.core.memory_evolution.writer_admission import SemanticWriterWriteAuthorization

        return self._semantic_custody if type(authorization) is SemanticWriterWriteAuthorization else None

    def revision(self) -> int:
        return self._inner.revision()

    def read_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        return self._inner.read_snapshot()

    def read_snapshot_linearized(
        self,
        callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        return self._inner.read_snapshot_linearized(callback)

    def read_exact_catalog_snapshot(
        self, callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        with self._administration.verified_operation_context() as (_, finalized):
            return self._inner.read_snapshot_linearized(callback, signed_manifest_digest=finalized.manifest_digest)

    def read_verified_write_snapshot_linearized(
        self, callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        """Release only a full snapshot bound to the signed publication."""
        with self._administration.verified_operation_context() as (_, finalized):
            return self._inner.read_verified_write_snapshot_linearized(
                callback, signed_manifest_digest=finalized.manifest_digest,
            )

    def read_catalog_metadata_linearized(
        self, callback: Callable[[int, CatalogMetadataSnapshot], object],
    ) -> object:
        if self._semantic_custody is not None:
            active = self._active_catalog_proof.get()
            if active is None:
                raise ManagedPartitionError("unavailable", "recovered catalog release authority is missing")
            revision, proof = active
            return self._inner.read_authenticated_catalog_metadata(proof, revision, callback)
        deadline = monotonic() + CATALOG_RELEASE_SECONDS
        with (
            self._administration.publication_release_context(deadline=deadline) as (state, finalized),
            catalog_publication_view_in_fence(
                self._administration, self._inner.partition, state, finalized, deadline=deadline,
            ) as proof,
        ):
            if proof is not None:
                return self._inner.read_authenticated_catalog_metadata(proof, finalized.vector.memory_data_revision, callback)
        with self._administration.verified_operation_context() as (_, finalized):
            return self._inner.read_verified_catalog_metadata(callback, signed_manifest_digest=finalized.manifest_digest)

    @contextmanager
    def recovered_catalog_release(self, *, validate_scope: Callable[[RevokedIdentityView], None]) -> Iterator[None]:
        """Keep the recovered caller and catalog snapshot under the same release fence."""
        recovery = self._semantic_custody
        if recovery is None or self._active_catalog_proof.get() is not None:
            raise StorageAdministrationError("unavailable: recovered catalog release authority is missing")
        with recovery.active_catalog_release(self._inner.partition, validate_scope=validate_scope) as active:
            token = self._active_catalog_proof.set(active)
            try:
                yield
            finally:
                self._active_catalog_proof.reset(token)

    def read_write_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        return self._inner.read_write_snapshot()

    def read_retained_write_snapshot(self, *, write_revision: int) -> tuple[CanonicalMemoryRecord, ...]:
        return self._inner.read_retained_write_snapshot(write_revision=write_revision)

    def read_timed_write_snapshot(
        self, *, now: Callable[[], datetime]
    ) -> MemoryPlaneTimedWriteSnapshot:
        return self._inner.read_timed_write_snapshot(now=now)

    def get_record(self, memory_id: str) -> CanonicalMemoryRecord | None:
        return self._inner.get_record(memory_id)

    def list_records(
        self,
        *,
        status: CommitStatus | None = None,
        domains: list[MemoryDomain] | None = None,
        source_kind: str | None = None,
    ) -> list[CanonicalMemoryRecord]:
        return self._inner.list_records(
            status=status,
            domains=domains,
            source_kind=source_kind,
        )

    def query_records(
        self, query: MemoryPlaneQuery, *, cursor: str | None = None,
        now: Callable[[], datetime] | None = None, cursor_lifetime: timedelta = DEFAULT_CURSOR_LIFETIME,
        revoked_view: RevokedIdentityServingGate | None = None,
    ) -> MemoryPlanePage:
        return self._inner.query_records(
            query, cursor=cursor, now=now, cursor_lifetime=cursor_lifetime, revoked_view=revoked_view,
        )


def detect_legacy_memory_plane_layouts(root: str | Path) -> tuple[str, ...]:
    """Return the recognized legacy layouts present under ``root``."""
    base = Path(root)
    layouts: list[str] = []
    for layout_name, directory in _LEGACY_LAYOUTS:
        plane_directory = base / directory
        if (plane_directory / _LEGACY_PLANE_MARKER).exists():
            layouts.append(layout_name)
    if (base / _LEGACY_PLANE_MARKER).exists():
        layouts.append("direct-memory-plane-directory")
    return tuple(layouts)


def legacy_layout_directory(layout: str) -> Path:
    """Directory name of a recognized legacy layout (``.`` for direct roots)."""
    if layout == "direct-memory-plane-directory":
        return Path(".")
    for layout_name, directory in _LEGACY_LAYOUTS:
        if layout_name == layout:
            return Path(directory)
    raise ManagedPartitionError(
        "unsupported_configuration", f"unknown legacy layout: {layout}"
    )


class PersistentMemorySelection:
    """Selected persistent memory plane with its owning administration."""

    def __init__(
        self,
        administration: StorageAdministrationService | None,
        memory_plane: MemoryPlaneService,
    ) -> None:
        self.administration = administration
        self.memory_plane = memory_plane

    @property
    def managed(self) -> bool:
        return self.administration is not None


def select_persistent_memory_plane(
    storage_root: str | Path,
    *,
    allow_legacy_bootstrap: bool = False,
) -> PersistentMemorySelection:
    """Select the persistent memory plane for a storage root.

    Managed roots (an initialized control authority) serve the verified
    published partition. Legacy roots (a recognized pre-cutover JSONL plane
    and no control authority) serve their legacy plane until governed
    migration. Roots holding both, an orphan partition, or neither are
    refused — a persistent path never guesses and never creates an ephemeral
    store. ``allow_legacy_bootstrap`` preserves the pre-cutover behavior of
    composition roots that historically created a fresh legacy plane on an
    empty root; managed selection is unaffected by it.
    """
    root = Path(storage_root)
    managed = (root / _CONTROL_DATABASE).exists()
    layouts = detect_legacy_memory_plane_layouts(root)
    # A completed migration owns the root and preserves the legacy input
    # untouched; serving continues from the verified partition. Control
    # without a finalized migrated generation alongside a legacy plane is
    # ambiguous and refused until adoption completes.
    if managed and layouts and not _managed_generation_is_finalized(root):
        raise ManagedPartitionError(
            "unsupported_configuration",
            "managed control authority and legacy memory-plane layouts coexist:"
            + ", ".join(layouts),
        )
    if managed:
        administration, memory_plane = open_managed_partition(root)
        return PersistentMemorySelection(administration, memory_plane)
    if len(layouts) > 1:
        raise ManagedPartitionError(
            "unsupported_configuration",
            "multiple legacy memory-plane layouts present: " + ", ".join(layouts),
        )
    if len(layouts) == 1:
        (layout,) = layouts
        plane_root = root / legacy_layout_directory(layout)
        return PersistentMemorySelection(
            None,
            MemoryPlaneService(record_store=JsonlMemoryPlaneStore(plane_root)),
        )
    if (root / _PARTITION_DATABASE).exists():
        raise ManagedPartitionError(
            "integrity",
            "partition data exists without control authority",
        )
    if allow_legacy_bootstrap:
        return PersistentMemorySelection(
            None,
            MemoryPlaneService(record_store=JsonlMemoryPlaneStore(root / "memory-plane")),
        )
    raise ManagedPartitionError(
        "uninitialized",
        "no initialized control authority or legacy memory plane;"
        " refusing to create an ephemeral store",
    )


def open_managed_partition(
    installation_root: str | Path,
) -> tuple[StorageAdministrationService, MemoryPlaneService]:
    """Open the verified managed partition or fail closed with a reason.

    Returns the administration owner (for publication and verification) and
    the memory-plane service over the same physical partition. This function
    never initializes, migrates or fabricates authority.
    """
    root = Path(installation_root)
    if not (root / _CONTROL_DATABASE).exists():
        layouts = detect_legacy_memory_plane_layouts(root)
        if len(layouts) > 1:
            raise ManagedPartitionError(
                "unsupported_configuration",
                "multiple legacy memory-plane layouts present: " + ", ".join(layouts),
            )
        if layouts:
            raise ManagedPartitionError(
                "migration_required",
                f"legacy memory-plane layout present: {layouts[0]}",
            )
        if (root / _PARTITION_DATABASE).exists():
            raise ManagedPartitionError(
                "integrity",
                "partition data exists without control authority",
            )
        raise ManagedPartitionError(
            "uninitialized",
            "no initialized control authority; run the owner-authorized "
            "installation initializer first",
        )
    from memorii.core.storage_administration.revoked_identity_view import (
        RefreshingRevokedIdentityView,
    )

    with ExitStack() as provider, ExitStack() as startup:
        try:
            provider.enter_context(provider_lifetime_lease(root))
            administration = startup.enter_context(StorageAdministrationService(root))
        except (StorageAdministrationError, OSError) as exc:
            raise ManagedPartitionError("integrity", str(exc)) from exc
        try:
            administration.require_unregistered_recovery()
        except StorageAdministrationError as exc:
            raise ManagedPartitionError(
                "unsupported_configuration",
                "provider serving requires a verified live recovery composition",
            ) from exc
        try:
            administration.acquire_verified_snapshot()
        except StorageAdministrationError as exc:
            raise ManagedPartitionError("integrity", str(exc)) from exc
        published = PublishedMemoryPlaneStore(administration, SqliteMemoryPlaneStore(administration.partition()))
        plane = MemoryPlaneService(record_store=published, revoked_view=RefreshingRevokedIdentityView(root / "control"))
        administration._provider_lifetime = provider.pop_all()
        startup.pop_all()
        return administration, plane


__all__ = [
    "ManagedPartitionError",
    "PersistentMemorySelection",
    "PublishedMemoryPlaneStore",
    "detect_legacy_memory_plane_layouts",
    "legacy_layout_directory",
    "open_managed_partition",
    "select_persistent_memory_plane",
]

def _managed_generation_is_finalized(root: Path) -> bool:
    """True when a completed migration adopted the legacy plane present.

    The finalized generation alone is not enough: the adoption fingerprint in
    control state must match one of the preserved legacy inputs, so a plane
    dropped next to an unrelated installation still refuses.
    """
    import hashlib

    from memorii.core.storage_administration.service import (
        StorageAdministrationService,
    )

    service = StorageAdministrationService(root)
    try:
        state = service._control.read_control_state()
        if state is None or state.quarantined_reason is not None:
            return False
        finalized = service._control.read_publication_state(
            f"{state.installation_id}:default-partition"
        )
        if finalized is None or state.adopted_legacy_records_digest is None:
            return False
        for _layout_name, directory in _LEGACY_LAYOUTS:
            records = root / directory / _LEGACY_PLANE_MARKER
            if records.is_file() and (
                hashlib.sha256(records.read_bytes()).hexdigest()
                == state.adopted_legacy_records_digest
            ):
                return True
        return False
    finally:
        service.close()
