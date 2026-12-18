"""Cross-platform advisory file locking for persistent memory-plane stores."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from importlib import import_module
from pathlib import Path
from time import monotonic
from typing import BinaryIO, Protocol, cast

from memorii.stores.sqlite.private_storage import open_private_lock

_WINDOWS = os.name == "nt"
_ACQUISITION_DEADLINE: ContextVar[float | None] = ContextVar("storage_acquisition_deadline", default=None)


@contextmanager
def bounded_acquisitions(deadline: float) -> Iterator[None]:
    """Deny lock contention within a time-limited operation, including nested owners."""
    prior = _ACQUISITION_DEADLINE.get()
    token = _ACQUISITION_DEADLINE.set(deadline if prior is None else min(deadline, prior))
    try:
        yield
    finally:
        _ACQUISITION_DEADLINE.reset(token)


def acquisition_deadline() -> float | None:
    return _ACQUISITION_DEADLINE.get()


class _WindowsLockApi(Protocol):
    LK_LOCK: int
    LK_RLCK: int
    LK_NBLCK: int
    LK_NBRLCK: int
    LK_UNLCK: int

    def locking(self, file_descriptor: int, mode: int, byte_count: int) -> None: ...


@contextmanager
def locked_file(path: Path, *, exclusive: bool, private: bool = False, blocking: bool = True) -> Iterator[None]:
    """Hold a process-level advisory lock for the duration of the context."""
    deadline = acquisition_deadline()
    if deadline is not None:
        if monotonic() >= deadline:
            raise TimeoutError("storage acquisition deadline expired")
        blocking = False
    with (open_private_lock(path) if private else path.open("a+b")) as handle:
        _acquire(handle, exclusive=exclusive, blocking=blocking)
        try:
            yield
        finally:
            _release(handle)


def _acquire(handle: BinaryIO, *, exclusive: bool, blocking: bool) -> None:
    if _WINDOWS:
        windows_lock = _windows_lock_api()
        _ensure_lock_byte(handle)
        if blocking:
            mode = windows_lock.LK_LOCK if exclusive else windows_lock.LK_RLCK
        else:
            mode = windows_lock.LK_NBLCK if exclusive else windows_lock.LK_NBRLCK
        windows_lock.locking(handle.fileno(), mode, 1)
        return

    import fcntl

    mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    if not blocking:
        mode |= fcntl.LOCK_NB
    fcntl.flock(handle.fileno(), mode)


def _release(handle: BinaryIO) -> None:
    if _WINDOWS:
        windows_lock = _windows_lock_api()
        handle.seek(0)
        windows_lock.locking(handle.fileno(), windows_lock.LK_UNLCK, 1)
        return

    import fcntl

    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _ensure_lock_byte(handle: BinaryIO) -> None:
    handle.seek(0, os.SEEK_END)
    if handle.tell() == 0:
        handle.write(b"\0")
        handle.flush()
        os.fsync(handle.fileno())
    handle.seek(0)


def _windows_lock_api() -> _WindowsLockApi:
    return cast(_WindowsLockApi, import_module("msvcrt"))
