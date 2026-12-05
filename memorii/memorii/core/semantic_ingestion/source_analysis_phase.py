"""Share identical local analyzer results only within one host-owned phase."""

from __future__ import annotations

from asyncio import current_task
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import get_ident
from typing import Literal

from pydantic import BaseModel

from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis


@dataclass
class _AnalysisPhase:
    thread_id: int
    task: object | None
    active: bool = True
    entries: dict[tuple[object, str, type, str], tuple[BaseModel, LinguisticAnalysis, LinguisticAnalysis]] = field(default_factory=dict)


_phase: ContextVar[_AnalysisPhase | None] = ContextVar("memorii_source_analysis_phase", default=None)


def _current_task() -> object | None:
    try:
        return current_task()
    except RuntimeError:
        return None


@contextmanager
def source_analysis_phase() -> Iterator[None]:
    """Start a fresh scope; nested scopes never inherit another phase's results."""
    scope = _AnalysisPhase(thread_id=get_ident(), task=_current_task())
    token = _phase.set(scope)
    try:
        yield
    finally:
        scope.active = False
        scope.entries.clear()
        _phase.reset(token)


def phase_raw_analysis(*, lane_owner: object, lane: Literal["stanza", "spacy"], request: BaseModel,
    capture: Callable[[], tuple[LinguisticAnalysis | None, LinguisticAnalysis | None]],
) -> tuple[LinguisticAnalysis | None, LinguisticAnalysis | None]:
    """Reuse only a complete raw-capable capture for an identical validated request."""
    scope = _phase.get()
    if scope is None or not scope.active or scope.thread_id != get_ident() or scope.task is not _current_task():
        return capture()
    checked = type(request).model_validate(request.model_dump(mode="python"))
    if checked != request:
        raise ValueError("source analysis phase request differs from its validated form")
    digest = getattr(checked, "request_digest", None)
    if not isinstance(digest, str):
        raise ValueError("source analysis phase requires a content-addressed request")
    key = (lane_owner, lane, type(checked), digest)
    entry = scope.entries.get(key)
    if entry is not None:
        if entry[0] != checked:
            raise ValueError("source analysis phase request digest is substituted")
        return entry[1], entry[2]
    literal, raw = capture()
    if literal is not None and raw is not None and raw.status == "complete":
        scope.entries[key] = checked, literal, raw
    return literal, raw
