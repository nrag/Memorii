from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.scoped_context.authority import (
    InProcessScopedReadAuthority,
    ScopedNamespaceGrantRow,
    ScopedReadReleaseError,
)
from memorii.domain.enums import MemoryDomain


def test_scoped_grant_stays_current_until_the_release_handoff_finishes() -> None:
    now = datetime(2026, 11, 28, tzinfo=UTC)
    authority = InProcessScopedReadAuthority(now_provider=lambda: now)
    handle = authority.provision(
        host_task_id="task", host_state_id="state",
        rows=(ScopedNamespaceGrantRow(domain=MemoryDomain.SEMANTIC, task_id="task"),),
        expires_at=now + timedelta(minutes=1),
    )

    def attempt_revocation_without_waiting() -> bool:
        if not authority._lock.acquire(blocking=False):
            return False
        try:
            authority.revoke(handle)
            return True
        finally:
            authority._lock.release()

    with ThreadPoolExecutor(max_workers=1) as worker:
        with authority.current_release(handle, task_id="task", state_id="state") as grant:
            assert grant == authority.resolve(handle, task_id="task", state_id="state")
            assert worker.submit(attempt_revocation_without_waiting).result(timeout=1) is False
        assert worker.submit(attempt_revocation_without_waiting).result(timeout=1) is True

    with pytest.raises(ScopedReadReleaseError, match="not current"), authority.current_release(
        handle, task_id="task", state_id="state",
    ):
        pytest.fail("revoked scope reached release")
