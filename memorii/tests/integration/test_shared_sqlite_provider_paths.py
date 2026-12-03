"""Shared-SQLite provider and inspection paths over the selected partition.

Composition roots select the managed published partition when the
installation is initialized, keep the legacy JSONL plane on pre-cutover
roots, and refuse ambiguous or empty roots instead of guessing.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.filesystem_storage.bundle import build_filesystem_provider
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.persistence.factory import (
    ManagedPartitionError,
    select_persistent_memory_plane,
)
from memorii.core.storage_administration.revoked_identity_view import (
    empty_revoked_view,
)
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain


def _record(memory_id: str) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.SEMANTIC,
        text=f"provider-path:{memory_id}",
        status=CommitStatus.COMMITTED,
        source_kind="shared_sqlite_provider_paths",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _initialized_root(tmp_path: Path) -> Path:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
    return root


def test_provider_on_a_managed_root_serves_the_published_partition(tmp_path: Path) -> None:
    root = _initialized_root(tmp_path)
    provider_service = build_filesystem_provider(root)
    selection = select_persistent_memory_plane(root)
    assert selection.managed
    assert selection.administration is not None
    try:
        selection.memory_plane.conditionally_write_records(
            (_record("mem:provider:one"),), preconditions=()
        )
        store = SqliteMemoryPlaneStore(selection.administration.partition())
        assert store.get_record("mem:provider:one") is not None
        snapshot = selection.administration.acquire_verified_snapshot()
        assert snapshot.vector.memory_write_revision == 1
        assert not (root / "memory-plane").exists()
        assert not (root / "memory_plane").exists()
    finally:
        selection.administration.close()
    del provider_service


def test_provider_on_a_legacy_root_keeps_the_jsonl_plane(tmp_path: Path) -> None:
    root = tmp_path / "legacy"
    (root / "memory_plane").mkdir(parents=True)
    (root / "memory_plane" / "memory_records.jsonl").write_text("", encoding="utf-8")
    build_filesystem_provider(root)
    assert (root / "memory_plane" / "memory_records.jsonl").exists()
    assert not (root / "control").exists()


def test_selection_refuses_empty_roots_without_bootstrap(tmp_path: Path) -> None:
    with pytest.raises(ManagedPartitionError, match="uninitialized"):
        select_persistent_memory_plane(tmp_path / "empty")
    assert not (tmp_path / "empty").exists()


def test_selection_refuses_managed_and_legacy_coexistence(tmp_path: Path) -> None:
    root = _initialized_root(tmp_path)
    (root / "memory-plane").mkdir()
    (root / "memory-plane" / "memory_records.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ManagedPartitionError, match="unsupported_configuration"):
        select_persistent_memory_plane(root)


_INSPECTION_PROGRAM = '''
import json
import sys
from pathlib import Path

from memorii.integrations.hermes_local_authority import inspect_local_memory

summary = inspect_local_memory(hermes_home=Path(sys.argv[1]))
print(json.dumps({"write_revision": summary["write_revision"]}))
'''


def test_hermes_inspection_reads_managed_partition_and_never_initializes(
    tmp_path: Path,
) -> None:
    hermes_home = tmp_path / "hermes-home"
    installation_root = hermes_home / "memorii"
    with StorageAdministrationService(installation_root) as service:
        service.initialize()
        service.publish_memory_plane_batch(
            (_record("mem:inspection:one"),), store=service.memory_plane_store()
        )
    inspected = subprocess.run(
        [sys.executable, "-c", _INSPECTION_PROGRAM, str(hermes_home)],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert '"write_revision": 1' in inspected.stdout
    # No legacy plane was created by inspection.
    assert not (installation_root / "memory-plane").exists()

    from memorii.integrations.hermes_local_authority import (
        LocalLevel2AuthorityError,
        inspect_local_memory,
    )

    with pytest.raises(LocalLevel2AuthorityError):
        inspect_local_memory(hermes_home=tmp_path / "empty-home")
    assert not (tmp_path / "empty-home" / "memorii" / "memory-plane").exists()


_FRESH_PROCESS_PROVIDER_PROGRAM = '''
import sys
from datetime import UTC, datetime
from pathlib import Path

from memorii.core.filesystem_storage.bundle import build_filesystem_provider
from memorii.core.persistence.factory import select_persistent_memory_plane
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.domain.enums import CommitStatus, MemoryDomain

root = Path(sys.argv[1])
provider = build_filesystem_provider(root)
selection = select_persistent_memory_plane(root)
assert selection.managed
try:
    selection.memory_plane.conditionally_write_records(
        (
            CanonicalMemoryRecord(
                memory_id="mem:fresh:process",
                domain=MemoryDomain.SEMANTIC,
                text="fresh",
                status=CommitStatus.COMMITTED,
                source_kind="shared_sqlite_provider_paths",
                timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            ),
        ),
        preconditions=(),
    )
    print(selection.memory_plane._records.read_write_snapshot()[0])
finally:
    selection.administration.close()
'''


def test_provider_composition_survives_process_restart(tmp_path: Path) -> None:
    root = _initialized_root(tmp_path)
    writer = subprocess.run(
        [sys.executable, "-c", _FRESH_PROCESS_PROVIDER_PROGRAM, str(root)],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert writer.stdout.strip() == "1"
    reader = subprocess.run(
        [sys.executable, "-c", _FRESH_PROCESS_PROVIDER_PROGRAM, str(root)],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert reader.stdout.strip() == "2"
    with StorageAdministrationService(root) as verifier:
        snapshot = verifier.acquire_verified_snapshot()
        assert snapshot.vector.memory_write_revision == 2
        store = SqliteMemoryPlaneStore(verifier.partition())
        assert store.get_record("mem:fresh:process") is not None


def test_hermes_provider_wrapper_selects_managed_partition(tmp_path: Path) -> None:
    """The outer wrapper's storage-root branch lands on the published plane."""
    from memorii.integrations.hermes_provider import HermesMemoryProvider

    root = _initialized_root(tmp_path)
    provider = HermesMemoryProvider(storage_root=str(root), revoked_view=empty_revoked_view())
    plane = provider._service._memory_plane
    plane.conditionally_write_records(
        (_record("mem:wrapper:hermes"),), preconditions=()
    )
    with StorageAdministrationService(root) as verifier:
        snapshot = verifier.acquire_verified_snapshot()
        assert snapshot.vector.memory_write_revision == 1
        store = SqliteMemoryPlaneStore(verifier.partition())
        assert store.get_record("mem:wrapper:hermes") is not None


def _authorized_managed_hermes_context(tmp_path: Path) -> SimpleNamespace:
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    storage_root = tmp_path / "memorii"
    with StorageAdministrationService(storage_root) as service:
        service.initialize()
    authorize_local_level2(hermes_home=tmp_path)
    return SimpleNamespace(
        storage_root=storage_root,
        hermes_home=tmp_path,
        session_id="session:one",
        user_id="user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )


@pytest.mark.parametrize("existing_context", [False, True])
def test_hermes_denied_managed_startup_does_not_write_host_authority(
    tmp_path: Path, existing_context: bool,
) -> None:
    from memorii.core.storage_administration.operator import (
        ModeChangeRequest,
        StorageAdministrationOperator,
        mint_owner_capability,
    )
    from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
    from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
    from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    context = _authorized_managed_hermes_context(tmp_path)
    host_file = context.storage_root / "local-operator-context.json"
    retained = b"existing host authority"
    if existing_context:
        host_file.write_bytes(retained)

    with (
        provider_lifetime_lease(context.storage_root, exclusive=True),
        pytest.raises(ManagedPartitionError, match="provider startup overlaps recovery custody"),
    ):
        build_local_level2_runtime_binding(context)
    assert host_file.exists() == existing_context
    if existing_context:
        assert host_file.read_bytes() == retained

    custody_root = tmp_path / "custody"
    custody_root.mkdir(mode=0o700)
    with StorageAdministrationService(context.storage_root) as service:
        capability = mint_owner_capability(service, "local-owner")
        StorageAdministrationOperator(service).change_mode(
            ModeChangeRequest(
                target_mode="read_only",
                expected_control_revision=service._control_state().control_revision,
                reason="prepare recovery custody",
            ),
            capability=capability,
        )
        signer = service._signer_key_id
        public_key = service._signing.public_key_bytes(signer)
        custody = IndependentRecoveryCustody(
            custody_root,
            custody_id="hermes-custody",
            installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(),
            trusted_public_keys={signer: public_key},
        )
        ReadGrantRecoveryOwner(service, custody=custody, public_key=public_key, recovery_key=b"c" * 32).register(
            capability=capability,
        )
    with pytest.raises(ManagedPartitionError, match="provider serving requires a verified live recovery composition"):
        build_local_level2_runtime_binding(context)
    assert host_file.exists() == existing_context
    if existing_context:
        assert host_file.read_bytes() == retained


def test_hermes_host_identity_failure_releases_managed_provider_lease(tmp_path: Path) -> None:
    from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import LocalLevel2AuthorityError

    context = _authorized_managed_hermes_context(tmp_path)
    context.user_id = " "
    with pytest.raises(LocalLevel2AuthorityError, match="raw user consistency value is invalid"):
        build_local_level2_runtime_binding(context)
    assert not (context.storage_root / "local-operator-context.json").exists()
    with provider_lifetime_lease(context.storage_root, exclusive=True):
        pass


def test_authenticated_source_wrapper_uses_injected_selected_plane(tmp_path: Path) -> None:
    """The authenticated-source wrapper writes through the published view."""
    from dataclasses import replace as _replace
    from datetime import UTC as _UTC

    from memorii.core.memory_evolution import BootstrapProfileReleaseVerifier
    from memorii.core.semantic_ingestion.capability import (
        BuiltInLocalHostSemanticIngestionCapability,
    )
    from memorii.core.semantic_ingestion.production_authority import (
        build_verified_production_host_authority,
    )
    from memorii.integrations.authenticated_source import (
        build_authenticated_source_runtime,
    )
    from tests.fixtures.semantic_ingestion.host_bootstrap_authority import (
        build_test_host_verified_bootstrap_release_evidence,
        present_authenticated_host_bootstrap_material,
    )
    from tests.fixtures.semantic_ingestion.scenario_fixture_authority import (
        build_scenario_test_host_capability,
    )
    from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import (
        DeterministicTestHostBootstrapMaterialVerifier,
    )

    root = _initialized_root(tmp_path)
    selection = select_persistent_memory_plane(root)
    assert selection.administration is not None
    scenario = build_scenario_test_host_capability()
    material = scenario.bootstrap_material_presentation.material
    profile = BootstrapProfileReleaseVerifier.verify(
        payloads=material.artifact_payloads, enabled=material.profile_enabled
    )
    production_material = _replace(
        material,
        release_evidence=build_test_host_verified_bootstrap_release_evidence(
            profile=profile,
            external_root_digest=material.release_evidence.external_root_digest,
            active_lifecycle_snapshot_digest=(
                material.release_evidence.active_lifecycle_snapshot_digest
            ),
            verified_at=material.release_evidence.verified_at,
            trust_domain="production",
        ),
        trust_domain="production",
    )
    capability = BuiltInLocalHostSemanticIngestionCapability(
        bootstrap_material_presentation=present_authenticated_host_bootstrap_material(
            production_material
        ),
        authorization_bytes=scenario.authorization_bytes,
        authorization_verifier=scenario.authorization_verifier,
        policy_provider=scenario.policy_provider,
        current_bootstrap_release_verifier=(
            scenario.current_bootstrap_release_verifier
        ),
    )
    authority = build_verified_production_host_authority(
        host_bootstrap_capability=capability,
        host_bootstrap_material_verifier=DeterministicTestHostBootstrapMaterialVerifier(),
        server_time=datetime(2026, 1, 1, tzinfo=_UTC),
    )
    assert authority is not None
    try:
        runtime = build_authenticated_source_runtime(
        revoked_view=empty_revoked_view(),
            issue_ingress=lambda _submission: None,
            verified_production_host_authority=authority,
            memory_plane=selection.memory_plane,
        )
        plane = runtime._adapter._service._memory_plane
        plane.conditionally_write_records(
            (_record("mem:wrapper:source"),), preconditions=()
        )
        snapshot = selection.administration.acquire_verified_snapshot()
        assert snapshot.vector.memory_write_revision == 1
    finally:
        selection.administration.close()


def test_control_without_partition_fails_closed(tmp_path: Path) -> None:
    """Both half-present orientations are named refusals."""
    root = _initialized_root(tmp_path)
    import shutil as _shutil

    _shutil.rmtree(root / "partition")
    with pytest.raises(ManagedPartitionError, match="integrity"):
        # Tier A refuses: the finalized control tuple has no data counterpart.
        select_persistent_memory_plane(root)
