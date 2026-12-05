"""Bound repeated host verification to one synchronous authority evaluation."""

from __future__ import annotations

from asyncio import current_task
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import get_ident


def _task() -> object | None:
    try:
        return current_task()
    except RuntimeError:
        return None


@dataclass
class AuthorityEvaluation:
    """Opening checks may be reused, but closing checks always run afresh."""

    thread: int
    task: object | None
    active: bool = True
    verified: set[Callable[[], bool]] = field(default_factory=set)

    def recheck(self) -> bool:
        checks = tuple(self.verified)
        self.verified.clear()
        for check in checks:
            if not check():
                return False
            self.verified.add(check)
        return True


_evaluation: ContextVar[AuthorityEvaluation | None] = ContextVar(
    "memorii_current_authority_evaluation", default=None,
)


@contextmanager
def current_authority_evaluation() -> Iterator[AuthorityEvaluation]:
    """Open a fresh, task-local evaluation, including when nested."""
    scope = AuthorityEvaluation(thread=get_ident(), task=_task())
    token = _evaluation.set(scope)
    try:
        yield scope
    finally:
        scope.active = False
        scope.verified.clear()
        _evaluation.reset(token)


def operation_local_authority_check(check: Callable[[], bool]) -> bool:
    """Reuse a successful full check only until this evaluation's closing check."""
    scope = _evaluation.get()
    if scope is None or not scope.active or scope.thread != get_ident() or scope.task is not _task():
        return check()
    if check in scope.verified:
        return True
    if not check():
        return False
    scope.verified.add(check)
    return True
