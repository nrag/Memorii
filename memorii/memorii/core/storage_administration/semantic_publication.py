"""Ordinary semantic publication under the independently sealed writer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from memorii.core.memory_evolution.admission import source_admission_source_digest
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    OperationFenceBinding,
    RequiredOutcomeScopeSet,
    decode_typed_value,
)
from memorii.core.memory_evolution.observation_recovery import (
    RECOVERY_ENTRY_SOURCE_KIND,
    RECOVERY_HEAD_SOURCE_KIND,
    RECOVERY_NATIVE_ENTRY_SOURCE_KIND,
    RECOVERY_RESULT_SOURCE_KIND,
)
from memorii.core.memory_evolution.record_projection import runtime_context_records_from_committed_claims
from memorii.core.memory_evolution.writer_admission import (
    SemanticGovernedWritePolicy,
    SemanticWriterWriteAuthorization,
    observation_ledger_ownership_manifest,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.semantic_control import SEMANTIC_PROJECTION_SOURCE_KINDS, is_semantic_control_record
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.semantic_ingestion.coverage_observation import (
    CoverageObservationRepository,
    DiscoveryProcessingState,
    coverage_observation_record,
)
from memorii.core.semantic_ingestion.event_replay import SemanticMemoryEventBatch
from memorii.core.storage_administration.provider_authority_recovery import PROVIDER_AUTHORITY_SOURCE_KINDS
from memorii.core.storage_administration.service import StorageAdministrationError
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    import sqlite3

    from memorii.core.memory_plane.store import MemoryPlaneWriteAuthorization
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityView
    from memorii.stores.sqlite.partition import PartitionDataRepository

_PROTECTED_KINDS = PROVIDER_AUTHORITY_SOURCE_KINDS | {
    "semantic_ingestion_capability_authorization_checkpoint",
    "semantic_ingestion_capability_initial_freshness",
    "semantic_ingestion_capability_monitor_decision",
    "semantic_ingestion_catalog_version",
    "semantic_ingestion_conflict_authority",
    "semantic_ingestion_observation_ledger_entry",
    "semantic_ingestion_observation_ledger_head",
    "semantic_ingestion_revocation_directive",
    RECOVERY_ENTRY_SOURCE_KIND,
    RECOVERY_RESULT_SOURCE_KIND,
}
_LEDGER_BOUND_KINDS = SEMANTIC_PROJECTION_SOURCE_KINDS | {
    "semantic_ingestion_checkpoint_lifecycle",
    "semantic_ingestion_event_batch",
    "semantic_ingestion_event_schema_registry_history",
    "semantic_ingestion_replay_authority",
    "semantic_ingestion_replay_state",
    RECOVERY_HEAD_SOURCE_KIND,
}
_LEDGER_ENTRY_PREFIX = "semantic_ingestion:observation-ledger:entry:"
_PROTECTED_ID_PREFIXES = (
    "catalog-management:",
    "semantic_ingestion:capability-",
    "semantic_ingestion:catalog-selection:",
    "semantic_ingestion:catalog-version:",
    "semantic_ingestion:conflict-authority:",
    "semantic_ingestion:observation-ledger:activation:",
    _LEDGER_ENTRY_PREFIX,
    "semantic_ingestion:observation-ledger:governance-",
    "semantic_ingestion:observation-ledger:head:",
    "semantic_ingestion:revocation:",
    "semantic_ingestion:structured-grant:",
    "semantic_ingestion:writer_admission:",
    "user-preference-delegation:",
)


def require_sealed_semantic_writer(
    custody: LiveRecoveryAuthority,
    store: SqliteMemoryPlaneStore,
    records: tuple[CanonicalMemoryRecord, ...],
    authorization: MemoryPlaneWriteAuthorization | None,
) -> None:
    """Select the canonical writer for a recovered or explicitly scoped primary append."""
    primary = custody._primary_native_writer if custody._primary_native_source.get() is not None else None
    recovered = custody.recovered_semantic_context.governance.writer if custody.has_recovered_semantics else None
    if (
        type(store) is not SqliteMemoryPlaneStore
        or store.partition is not custody.administration.partition()
        or type(store._governed_write_policy) is not SemanticGovernedWritePolicy
        or type(authorization) is not SemanticWriterWriteAuthorization
        or (
            primary is None and (recovered is None or authorization.admission.admission_digest != recovered.admission_digest)
        )
        or (primary is not None and authorization.admission != primary.admission)
        or authorization.manifest != observation_ledger_ownership_manifest()
        or not any(is_semantic_control_record(record) for record in records)
    ):
        raise StorageAdministrationError("denied: publication lacks the enrolled semantic writer")


def require_primary_native_ledger_append(
    connection: sqlite3.Connection, partition: PartitionDataRepository, records: tuple[CanonicalMemoryRecord, ...],
    *, store: SqliteMemoryPlaneStore, source: tuple[str, str] | None,
) -> bool:
    """Identify only a new primary entry and its existing head for the admitted source."""
    if source is None:
        return False
    if any(row.source_kind in (RECOVERY_NATIVE_ENTRY_SOURCE_KIND, RECOVERY_HEAD_SOURCE_KIND) for row in records):
        raise StorageAdministrationError("denied: native primary cannot mutate the recovery ledger")
    entries = tuple(row for row in records if row.source_kind == "semantic_ingestion_observation_ledger_entry")
    heads = tuple(row for row in records if row.source_kind == "semantic_ingestion_observation_ledger_head")
    if not entries and not heads:
        return False
    if len(entries) != 1 or len(heads) != 1:
        raise StorageAdministrationError("denied: primary native append requires one entry and one head")
    entry, head = entries[0], heads[0]
    policy = store._governed_write_policy
    if (
        type(policy) is not SemanticGovernedWritePolicy
        or any(
            row.status is not CommitStatus.COMMITTED or row.domain is not MemoryDomain.EXECUTION
            or row.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL or row.text
            for row in (entry, head)
        )
        or partition.read_current_record_row(connection, entry.memory_id) is not None
        or partition.read_current_record_row(connection, head.memory_id) is None
    ):
        raise StorageAdministrationError("denied: primary native append would replace ledger history")
    from memorii.core.memory_evolution.observation_activation_runtime import validate_registered_artifact
    from memorii.core.memory_evolution.observation_ledger_contracts import ObservationLedgerEntry

    history = policy._admissions._typed_value_registry_history
    encoded = entry.content.get("artifact")
    if history is None or not isinstance(encoded, str):
        raise StorageAdministrationError("denied: primary native append lacks verified ledger encoding")
    value = validate_registered_artifact(
        encoded.encode(), schema_id="ObservationLedgerEntry", history=history,
        limits=policy._admissions._observation_artifact_limits,
    )
    if not isinstance(value, ObservationLedgerEntry) or (value.delta.source_id, value.delta.source_digest) != source:
        raise StorageAdministrationError("denied: primary native append is outside the admitted source")
    return True


def require_semantic_data_members(
    connection: sqlite3.Connection,
    partition: PartitionDataRepository,
    records: tuple[CanonicalMemoryRecord, ...],
    *,
    revoked: RevokedIdentityView | None = None,
    primary_native_append: bool = False,
) -> None:
    """Prevent protected authority substitutions and unbound data sidecars.

    SQLite invokes the enrolled writer's policy separately in this same
    transaction. The policy owns the operation and source/group grammar.
    """
    ledger_append = primary_native_append or any(record.source_kind == RECOVERY_NATIVE_ENTRY_SOURCE_KIND for record in records)
    for record in records:
        # Native entries retain the ledger's ordered identity namespace.
        # The governed writer verifies their canonical envelope and exact
        # predecessor after this check excludes all occupied identities.
        new_native_entry = (
            record.source_kind == RECOVERY_NATIVE_ENTRY_SOURCE_KIND
            and record.memory_id.startswith(_LEDGER_ENTRY_PREFIX)
            and partition.read_current_record_row(connection, record.memory_id) is None
        )
        primary_ledger_member = primary_native_append and record.source_kind in (
            "semantic_ingestion_observation_ledger_entry", "semantic_ingestion_observation_ledger_head",
        )
        if (
            (record.source_kind in _PROTECTED_KINDS and not primary_ledger_member)
            or (record.memory_id.startswith(_PROTECTED_ID_PREFIXES) and not (new_native_entry or primary_ledger_member))
            or (not ledger_append and record.source_kind in _LEDGER_BOUND_KINDS)
        ):
            raise StorageAdministrationError("denied: semantic data publication would modify protected authority")
    if revoked is not None:
        _require_unsuppressed_sources(connection, partition, records, revoked)
    sidecars = tuple(record for record in records if not is_semantic_control_record(record))
    if not sidecars:
        return
    try:
        allowed = _derived_data_members(connection, partition, records, ledger_append=ledger_append)
    except (KeyError, TypeError, ValueError) as exc:
        raise StorageAdministrationError("denied: invalid semantic data sidecar") from exc
    if any(record != allowed.get(record.memory_id) for record in sidecars):
        raise StorageAdministrationError("denied: semantic data sidecar is outside the source or group closure")


def _require_unsuppressed_sources(
    connection: sqlite3.Connection,
    partition: PartitionDataRepository,
    records: tuple[CanonicalMemoryRecord, ...],
    revoked: RevokedIdentityView,
) -> None:
    sources = set()
    for record in records:
        if (
            revoked.is_revoked_record(record.memory_id)
            or revoked.is_revoked_source(record.memory_id)
            or (record.task_id is not None and revoked.is_revoked_task(record.task_id))
        ):
            raise StorageAdministrationError("denied: semantic write targets suppressed data")
        control = record.content.get("control")
        coordination = record.content.get("coordination")
        for body in (
            record.content,
            record.content.get("operation_fence_binding"),
            control.get("operation_fence") if isinstance(control, dict) else None,
            coordination,
        ):
            if isinstance(body, dict):
                for key in ("source_id", "assistant_source_id"):
                    if isinstance(source_id := body.get(key), str):
                        sources.add(source_id)
    for source_id in sources:
        if revoked.is_revoked_source(source_id) or revoked.is_revoked_record(source_id):
            raise StorageAdministrationError("denied: semantic write refers to a suppressed source")
        if not revoked.identities.tasks:
            continue
        row = partition.read_current_record_row(connection, source_id)
        if row is not None:
            source = CanonicalMemoryRecord.model_validate_json(row["record_json"])
            if source.task_id is not None and revoked.is_revoked_task(source.task_id):
                raise StorageAdministrationError("denied: semantic write refers to a suppressed task")


def _derived_data_members(
    connection: sqlite3.Connection,
    partition: PartitionDataRepository,
    records: tuple[CanonicalMemoryRecord, ...],
    *,
    ledger_append: bool,
) -> dict[str, CanonicalMemoryRecord]:
    sources = {item.memory_id: item for item in records if item.source_kind == "semantic_ingestion_source"}
    admissions = {}
    for index in records:
        if index.source_kind != "semantic_ingestion_admission_index":
            continue
        fence = OperationFenceBinding.model_validate(index.content["operation_fence_binding"])
        scopes = RequiredOutcomeScopeSet.model_validate({
            "tenant_partition_id": index.content["tenant_partition_id"],
            "scopes": index.content["required_scopes"],
            "required_scope_set_digest": index.content["required_scope_set_digest"],
        })
        admissions[fence.source_id] = (fence, scopes)
    derived = {}
    for record in records:
        observation = CoverageObservationRepository.from_record(record)
        if observation is None:
            continue
        source = sources.get(observation.source_id)
        binding = admissions.get(observation.source_id)
        if source is None or binding is None:
            continue
        fence, scopes = binding
        ingress = AuthenticatedIngressContext.model_validate(
            source.content["source_admission"]["retained_authenticated_ingress"],
        )
        if (
            ingress.delivery_principal_binding.binding_digest == fence.delivery_principal_binding_digest
            and ingress.required_outcome_scopes == scopes
            and observation.source_scope_digest == scopes.required_scope_set_digest
            and observation.source_digest == source_admission_source_digest(source) == fence.source_digest
            and observation.session_id == source.session_id
            and observation.principal_id == ingress.delivery_principal_binding.principal_subject_id
            and observation.agent_id == source.agent_id == ingress.authenticated_agent_id
            and observation.attempt_count == 0
            and observation.processing_state in (
                DiscoveryProcessingState.PENDING_NO_CAPABILITY,
                DiscoveryProcessingState.QUEUED,
                DiscoveryProcessingState.INELIGIBLE,
            )
        ):
            derived[record.memory_id] = coverage_observation_record(observation)
    if not ledger_append:
        return derived
    for record in records:
        if record.source_kind != "semantic_ingestion_event_batch":
            continue
        envelope = decode_typed_value(bytes.fromhex(record.content["canonical_hex"]))
        if not isinstance(envelope, dict) or envelope.get("schema") != "memorii.semantic-memory-event-batch-envelope.v1":
            raise ValueError("invalid event batch envelope")
        batch = SemanticMemoryEventBatch.model_validate(envelope["payload"])
        row = partition.read_current_record_row(connection, batch.source_id)
        if row is None:
            raise ValueError("missing retained event source")
        source = CanonicalMemoryRecord.model_validate_json(row["record_json"])
        if source.source_kind != "semantic_ingestion_source":
            raise ValueError("invalid retained event source")
        for projection in runtime_context_records_from_committed_claims(
            source_record=source,
            expected_source_id=batch.source_id,
            expected_source_digest=source_admission_source_digest(source),
            transaction_group_id=batch.transaction_group_id,
            claims=(
                event.payload.entity.record
                for event in batch.events
                if event.payload.operation == "create"
            ),
        ):
            derived[projection.memory_id] = projection
    return derived
