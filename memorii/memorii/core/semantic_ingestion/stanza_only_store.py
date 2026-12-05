"""Claim-fenced persistence for one Stanza-only candidate and dispatch journal."""
from __future__ import annotations

from collections.abc import Callable

from memorii.core.memory_evolution.admission import (
    RetainedSourceOperationAccepted,
    SourceAdmissionAccepted,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    PreplanningLease,
    SemanticIngestionAtomicStore,
    _control_id,
)
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding
from memorii.core.memory_evolution.writer_admission import SemanticWriterAdmissionError
from memorii.core.memory_plane.store import (
    MemoryPlaneRevisionConflictError,
    RecordAbsentPrecondition,
    RecordDigestPrecondition,
    record_digest,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV2,
    parse_luna_dispatch_progress,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1, verify_stanza_only_candidate
from memorii.core.semantic_ingestion.stanza_only_publication import (
    StanzaOnlyPublicationV2,
    decode_stanza_only_publication_record,
    stanza_only_publication_record,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1


class StanzaOnlyJournal:
    """Store the existing dispatch protocol under a real source operation lease.

    The host owns admission, authorization, lease renewal, and selected Stanza
    verification. This object never grants a caller access or publishes truth.
    """

    def __init__(self, *, atomic_store: SemanticIngestionAtomicStore,
                 admission: SourceAdmissionAccepted | RetainedSourceOperationAccepted,
                 request: StanzaOnlyRequestV1, writer_binding: SemanticWriterCommitBinding,
                 active_lease: Callable[[], PreplanningLease | None], is_authorized: Callable[[], bool],
                 verify_stanza: Callable[[StanzaOnlyCandidateV1, str], bool]) -> None:
        admission = type(admission).model_validate(admission.model_dump(mode="python"))
        request = StanzaOnlyRequestV1.model_validate(request.model_dump(mode="python"))
        if (request.source_id, request.source_digest) != (admission.source_id, admission.source_digest):
            raise ValueError("Stanza-only request is not bound to admitted source")
        self._store, self._admission, self._request, self._writer = atomic_store, admission, request, writer_binding
        self._active_lease, self._authorized, self._verify_stanza = active_lease, is_authorized, verify_stanza
        self._record_id = f"semantic_ingestion:stanza-only:{admission.operation_fence_binding.binding_digest}"

    def _current(self):
        if not self._authorized():
            return None
        store, fence = self._store, self._admission.operation_fence_binding
        lease = self._active_lease()
        if lease is None:
            return None
        control = store.get_operation(fence)
        source = store._memory_plane.get_record(fence.source_id)
        control_record = store._memory_plane.get_record(_control_id(fence))
        if (source is None or control_record is None or control.operation_fence != fence
                or control.writer_binding != self._writer or control.lease != lease
                or lease.expires_at <= store._now() or source_admission_source_digest(source) != fence.source_digest):
            return None
        return control, control_record, source

    def read(self) -> tuple[bool, object]:
        state = self._current()
        if state is None:
            return False, None
        record = self._store._memory_plane.get_record(self._record_id)
        if record is None:
            return True, None
        try:
            publication = decode_stanza_only_publication_record(record)
        except (TypeError, ValueError):
            return False, None
        if publication.operation_fence != self._admission.operation_fence_binding or publication.request != self._request:
            return False, None
        return True, publication.progress.model_dump(mode="json")

    def advance(self, *, expected: object, updated: object) -> bool:
        state = self._current()
        if state is None:
            return False
        control, control_record, source = state
        previous = self._store._memory_plane.get_record(self._record_id)
        try:
            old = None if previous is None else decode_stanza_only_publication_record(previous)
            if (old is not None and (old.operation_fence != self._admission.operation_fence_binding
                    or old.request != self._request or old.candidate is not None
                    or (isinstance(old, StanzaOnlyPublicationV2) and old.terminal is not None))):
                return False
            before = None if old is None else old.progress.model_dump(mode="json")
            if before != expected:
                return False
            progress = parse_luna_dispatch_progress(updated)
            if not isinstance(progress, LunaRecoveryDispatchProgressV2):
                return False
            publication = StanzaOnlyPublicationV2.create(operation_fence=self._admission.operation_fence_binding,
                operation_lease=self._store.lease_binding(control), request=self._request, progress=progress,
                candidate=None, terminal=None)
            record = stanza_only_publication_record(publication=publication, source=source)
            return self._write(record, previous=previous, control_record=control_record, source=source, lease=control.lease)
        except (TypeError, ValueError):
            return False

    def publish(self, candidate: StanzaOnlyCandidateV1) -> bool:
        state = self._current()
        if state is None:
            return False
        control, control_record, source = state
        previous = self._store._memory_plane.get_record(self._record_id)
        if previous is None:
            return False
        try:
            old = decode_stanza_only_publication_record(previous)
            if old.request != self._request or old.operation_fence != self._admission.operation_fence_binding:
                return False
            if old.candidate is not None:
                return old.candidate == candidate and self._authorized()
            if not verify_stanza_only_candidate(candidate=candidate, source_text=source.text):
                return False
            if candidate.origin == "stanza" and not self._verify_stanza(candidate, source.text):
                return False
            if not self._authorized():
                return False
            publication = StanzaOnlyPublicationV2.create(operation_fence=old.operation_fence,
                operation_lease=self._store.lease_binding(control), request=old.request,
                progress=old.progress, candidate=candidate, terminal="candidate")
            record = stanza_only_publication_record(publication=publication, source=source)
            return self._write(record, previous=previous, control_record=control_record, source=source, lease=control.lease)
        except (TypeError, ValueError):
            return False

    def initialize(self) -> bool:
        """Durably identify selected work before the first provider permit."""
        state = self._current()
        if state is None:
            return False
        control, control_record, source = state
        previous = self._store._memory_plane.get_record(self._record_id)
        if previous is not None:
            return self.read()[0]
        progress = LunaRecoveryDispatchProgressV2(profile_digest=self._request.selection_digest,
                                                  request_digest=self._request.request_digest)
        publication = StanzaOnlyPublicationV2.create(operation_fence=self._admission.operation_fence_binding,
            operation_lease=self._store.lease_binding(control), request=self._request, progress=progress,
            candidate=None, terminal=None)
        record = stanza_only_publication_record(publication=publication, source=source)
        return self._write(record, previous=None, control_record=control_record, source=source, lease=control.lease)

    def finish_source_only(self) -> bool:
        """Mark an exhausted/abstained source or an unknown in-flight dispatch."""
        state = self._current()
        if state is None:
            return False
        control, control_record, source = state
        previous = self._store._memory_plane.get_record(self._record_id)
        if previous is None:
            return False
        try:
            old = decode_stanza_only_publication_record(previous)
            if old.request != self._request or old.operation_fence != self._admission.operation_fence_binding:
                return False
            if isinstance(old, StanzaOnlyPublicationV2) and old.terminal is not None:
                return old.terminal in {"source_only", "indeterminate"}
            if old.candidate is not None:
                return False
            terminal = "indeterminate" if old.progress.dispatches[-1:] == ("reserved",) else "source_only"
            publication = StanzaOnlyPublicationV2.create(operation_fence=old.operation_fence,
                operation_lease=self._store.lease_binding(control), request=old.request,
                progress=old.progress, candidate=None, terminal=terminal)
            record = stanza_only_publication_record(publication=publication, source=source)
            return self._write(record, previous=previous, control_record=control_record, source=source, lease=control.lease)
        except (TypeError, ValueError):
            return False

    def _write(self, record, *, previous, control_record, source, lease):
        if lease is None or not self._authorized():
            return False
        store = self._store
        precondition = (RecordAbsentPrecondition(memory_id=record.memory_id) if previous is None else
                        RecordDigestPrecondition(memory_id=record.memory_id, expected_digest=record_digest(previous)))
        try:
            store._memory_plane.conditionally_write_records((record,), preconditions=(precondition,
                RecordDigestPrecondition(memory_id=control_record.memory_id, expected_digest=record_digest(control_record)),
                RecordDigestPrecondition(memory_id=source.memory_id, expected_digest=record_digest(source))),
                authorization=store._writers._authorize_atomic(self._writer, capability=store._write_capability,
                    lease_expires_at=lease.expires_at, server_now=store._now))
            return True
        except (MemoryPlaneRevisionConflictError, SemanticWriterAdmissionError):
            return False
