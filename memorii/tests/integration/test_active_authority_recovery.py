"""Check exact active authority commitments and online read grant retirement."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from memorii.core.harness_state.credentials import SidecarCredentialStore
from memorii.core.harness_state.grant_registry import GrantEpochRegistry, GrantRegistryError
from memorii.core.harness_state.write_authority import HostCommandGrantRequest, ManagedHostCommandAuthority
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.storage_administration.active_authority import (
    ACTIVE_AUTHORITY_MEMBER,
    NATIVE_MEMORY_AUTHORITY_DIRECTORY,
    ActiveAuthorityCommitments,
    ActiveAuthorityTransition,
)
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    OwnerCapability,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    SealedRecoveryHead,
)
from memorii.core.storage_administration.recovery_bundle import open_recovery_bundle
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.private_storage import ensure_private_directory, write_private_file


@pytest.fixture
def active_owner(tmp_path: Path) -> Iterator[tuple[ReadGrantRecoveryOwner, OwnerCapability, str]]:
    retained = tmp_path / "retained"
    retained.mkdir(mode=0o700)
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        capability = mint_owner_capability(service, "test-owner")
        issued, bearer = SidecarCredentialStore(service.installation_root / "control" / "runtime-credentials").issue(
            "fixture-user", credential_id="fixture-credential",
        )
        ManagedHostCommandAuthority(service).issue(HostCommandGrantRequest(
            grant_id="fixture-command", credential_id=issued.credential_id, principal=issued.principal,
            client_namespace="fixture-namespace", allowed_kinds=("start_task",), expires_at=datetime.now(UTC) + timedelta(hours=1),
        ), capability=capability)
        StorageAdministrationOperator(service).change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="seal test authority",
        ), capability=capability)
        key = service._signing.public_key_bytes(service._signer_key_id)
        custody = IndependentRecoveryCustody(
            retained, custody_id="test-retained", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), trusted_public_keys={service._signer_key_id: key},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=key, recovery_key=b"t" * 32)
        owner.register(capability=capability)
        change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="verify active test authority",
        ), operation_id="enter-active", capability=capability)
        yield owner, capability, bearer


def test_commitment_excludes_bearer_and_rejects_same_epoch_command_scope_change(
    active_owner: tuple[ReadGrantRecoveryOwner, OwnerCapability, str], tmp_path: Path,
) -> None:
    owner, capability, bearer = active_owner
    head = owner._custody.current_sealed().payload
    assert isinstance(head, SealedRecoveryHead)
    extracted = tmp_path / "extracted"
    manifest = open_recovery_bundle(
        owner._custody.bundle_path(head.anchor), anchor=head.anchor, public_key=owner._public_key,
        recovery_key=owner._key, destination=extracted,
    )
    index, = (i for i, member in enumerate(manifest.members) if (member.owner_id, member.kind) == ACTIVE_AUTHORITY_MEMBER)
    contents = (extracted / f"member-{index:03d}.snapshot").read_bytes()
    for forbidden in (bearer.encode(), b"fixture-command", b"fixture-credential", b"fixture-user"):
        assert forbidden not in contents

    command_file = owner._control / "runtime-write-grants" / "grants.json"
    original = command_file.read_bytes()
    changed = json.loads(original)
    changed["grants"][0]["expires_at"] = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    write_private_file(command_file, json.dumps(changed).encode())
    with pytest.raises(RecoveryAuthorityError, match="active authority differs"):
        owner.verify_ordinary_publications(capability=capability)
    write_private_file(command_file, original)
    owner.verify_ordinary_publications(capability=capability)


def test_active_read_revocation_adopts_publication_after_partial_epoch_write(
    active_owner: tuple[ReadGrantRecoveryOwner, OwnerCapability, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, capability, _ = active_owner
    service = owner._service
    outcome = service.publish_memory_plane_batch((CanonicalMemoryRecord(
        memory_id="memory:online-proof", domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED, text="fixture",
    ),))
    write_epochs = GrantEpochRegistry._write_epochs

    def interrupt(registry: GrantEpochRegistry, epochs: dict[str, int]) -> None:
        write_epochs(registry, epochs)
        raise OSError("cut after active epoch update")

    with monkeypatch.context() as patch:
        patch.setattr(GrantEpochRegistry, "_write_epochs", interrupt)
        with pytest.raises(OSError, match="active epoch update"):
            owner.revoke("grant:test-online", operation_id="revoke-online", capability=capability, allow_active=True)
    assert isinstance(owner._custody.current().payload, PendingRecoveryHead)
    current = owner.revoke("grant:test-online", operation_id="revoke-online", capability=capability, allow_active=True)
    assert isinstance(current.payload, SealedRecoveryHead)
    assert current.payload.anchor.publication_digest == outcome.tuple_digest
    assert service._control_state().mode == "active"
    with pytest.raises(GrantRegistryError, match="stale_grant"):
        owner._registry.require_current("grant:test-online", 1)
    assert owner.revoke("grant:test-online", operation_id="revoke-online", capability=capability, allow_active=True) == current


def test_active_native_memory_inventory_is_empty_on_legacy_seals_and_rejects_unplanned_bytes(
    active_owner: tuple[ReadGrantRecoveryOwner, OwnerCapability, str],
) -> None:
    owner, capability, _ = active_owner
    service = owner._service
    filename = f"{NATIVE_MEMORY_AUTHORITY_DIRECTORY}/deployment.json"
    path = owner._control / filename
    planned = b'{"fixture":"sealed deployment"}'
    with service.verified_operation_context() as (_, publication):
        before = ActiveAuthorityCommitments.capture(service, publication)
        assert before.native_memory is None
        assert "native_memory" not in before.model_dump(mode="json")
        after = ActiveAuthorityCommitments.capture(service, publication, planned_files={filename: planned})
        assert after.native_memory is not None
        transition = ActiveAuthorityTransition(before=before, after=after)
        transition.require_unapplied(service, publication, retained=before)

        ensure_private_directory(path.parent)
        write_private_file(path, b'{"fixture":"substituted deployment"}')
        with pytest.raises(RecoveryAuthorityError, match="unplanned partial effect"):
            transition.require_current_partial(service, publication, retained=before)
        write_private_file(path, planned)
        transition.require_current_partial(service, publication, retained=before)
        after.require_current(service, publication)
        assert planned not in after.model_dump_json().encode()

    with pytest.raises(RecoveryAuthorityError, match="active authority differs"):
        owner.verify_ordinary_publications(capability=capability)
    path.unlink()
    owner.verify_ordinary_publications(capability=capability)
