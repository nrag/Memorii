"""Verify canonical rebuild parity and immutable incremental manifest updates."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest
from memorii.stores.sqlite.materialization_accumulator import (
    MAX_WITNESS_KEY_BYTES,
    MAX_WITNESS_PATH_NODES,
    MaterializationAccumulator,
    MaterializationProofBudget,
    MaterializationProofError,
    MaterializationWitnessCapture,
    MaterializationWitnessNode,
    MaterializationWitnessRoot,
    _node,
    _priority,
    row_value_digest,
)
from memorii.stores.sqlite.materialization_sql import _key_bytes


def test_bulk_root_matches_both_directions_and_shuffled_mutation_orders() -> None:
    rows = [(index.to_bytes(4, "big"), f"fixture:{index}".encode()) for index in range(250)]
    expected = MaterializationAccumulator.from_sorted_rows(rows)
    assert expected.row_count == len(rows)
    rng = random.Random(17)
    assert expected.catalog_digest("first") != expected.catalog_digest("second")
    for permutation in (rows, reversed(rows), rng.sample(rows, len(rows))):
        result = MaterializationAccumulator.empty()
        for key, value in permutation:
            result = result.upsert(key, value)
        assert result.catalog_digest("memory") == expected.catalog_digest("memory")
        assert result.row_count == expected.row_count


def test_random_incremental_changes_match_a_fresh_bulk_rebuild() -> None:
    rng = random.Random(31)
    rows: dict[bytes, bytes] = {}
    current = MaterializationAccumulator.empty()
    for operation in range(500):
        key = rng.randrange(100).to_bytes(4, "big")
        previous = current
        prior_digest = previous.catalog_digest("memory_records")
        prior_lookup = previous.lookup_digest(key)
        if key in rows and operation % 3 == 0:
            del rows[key]
            current = current.delete(key)
            assert current.lookup_digest(key) is None
        else:
            value = f"change:{operation}:\x00".encode()
            rows[key] = value
            current = current.upsert_digest(key, row_value_digest(value))
            assert current.lookup_digest(key) == row_value_digest(value)
            assert current.upsert(key, value) is current
        assert previous.catalog_digest("memory_records") == prior_digest
        assert previous.lookup_digest(key) == prior_lookup
        expected = MaterializationAccumulator.from_sorted_rows(sorted(rows.items()))
        assert current.catalog_digest("memory_records") == expected.catalog_digest("memory_records")
        assert current.row_count == len(rows)


def test_arbitrary_encoded_keys_and_byte_boundaries_affect_the_commitment() -> None:
    empty = MaterializationAccumulator.empty()
    tree = MaterializationAccumulator.from_sorted_rows([(b"", b"x"), (b"\x00", b""), (b"x", b"\x00")])
    assert tree.lookup_digest(b"") == row_value_digest(b"x")
    assert tree.lookup_digest(b"\x00") == row_value_digest(b"")
    assert tree.catalog_digest("x") != empty.catalog_digest("x")
    assert tree.catalog_digest("x") != tree.upsert(b"x", b"").catalog_digest("x")
    assert tree.catalog_digest("x") != tree.delete(b"x").upsert(b"x\x00", b"").catalog_digest("x")
    assert tree.delete(b"x").delete(b"").delete(b"\x00").catalog_digest("x") == empty.catalog_digest("x")


def test_strict_key_order_digest_width_and_absent_delete() -> None:
    for rows in ([(b"z", b"first"), (b"a", b"second")], [(b"k", b"first"), (b"k", b"second")]):
        with pytest.raises(ValueError, match="strictly increasing"):
            MaterializationAccumulator.from_sorted_rows(rows)
    with pytest.raises(ValueError, match="digest length"):
        MaterializationAccumulator.from_sorted_digests([(b"key", b"invalid")])
    with pytest.raises(ValueError, match="digest length"):
        MaterializationAccumulator.empty().upsert_digest(b"key", b"invalid")
    with pytest.raises(KeyError):
        MaterializationAccumulator.empty().delete(b"key")


def _root(tree: MaterializationAccumulator) -> MaterializationWitnessRoot:
    return MaterializationWitnessRoot("memory", tree.row_count, tree.catalog_digest("memory"), tree.root_digest)


def _witnesses(tree: MaterializationAccumulator) -> dict[bytes, MaterializationWitnessNode]:
    return {node.digest(): node for node in tree.witness_nodes()}


def test_witness_retains_existing_node_and_catalog_framing() -> None:
    tree = MaterializationAccumulator.from_sorted_rows([(b"k", b"value")])
    assert tree.catalog_digest("memory") == "e109696a6f7963dad8aa9d45138dc8b0a59fd923fe759aab228d4b28720b09ff"
    (node,) = tree.witness_nodes()
    assert node.digest().hex() == "97de013e6d4f19e441938b3d55c941c20b18a6ed46ccf20bf878a21d3b9c55a5"
    assert node.digest() == tree.root_digest


def test_exact_lookup_and_scope_minimum_authenticate_absence() -> None:
    rows = [
        (("agent", "reader", "a"), b"first"),
        (("agent", "reader", "z"), b"last"),
        (("agent", "reader\x00", "a"), b"escaped scope"),
        (("agent", "runner", "a"), b"another scope"),
    ]
    encoded = sorted((_key_bytes(key), value) for key, value in rows)
    tree = MaterializationAccumulator.from_sorted_rows(encoded)
    root = _root(tree)
    witnesses = _witnesses(tree)
    budget = MaterializationProofBudget()

    def read(digest: bytes, _: int) -> MaterializationWitnessNode | None:
        return witnesses.get(digest)

    assert root.lookup(_key_bytes(("agent", "reader", "z")), read_node=read, budget=budget) == row_value_digest(b"last")
    assert root.lookup(_key_bytes(("agent", "reader", "missing")), read_node=read, budget=budget) is None
    for scope, expected_id in [
        (("agent", "reader"), ("agent", "reader", "a")),
        (("agent", "reader\x00"), ("agent", "reader\x00", "a")),
        (("agent", "runner"), ("agent", "runner", "a")),
        (("agent", "reader0"), ("agent", "runner", "a")),
    ]:
        prefix = _key_bytes(scope)
        winner = root.lower_bound(prefix, read_node=read, budget=budget)
        assert winner is not None and winner.key == _key_bytes(expected_id)
        assert winner.key.startswith(prefix) == (scope == expected_id[:2])
    assert root.lower_bound(b"z", read_node=read, budget=budget) is None
    assert _root(MaterializationAccumulator.empty()).lookup(b"k", read_node=read, budget=budget) is None


def test_missing_node_cannot_return_a_tentative_lower_bound() -> None:
    digest = row_value_digest(b"value")
    left = _node(b"a", digest, _priority(b"a"))
    tree = MaterializationAccumulator(_node(b"b", digest, _priority(b"b"), left=left))
    root = _root(tree)
    witnesses = _witnesses(tree)
    witnesses.pop(left.digest)

    def read(coordinate: bytes, _: int) -> MaterializationWitnessNode | None:
        return witnesses.get(coordinate)

    assert root.lookup(b"b", read_node=read, budget=MaterializationProofBudget()) == digest
    with pytest.raises(MaterializationProofError, match="node is missing"):
        root.lower_bound(b"a", read_node=read, budget=MaterializationProofBudget())


def test_witness_rejects_root_value_and_narrowed_order_or_count_disagreement() -> None:
    digest = row_value_digest(b"value")
    malformed_left = _node(b"z", digest, _priority(b"z"))
    malformed = MaterializationAccumulator(_node(b"b", digest, _priority(b"b"), left=malformed_left))
    root = _root(malformed)
    rows = _witnesses(malformed)

    def read(coordinate: bytes, _: int) -> MaterializationWitnessNode | None:
        return rows.get(coordinate)

    with pytest.raises(MaterializationProofError, match="root disagrees"):
        replace(root, catalog="other").lookup(b"b", read_node=read, budget=MaterializationProofBudget())
    with pytest.raises(MaterializationProofError, match="node disagrees"):
        replace(root, row_count=root.row_count + 1).lookup(b"b", read_node=read, budget=MaterializationProofBudget())
    with pytest.raises(MaterializationProofError, match="node disagrees"):
        root.lower_bound(b"a", read_node=read, budget=MaterializationProofBudget())
    original = rows[root.root_digest]
    rows[root.root_digest] = replace(original, value_digest=row_value_digest(b"substituted"))
    with pytest.raises(MaterializationProofError, match="node disagrees"):
        root.lookup(b"b", read_node=read, budget=MaterializationProofBudget())

    # A single-child node must assign all remaining rows to that child.
    mismatched = replace(original, key=b"zz", row_count=3)
    count_root = MaterializationWitnessRoot(
        "memory",
        3,
        MaterializationAccumulator(
            _node(b"zz", digest, _priority(b"zz"), left=malformed_left._replace(subtree_size=2)),
        ).catalog_digest("memory"),
        mismatched.digest(),
    )
    rows[mismatched.digest()] = mismatched
    with pytest.raises(MaterializationProofError, match="node disagrees"):
        count_root.lookup(b"z", read_node=read, budget=MaterializationProofBudget())


def test_witness_byte_node_and_key_limits_apply_before_a_second_fetch() -> None:
    tree = MaterializationAccumulator.from_sorted_rows([(b"k", b"value")])
    (node,) = tree.witness_nodes()
    loaded: list[int] = []

    def read(coordinate: bytes, remaining_bytes: int) -> MaterializationWitnessNode | None:
        loaded.append(remaining_bytes)
        return node if coordinate == node.digest() else None

    budget = MaterializationProofBudget(max_nodes=1, max_bytes=node.field_bytes + 8)
    budget.charge_bytes(8)
    root = _root(tree)
    assert root.lookup(b"k", read_node=read, budget=budget) == node.value_digest
    assert loaded == [node.field_bytes]
    assert budget.remaining_nodes == budget.remaining_bytes == 0
    with pytest.raises(MaterializationProofError, match="node budget"):
        root.lookup(b"k", read_node=read, budget=budget)
    with pytest.raises(MaterializationProofError, match="byte budget"):
        root.lookup(b"k", read_node=read, budget=MaterializationProofBudget(max_bytes=node.field_bytes - 2))
    assert loaded == [node.field_bytes]
    with pytest.raises(MaterializationProofError, match="byte budget"):
        root.lookup(b"k", read_node=read, budget=MaterializationProofBudget(max_bytes=node.field_bytes - 1))
    assert loaded == [node.field_bytes, node.field_bytes - 1]
    replace(node, key=b"k" * MAX_WITNESS_KEY_BYTES).digest()
    with pytest.raises(MaterializationProofError, match="node framing"):
        replace(node, key=b"k" * (MAX_WITNESS_KEY_BYTES + 1)).digest()


def test_proof_path_depth_limit_accepts_exactly_the_allowed_nodes() -> None:
    digest = row_value_digest(b"value")
    chain = None
    for index in reversed(range(1, MAX_WITNESS_PATH_NODES + 1)):
        key = index.to_bytes(2, "big")
        chain = _node(key, digest, _priority(key), right=chain)
    allowed = MaterializationAccumulator(chain)
    oversized = MaterializationAccumulator(_node(b"\x00\x00", digest, _priority(b"\x00\x00"), right=chain))
    witnesses = _witnesses(oversized)

    def read(coordinate: bytes, _: int) -> MaterializationWitnessNode | None:
        return witnesses.get(coordinate)

    assert _root(allowed).lookup(b"\xff", read_node=read, budget=MaterializationProofBudget()) is None
    with pytest.raises(MaterializationProofError, match="path depth"):
        _root(oversized).lower_bound(b"\xff", read_node=read, budget=MaterializationProofBudget())


def test_witness_deltas_match_bulk_rebuilds_through_rotations_and_merges() -> None:
    rng = random.Random(42)
    initial_keys = (index.to_bytes(2, "big") for index in range(0, 150, 2))
    rows = {key: row_value_digest(key) for key in initial_keys}
    tree = MaterializationAccumulator.from_sorted_digests(sorted(rows.items()))
    for batch in range(25):
        capture = MaterializationWitnessCapture(tree)
        prior = {node.key: node for node in tree.witness_nodes()}
        for index in rng.sample(range(150), 15):
            key = index.to_bytes(2, "big")
            if key in rows and index % 3 == 0:
                capture.delete(key)
                del rows[key]
            else:
                rows[key] = row_value_digest(f"{batch}:{index}".encode())
                capture.upsert_digest(key, rows[key])
        rebuilt = MaterializationAccumulator.from_sorted_digests(sorted(rows.items()))
        current = {node.key: node for node in rebuilt.witness_nodes()}
        diff = capture.delta()
        assert {node.key: node for node in diff.upserts} == {
            key: node for key, node in current.items() if node != prior.get(key)
        }
        assert set(diff.deleted_keys) == prior.keys() - current.keys()
        assert capture.tree.catalog_digest("memory") == rebuilt.catalog_digest("memory")
        assert capture.tree.root_digest == rebuilt.root_digest
        tree = capture.tree


def test_witness_delta_discards_intermediate_nodes_and_net_zero_changes() -> None:
    root_key = min((index.to_bytes(2, "big") for index in range(1000)), key=_priority)
    low = b""
    high = b"\xff\xff"
    digest = row_value_digest(b"value")
    tree = MaterializationAccumulator.from_sorted_digests([(low, digest), (high, digest)])
    capture = MaterializationWitnessCapture(tree)
    capture.upsert_digest(root_key, digest)
    rotated_root = _witnesses(capture.tree)[capture.tree.root_digest]
    assert rotated_root.key == root_key
    assert rotated_root.left_digest != rotated_root.right_digest
    capture.delete(root_key)
    capture.delete(low)
    capture.upsert_digest(low, digest)
    assert capture.tree.root_digest == tree.root_digest
    assert capture.delta().deleted_keys == capture.delta().upserts == ()
