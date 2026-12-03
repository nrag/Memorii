"""Exercise scoped release and full acquisition at their separate detection boundaries."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import CatalogMetadataSnapshot
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.storage_administration.service import InstallationIntegrityError, StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.materialization_accumulator import MAX_WITNESS_KEY_BYTES, MaterializationProofError


@pytest.fixture
def reader(tmp_path: Path) -> Iterator[tuple[StorageAdministrationService, PublishedMemoryPlaneStore]]:
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        yield service, PublishedMemoryPlaneStore(service, service.memory_plane_store())


def _note(memory_id: str, text: str) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(memory_id=memory_id, domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED, text=text)


def _write(service: StorageAdministrationService, *records: CanonicalMemoryRecord) -> None:
    with StorageAdministrationService(service.installation_root) as writer:
        writer.publish_memory_plane_batch(records)


def _corrupt_body(service: StorageAdministrationService, memory_id: str) -> None:
    with closing(sqlite3.connect(service.partition_path())) as connection, connection:
        connection.execute(
            "UPDATE memory_payloads SET body=CAST(replace(CAST(body AS TEXT), 'before', 'after!') AS BLOB)"
            " WHERE payload_digest=(SELECT payload_digest FROM memory_current_records WHERE memory_id=?)",
            (memory_id,),
        )


def test_independent_publication_authenticates_selected_and_absent_records_without_full_scan(
    reader: tuple[StorageAdministrationService, PublishedMemoryPlaneStore], monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, catalog = reader
    service.acquire_verified_snapshot()
    expected = _note("selected", "selected before")
    _write(service, expected, _note("unrelated", "other before"))
    _corrupt_body(service, "unrelated")
    partition = service.partition()
    original_rebuild = partition.rebuild_manifest_accumulator

    def reject_rebuild(_: sqlite3.Connection):
        pytest.fail("scoped catalog release attempted full materialization verification")

    with monkeypatch.context() as scoped:
        scoped.setattr(partition, "rebuild_manifest_accumulator", reject_rebuild)
        result = catalog.read_catalog_metadata_linearized(lambda revision, rows: (
            revision, rows.record("selected"), rows.record("absent"),
        ))
        assert result == (1, expected, None)

    assert partition.rebuild_manifest_accumulator == original_rebuild
    with pytest.raises(InstallationIntegrityError, match="materialization manifest"):
        catalog.read_exact_catalog_snapshot(lambda *_: pytest.fail("an unverified row reached exact recall"))


def test_modified_selected_body_or_stale_header_cannot_release(
    reader: tuple[StorageAdministrationService, PublishedMemoryPlaneStore],
) -> None:
    service, catalog = reader
    _write(service, _note("selected", "first before"))
    with closing(sqlite3.connect(service.partition_path())) as connection:
        old_statement = connection.execute("SELECT statement FROM catalog_publication_proof WHERE id=1").fetchone()[0]
    _write(service, _note("selected", "second before"))
    _corrupt_body(service, "selected")
    with pytest.raises(sqlite3.DatabaseError, match="payload bytes differ"):
        catalog.read_catalog_metadata_linearized(lambda _, rows: rows.record("selected"))

    with closing(sqlite3.connect(service.partition_path())) as connection, connection:
        connection.execute("UPDATE catalog_publication_proof SET statement=? WHERE id=1", (old_statement,))
    with pytest.raises(sqlite3.DatabaseError, match="does not match current authority"):
        catalog.read_catalog_metadata_linearized(lambda _, rows: rows.record("selected"))


def test_external_commit_even_for_unrelated_bytes_invalidates_an_in_flight_read(
    reader: tuple[StorageAdministrationService, PublishedMemoryPlaneStore],
) -> None:
    service, catalog = reader
    expected = _note("selected", "selected before")
    _write(service, expected, _note("unrelated", "other before"))

    def change_during_release(_: int, rows: CatalogMetadataSnapshot) -> CanonicalMemoryRecord:
        assert rows.record("selected") == expected
        _corrupt_body(service, "unrelated")
        return expected

    with pytest.raises(InstallationIntegrityError, match="changed during metadata release"):
        catalog.read_catalog_metadata_linearized(change_during_release)
    assert service._control_state().quarantined_reason == "catalog publication changed during metadata release"


def test_canonical_writer_can_commit_ids_that_exceed_the_scope_read_budget(
    reader: tuple[StorageAdministrationService, PublishedMemoryPlaneStore],
) -> None:
    service, catalog = reader
    selected = _note("selected", "unchanged catalog closure")
    _write(service, selected)
    assert catalog.read_catalog_metadata_linearized(lambda _, rows: rows.record(selected.memory_id)) == selected
    expected = _note("x" * (MAX_WITNESS_KEY_BYTES + 1), "bounded read")
    _write(service, expected)
    assert catalog.read_catalog_metadata_linearized(lambda _, rows: rows.record(selected.memory_id)) == selected
    assert service.acquire_verified_snapshot().vector.memory_data_revision == 2
    assert service.memory_plane_store().get_record(expected.memory_id) == expected
    with pytest.raises(MaterializationProofError, match="lookup key"):
        catalog.read_catalog_metadata_linearized(lambda _, rows: rows.record(expected.memory_id))


def test_contended_publication_fence_keeps_catalog_callback_unreleased(
    reader: tuple[StorageAdministrationService, PublishedMemoryPlaneStore],
) -> None:
    service, catalog = reader
    with ThreadPoolExecutor(max_workers=1) as readers, service.publication_release_context():
        attempt = readers.submit(
            catalog.read_catalog_metadata_linearized, lambda *_: pytest.fail("release entered with a busy publication"),
        )
        with pytest.raises(BlockingIOError):
            attempt.result(timeout=2)


def test_contended_control_database_keeps_catalog_callback_unreleased(
    reader: tuple[StorageAdministrationService, PublishedMemoryPlaneStore],
) -> None:
    service, catalog = reader
    with (
        ThreadPoolExecutor(max_workers=1) as readers,
        StorageAdministrationService(service.installation_root) as other,
        other._control.transaction(write=True),
    ):
        attempt = readers.submit(
            catalog.read_catalog_metadata_linearized, lambda *_: pytest.fail("release entered with busy control authority"),
        )
        with pytest.raises(BlockingIOError):
            attempt.result(timeout=2)
