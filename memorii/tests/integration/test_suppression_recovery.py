"""Prove exact suppression denial and epoch reconciliation across maintenance crash cuts."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import NonsemanticSuppressionWriteAuthorization, record_digest
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    OperatorError,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.operator_governance import (
    ForgetTargetSelector,
    GovernanceOperator,
    RetentionPlan,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody, RecoveryAuthorityError
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.core.storage_administration.suppression_journal import read_suppression_records
from memorii.core.storage_administration.suppression_recovery import (
    apply_suppression_with_recovery,
    enforce_nonsemantic_suppression_with_recovery,
)
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.domain.retrieval import DomainRetrievalQuery, RetrievalNamespace, RetrievalScope
from memorii.stores.sqlite.partition import PartitionWriteTransaction


def test_public_publisher_refuses_private_suppression_authorization(tmp_path: Path) -> None:
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        suppression_id = "a" * 64
        directive = CanonicalMemoryRecord(
            memory_id=f"semantic_ingestion:revocation:{suppression_id}",
            source_kind="semantic_ingestion_revocation_directive", domain=MemoryDomain.SEMANTIC,
            status=CommitStatus.COMMITTED, text=f"revoked:{suppression_id}", content={"suppression_id": suppression_id},
        )
        authorization = NonsemanticSuppressionWriteAuthorization(suppression_id, record_digest(directive))
        with pytest.raises(StorageAdministrationError, match="requires its independent custody owner"):
            service.publish_memory_plane_batch((directive,), authorization=authorization)
        assert service.memory_plane_store().get_record(directive.memory_id) is None


@pytest.mark.parametrize("cut", ["file_only", "local_committed"])
def test_exact_suppression_finishes_forward_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cut: str) -> None:
    root = tmp_path / "installation"
    custody_dir = tmp_path / "custody"
    custody_dir.mkdir(mode=0o700)
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch(
            (
                CanonicalMemoryRecord(
                    memory_id="memory:reviewed-forget",
                    text="private test content",
                    domain=MemoryDomain.TRANSCRIPT,
                    status=CommitStatus.COMMITTED,
                ),
            )
        )
        capability = mint_owner_capability(service, "owner")
        operator = StorageAdministrationOperator(service)
        operator.change_mode(
            ModeChangeRequest(
                target_mode="read_only",
                expected_control_revision=service._control_state().control_revision,
                reason="maintenance",
            ),
            capability=capability,
        )
        governance = GovernanceOperator(operator)
        request = governance.plan_forget(
            capability=capability,
            scope_note="reviewed selector",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id="memory:reviewed-forget"),),
        )
        signer = service._signer_key_id
        public = service._signing.public_key_bytes(signer)
        custody = IndependentRecoveryCustody(
            custody_dir,
            custody_id="suppression-custody",
            installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(),
            trusted_public_keys={signer: public},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public, recovery_key=b"c" * 32)
        registered = owner.register(capability=capability)
        original = service._control_state()
        with pytest.raises(OperatorError, match="require independent custody"):
            governance.apply_forget(capability=capability, plan=request)
        with pytest.raises(OperatorError, match="require independent custody"):
            governance.apply_retention(capability=capability, plan=RetentionPlan(older_than_days=1))
        head_path = custody_dir / "head.json"
        missing = head_path.rename(custody_dir / "temporarily-unavailable")
        try:
            with pytest.raises(RecoveryAuthorityError, match="could not be read"):
                apply_suppression_with_recovery(owner, request, operation_id="forget", capability=capability)
            assert read_suppression_records(root / "control") == ()
            assert service._control_state() == original
        finally:
            missing.rename(head_path)

        def interrupted(*_args: object, **_kwargs: object) -> None:
            raise OSError("interrupted suppression")

        with monkeypatch.context() as patch:
            if cut == "file_only":
                patch.setattr(service._control, "write_control_state", interrupted)
            else:
                patch.setattr(owner, "_retain_bundle", interrupted)
            with pytest.raises(OSError, match="interrupted suppression"):
                apply_suppression_with_recovery(owner, request, operation_id="forget", capability=capability)
        pending = custody.current()
        assert pending.payload.state == "pending" and pending.payload.predecessor == registered.digest()
        assert pending.payload.operation == "suppression"
        with pytest.raises(RecoveryAuthorityError, match="pending"):
            custody.current_sealed()
        records = read_suppression_records(root / "control")
        assert len(records) == 1
        assert RefreshingRevokedIdentityView(root / "control").is_revoked_record(
            "memory:reviewed-forget",
        )
        expected_increments = original.pending_epoch_increments + (cut == "local_committed")
        assert service._control_state().pending_epoch_increments == expected_increments
        with pytest.raises(OperatorError, match="require independent custody"):
            governance.apply_forget(capability=capability, plan=request)

    with StorageAdministrationService(root) as service:
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public, recovery_key=b"c" * 32)
        with pytest.raises(RecoveryAuthorityError, match="exact pending suppression plan"):
            apply_suppression_with_recovery(owner, request, operation_id="different", capability=capability)
        successor = apply_suppression_with_recovery(owner, request, operation_id="forget", capability=capability)
        assert successor == custody.current_sealed()
        assert successor == apply_suppression_with_recovery(
            owner, request, operation_id="forget", capability=capability
        )
        assert read_suppression_records(root / "control") == records
        assert service._control_state().pending_epoch_increments == original.pending_epoch_increments + 1
        journal = [entry for entry in service._control.read_journal() if entry.operation == "logical_forget_applied"]
        assert len(journal) == 1 and journal[0].revision == records[0].control_journal_position
        assert any(effect.effect_digest == journal[0].entry_digest for effect in pending.payload.participants)
        before_activation = service._control_state()
        with pytest.raises(RecoveryAuthorityError, match="suppression enforcement must be sealed before activation"):
            change_mode_with_recovery(owner, ModeChangeRequest(
                target_mode="active", expected_control_revision=before_activation.control_revision,
                reason="serve after maintenance",
            ), operation_id="activate-with-pending-suppression", capability=capability)
        assert service._control_state() == before_activation
        assert custody.current_sealed() == successor
        assert read_suppression_records(root / "control") == records


@pytest.mark.parametrize("domain", [MemoryDomain.TRANSCRIPT, MemoryDomain.SEMANTIC])
def test_activation_denies_unenforced_archived_suppression_after_epoch_advances(tmp_path: Path, domain: MemoryDomain) -> None:
    root, custody_dir = tmp_path / "installation", tmp_path / "custody"
    custody_dir.mkdir(mode=0o700)
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch((CanonicalMemoryRecord(
            memory_id="memory:archived-forget", text="archived forget target",
            domain=domain, status=CommitStatus.COMMITTED,
        ),))
        capability = mint_owner_capability(service, "owner")
        operator = StorageAdministrationOperator(service)
        governance = GovernanceOperator(operator)
        operator.change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="apply forget under maintenance",
        ), capability=capability)
        governance.apply_forget(capability=capability, plan=governance.plan_forget(
            capability=capability, scope_note="archived but not enforced",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id="memory:archived-forget"),),
        ))
        operator.change_mode(ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="resume without a governance emitter",
        ), capability=capability)
        service.publish_memory_plane_batch((CanonicalMemoryRecord(
            memory_id="memory:unrelated", text="unrelated publication",
            domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED,
        ),))
        journal, = (root / "control" / "suppressions").glob("forget-*.json")
        os.utime(journal, (0, 0))
        governance.apply_retention(capability=capability, plan=RetentionPlan(
            older_than_days=1, eligible_suppression_journals=(journal.name,),
        ))
        assert (root / "control" / "suppressions-archive" / journal.name).is_file()
        operator.change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="maintenance",
        ), capability=capability)
        assert service._control_state().pending_epoch_increments == 0
        signer = service._signer_key_id
        public = service._signing.public_key_bytes(signer)
        custody = IndependentRecoveryCustody(
            custody_dir, custody_id="archive-custody", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), trusted_public_keys={signer: public},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public, recovery_key=b"c" * 32)
        registered = owner.register(capability=capability)
        state = service._control_state()
        with pytest.raises(RecoveryAuthorityError, match="suppression enforcement must be sealed before activation"):
            change_mode_with_recovery(owner, ModeChangeRequest(
                target_mode="active", expected_control_revision=state.control_revision, reason="activate",
            ), operation_id="activate-with-archive", capability=capability)
        assert service._control_state() == state
        assert custody.current_sealed() == registered
        suppression_id = next(iter(owner._current_suppressions()[1])).suppression_id
        if domain == MemoryDomain.SEMANTIC:
            with pytest.raises(RecoveryAuthorityError, match="suppression requires semantic enforcement"):
                enforce_nonsemantic_suppression_with_recovery(
                    owner, suppression_id, operation_id="enforce-archive", capability=capability,
                )
            assert service._control_state() == state
            assert custody.current_sealed() == registered
            return
        enforced = enforce_nonsemantic_suppression_with_recovery(
            owner, suppression_id, operation_id="enforce-archive", capability=capability,
        )
        assert custody.current_sealed() == enforced
        change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="activate after archived suppression enforcement",
        ), operation_id="activate-after-archive", capability=capability)
        _assert_transcript_serving(service, root, "memory:unrelated")


def _assert_transcript_serving(service: StorageAdministrationService, root: Path, allowed_id: str) -> None:
    plane = MemoryPlaneService(
        record_store=service.memory_plane_store(), revoked_view=RefreshingRevokedIdentityView(root / "control"),
    )
    results = plane.query_runtime_memory(DomainRetrievalQuery(
        domain=MemoryDomain.TRANSCRIPT, scope=RetrievalScope(),
        namespace=RetrievalNamespace(memory_domain=MemoryDomain.TRANSCRIPT),
    ))
    assert [item.memory_id for item in results] == [allowed_id]


@pytest.mark.parametrize("commit_landed", [False, True])
def test_nonsemantic_suppression_enforcement_recovers_exact_partition_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, commit_landed: bool,
) -> None:
    root, custody_dir = tmp_path / "installation", tmp_path / "custody"
    custody_dir.mkdir(mode=0o700)
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch(tuple(
            CanonicalMemoryRecord(memory_id=key, text=key, domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED)
            for key in ("memory:restricted", "memory:visible")
        ))
        capability = mint_owner_capability(service, "owner")
        operator = StorageAdministrationOperator(service)
        operator.change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="prepare suppression enforcement",
        ), capability=capability)
        governance = GovernanceOperator(operator)
        request = governance.plan_forget(
            capability=capability, scope_note="forget the restricted transcript",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id="memory:restricted"),),
        )
        signer = service._signer_key_id
        public = service._signing.public_key_bytes(signer)
        custody = IndependentRecoveryCustody(
            custody_dir, custody_id="suppression-custody", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), trusted_public_keys={signer: public},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public, recovery_key=b"c" * 32)
        owner.register(capability=capability)
        before = apply_suppression_with_recovery(owner, request, operation_id="forget", capability=capability)
        record, = read_suppression_records(root / "control")
        suppression_id = record.suppression_id
        original_commit = PartitionWriteTransaction.commit

        def interrupt(transaction: PartitionWriteTransaction) -> None:
            if commit_landed:
                original_commit(transaction)
            raise OSError("interrupted enforcement transaction")

        with monkeypatch.context() as patch:
            patch.setattr(PartitionWriteTransaction, "commit", interrupt)
            with pytest.raises(OSError, match="interrupted enforcement transaction"):
                enforce_nonsemantic_suppression_with_recovery(
                    owner, suppression_id, operation_id="enforce", capability=capability,
                )
        pending = custody.current()
        assert pending.payload.state == "pending" and pending.payload.predecessor == before.digest()
        with pytest.raises(RecoveryAuthorityError, match="pending"):
            custody.current_sealed()
        assert service._control_state().pending_epoch_increments == 1
    with StorageAdministrationService(root) as service:
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public, recovery_key=b"c" * 32)
        enforced = enforce_nonsemantic_suppression_with_recovery(
            owner, suppression_id, operation_id="enforce", capability=capability,
        )
        assert enforced == custody.current_sealed()
        assert enforce_nonsemantic_suppression_with_recovery(
            owner, suppression_id, operation_id="enforce", capability=capability,
        ) == enforced
        assert service._control_state().pending_epoch_increments == 0
        directive, = service.memory_plane_store().list_records(source_kind="semantic_ingestion_revocation_directive")
        assert directive.content["suppression_id"] == suppression_id
        assert service.memory_plane_store().get_record("memory:restricted") is not None
        change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="activate after exact suppression enforcement",
        ), operation_id="activate", capability=capability)
        _assert_transcript_serving(service, root, "memory:visible")
