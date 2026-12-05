"""Operation-scoped, lock-free validation for experimental partial sources."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256

from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    encode_model_partial_prepared_source_v4,
)


@dataclass(frozen=True)
class _OperationProof:
    source_wire_digest: str
    fence: OperationFenceBinding


class OperationScopedPartialSourceAuthority:
    """Revalidate outside a store lock and expose only an operation-local proof.

    This is deliberately opt-in. Callers must establish a scope before any
    atomic read or write and separately verify their admission and CAS evidence.
    """

    def __init__(self, *, revalidate: Callable[[ModelPartialPreparedSourceV4], bool],
                 selection_is_current: Callable[[], bool]) -> None:
        self._revalidate = revalidate
        self._selection_is_current = selection_is_current
        self._proof: ContextVar[tuple[_OperationProof, ...]] = ContextVar(
            f"partial_source_proof_{id(self)}", default=(),
        )
        self._active: ContextVar[bool] = ContextVar(f"partial_source_preflight_active_{id(self)}", default=False)
        self._snapshot: ContextVar[dict[str, CanonicalMemoryRecord] | None] = ContextVar(
            f"partial_source_preflight_snapshot_{id(self)}", default=None,
        )

    @property
    def active(self) -> bool:
        return self._active.get()

    @property
    def snapshot_records(self) -> dict[str, CanonicalMemoryRecord] | None:
        return self._snapshot.get()

    @contextmanager
    def preflight(self, *, source: object, operation_fence: OperationFenceBinding) -> Iterator[None]:
        with self.preflight_many(((source, operation_fence),)):
            yield

    @contextmanager
    def preflight_many(
        self, entries: tuple[tuple[object, OperationFenceBinding], ...],
        *, snapshot_records: dict[str, CanonicalMemoryRecord] | None = None,
    ) -> Iterator[None]:
        if self._active.get():
            if not all(self.authorizes(source, operation_fence=fence) for source, fence in entries):
                raise ValueError("nested partial source preflight lacks an exact operation proof")
            yield
            return
        proofs = []
        for source, operation_fence in entries:
            if (type(source) is not ModelPartialPreparedSourceV4
                    or type(operation_fence) is not OperationFenceBinding
                    or (source.source_id, source.source_digest) != (operation_fence.source_id, operation_fence.source_digest)
                    or not self._selection_is_current()):
                raise ValueError("partial source preflight authority is unavailable")
            wire_digest = sha256(encode_model_partial_prepared_source_v4(source)).hexdigest()
            if not self._revalidate(source) or not self._selection_is_current():
                raise ValueError("partial source preflight model validation failed")
            proofs.append(_OperationProof(source_wire_digest=wire_digest, fence=operation_fence))
        token = self._proof.set(tuple(proofs))
        active_token = self._active.set(True)
        snapshot_token = self._snapshot.set(snapshot_records)
        try:
            yield
        finally:
            self._snapshot.reset(snapshot_token)
            self._active.reset(active_token)
            self._proof.reset(token)

    def authorizes(self, source: object, *, operation_fence: OperationFenceBinding) -> bool:
        return any(proof.fence == operation_fence and self._matches(source, proof) for proof in self._proof.get())

    def authorizes_fence_digest(self, source: object, *, fence_digest: str) -> bool:
        return any(proof.fence.binding_digest == fence_digest and self._matches(source, proof) for proof in self._proof.get())

    def __call__(self, source: object) -> bool:
        return any(self._matches(source, proof) for proof in self._proof.get())

    def _matches(self, source: object, proof: _OperationProof) -> bool:
        return bool(
            type(source) is ModelPartialPreparedSourceV4
            and (source.source_id, source.source_digest) == (proof.fence.source_id, proof.fence.source_digest)
            and sha256(encode_model_partial_prepared_source_v4(source)).hexdigest() == proof.source_wire_digest
            and self._selection_is_current()
        )
