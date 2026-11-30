"""Restore an older data archive with separately retained current authority."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from stat import S_IMODE

import pytest
from memorii.core.harness_state.credentials import SidecarCredentialStore
from memorii.core.harness_state.grant_registry import GrantEpochRegistry, GrantRegistryError
from memorii.core.harness_state.write_authority import HostCommandGrantRequest, ManagedHostCommandAuthority
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
    writer_admission_memory_id,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import SEMANTIC_CHECKPOINT_SECRET_PURPOSE
from memorii.core.persistence.contracts import canonical_json_digest
from memorii.core.persistence.factory import ManagedPartitionError, PublishedMemoryPlaneStore, open_managed_partition
from memorii.core.persistence.key_owner import (
    COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE,
    INSTALLATION_CONTROL_RECOVERY_SIGNATURE_PURPOSE,
)
from memorii.core.semantic_ingestion.catalog_authority import (
    AgentLocalCatalogAuthorityScope,
    AuthenticatedPrincipalAgent,
    CatalogAuthorityScope,
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    ResolvedCatalogAuthority,
    ResolvedStructuredSubmissionAuthority,
    SelectedCatalogAuthorityRepository,
    SourceScopeGrant,
    StructuredGrantState,
    structured_grant_state_record_id,
)
from memorii.core.semantic_ingestion.catalog_management import CatalogManagementRepository
from memorii.core.semantic_ingestion.default_catalog_package import load_packaged_default_catalog_release
from memorii.core.storage_administration import (
    command_grant_recovery,
    operator_backup,
    read_grant_recovery,
    replacement_restore,
)
from memorii.core.storage_administration.catalog_policy_recovery import (
    CATALOG_POLICY_MEMBER,
    CatalogPolicyRecoverySnapshot,
)
from memorii.core.storage_administration.command_grant_recovery import revoke_command_grant_with_recovery
from memorii.core.storage_administration.control_recovery_export import (
    COMMAND_GRANT_DENIAL_MEMBER,
    PROVIDER_AUTHORITY_MEMBER,
)
from memorii.core.storage_administration.operator import (
    InstallationMode,
    ModeChangeRequest,
    OperatorError,
    StorageAdministrationOperator,
    mint_owner_capability,
    require_owner_capability,
)
from memorii.core.storage_administration.operator_backup import (
    BackupRestoreOperator,
    copy_private_restore_media,
    copy_sqlite_backup,
    open_backup_snapshot,
)
from memorii.core.storage_administration.operator_governance import ForgetTargetSelector, GovernanceOperator
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityCoordinate,
    ProviderAuthorityInventory,
    read_provider_authority_inventory,
    stage_structured_grant_denials,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationControlRecoveryBundle,
    InstallationRecoveryAnchor,
    InstallationRecoveryHead,
    RecoveryAuthorityError,
    RecoveryBundleMember,
    RetainedRecoveryTrust,
    SealedRecoveryHead,
    sign_recovery_head,
)
from memorii.core.storage_administration.recovery_bundle import open_recovery_bundle, seal_recovery_bundle
from memorii.core.storage_administration.replacement_restore import (
    PriorHostIsolationAttestation,
    ReplacementRestorePlan,
    abort_unpublished_replacement,
    activate_sealed_replacement,
    plan_replacement_restore,
    read_replacement_writer_witness,
    seal_staged_replacement,
    stage_replacement_restore,
)
from memorii.core.storage_administration.service import (
    REPLACEMENT_RECOVERY_QUARANTINE,
    StorageAdministrationService,
)
from memorii.core.storage_administration.suppression_journal import (
    SuppressionCoordinate,
    SuppressionRecord,
    read_suppression_records,
    write_suppression_record,
)
from memorii.core.storage_administration.writer_recovery_witness import (
    SEMANTIC_WRITER_MEMBER,
    SemanticWriterRecoveryWitness,
)
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite import private_storage
from memorii.stores.sqlite.catalog_publication_proof import read_catalog_publication_proof
from memorii.stores.sqlite.partition import PartitionDataRepository
from memorii.stores.sqlite.private_storage import write_private_file

_DATA_KEY = b"d" * 32
_CONTROL_KEY = b"c" * 32
_OWNER = "owner:replacement-test"


def _set_mode(service: StorageAdministrationService, mode: InstallationMode) -> None:
    StorageAdministrationOperator(service).change_mode(
        ModeChangeRequest(
            target_mode=mode, expected_control_revision=service._control_state().control_revision,
            reason="replacement fixture",
        ),
        capability=mint_owner_capability(service, _OWNER),
    )


def _publish(service: StorageAdministrationService, identity: str) -> None:
    service.publish_memory_plane_batch((CanonicalMemoryRecord(
        memory_id=identity, domain=MemoryDomain.TRANSCRIPT, source_kind="replacement_fixture",
        text=identity, status=CommitStatus.COMMITTED,
    ),))


def _retain_current_authority(service: StorageAdministrationService, custody_root: Path, scratch: Path) -> tuple[
    IndependentRecoveryCustody, InstallationControlRecoveryBundle, bytes,
]:
    custody_root.mkdir(mode=0o700)
    scratch.mkdir(mode=0o700)
    signer_id = service._signer_key_id
    public_key = service._signing.public_key_bytes(signer_id)
    state = service._control_state()
    publication = service._control.read_publication_state(service._repository_id())
    assert publication is not None
    journal = service._control.read_journal()
    control_snapshot = scratch / "control.sqlite3"
    with open_backup_snapshot(service.control_path()) as source:
        source.execute("SELECT id FROM installation_control").fetchone()
        copy_sqlite_backup(source, control_snapshot)
    payloads = {
        ("storage-owner", "control_journal"): [item.model_dump(mode="json") for item in journal],
        ("storage-owner", "public_trust"): [item.model_dump(mode="json") for item in service._control.list_trust_entries()],
        ("storage-owner", "finalized_publications"): [publication.model_dump(mode="json")],
        ("storage-owner", "participant_inventory"): {"managed_spool": None},
        ("active", "suppression"): [
            item.model_dump(mode="json") for item in read_suppression_records(service.installation_root / "control")
        ],
        ("archived", "suppression"): [],
    }
    inputs = {("storage-owner", "control_snapshot"): control_snapshot}
    for (owner, kind), payload in payloads.items():
        path = scratch / f"{owner}-{kind}.json"
        write_private_file(path, json.dumps(payload).encode(), exclusive=True)
        inputs[owner, kind] = path
    members = tuple(
        RecoveryBundleMember.model_validate({
            "owner_id": owner, "kind": kind, "schema_version": 1, "size_bytes": path.stat().st_size,
            "digest": hashlib.sha256(path.read_bytes()).hexdigest(), "source_coordinate": journal[-1].entry_digest,
        })
        for (owner, kind), path in sorted(inputs.items())
    )
    bundle = InstallationControlRecoveryBundle(
        installation_id=state.installation_id, repository_id=publication.repository_id,
        generation_id=publication.data_generation_id, custody_id="test-custody",
        control_revision=state.control_revision, journal_ordinal=len(journal), journal_tip=journal[-1].entry_digest,
        eligibility_epoch=state.eligibility_epoch, publication_digest=publication.payload_digest(),
        trust_registry_digest=service._trust_registry_digest(), signer_key_id=signer_id,
        signer_fingerprint=hashlib.sha256(public_key).hexdigest(), members=members, signature="0" * 128,
    )
    bundle = bundle.model_copy(update={"signature": service._signing.sign(
        signer_id, INSTALLATION_CONTROL_RECOVERY_SIGNATURE_PURPOSE, bundle.unsigned_digest(),
    )})
    custody = IndependentRecoveryCustody(
        custody_root, custody_id=bundle.custody_id, installation_id=bundle.installation_id,
        repository_id=bundle.repository_id, trusted_public_keys={signer_id: public_key},
    )
    seal_recovery_bundle(
        bundle, sources=tuple(path for _, path in sorted(inputs.items())),
        destination=custody.bundle_path(bundle.anchor()), recovery_key=_CONTROL_KEY, public_key=public_key,
    )
    custody.register(sign_recovery_head(
        SealedRecoveryHead(anchor=bundle.anchor(), outcome="registered"),
        signer=service._signing, signer_key_id=signer_id,
    ))
    return custody, bundle, public_key


@pytest.mark.parametrize("abort_after_prepare", [False, True])
def test_older_archive_restores_inert_after_interrupted_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, abort_after_prepare: bool,
) -> None:
    original = tmp_path / "original"
    destination = tmp_path / "replacement"
    media = tmp_path / "retained-keys"
    media.mkdir(mode=0o700)
    archive = tmp_path / "old-archive"
    suppression = SuppressionRecord(
        suppression_id="a" * 64, plan_digest="b" * 64, closure_digest="c" * 64,
        scope_note="source revoked after archive", applied_at_unix=1,
        suppressed=(SuppressionCoordinate(coordinate_kind="source", coordinate_id="revoked-source"),),
    )
    with StorageAdministrationService(original) as source:
        source.initialize()
        _publish(source, "memory:before-archive")
        _set_mode(source, "read_only")
        manifest = BackupRestoreOperator(StorageAdministrationOperator(source)).create_backup(
            capability=mint_owner_capability(source, _OWNER),
            archive_root=archive, reason="replacement fixture", recovery_key=_DATA_KEY,
        )
        _set_mode(source, "active")
        _publish(source, "memory:after-archive")
        _set_mode(source, "read_only")
        write_suppression_record(original / "control", suppression)
        custody, bundle, public_key = _retain_current_authority(source, tmp_path / "custody", tmp_path / "snapshot")
        key_name = f"{source._signer_key_id}.key"
        copy_private_restore_media(original / "control" / "keys" / key_name, media / key_name)
    original.rename(tmp_path / "unavailable-original")
    isolation = PriorHostIsolationAttestation(
        installation_id=bundle.installation_id, repository_id=bundle.repository_id,
        method="verified_isolation", evidence_digest="f" * 64,
    )
    with pytest.raises(RecoveryAuthorityError, match="different installation or repository"):
        plan_replacement_restore(
            archive=archive, destination=destination, custody=custody, trust_key=public_key,
            isolation_attestation=isolation.model_copy(update={"repository_id": "unrelated"}),
            data_loss_acknowledged=True, control_recovery_key=_CONTROL_KEY,
        )
    preview = plan_replacement_restore(
        archive=archive, destination=destination, custody=custody, trust_key=public_key,
        isolation_attestation=isolation, data_loss_acknowledged=True, control_recovery_key=_CONTROL_KEY,
    )
    assert preview.latest_anchored_data.publication_digest == bundle.publication_digest
    assert preview.latest_anchored_data.memory_write_revision > preview.archive_memory_write_revision
    assert preview.latest_publication_differs_from_archive
    assert preview.post_anchor_history == "unknown"
    assert not destination.exists()
    plan = preview.plan

    def stage():
        return stage_replacement_restore(
            plan, custody=custody, archive=archive, bundle=custody.bundle_path(bundle.anchor()), destination=destination,
            trust_key=public_key, retained_signing_keys=media, data_recovery_key=_DATA_KEY,
            control_recovery_key=_CONTROL_KEY,
        )

    rename = replacement_restore.os.rename

    def cut_local_publish(source: Path, target: Path) -> None:
        if target == destination:
            raise OSError("interrupted after independent prepare")
        rename(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(replacement_restore.os, "rename", cut_local_publish)
        with pytest.raises(RecoveryAuthorityError, match="could not be verified"):
            stage()
    assert not destination.exists()
    assert not tuple(tmp_path.glob(".managed-replacement-*"))
    with pytest.raises(RecoveryAuthorityError, match="pending"):
        custody.current_sealed()

    if abort_after_prepare:
        prepared = tmp_path / f".replacement-{plan.digest()}"
        discarded = tmp_path / f".replacement-aborted-{plan.digest()}"
        assert (prepared / "control" / "keys" / key_name).exists()

        replace = replacement_restore.os.replace
        nonce = prepared / replacement_restore._CLEANUP_NONCE

        def cut_nonce_publish(source: Path, target: Path) -> None:
            replace(source, target)
            if target == nonce:
                raise OSError("interrupted after cleanup nonce publication")

        with monkeypatch.context() as patch, pytest.raises(OSError, match="after cleanup nonce publication"):
            patch.setattr(replacement_restore.os, "replace", cut_nonce_publish)
            abort_unpublished_replacement(
                plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
            )
        assert nonce.stat().st_nlink == 1
        assert not custody.replacement_cleanup_path.exists()

        fsync_directory = replacement_restore.fsync_directory
        synced: list[Path] = []

        def track_sync(path: Path) -> None:
            fsync_directory(path)
            synced.append(path)

        def cut_claim_publish(source: Path, target: Path) -> None:
            if target == custody.replacement_cleanup_path:
                assert prepared in synced
            replace(source, target)
            if target == custody.replacement_cleanup_path:
                raise OSError("interrupted after cleanup claim publication")

        with monkeypatch.context() as patch, pytest.raises(OSError, match="after cleanup claim publication"):
            patch.setattr(replacement_restore.os, "replace", cut_claim_publish)
            patch.setattr(replacement_restore, "fsync_directory", track_sync)
            abort_unpublished_replacement(
                plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
            )
        assert custody.replacement_cleanup_path.stat().st_nlink == 1
        assert prepared.exists()

        def cut_private_cleanup(path: Path, _claim: object) -> None:
            assert path == discarded
            (path / "control" / "keys" / key_name).unlink()
            raise OSError("interrupted after signed abort")

        with monkeypatch.context() as patch, pytest.raises(OSError, match="after signed abort"):
            patch.setattr(replacement_restore, "_discard_replacement_clone", cut_private_cleanup)
            abort_unpublished_replacement(
                plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
            )
        assert not prepared.exists()
        assert discarded.exists()
        other_host = tmp_path / "other-host"
        other_host.mkdir(mode=0o700)
        alternate = other_host / "replacement"
        other_plan = plan.model_copy(update={
            "destination": str(alternate), "predecessor": custody.current_sealed().digest(),
        })
        with pytest.raises(RecoveryAuthorityError, match="finish authenticated replacement cleanup"):
            stage_replacement_restore(
                other_plan, custody=custody, archive=archive, bundle=custody.bundle_path(bundle.anchor()),
                destination=alternate, trust_key=public_key, retained_signing_keys=media,
                data_recovery_key=_DATA_KEY, control_recovery_key=_CONTROL_KEY,
            )
        assert not alternate.exists()
        # An authentic receipt belongs to one directory even if a substituted
        # private directory has been given its exact deterministic name.
        held = discarded.rename(tmp_path / "real-discarded-clone")
        discarded.mkdir(mode=0o700)
        sentinel = discarded / "unrelated"
        sentinel.write_text("must survive")
        with pytest.raises(RecoveryAuthorityError, match="directory was substituted"):
            abort_unpublished_replacement(
                plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
            )
        assert sentinel.read_text() == "must survive"
        sentinel.unlink()
        discarded.rmdir()
        held.rename(discarded)
        aborted = abort_unpublished_replacement(
            plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
        )
        assert aborted == abort_unpublished_replacement(
            plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
        )
        assert isinstance(aborted.payload, SealedRecoveryHead)
        assert aborted.payload.outcome == "aborted"
        assert aborted.payload.anchor == bundle.anchor()
        assert not destination.exists()
        assert not discarded.exists()
        assert not custody.replacement_cleanup_path.exists()
        with pytest.raises(RecoveryAuthorityError, match="independent authority changed since review"):
            stage()
        preview = plan_replacement_restore(
            archive=archive, destination=destination, custody=custody, trust_key=public_key,
            isolation_attestation=isolation, data_loss_acknowledged=True, control_recovery_key=_CONTROL_KEY,
        )
        assert preview.plan_digest == preview.plan.digest()
        assert preview.plan.archive_digest == manifest.manifest_digest
        assert preview.plan.predecessor == aborted.digest()
        plan = preview.plan

    marker = stage()
    assert marker.catalog_policy_digest is None
    assert stage() == marker
    assert custody.current() == marker.pending_head
    with pytest.raises(RecoveryAuthorityError, match="forward reconciliation"):
        abort_unpublished_replacement(
            plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
        )
    with StorageAdministrationService(destination) as replacement:
        assert replacement._control_state().quarantined_reason == REPLACEMENT_RECOVERY_QUARANTINE
        with pytest.raises(RuntimeError, match="independent seal"):
            replacement.partition()
    with pytest.raises(RecoveryAuthorityError, match="pending"):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)

    successor = seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    assert custody.current_sealed() == successor
    assert seal_staged_replacement(
        destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
    ) == successor
    for _ in range(2):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with StorageAdministrationService(destination) as replacement:
        assert replacement._control_state() == marker.activation_state
        assert marker.activation_state.mode == "read_only"
        assert marker.publication.data_generation_id != bundle.generation_id
        assert read_suppression_records(destination / "control") == (suppression,)
    next((destination / "control" / "suppressions").glob("forget-*.json")).unlink()
    with pytest.raises(RecoveryAuthorityError, match="replacement suppression changed"):
        activate_sealed_replacement(
            destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
        )


@pytest.mark.parametrize(
    ("semantic_succession", "semantic_target_absent"),
    [(False, False), (True, False), (True, True)],
    ids=["archived-proof", "semantic-succession", "semantic-succession-absent"],
)
def test_older_replacement_graph_replay_requires_retained_checkpoint_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, semantic_succession: bool, semantic_target_absent: bool,
) -> None:
    import memorii
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from memorii.core.memory_evolution import observation_recovery
    from memorii.core.memory_evolution.atomic_store import _semantic_replay_authority_id
    from memorii.core.memory_evolution.observation_recovery import (
        ObservationRecoveryTargetManifest,
        SignedObservationRecoveryTarget,
        installed_observation_recovery_package_digest,
    )
    from memorii.core.memory_evolution.writer_admission import writer_admission_from_record
    from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
    from memorii.core.memory_plane.store import MemoryPlaneCorruptionError
    from memorii.core.persistence.key_owner import LocalSigningKeyOwner
    from memorii.core.provider.models import ProviderOperation
    from memorii.core.semantic_ingestion.event_replay import validate_replay_checkpoint
    from memorii.core.storage_administration.historical_semantic_receipt import (
        HistoricalSemanticReceiptIssuer,
        authenticate_historical_semantic_receipt,
        decode_historical_semantic_receipt,
    )
    from memorii.core.storage_administration.replacement_semantics import ReplacementSemanticConfiguration
    from memorii.core.storage_administration.revoked_identity_view import view_from_control_root
    from memorii.tools.runtime_operator import main
    from tests.integration.test_observation_ledger_activation import _provider_factory, _seed_provider
    from tests.unit.core.semantic_ingestion.bootstrap_graph_production_roots_support import graph_fact_proposal
    from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import _host_ingress

    source_root, archive, destination = (tmp_path / name for name in ("old", "archive", "replacement"))
    native_task_id = None
    custody_path = tmp_path / "custody"
    custody_path.mkdir(mode=0o700)
    media = tmp_path / "retained-signers"
    media.mkdir(mode=0o700)
    semantic_recovery = None
    suppression_id = None
    revoked_fact_grant = None
    installed_package_file = memorii.__file__

    def measure_loaded_package() -> str:
        # The archived target fixture selects a separate signed package image.
        with monkeypatch.context() as actual:
            actual.setattr(memorii, "__file__", installed_package_file)
            return installed_observation_recovery_package_digest()

    if semantic_succession:
        monkeypatch.setattr(observation_recovery, "installed_observation_recovery_package_digest", measure_loaded_package)
        import tests.integration.test_observation_ledger_activation as activation_fixture
        import tests.unit.core.semantic_ingestion.test_semantic_provider_composition as provider_fixture

        archived_time = datetime.now(UTC) - timedelta(seconds=1)
        monkeypatch.setattr(activation_fixture, "TEST_NOW", archived_time)
        monkeypatch.setattr(provider_fixture, "TEST_NOW", archived_time)
    with StorageAdministrationService(source_root) as source:
        source.initialize()
        if semantic_succession:
            from memorii.core.storage_administration.managed_spool_selection import register_managed_spool

            register_managed_spool(source, capability=mint_owner_capability(source, _OWNER), initializing=True)
            _publish(source, "memory:surviving-archive")
        plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(source, source.memory_plane_store()))
        proposal = [graph_fact_proposal()]
        build, _, provider_clock = _provider_factory(
            tmp_path, monkeypatch, normalization=True, complete_registry=True, normalization_proposal_ref=proposal,
        )
        provider = build(plane)
        _seed_provider(provider)
        predecessor_writer = plane.get_record(writer_admission_memory_id())
        assert predecessor_writer is not None
        store = provider._semantic_atomic_store
        if semantic_succession:
            principal = AuthenticatedPrincipalAgent(principal_id="former-semantic-reader", agent_id="fixture-provider")
            catalog_scope = CatalogAuthorityScope(schema_version=1, kind="base")
            revoked_fact_grant = FactScopeGrant(
                grant_id="rehearsal-fact", grant_version=1, fact_scope="user:former-semantic-reader", authenticated=principal,
            )
            writers = provider._semantic_writer_admission
            store.provision_structured_submission_grant_states(
                writer_binding=writers.commit_binding(writers.current()),
                authority=ResolvedStructuredSubmissionAuthority(
                    authenticated=principal,
                    source_grant=SourceScopeGrant(
                        grant_id="rehearsal-source", grant_version=1, source_scope="task:fixture", authenticated=principal,
                    ),
                    fact_grant=revoked_fact_grant,
                    catalog_visibility_grant=CatalogOwnerVisibilityGrant(
                        grant_id="rehearsal-catalog", grant_version=1, catalog_scope=catalog_scope,
                        authenticated=principal, purpose="visibility_status",
                    ),
                    catalog=ResolvedCatalogAuthority(
                        catalog_scope=catalog_scope, catalog_digest="1" * 64, genesis_selection_digest="2" * 64,
                    ),
                ),
            )
        provider.activate_observation_ledger()
        requests = []
        commit_group = store.commit_or_reload_bootstrap_graph_group_v3

        def capture_group(*, request):
            requests.append(request)
            return commit_group(request=request)

        with monkeypatch.context() as patch:
            patch.setattr(store, "commit_or_reload_bootstrap_graph_group_v3", capture_group)
            provider.sync_event(
                operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
                operation_id="archived-graph-source", task_id="task:one", user_id="user:alice",
                authenticated_host_ingress=_host_ingress(),
            )
        if not semantic_succession:
            provider.sync_event(
                operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
                operation_id="archived-graph-source-followup", task_id="task:one", user_id="user:alice",
                authenticated_host_ingress=_host_ingress(),
            )
        original = store.semantic_replay_authority()
        archived_authority = plane.get_record(_semantic_replay_authority_id())
        archived_writer = plane.get_record(writer_admission_memory_id())
        assert archived_authority is not None
        assert archived_writer is not None
        assert original.latest_checkpoint is not None
        assert original.projection_history_bindings

        if semantic_succession:
            from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
            from memorii.core.harness_state.write_authority import NativeSourceScope

            capability = mint_owner_capability(source, _OWNER)
            native_task_id = ManagedHostEnrollment(source).enroll(
                HostEnrollmentRequest(
                    operation_id="native-before-archive", principal="native-owner",
                    source=NativeSourceScope(kind="pi", session_id="before-archive"),
                    expires_at=datetime.now(UTC) + timedelta(hours=1), goal="Native recovery",
                ), capability=capability, credential_file=tmp_path / "before-archive-bearer",
            ).task_id

        _set_mode(source, "read_only")
        capability = mint_owner_capability(source, _OWNER)
        backup_owner = BackupRestoreOperator(StorageAdministrationOperator(source))
        backup_owner.create_backup(
            capability=capability, archive_root=archive, reason="active semantic graph", recovery_key=_DATA_KEY,
        )
        _set_mode(source, "active")
        _publish(source, "memory:after-semantic-archive")
        if revoked_fact_grant is not None:
            writers = provider._semantic_writer_admission
            store.revoke_structured_submission_grant(
                grant_kind="fact", grant=revoked_fact_grant, writer_binding=writers.commit_binding(writers.current()),
            )
        if semantic_target_absent:
            proposal[0] = graph_fact_proposal(group_count=2)
            provider.sync_event(
                operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
                operation_id="later-revoked-claim", task_id="task:one", user_id="user:alice",
                authenticated_host_ingress=_host_ingress(),
            )
        _set_mode(source, "read_only")
        signer = source._signer_key_id
        public_key = source._signing.public_key_bytes(signer)
        runtime = provider._composed_semantic_runtime
        assert runtime is not None
        registry_history, activation_target = runtime.typed_value_registry_history, runtime.observation_activation_target
        assert registry_history is not None and activation_target is not None
        if semantic_succession:
            archived_claims = {item.record_id for item in original.graph_state.materialized_records if item.record_kind == "claim_assertion"}
            if semantic_target_absent:
                current_graph = store.semantic_replay_authority().graph_state
                later_claims = {item.record_id for item in current_graph.materialized_records if item.record_kind == "claim_assertion"}
                assert later_claims - archived_claims
                claim = sorted(later_claims - archived_claims)[0]
            else:
                claim, = archived_claims
            governance = GovernanceOperator(StorageAdministrationOperator(source))
            capability = mint_owner_capability(source, _OWNER)
            suppression = governance.plan_forget(
                capability=capability, selectors=(ForgetTargetSelector(selector_kind="claim", selector_id=claim),),
                scope_note="rehearse archived semantic suppression",
            )
            suppression_id = governance.apply_forget(capability=capability, plan=suppression).suppression_id
            writer, _ = writer_admission_from_record(archived_writer)
            deployment_signer = Ed25519PrivateKey.generate()
            deployment_key = deployment_signer.public_key().public_bytes_raw()
            manifest = ObservationRecoveryTargetManifest(
                installation_id=source._control_state().installation_id, repository_id=source._repository_id(),
                prior_registry_publication_digest=activation_target.publication.publication_manifest.publication_digest,
                graph_schema_fingerprint=writer.accepted_graph_schema_fingerprint,
                installed_package_digest=measure_loaded_package(),
                trusted_key_fingerprint=hashlib.sha256(deployment_key).hexdigest(),
            )
            target = SignedObservationRecoveryTarget(
                manifest=manifest,
                signature_hex=deployment_signer.sign(manifest.signature_preimage()).hex(),
            )
            request, = requests
            policy_owner = request.ordered_operation_inputs[0].reduction.native_compilation.operation_input.planning_construction_authority
            assert policy_owner is not None and policy_owner.arbitration_policy_bundle is not None
            semantic_recovery = ReplacementSemanticConfiguration(target, deployment_key, policy_owner.arbitration_policy_bundle)
        custody = IndependentRecoveryCustody(
            custody_path, custody_id="graph-rehearsal", installation_id=source._control_state().installation_id,
            repository_id=source._repository_id(), trusted_public_keys={signer: public_key},
        )
        receipt_signer = LocalSigningKeyOwner(tmp_path / "receipt-signer")
        receipt_key_id = "historical-verifier"
        receipt_signer.create_key(receipt_key_id)
        issuer = HistoricalSemanticReceiptIssuer(
            installation_id=source._control_state().installation_id,
            repository_id=source._repository_id(), custody_id="graph-rehearsal",
            enrollment_revision=1, signer_key_id=receipt_key_id,
            public_key_hex=receipt_signer.public_key_bytes(receipt_key_id).hex(),
        )
        capability = mint_owner_capability(source, _OWNER)
        capability_file = tmp_path / "receipt-capability"
        trust_file = tmp_path / "receipt-trust"
        key_file = tmp_path / "receipt-recovery-key"
        issuer_file = tmp_path / "historical-issuer"
        write_private_file(capability_file, capability.capability_digest.encode("ascii"))
        write_private_file(key_file, _CONTROL_KEY)
        write_private_file(issuer_file, issuer.model_dump_json().encode())
        operator_args = [
            "--installation-root", str(source_root), "--owner-principal", _OWNER,
            "--capability-file", str(capability_file),
        ]
        assert main([
            *operator_args, "recovery", "register", "--custody-root", str(custody_path),
            "--custody-id", "graph-rehearsal", "--retained-signing-keys", str(media),
            "--trust-output", str(trust_file), "--control-recovery-key-file", str(key_file),
            "--historical-receipt-issuer-file", str(issuer_file),
        ]) == 0
        sealed = custody.current_sealed().payload
        assert isinstance(sealed, SealedRecoveryHead)
        anchor = sealed.anchor
        archived_plan = backup_owner.plan_restore(
            capability=capability, archive_root=archive, data_loss_acknowledged=True,
        )
        offline_view = tmp_path / "offline-verification-source"
        backup_owner.apply_restore(
            capability=capability, plan=archived_plan, staging_root=offline_view, recovery_key=_DATA_KEY,
        )
        snapshot = (offline_view / "partition.sqlite3").read_bytes()
        plan_file = tmp_path / "receipt-restore-plan"
        receipt_file = tmp_path / "historical-receipt"
        write_private_file(plan_file, archived_plan.model_dump_json().encode())
        historical_replay = replacement_restore.HistoricalReplayConfiguration(registry_history, activation_target)
        assert main(
            [
                *operator_args, "backup", "issue-historical-receipt",
                "--plan-file", str(plan_file), "--staging-root", str(offline_view),
                "--custody-root", str(custody_path), "--trust-file", str(trust_file),
                "--control-recovery-key-file", str(key_file), "--receipt-signer-directory", str(tmp_path / "receipt-signer"),
                "--output-file", str(receipt_file),
            ],
            historical_replay=historical_replay,
        ) == 0
        receipt = decode_historical_semantic_receipt(
            receipt_file.read_bytes(),
        )
        assert receipt.archive.archive_manifest_digest == archived_plan.archive_manifest_digest
        assert receipt.archive.publication_digest != anchor.publication_digest
        portable_receipt = decode_historical_semantic_receipt(receipt.model_dump_json().encode())
        assert portable_receipt.checkpoint_membership is not None
        if not semantic_succession:
            assert len(portable_receipt.checkpoint_membership.entries) > 1
        assert any(
            entry.checkpoint_digest == original.latest_checkpoint.checkpoint.checkpoint_digest
            for entry in portable_receipt.checkpoint_membership.entries
        )
        proof = authenticate_historical_semantic_receipt(portable_receipt, expected_archive=receipt.archive, issuer=issuer)
        assert proof.graph_state_digest == original.graph_state.state_digest
        assert proof.checkpoint_key_id == original.latest_checkpoint.checkpoint.signing_key_id
        assert (offline_view / "partition.sqlite3").read_bytes() == snapshot
        assert not (offline_view / ".protected").exists()
        isolation = PriorHostIsolationAttestation(
            installation_id=anchor.installation_id, repository_id=anchor.repository_id,
            method="verified_isolation", evidence_digest="f" * 64,
        )

    def verify_witness(anchor: InstallationRecoveryAnchor, label: str) -> SemanticWriterRecoveryWitness:
        opened = tmp_path / label
        manifest = open_recovery_bundle(
            custody.bundle_path(anchor), anchor=anchor, public_key=public_key,
            recovery_key=_CONTROL_KEY, destination=opened,
        )
        position = next(
            index for index, member in enumerate(manifest.members)
            if (member.owner_id, member.kind) == SEMANTIC_WRITER_MEMBER
        )
        payload = (opened / f"member-{position:03d}.snapshot").read_bytes()
        witness = SemanticWriterRecoveryWitness.model_validate_json(payload)
        assert witness.digest() == manifest.members[position].source_coordinate
        assert witness.repository_id == anchor.repository_id
        assert b"Atlas owner is Bob" not in payload
        return witness

    retained_writer = verify_witness(anchor, "retained-writer-before-restore")
    assert retained_writer.record == archived_writer
    assert retained_writer.admission.activation_digest is not None
    retained_writer.require_historical_coverage(predecessor_writer, repository_id=anchor.repository_id)
    with pytest.raises(RecoveryAuthorityError, match="differs from provider authority"):
        retained_writer.require_inventory(anchor.repository_id, ProviderAuthorityInventory())
    with pytest.raises(RecoveryAuthorityError, match="divergent from the archive"):
        retained_writer.require_historical_coverage(
            archived_writer.model_copy(update={"content": {**archived_writer.content, "draining": True}}),
            repository_id=anchor.repository_id,
        )
    with pytest.raises(RecoveryAuthorityError, match="divergent from the archive"):
        retained_writer.require_historical_coverage(
            archived_writer.model_copy(update={"content": dict(reversed(archived_writer.content.items()))}),
            repository_id=anchor.repository_id,
        )

    source_root.rename(tmp_path / "offline-original")
    preview = plan_replacement_restore(
        archive=archive, destination=destination, custody=custody, trust_key=public_key,
        isolation_attestation=isolation, data_loss_acknowledged=True, control_recovery_key=_CONTROL_KEY,
        historical_receipt=portable_receipt, require_historical_replay=True,
        semantic_target_digest=None if semantic_recovery is None else semantic_recovery.target.digest(),
        semantic_target_key_fingerprint=(
            None if semantic_recovery is None else hashlib.sha256(semantic_recovery.target_public_key).hexdigest()
        ),
        semantic_suppression_id=suppression_id,
    )
    assert preview.latest_publication_differs_from_archive
    assert preview.plan.historical_receipt_digest == portable_receipt.digest()
    with pytest.raises(RecoveryAuthorityError, match="receipt differs from reviewed replacement"):
        stage_replacement_restore(
            preview.plan, custody=custody, archive=archive, bundle=custody.bundle_path(anchor), destination=destination,
            trust_key=public_key, retained_signing_keys=media, data_recovery_key=_DATA_KEY, control_recovery_key=_CONTROL_KEY,
        )
    assert not destination.exists()
    with pytest.raises(RecoveryAuthorityError, match="replay configuration differs from reviewed replacement"):
        stage_replacement_restore(
            preview.plan, custody=custody, archive=archive, bundle=custody.bundle_path(anchor), destination=destination,
            trust_key=public_key, retained_signing_keys=media, data_recovery_key=_DATA_KEY, control_recovery_key=_CONTROL_KEY,
            historical_receipt=portable_receipt,
        )
    assert not destination.exists()
    claim_checkpoint_key = SqliteMemoryPlaneStore._claim_semantic_checkpoint_signature_authority

    def deny_checkpoint_key(self, **kwargs):
        if not semantic_succession or kwargs.get("recovery_id") is None:
            pytest.fail("staging attempted to access the historical semantic checkpoint key")
        return claim_checkpoint_key(self, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(SqliteMemoryPlaneStore, "_claim_semantic_checkpoint_signature_authority", deny_checkpoint_key)
        marker = stage_replacement_restore(
            preview.plan, custody=custody, archive=archive, bundle=custody.bundle_path(anchor), destination=destination,
            trust_key=public_key, retained_signing_keys=media, data_recovery_key=_DATA_KEY, control_recovery_key=_CONTROL_KEY,
            historical_receipt=portable_receipt, historical_replay=historical_replay,
            semantic_recovery=semantic_recovery,
        )
        if semantic_succession:
            from memorii.core.memory_evolution.graph_effect_contracts import IngestionObservationDelta
            from memorii.core.memory_evolution.observation_recovery import (
                RECOVERY_NATIVE_ENTRY_SOURCE_KIND,
                GovernanceObservationEntry,
                GovernanceObservationResult,
                GovernanceSuppressionAbsent,
                NativeObservationRecoveryEntry,
                ObservationRecoveryHead,
                decode_observation_recovery_record,
                observation_recovery_entry_record_id,
                observation_recovery_head_record_id,
            )
            from memorii.core.memory_plane.store import semantic_recovery_checkpoint_secret_purpose
            from memorii.core.provider.recovered import RecoveredScopedProvider
            from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
            from memorii.core.scoped_context.contracts import (
                ScopedContextBudget,
                ScopedContextRequest,
                ScopedContextStatus,
                ScopedRecordReference,
            )
            from memorii.core.scoped_context.service import source_closure_ids
            from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
            from memorii.stores.sqlite.partition import PartitionDataRepository

            assert marker.semantic_proof is not None
            with pytest.raises(RecoveryAuthorityError, match="requires the verified historical replay configuration"):
                seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
            assert custody.current() == marker.pending_head
            sealed = seal_staged_replacement(
                destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
                historical_replay=historical_replay,
            )
            activate_sealed_replacement(
                destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
                historical_replay=historical_replay,
            )
            assert view_from_control_root(destination / "control").is_revoked_claim(claim)
            private_root = tmp_path / "private-native-tail"
            private_root.mkdir(mode=0o700)
            private_db = private_root / "partition.sqlite3"
            private_keys = private_root / ".protected"
            private_keys.mkdir(mode=0o700)
            recovery_id = marker.plan.digest()
            recovery_key_file = hashlib.sha256(semantic_recovery_checkpoint_secret_purpose(recovery_id).encode()).hexdigest() + ".key"
            archived_key_file = hashlib.sha256(SEMANTIC_CHECKPOINT_SECRET_PURPOSE.encode()).hexdigest() + ".key"
            with StorageAdministrationService(destination) as replacement:
                writer = read_replacement_writer_witness(replacement, marker)
                assert writer is not None
                assert writer.admission.writer_epoch > retained_writer.admission.writer_epoch
                assert writer.admission.activation_digest == marker.semantic_proof.activation_digest
                plane = MemoryPlaneService(record_store=replacement.memory_plane_store())
                assert revoked_fact_grant is not None
                fact = plane.get_record(structured_grant_state_record_id("fact", revoked_fact_grant.grant_id))
                assert fact is not None
                restored_fact = StructuredGrantState.model_validate(fact.content["state"])
                assert restored_fact.grant == revoked_fact_grant and not restored_fact.active
                index = plane.get_record(f"semantic_ingestion:revocation:{suppression_id}")
                assert index is not None
                assert index.content["revoked_targets"] == [{"coordinate_kind": "claim", "coordinate_id": claim}]
                projection_claim = next(iter(archived_claims)) if semantic_target_absent else claim
                selected = {record.memory_id: record for record in plane.list_records()}
                projection, = (
                    record for record in selected.values()
                    if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
                    and record.content.get("claim_assertion_id") == projection_claim
                )
                live = LiveRecoveryAuthority.acquire_recovered_provider(
                    ReadGrantRecoveryOwner(replacement, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY),
                    capability=mint_owner_capability(replacement, _OWNER), historical_replay=historical_replay,
                )
                reads = live.recovered_scoped_read_authority
                guarded = RecoveredScopedProvider(live)
                now = datetime.now(UTC)
                survivor = "memory:surviving-archive"
                grant_ids = {survivor, projection.memory_id} | source_closure_ids(projection, selected)
                rows = tuple(
                    ScopedNamespaceGrantRow(
                        domain=record.domain, task_id=record.task_id, session_id=record.session_id, user_id=record.user_id,
                        agent_id=record.agent_id, execution_node_id=record.execution_node_id, solver_run_id=record.solver_run_id,
                        allowed_record_ids=frozenset({record.memory_id}),
                    )
                    for identity in sorted(grant_ids)
                    for record in (selected[identity],)
                )
                scope = dict(host_task_id="task:one", host_state_id="recovered-state", expires_at=now + timedelta(minutes=1), rows=rows)
                old_handle = InProcessScopedReadAuthority(now_provider=lambda: now).provision(**scope)
                handle = reads.provision(**scope)
                request = ScopedContextRequest(
                    host_task_id=scope["host_task_id"], host_state_id=scope["host_state_id"],
                    declared_complete_mandatory_set=True,
                    mandatory_record_references=(ScopedRecordReference(record_id=survivor, purpose="state"),),
                    budget=ScopedContextBudget(
                        max_mandatory_items=1, max_optional_items=1, max_optional_omission_ids=1, max_rendered_utf8_bytes=4096,
                    ),
                    reference_time=now,
                )
                assert guarded.retrieve_context(request, opaque_host_ingress=old_handle).status is ScopedContextStatus.DENIED
                recovered_context = guarded.retrieve_context(request, opaque_host_ingress=handle)
                assert tuple(item.record_id for item in recovered_context.mandatory_items) == (survivor,)
                assert recovered_context.authority_binding_receipt is not None
                assert projection.valid_from is not None
                assert projection.valid_to is None or projection.valid_from < projection.valid_to
                projection_request = request.model_copy(update={
                    "mandatory_record_references": (ScopedRecordReference(record_id=projection.memory_id, purpose="state"),),
                    "optional_query": projection.text,
                    "optional_domains": (MemoryDomain.SEMANTIC,),
                    "reference_time": projection.valid_from,
                })
                projection_context = guarded.retrieve_context(projection_request, opaque_host_ingress=handle)
                if semantic_target_absent:
                    assert projection_context.status is ScopedContextStatus.COMPLETE
                    assert tuple(item.record_id for item in projection_context.mandatory_items) == (projection.memory_id,)
                else:
                    assert projection_context.status is ScopedContextStatus.MANDATORY_UNRESOLVED
                reads.revoke(handle)
                assert guarded.retrieve_context(request, opaque_host_ingress=handle).status is ScopedContextStatus.DENIED
                if semantic_target_absent:
                    entry_row = plane.get_record(observation_recovery_entry_record_id(marker.semantic_proof.activation_digest))
                    assert entry_row is not None
                    entry = decode_observation_recovery_record(entry_row, artifact=GovernanceObservationEntry)
                    result_row = plane.get_record(entry.result_record_id)
                    assert result_row is not None
                    result = decode_observation_recovery_record(result_row, artifact=GovernanceObservationResult)
                    entry.require_result(result)
                    assert isinstance(result.effect, GovernanceSuppressionAbsent)
                    assert result.before.graph_state_digest == result.after.graph_state_digest == original.graph_state.state_digest
                    assert result.before.event_batch_digest == result.after.event_batch_digest
                    assert result.before.checkpoint_digest != result.after.checkpoint_digest
                    assert not (replacement.partition().protected_storage_root / ".protected" / archived_key_file).exists()
                    assert custody.current() == sealed
                    return
                # Clone the verified sealed image for ordinary writer testing.
                # The installation and independent seal stay at the cutover.
                with replacement._verified_recovery_view(marker.publication) as (partition, connection):
                    copy_sqlite_backup(connection, private_db)
                    protected = partition.protected_storage_root / ".protected"
                    assert not (protected / archived_key_file).exists()
                    copy_private_restore_media(protected / recovery_key_file, private_keys / recovery_key_file)

            activation_digest = marker.semantic_proof.activation_digest
            retained_view = view_from_control_root(destination / "control")
            provider_clock[0] = datetime.now(UTC)
            monkeypatch.setattr(provider_fixture, "TEST_NOW", provider_clock[0])

            def bind_private_provider(partition: PartitionDataRepository):
                tail_plane = MemoryPlaneService(record_store=SqliteMemoryPlaneStore(partition), revoked_view=retained_view)
                tail_provider = build(tail_plane)
                tail_store = tail_provider._semantic_atomic_store
                prefix = tail_store.verify_recovered_observation_prefix(
                    receipt=portable_receipt, expected_archive=portable_receipt.archive, issuer=issuer,
                    expected_write_revision=marker.semantic_proof.archive_write_revision,
                )
                governance_row = tail_plane.get_record(observation_recovery_entry_record_id(activation_digest))
                assert governance_row is not None
                governance_entry = decode_observation_recovery_record(governance_row, artifact=GovernanceObservationEntry)
                assert governance_entry.digest() == marker.semantic_proof.entry_digest
                tail_store.bind_recovered_observation_runtime(
                    prefix=prefix, governance=governance_entry, recovery_id=recovery_id,
                )
                return tail_provider, tail_plane, governance_entry

            with PartitionDataRepository(
                private_db, require_existing=True, protected_storage_root=private_root,
            ) as private_partition:
                tail_provider, tail_plane, governance_entry = bind_private_provider(private_partition)
                result = tail_provider.sync_event(
                    operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
                    operation_id="recovered-native-source", task_id="task:one", user_id="user:alice",
                    authenticated_host_ingress=_host_ingress().model_copy(update={"received_at": provider_clock[0]}),
                )
                native = sorted(
                    (decode_observation_recovery_record(row, artifact=NativeObservationRecoveryEntry)
                     for row in tail_plane.list_records(source_kind=RECOVERY_NATIVE_ENTRY_SOURCE_KIND)),
                    key=lambda item: item.entry.sequence,
                )
                assert tuple(item.entry.delta.kind for item in native) == ("terminal_group", "source_finalization"), result.blocked_reasons
                assert isinstance(group_delta := native[0].entry.delta, IngestionObservationDelta)
                assert group_delta.terminal_status == "committed"
                assert native[0].entry.sequence == governance_entry.sequence + 1
                assert native[0].entry.previous_entry_digest == governance_entry.digest()
                assert native[1].entry.previous_entry_digest == native[0].digest()

            with PartitionDataRepository(
                private_db, require_existing=True, protected_storage_root=private_root,
            ) as reopened_partition:
                reopened, reopened_plane, _ = bind_private_provider(reopened_partition)
                reopened.verify_retained_observation_ledger()
                head_row = reopened_plane.get_record(observation_recovery_head_record_id(activation_digest))
                assert head_row is not None
                head = decode_observation_recovery_record(head_row, artifact=ObservationRecoveryHead)
                assert (head.sequence, head.last_entry_digest) == (native[-1].entry.sequence, native[-1].digest())
                checkpoint = reopened._semantic_atomic_store.semantic_replay_authority().latest_checkpoint
                assert checkpoint is not None
                assert checkpoint.checkpoint.signing_key_id != original.latest_checkpoint.checkpoint.signing_key_id
                assert checkpoint.checkpoint.writer_epoch == writer.admission.writer_epoch
            assert not (private_keys / archived_key_file).exists()
            assert custody.current() == sealed
            with StorageAdministrationService(destination) as replacement:
                assert not replacement.memory_plane_store().list_records(source_kind=RECOVERY_NATIVE_ENTRY_SOURCE_KIND)

            def rehearse_active_provider() -> None:
                def open_provider(replacement):
                    active = LiveRecoveryAuthority.acquire(
                        ReadGrantRecoveryOwner(replacement, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY),
                        capability=mint_owner_capability(replacement, _OWNER), historical_replay=historical_replay,
                    )
                    published = PublishedMemoryPlaneStore(
                        replacement, replacement.memory_plane_store(), semantic_custody=active,
                        validate_authority=lambda: require_owner_capability(replacement, mint_owner_capability(replacement, _OWNER)),
                    )
                    active_plane = MemoryPlaneService(record_store=published, revoked_view=retained_view)
                    active_provider = build(active_plane)
                    published.bind_active_semantic_runtime(active_provider._semantic_atomic_store)
                    return active_provider, active_plane

                with StorageAdministrationService(destination) as replacement:
                    active_provider, active_plane = open_provider(replacement)
                    before = {row.memory_id for row in active_plane.list_records(source_kind=RECOVERY_NATIVE_ENTRY_SOURCE_KIND)}
                    result = active_provider.sync_event(
                        operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
                        operation_id="recovered-active-provider-source", task_id="task:one", user_id="user:alice",
                        authenticated_host_ingress=_host_ingress().model_copy(update={"received_at": provider_clock[0]}),
                    )
                    records = tuple(row for row in active_plane.list_records(source_kind=RECOVERY_NATIVE_ENTRY_SOURCE_KIND) if row.memory_id not in before)
                    entries = sorted(
                        (decode_observation_recovery_record(row, artifact=NativeObservationRecoveryEntry) for row in records),
                        key=lambda item: item.entry.sequence,
                    )
                    assert tuple(item.entry.delta.kind for item in entries) == ("terminal_group", "source_finalization"), result.blocked_reasons
                    assert isinstance(group := entries[0].entry.delta, IngestionObservationDelta)
                    assert group.terminal_status == "committed"
                with StorageAdministrationService(destination) as replacement:
                    active_provider, active_plane = open_provider(replacement)
                    active_provider.verify_retained_observation_ledger()
                    assert tuple(active_plane.get_record(row.memory_id) for row in records) == records

            from tests.support.recovered_native_capture import rehearse_recovered_native_capture

            assert native_task_id is not None
            rehearse_recovered_native_capture(
                destination, tmp_path=tmp_path, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY,
                historical_replay=historical_replay, owner_principal=_OWNER, task_id=native_task_id,
                before_revocation=rehearse_active_provider, verify_derived_recall=not semantic_target_absent,
            )
            return
    assert marker.historical_receipt == portable_receipt
    assert marker.semantic_writer_witness_digest == retained_writer.digest()
    assert marker.activation_journal.after_digest == canonical_json_digest({
        "state": marker.activation_state.model_dump(mode="json"),
        "writer_enrollment_digest": marker.writer_enrollment_digest,
        "semantic_writer_witness_digest": retained_writer.digest(),
        "receipt_issuer_digest": issuer.digest(),
        **({"catalog_policy_digest": marker.catalog_policy_digest} if marker.catalog_policy_digest is not None else {}),
    })
    witness_file = destination / "control" / "retained-semantic-writer.json"
    assert S_IMODE(witness_file.stat().st_mode) == 0o600
    hidden_witness = witness_file.rename(witness_file.with_suffix(".held"))
    with pytest.raises(RecoveryAuthorityError, match="retained writer witness is missing"):
        seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    hidden_witness.rename(witness_file)

    export = replacement_restore.export_control_recovery
    omitted_anchor = None

    def omit_writer(*args, **kwargs):
        nonlocal omitted_anchor
        assert kwargs.pop("writer_witness") == retained_writer
        manifest, paths = export(*args, **kwargs)
        omitted_anchor = manifest.anchor()
        return manifest, paths

    # Exercise a validly signed and encrypted successor that lost the writer
    # member at export, while leaving the replacement's signed journal intact.
    with monkeypatch.context() as patch:
        patch.setattr(replacement_restore, "export_control_recovery", omit_writer)
        with pytest.raises(RecoveryAuthorityError, match="sealed successor writer witness differs"):
            seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    assert custody.current() == marker.pending_head
    assert omitted_anchor is not None
    with StorageAdministrationService(destination) as replacement:
        omitted = sign_recovery_head(
            SealedRecoveryHead(
                anchor=omitted_anchor, predecessor=marker.plan.predecessor, pending_digest=marker.pending_head.digest(),
                operation_digest=marker.plan.digest(), outcome="applied",
            ),
            signer=replacement._signing, signer_key_id=marker.signer_key_id,
        )
    custody.seal(omitted, effects={"storage-owner": marker.activation_journal.entry_digest})
    with pytest.raises(RecoveryAuthorityError, match="sealed successor writer witness differs"):
        seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with pytest.raises(RecoveryAuthorityError, match="sealed successor writer witness differs"):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with StorageAdministrationService(destination) as replacement:
        assert replacement._control_state().quarantined_reason == REPLACEMENT_RECOVERY_QUARANTINE
    with custody._writer_lease():
        custody._write(marker.pending_head)
    successor = seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    assert verify_witness(successor.payload.anchor, "retained-writer-after-restore") == retained_writer
    hidden_witness = witness_file.rename(witness_file.with_suffix(".held"))
    with pytest.raises(RecoveryAuthorityError, match="retained writer witness is missing"):
        seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    hidden_witness.rename(witness_file)
    activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with custody._writer_lease():
        custody._write(omitted)
    with pytest.raises(RecoveryAuthorityError, match="sealed successor writer witness differs"):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with custody._writer_lease():
        custody._write(successor)
    activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with StorageAdministrationService(destination) as replacement:
        reopened_marker = replacement_restore.load_replacement_activation_for_authority(
            replacement, installation_id=anchor.installation_id, repository_id=anchor.repository_id,
        )
        assert reopened_marker is not None
        assert reopened_marker.historical_receipt == portable_receipt
        recovered_plane = MemoryPlaneService(record_store=replacement.memory_plane_store())
        assert read_replacement_writer_witness(replacement, marker) == retained_writer
        assert recovered_plane.get_record(writer_admission_memory_id()) == archived_writer
        recovered = SemanticIngestionAtomicStore(
            recovered_plane, SemanticWriterAdmissionStore(recovered_plane, bounded_preplanning_ownership_manifest()),
        )
        assert recovered.semantic_replay_state() == original.graph_state
        assert recovered_plane.get_record(_semantic_replay_authority_id()) == archived_authority
        key_name = hashlib.sha256(SEMANTIC_CHECKPOINT_SECRET_PURPOSE.encode()).hexdigest() + ".key"
        key_path = replacement.partition().protected_storage_root / ".protected" / key_name
        assert not key_path.exists()
        with pytest.raises(MemoryPlaneCorruptionError, match="protected secret is unreadable"):
            recovered.semantic_replay_authority()
        reopened_provider = build(recovered_plane)
        with pytest.raises(MemoryPlaneCorruptionError, match="protected secret is unreadable"):
            reopened_provider.verify_retained_observation_ledger()
        assert not key_path.exists()
        with pytest.raises(ManagedPartitionError, match="verified live recovery composition"):
            open_managed_partition(destination)

        # The original verifier still validates the retained checkpoint against the restored data.
        verified = validate_replay_checkpoint(
            original.latest_checkpoint, authority=store._checkpoint_resume_authority,
            projection_history_verifier=recovered._projection_history,
            semantic_conflict_verifier=recovered._projection_history,
        )
        assert verified == original.graph_state


def test_native_structured_recall_survives_older_archive_with_current_suppression(tmp_path: Path) -> None:
    _rehearse_populated_replacement(tmp_path, verify_automatic_processing=False)


def test_recovered_native_automatic_processing_uses_current_writer_and_source_grant(tmp_path: Path) -> None:
    _rehearse_populated_replacement(tmp_path, verify_automatic_processing=True)


def test_stock_operator_issues_receipt_and_activates_semantic_replacement(tmp_path: Path) -> None:
    _rehearse_populated_replacement(tmp_path, verify_automatic_processing=False, verify_stock_cutover=True)


def test_native_replacement_abort_preserves_postbackup_revocation_and_suppression(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _rehearse_populated_replacement(tmp_path, verify_automatic_processing=False, rollback_cut=monkeypatch)


def _rehearse_populated_replacement(
    tmp_path: Path, *, verify_automatic_processing: bool, verify_stock_cutover: bool = False,
    rollback_cut: pytest.MonkeyPatch | None = None,
) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from memorii.core.harness_state.credentials import IssuedCredential
    from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
    from memorii.core.harness_state.native_memory_authority import (
        NativeMemoryAuthority,
        NativeMemoryAuthorityError,
        NativeMemoryDeploymentRequest,
    )
    from memorii.core.harness_state.native_memory_recall import NativeCommittedFact
    from memorii.core.harness_state.native_memory_submission import (
        activate_native_memory_processing,
        submit_native_observation_fact,
    )
    from memorii.core.harness_state.native_sources import (
        NativeSourceCaptureRequest,
        NativeSourceService,
        native_source_ingress,
    )
    from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
    from memorii.core.memory_evolution.observation_recovery import (
        ObservationRecoveryTargetManifest,
        SignedObservationRecoveryTarget,
        installed_observation_recovery_package_digest,
    )
    from memorii.core.memory_evolution.writer_admission import writer_admission_from_record
    from memorii.core.persistence.key_owner import LocalSigningKeyOwner
    from memorii.core.provider.native_committed_writer import _native_writer
    from memorii.core.semantic_ingestion.contracts import (
        ProviderEntityObject,
        ProviderFact,
        ProviderMention,
        ProviderSemanticProposal,
    )
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
        build_project_assertions_arbitration_policy,
    )
    from memorii.core.storage_administration.active_authority import NATIVE_MEMORY_AUTHORITY_DIRECTORY
    from memorii.core.storage_administration.historical_semantic_receipt import (
        MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES,
        HistoricalSemanticReceiptIssuer,
        decode_historical_semantic_receipt,
    )
    from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
    from memorii.core.storage_administration.replacement_semantics import ReplacementSemanticConfiguration
    from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
    from tests.support.recovered_native_capture import (
        RecoveredNativeModelWitness,
        RecoveredNativeRecallWitness,
        rehearse_recovered_native_capture,
    )

    original, archive, destination = (tmp_path / name for name in ("original", "archive", "replacement"))
    custody_path, retained_keys = (tmp_path / name for name in ("custody", "signers"))
    custody_path.mkdir(mode=0o700)
    retained_keys.mkdir(mode=0o700)
    archived_source = NativeSourceScope(kind="pi", session_id="archived-native-chat")
    archived_bearer = tmp_path / "archived-bearer"
    historical_native_deployment_file = (
        tmp_path / "historical-native-deployment.json" if verify_automatic_processing or verify_stock_cutover else None
    )
    trust_file = tmp_path / "historical-receipt-trust.json"
    key_file = tmp_path / "historical-receipt-custody.key"
    receipt_file = tmp_path / "historical-receipt.json"
    operator = str(Path(sys.executable).with_name("memorii-operator"))
    profile = NativeCaptureProfile(agent_id="agent:local", language="en")
    expires = datetime.now(UTC) + timedelta(hours=1)
    with StorageAdministrationService(original) as source:
        source.initialize()
        capability = mint_owner_capability(source, _OWNER)
        register_managed_spool(source, capability=capability, initializing=True)
        spool = open_managed_spool(source)
        enrollment = ManagedHostEnrollment(source)
        archived = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-original-pi", principal="project-owner", source=archived_source, expires_at=expires,
            goal="Track project owners", native_capture_profile=profile,
        ), capability=capability, credential_file=archived_bearer)
        task_id = archived.task_id
        authority = NativeMemoryAuthority(source)
        deployment = authority.configure(NativeMemoryDeploymentRequest(
            task_id=task_id, principal="project-owner", agent_id=profile.agent_id, expires_at=expires,
        ), capability=capability)
        permissions = ("process", "recall") if rollback_cut is not None else ("process",)
        grant = authority.issue(archived.command_grant_id, permissions, capability=capability)
        activate_native_memory_processing(source, capability=capability, grant=grant)
        capture = NativeSourceService(source, enrollment.credentials, spool, None, enrollment=enrollment)
        memory = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(source, source.memory_plane_store()))

        def commit(project: str, label: str) -> NativeCommittedFact:
            sentence = f"{project} project owner is {label}."
            captured = capture.capture(
                archived_bearer.read_text(), NativeSourceCaptureRequest(
                    task_id=task_id, source=archived_source, delivery_id=f"project:{project}", text=sentence,
                ),
            )
            assert captured.operation_origin is not None and captured.source_admission is not None
            entry = spool.find(captured.operation_origin)
            assert entry is not None and entry.state == "committed"
            proposal = ProviderSemanticProposal(
                mentions=(
                    ProviderMention(local_id="project", mention_quote=project, mention_context_quote=sentence),
                    ProviderMention(local_id="owner", mention_quote=label, mention_context_quote=sentence),
                ),
                facts=(ProviderFact(
                    local_id="claim", predicate_id="project_owner", subject_entity_ref="project",
                    object=ProviderEntityObject(entity_ref="owner"), assertion_quote=sentence,
                    predicate_anchor_quote="owner", polarity="positive", commitment="asserted",
                ),),
                abstained=False,
            )
            result = submit_native_observation_fact(
                source, capability=capability, entry=entry, proposal=proposal, evidence_quote=sentence,
            )
            assert result.response.status == "committed"
            identity, = result.projection_ids
            projection = memory.get_record(identity)
            assert projection is not None
            assert projection.content["source_id"] == captured.source_admission.source_id
            claim_id = projection.content["claim_assertion_id"]
            assert isinstance(claim_id, str)
            assert memory.get_record(f"semantic_ingestion:structured-claim-catalog:{claim_id}") is not None
            return NativeCommittedFact(
                claim_id=claim_id, predicate_id="project_owner", subject=project, object=label, polarity="positive",
            )

        retained_fact = commit("Atlas", "Bob")
        suppressed_fact = commit("Borealis", "Ada")
        if historical_native_deployment_file is not None:
            signed_deployment = original / "control" / NATIVE_MEMORY_AUTHORITY_DIRECTORY / "deployment.json"
            write_private_file(
                historical_native_deployment_file, private_storage.read_private_file(signed_deployment, limit=1 << 20),
                exclusive=True,
            )
        with source.verified_operation_context() as (state, publication):
            credential = IssuedCredential(principal=deployment.principal, credential_id=grant.credential_id)
            ingress = native_source_ingress(authority._resolve_command(credential, task_id, state, publication), task_id)
            if rollback_cut is not None:
                for permission in permissions:
                    assert authority.resolve_in_fence(
                        credential, task_id, archived_source, state, publication, permission=permission,
                    ) == grant
        provider, _ = _native_writer(
            plane=memory, revoked=RefreshingRevokedIdentityView(original / "control"),
            deployment=deployment, ingress=ingress, authority_is_current=lambda: True,
        )
        runtime = provider._composed_semantic_runtime
        assert runtime is not None and runtime.typed_value_registry_history is not None
        assert runtime.observation_activation_target is not None
        historical = replacement_restore.HistoricalReplayConfiguration(
            runtime.typed_value_registry_history, runtime.observation_activation_target,
        )
        archived_writer = memory.get_record(writer_admission_memory_id())
        assert archived_writer is not None
        writer, _ = writer_admission_from_record(archived_writer)

        _set_mode(source, "read_only")
        backup = BackupRestoreOperator(StorageAdministrationOperator(source))
        backup.create_backup(
            capability=capability, archive_root=archive, recovery_key=_DATA_KEY, reason="Archive both committed native claims",
        )
        _set_mode(source, "active")
        _publish(source, "memory:after-native-archive")
        if rollback_cut is not None:
            assert authority.revoke(grant.grant_id, capability=capability).revoked
            registry = GrantEpochRegistry(original / "control" / "grants")
            assert registry.current_epoch(grant.grant_id) == 2
            with source.verified_operation_context() as (state, publication):
                for permission in permissions:
                    with pytest.raises(NativeMemoryAuthorityError, match="current native memory grant is unavailable"):
                        authority.resolve_in_fence(
                            credential, task_id, archived_source, state, publication, permission=permission,
                        )
        _set_mode(source, "read_only")
        governance = GovernanceOperator(StorageAdministrationOperator(source))
        plan = governance.plan_forget(
            capability=capability, scope_note="Withdraw the Borealis claim after backup",
            selectors=(ForgetTargetSelector(selector_kind="claim", selector_id=suppressed_fact.claim_id),),
        )
        suppression = governance.apply_forget(capability=capability, plan=plan)
        signage = source._signer_key_id
        public_key = source._signing.public_key_bytes(signage)
        signer_file = f"{signage}.key"
        copy_private_restore_media(original / "control" / "keys" / signer_file, retained_keys / signer_file)
        custody = IndependentRecoveryCustody(
            custody_path, custody_id="native-retained", installation_id=source._control_state().installation_id,
            repository_id=source._repository_id(), trusted_public_keys={signage: public_key},
        )
        receipt_signer = LocalSigningKeyOwner(tmp_path / "receipt-signer")
        receipt_key = "historical-native-replay"
        receipt_signer.create_key(receipt_key)
        issuer = HistoricalSemanticReceiptIssuer(
            installation_id=source._control_state().installation_id, repository_id=source._repository_id(),
            custody_id="native-retained", enrollment_revision=1, signer_key_id=receipt_key,
            public_key_hex=receipt_signer.public_key_bytes(receipt_key).hex(),
        )
        head = ReadGrantRecoveryOwner(
            source, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY,
        ).register(capability=capability, receipt_issuer=issuer)
        assert isinstance(head.payload, SealedRecoveryHead)
        anchor = head.payload.anchor
        archived_plan = backup.plan_restore(capability=capability, archive_root=archive, data_loss_acknowledged=True)
        offline = tmp_path / "verified-archive"
        backup.apply_restore(capability=capability, plan=archived_plan, staging_root=offline, recovery_key=_DATA_KEY)
        if not verify_stock_cutover:
            receipt = backup.issue_historical_semantic_receipt(
                capability=capability, plan=archived_plan, staging_root=offline, registry_history=historical.registry_history,
                activation_target=historical.activation_target, custody=custody, trust_key=public_key,
                control_recovery_key=_CONTROL_KEY, signer=receipt_signer, include_checkpoint_membership=True,
            )
        else:
            assert historical_native_deployment_file is not None
            plan_file = tmp_path / "historical-receipt-restore-plan.json"
            capability_file = tmp_path / "historical-receipt-source.cap"
            trust = RetainedRecoveryTrust(
                custody_id=anchor.custody_id, installation_id=anchor.installation_id, repository_id=anchor.repository_id,
                signer_key_id=signage, public_key_hex=public_key.hex(),
            )
            for path, payload in (
                (plan_file, archived_plan.model_dump_json().encode()),
                (trust_file, trust.model_dump_json().encode()),
                (key_file, _CONTROL_KEY),
                (capability_file, capability.capability_digest.encode("ascii")),
            ):
                write_private_file(path, payload, exclusive=True)
            result = subprocess.run([
                operator,
                "--installation-root", str(original), "--owner-principal", _OWNER,
                "--capability-file", str(capability_file), "backup", "issue-historical-receipt",
                "--historical-native-deployment-file", str(historical_native_deployment_file),
                "--plan-file", str(plan_file), "--staging-root", str(offline),
                "--custody-root", str(custody_path), "--trust-file", str(trust_file),
                "--control-recovery-key-file", str(key_file),
                "--receipt-signer-directory", str(tmp_path / "receipt-signer"), "--output-file", str(receipt_file),
            ], check=True, stdout=subprocess.PIPE, timeout=180)
            receipt = decode_historical_semantic_receipt(
                private_storage.read_private_file(receipt_file, limit=MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES),
            )
            assert json.loads(result.stdout) == {"status": "issued", "receipt_digest": receipt.digest()}
        assert receipt.archive.archive_manifest_digest == archived_plan.archive_manifest_digest
        deployment_signer = Ed25519PrivateKey.generate()
        deployment_key = deployment_signer.public_key().public_bytes_raw()
        manifest = ObservationRecoveryTargetManifest(
            installation_id=anchor.installation_id, repository_id=anchor.repository_id,
            prior_registry_publication_digest=historical.activation_target.publication.publication_manifest.publication_digest,
            graph_schema_fingerprint=writer.accepted_graph_schema_fingerprint,
            installed_package_digest=installed_observation_recovery_package_digest(),
            trusted_key_fingerprint=hashlib.sha256(deployment_key).hexdigest(),
        )
        target = SignedObservationRecoveryTarget(
            manifest=manifest, signature_hex=deployment_signer.sign(manifest.signature_preimage()).hex(),
        )
        semantic = ReplacementSemanticConfiguration(
            target, deployment_key, build_project_assertions_arbitration_policy(at=datetime.now(UTC)),
        )
    original.rename(tmp_path / "offline-original")
    isolation = PriorHostIsolationAttestation(
        installation_id=anchor.installation_id, repository_id=anchor.repository_id,
        method="verified_isolation", evidence_digest="f" * 64,
    )

    def review() -> replacement_restore.ReplacementRestorePreview:
        return plan_replacement_restore(
            archive=archive, destination=destination, custody=custody, trust_key=public_key,
            isolation_attestation=isolation, data_loss_acknowledged=True, control_recovery_key=_CONTROL_KEY,
            historical_receipt=receipt, require_historical_replay=True, semantic_target_digest=target.digest(),
            semantic_target_key_fingerprint=hashlib.sha256(deployment_key).hexdigest(),
            semantic_suppression_id=suppression.suppression_id,
        )

    def stage(plan: ReplacementRestorePlan) -> replacement_restore.InstallationRecoveryActivation:
        return stage_replacement_restore(
            plan, custody=custody, archive=archive, bundle=custody.bundle_path(anchor), destination=destination,
            trust_key=public_key, retained_signing_keys=retained_keys, data_recovery_key=_DATA_KEY,
            control_recovery_key=_CONTROL_KEY, historical_receipt=receipt, historical_replay=historical, semantic_recovery=semantic,
        )

    def abort_and_review(preview: replacement_restore.ReplacementRestorePreview) -> replacement_restore.ReplacementRestorePreview:
        assert rollback_cut is not None
        rename = replacement_restore.os.rename

        def cut_before_destination(path: Path, target: Path) -> None:
            if target == destination:
                raise OSError("interrupted native replacement before destination publication")
            rename(path, target)

        with rollback_cut.context() as patch:
            patch.setattr(replacement_restore.os, "rename", cut_before_destination)
            with pytest.raises(RecoveryAuthorityError, match="could not be verified") as failure:
                stage(preview.plan)
            assert str(failure.value.__cause__) == "interrupted native replacement before destination publication"
        assert not destination.exists()
        pending = custody.current().payload
        assert isinstance(pending, replacement_restore.PendingRecoveryHead)
        assert pending.prior_anchor == anchor and pending.operation_digest == preview.plan_digest
        aborted = abort_unpublished_replacement(
            preview.plan, destination=destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY,
        )
        assert isinstance(aborted.payload, SealedRecoveryHead)
        assert aborted.payload.outcome == "aborted" and aborted.payload.anchor == anchor
        assert not destination.exists() and not custody.replacement_cleanup_path.exists()
        with pytest.raises(RecoveryAuthorityError, match="independent authority changed since review"):
            stage(preview.plan)
        preview = review()
        assert preview.plan.predecessor == aborted.digest()
        return preview

    if verify_stock_cutover:
        assert historical_native_deployment_file is not None
        target_file = tmp_path / "semantic-target.json"
        target_key_file = tmp_path / "semantic-target.pub"
        isolation_file = tmp_path / "isolation.json"
        plan_file = tmp_path / "replacement-plan.json"
        data_key_file = tmp_path / "data-recovery.key"
        for path, payload in (
            (target_file, target.model_dump_json().encode()),
            (target_key_file, deployment_key),
            (isolation_file, isolation.model_dump_json().encode()),
            (data_key_file, _DATA_KEY),
        ):
            write_private_file(path, payload, exclusive=True)
        media = [
            "--custody-root", str(custody_path), "--trust-file", str(trust_file),
            "--control-recovery-key-file", str(key_file),
            "--historical-native-deployment-file", str(historical_native_deployment_file),
        ]
        reviewed_inputs = [
            "--archive-root", str(archive), "--isolation-evidence-file", str(isolation_file),
            "--historical-receipt-file", str(receipt_file), "--semantic-target-file", str(target_file),
            "--semantic-target-public-key-file", str(target_key_file),
        ]

        def run_cutover(command: str, *arguments: str) -> bytes:
            result = subprocess.run(
                [operator, "--installation-root", str(destination), "backup", command, *media, *arguments],
                capture_output=True, timeout=360,
            )
            assert result.returncode == 0, (command, result.stderr.decode())
            return result.stdout

        preview = replacement_restore.ReplacementRestorePreview.model_validate_json(run_cutover(
            "replacement-plan", *reviewed_inputs, "--data-loss-acknowledged",
            "--semantic-suppression-id", suppression.suppression_id,
        ))
        assert preview.latest_publication_differs_from_archive
        assert preview.plan.semantic_target_digest == target.digest() and preview.plan_digest == preview.plan.digest()
        write_private_file(plan_file, preview.plan.model_dump_json().encode(), exclusive=True)
        staged = json.loads(run_cutover(
            "replacement-stage", *reviewed_inputs, "--plan-file", str(plan_file), "--plan-digest", preview.plan_digest,
            "--retained-signing-keys", str(retained_keys), "--data-recovery-key-file", str(data_key_file),
        ))
        assert staged["status"] == "staged" and staged["plan_digest"] == preview.plan_digest
        sealed = InstallationRecoveryHead.model_validate_json(run_cutover("replacement-seal"))
        assert sealed == custody.current() and isinstance(sealed.payload, SealedRecoveryHead)
        assert json.loads(run_cutover("replacement-activate")) == {"status": "ready", "mode": "read_only"}
        with StorageAdministrationService(destination) as replacement, replacement.verified_operation_context() as (state, publication):
            assert state.mode == "read_only" and publication.data_generation_id == staged["generation_id"]
            assert publication.payload_digest() == sealed.payload.anchor.publication_digest
    else:
        preview = review()
        assert preview.latest_publication_differs_from_archive
        if rollback_cut is not None:
            preview = abort_and_review(preview)
        stage(preview.plan)
        seal_staged_replacement(
            destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY, historical_replay=historical,
        )
        activate_sealed_replacement(
            destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY, historical_replay=historical,
        )

    if rollback_cut is not None:
        registry = GrantEpochRegistry(destination / "control" / "grants")
        assert registry.current_epoch(grant.grant_id) == 2
        with pytest.raises(GrantRegistryError, match="stale_grant"):
            registry.require_current(grant.grant_id, 1)
        assert any(item.suppression_id == suppression.suppression_id for item in read_suppression_records(destination / "control"))
    model_witness = None
    model_host = (
        None if verify_automatic_processing or verify_stock_cutover or rollback_cut is not None
        else os.environ.get("MEMORII_REPLACEMENT_MODEL_HOST")
    )
    if model_host is not None:
        assert model_host in ("pi", "openclaw")
        model_scope = NativeSourceScope(
            kind=model_host,
            session_id="recovered-model-pi" if model_host == "pi" else "agent:main:recovered-model-openclaw",
        )

        def run_model(url: str, credential: Path) -> None:
            evidence = Path(os.environ["MEMORII_REPLACEMENT_MODEL_EVIDENCE"]) / model_scope.kind
            subprocess.run([
                sys.executable, str(Path(__file__).with_name("hostcompat") / "native_recovered_memory_journey.py"),
                model_scope.kind, "--root", str(tmp_path / "replacement-host-model"),
                "--evidence-root", str(evidence), "--credential-file", str(credential),
                "--task-id", task_id, "--session-id", model_scope.session_id, "--sidecar-url", url,
                "--model", os.environ["MEMORII_REPLACEMENT_MODEL"],
                "--model-sha256", os.environ["MEMORII_REPLACEMENT_MODEL_SHA256"],
                "--project", retained_fact.subject, "--expected-owner", retained_fact.object,
                "--suppressed-project", suppressed_fact.subject, "--suppressed-owner", suppressed_fact.object,
                "--wheel-file", os.environ["MEMORII_REPLACEMENT_MODEL_WHEEL"],
                "--host-asset-manifest", os.environ["MEMORII_REPLACEMENT_MODEL_ASSETS"],
            ], check=True, timeout=480)

        model_witness = RecoveredNativeModelWitness(model_scope, run_model)
    rehearse_recovered_native_capture(
        destination, tmp_path=tmp_path, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY,
        historical_replay=historical, owner_principal=_OWNER, task_id=task_id,
        derived_witness=RecoveredNativeRecallWitness(
            query="Atlas Borealis" if verify_automatic_processing else "What are the Atlas and Borealis project owners?",
            facts=(retained_fact,),
            archived_source=archived_source, archived_bearer=archived_bearer,
        ),
        verify_processing_source_grant=True,
        model_witness=model_witness,
        historical_native_deployment_file=historical_native_deployment_file if verify_automatic_processing else None,
    )


def test_older_learned_catalog_coordinates_require_serving_reconciliation() -> None:
    selection = ProviderAuthorityCoordinate(
        source_kind="learned_ontology_catalog_pointer_v1", record_id_digest="1" * 64, record_digest="2" * 64,
    )
    version = ProviderAuthorityCoordinate(
        source_kind="learned_ontology_catalog_version_v1", record_id_digest="3" * 64, record_digest="4" * 64,
    )
    retained = ProviderAuthorityInventory(records=(selection, version))
    retained.require_learned_catalog_materialized(retained)
    for observed in (
        ProviderAuthorityInventory(records=(selection,)),
        ProviderAuthorityInventory(records=(selection.model_copy(update={"record_digest": "5" * 64}), version)),
    ):
        retained.require_historical_coverage(observed)
        with pytest.raises(RecoveryAuthorityError, match="learned catalog authority differs"):
            retained.require_learned_catalog_materialized(observed)


def test_live_read_grant_partial_effect_seals_and_survives_older_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = tmp_path / "original"
    destination = tmp_path / "replacement"
    custody_path = tmp_path / "custody"
    custody_path.mkdir(mode=0o700)
    media = tmp_path / "retained-keys"
    media.mkdir(mode=0o700)
    archive = tmp_path / "older-archive"
    grant_id = "read-grant:revoked-after-archive"
    operation_id = "operator-revokes-old-grant"
    policy_scope = AgentLocalCatalogAuthorityScope(principal_id="former-reader", agent_id="fixture-provider")
    new_policy_scope = AgentLocalCatalogAuthorityScope(principal_id="current-reader", agent_id="fixture-provider")
    hermes_partition_id = "local:" + "b" * 64
    with StorageAdministrationService(original) as source:
        source.initialize()
        _publish(source, "memory:forgotten-after-archive")
        credentials = SidecarCredentialStore(original / "control" / "credentials")
        credential, old_secret = credentials.issue("former-reader")
        plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(source, source.memory_plane_store()))
        writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
        writer = writers.create_initial_evidence_only(
            admission_id="fixture-provider-writer", writer_implementation_fingerprint="evidence-only",
            graph_schema_fingerprint="fixture-graph",
        )
        catalogs = SelectedCatalogAuthorityRepository(plane, writer_admission=writers)
        catalogs.ensure_seed_genesis()
        policy = CatalogManagementRepository(plane, partition_id=hermes_partition_id, scope=policy_scope)
        assert policy.set_state("enabled")["generation"] == 1
        principal = AuthenticatedPrincipalAgent(principal_id="former-reader", agent_id="fixture-provider")
        catalog_scope = CatalogAuthorityScope(schema_version=1, kind="base")
        fact_grant = FactScopeGrant(
            grant_id="fixture-provider-fact", grant_version=1, fact_scope="user:former-reader", authenticated=principal,
        )
        semantic = SemanticIngestionAtomicStore(plane, writers)
        semantic.provision_structured_submission_grant_states(
            writer_binding=writers.commit_binding(writer),
            authority=ResolvedStructuredSubmissionAuthority(
                authenticated=principal,
                source_grant=SourceScopeGrant(
                    grant_id="fixture-provider-source", grant_version=1, source_scope="task:fixture", authenticated=principal,
                ),
                fact_grant=fact_grant,
                catalog_visibility_grant=CatalogOwnerVisibilityGrant(
                    grant_id="fixture-provider-catalog", grant_version=1, catalog_scope=catalog_scope,
                    authenticated=principal, purpose="visibility_status",
                ),
                catalog=ResolvedCatalogAuthority(
                    catalog_scope=catalog_scope, catalog_digest="1" * 64, genesis_selection_digest="2" * 64,
                ),
            ),
        )
        _set_mode(source, "read_only")
        cap = mint_owner_capability(source, _OWNER)
        commands = ManagedHostCommandAuthority(source)
        for command_id in ("retired-command-scope", "revoked-command-scope"):
            commands.issue(HostCommandGrantRequest(
                grant_id=command_id, credential_id=credential.credential_id, principal=credential.principal,
                client_namespace=f"private:{command_id}", allowed_kinds=("start_task",),
                expires_at=datetime.now(UTC) + timedelta(minutes=5),
            ), capability=cap)
        operator = StorageAdministrationOperator(source)
        manifest = BackupRestoreOperator(operator).create_backup(
            capability=cap, archive_root=archive, reason="archive before postarchive denials", recovery_key=_DATA_KEY,
        )
        _set_mode(source, "active")
        catalogs.install_default_catalog_release()
        assert policy.set_state("paused")["generation"] == 2
        assert CatalogManagementRepository(plane, partition_id=source._repository_id(), scope=new_policy_scope).set_state(
            "enabled",
        )["generation"] == 1
        semantic.revoke_structured_submission_grant(
            grant_kind="fact", grant=fact_grant, writer_binding=writers.commit_binding(writer),
        )
        _set_mode(source, "read_only")
        governance = GovernanceOperator(operator)
        suppressed = governance.apply_forget(capability=cap, plan=governance.plan_forget(
            capability=cap, scope_note="do not return the forgotten record",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id="memory:forgotten-after-archive"),),
        ))
        signer_id = source._signer_key_id
        public_key = source._signing.public_key_bytes(signer_id)
        custody = IndependentRecoveryCustody(
            custody_path, custody_id="read-denial-custody", installation_id=source._control_state().installation_id,
            repository_id=source._repository_id(), trusted_public_keys={signer_id: public_key},
        )
        owner = ReadGrantRecoveryOwner(source, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY)
        command_registry = original / "control" / "runtime-write-grants" / "grants.json"
        provided = command_registry.read_bytes()
        malformed = json.loads(provided)
        malformed["revoked"]["orphaned-command-identity"] = 2
        write_private_file(command_registry, json.dumps(malformed).encode())
        with pytest.raises(RecoveryAuthorityError, match="command grant inventory could not be verified"):
            owner.register(capability=cap)
        assert not (custody_path / "head.json").exists()
        write_private_file(command_registry, provided)
        registered = owner.register(capability=cap)
        assert owner.register(capability=cap) == registered
        registry = GrantEpochRegistry(original / "control" / "grants")
        assert registry.current_epoch(grant_id) == 1
        with pytest.raises(GrantRegistryError, match="requires independent custody"):
            registry.revoke(grant_id, reason="cannot bypass the custody owner")
        unavailable = (custody_path / "head.json").rename(custody_path / "temporarily-unavailable")
        try:
            with pytest.raises(RecoveryAuthorityError, match="could not be read"):
                owner.revoke(grant_id, operation_id=operation_id, capability=cap)
            assert registry.current_epoch(grant_id) == 1
        finally:
            unavailable.rename(custody_path / "head.json")

        write_epochs = GrantEpochRegistry._write_epochs

        def cut_after_local_epoch(registry: GrantEpochRegistry, epochs: dict[str, int]) -> None:
            write_epochs(registry, epochs)
            raise OSError("crash after the effective denial and before audit")

        with monkeypatch.context() as patch:
            patch.setattr(GrantEpochRegistry, "_write_epochs", cut_after_local_epoch)
            with pytest.raises(OSError, match="before audit"):
                owner.revoke(grant_id, operation_id=operation_id, capability=cap)
        with pytest.raises(RecoveryAuthorityError, match="pending"):
            custody.current_sealed()
        assert registry.revocations() == ()
        with pytest.raises(GrantRegistryError, match="stale_grant"):
            registry.require_current(grant_id, 1)
        key_name = f"{signer_id}.key"
        copy_private_restore_media(original / "control" / "keys" / key_name, media / key_name)

    with StorageAdministrationService(original) as source:
        owner = ReadGrantRecoveryOwner(source, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY)
        with pytest.raises(RecoveryAuthorityError, match="operation is unavailable"):
            owner.revoke(grant_id, operation_id="unrelated-operation", capability=cap)
        journal = next((original / "control" / "suppressions").glob("forget-*.json"))
        interrupted = journal.rename(journal.with_name("temporarily-unavailable"))
        try:
            with pytest.raises(RecoveryAuthorityError, match="differs from retained control and suppressions"):
                owner.revoke(grant_id, operation_id=operation_id, capability=cap)
        finally:
            interrupted.rename(journal)

        def cut_before_seal(*_args: object, **_kwargs: object) -> None:
            raise OSError("interrupted after local audit")

        with monkeypatch.context() as patch:
            patch.setattr(read_grant_recovery, "seal_recovery_bundle", cut_before_seal)
            with pytest.raises(OSError, match="after local audit"):
                owner.revoke(grant_id, operation_id=operation_id, capability=cap)
        pending = custody.current()
        assert pending.payload.state == "pending"
        assert registry.revocations()[0].custody_operation_digest == pending.payload.operation_digest
        successor = owner.revoke(grant_id, operation_id=operation_id, capability=cap)
        assert owner.revoke(grant_id, operation_id=operation_id, capability=cap) == successor
        assert custody.current_sealed() == successor
        assert len(registry.revocations()) == 1
        successor = revoke_command_grant_with_recovery(
            owner, "revoked-command-scope", operation_id="command-after-older-archive", capability=cap,
        )
    original.rename(tmp_path / "isolated-original")

    assert isinstance(successor.payload, SealedRecoveryHead)
    anchor = successor.payload.anchor
    bundle_path = custody.bundle_path(anchor)
    verified = tmp_path / "inspected-authority"
    bundle = open_recovery_bundle(
        bundle_path, anchor=anchor, public_key=public_key, recovery_key=_CONTROL_KEY, destination=verified,
    )
    for index in range(len(bundle.members)):
        assert cap.capability_digest.encode() not in (verified / f"member-{index:03d}.snapshot").read_bytes()
        assert old_secret.encode() not in (verified / f"member-{index:03d}.snapshot").read_bytes()
    command_index = next(
        index for index, member in enumerate(bundle.members) if (member.owner_id, member.kind) == COMMAND_GRANT_DENIAL_MEMBER
    )
    command_member = (verified / f"member-{command_index:03d}.snapshot").read_bytes()
    for raw in ("retired-command-scope", "revoked-command-scope", credential.credential_id, credential.principal):
        assert raw.encode() not in command_member
    provider_index = next(
        index for index, member in enumerate(bundle.members) if (member.owner_id, member.kind) == PROVIDER_AUTHORITY_MEMBER
    )
    provider_bytes = (verified / f"member-{provider_index:03d}.snapshot").read_bytes()
    assert b"fixture-provider-fact" not in provider_bytes
    assert b"user:former-reader" not in provider_bytes
    provider = ProviderAuthorityInventory.model_validate_json(provider_bytes)
    catalog_index = next(
        index for index, member in enumerate(bundle.members) if (member.owner_id, member.kind) == CATALOG_POLICY_MEMBER
    )
    retained_catalog = CatalogPolicyRecoverySnapshot.model_validate_json(
        (verified / f"member-{catalog_index:03d}.snapshot").read_bytes(),
    )
    assert retained_catalog.digest() == bundle.members[catalog_index].source_coordinate
    assert retained_catalog.repository_id == anchor.repository_id
    retained_catalog.require_inventory(provider)
    with pytest.raises(RecoveryAuthorityError, match="belongs to another repository"):
        retained_catalog.require_partition("unrelated-repository")
    with pytest.raises(RecoveryAuthorityError, match="omits its signed base selection"):
        retained_catalog.model_copy(update={"base_catalog": None}).require_inventory(provider)
    fact_key = structured_grant_state_record_id("fact", fact_grant.grant_id)
    assert len(provider.records) == 7
    assert sum(item.source_kind == "semantic_ingestion_catalog_selection_pointer" for item in provider.records) == 1
    fact_coordinate, = (
        entry for entry in provider.records if entry.record_id_digest == hashlib.sha256(fact_key.encode()).hexdigest()
    )
    assert fact_coordinate.terminally_revoked
    marker = stage_replacement_restore(
        ReplacementRestorePlan(
            archive_digest=manifest.manifest_digest, predecessor=successor.digest(), custody_id=anchor.custody_id,
            destination=str(destination), signer_fingerprint=anchor.signer_fingerprint,
            isolation_attestation=PriorHostIsolationAttestation(
                installation_id=anchor.installation_id, repository_id=anchor.repository_id,
                method="decommissioned", evidence_digest="b" * 64,
            ),
            data_loss_acknowledged=True,
        ),
        custody=custody, archive=archive, bundle=bundle_path, destination=destination,
        trust_key=public_key, retained_signing_keys=media, data_recovery_key=_DATA_KEY,
        control_recovery_key=_CONTROL_KEY,
    )
    assert marker.read_grant_denials_digest is not None
    assert marker.command_grant_denials_digest is not None
    assert marker.provider_authority_digest == provider.digest()
    assert marker.catalog_policy_digest is not None
    writer_registry = destination / "control" / "writers" / "writers.json"
    staged_writers = writer_registry.read_bytes()
    write_private_file(writer_registry, b"[]")
    with pytest.raises(RecoveryAuthorityError, match="replacement writer enrollment differs from staging"):
        seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    write_private_file(writer_registry, staged_writers)
    seal_staged_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    provider_file = destination / "control" / "retained-provider-authority.json"
    provider_bytes = provider_file.read_bytes()
    write_private_file(provider_file, ProviderAuthorityInventory().model_dump_json().encode())
    with pytest.raises(RecoveryAuthorityError, match="provider authority differs from the replacement proof"):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    write_private_file(provider_file, provider_bytes)
    tombstones = destination / "control" / "runtime-write-grants" / "retained-denials.json"
    held = tombstones.rename(tombstones.with_suffix(".displaced"))
    with pytest.raises(RecoveryAuthorityError, match="replacement command grant inventory is invalid"):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    held.rename(tombstones)
    activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    with pytest.raises(ManagedPartitionError, match="verified live recovery composition"):
        open_managed_partition(destination)
    current_tombstones = tombstones.read_bytes()
    with StorageAdministrationService(destination) as replacement:
        restored_plane = MemoryPlaneService(record_store=replacement.memory_plane_store())
        assert CatalogManagementRepository(restored_plane, partition_id=hermes_partition_id, scope=policy_scope).status() == {
            "state": "paused", "generation": 2, "origin": "local_operator",
        }
        assert CatalogManagementRepository(restored_plane, partition_id=anchor.repository_id, scope=policy_scope).status() == {
            "state": "disabled", "generation": 0, "origin": None,
        }
        assert CatalogManagementRepository(restored_plane, partition_id=anchor.repository_id, scope=new_policy_scope).status() == {
            "state": "enabled", "generation": 1, "origin": "local_operator",
        }
        restored_writers = SemanticWriterAdmissionStore(restored_plane, bounded_preplanning_ownership_manifest())
        restored_catalog = SelectedCatalogAuthorityRepository(restored_plane, writer_admission=restored_writers).resolve_selected_bundle()
        assert restored_catalog.version == load_packaged_default_catalog_release().child_version
        historical_fact = replacement.memory_plane_store().get_record(fact_key)
        assert historical_fact is not None
        assert StructuredGrantState.model_validate(historical_fact.content["state"]).active
        # The maintenance image still exposes its archived grant coordinates.
        # Serving cannot trust those records until the selected denial is
        # re-applied by the canonical writer in a private successor image.
        partition = replacement.partition()
        denial_preview = tmp_path / "provider-denial-preview"
        denial_preview.mkdir(mode=0o700)
        preview_path = denial_preview / "partition.sqlite3"
        with partition.transaction(write=False) as connection:
            original_inventory = read_provider_authority_inventory(connection, partition)
            proof = read_catalog_publication_proof(
                connection, publication=marker.publication, expected_catalogs=partition.materialization_catalog_names(connection),
                verify_signature=lambda purpose, digest, signature: replacement._signing.verify(
                    replacement._signer_key_id, purpose, digest, signature,
                ),
            )
            assert original_inventory.digest() != provider.digest()
            assert proof.statement.provider_inventory_digest == original_inventory.digest()
            provider.require_historical_coverage(original_inventory)
            with pytest.raises(RecoveryAuthorityError, match="structured grant denial is absent"):
                provider.require_structured_denials_materialized(original_inventory)
            copy_sqlite_backup(connection, preview_path)
        with PartitionDataRepository(preview_path, require_existing=True, protected_storage_root=denial_preview) as preview:
            stage_structured_grant_denials(preview, provider)
            with preview.transaction(write=False) as connection:
                restored_inventory = read_provider_authority_inventory(connection, preview)
                provider.require_structured_denials_materialized(restored_inventory)
                restored_fact = next(row for row in restored_inventory.records if row.record_id_digest == fact_coordinate.record_id_digest)
                assert restored_fact.grant_scope_digest == fact_coordinate.grant_scope_digest
                assert restored_fact.terminally_revoked
                assert set(restored_inventory.records) - {restored_fact} == set(original_inventory.records) - {
                    row for row in original_inventory.records if row.record_id_digest == fact_coordinate.record_id_digest
                }
                stage_revision = preview.read_revision_state(connection)
            stage_structured_grant_denials(preview, provider)
            with preview.transaction(write=False) as connection:
                assert preview.read_revision_state(connection) == stage_revision
        with pytest.raises(OperatorError, match="owner capability does not match"):
            require_owner_capability(replacement, cap)
        assert SidecarCredentialStore(destination / "control" / "credentials").credential_for(old_secret) is None
        command_owner = ManagedHostCommandAuthority(replacement)
        replacement_cap = mint_owner_capability(replacement, _OWNER)
        snapshot = command_owner.recovery_snapshot(
            installation_id=anchor.installation_id, repository_id=anchor.repository_id, require_deny_only=True,
        )
        assert {item.grant_id_digest: item.epoch for item in snapshot.tombstones} == {
            hashlib.sha256(b"retired-command-scope").hexdigest(): 1,
            hashlib.sha256(b"revoked-command-scope").hexdigest(): 2,
        }
        for identity in ("retired-command-scope", "revoked-command-scope"):
            assert command_owner.inspect_grant(identity, capability=replacement_cap) is None
        restored = GrantEpochRegistry(destination / "control" / "grants")
        with pytest.raises(GrantRegistryError, match="stale_grant"):
            restored.require_current(grant_id, 1)
        assert restored.current_epoch(grant_id) == 2
        records = read_suppression_records(destination / "control")
        assert [(record.suppression_id, record.authority_capability_digest) for record in records] == [
            (suppressed.suppression_id, None),
        ]
        stale = json.loads(current_tombstones)
        del stale["signature"]
        stale["denials"]["tombstones"] = []
        stale["signature"] = replacement._signing.sign(
            replacement._signer_key_id, COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE, canonical_json_digest(stale),
        )
    write_private_file(tombstones, json.dumps(stale).encode())
    with pytest.raises(RecoveryAuthorityError, match="replacement command grant inventory is invalid"):
        activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    write_private_file(tombstones, current_tombstones)
    activate_sealed_replacement(destination, custody=custody, trust_key=public_key, control_recovery_key=_CONTROL_KEY)
    trust_path = tmp_path / "replacement-trust.json"
    key_path = tmp_path / "replacement-control-key"
    capability_path = tmp_path / "replacement-owner-capability"
    write_private_file(trust_path, RetainedRecoveryTrust(
        custody_id=anchor.custody_id, installation_id=anchor.installation_id, repository_id=anchor.repository_id,
        signer_key_id=signer_id, public_key_hex=public_key.hex(),
    ).model_dump_json().encode())
    write_private_file(key_path, _CONTROL_KEY)
    write_private_file(capability_path, replacement_cap.capability_digest.encode())
    operator_command = [
        sys.executable, "-m", "memorii.tools.runtime_operator", "--installation-root", str(destination),
        "--owner-principal", _OWNER, "--capability-file", str(capability_path), "recovery",
    ]
    recovery_media = [
        "--custody-root", str(custody_path), "--trust-file", str(trust_path), "--control-recovery-key-file", str(key_path),
    ]
    activation_file = destination / "control" / replacement_restore._ACTIVATION_FILE
    hidden = activation_file.rename(activation_file.with_suffix(".displaced"))
    try:
        denied = subprocess.run([*operator_command, "verify-ordinary", *recovery_media], capture_output=True, timeout=30, check=False)
        assert denied.returncode == 3
        assert not denied.stdout
    finally:
        hidden.rename(activation_file)
    source_grant_id = "fixture-provider-source"
    source_key = structured_grant_state_record_id("source", source_grant_id)
    revoke_arguments = [
        *operator_command[3:], "revoke-structured-grant", *recovery_media, "--grant-kind", "source",
        "--grant-id", source_grant_id, "--operation-id", "seal-source-grant-denial",
    ]
    commit_cut = """
import os
import signal
import sys
from memorii.stores.sqlite.partition import PartitionWriteTransaction
from memorii.tools.runtime_operator import main
def cut(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)
PartitionWriteTransaction.commit = cut
raise SystemExit(main(sys.argv[1:]))
"""
    finalize_cut = """
import os
import signal
import sys
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.tools.runtime_operator import main
def cut(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)
StorageAdministrationService._finalize_publication = cut
raise SystemExit(main(sys.argv[1:]))
"""
    with StorageAdministrationService(destination) as replacement:
        pre_revoke_state = replacement._control_state()
        assert pre_revoke_state.pending_epoch_increments > 0
    checkpoint_key = hashlib.sha256(SEMANTIC_CHECKPOINT_SECRET_PURPOSE.encode()).hexdigest() + ".key"
    protected = destination / "partition" / ".protected"
    assert not (protected / checkpoint_key).exists()
    for cut in (commit_cut, finalize_cut):
        interruption = subprocess.run(
            [sys.executable, "-c", cut, *revoke_arguments], capture_output=True, timeout=30, check=False,
        )
        assert interruption.returncode == -9, interruption.stderr
        assert not interruption.stdout
        assert custody.current().payload.state == "pending"
        assert not (protected / checkpoint_key).exists()
    command = [*operator_command[:3], *revoke_arguments]
    pending = custody.current()
    conflicting = command.copy()
    conflicting[conflicting.index("--grant-kind") + 1] = "fact"
    refused = subprocess.run(conflicting, capture_output=True, timeout=30, check=False)
    assert refused.returncode == 3
    assert not refused.stdout
    assert custody.current() == pending
    first, retried = [subprocess.run(command, capture_output=True, timeout=30, check=False) for _ in range(2)]
    assert first.returncode == 0, first.stderr
    assert retried.returncode == 0, retried.stderr
    assert first.stdout == retried.stdout
    assert source_grant_id.encode() not in first.stdout
    assert not (protected / checkpoint_key).exists()
    already_denied = conflicting.copy()
    already_denied[already_denied.index("--grant-id") + 1] = fact_grant.grant_id
    already_denied[already_denied.index("--operation-id") + 1] = "confirm-retained-fact-denial"
    unchanged = subprocess.run(already_denied, capture_output=True, timeout=30, check=False)
    assert unchanged.returncode == 0, unchanged.stderr
    assert unchanged.stdout == first.stdout
    with StorageAdministrationService(destination) as replacement:
        assert replacement._control_state() == pre_revoke_state
        changed = replacement.memory_plane_store().get_record(source_key)
        assert changed is not None and not StructuredGrantState.model_validate(changed.content["state"]).active
        publication = replacement._control.read_publication_state(replacement._repository_id())
        assert publication is not None
        owner = ReadGrantRecoveryOwner(replacement, custody=custody, public_key=public_key, recovery_key=_CONTROL_KEY)
        with replacement._publication_fence():
            current_provider = owner._current_provider_authority(publication)
        assert current_provider is not None
        changed_id = hashlib.sha256(source_key.encode()).hexdigest()
        [source_denial] = [entry for entry in current_provider.records if entry.record_id_digest == changed_id]
        assert source_denial.terminally_revoked
        assert [entry for entry in current_provider.records if entry.record_id_digest != changed_id] == [
            entry for entry in provider.records if entry.record_id_digest != changed_id
        ]
    enforced = subprocess.run([
        *operator_command, "enforce-suppression", *recovery_media, "--suppression-id", suppressed.suppression_id,
        "--operation-id", "enforce-after-restore",
    ], capture_output=True, timeout=30, check=False)
    assert enforced.returncode == 0, enforced.stderr
    with StorageAdministrationService(destination) as replacement:
        revision = replacement._control_state().control_revision
    active = subprocess.run([
        *operator_command, "change-mode", *recovery_media, "--target-mode", "active",
        "--expected-control-revision", str(revision), "--reason", "check restored denials in active storage mode",
        "--operation-id", "check-restored-denials",
    ], capture_output=True, timeout=30, check=False)
    assert active.returncode == 0, active.stderr
    from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView

    with StorageAdministrationService(destination) as replacement:
        assert replacement._control_state().mode == "active"
        with pytest.raises(GrantRegistryError, match="stale_grant"):
            GrantEpochRegistry(destination / "control" / "grants").require_current(grant_id, 1)
        view = RefreshingRevokedIdentityView(destination / "control")
        assert view.is_revoked_record("memory:forgotten-after-archive")
        assert replacement.memory_plane_store().get_record("memory:forgotten-after-archive") is not None
        assert view.filter_records(replacement.memory_plane_store().list_records(domains=[MemoryDomain.TRANSCRIPT])) == ()
    with pytest.raises(ManagedPartitionError, match="verified live recovery composition"):
        open_managed_partition(destination)


def test_installed_command_grant_revoke_resumes_signed_pending_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, custody_root = tmp_path / "source", tmp_path / "custody"
    custody_root.mkdir(mode=0o700)
    with StorageAdministrationService(root) as source:
        source.initialize()
        cap = mint_owner_capability(source, _OWNER)
        commands = ManagedHostCommandAuthority(source)
        grant = commands.issue(HostCommandGrantRequest(
            grant_id="revoke-only-this-command", credential_id="credential:one", principal="principal:one",
            client_namespace="namespace:one", allowed_kinds=("start_task",),
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        ), capability=cap)
        _set_mode(source, "read_only")
        signer = source._signer_key_id
        trust = RetainedRecoveryTrust(
            custody_id="independent", installation_id=source._control_state().installation_id,
            repository_id=source._repository_id(), signer_key_id=signer,
            public_key_hex=source._signing.public_key_bytes(signer).hex(),
        )
        custody = trust.open_custody(custody_root)
        owner = ReadGrantRecoveryOwner(source, custody=custody, public_key=trust.public_key, recovery_key=_CONTROL_KEY)
        baseline = owner.register(capability=cap)
        with pytest.raises(RecoveryAuthorityError, match="does not exist"):
            revoke_command_grant_with_recovery(owner, "unknown", operation_id="unknown", capability=cap)
        assert custody.current_sealed() == baseline

        operation_id = "same-command-operation"
        operations = root / "control" / "command-grant-recovery"
        sync_private = private_storage._sync_private_directory

        def interrupt_after_plan(directory: Path) -> None:
            if directory == operations:
                raise OSError("interrupted before command grant plan directory fsync")
            sync_private(directory)

        with monkeypatch.context() as patch, pytest.raises(OSError, match="before command grant plan directory fsync"):
            patch.setattr(private_storage, "_sync_private_directory", interrupt_after_plan)
            revoke_command_grant_with_recovery(owner, grant.grant_id, operation_id=operation_id, capability=cap)
        assert next(operations.glob("*.json")).stat().st_nlink == 1
        assert custody.current_sealed() == baseline
        assert commands.inspect_grant(grant.grant_id, capability=cap) == (grant, 1)

        prepare = custody._prepare_locked
        synced: list[Path] = []

        def record_sync(directory: Path) -> None:
            operator_backup.fsync_directory(directory)
            synced.append(directory)

        def interrupt_before_effect(head: InstallationRecoveryHead) -> None:
            assert synced == [operations, root / "control"]
            prepare(head)
            raise OSError("interrupted after independent prepare")

        with monkeypatch.context() as patch, pytest.raises(OSError, match="after independent prepare"):
            patch.setattr(command_grant_recovery, "fsync_directory", record_sync)
            patch.setattr(custody, "_prepare_locked", interrupt_before_effect)
            revoke_command_grant_with_recovery(owner, grant.grant_id, operation_id=operation_id, capability=cap)
        pending = custody.current()
        assert pending.payload.state == "pending"
        assert pending.payload.participants[0].participant_id == "command-grants"
        assert commands.inspect_grant(grant.grant_id, capability=cap) == (grant, 1)

        registry_dir = root / "control" / "runtime-write-grants"

        def interrupt_after_effect(directory: Path) -> None:
            if directory == registry_dir:
                raise OSError("interrupted before command epoch directory fsync")
            sync_private(directory)

        with monkeypatch.context() as patch, pytest.raises(OSError, match="before command epoch directory fsync"):
            patch.setattr(private_storage, "_sync_private_directory", interrupt_after_effect)
            revoke_command_grant_with_recovery(owner, grant.grant_id, operation_id=operation_id, capability=cap)
        assert custody.current() == pending
        assert commands.inspect_grant(grant.grant_id, capability=cap) == (grant, 2)
        with pytest.raises(RecoveryAuthorityError, match="pending command grant intent is unavailable"):
            revoke_command_grant_with_recovery(owner, grant.grant_id, operation_id="another-operation", capability=cap)
        with monkeypatch.context() as patch, pytest.raises(OSError, match="before command epoch directory fsync"):
            patch.setattr(operator_backup, "fsync_directory", interrupt_after_effect)
            revoke_command_grant_with_recovery(owner, grant.grant_id, operation_id=operation_id, capability=cap)
        assert custody.current() == pending

    capability_file, trust_file, key_file = (tmp_path / name for name in ("capability", "trust", "control-key"))
    write_private_file(capability_file, cap.capability_digest.encode(), exclusive=True)
    write_private_file(trust_file, trust.model_dump_json().encode(), exclusive=True)
    write_private_file(key_file, _CONTROL_KEY, exclusive=True)
    command = [
        sys.executable, "-m", "memorii.tools.runtime_operator",
        "--installation-root", str(root), "--owner-principal", _OWNER, "--capability-file", str(capability_file),
        "recovery", "revoke-command-grant", "--custody-root", str(custody_root), "--trust-file", str(trust_file),
        "--control-recovery-key-file", str(key_file), "--grant-id", grant.grant_id, "--operation-id", operation_id,
    ]
    first, second = [subprocess.run(command, capture_output=True, check=True, timeout=15).stdout for _ in range(2)]
    assert json.loads(first) == json.loads(second) == custody.current_sealed().model_dump(mode="json")
    with StorageAdministrationService(root) as source:
        commands = ManagedHostCommandAuthority(source)
        assert commands.inspect_grant(grant.grant_id, capability=cap) == (grant, 2)
    registry_file = root / "control" / "runtime-write-grants" / "grants.json"
    contents = registry_file.read_bytes()
    tampered = json.loads(contents)
    tampered["grants"][0]["allowed_operation_ids"] = ["unreviewed-operation"]
    write_private_file(registry_file, json.dumps(tampered).encode())
    denied = subprocess.run(command, capture_output=True, check=False, timeout=15)
    assert denied.returncode == 3 and b"needs_reconciliation" in denied.stderr
    assert not denied.stdout
    write_private_file(registry_file, contents)
