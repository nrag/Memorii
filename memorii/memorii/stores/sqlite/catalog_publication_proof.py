"""Same-transaction witnesses for scoped verification of catalog publications."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from itertools import zip_longest
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from memorii.core.persistence.contracts import (
    CATALOG_PROOF_SIGNATURE_PURPOSE,
    RuntimeMaterializationManifest,
    RuntimePublicationState,
    canonical_json_digest,
)
from memorii.stores.sqlite.catalog_selection import (
    selected_activation_witness_key,
    selected_activation_witness_prefix,
    selected_catalog_activation_id,
)
from memorii.stores.sqlite.materialization_accumulator import (
    MAX_WITNESS_KEY_BYTES,
    WITNESS_NODE_FIXED_BYTES,
    MaterializationAccumulator,
    MaterializationProofBudget,
    MaterializationProofError,
    MaterializationWitnessDelta,
    MaterializationWitnessNode,
    MaterializationWitnessRoot,
)
from memorii.stores.sqlite.materialization_sql import (
    MaterializationForest,
    materialization_witness_key,
    materialization_witness_value,
)
from memorii.stores.sqlite.raw_memory_payloads import RAW_CURRENT_BASE_SELECTOR, payload_digest

CURRENT_RECORDS = "memory_current_records"
PAYLOADS = "memory_payloads"
SELECTED_ACTIVATIONS = "catalog_selected_activations"
CATALOG_WITNESS_MATERIALIZATIONS = frozenset({CURRENT_RECORDS, PAYLOADS})
CatalogProofTree = Literal["memory_current_records", "memory_payloads", "catalog_selected_activations"]
_TREES: tuple[CatalogProofTree, ...] = (CURRENT_RECORDS, PAYLOADS, SELECTED_ACTIVATIONS)

_MAX_STATEMENT_BYTES = 4 << 10
_MAX_MANIFEST_BYTES = 64 << 10
_HEX_DIGEST = r"^[0-9a-f]{64}$"
_HEX_SIGNATURE = r"^[0-9a-f]{128}$"
_RECORD_KEY_DOMAIN = b"memorii.catalog-record-key.v1\x00"

_HEADER = "catalog_publication_proof"
_NODES = "catalog_publication_proof_nodes"
_LOCATOR = "catalog_publication_proof_nodes_by_digest"
_LAYOUT = {
    _HEADER: (
        f"CREATE TABLE {_HEADER} (id INTEGER PRIMARY KEY CHECK(id=1), "
        "manifest BLOB NOT NULL, statement BLOB NOT NULL, "
        "current_records_root BLOB NOT NULL CHECK(length(current_records_root)=32), "
        "payloads_root BLOB NOT NULL CHECK(length(payloads_root)=32)) STRICT"
    ),
    _NODES: (
        f"CREATE TABLE {_NODES} (catalog TEXT NOT NULL "
        "CHECK(catalog IN ('memory_current_records','memory_payloads','catalog_selected_activations')), "
        "node_key BLOB NOT NULL, node_digest BLOB NOT NULL CHECK(length(node_digest)=32), "
        "value_digest BLOB NOT NULL CHECK(length(value_digest)=32), "
        "left_digest BLOB NOT NULL CHECK(length(left_digest)=32), "
        "right_digest BLOB NOT NULL CHECK(length(right_digest)=32), "
        "row_count INTEGER NOT NULL CHECK(row_count>0), PRIMARY KEY(catalog,node_key)) WITHOUT ROWID, STRICT"
    ),
    _LOCATOR: f"CREATE UNIQUE INDEX {_LOCATOR} ON {_NODES}(catalog,node_digest)",
}


class CatalogProofStatement(BaseModel):
    """A local installation's scope commitment for one exact publication."""

    schema_version: Literal[1] = 1
    publication_digest: str = Field(pattern=_HEX_DIGEST)
    current_records_digest: str = Field(pattern=_HEX_DIGEST)
    selected_activations_root: str = Field(pattern=_HEX_DIGEST)
    selected_activations_digest: str = Field(pattern=_HEX_DIGEST)
    selected_activations_count: int = Field(ge=0, lt=2**63)
    provider_inventory_digest: str | None = Field(default=None, pattern=_HEX_DIGEST)
    signature: str = Field(pattern=_HEX_SIGNATURE)

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    def signing_digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json", exclude={"signature"}))


def catalog_record_proof_key(raw_key: bytes) -> bytes:
    """Use a fixed-width locator so unrelated canonical IDs cannot enlarge a path."""
    digest = sha256(_RECORD_KEY_DOMAIN)
    digest.update(raw_key)
    return digest.digest()


def build_catalog_record_projection(raw_records: MaterializationAccumulator) -> MaterializationAccumulator:
    return MaterializationAccumulator.from_sorted_digests(sorted(
        (catalog_record_proof_key(node.key), node.value_digest) for node in raw_records.witness_nodes()
    ))


def has_catalog_publication_proof(connection: sqlite3.Connection) -> bool:
    rows = dict(connection.execute(
        "SELECT name,sql FROM main.sqlite_schema WHERE name IN (?,?,?)", tuple(_LAYOUT),
    ))
    if rows and rows != _LAYOUT:
        raise sqlite3.DatabaseError("catalog publication proof layout differs from its declaration")
    return bool(rows)


def discard_catalog_proof_store(connection: sqlite3.Connection) -> None:
    """Remove only the owned derived objects from a verified staging image."""
    if not connection.in_transaction:
        raise sqlite3.DatabaseError("catalog proof repair requires the staged write transaction")
    for name in reversed(tuple(_LAYOUT)):
        row = connection.execute("SELECT type FROM main.sqlite_schema WHERE name=?", (name,)).fetchone()
        if row is not None:
            kind = row[0]
            if kind not in {"table", "index", "view", "trigger"}:
                raise sqlite3.DatabaseError("catalog proof repair found an unsupported SQLite object")
            connection.execute(f"DROP {kind.upper()} main.{name}")


@dataclass(frozen=True, slots=True)
class CatalogPublicationProof:
    """Authenticated current roots with one shared proof budget on a pinned read."""

    statement: CatalogProofStatement
    roots: Mapping[CatalogProofTree, MaterializationWitnessRoot]
    budget: MaterializationProofBudget
    connection: sqlite3.Connection

    def matches_witness_store(self, trees: Mapping[CatalogProofTree, MaterializationAccumulator]) -> bool:
        """Compare the complete derived store against independently verified data during repair."""
        for catalog, tree in trees.items():
            root = self.roots[catalog]
            if (root.root_digest, root.row_count) != (tree.root_digest, tree.row_count):
                return False
            rows = self.connection.execute(
                f"SELECT node_key,node_digest,value_digest,left_digest,right_digest,row_count FROM {_NODES}"
                f" INDEXED BY sqlite_autoindex_{_NODES}_1 WHERE catalog=? ORDER BY node_key", (catalog,),
            )
            expected_locations = []
            for row, node in zip_longest(rows, tree.witness_nodes()):
                if node is None or row is None or tuple(row) != (
                    node.key, node.publication_digest(), node.value_digest, node.left_digest, node.right_digest, node.row_count,
                ):
                    return False
                expected_locations.append((row[1], row[0]))
            locations = self.connection.execute(
                f"SELECT node_digest,node_key FROM {_NODES} INDEXED BY {_LOCATOR} WHERE catalog=? ORDER BY node_digest",
                (catalog,),
            )
            if any(
                actual is None or tuple(actual) != expected
                for actual, expected in zip_longest(locations, sorted(expected_locations))
            ):
                return False
        return True

    def lookup(self, catalog: CatalogProofTree, key: bytes) -> bytes | None:
        if len(key) > MAX_WITNESS_KEY_BYTES:
            raise MaterializationProofError("invalid materialization witness lookup key")
        if catalog == CURRENT_RECORDS:
            key = catalog_record_proof_key(key)
        return self.roots[catalog].lookup(
            key, read_node=lambda digest, remaining: self._node(catalog, digest, remaining), budget=self.budget,
        )

    def selected_activation_at_or_after(self, key: bytes) -> MaterializationWitnessNode | None:
        return self.roots[SELECTED_ACTIVATIONS].lower_bound(
            key, read_node=lambda digest, remaining: self._node(SELECTED_ACTIVATIONS, digest, remaining),
            budget=self.budget,
        )

    def read_record_body(self, memory_id: str, *, remaining_bytes: int) -> bytes | None:
        expected = self.lookup(CURRENT_RECORDS, materialization_witness_key((memory_id,)))
        if expected is None:
            if self.connection.execute(
                f"SELECT 1 FROM memory_current_records {RAW_CURRENT_BASE_SELECTOR} WHERE memory_id=?", (memory_id,),
            ).fetchone() is not None:
                raise sqlite3.DatabaseError("catalog record contradicts authenticated absence")
            return None
        row = self.connection.execute(
            "SELECT memory_id,batch_revision,payload_digest,status,domain,source_kind,insertion_order,task_id"
            f" FROM memory_current_records {RAW_CURRENT_BASE_SELECTOR} WHERE memory_id=?"
            " AND typeof(memory_id)='text' AND typeof(payload_digest)='blob' AND length(payload_digest)=32"
            " AND length(CAST(memory_id AS BLOB))+length(CAST(status AS BLOB))+length(CAST(domain AS BLOB))"
            " +length(CAST(source_kind AS BLOB))+coalesce(length(CAST(task_id AS BLOB)),0)<=?",
            (memory_id, MAX_WITNESS_KEY_BYTES),
        ).fetchone()
        if row is None or row[0] != memory_id or materialization_witness_value(row) != expected:
            raise sqlite3.DatabaseError("catalog record metadata differs from its authenticated row")
        digest = row[2]
        expected_payload = self.lookup(PAYLOADS, materialization_witness_key((digest,)))
        metadata = self.connection.execute(
            "SELECT payload_digest,raw_size,codec FROM memory_payloads INDEXED BY memory_payloads_digest"
            " WHERE payload_digest=? AND typeof(payload_digest)='blob' AND typeof(raw_size)='integer'"
            " AND raw_size BETWEEN 1 AND ? AND typeof(codec)='integer' AND codec=0",
            (digest, remaining_bytes),
        ).fetchone()
        if metadata is None or metadata[0] != digest or materialization_witness_value(metadata) != expected_payload:
            raise sqlite3.DatabaseError("catalog payload metadata is unverified or exceeds its byte budget")
        row = self.connection.execute(
            "SELECT body FROM memory_payloads INDEXED BY memory_payloads_digest"
            " WHERE payload_digest=? AND typeof(body)='blob' AND length(body)=?", (digest, metadata[1]),
        ).fetchone()
        if row is None or payload_digest(row[0]) != digest:
            raise sqlite3.DatabaseError("catalog payload bytes differ from the authenticated digest")
        return row[0]

    def read_selected_activation_id(self, *, principal_id: str, agent_id: str) -> str | None:
        prefix = selected_activation_witness_prefix(principal_id, agent_id)
        node = self.selected_activation_at_or_after(prefix)
        selected_id = selected_catalog_activation_id(
            self.connection, principal_id=principal_id, agent_id=agent_id,
        )
        if node is None or not node.key.startswith(prefix):
            if selected_id is not None:
                raise sqlite3.DatabaseError("catalog activation conflicts with authenticated scope absence")
            return None
        if (
            selected_id is None or node.key != selected_activation_witness_key(principal_id, agent_id, selected_id)
            or node.value_digest != materialization_witness_value((principal_id, agent_id, selected_id))
        ):
            raise sqlite3.DatabaseError("catalog activation differs from the authenticated scope minimum")
        return selected_id

    def _node(self, catalog: CatalogProofTree, digest: bytes, remaining_bytes: int) -> MaterializationWitnessNode | None:
        maximum_key = min(MAX_WITNESS_KEY_BYTES, remaining_bytes - WITNESS_NODE_FIXED_BYTES)
        row = self.connection.execute(
            f"SELECT node_key,value_digest,left_digest,right_digest,row_count FROM {_NODES}"
            f" INDEXED BY {_LOCATOR} WHERE catalog=? AND node_digest=?"
            " AND typeof(node_key)='blob' AND length(node_key) BETWEEN 1 AND ?"
            " AND typeof(value_digest)='blob' AND length(value_digest)=32"
            " AND typeof(left_digest)='blob' AND length(left_digest)=32"
            " AND typeof(right_digest)='blob' AND length(right_digest)=32"
            " AND typeof(row_count)='integer' AND row_count>0",
            (catalog, digest, maximum_key),
        ).fetchone()
        return None if row is None else MaterializationWitnessNode(row[0], row[1], row[2], row[3], row[4])


def read_catalog_publication_proof(
    connection: sqlite3.Connection, *, publication: RuntimePublicationState,
    expected_catalogs: frozenset[str], verify_signature: Callable[[str, str, str], bool],
) -> CatalogPublicationProof:
    """Bind the proof to a publication already authenticated by the control owner."""
    if not connection.in_transaction or not has_catalog_publication_proof(connection):
        raise sqlite3.DatabaseError("catalog publication proof is unavailable")
    row = connection.execute(
        f"SELECT manifest,statement,current_records_root,payloads_root FROM {_HEADER} WHERE id=1"
        " AND typeof(manifest)='blob' AND length(manifest) BETWEEN 1 AND ?"
        " AND typeof(statement)='blob' AND length(statement) BETWEEN 1 AND ?"
        " AND typeof(current_records_root)='blob' AND length(current_records_root)=32"
        " AND typeof(payloads_root)='blob' AND length(payloads_root)=32",
        (_MAX_MANIFEST_BYTES, _MAX_STATEMENT_BYTES),
    ).fetchone()
    if row is None:
        raise sqlite3.DatabaseError("catalog publication proof is incomplete")
    try:
        manifest = RuntimeMaterializationManifest.model_validate_json(row[0])
        statement = CatalogProofStatement.model_validate_json(row[1])
    except ValidationError as exc:
        raise sqlite3.DatabaseError("catalog publication proof encoding is invalid") from exc
    if row[0] != manifest.model_dump_json().encode() or row[1] != statement.model_dump_json().encode():
        raise sqlite3.DatabaseError("catalog publication proof encoding is not canonical")
    entries = {entry.catalog: entry for entry in manifest.catalogs}
    if (
        entries.keys() != expected_catalogs or manifest.digest() != publication.manifest_digest
        or CURRENT_RECORDS not in entries or PAYLOADS not in entries
        or statement.publication_digest != publication.payload_digest()
        or not verify_signature(CATALOG_PROOF_SIGNATURE_PURPOSE, statement.signing_digest(), statement.signature)
    ):
        raise sqlite3.DatabaseError("catalog publication proof does not match current authority")
    roots: dict[CatalogProofTree, MaterializationWitnessRoot] = {
        CURRENT_RECORDS: MaterializationWitnessRoot(
            CURRENT_RECORDS, entries[CURRENT_RECORDS].row_count, statement.current_records_digest, row[2],
        ),
        PAYLOADS: MaterializationWitnessRoot(PAYLOADS, entries[PAYLOADS].row_count, entries[PAYLOADS].digest, row[3]),
        SELECTED_ACTIVATIONS: MaterializationWitnessRoot(
            SELECTED_ACTIVATIONS, statement.selected_activations_count, statement.selected_activations_digest,
            bytes.fromhex(statement.selected_activations_root),
        ),
    }
    budget = MaterializationProofBudget()
    try:
        for root in roots.values():
            root.validate()
        budget.charge_bytes(sum(len(field) for field in row))
    except MaterializationProofError as exc:
        raise sqlite3.DatabaseError("catalog publication proof roots are invalid") from exc
    return CatalogPublicationProof(statement, roots, budget, connection)


def _write_witness_nodes(
    connection: sqlite3.Connection, catalog: CatalogProofTree, nodes: Iterable[MaterializationWitnessNode],
) -> None:
    connection.executemany(
        f"INSERT INTO {_NODES}(catalog,node_key,node_digest,value_digest,left_digest,right_digest,row_count)"
        " VALUES (?,?,?,?,?,?,?) ON CONFLICT(catalog,node_key) DO UPDATE SET"
        " node_digest=excluded.node_digest,value_digest=excluded.value_digest,"
        " left_digest=excluded.left_digest,right_digest=excluded.right_digest,row_count=excluded.row_count",
        ((catalog, node.key, node.publication_digest(), node.value_digest, node.left_digest, node.right_digest, node.row_count)
         for node in nodes),
    )


def publish_catalog_proof(
    connection: sqlite3.Connection, *, publication: RuntimePublicationState, forest: MaterializationForest,
    current_records: MaterializationAccumulator, selected_activations: MaterializationAccumulator,
    provider_inventory_digest: str | None,
    sign: Callable[[str, str], str], deltas: Mapping[CatalogProofTree, MaterializationWitnessDelta] | None = None,
) -> None:
    """Persist witness rows with the exact data publication before SQLite commit.

    The caller owns verification of the complete source state when seeding.
    A delta applies only to the exact authenticated predecessor and its
    verified change paths.
    """
    if not connection.in_transaction or forest.manifest.digest() != publication.manifest_digest:
        raise sqlite3.DatabaseError("catalog proof requires the exact candidate publication transaction")
    if not has_catalog_publication_proof(connection):
        if deltas is not None:
            raise sqlite3.DatabaseError("catalog proof delta requires a prepared predecessor")
        for statement in _LAYOUT.values():
            connection.execute(statement)
    trees = dict(forest.trees)
    if current_records.row_count != trees[CURRENT_RECORDS].row_count:
        raise sqlite3.DatabaseError("catalog point projection differs from the candidate record count")
    trees[CURRENT_RECORDS] = current_records
    selected_digest = selected_activations.catalog_digest(SELECTED_ACTIVATIONS)
    unsigned = CatalogProofStatement(
        publication_digest=publication.payload_digest(),
        current_records_digest=current_records.catalog_digest(CURRENT_RECORDS),
        selected_activations_root=selected_activations.root_digest.hex(),
        selected_activations_digest=selected_digest,
        selected_activations_count=selected_activations.row_count, provider_inventory_digest=provider_inventory_digest,
        signature="0" * 128,
    )
    statement = CatalogProofStatement.model_validate({
        **unsigned.model_dump(), "signature": sign(CATALOG_PROOF_SIGNATURE_PURPOSE, unsigned.signing_digest()),
    })
    if deltas is None:
        connection.execute(f"DELETE FROM {_NODES}")
        trees[SELECTED_ACTIVATIONS] = selected_activations
        for catalog in _TREES:
            _write_witness_nodes(connection, catalog, trees[catalog].witness_nodes())
    else:
        for catalog, delta in deltas.items():
            connection.executemany(
                f"DELETE FROM {_NODES} WHERE catalog=? AND node_key=?",
                ((catalog, key) for key in delta.deleted_keys),
            )
            _write_witness_nodes(connection, catalog, delta.upserts)
    connection.execute(
        f"INSERT INTO {_HEADER}(id,manifest,statement,current_records_root,payloads_root) VALUES (1,?,?,?,?)"
        " ON CONFLICT(id) DO UPDATE SET manifest=excluded.manifest,statement=excluded.statement,"
        " current_records_root=excluded.current_records_root,payloads_root=excluded.payloads_root",
        (forest.manifest.model_dump_json().encode(), statement.model_dump_json().encode(),
         trees[CURRENT_RECORDS].root_digest, trees[PAYLOADS].root_digest),
    )
