"""Fail-closed managed partition factory and bundle composition."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from stat import S_IMODE

import pytest
from memorii.core.filesystem_storage.bundle import FilesystemStorageBundle
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.persistence.factory import (
    ManagedPartitionError,
    detect_legacy_memory_plane_layouts,
    open_managed_partition,
)
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
from memorii.core.storage_administration.service import (
    InstallationIntegrityError,
    StorageAdministrationError,
    StorageAdministrationService,
)
from memorii.domain.enums import CommitStatus, MemoryDomain


def _record(memory_id: str) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.SEMANTIC,
        text=f"factory:{memory_id}",
        status=CommitStatus.COMMITTED,
        source_kind="partition_factory",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _initialized_root(tmp_path: Path) -> Path:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
    return root


def test_open_managed_partition_serves_verified_partition(tmp_path: Path) -> None:
    root = _initialized_root(tmp_path)
    administration, memory_plane = open_managed_partition(root)
    try:
        memory_plane.stage_record(_record("mem:one"))
        assert memory_plane.read_snapshot()[0] == 1
        memory_plane.write_records((_record("mem:published"),))
        snapshot = administration.acquire_verified_snapshot()
        assert snapshot.vector.memory_data_revision == 2
        assert memory_plane.get_record("mem:one") == _record("mem:one")
        assert memory_plane.get_record("mem:published") == _record("mem:published")
    finally:
        administration.close()


@pytest.mark.parametrize("direct_bundle", [False, True])
def test_custody_registration_requires_all_managed_providers_to_close(
    tmp_path: Path, direct_bundle: bool,
) -> None:
    root = _initialized_root(tmp_path)
    first, _ = open_managed_partition(root)
    try:
        if direct_bundle:
            second = StorageAdministrationService(root)
        else:
            second, _ = open_managed_partition(root)
        try:
            if direct_bundle:
                FilesystemStorageBundle.from_managed_root(root, second)
            with StorageAdministrationService(root) as operator:
                capability = mint_owner_capability(operator, "local-owner")
                StorageAdministrationOperator(operator).change_mode(
                    ModeChangeRequest(
                        target_mode="read_only",
                        expected_control_revision=operator._control_state().control_revision,
                        reason="prepare recovery custody",
                    ),
                    capability=capability,
                )
                custody_root = tmp_path / "independent"
                custody_root.mkdir(mode=0o700)
                signer = operator._signer_key_id
                public_key = operator._signing.public_key_bytes(signer)
                custody = IndependentRecoveryCustody(
                    custody_root,
                    custody_id="provider-custody",
                    installation_id=operator._control_state().installation_id,
                    repository_id=operator._repository_id(),
                    trusted_public_keys={signer: public_key},
                )
                owner = ReadGrantRecoveryOwner(operator, custody=custody, public_key=public_key, recovery_key=b"c" * 32)
                with pytest.raises(StorageAdministrationError, match="stop managed providers"):
                    owner.register(capability=capability)
                first.close()
                with pytest.raises(StorageAdministrationError, match="stop managed providers"):
                    owner.register(capability=capability)
                assert operator._control.read_recovery_registration() is None
                assert not custody._head_path.exists()

                second.close()
                registered = owner.register(capability=capability)
                with pytest.raises(ManagedPartitionError, match="provider serving requires a verified live recovery composition"):
                    open_managed_partition(root)
                with pytest.raises(StorageAdministrationError, match="requires independent recovery custody"):
                    FilesystemStorageBundle.from_managed_root(root, operator)
                assert owner.register(capability=capability) == registered
        finally:
            second.close()
    finally:
        first.close()


def test_provider_startup_releases_lifetime_lease_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _initialized_root(tmp_path)
    with (
        provider_lifetime_lease(root, exclusive=True),
        pytest.raises(ManagedPartitionError, match="startup overlaps recovery custody"),
    ):
        open_managed_partition(root)
    assert S_IMODE((root / "control" / "provider-serving.lock").stat().st_mode) == 0o600

    def fail_verification(self: StorageAdministrationService) -> None:
        raise InstallationIntegrityError("injected verification failure")

    with monkeypatch.context() as patch:
        patch.setattr(StorageAdministrationService, "acquire_verified_snapshot", fail_verification)
        with pytest.raises(ManagedPartitionError, match="injected verification failure"):
            open_managed_partition(root)
    with provider_lifetime_lease(root, exclusive=True):
        pass
    reopened, _ = open_managed_partition(root)
    reopened.close()


def test_provider_lease_refuses_symlinked_installation_before_creating_a_lock(tmp_path: Path) -> None:
    root = _initialized_root(tmp_path)
    symlink = tmp_path / "installation-link"
    symlink.symlink_to(root, target_is_directory=True)
    with pytest.raises(ManagedPartitionError, match="unsafe installation permissions"):
        open_managed_partition(symlink)
    assert not (root / "control" / "provider-serving.lock").exists()


def test_uninitialized_root_refuses_without_creating_anything(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with pytest.raises(ManagedPartitionError, match="uninitialized") as excinfo:
        open_managed_partition(root)
    assert excinfo.value.reason == "uninitialized"
    assert not (root / "partition" / "partition.sqlite3").exists()
    assert not (root / "control" / "control.sqlite3").exists()


@pytest.mark.parametrize(
    ("directory", "layout"),
    [("memory-plane", "hermes-host-memory-plane"), ("memory_plane", "filesystem-bundle-memory-plane")],
)
def test_legacy_layout_reports_migration_required_and_never_creates_a_database(
    tmp_path: Path, directory: str, layout: str
) -> None:
    root = tmp_path / "installation"
    root.mkdir()
    (root / directory).mkdir()
    (root / directory / "memory_records.jsonl").write_text("{}", encoding="utf-8")
    assert detect_legacy_memory_plane_layouts(root) == (layout,)
    with pytest.raises(ManagedPartitionError, match="migration_required") as excinfo:
        open_managed_partition(root)
    assert excinfo.value.reason == "migration_required"
    assert not (root / "partition").exists()


def test_mixed_legacy_layouts_are_unsupported_configuration(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    root.mkdir()
    for directory in ("memory-plane", "memory_plane"):
        (root / directory).mkdir()
        (root / directory / "memory_records.jsonl").write_text("{}", encoding="utf-8")
    with pytest.raises(ManagedPartitionError, match="unsupported_configuration") as excinfo:
        open_managed_partition(root)
    assert excinfo.value.reason == "unsupported_configuration"


def test_partition_without_control_is_an_integrity_refusal(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    (root / "partition").mkdir(parents=True)
    (root / "partition" / "partition.sqlite3").write_bytes(b"orphan")
    with pytest.raises(ManagedPartitionError, match="integrity"):
        open_managed_partition(root)


def test_managed_bundle_shares_the_partition_and_writes_no_jsonl(tmp_path: Path) -> None:
    root = _initialized_root(tmp_path)
    administration, _memory_plane = open_managed_partition(root)
    try:
        bundle = FilesystemStorageBundle.from_managed_root(root, administration)
        assert bundle.memory_plane_store.durable
        bundle.memory_plane_store.stage_record(_record("mem:bundle"))
        store = SqliteMemoryPlaneStore(administration.partition())
        assert store.get_record("mem:bundle") is not None
        assert not (root / "memory-plane").exists()
        assert not (root / "memory_plane").exists()
        assert bundle.storage_status() is not None
    finally:
        administration.close()


def test_legacy_bundle_path_is_unchanged(tmp_path: Path) -> None:
    bundle = FilesystemStorageBundle.from_root(tmp_path / "legacy-root")
    assert bundle.memory_plane_store.durable
    assert (tmp_path / "legacy-root" / "memory_plane").exists()
