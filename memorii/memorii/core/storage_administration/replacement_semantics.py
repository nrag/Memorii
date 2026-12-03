"""Stage the first recovery writer and governance entry on the private generation."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.observation_recovery import (
    RECOVERY_ENTRY_SOURCE_KIND,
    RECOVERY_HEAD_SOURCE_KIND,
    RECOVERY_RESULT_SOURCE_KIND,
    GovernanceObservationEntry,
    GovernanceObservationResult,
    GovernanceSuppressionAbsent,
    GovernanceSuppressionApplied,
    ObservationRecoveryBoundary,
    ObservationRecoveryHead,
    SignedObservationRecoveryTarget,
    decode_observation_recovery_record,
    encode_observation_recovery_record,
    observation_recovery_entry_record_id,
    observation_recovery_head_record_id,
    verify_observation_recovery_target,
)
from memorii.core.memory_evolution.recovery_suppression_coverage import (
    archived_suppression_coverage,
    recovery_suppression_absence_digest,
)
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
    recovery_governance_tombstone_digest,
    writer_admission_from_record,
    writer_admission_memory_id,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.memory_plane.store import (
    GovernedWritePolicy,
    InMemoryMemoryPlaneStore,
    ReadOnlyMemoryPlaneSnapshotStore,
)
from memorii.core.semantic_ingestion.contracts import SemanticArbitrationPolicyBundle, contract_digest
from memorii.core.storage_administration.operator_governance import (
    build_semantic_forget_directive,
    build_suppression_tombstones,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.partition import PartitionDataRepository

if TYPE_CHECKING:
    from memorii.core.memory_evolution.atomic_store import VerifiedRecoveredObservationPrefix
    from memorii.core.persistence.contracts import InstallationControlJournalEntry
    from memorii.core.storage_administration.historical_semantic_receipt import (
        HistoricalSemanticArchiveBinding,
        HistoricalSemanticReceiptIssuer,
        HistoricalSemanticVerificationReceipt,
    )
    from memorii.core.storage_administration.recovery_authority import (
        IndependentRecoveryCustody,
        InstallationRecoveryHead,
    )
    from memorii.core.storage_administration.replacement_restore import (
        HistoricalReplayConfiguration,
        ReplacementRestorePlan,
    )
    from memorii.core.storage_administration.service import StorageAdministrationService
    from memorii.core.storage_administration.suppression_journal import SuppressionRecord
    from memorii.core.storage_administration.writer_recovery_witness import SemanticWriterRecoveryWitness

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ReplacementSemanticProof(BaseModel):
    """Resolve and verify the same semantic effect after reopening the generation."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    target: SignedObservationRecoveryTarget
    target_public_key_hex: _Digest
    archive_write_revision: int = Field(ge=0)
    activation_digest: _Digest
    entry_digest: _Digest
    head_digest: _Digest
    result_digest: _Digest

    def digest(self) -> str:
        return contract_digest(b"memorii.replacement-semantic-proof.v1", self)


@dataclass(frozen=True)
class ReplacementSemanticConfiguration:
    target: SignedObservationRecoveryTarget
    target_public_key: bytes
    policy: SemanticArbitrationPolicyBundle | None


@dataclass(frozen=True)
class VerifiedReplacementSemanticProof:
    """Canonical prefix and first append resolved under the selected recovery seal."""

    prefix: VerifiedRecoveredObservationPrefix
    governance: GovernanceObservationEntry
    result: GovernanceObservationResult


class _RecoveryCutoverSnapshot(ReadOnlyMemoryPlaneSnapshotStore):
    """Retained cutover records for the canonical semantic replay verifier."""

    def install_governed_write_policy(self, policy: GovernedWritePolicy) -> None:
        # The replay owner registers its usual policy. Writes still fail closed.
        InMemoryMemoryPlaneStore.install_governed_write_policy(self, policy)


def stage_replacement_semantic_transition(
    partition_path: Path,
    *,
    service: StorageAdministrationService,
    plan: ReplacementRestorePlan,
    archive: HistoricalSemanticArchiveBinding,
    receipt: HistoricalSemanticVerificationReceipt,
    issuer: HistoricalSemanticReceiptIssuer,
    archive_write_revision: int,
    historical: HistoricalReplayConfiguration,
    configuration: ReplacementSemanticConfiguration,
    retained_writer: SemanticWriterRecoveryWitness,
    suppression: SuppressionRecord,
    suppression_effect: InstallationControlJournalEntry,
    custody: IndependentRecoveryCustody,
    predecessor: InstallationRecoveryHead,
    trust_key: bytes,
) -> ReplacementSemanticProof:
    policy = configuration.policy
    if policy is None:
        from memorii.core.memory_evolution.observation_activation_configuration import (
            VerifiedLocalLevel2ObservationActivationTarget,
        )
        from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
            build_project_assertions_arbitration_policy,
        )

        if not isinstance(historical.activation_target, VerifiedLocalLevel2ObservationActivationTarget):
            raise RecoveryAuthorityError("denied: the installed native policy requires its verified local replay target")
        policy = build_project_assertions_arbitration_policy(at=datetime.fromtimestamp(suppression.applied_at_unix, UTC))
    directive = build_semantic_forget_directive(suppression)
    if directive is None:
        raise RecoveryAuthorityError("denied: reviewed suppression has no semantic targets")
    with PartitionDataRepository(
        partition_path, require_existing=True, protected_storage_root=partition_path.parent,
    ) as partition:
        plane = MemoryPlaneService(record_store=SqliteMemoryPlaneStore(partition))
        writers = SemanticWriterAdmissionStore(
            plane, bounded_preplanning_ownership_manifest(),
            typed_value_registry_history=historical.registry_history,
            observation_activation_target=historical.activation_target,
        )
        store = SemanticIngestionAtomicStore(
            plane, writers, typed_value_registry_history=historical.registry_history,
            observation_activation_target=historical.activation_target,
        )
        archive_writer = writers.current()
        retained = retained_writer.admission
        if archive_writer.active_runtime_mode not in ("verified_semantic", "evidence_only") or retained.active_runtime_mode not in (
            "verified_semantic", "evidence_only",
        ):
            raise RecoveryAuthorityError("denied: archived or retained writer mode cannot be recovered")
        target = verify_observation_recovery_target(
            configuration.target, trusted_public_key=configuration.target_public_key,
            expected_target_digest=plan.semantic_target_digest or "",
            installation_id=archive.installation_id, repository_id=archive.repository_id,
            prior_registry_publication_digest=historical.activation_target.publication.publication_manifest.publication_digest,
            graph_schema_fingerprint=archive_writer.accepted_graph_schema_fingerprint,
        )
        prefix = store.verify_recovered_observation_prefix(
            receipt=receipt, expected_archive=archive, issuer=issuer, expected_write_revision=archive_write_revision,
        )
        coverage = archived_suppression_coverage(
            suppression=suppression, graph_state=prefix.semantic_state, records=prefix.records,
        )
        if coverage == "unresolved":
            raise RecoveryAuthorityError("denied: suppression coverage cannot be proved in the selected archive")
        signer = store.prepare_recovery_checkpoint_authority(
            receipt=receipt, expected_archive=archive, issuer=issuer,
            recovery_id=plan.digest(), expected_write_revision=archive_write_revision,
        )
        boundary = ObservationRecoveryBoundary(
            installation_id=archive.installation_id, repository_id=archive.repository_id,
            archive_manifest_digest=archive.archive_manifest_digest, archive_publication_digest=archive.publication_digest,
            archive_generation_id=archive.generation_id, archive_materialization_digest=archive.materialization_digest,
            historical_receipt_digest=receipt.digest(), sealed_custody_head_digest=predecessor.digest(),
            prior_encoded_head_digest=sha256(prefix.encoded_head).hexdigest(), prior_head=prefix.observation.head,
            prior_registry_publication_digest=historical.activation_target.publication.publication_manifest.publication_digest,
            prior_observation_schema_fingerprint=historical.activation_target.identity.observation_schema_fingerprint,
            prior_ledger_codec_fingerprint=historical.activation_target.identity.ledger_codec_fingerprint,
            archived_writer_admission_digest=archive_writer.admission_digest, archived_writer_epoch=archive_writer.writer_epoch,
            archived_runtime_mode=archive_writer.active_runtime_mode,
            retained_writer_witness_digest=retained_writer.digest(), retained_writer_admission_digest=retained.admission_digest,
            retained_writer_epoch=retained.writer_epoch, retained_runtime_mode=retained.active_runtime_mode,
            successor_writer_epoch=retained.writer_epoch + 1,
            successor_runtime_mode=(
                "evidence_only" if "evidence_only" in (archive_writer.active_runtime_mode, retained.active_runtime_mode) else "verified_semantic"
            ),
            successor_checkpoint_lifecycle_digest=signer.lifecycle.authority_digest, target=target,
        )
        timestamp = store.authoritative_commit_timestamp()
        writer = writers.prepare_recovery_succession(
            snapshot=prefix.records, retained_writer_record=retained_writer.record,
            archived_writer_admission_digest=receipt.replay.writer_admission_digest,
            archived_activation_digest=receipt.replay.activation_digest,
            successor_activation_digest=boundary.activation_digest(),
            successor_writer_implementation_fingerprint=target.writer_implementation_fingerprint, activated_at=timestamp,
        )
        effect: GovernanceSuppressionApplied | GovernanceSuppressionAbsent
        if coverage == "absent":
            prepared_records, expected = store.prepare_recovery_absent_suppression(
                directive=directive, successor_writer=writer.successor_binding, checkpoint_authority=signer,
                archived_authority=prefix.aggregate, timestamp=timestamp,
            )
            references = prefix.detached.references.ledger_digest
            before = store.recovery_governance_commitments(prefix.aggregate, references)
            after = store.recovery_governance_commitments(expected, references)
            effect = GovernanceSuppressionAbsent(absence_proof_digest=recovery_suppression_absence_digest(
                suppression=suppression, boundary=boundary, graph_state=prefix.semantic_state,
                records=prefix.records, reference_ledger_digest=references,
            ))
        else:
            tombstones, conditions = build_suppression_tombstones(suppression, prefix.records)
            effects = store.prepare_recovered_governance(
                directive=directive, tombstones=tombstones, tombstone_preconditions=conditions,
                policy_bundle=policy, archived_writer=writer.archived_binding,
                successor_writer=writer.successor_binding, checkpoint_authority=signer,
                archived_authority=prefix.aggregate, closure_read_set_digest=suppression.closure_digest,
            )
            before, after = effects.commitments()
            prepared_records, expected = effects.records, effects.successor_authority
            effect = GovernanceSuppressionApplied(
                event_batch_digest=effects.event_batch.source_event_batch_digest,
                tombstone_set_digest=recovery_governance_tombstone_digest(tombstones),
            )
        result = GovernanceObservationResult(
            activation_digest=boundary.activation_digest(), sequence=prefix.observation.head.sequence + 1,
            suppression_id=suppression.suppression_id, plan_digest=suppression.plan_digest,
            closure_digest=suppression.closure_digest, control_effect_digest=suppression_effect.entry_digest,
            before=before, after=after, effect=effect,
        )
        entry = GovernanceObservationEntry.create(boundary=boundary, writer=writer.successor_binding, result=result)
        head = ObservationRecoveryHead.create(entry)
        records = (
            *prepared_records,
            *(encode_observation_recovery_record(value, timestamp=timestamp) for value in (result, entry, head)),
        )
        intent = writers.sign_recovery_succession_intent(
            boundary=boundary, plan_digest=plan.digest(), expected_write_revision=archive_write_revision,
            snapshot=prefix.records, records=(writer.successor_record, *records), signer=service._signing,
            signer_key_id=service._signer_key_id,
        )
        writers.commit_recovery_succession(
            prepared=writer, records=records, intent=intent, boundary=boundary,
            plan_digest=plan.digest(), custody=custody, predecessor=predecessor, trusted_public_key=trust_key,
            signed_target=configuration.target, target_trusted_public_key=configuration.target_public_key,
            expected_target_digest=configuration.target.digest(),
            suppression=suppression,
        )
        selected = store.verify_recovered_semantic_replay(signer)
        if selected != expected:
            raise RecoveryAuthorityError("integrity_error: committed semantic replay differs from prepared recovery")
        return ReplacementSemanticProof(
            target=configuration.target, target_public_key_hex=configuration.target_public_key.hex(),
            archive_write_revision=archive_write_revision,
            activation_digest=boundary.activation_digest(), entry_digest=entry.digest(), head_digest=head.digest(),
            result_digest=result.digest(),
        )


def verify_replacement_semantic_proof(
    partition_path: Path,
    *,
    proof: ReplacementSemanticProof,
    plan: ReplacementRestorePlan,
    receipt: HistoricalSemanticVerificationReceipt,
    issuer: HistoricalSemanticReceiptIssuer,
    historical: HistoricalReplayConfiguration,
    trust_key: bytes,
    suppression: SuppressionRecord,
    suppression_effect: InstallationControlJournalEntry,
    activation_write_revision: int,
    current_write_revision: int | None = None,
) -> VerifiedReplacementSemanticProof:
    """Verify the retained cutover and, for active recovery, its current native tail."""
    target_key = bytes.fromhex(proof.target_public_key_hex)
    if (
        receipt.digest() != plan.historical_receipt_digest
        or receipt.archive.archive_manifest_digest != plan.archive_digest
        or receipt.archive.publication_signer_fingerprint != sha256(trust_key).hexdigest()
        or sha256(target_key).hexdigest() != plan.semantic_target_key_fingerprint
        or suppression.suppression_id != plan.semantic_suppression_id
        or suppression_effect.revision != suppression.control_journal_position
        or suppression_effect.operation != "logical_forget_applied"
        or activation_write_revision <= proof.archive_write_revision
        or (current_write_revision is not None and current_write_revision < activation_write_revision)
    ):
        raise RecoveryAuthorityError("integrity_error: retained semantic proof names another restore plan")

    def enforce_read_only(connection: sqlite3.Connection) -> None:
        connection.execute("PRAGMA query_only = ON")

    with PartitionDataRepository(
        partition_path, require_existing=True, protected_storage_root=partition_path.parent,
        transaction_guard=enforce_read_only,
    ) as partition:
        plane = MemoryPlaneService(record_store=SqliteMemoryPlaneStore(partition))
        writers = SemanticWriterAdmissionStore(
            plane, bounded_preplanning_ownership_manifest(),
            typed_value_registry_history=historical.registry_history,
            observation_activation_target=historical.activation_target,
        )
        store = SemanticIngestionAtomicStore(
            plane, writers, typed_value_registry_history=historical.registry_history,
            observation_activation_target=historical.activation_target,
        )
        write_revision, live_records = plane.read_write_snapshot()
        if write_revision != (activation_write_revision if current_write_revision is None else current_write_revision):
            raise RecoveryAuthorityError("integrity_error: selected semantic write revision differs from its publication")
        prefix = store.verify_recovered_observation_prefix(
            receipt=receipt, expected_archive=receipt.archive, issuer=issuer,
            expected_write_revision=proof.archive_write_revision,
        )
        cutover_revision = proof.archive_write_revision + 1
        records = (
            live_records if cutover_revision == write_revision
            else plane.read_retained_write_snapshot(write_revision=cutover_revision)
        )
        selected = {record.memory_id: record for record in records}
        observed = {record.memory_id: record for record in live_records}
        legacy_kinds = {
            "semantic_ingestion_observation_ledger_activation",
            "semantic_ingestion_observation_ledger_head",
            "semantic_ingestion_observation_ledger_entry",
        }
        if (
            {record.memory_id: record for record in live_records if record.source_kind in legacy_kinds}
            != {record.memory_id: record for record in prefix.records if record.source_kind in legacy_kinds}
        ):
            raise RecoveryAuthorityError("integrity_error: selected generation changed the archived observation prefix")
        try:
            entry = decode_observation_recovery_record(
                selected[observation_recovery_entry_record_id(proof.activation_digest)],
                artifact=GovernanceObservationEntry,
            )
            head = decode_observation_recovery_record(
                selected[observation_recovery_head_record_id(proof.activation_digest)],
                artifact=ObservationRecoveryHead,
            )
            result = decode_observation_recovery_record(selected[entry.result_record_id], artifact=GovernanceObservationResult)
            archived_writer, _ = writer_admission_from_record(
                next(record for record in prefix.records if record.memory_id == writer_admission_memory_id()),
            )
            boundary = entry.boundary
            boundary.require_prior_head(encoded_head=prefix.encoded_head, decoded_head=prefix.observation.head)
            entry.require_result(result)
            head.require_entry(entry)
            archive = receipt.archive
            old_target = historical.activation_target
            old_publication_digest = old_target.publication.publication_manifest.publication_digest
            target = verify_observation_recovery_target(
                proof.target, trusted_public_key=target_key,
                expected_target_digest=plan.semantic_target_digest or "",
                installation_id=archive.installation_id, repository_id=archive.repository_id,
                prior_registry_publication_digest=old_publication_digest,
                graph_schema_fingerprint=archived_writer.accepted_graph_schema_fingerprint,
            )
            if (
                (entry.digest(), head.digest(), result.digest()) != (proof.entry_digest, proof.head_digest, proof.result_digest)
                or proof.activation_digest != boundary.activation_digest()
                or boundary.target != target
                or boundary.sealed_custody_head_digest != plan.predecessor
                or boundary.historical_receipt_digest != receipt.digest()
                or (boundary.installation_id, boundary.repository_id) != (archive.installation_id, archive.repository_id)
                or boundary.archive_manifest_digest != archive.archive_manifest_digest
                or boundary.archive_publication_digest != archive.publication_digest
                or boundary.archive_generation_id != archive.generation_id
                or boundary.archive_materialization_digest != archive.materialization_digest
                or boundary.prior_registry_publication_digest != old_publication_digest
                or boundary.prior_observation_schema_fingerprint != old_target.identity.observation_schema_fingerprint
                or boundary.prior_ledger_codec_fingerprint != old_target.identity.ledger_codec_fingerprint
                or boundary.archived_writer_admission_digest != archived_writer.admission_digest
                or boundary.archived_writer_epoch != archived_writer.writer_epoch
                or boundary.archived_runtime_mode != archived_writer.active_runtime_mode
                or selected.get(writer_admission_memory_id()) != observed.get(writer_admission_memory_id())
                or writers.commit_binding(writers.current()) != entry.writer
                or {record.memory_id for record in records if record.source_kind in (
                    RECOVERY_ENTRY_SOURCE_KIND, RECOVERY_HEAD_SOURCE_KIND, RECOVERY_RESULT_SOURCE_KIND,
                )} != {entry.record_id(), head.record_id(), result.record_id()}
                or (result.suppression_id, result.plan_digest, result.closure_digest, result.control_effect_digest)
                != (suppression.suppression_id, suppression.plan_digest, suppression.closure_digest, suppression_effect.entry_digest)
            ):
                raise ValueError("semantic proof scope, target, writer or effect differs")
        except (KeyError, StopIteration, ValueError) as exc:
            raise RecoveryAuthorityError("integrity_error: retained semantic successor evidence is invalid") from exc

        position = prefix.semantic_state.last_batch_position
        if position is None:
            raise RecoveryAuthorityError("integrity_error: retained semantic predecessor has no checkpoint watermark")
        authority = store.recovery_checkpoint_authority(
            historical_lifecycle=prefix.archived_lifecycle,
            minimum_checkpoint_sequence=position.sequence, recovery_id=plan.digest(),
            expected_lifecycle_digest=boundary.successor_checkpoint_lifecycle_digest,
        )
        cutover = store
        if cutover_revision != write_revision:
            cutover_plane = MemoryPlaneService(record_store=_RecoveryCutoverSnapshot(
                write_revision=cutover_revision, records=records,
            ))
            cutover_writers = SemanticWriterAdmissionStore(
                cutover_plane, bounded_preplanning_ownership_manifest(),
                typed_value_registry_history=historical.registry_history,
                observation_activation_target=historical.activation_target,
            )
            cutover = SemanticIngestionAtomicStore(
                cutover_plane, cutover_writers, typed_value_registry_history=historical.registry_history,
                observation_activation_target=historical.activation_target,
            )
        committed = cutover.verify_recovered_semantic_replay(authority)
        before = store.recovery_governance_commitments(prefix.aggregate, prefix.detached.references.ledger_digest)
        after = cutover.recovery_governance_commitments(committed, cutover.reference_integrity_snapshot().ledger_digest)
        batches = cutover.semantic_event_batches()
        directive = build_semantic_forget_directive(suppression)
        index = selected.get(f"semantic_ingestion:revocation:{suppression.suppression_id}")
        expected_targets = {
            (item.coordinate_kind, item.coordinate_id)
            for item in suppression.suppressed if item.coordinate_kind in ("claim", "entity", "source")
        }
        try:
            index_targets = () if index is None else tuple(
                (item["coordinate_kind"], item["coordinate_id"]) for item in index.content["revoked_targets"]
            )
        except (KeyError, TypeError) as exc:
            raise RecoveryAuthorityError("integrity_error: retained semantic suppression index is malformed") from exc
        if (
            directive is None or before != result.before or after != result.after
            or index is None or index.source_kind != "semantic_ingestion_revocation_directive"
            or any(observed.get(key) != selected[key] for key in (entry.record_id(), result.record_id(), index.memory_id))
            or index.domain is not MemoryDomain.SEMANTIC or index.status is not CommitStatus.COMMITTED
            or index.content.get("suppression_id") != suppression.suppression_id
            or index.content.get("plan_digest") != directive.scope_note_digest
            or any(not isinstance(kind, str) or not isinstance(target, str) for kind, target in index_targets)
            or len(index_targets) != len(expected_targets) or set(index_targets) != expected_targets
        ):
            raise RecoveryAuthorityError("integrity_error: retained semantic successor replay differs from its effect")
        if isinstance(result.effect, GovernanceSuppressionAbsent):
            checkpoint = committed.latest_checkpoint
            prior_checkpoint = prefix.aggregate.latest_checkpoint
            if (
                archived_suppression_coverage(
                    suppression=suppression, graph_state=prefix.semantic_state, records=prefix.records,
                ) != "absent"
                or result.effect.absence_proof_digest != recovery_suppression_absence_digest(
                    suppression=suppression, boundary=boundary, graph_state=prefix.semantic_state,
                    records=prefix.records, reference_ledger_digest=prefix.detached.references.ledger_digest,
                )
                or batches != prefix.detached.event_batches
                or checkpoint is None or prior_checkpoint is None
                or checkpoint.watermark_batch != prior_checkpoint.watermark_batch
                or checkpoint.checkpoint.writer_epoch != entry.writer.expected_writer_epoch
                or checkpoint.checkpoint.signing_key_id == prior_checkpoint.checkpoint.signing_key_id
                or result.before.checkpoint_digest == result.after.checkpoint_digest
            ):
                raise RecoveryAuthorityError("integrity_error: retained suppression absence differs from its archive")
        else:
            tombstones, _ = build_suppression_tombstones(suppression, prefix.records)
            if (
                len(batches) != len(prefix.detached.event_batches) + 1
                or batches[:-1] != prefix.detached.event_batches
                or batches[-1].source_event_batch_digest != result.effect.event_batch_digest
                or batches[-1].writer_epoch != entry.writer.expected_writer_epoch
                or tuple(event.payload.entity.record for event in batches[-1].events) != (directive,)
                or recovery_governance_tombstone_digest(tombstones) != result.effect.tombstone_set_digest
                or any(selected.get(record.memory_id) != record or observed.get(record.memory_id) != record for record in tombstones)
            ):
                raise RecoveryAuthorityError("integrity_error: retained semantic successor replay differs from its effect")
        if current_write_revision is not None:
            if store.semantic_event_batches()[:len(batches)] != batches:
                raise RecoveryAuthorityError("integrity_error: current semantic replay changed the sealed cutover history")
            store.bind_recovered_observation_runtime(
                prefix=prefix, governance=entry, recovery_id=plan.digest(), verification_only=True,
            )
        if plane.read_write_snapshot() != (write_revision, live_records):
            raise RecoveryAuthorityError("integrity_error: selected semantic write snapshot changed during verification")
        return VerifiedReplacementSemanticProof(prefix, entry, result)
