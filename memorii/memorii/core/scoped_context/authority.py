"""Process-local, lock-linearized host grants for scoped reads."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Protocol
from uuid import uuid4

from memorii.core.semantic_ingestion.catalog_authority import StructuredFactReadAuthority
from memorii.domain.enums import MemoryDomain


@dataclass(frozen=True)
class ScopedNamespaceGrantRow:
    domain: MemoryDomain
    task_id: str | None = None
    session_id: str | None = None
    user_id: str | None = None
    agent_id: str | None = None
    execution_node_id: str | None = None
    solver_run_id: str | None = None
    allowed_record_ids: frozenset[str] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.domain, MemoryDomain):
            raise ValueError("grant domain must be a memory domain")
        for value in (self.task_id, self.session_id, self.user_id, self.agent_id, self.execution_node_id, self.solver_run_id):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError("grant namespace values must be nonblank strings")
        if self.allowed_record_ids is not None and (
            type(self.allowed_record_ids) is not frozenset
            or not self.allowed_record_ids
            or any(not isinstance(value, str) or not value.strip() for value in self.allowed_record_ids)
        ):
            raise ValueError("allowed record IDs must be nonempty and nonblank")


@dataclass(frozen=True)
class ResolvedScopedReadGrant:
    handle_id: str
    host_task_id: str
    host_state_id: str
    authority_epoch: int
    expires_at: datetime
    rows: tuple[ScopedNamespaceGrantRow, ...]
    structured_fact_read_authorities: tuple[StructuredFactReadAuthority, ...] = ()


@dataclass(frozen=True)
class ScopedAuthorityBindingReceipt:
    handle_id: str
    authority_epoch: int


class ScopedHostReadAuthority(Protocol):
    def resolve(self, handle: object, *, task_id: str, state_id: str) -> ResolvedScopedReadGrant | None: ...
    def authorize_release(self, grant: ResolvedScopedReadGrant) -> ScopedAuthorityBindingReceipt | None: ...


class ScopedReadReleaseError(RuntimeError):
    """The process-local scoped handle is absent, expired, or revoked."""


class InProcessScopedReadAuthority:
    def __init__(self, *, now_provider: Callable[[], datetime]) -> None:
        self._now_provider = now_provider
        self._lock = RLock()
        self._entries: dict[int, tuple[object, ResolvedScopedReadGrant]] = {}
        self._epoch = 0

    def provision(
        self,
        *,
        host_task_id: str,
        host_state_id: str,
        rows: tuple[ScopedNamespaceGrantRow, ...],
        expires_at: datetime,
        structured_fact_read_authorities: tuple[StructuredFactReadAuthority, ...] = (),
    ) -> object:
        if (
            not isinstance(host_task_id, str) or not host_task_id.strip()
            or not isinstance(host_state_id, str) or not host_state_id.strip()
            or type(rows) is not tuple or not rows
            or type(structured_fact_read_authorities) is not tuple
            or expires_at.tzinfo is None or expires_at.utcoffset() != UTC.utcoffset(expires_at)
        ):
            raise ValueError("invalid scoped read grant")
        if len(rows) != len(set(rows)):
            raise ValueError("duplicate scoped namespace grant row")
        if len(structured_fact_read_authorities) != len(set(structured_fact_read_authorities)):
            raise ValueError("duplicate structured fact read authority")
        for row in rows:
            if all(getattr(row, field) is None for field in ("task_id", "session_id", "user_id", "agent_id", "execution_node_id", "solver_run_id")) and not row.allowed_record_ids:
                raise ValueError("all-null grant rows require finite record IDs")
            if row.allowed_record_ids is not None and (
                type(row.allowed_record_ids) is not frozenset
                or not row.allowed_record_ids
                or any(not isinstance(value, str) or not value.strip() for value in row.allowed_record_ids)
            ):
                raise ValueError("allowed record IDs must be nonblank")
        handle = object()
        with self._lock:
            self._epoch += 1
            self._entries[id(handle)] = (
                handle,
                ResolvedScopedReadGrant(
                    str(uuid4()), host_task_id, host_state_id, self._epoch, expires_at, rows,
                    structured_fact_read_authorities,
                ),
            )
        return handle

    def revoke(self, handle: object) -> None:
        with self._lock:
            entry = self._entries.get(id(handle))
            if entry is not None and entry[0] is handle:
                del self._entries[id(handle)]

    def resolve(self, handle: object, *, task_id: str, state_id: str) -> ResolvedScopedReadGrant | None:
        with self._lock:
            entry = self._entries.get(id(handle))
            grant = entry[1] if entry is not None and entry[0] is handle else None
            return grant if self._valid(grant, task_id, state_id) else None

    def authorize_release(self, grant: ResolvedScopedReadGrant) -> ScopedAuthorityBindingReceipt | None:
        with self._lock:
            for _, entry in self._entries.values():
                if entry == grant and self._valid(entry, grant.host_task_id, grant.host_state_id):
                    return ScopedAuthorityBindingReceipt(entry.handle_id, entry.authority_epoch)
        return None

    def reauthorize_expired(
        self, handle: object, *, grant: ResolvedScopedReadGrant,
    ) -> ResolvedScopedReadGrant | None:
        """Refresh only an extant request's expired grant without widening its scope."""
        with self._lock:
            entry = self._entries.get(id(handle))
            now = self._now_provider()
            if now.tzinfo is None or now.utcoffset() != UTC.utcoffset(now):
                raise ValueError("scoped authority clock must return UTC timestamps")
            if (entry is None or entry[0] is not handle or entry[1] != grant
                    or now < grant.expires_at):
                return None
            self._epoch += 1
            fresh = replace(grant, authority_epoch=self._epoch, expires_at=now + timedelta(minutes=1))
            self._entries[id(handle)] = (handle, fresh)
            return fresh

    @contextmanager
    def current_release(self, handle: object, *, task_id: str, state_id: str) -> Iterator[ResolvedScopedReadGrant]:
        """Linearize one handoff with revocation of the exact scoped handle."""
        with self._lock:
            grant = self.resolve(handle, task_id=task_id, state_id=state_id)
            if grant is None:
                raise ScopedReadReleaseError("denied: scoped read authority is not current")
            yield grant

    def _valid(self, grant: ResolvedScopedReadGrant | None, task_id: str, state_id: str) -> bool:
        now = self._now_provider()
        if now.tzinfo is None or now.utcoffset() != UTC.utcoffset(now):
            raise ValueError("scoped authority clock must return UTC timestamps")
        return grant is not None and grant.host_task_id == task_id and grant.host_state_id == state_id and now < grant.expires_at
