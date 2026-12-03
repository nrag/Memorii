"""Runtime state repository: typed durable views over the shared partition.

Every write goes through the publication transaction supplied by the
administration owner — the repository never mutates durable state on its
own. Reads take one partition snapshot. Solver node content crosses the
persistence boundary only through the closed content union; generic
dictionaries are rejected.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from memorii.core.persistence.managed_delivery import RuntimeTargetReceipt
    from memorii.core.persistence.runtime_api import RuntimeOutboxDelivery
    from memorii.core.provider.runtime_source_release import (
        SourceReleaseRecoveryEffect,
        SourceReleaseRecoveryIssuance,
        SourceReleaseRecoveryIssuanceEffect,
        SourceReleaseRecoveryRevocation,
    )
    from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
    from memorii.core.work_state.runtime_projection import ManagedWorkProjectionDelivery

import json as re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from typing import TypeVar

from pydantic import BaseModel, TypeAdapter

from memorii.core.consolidation.runtime_outputs import MAX_CONSOLIDATION_SOURCE_REFERENCES, ConsolidationResult
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.runtime_contracts import (
    ActionAttemptRecord,
    RuntimeCommandReceipt,
    RuntimeOverlayVersion,
    SolverJustificationRecord,
    SolverNodeContent,
    SolverRunRecord,
    TaskRecord,
)
from memorii.core.persistence.runtime_journal import append_runtime_changes, persist_runtime_replay_checkpoint
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.solver_graph.edges import SolverEdge
from memorii.stores.sqlite.catalog_publication_proof import CATALOG_WITNESS_MATERIALIZATIONS
from memorii.stores.sqlite.partition import PartitionDataRepository

_T = TypeVar("_T", bound=BaseModel)
_content_adapter: TypeAdapter[SolverNodeContent] = TypeAdapter(SolverNodeContent)


SOURCE_RELEASE_RECOVERY_BINDING = "runtime_source_release_revocation"
_ORDINARY_RUNTIME_TABLES = frozenset({
    "runtime_tasks", "runtime_execution_nodes", "runtime_execution_edges", "runtime_solver_runs",
    "runtime_solver_nodes", "runtime_solver_edges", "runtime_overlay_versions", "runtime_justifications",
    "runtime_action_attempts", "runtime_command_receipts", "runtime_operation_attempts", "runtime_outbox_deliveries",
    "runtime_checkpoints", "consolidation_results", "writeback_decisions", "runtime_work_projections",
    "runtime_target_receipts", "runtime_skill_candidates",
})


@contextmanager
def _ordinary_runtime_callback(connection: sqlite3.Connection) -> Iterator[None]:
    """Keep runtime callbacks out of owner, schema and append-only proof lanes."""
    def authorize(
        operation: int, table: str | None, column: str | None, database: str | None, trigger: str | None,
    ) -> int:
        if operation in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if operation in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE) and database == "main" and table in _ORDINARY_RUNTIME_TABLES:
            return sqlite3.SQLITE_OK
        if operation == sqlite3.SQLITE_INSERT and database == "temp" and trigger is not None and table in (
            "runtime_publication_changes", "manifest_changed_keys",
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    connection.set_authorizer(authorize)
    try:
        yield
    except sqlite3.DatabaseError as exc:
        if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_AUTH:
            raise RuntimeStateError("denied: runtime callback exceeds the ordinary publication write set") from exc
        raise
    finally:
        connection.set_authorizer(None)


class RuntimeStateError(RuntimeError):
    """Runtime state operation refused; the detail carries the reason."""


class RuntimeStateRepository:
    """Runtime-owned durable view of one application-data partition."""

    def __init__(self, partition: PartitionDataRepository) -> None:
        self._partition = partition

    @property
    def partition(self) -> PartitionDataRepository:
        return self._partition

    # --- reads ---------------------------------------------------------

    def runtime_revision(self) -> int:
        with self._partition.transaction(write=False) as connection:
            return self._partition.read_runtime_revision(connection)

    def get_task(self, task_id: str) -> TaskRecord | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_tasks",
                match=(("task_id", task_id),),
            )
        return None if row is None else TaskRecord.model_validate_json(row["record_json"])

    def list_tasks(self) -> tuple[TaskRecord, ...]:
        return self._list("runtime_tasks", TaskRecord)

    def get_solver_run(self, solver_id: str) -> SolverRunRecord | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_solver_runs",
                match=(("solver_id", solver_id),),
            )
        return (
            None if row is None else SolverRunRecord.model_validate_json(row["record_json"])
        )

    def list_solver_runs(self, task_id: str) -> tuple[SolverRunRecord, ...]:
        return self._list(
            "runtime_solver_runs", SolverRunRecord, match=(("task_id", task_id),)
        )

    def get_justification(self, justification_id: str) -> SolverJustificationRecord | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_justifications",
                match=(("justification_id", justification_id),),
            )
        return (
            None
            if row is None
            else SolverJustificationRecord.model_validate_json(row["record_json"])
        )

    def list_justifications(self, solver_id: str) -> tuple[SolverJustificationRecord, ...]:
        return self._list(
            "runtime_justifications",
            SolverJustificationRecord,
            match=(("solver_id", solver_id),),
        )

    def get_overlay(self, version_id: str) -> RuntimeOverlayVersion | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_overlay_versions",
                match=(("version_id", version_id),),
            )
        return (
            None if row is None else RuntimeOverlayVersion.model_validate_json(row["record_json"])
        )

    def list_overlays(self, solver_id: str) -> tuple[RuntimeOverlayVersion, ...]:
        return self._list(
            "runtime_overlay_versions",
            RuntimeOverlayVersion,
            match=(("solver_id", solver_id),),
        )

    def get_action_attempt(self, action_id: str) -> ActionAttemptRecord | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_action_attempts",
                match=(("action_id", action_id),),
            )
        return (
            None
            if row is None
            else ActionAttemptRecord.model_validate_json(row["record_json"])
        )

    def list_action_attempts(self, task_id: str) -> tuple[ActionAttemptRecord, ...]:
        return self._list(
            "runtime_action_attempts",
            ActionAttemptRecord,
            match=(("task_id", task_id),),
        )

    def get_command_receipt(
        self, client_namespace: str, operation_id: str
    ) -> RuntimeCommandReceipt | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_command_receipts",
                match=(
                    ("client_namespace", client_namespace),
                    ("operation_id", operation_id),
                ),
            )
        return (
            None
            if row is None
            else RuntimeCommandReceipt.model_validate_json(row["record_json"])
        )

    def list_solver_nodes_in(
        self, connection: sqlite3.Connection, solver_id: str
    ) -> tuple[tuple[str, str, object], ...]:
        """(solver_id, node_id, validated content) for one solver run."""
        import json as _json

        rows = connection.execute(
            "SELECT solver_id, node_id, record_json FROM runtime_solver_nodes"
            " WHERE solver_id = ?",
            (solver_id,),
        ).fetchall()
        result = []
        for row in rows:
            payload = _json.loads(row[2])
            result.append(
                (
                    str(row[0]),
                    str(row[1]),
                    _content_adapter.validate_python(payload["content"]),
                )
            )
        return tuple(result)

    def read_solver_node_content(self, solver_id: str, node_id: str) -> object | None:
        with self._partition.transaction(write=False) as connection:
            row = self._partition.read_runtime_row(
                connection,
                table="runtime_solver_nodes",
                match=(("solver_id", solver_id), ("node_id", node_id)),
            )
        if row is None:
            return None
        import json

        payload = json.loads(row["record_json"])
        return _content_adapter.validate_python(payload["content"])

    def get_task_in(self, connection: sqlite3.Connection, task_id: str) -> TaskRecord | None:
        row = self._partition.read_runtime_row(
            connection, table="runtime_tasks", match=(("task_id", task_id),)
        )
        return None if row is None else TaskRecord.model_validate_json(row["record_json"])

    def task_observation_source_keys_in(
        self, connection: sqlite3.Connection, task_id: str,
    ) -> frozenset[tuple[str, str]]:
        """Bound the unique admitted source/digest pairs needed by task archival."""
        from memorii.stores.sqlite.native_receipts import task_observation_source_keys

        rows = task_observation_source_keys(
            connection, task_id=task_id, limit=MAX_CONSOLIDATION_SOURCE_REFERENCES + 1,
        )
        return frozenset((str(row["source_id"]), str(row["source_digest"])) for row in rows)

    def get_command_receipt_in(
        self,
        connection: sqlite3.Connection,
        client_namespace: str,
        operation_id: str,
    ) -> RuntimeCommandReceipt | None:
        row = self._partition.read_runtime_row(
            connection,
            table="runtime_command_receipts",
            match=(
                ("client_namespace", client_namespace),
                ("operation_id", operation_id),
            ),
        )
        return (
            None
            if row is None
            else RuntimeCommandReceipt.model_validate_json(row["record_json"])
        )

    def list_solver_runs_in(
        self, connection: sqlite3.Connection, task_id: str
    ) -> tuple[SolverRunRecord, ...]:
        rows = self._partition.read_runtime_rows(
            connection, table="runtime_solver_runs", match=(("task_id", task_id),)
        )
        return tuple(
            SolverRunRecord.model_validate_json(row["record_json"]) for row in rows
        )

    def list_overlays_in(
        self, connection: sqlite3.Connection, solver_id: str
    ) -> tuple[RuntimeOverlayVersion, ...]:
        rows = self._partition.read_runtime_rows(
            connection, table="runtime_overlay_versions", match=(("solver_id", solver_id),)
        )
        return tuple(
            RuntimeOverlayVersion.model_validate_json(row["record_json"]) for row in rows
        )

    def list_justifications_in(
        self, connection: sqlite3.Connection, solver_id: str
    ) -> tuple[SolverJustificationRecord, ...]:
        rows = self._partition.read_runtime_rows(
            connection,
            table="runtime_justifications",
            match=(("solver_id", solver_id),),
        )
        return tuple(
            SolverJustificationRecord.model_validate_json(row["record_json"])
            for row in rows
        )

    def list_action_attempts_in(
        self, connection: sqlite3.Connection, task_id: str
    ) -> tuple[ActionAttemptRecord, ...]:
        rows = self._partition.read_runtime_rows(
            connection,
            table="runtime_action_attempts",
            match=(("task_id", task_id),),
        )
        return tuple(
            ActionAttemptRecord.model_validate_json(row["record_json"]) for row in rows
        )

    def read_runtime_revision_in(self, connection: sqlite3.Connection) -> int:
        return self._partition.read_runtime_revision(connection)

    # --- writes (inside a coordinator-owned publication transaction) ----

    def apply_task(
        self, connection: sqlite3.Connection, task: TaskRecord
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_tasks",
            keys=("task_id",),
            values=(task.task_id,),
            record_json=task.model_dump_json(),
        )

    def apply_solver_run(
        self, connection: sqlite3.Connection, run: SolverRunRecord
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_solver_runs",
            keys=("solver_id",),
            values=(run.solver_id,),
            record_json=run.model_dump_json(),
            index_columns=("task_id",),
            index_values=(run.task_id,),
        )

    def apply_solver_node(
        self,
        connection: sqlite3.Connection,
        *,
        solver_id: str,
        node_id: str,
        content: object,
        metadata_json: str,
    ) -> None:
        import json

        # Validate at the boundary: generic dictionaries never cross into
        # durable state, and unknown kinds fail closed here.
        validated = _content_adapter.validate_python(content)
        encoded = _content_adapter.dump_python(validated, mode="json")
        record = json.dumps({"content": encoded, "metadata": json.loads(metadata_json)})
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_solver_nodes",
            keys=("solver_id", "node_id"),
            values=(solver_id, node_id),
            record_json=record,
        )

    def apply_execution_node(
        self,
        connection: sqlite3.Connection,
        *,
        task_id: str,
        node_id: str,
        node_json: str,
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_execution_nodes",
            keys=("task_id", "node_id"),
            values=(task_id, node_id),
            record_json=node_json,
        )

    def apply_solver_edge(
        self, connection: sqlite3.Connection, *, solver_id: str, edge: SolverEdge,
    ) -> None:
        """Persist an edge only inside its existing solver run."""
        edge = SolverEdge.model_validate_json(edge.model_dump_json())
        if self._partition.read_runtime_row(
            connection, table="runtime_solver_runs", match=(("solver_id", solver_id),),
        ) is None or any(
            self._partition.read_runtime_row(
                connection, table="runtime_solver_nodes",
                match=(("solver_id", solver_id), ("node_id", endpoint)),
            ) is None for endpoint in (edge.src, edge.dst)
        ):
            raise RuntimeStateError("invalid_request: solver edge endpoints must belong to its solver run")
        self._partition.upsert_runtime_row(
            connection, table="runtime_solver_edges", keys=("solver_id", "edge_id"),
            values=(solver_id, edge.id), record_json=edge.model_dump_json(),
        )

    def apply_execution_edge(
        self,
        connection: sqlite3.Connection,
        *,
        task_id: str,
        edge_id: str,
        edge_json: str,
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_execution_edges",
            keys=("task_id", "edge_id"),
            values=(task_id, edge_id),
            record_json=edge_json,
        )

    def apply_justification(
        self, connection: sqlite3.Connection, justification: SolverJustificationRecord
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_justifications",
            keys=("justification_id",),
            values=(justification.justification_id,),
            record_json=justification.model_dump_json(),
            index_columns=("solver_id",),
            index_values=(justification.solver_id,),
        )

    def apply_overlay(
        self, connection: sqlite3.Connection, overlay: RuntimeOverlayVersion
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_overlay_versions",
            keys=("version_id",),
            values=(overlay.version_id,),
            record_json=overlay.model_dump_json(),
            index_columns=("solver_id",),
            index_values=(overlay.solver_id,),
        )

    def apply_action_attempt(
        self, connection: sqlite3.Connection, attempt: ActionAttemptRecord
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_action_attempts",
            keys=("action_id",),
            values=(attempt.action_id,),
            record_json=attempt.model_dump_json(),
            index_columns=("task_id", "recommendation_id", "recommendation_revision"),
            index_values=(
                attempt.task_id,
                attempt.recommendation_id,
                attempt.recommendation_revision,
            ),
        )

    def apply_checkpoint_receipt(
        self,
        connection: sqlite3.Connection,
        *,
        task_id: str,
        checkpoint_id: str,
        checkpoint_digest: str,
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_checkpoints",
            keys=("checkpoint_id",),
            values=(checkpoint_id,),
            record_json=re.dumps(
                {
                    "checkpoint_id": checkpoint_id,
                    "task_id": task_id,
                    "checkpoint_digest": checkpoint_digest,
                },
                sort_keys=True,
            ),
            index_columns=("task_id",),
            index_values=(task_id,),
        )

    def apply_outbox_row(
        self,
        connection: sqlite3.Connection,
        delivery: RuntimeOutboxDelivery,
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_outbox_deliveries",
            keys=("delivery_id",),
            values=(delivery.delivery_id,),
            record_json=delivery.model_dump_json(),
        )

    def apply_consolidation_result(
        self, connection: sqlite3.Connection, result: ConsolidationResult,
    ) -> None:
        """Insert a sealed result in its origin publication transaction."""
        result = ConsolidationResult.model_validate(result)
        prior = self.get_consolidation_result_in(connection, result.result_id)
        if prior is not None:
            if prior.canonical_bytes() != result.canonical_bytes():
                raise RuntimeStateError("conflict: divergent consolidation result for origin")
            return
        self._partition.insert_consolidation_row(
            connection, result_id=result.result_id, record_json=result.model_dump_json(),
        )

    @staticmethod
    def _decode_consolidation_result(row: sqlite3.Row) -> ConsolidationResult:
        result = ConsolidationResult.model_validate_json(row["record_json"])
        if result.result_id != row["result_id"]:
            raise RuntimeStateError("integrity_error: consolidation catalog key mismatch")
        return result

    def get_consolidation_result_in(
        self, connection: sqlite3.Connection, result_id: str,
    ) -> ConsolidationResult | None:
        rows = self._partition.read_consolidation_rows(connection, result_id=result_id)
        return self._decode_consolidation_result(rows[0]) if rows else None

    def list_consolidation_results_in(
        self, connection: sqlite3.Connection,
    ) -> tuple[ConsolidationResult, ...]:
        return tuple(
            self._decode_consolidation_result(row)
            for row in self._partition.read_consolidation_rows(connection)
        )

    def get_consolidation_result(self, result_id: str) -> ConsolidationResult | None:
        """Internal owner read. The public API must grant-check and verify its snapshot."""
        with self._partition.transaction(write=False) as connection:
            return self.get_consolidation_result_in(connection, result_id)

    def get_outbox_delivery(
        self, connection: sqlite3.Connection, delivery_id: str
    ) -> RuntimeOutboxDelivery | None:
        from memorii.core.persistence.runtime_api import RuntimeOutboxDelivery

        rows = self._partition.read_runtime_rows(
            connection, table="runtime_outbox_deliveries",
            match=(("delivery_id", delivery_id),),
        )
        if not rows:
            return None
        if _managed_outbox_type(str(rows[0]["record_json"])) is not None:
            return None
        return RuntimeOutboxDelivery.model_validate_json(str(rows[0]["record_json"]))

    def list_outbox_deliveries(
        self, connection: sqlite3.Connection
    ) -> tuple[RuntimeOutboxDelivery, ...]:
        from memorii.core.persistence.runtime_api import RuntimeOutboxDelivery

        rows = self._partition.read_runtime_rows(
            connection, table="runtime_outbox_deliveries"
        )
        entries = tuple(
            RuntimeOutboxDelivery.model_validate_json(str(row["record_json"]))
            for row in rows
            if _managed_outbox_type(str(row["record_json"])) is None
        )
        # Drainable surface: only pending rows, in primary-key order.
        return tuple(entry for entry in entries if entry.status == "pending")

    def get_managed_work_projection_delivery(
        self, connection: sqlite3.Connection, delivery_id: str,
    ) -> ManagedWorkProjectionDelivery | None:
        from memorii.core.work_state.runtime_projection import ManagedWorkProjectionDelivery

        self._partition.require_delivery_catalogs(connection)
        row = self._partition.read_runtime_row(
            connection, table="runtime_outbox_deliveries", match=(("delivery_id", delivery_id),),
        )
        if row is None:
            return None
        record = str(row["record_json"])
        if _managed_outbox_type(record) != "managed_work_projection":
            raise RuntimeStateError("needs_reconciliation: outbox row has no managed projection payload")
        entry = ManagedWorkProjectionDelivery.model_validate_json(record)
        if entry.delivery.request.delivery_id != delivery_id:
            raise RuntimeStateError("integrity_error: projection delivery key mismatch")
        return entry

    def apply_managed_work_projection_delivery(
        self, connection: sqlite3.Connection, entry: ManagedWorkProjectionDelivery,
    ) -> None:
        delivery_id = entry.delivery.request.delivery_id
        existing = self.get_managed_work_projection_delivery(connection, delivery_id)
        if existing == entry:
            return
        if existing is None and (entry.delivery.version != 1 or entry.delivery.progress.status != "pending"):
            raise RuntimeStateError("conflict: new projection delivery must be pending at version one")
        if existing is not None and (
            existing.delivery.request != entry.delivery.request
            or existing.origin != entry.origin
            or existing.command != entry.command
            or existing.projection != entry.projection
            or existing.delivery.generation_id != entry.delivery.generation_id
            or existing.delivery.version + 1 != entry.delivery.version
        ):
            raise RuntimeStateError("conflict: divergent projection payload or version")
        self._partition.upsert_runtime_row(
            connection, table="runtime_outbox_deliveries",
            keys=("delivery_id",), values=(delivery_id,), record_json=entry.model_dump_json(),
        )

    def insert_work_projection_effect(
        self, connection: sqlite3.Connection, entry: ManagedWorkProjectionDelivery,
        receipt: RuntimeTargetReceipt,
    ) -> None:
        """Type-owned target effect and receipt inside the same signed transaction."""
        delivery_id = entry.delivery.request.delivery_id
        self._partition.insert_delivery_record(
            connection, catalog="runtime_work_projections",
            record_id=delivery_id, record_json=entry.projection.model_dump_json(),
        )
        self._partition.insert_delivery_record(
            connection, catalog="runtime_target_receipts",
            record_id=delivery_id, record_json=receipt.model_dump_json(),
        )

    def verify_work_projection_effect(
        self, connection: sqlite3.Connection, entry: ManagedWorkProjectionDelivery,
        receipt: RuntimeTargetReceipt,
    ) -> None:
        from memorii.core.persistence.managed_delivery import RuntimeTargetReceipt
        from memorii.core.work_state.runtime_projection import ManagedWorkProjection

        delivery_id = entry.delivery.request.delivery_id
        projection = self._partition.read_delivery_record(
            connection, catalog="runtime_work_projections", record_id=delivery_id,
        )
        target = self._partition.read_delivery_record(
            connection, catalog="runtime_target_receipts", record_id=delivery_id,
        )
        if (
            projection is None or target is None
            or ManagedWorkProjection.model_validate_json(projection) != entry.projection
            or RuntimeTargetReceipt.model_validate_json(target) != receipt
            or receipt.effect.record_id != delivery_id
            or receipt.effect.record_digest != entry.projection.digest()
        ):
            raise RuntimeStateError("integrity_error: projection target effect or receipt is incomplete")

    def apply_command_receipt(
        self, connection: sqlite3.Connection, receipt: RuntimeCommandReceipt,
        *, lookup_namespace: str | None = None,
    ) -> None:
        self._partition.upsert_runtime_row(
            connection,
            table="runtime_command_receipts",
            keys=("client_namespace", "operation_id"),
            values=(lookup_namespace or receipt.client_namespace, receipt.operation_id),
            record_json=receipt.model_dump_json(),
        )

    def _list(
        self,
        table: str,
        model: type[_T],
        match: tuple[tuple[str, object], ...] = (),
    ) -> tuple[_T, ...]:
        with self._partition.transaction(write=False) as connection:
            rows = self._partition.read_runtime_rows(
                connection, table=table, match=match
            )
        return tuple(model.model_validate_json(row["record_json"]) for row in rows)


def _managed_outbox_type(record_json: str) -> str | None:
    raw = re.loads(record_json)
    kind = raw.get("record_type") if isinstance(raw, dict) else None
    return kind if kind in ("managed_work_projection", "managed_writeback_candidate", "legacy_unresolved_delivery") else None


def publish_runtime_change(
    administration: StorageAdministrationService,
    apply: Callable[[sqlite3.Connection, RuntimeStateRepository], None],
    *,
    operation_binding: str = "runtime_change",
    validate_authority: Callable[[InstallationControlState, RuntimePublicationState], None] | None = None,
    checkpoint_requested: bool = False,
) -> int:
    """Apply one runtime change and publish it atomically.

    ``apply`` receives the open publication transaction and the repository
    view and performs the typed runtime writes. The publisher bumps the
    durable runtime revision, and the signed vector's runtime position
    advances as a batch position; memory-plane heads are carried unchanged.
    """
    from memorii.core.storage_administration.service import InstallationQuarantinedError, StorageAdministrationError

    try:
        state = administration._require_operational()
    except StorageAdministrationError as exc:
        raise RuntimeStateError(str(exc)) from exc
    if operation_binding == SOURCE_RELEASE_RECOVERY_BINDING:
        raise RuntimeStateError("denied: source release recovery requires independent custody")
    if administration._writer_enrollment is not None:
        administration._writer_enrollment.require_enrolled(operation_binding)
    if state.mode == "read_only" and operation_binding != "migrate":
        raise InstallationQuarantinedError(
            "installation is read_only; runtime publication is denied"
        )
    with administration._publication_fence():
        return _publish_runtime_change_in_fence(
            administration, apply, operation_binding=operation_binding, validate_authority=validate_authority,
            checkpoint_requested=checkpoint_requested,
        )


def publish_source_release_in_fence(
    administration: StorageAdministrationService, effect: SourceReleaseRecoveryEffect | SourceReleaseRecoveryIssuanceEffect,
    *, custody: IndependentRecoveryCustody,
    authorize_candidate: Callable[[RuntimePublicationState], SourceReleaseRecoveryRevocation | SourceReleaseRecoveryIssuance],
) -> int:
    """Commit only the canonical source effect validated against independent custody."""
    from memorii.core.provider.runtime_source_release import (
        RuntimeSourceReleaseAuthority,
        SourceReleaseRecoveryIssuanceEffect,
    )
    from memorii.core.storage_administration.recovery_authority import PendingRecoveryHead

    if administration._control.read_pending_intent(administration._repository_id()) is not None:
        raise RuntimeStateError("needs_reconciliation: resolve the exact source release publication first")
    if administration._writer_enrollment is not None:
        administration._writer_enrollment.require_enrolled("runtime_change")

    def apply(connection: sqlite3.Connection, repository: RuntimeStateRepository) -> None:
        if isinstance(effect, SourceReleaseRecoveryIssuanceEffect):
            grant = effect.grant
            RuntimeSourceReleaseAuthority.require_issuance_capacity(connection, repository.partition, grant)
            repository.partition.write_runtime_source_release_grant(
                connection, grant_id=grant.grant_id, record_json=grant.model_dump_json(), previous_json=None,
            )
        else:
            RuntimeSourceReleaseAuthority.apply_recovery_effect(connection, repository.partition, effect)

    def require_pending(candidate: RuntimePublicationState) -> str:
        plan = authorize_candidate(candidate)
        head = custody._read().payload
        prior = administration._control.read_publication_state(candidate.repository_id)
        if (
            not isinstance(head, PendingRecoveryHead) or head.operation != "grant"
            or head.operation_digest != plan.digest() or head.predecessor != plan.predecessor
            or head.participants != (effect.participant(),) or plan.effect != effect or plan.publication != candidate
            or prior != plan.prior_publication
            or (not isinstance(effect, SourceReleaseRecoveryIssuanceEffect)
                and head.prior_anchor.publication_digest != plan.prior_publication.payload_digest())
            or head.prior_anchor.installation_id != candidate.installation_id
            or head.prior_anchor.repository_id != candidate.repository_id
        ):
            raise RuntimeStateError("denied: source release publication lacks exact independent pending authority")
        return plan.digest()

    return _publish_runtime_change_in_fence(
        administration, apply, operation_binding=SOURCE_RELEASE_RECOVERY_BINDING,
        source_recovery=(effect, require_pending),
    )


def _publish_runtime_change_in_fence(
    administration: StorageAdministrationService,
    apply: Callable[[sqlite3.Connection, RuntimeStateRepository], None],
    *,
    operation_binding: str,
    validate_authority: Callable[[InstallationControlState, RuntimePublicationState], None] | None = None,
    checkpoint_requested: bool = False,
    source_recovery: tuple[SourceReleaseRecoveryEffect | SourceReleaseRecoveryIssuanceEffect, Callable[[RuntimePublicationState], str]] | None = None,
) -> int:
    import uuid

    from memorii.core.persistence.contracts import (
        BatchPosition,
        PartitionRevisionVector,
        RuntimeMaterializationManifest,
        RuntimePublicationIntent,
        RuntimePublicationState,
    )
    from memorii.core.provider.runtime_source_release import SourceReleaseRecoveryIssuanceEffect
    from memorii.core.storage_administration.service import (
        InstallationQuarantinedError,
    )

    repository = RuntimeStateRepository(administration.partition())
    # Mode re-checked under the fence: a writer that passed the entry
    # check before an owner flipped read_only cannot commit across the
    # barrier (mirrors publish_memory_plane_batch).
    fenced_state = administration._require_operational()
    if fenced_state.mode == "read_only" and operation_binding != "migrate" and source_recovery is None:
        raise InstallationQuarantinedError(
            "installation is read_only; data publication is denied"
        )
    if operation_binding == "migrate":
        administration.require_unregistered_recovery()
    if source_recovery is not None:
        issuing = isinstance(source_recovery[0], SourceReleaseRecoveryIssuanceEffect)
        expected_mode = "active" if issuing else "read_only"
        if fenced_state.mode != expected_mode or (issuing and fenced_state.pending_epoch_increments):
            raise InstallationQuarantinedError("source release recovery requires stopped storage in its expected mode")
    resolution = administration.resolve_pending_publication()
    if resolution.disposition == "quarantined":
        raise InstallationQuarantinedError("pending publication quarantined")
    finalized = administration._control.read_publication_state(
        administration._repository_id()
    )
    if finalized is None:
        raise RuntimeStateError("installation is not initialized")
    state = administration._require_operational()
    administration._verified_snapshot_locked()
    if validate_authority is not None:
        validate_authority(state, finalized)
    partition = administration.partition()
    ordinary = source_recovery is None and administration._recovery_registered()
    if ordinary and (state.pending_epoch_increments or state.mode != "active"):
        raise RuntimeStateError("denied: runtime publication does not prove ordinary writes")
    with partition.manual_write_transaction() as handle:
        connection = handle.connection
        if ordinary and not partition.uses_raw_memory_payloads(connection):
            raise RuntimeStateError("denied: ordinary publication proof requires v8 verified materialization")
        administration._require_materialization_base(connection, finalized)
        with (
            administration._capture_catalog_proof_inputs(connection, partition, finalized) as catalog_inputs,
            partition.capture_materialization(
                connection, finalized.manifest_digest,
                witness_catalogs=CATALOG_WITNESS_MATERIALIZATIONS if catalog_inputs is not None else frozenset(),
            ) as capture,
        ):
            runtime_revision = partition.bump_runtime_revision(connection)
            with (
                partition.capture_runtime_rows(connection) as changes,
                _ordinary_runtime_callback(connection) if ordinary else nullcontext(),
            ):
                apply(connection, repository)
            if ordinary:
                for change in changes:
                    if change.row.catalog != "runtime_tasks" or change.prior_record_json is None:
                        continue
                    before = TaskRecord.model_validate_json(change.prior_record_json)
                    after = TaskRecord.model_validate_json(change.row.record_json)
                    if (before.task_id, before.principal, before.project, before.root_execution_node_id) != (
                        after.task_id, after.principal, after.project, after.root_execution_node_id,
                    ):
                        raise RuntimeStateError("denied: an ordinary write cannot change task ownership or identity")
            if source_recovery is not None:
                source_recovery[0].require_exact_changes(changes)
            if partition.supports_runtime_history(connection) and not changes:
                return runtime_revision - 1
            runtime_position = (
                append_runtime_changes(
                    connection,
                    changes=changes,
                    previous=finalized,
                    runtime_revision=runtime_revision,
                    sign=lambda purpose, digest: administration._signing.sign(
                        administration._signer_key_id, purpose, digest,
                    ),
                )
                if partition.supports_runtime_history(connection)
                else None
            )
        forest = None if capture is None else capture.result
        manifest = (
            forest.manifest if forest is not None else RuntimeMaterializationManifest(
                catalogs=partition.compute_materialization_manifest(connection),
            )
        )
        memory_write, memory_data = partition.read_revision_state(connection)
        if source_recovery is not None and (memory_write, memory_data) != (
            finalized.vector.memory_write_revision, finalized.vector.memory_data_revision,
        ):
            raise RuntimeStateError("integrity_error: source release recovery changed memory revisions")
        prior_ordinal = finalized.vector.partition_ordinal
        epoch = state.eligibility_epoch + (state.pending_epoch_increments if source_recovery is None else 0)
        checkpoint_digest = finalized.checkpoint_digest
        if (
            checkpoint_requested
            and isinstance(runtime_position, BatchPosition)
            and partition.supports_runtime_replay_checkpoints(connection)
        ):
            signer_key_id = administration._signer_key_id
            checkpoint_digest = persist_runtime_replay_checkpoint(
                connection,
                previous=finalized,
                through_position=runtime_position,
                runtime_revision=runtime_revision,
                eligibility_epoch=epoch,
                signer_key_id=signer_key_id,
                signer_key_fingerprint=administration._signing.public_key_fingerprint(signer_key_id),
                sign=lambda purpose, digest: administration._signing.sign(signer_key_id, purpose, digest),
            )
        vector = PartitionRevisionVector(
            partition_ordinal=prior_ordinal + 1,
            runtime_position=runtime_position if runtime_position is not None else BatchPosition(
                sequence=runtime_revision, digest=manifest.digest()
            ),
            memory_write_revision=memory_write,
            memory_data_revision=memory_data,
            semantic_position=finalized.vector.semantic_position,
            ontology_pointer_digest=finalized.vector.ontology_pointer_digest,
        )
        unsigned = RuntimePublicationState(
            installation_id=state.installation_id,
            repository_id=administration._repository_id(),
            data_generation_id=finalized.data_generation_id,
            position=BatchPosition(
                sequence=prior_ordinal + 1, digest=manifest.digest()
            ),
            manifest_digest=manifest.digest(),
            checkpoint_digest=checkpoint_digest,
            trust_registry_digest=finalized.trust_registry_digest,
            eligibility_epoch=epoch,
            vector=vector,
            runtime_history_ancestry=finalized.runtime_history_ancestry,
            signature="0" * 64,
        )
        candidate = administration._sign_state(unsigned)
        intent_id = uuid.uuid4().hex if source_recovery is None else source_recovery[1](candidate)
        partition.write_publication_row(
            connection,
            ordinal=prior_ordinal + 1,
            position_kind="batch",
            position_sequence=prior_ordinal + 1,
            position_digest=manifest.digest(),
            tuple_digest=candidate.payload_digest(),
            generation_id=finalized.data_generation_id,
            vector_json=candidate.vector.model_dump_json(),
            manifest_digest=candidate.manifest_digest,
        )
        catalog_projection = administration._write_catalog_publication_proof(
            connection, finalized, candidate, capture, catalog_inputs, carry_inventory=ordinary,
        )
        intent = RuntimePublicationIntent(
            intent_id=intent_id,
            repository_id=administration._repository_id(),
            expected_old_discriminator=finalized.payload_digest(),
            candidate_state=candidate,
            operation_binding=operation_binding,
            authority_epoch=epoch,
            fence_token=prior_ordinal + 1,
        )
        administration._prepare_publication(intent, ordinary=ordinary)
        cookie = partition.verification_cookie(connection)
        handle.commit()
        # Keep the partition lock through control publication, after the SQLite commit.
        administration._commit_publication(intent, ordinary=ordinary)
        if forest is not None:
            partition.cache_manifest_accumulator(cookie, forest)
        administration._verified_tuples = {candidate.payload_digest(): cookie}
        administration._remember_catalog_projection(partition, cookie, candidate, catalog_projection)
    return runtime_revision
