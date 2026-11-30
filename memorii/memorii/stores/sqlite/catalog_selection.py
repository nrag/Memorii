"""Verified, rebuildable scope lookup for selected learned activations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import zip_longest
from typing import TYPE_CHECKING, NamedTuple

from memorii.stores.sqlite.materialization_accumulator import MAX_WITNESS_KEY_BYTES
from memorii.stores.sqlite.materialization_sql import materialization_witness_key

if TYPE_CHECKING:
    from memorii.core.memory_plane.models import CanonicalMemoryRecord

_ATTEMPT_KIND = "learned_ontology_activation_attempt_v1"
_TABLE = "catalog_selected_activations"
_INDEX = "catalog_selected_activations_by_scope"
_CHANGED_KEYS = "catalog_selection_changed_keys"
_KEY_COLUMNS = "principal_id,agent_id,memory_id"
_KEY_ORDER = "principal_id COLLATE BINARY,agent_id COLLATE BINARY,memory_id COLLATE BINARY"
_LAYOUT = {
    _TABLE: (
        f"CREATE TABLE {_TABLE} (memory_id TEXT PRIMARY KEY, principal_id TEXT NOT NULL,"
        " agent_id TEXT NOT NULL) WITHOUT ROWID, STRICT"
    ),
    _INDEX: f"CREATE INDEX {_INDEX} ON {_TABLE}(principal_id, agent_id, memory_id)",
}


class CatalogSelectionRow(NamedTuple):
    """One selected activation keyed by its exact scope and memory identity."""

    principal_id: str
    agent_id: str
    memory_id: str


def selected_activation_witness_prefix(principal_id: str, agent_id: str) -> bytes:
    """Encode a complete scope prefix in SQLite UTF-8 BINARY order."""
    return materialization_witness_key((principal_id, agent_id))


def selected_activation_witness_key(principal_id: str, agent_id: str, memory_id: str) -> bytes:
    return materialization_witness_key((principal_id, agent_id, memory_id))


@dataclass
class CatalogSelectionCapture:
    changed_keys: tuple[CatalogSelectionRow, ...] = ()


def has_catalog_selection_lookup(connection: sqlite3.Connection) -> bool:
    rows = dict(connection.execute(
        "SELECT name,sql FROM main.sqlite_schema WHERE name IN (?,?)", (_TABLE, _INDEX),
    ))
    if not rows:
        return False
    if rows != _LAYOUT:
        raise sqlite3.DatabaseError("catalog selection lookup differs from the declared layout")
    return True


def selected_activation_scope(record: CanonicalMemoryRecord) -> tuple[str, str] | None:
    """Return the canonical scope for a selected activation attempt."""
    from pydantic import ValidationError

    from memorii.core.semantic_ingestion.learned_relation import OntologyActivation

    try:
        attempt = OntologyActivation.model_validate(record.content.get("activation"))
    except ValidationError:
        # An invalid attempt does not establish a selected child in the
        # canonical reader. A present child pointer still blocks fallback.
        return None
    if attempt.status != "selected":
        return None
    return attempt.catalog_scope.principal_id, attempt.catalog_scope.agent_id


def _scope(raw_record: str) -> tuple[str, str] | None:
    # Load lazily so the physical store can initialize before core services.
    from memorii.core.memory_plane.models import CanonicalMemoryRecord

    return selected_activation_scope(CanonicalMemoryRecord.model_validate_json(raw_record))


def _canonical_attempt_rows(connection: sqlite3.Connection) -> Iterator[tuple[str, str, str]]:
    # The kind index is covered by raw-payload Tier B parity before this
    # projection is verified. Installation backfill runs on a verified copy.
    rows = connection.execute(
        "SELECT c.memory_id, CAST(p.body AS TEXT)"
        " FROM memory_current_records c INDEXED BY memory_current_records_source_kind_lookup"
        " JOIN memory_payloads p USING (payload_digest) WHERE c.source_kind=? ORDER BY c.memory_id",
        (_ATTEMPT_KIND,),
    )
    for memory_id, raw_record in rows:
        if (scope := _scope(raw_record)) is not None:
            yield memory_id, *scope


def install_catalog_selection_lookup(connection: sqlite3.Connection) -> None:
    if has_catalog_selection_lookup(connection):
        return
    for statement in _LAYOUT.values():
        connection.execute(statement)
    connection.executemany(
        f"INSERT INTO {_TABLE}(memory_id,principal_id,agent_id) VALUES (?,?,?)",
        _canonical_attempt_rows(connection),
    )


def update_catalog_selection_lookup(
    connection: sqlite3.Connection, records: Iterable[tuple[str, str, str]],
) -> None:
    if not has_catalog_selection_lookup(connection):
        # Legacy formats keep their historical read path until owner staging.
        return
    for memory_id, source_kind, raw_record in records:
        scope = _scope(raw_record) if source_kind == _ATTEMPT_KIND else None
        if scope is None:
            connection.execute(f"DELETE FROM {_TABLE} WHERE memory_id=?", (memory_id,))
        else:
            connection.execute(
                f"INSERT INTO {_TABLE}(memory_id,principal_id,agent_id) VALUES (?,?,?)"
                " ON CONFLICT(memory_id) DO UPDATE SET principal_id=excluded.principal_id,agent_id=excluded.agent_id",
                (memory_id, *scope),
            )


def verify_catalog_selection_lookup(connection: sqlite3.Connection) -> None:
    if not has_catalog_selection_lookup(connection):
        return
    base = connection.execute(f"SELECT memory_id,principal_id,agent_id FROM {_TABLE} ORDER BY memory_id")
    if any(
        expected != (tuple(actual) if actual is not None else None)
        for expected, actual in zip_longest(_canonical_attempt_rows(connection), base)
    ):
        raise sqlite3.DatabaseError("catalog selection lookup differs from canonical records")
    table_rows = connection.execute(
        f"SELECT principal_id,agent_id,memory_id FROM {_TABLE} INDEXED BY sqlite_autoindex_{_TABLE}_1"
        " ORDER BY principal_id,agent_id,memory_id",
    )
    index_rows = connection.execute(
        f"SELECT principal_id,agent_id,memory_id FROM {_TABLE} INDEXED BY {_INDEX}"
        " ORDER BY principal_id,agent_id,memory_id",
    )
    if any(left != right for left, right in zip_longest(table_rows, index_rows)):
        raise sqlite3.DatabaseError("catalog selection index differs from its base rows")


def iter_catalog_selection_rows(connection: sqlite3.Connection) -> Iterator[CatalogSelectionRow]:
    """Stream the lookup after full parity verification in the caller's transaction."""
    if not connection.in_transaction or not has_catalog_selection_lookup(connection):
        raise sqlite3.DatabaseError("catalog selection seeding requires a verified lookup transaction")
    for row in connection.execute(f"SELECT {_KEY_COLUMNS} FROM {_TABLE} INDEXED BY {_INDEX} ORDER BY {_KEY_ORDER}"):
        yield CatalogSelectionRow(*row)


def catalog_selection_row(connection: sqlite3.Connection, key: CatalogSelectionRow) -> CatalogSelectionRow | None:
    """Read final membership for one key in the caller's lookup transaction."""
    if not connection.in_transaction:
        raise sqlite3.DatabaseError("catalog selection membership requires a lookup transaction")
    row = connection.execute(
        f"SELECT {_KEY_COLUMNS} FROM {_TABLE} WHERE principal_id=? AND agent_id=? AND memory_id=?",
        key,
    ).fetchone()
    return None if row is None else CatalogSelectionRow(*row)


@contextmanager
def capture_catalog_selection_changes(connection: sqlite3.Connection) -> Iterator[CatalogSelectionCapture]:
    """Capture exact old and new selector keys inside the enclosing write transaction."""
    if not connection.in_transaction or not has_catalog_selection_lookup(connection):
        raise sqlite3.DatabaseError("catalog selection capture requires a lookup transaction")
    schema_version = connection.execute("PRAGMA main.schema_version").fetchone()[0]
    recursive_triggers = connection.execute("PRAGMA recursive_triggers").fetchone()[0]
    connection.execute(
        f"CREATE TEMP TABLE {_CHANGED_KEYS} (principal_id TEXT NOT NULL,agent_id TEXT NOT NULL,"
        "memory_id TEXT NOT NULL,PRIMARY KEY(principal_id,agent_id,memory_id)) WITHOUT ROWID, STRICT"
    )
    capture = CatalogSelectionCapture()
    triggers: list[str] = []
    try:
        connection.execute("PRAGMA recursive_triggers = ON")
        for operation, sources in (("INSERT", ("NEW",)), ("DELETE", ("OLD",)), ("UPDATE", ("OLD", "NEW"))):
            trigger = f"memorii_catalog_selection_{operation.lower()}"
            statements = " ".join(
                f"INSERT INTO {_CHANGED_KEYS} VALUES ({source}.principal_id,{source}.agent_id,{source}.memory_id)"
                " ON CONFLICT DO NOTHING;"
                for source in sources
            )
            condition = (
                " WHEN (OLD.principal_id,OLD.agent_id,OLD.memory_id) IS NOT (NEW.principal_id,NEW.agent_id,NEW.memory_id)"
                if operation == "UPDATE"
                else ""
            )
            connection.execute(
                f"CREATE TEMP TRIGGER {trigger} AFTER {operation} ON main.{_TABLE}{condition} BEGIN {statements} END"
            )
            triggers.append(trigger)
        yield capture
        if connection.execute("PRAGMA main.schema_version").fetchone()[0] != schema_version:
            raise sqlite3.DatabaseError("partition schema changed during catalog selection capture")
        capture.changed_keys = tuple(
            CatalogSelectionRow(*row)
            for row in connection.execute(f"SELECT {_KEY_COLUMNS} FROM temp.{_CHANGED_KEYS} ORDER BY {_KEY_ORDER}")
        )
    finally:
        for trigger in triggers:
            connection.execute(f"DROP TRIGGER temp.{trigger}")
        connection.execute(f"DROP TABLE temp.{_CHANGED_KEYS}")
        connection.execute(f"PRAGMA recursive_triggers = {int(recursive_triggers)}")


def selected_catalog_activation_id(
    connection: sqlite3.Connection, *, principal_id: str, agent_id: str,
) -> str | None:
    if not has_catalog_selection_lookup(connection):
        raise sqlite3.DatabaseError("catalog metadata requires the verified selection scope lookup")
    row = connection.execute(
        "SELECT CASE WHEN length(CAST(memory_id AS BLOB))<=? THEN memory_id END"
        f" FROM {_TABLE} INDEXED BY {_INDEX} WHERE principal_id=? AND agent_id=?"
        " ORDER BY memory_id LIMIT 1",
        (MAX_WITNESS_KEY_BYTES, principal_id, agent_id),
    ).fetchone()
    if row is not None and type(row[0]) is not str:
        raise sqlite3.DatabaseError("catalog selection exceeds its identity budget")
    return None if row is None else row[0]
