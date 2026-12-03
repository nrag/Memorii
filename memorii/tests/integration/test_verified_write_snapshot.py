"""Full-write snapshots preserve control-only revisions and publication proof."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import InMemoryMemoryPlaneStore, JsonlMemoryPlaneStore
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.storage_administration.service import InstallationIntegrityError, StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility


def _record(memory_id, *, control):
    return CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.TRANSCRIPT,
        status=CommitStatus.COMMITTED,
        text="before",
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL if control else MemoryRecordVisibility.RUNTIME_CONTEXT,
    )


@pytest.mark.parametrize("backend", ["memory", "jsonl"])
def test_linearized_full_write_revision_includes_control_only_batch(tmp_path, backend):
    store = InMemoryMemoryPlaneStore() if backend == "memory" else JsonlMemoryPlaneStore(tmp_path / "plane")
    plane = MemoryPlaneService(record_store=store)
    data, control = _record("data", control=False), _record("control", control=True)
    store.write_records((data,))
    store.write_records((control,))
    assert plane.read_snapshot_linearized(lambda revision, _: revision) == 1
    revision, records = plane.read_verified_write_snapshot_linearized(lambda revision, records: (revision, records))
    assert revision == 2
    assert {item.memory_id for item in records} == {"data", "control"}

    started, finished = Event(), Event()
    def write_next():
        started.set()
        store.write_records((_record("later", control=True),))
        finished.set()

    with ThreadPoolExecutor(max_workers=1) as executor:
        def read_while_writer_waits(revision, records):
            future = executor.submit(write_next)
            assert started.wait(2)
            assert not finished.wait(0.05)
            assert revision == 2
            assert {item.memory_id for item in records} == {"data", "control"}
            return future
        future = plane.read_verified_write_snapshot_linearized(read_while_writer_waits)
        future.result(timeout=2)
    assert plane.read_verified_write_snapshot_linearized(lambda revision, _: revision) == 3


def test_managed_snapshot_verifies_publication_and_full_write_revision(tmp_path):
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        store = PublishedMemoryPlaneStore(administration, administration.memory_plane_store())
        plane = MemoryPlaneService(record_store=store)
        store.write_records((_record("data", control=False),))
        store.write_records((_record("control", control=True),))
        assert plane.read_snapshot_linearized(lambda revision, _: revision) == 1
        revision, records = plane.read_verified_write_snapshot_linearized(lambda revision, records: (revision, records))
        assert revision == 2
        assert {item.memory_id for item in records} == {"data", "control"}
        with closing(sqlite3.connect(administration.partition_path())) as connection, connection:
            connection.execute(
                "UPDATE memory_payloads SET body=CAST(replace(CAST(body AS TEXT), 'before', 'after!') AS BLOB)"
                " WHERE payload_digest=(SELECT payload_digest FROM memory_current_records WHERE memory_id=?)",
                ("control",),
            )
        with pytest.raises(InstallationIntegrityError):
            plane.read_verified_write_snapshot_linearized(lambda *_: pytest.fail("unverified data released"))
