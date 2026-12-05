"""Operation-local verification must not outlive or authorize an operation."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.current_authority_evaluation import (
    current_authority_evaluation,
    operation_local_authority_check,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    _selected_authority_is_current,
)


def test_selected_checks_are_deduplicated_but_rechecked_for_each_operation(tmp_path):
    asset = tmp_path / "asset"
    selection = tmp_path / "selection"
    asset.write_bytes(b"model")
    selection.write_bytes(b"selected")
    expected = tuple(sha256(path.read_bytes()).digest() for path in (asset, selection))
    calls = 0
    delegated = True
    delegation_checks = 0

    def verify_host():
        nonlocal calls
        calls += 1
        return tuple(sha256(path.read_bytes()).digest() for path in (asset, selection)) == expected

    def host():
        return operation_local_authority_check(verify_host)

    def base():
        nonlocal delegation_checks
        delegation_checks += 1
        return host() and delegated

    # Base, nominal, twice for mention, date and clause are six full host
    # checks without operation-local reuse.
    checks = (host, lambda: host() and host(), host, host)
    for _boundary in ("dispatch", "commit", "release"):
        assert _selected_authority_is_current(base_current=base, checks=checks)
    assert calls == 6  # Two per operation: opening and closing.
    assert delegation_checks == 6


@pytest.mark.parametrize("changed", ("asset", "selection"))
def test_asset_and_selection_changes_during_evaluation_deny_release(tmp_path, changed):
    asset = tmp_path / "asset"
    selection = tmp_path / "selection"
    asset.write_bytes(b"model")
    selection.write_bytes(b"selected")
    expected = tuple(sha256(path.read_bytes()).digest() for path in (asset, selection))

    def verify_host():
        return tuple(sha256(path.read_bytes()).digest() for path in (asset, selection)) == expected

    def host():
        return operation_local_authority_check(verify_host)

    def mutate():
        (asset if changed == "asset" else selection).write_bytes(b"changed")
        return host()

    assert not _selected_authority_is_current(base_current=host, checks=(mutate,))


def test_delegation_is_rechecked_after_selected_checks():
    allowed = True
    calls = 0

    def verify_host():
        nonlocal calls
        calls += 1
        return True

    def base():
        return operation_local_authority_check(verify_host) and allowed

    def revoke():
        nonlocal allowed
        allowed = False
        return True

    assert not _selected_authority_is_current(base_current=base, checks=(revoke,))
    assert calls == 2


def test_independent_selected_capability_revocation_denies_release():
    selected = True
    host_calls = 0

    def verify_host():
        nonlocal host_calls
        host_calls += 1
        return True

    def base():
        return operation_local_authority_check(verify_host)

    def selected_current():
        return selected

    def revoke_selected():
        nonlocal selected
        selected = False
        return True

    assert not _selected_authority_is_current(
        base_current=base, checks=(selected_current, revoke_selected),
    )
    assert host_calls == 1


def test_nested_and_expired_contexts_do_not_reuse_checks():
    calls = 0

    def check():
        nonlocal calls
        calls += 1
        return True

    with current_authority_evaluation():
        assert operation_local_authority_check(check)
        inherited = copy_context()
        with current_authority_evaluation():
            assert operation_local_authority_check(check)
            assert operation_local_authority_check(check)
        assert operation_local_authority_check(check)
    assert inherited.run(operation_local_authority_check, check)
    assert inherited.run(operation_local_authority_check, check)
    assert calls == 4


def test_other_async_task_cannot_inherit_scope():
    calls = 0

    def check():
        nonlocal calls
        calls += 1
        return True

    async def child():
        assert operation_local_authority_check(check)
        assert operation_local_authority_check(check)

    async def run():
        with current_authority_evaluation():
            assert operation_local_authority_check(check)
            await asyncio.create_task(child())
            assert operation_local_authority_check(check)

    asyncio.run(run())
    assert calls == 3


def test_other_thread_cannot_inherit_scope():
    calls = 0

    def check():
        nonlocal calls
        calls += 1
        return True

    def worker():
        assert operation_local_authority_check(check)
        assert operation_local_authority_check(check)

    with current_authority_evaluation():
        assert operation_local_authority_check(check)
        inherited = copy_context()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(inherited.run, worker).result()
        assert operation_local_authority_check(check)
    assert calls == 3


def test_failed_checks_are_not_cached_and_distinct_checks_do_not_alias():
    results = iter((False, True, False))
    other_calls = 0

    def check():
        return next(results)

    def other():
        nonlocal other_calls
        other_calls += 1
        return True

    with current_authority_evaluation() as scope:
        assert not operation_local_authority_check(check)
        assert operation_local_authority_check(check)
        assert operation_local_authority_check(other)
        assert not scope.recheck()
    assert other_calls in (1, 2)
