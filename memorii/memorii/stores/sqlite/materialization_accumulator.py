"""Immutable ordered Merkle accumulator for verified catalog materializations."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from hashlib import sha256
from typing import NamedTuple

_DOMAIN = b"memorii.materialization-accumulator.v1\x00"
_EMPTY_DIGEST = sha256(_DOMAIN + b"empty").digest()
_DIGEST_LENGTH = len(_EMPTY_DIGEST)
_NODE_DOMAIN = _DOMAIN + b"node\x00"
_PRIORITY_DOMAIN = _DOMAIN + b"priority\x00"
MAX_WITNESS_KEY_BYTES = 16 << 10
MAX_WITNESS_PATH_NODES = 128
MAX_PROOF_NODES = 65_536
MAX_PROOF_BYTES = 16 << 20
WITNESS_NODE_FIXED_BYTES = 3 * _DIGEST_LENGTH + 8
_MAX_ROW_COUNT = (1 << 63) - 1


def _frame(value: bytes) -> bytes:
    return len(value).to_bytes(8, "big") + value


def row_value_digest(value: bytes) -> bytes:
    """Hash encoded row bytes without retaining large values in the tree."""
    digest = sha256(_DOMAIN + b"value\x00")
    digest.update(value)
    return digest.digest()


def _priority(key: bytes) -> bytes:
    return sha256(_PRIORITY_DOMAIN + key).digest()


def _catalog_digest(catalog: str, root_digest: bytes) -> str:
    return sha256(_DOMAIN + b"catalog\x00" + _frame(catalog.encode("utf-8")) + root_digest).hexdigest()


def _node_digest(key: bytes, value_digest: bytes, left: bytes, right: bytes, row_count: int) -> bytes:
    return sha256(
        b"".join(
            (
                _NODE_DOMAIN,
                len(key).to_bytes(8, "big"),
                key,
                value_digest,
                left,
                right,
                row_count.to_bytes(8, "big"),
            )
        )
    ).digest()


class MaterializationProofError(ValueError):
    """The witness could not prove an answer within the catalog budget."""


class MaterializationProofBudget:
    """Shared bound on actual witness fields and fetched nodes across one operation."""

    def __init__(self, *, max_nodes: int = MAX_PROOF_NODES, max_bytes: int = MAX_PROOF_BYTES) -> None:
        if (
            type(max_nodes) is not int
            or not 0 <= max_nodes <= MAX_PROOF_NODES
            or type(max_bytes) is not int
            or not 0 <= max_bytes <= MAX_PROOF_BYTES
        ):
            raise ValueError("invalid materialization proof budget")
        self._remaining_nodes = max_nodes
        self._remaining_bytes = max_bytes

    @property
    def remaining_nodes(self) -> int:
        return self._remaining_nodes

    @property
    def remaining_bytes(self) -> int:
        return self._remaining_bytes

    def charge_bytes(self, byte_count: int) -> None:
        if type(byte_count) is not int or not 0 <= byte_count <= self._remaining_bytes:
            raise MaterializationProofError("materialization proof exceeds its byte budget")
        self._remaining_bytes -= byte_count

    def _require_node_budget(self) -> None:
        if self._remaining_nodes == 0:
            raise MaterializationProofError("materialization proof exceeds its node budget")
        if self._remaining_bytes < WITNESS_NODE_FIXED_BYTES:
            raise MaterializationProofError("materialization proof exceeds its byte budget")

    def _charge_node(self, byte_count: int) -> None:
        self.charge_bytes(byte_count)
        self._remaining_nodes -= 1


@dataclass(frozen=True, slots=True)
class MaterializationWitnessNode:
    """Existing Merkle node preimage, without duplicated locator or derived priority."""

    key: bytes
    value_digest: bytes
    left_digest: bytes
    right_digest: bytes
    row_count: int

    @property
    def field_bytes(self) -> int:
        return WITNESS_NODE_FIXED_BYTES + len(self.key)

    def validate(self) -> None:
        if (
            type(self.key) is not bytes
            or len(self.key) > MAX_WITNESS_KEY_BYTES
            or any(
                type(digest) is not bytes or len(digest) != _DIGEST_LENGTH
                for digest in (
                    self.value_digest,
                    self.left_digest,
                    self.right_digest,
                )
            )
            or type(self.row_count) is not int
            or not 1 <= self.row_count <= _MAX_ROW_COUNT
        ):
            raise MaterializationProofError("invalid materialization witness node framing")
        children = int(self.left_digest != _EMPTY_DIGEST) + int(self.right_digest != _EMPTY_DIGEST)
        if self.row_count <= children or (children == 0 and self.row_count != 1):
            raise MaterializationProofError("invalid materialization witness node count")

    def digest(self) -> bytes:
        self.validate()
        return self.publication_digest()

    def publication_digest(self) -> bytes:
        """Hash an accumulator-produced preimage without applying read limits."""
        return _node_digest(self.key, self.value_digest, self.left_digest, self.right_digest, self.row_count)


# The SQLite owner limits the returned key with both its framing and the
# supplied remaining byte budget before retrieving any witness fields.
MaterializationWitnessReader = Callable[[bytes, int], MaterializationWitnessNode | None]


@dataclass(frozen=True, slots=True)
class MaterializationWitnessRoot:
    """Bind the untrusted raw root to an authenticated catalog digest and count."""

    catalog: str
    row_count: int
    catalog_digest: str
    root_digest: bytes

    def lookup(
        self,
        key: bytes,
        *,
        read_node: MaterializationWitnessReader,
        budget: MaterializationProofBudget,
    ) -> bytes | None:
        for node in self._path(key, read_node, budget):
            if node.key == key:
                return node.value_digest
        return None

    def lower_bound(
        self,
        key: bytes,
        *,
        read_node: MaterializationWitnessReader,
        budget: MaterializationProofBudget,
    ) -> MaterializationWitnessNode | None:
        """Prove the smallest key at or above the bound by reaching an empty child."""
        result = None
        for node in self._path(key, read_node, budget):
            if node.key >= key:
                result = node
        return result

    def validate(self) -> None:
        if (
            type(self.catalog) is not str
            or not self.catalog
            or type(self.row_count) is not int
            or not 0 <= self.row_count <= _MAX_ROW_COUNT
            or type(self.root_digest) is not bytes
            or len(self.root_digest) != _DIGEST_LENGTH
            or (self.root_digest == _EMPTY_DIGEST) != (self.row_count == 0)
            or _catalog_digest(self.catalog, self.root_digest) != self.catalog_digest
        ):
            raise MaterializationProofError("materialization witness root disagrees with its catalog")

    def _path(
        self,
        key: bytes,
        read_node: MaterializationWitnessReader,
        budget: MaterializationProofBudget,
    ) -> Iterator[MaterializationWitnessNode]:
        self.validate()
        if type(key) is not bytes or len(key) > MAX_WITNESS_KEY_BYTES:
            raise MaterializationProofError("invalid materialization witness lookup key")
        digest = self.root_digest
        lower: bytes | None = None
        upper: bytes | None = None
        minimum_rows = maximum_rows = self.row_count
        for _ in range(MAX_WITNESS_PATH_NODES):
            if digest == _EMPTY_DIGEST:
                return
            budget._require_node_budget()
            node = read_node(digest, budget.remaining_bytes)
            if node is None:
                raise MaterializationProofError("materialization witness node is missing")
            node.validate()
            budget._charge_node(node.field_bytes)
            if (
                node.publication_digest() != digest
                or not minimum_rows <= node.row_count <= maximum_rows
                or (lower is not None and node.key <= lower)
                or (upper is not None and node.key >= upper)
            ):
                raise MaterializationProofError("materialization witness node disagrees with its path")
            yield node
            if key <= node.key:
                digest, sibling, upper = node.left_digest, node.right_digest, node.key
            else:
                digest, sibling, lower = node.right_digest, node.left_digest, node.key
            # An empty sibling makes the expected child count exact.
            maximum_rows = node.row_count - 1 - int(sibling != _EMPTY_DIGEST)
            minimum_rows = maximum_rows if sibling == _EMPTY_DIGEST else 1
        if digest != _EMPTY_DIGEST:
            raise MaterializationProofError("materialization witness exceeds its path depth")


class _Node(NamedTuple):
    key: bytes
    value_digest: bytes
    priority: bytes
    left: _Node | None
    right: _Node | None
    subtree_size: int
    digest: bytes


def _root_digest(node: _Node | None) -> bytes:
    return _EMPTY_DIGEST if node is None else node.digest


def _count(node: _Node | None) -> int:
    return 0 if node is None else node.subtree_size


def _node(
    key: bytes,
    value_digest: bytes,
    priority: bytes,
    left: _Node | None = None,
    right: _Node | None = None,
) -> _Node:
    count = 1
    left_digest = right_digest = _EMPTY_DIGEST
    if left is not None:
        count += left.subtree_size
        left_digest = left.digest
    if right is not None:
        count += right.subtree_size
        right_digest = right.digest
    digest = _node_digest(key, value_digest, left_digest, right_digest, count)
    return _Node(key, value_digest, priority, left, right, count, digest)


def _children(
    node: _Node,
    left: _Node | None,
    right: _Node | None,
    capture: MaterializationWitnessCapture | None,
) -> _Node:
    created = _node(node.key, node.value_digest, node.priority, left, right)
    if capture is not None:
        capture._track(created, node)
    return created


def _replace_child(
    node: _Node,
    child: _Node | None,
    capture: MaterializationWitnessCapture | None,
    *,
    was_left: bool,
) -> _Node:
    if was_left:
        return _children(node, child, node.right, capture)
    return _children(node, node.left, child, capture)


def _merge(
    left: _Node | None,
    right: _Node | None,
    capture: MaterializationWitnessCapture | None,
) -> _Node | None:
    """Join two ordered subtrees, reusing their untouched branches."""
    path: list[tuple[_Node, bool]] = []
    while left is not None and right is not None:
        if (left.priority, left.key) < (right.priority, right.key):
            path.append((left, False))
            left = left.right
        else:
            path.append((right, True))
            right = right.left
    merged = left if left is not None else right
    for parent, was_left in reversed(path):
        merged = _replace_child(parent, merged, capture, was_left=was_left)
    return merged


def _witness(node: _Node) -> MaterializationWitnessNode:
    return MaterializationWitnessNode(
        node.key,
        node.value_digest,
        _root_digest(node.left),
        _root_digest(node.right),
        node.subtree_size,
    )


@dataclass(frozen=True, slots=True)
class MaterializationAccumulator:
    """Canonical Cartesian tree with deterministic, hash-distributed priorities.

    In-order traversal follows the encoded primary keys. Key-derived priorities
    make a specific set of rows produce one shape, independent of mutation order.
    Changed rows replace only their search paths, leaving the prior tree intact
    for publication failure or rollback.
    """

    _root: _Node | None = None

    @classmethod
    def empty(cls) -> MaterializationAccumulator:
        return cls()

    @classmethod
    def from_sorted_rows(cls, rows: Iterable[tuple[bytes, bytes]]) -> MaterializationAccumulator:
        return cls.from_sorted_digests((key, row_value_digest(value)) for key, value in rows)

    @classmethod
    def from_sorted_digests(cls, rows: Iterable[tuple[bytes, bytes]]) -> MaterializationAccumulator:
        """Build in one pass in time linear in the number of sorted leaves."""
        spine: list[tuple[bytes, bytes, bytes, _Node | None]] = []
        previous_key: bytes | None = None
        for key, value_digest in rows:
            if previous_key is not None and key <= previous_key:
                raise ValueError("materialization keys must be strictly increasing")
            if len(value_digest) != _DIGEST_LENGTH:
                raise ValueError("invalid materialization row digest length")
            previous_key = key
            priority = _priority(key)
            left = None
            # The current key follows every key on the spine. Equal
            # priorities therefore keep the same key-based tiebreak.
            while spine and priority < spine[-1][2]:
                prior_key, prior_value, prior_priority, prior_left = spine.pop()
                left = _node(prior_key, prior_value, prior_priority, prior_left, left)
            spine.append((key, value_digest, priority, left))
        right = None
        for key, value_digest, priority, left in reversed(spine):
            right = _node(key, value_digest, priority, left, right)
        return cls(right)

    @property
    def row_count(self) -> int:
        return _count(self._root)

    @property
    def root_digest(self) -> bytes:
        return _root_digest(self._root)

    def catalog_digest(self, catalog: str) -> str:
        return _catalog_digest(catalog, self.root_digest)

    def witness_nodes(self) -> Iterator[MaterializationWitnessNode]:
        """Stream the whole witness tree in key order for a verified rebuild."""
        path: list[_Node] = []
        current = self._root
        while path or current is not None:
            if current is not None:
                path.append(current)
                current = current.left
            else:
                current = path.pop()
                yield _witness(current)
                current = current.right

    def lookup_digest(self, key: bytes) -> bytes | None:
        node = self._root
        while node is not None:
            if key == node.key:
                return node.value_digest
            node = node.left if key < node.key else node.right
        return None

    def _search(self, key: bytes) -> tuple[_Node | None, list[tuple[_Node, bool]]]:
        path: list[tuple[_Node, bool]] = []
        node = self._root
        while node is not None and key != node.key:
            was_left = key < node.key
            path.append((node, was_left))
            node = node.left if was_left else node.right
        return node, path

    def upsert(self, key: bytes, value: bytes) -> MaterializationAccumulator:
        return self.upsert_digest(key, row_value_digest(value))

    def upsert_digest(self, key: bytes, value_digest: bytes) -> MaterializationAccumulator:
        return self._upsert_digest(key, value_digest, None)

    def _upsert_digest(
        self,
        key: bytes,
        value_digest: bytes,
        capture: MaterializationWitnessCapture | None,
    ) -> MaterializationAccumulator:
        if len(value_digest) != _DIGEST_LENGTH:
            raise ValueError("invalid materialization row digest length")
        current, path = self._search(key)
        if current is not None and current.value_digest == value_digest:
            return self
        if current is None:
            updated = _node(key, value_digest, _priority(key))
        else:
            updated = _node(key, value_digest, current.priority, current.left, current.right)
        if capture is not None:
            capture._track(updated, current)
        for parent, was_left in reversed(path):
            if (updated.priority, updated.key) >= (parent.priority, parent.key):
                updated = _replace_child(parent, updated, capture, was_left=was_left)
            elif was_left:
                rotated_parent = _children(parent, updated.right, parent.right, capture)
                updated = _children(updated, updated.left, rotated_parent, capture)
            else:
                rotated_parent = _children(parent, parent.left, updated.left, capture)
                updated = _children(updated, rotated_parent, updated.right, capture)
        return MaterializationAccumulator(updated)

    def delete(self, key: bytes) -> MaterializationAccumulator:
        return self._delete(key, None)

    def _delete(self, key: bytes, capture: MaterializationWitnessCapture | None) -> MaterializationAccumulator:
        current, path = self._search(key)
        if current is None:
            raise KeyError(key)
        if capture is not None:
            capture._remember(current)
        updated = _merge(current.left, current.right, capture)
        for parent, was_left in reversed(path):
            updated = _replace_child(parent, updated, capture, was_left=was_left)
        return MaterializationAccumulator(updated)


@dataclass(frozen=True, slots=True)
class MaterializationWitnessDelta:
    upserts: tuple[MaterializationWitnessNode, ...]
    deleted_keys: tuple[bytes, ...]


class MaterializationWitnessCapture:
    """Capture final witness changes while mutating a protected predecessor tree."""

    def __init__(self, base: MaterializationAccumulator) -> None:
        self._tree = base
        self._created: dict[int, _Node] = {}
        self._predecessors: dict[bytes, bytes] = {}
        self._deleted: set[bytes] = set()

    @property
    def tree(self) -> MaterializationAccumulator:
        return self._tree

    def upsert_digest(self, key: bytes, value_digest: bytes) -> None:
        self._tree = self._tree._upsert_digest(key, value_digest, self)
        self._deleted.discard(key)

    def delete(self, key: bytes) -> None:
        self._tree = self._tree._delete(key, self)
        self._deleted.add(key)

    def delta(self) -> MaterializationWitnessDelta:
        upserts = []
        pending = [self._tree._root]
        while pending:
            node = pending.pop()
            if node is None or id(node) not in self._created:
                continue
            if node.digest != self._predecessors.get(node.key):
                upserts.append(_witness(node))
            pending.extend((node.right, node.left))
        return MaterializationWitnessDelta(
            tuple(upserts),
            tuple(sorted(self._deleted & self._predecessors.keys())),
        )

    def _remember(self, original: _Node) -> None:
        if id(original) not in self._created:
            self._predecessors[original.key] = original.digest

    def _track(self, created: _Node, original: _Node | None) -> None:
        if original is not None:
            self._remember(original)
        # Keep all created nodes alive until the capture finishes so their
        # identity cannot be reused and mistaken for an unchanged subtree.
        self._created[id(created)] = created
