"""SQLite memory-plane store durability, parity and fail-closed behavior."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.memory_plane.store import (
    SEMANTIC_CHECKPOINT_SECRET_PURPOSE,
    InMemoryMemoryPlaneStore,
    MemoryPlaneCorruptionError,
    MemoryPlaneRevisionConflictError,
    semantic_recovery_checkpoint_secret_purpose,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.stores.sqlite.partition import PartitionDataRepository


def _record(
    memory_id: str,
    *,
    marker: str = "original",
    visibility: MemoryRecordVisibility = MemoryRecordVisibility.RUNTIME_CONTEXT,
) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.SEMANTIC,
        text=marker,
        content={"nested": {"marker": marker}},
        status=CommitStatus.COMMITTED,
        source_kind="sqlite_store",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        visibility=visibility,
    )


def _internal_record(memory_id: str) -> CanonicalMemoryRecord:
    return _record(memory_id, visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def test_fresh_handle_restores_records_and_both_revisions(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))
    store.stage_record(_internal_record("mem:internal"))
    store.stage_record(_record("mem:two"))
    assert store.revision() == 2

    reopened = SqliteMemoryPlaneStore(partition_dir)
    revision, records = reopened.read_snapshot()
    write_revision, _ = reopened.read_write_snapshot()
    assert revision == 2
    assert write_revision == 3
    assert [record.memory_id for record in records] == ["mem:one", "mem:internal", "mem:two"]


def test_internal_only_batches_do_not_advance_data_revision(tmp_path: Path) -> None:
    store = SqliteMemoryPlaneStore(tmp_path / "store")
    store.stage_record(_internal_record("mem:control"))
    assert store.revision() == 0
    assert store.read_write_snapshot()[0] == 1


def test_record_versions_retain_every_batch(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one", marker="first"))
    store.stage_record(_record("mem:one", marker="second"))
    store.stage_record(_record("mem:one", marker="third"))

    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        versions = connection.execute(
            "SELECT batch_revision, CAST(body AS TEXT) FROM memory_record_versions JOIN memory_payloads USING (payload_digest)"
            " WHERE memory_id = ? ORDER BY batch_revision",
            ("mem:one",),
        ).fetchall()
    finally:
        connection.close()
    assert [row[0] for row in versions] == [1, 2, 3]
    assert '"first"' in versions[0][1]
    assert '"third"' in versions[2][1]
    current = store.get_record("mem:one")
    assert current is not None and current.text == "third"


def test_retained_write_snapshot_excludes_later_records_and_versions(tmp_path: Path) -> None:
    root = tmp_path / "history"
    old = _record("mem:one")
    control = _internal_record("mem:control")
    with PartitionDataRepository(root / "partition.sqlite3") as partition:
        store = SqliteMemoryPlaneStore(partition)
        store.stage_record(old)
        store.stage_record(control)
        store.stage_record(_record("mem:one", marker="next"))
        store.stage_record(_record("mem:later"))

    with PartitionDataRepository(root / "partition.sqlite3", require_existing=True) as partition:
        reopened = SqliteMemoryPlaneStore(partition)
        assert reopened.read_retained_write_snapshot(write_revision=0) == ()
        assert reopened.read_retained_write_snapshot(write_revision=2) == (control, old)
        with pytest.raises(MemoryPlaneRevisionConflictError, match="outside canonical history"):
            reopened.read_retained_write_snapshot(write_revision=5)


def test_recovery_checkpoint_key_reopens_without_creating_historical_slot(tmp_path: Path) -> None:
    root = tmp_path / "keys"
    recovery_id = "a" * 64
    purpose = semantic_recovery_checkpoint_secret_purpose(recovery_id)
    with PartitionDataRepository(root / "partition.sqlite3") as partition:
        store = SqliteMemoryPlaneStore(partition)
        with pytest.raises(PermissionError, match="backend-private"):
            store.load_or_create_protected_secret(purpose=purpose, length=32)
        with pytest.raises(MemoryPlaneCorruptionError, match="protected secret is unreadable"):
            store._claim_semantic_checkpoint_signature_authority(
                owner=store, existing_only=True, recovery_id=recovery_id,
            )
        provisioned = store._claim_semantic_checkpoint_signature_authority(
            owner=store, recovery_id=recovery_id,
        )
        signature = provisioned.sign_checkpoint_digest("b" * 64)

    with PartitionDataRepository(root / "partition.sqlite3", require_existing=True) as partition:
        reopened = SqliteMemoryPlaneStore(partition)
        verifier = reopened._claim_semantic_checkpoint_signature_authority(
            owner=reopened, existing_only=True, recovery_id=recovery_id,
        )
        assert verifier.key_id.endswith(recovery_id)
        assert verifier.public_key_fingerprint == provisioned.public_key_fingerprint
        assert verifier.verify_checkpoint_signature("b" * 64, signature)
        with pytest.raises(MemoryPlaneCorruptionError, match="protected secret is unreadable"):
            reopened._claim_semantic_checkpoint_signature_authority(owner=reopened, existing_only=True)
    historical_name = hashlib.sha256(SEMANTIC_CHECKPOINT_SECRET_PURPOSE.encode()).hexdigest() + ".key"
    assert not (root / ".protected" / historical_name).exists()


def test_second_handle_write_is_visible_and_revalidated(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    first = SqliteMemoryPlaneStore(partition_dir)
    second = SqliteMemoryPlaneStore(partition_dir)
    first.stage_record(_record("mem:first"))
    second.stage_record(_record("mem:second"))
    assert first.revision() == 2
    revision, records = first.read_snapshot()
    assert revision == 2
    assert [record.memory_id for record in records] == ["mem:first", "mem:second"]


def test_first_insertion_order_survives_updates(tmp_path: Path) -> None:
    store = SqliteMemoryPlaneStore(tmp_path / "store")
    store.stage_record(_record("mem:a"))
    store.stage_record(_record("mem:b"))
    store.stage_record(_record("mem:c"))
    store.stage_record(_record("mem:a", marker="updated"))
    store.stage_record(_record("mem:b", marker="updated"))
    assert [record.memory_id for record in store.list_records()] == ["mem:a", "mem:b", "mem:c"]
    updated = store.get_record("mem:a")
    assert updated is not None and updated.text == "updated"


def test_list_records_filters_match_the_in_memory_reference(tmp_path: Path) -> None:
    reference = InMemoryMemoryPlaneStore()
    store = SqliteMemoryPlaneStore(tmp_path / "store")
    for record in (
        _record("mem:semantic"),
        _internal_record("mem:internal"),
        _record("mem:other-kind", marker="kind"),
    ):
        reference.stage_record(record.model_copy(deep=True))
        store.stage_record(record)
    reference_records = reference.list_records(status=CommitStatus.COMMITTED)
    store_records = store.list_records(status=CommitStatus.COMMITTED)
    assert [r.memory_id for r in store_records] == [r.memory_id for r in reference_records]


def test_precondition_rejection_leaves_no_partial_batch(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))
    from memorii.core.memory_plane.store import RecordDigestPrecondition

    with pytest.raises(MemoryPlaneRevisionConflictError):
        store.apply_batch(
            (_record("mem:two"),),
            expected_revision=None,
            preconditions=(
                RecordDigestPrecondition(memory_id="mem:one", expected_digest="0" * 64),
            ),
        )
    reopened = SqliteMemoryPlaneStore(partition_dir)
    assert reopened.read_write_snapshot()[0] == 1
    assert reopened.get_record("mem:two") is None


def test_tampered_batch_bytes_fail_closed_on_read_and_write(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))
    store.stage_record(_record("mem:two"))

    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        connection.execute("UPDATE memory_payloads SET body = zeroblob(length(body))")
        connection.commit()
    finally:
        connection.close()

    reopened = SqliteMemoryPlaneStore(partition_dir)
    with pytest.raises(MemoryPlaneCorruptionError):
        reopened.list_records()
    with pytest.raises(MemoryPlaneCorruptionError):
        reopened.stage_record(_record("mem:three"))


def test_tampered_checksum_column_fails_closed(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))

    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        connection.execute("UPDATE memory_batches SET checksum = printf('%064d', 0) WHERE revision = 1")
        connection.commit()
    finally:
        connection.close()

    reopened = SqliteMemoryPlaneStore(partition_dir)
    with pytest.raises(MemoryPlaneCorruptionError):
        reopened.read_snapshot()


def test_revision_state_desync_fails_closed(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))

    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        connection.execute("UPDATE memory_revision_state SET data_revision = 5 WHERE id = 1")
        connection.commit()
    finally:
        connection.close()

    reopened = SqliteMemoryPlaneStore(partition_dir)
    with pytest.raises(MemoryPlaneCorruptionError):
        reopened.revision()


def test_first_point_read_streams_every_batch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:first"))
    store.stage_record(_record("mem:last"))
    store.partition.close()

    def forbid_materialized_history(*_args: object) -> None:
        pytest.fail("point read fetched all batch bodies at once")

    monkeypatch.setattr(PartitionDataRepository, "read_batch_rows", forbid_materialized_history)
    clean = SqliteMemoryPlaneStore(partition_dir)
    assert clean.get_record("mem:first") is not None
    clean.partition.close()

    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        connection.execute("UPDATE memory_batches SET checksum = ? WHERE revision = 2", ("0" * 64,))
        connection.commit()
    finally:
        connection.close()

    reopened = SqliteMemoryPlaneStore(partition_dir)
    try:
        with pytest.raises(MemoryPlaneCorruptionError, match="batch checksum mismatch"):
            reopened.get_record("mem:first")
    finally:
        reopened.partition.close()


def test_partition_rejects_unknown_future_schema(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))
    store.partition.close()

    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        connection.execute("UPDATE partition_schema SET value = '999' WHERE key = 'schema_version'")
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(sqlite3.DatabaseError, match="unsupported or missing partition schema version"):
        SqliteMemoryPlaneStore(partition_dir)


def test_protected_secret_permissions_are_owner_only(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    secret = store.load_or_create_protected_secret(purpose="sqlite-store-test", length=32)
    again = SqliteMemoryPlaneStore(partition_dir).load_or_create_protected_secret(
        purpose="sqlite-store-test", length=32
    )
    assert secret == again
    secret_path = next((partition_dir / ".protected").glob("*.key"))
    assert secret_path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(MemoryPlaneCorruptionError):
        store.load_or_create_protected_secret(purpose="sqlite-store-test", length=64)


def test_batches_are_appended_without_rewriting_history(tmp_path: Path) -> None:
    partition_dir = tmp_path / "store"
    store = SqliteMemoryPlaneStore(partition_dir)
    store.stage_record(_record("mem:one"))
    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        first_row = connection.execute(
            "SELECT rowid, * FROM memory_batches WHERE revision = 1"
        ).fetchone()
    finally:
        connection.close()
    for index in range(5):
        store.stage_record(_record(f"mem:extra:{index}"))
    connection = sqlite3.connect(partition_dir / "partition.sqlite3")
    try:
        first_row_after = connection.execute(
            "SELECT rowid, * FROM memory_batches WHERE revision = 1"
        ).fetchone()
        count = connection.execute("SELECT COUNT(*) FROM memory_batches").fetchone()[0]
    finally:
        connection.close()
    assert first_row == first_row_after
    assert count == 6


def test_shared_partition_serves_two_domain_store_views(tmp_path: Path) -> None:
    partition = PartitionDataRepository(tmp_path / "store" / "partition.sqlite3")
    try:
        first = SqliteMemoryPlaneStore(partition)
        second = SqliteMemoryPlaneStore(partition)
        first.stage_record(_record("mem:first"))
        revision, records = second.read_snapshot()
        assert revision == 1
        assert [record.memory_id for record in records] == ["mem:first"]
    finally:
        partition.close()
