"""Run an admitted source under its existing fenced operation lease."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from threading import Event, RLock, Thread
from typing import Protocol
from uuid import uuid4

from memorii.core.memory_evolution.admission import (
    RetainedSourceOperationAccepted,
    SourceAdmissionAccepted,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    PreplanningLease,
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
)
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding
from memorii.core.semantic_ingestion.open_luna_stanza_profile import StanzaOnlyProfileSelectionV1
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDetector
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    StanzaOnlyCandidateV1,
    create_stanza_only_candidate,
    verify_stanza_only_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_publication import (
    StanzaOnlyPublicationV2,
    decode_stanza_only_publication_record,
    stanza_only_publication_record,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import (
    StanzaOnlyRequestV1,
    StanzaOnlyRunResult,
    StanzaOnlyRuntime,
)
from memorii.core.semantic_ingestion.stanza_only_store import StanzaOnlyJournal

logger = logging.getLogger(__name__)


class StanzaOnlyRuntimeBuilder(Protocol):
    def __call__(self, *, is_authorized: Callable[[StanzaOnlyRequestV1], bool]) -> StanzaOnlyRuntime: ...


class StanzaOnlyEnrollment(Protocol):
    @property
    def selection(self) -> StanzaOnlyProfileSelectionV1: ...

    @property
    def detector(self) -> SourceLanguageDetector: ...

    def is_current(self) -> bool: ...

    def build_runtime(self, *, is_authorized: Callable[[StanzaOnlyRequestV1], bool]) -> StanzaOnlyRuntime: ...

    def verify_stanza(self, candidate: StanzaOnlyCandidateV1, source_text: str) -> bool: ...

def execute_admitted_stanza_only(
    *, store: SemanticIngestionAtomicStore, admission: SourceAdmissionAccepted | RetainedSourceOperationAccepted,
    writer: SemanticWriterCommitBinding, source_text: str, language: str, selection_digest: str,
    build_runtime: StanzaOnlyRuntimeBuilder,
    is_current: Callable[[], bool], verify_stanza: Callable[[StanzaOnlyCandidateV1, str], bool],
    lease_duration: timedelta = timedelta(minutes=1),
) -> StanzaOnlyRunResult | None:
    """Dispatch only while the host's admitted source and lease remain current.

    The caller owns source admission and the current ingress/egress check.
    Persisted results are unverified candidates, never active graph facts.
    """
    def source_is_current() -> bool:
        source = store._memory_plane.get_record(admission.source_id)
        return (source is not None and source.text == source_text
                and source_admission_source_digest(source) == admission.source_digest and is_current())

    if not source_is_current():
        return None
    fence = admission.operation_fence_binding
    retained = store._memory_plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}")
    if retained is not None:
        try:
            prior = decode_stanza_only_publication_record(retained)
        except (TypeError, ValueError):
            return None
        if (prior.operation_fence != fence or prior.request.selection_digest != selection_digest
                or prior.request != StanzaOnlyRequestV1.for_source(source_id=admission.source_id,
                    source_digest=admission.source_digest, source_text=source_text, language=prior.request.language,
                    selection_digest=selection_digest)):
            return None
        source = store._memory_plane.get_record(admission.source_id)
        if source is None or stanza_only_publication_record(publication=prior, source=source) != retained:
            return None
        language = prior.request.language
        if isinstance(prior, StanzaOnlyPublicationV2) and prior.terminal in {"source_only", "indeterminate"}:
            if not source_is_current():
                return None
            count = len(prior.progress.dispatches)
            return StanzaOnlyRunResult("source_only", None, count - int(prior.terminal == "indeterminate"), count)
        candidate = prior.candidate
        if candidate is not None:
            if (prior.operation_fence != fence or prior.request.selection_digest != selection_digest
                    or not verify_stanza_only_candidate(candidate=candidate, source_text=source_text)
                    or (candidate.origin == "stanza" and not verify_stanza(candidate, source_text))
                    or not source_is_current()):
                return None
            if candidate.origin == "luna":
                evidence = prior.progress.primary_evidence
                if evidence is None or candidate != create_stanza_only_candidate(
                    source_id=prior.request.source_id, source_digest=prior.request.source_digest,
                    source_text=source_text, source_start=0, source_end=len(source_text),
                    language=prior.request.language, selection_digest=prior.request.selection_digest,
                    origin="luna", proposal=evidence.proposal,
                ):
                    return None
            attempts = len(prior.progress.dispatches)
            return StanzaOnlyRunResult(candidate.origin, candidate, attempts, attempts)
    if isinstance(admission, SourceAdmissionAccepted):
        store._publish_preplanning(admission=admission, writer_binding=writer)
    else:
        control = store.get_operation(fence)
        if control.operation_fence != fence or control.writer_binding != writer:
            return None
    try:
        control = store.acquire_lease(operation_fence=fence, writer_binding=writer,
            execution_token=uuid4().hex, duration=lease_duration)
    except PreplanningStoreError:
        return None
    if control.lease is None:
        return None
    lease: PreplanningLease | None = control.lease
    lock, stopped, lost = RLock(), Event(), Event()

    def current() -> bool:
        return not lost.is_set() and source_is_current()

    def renew() -> None:
        nonlocal lease
        while not stopped.wait(max(0.01, lease_duration.total_seconds() / 3)):
            with lock:
                if lease is None or not current():
                    lost.set()
                    return
                try:
                    renewed = store.renew_lease(operation_fence=fence, writer_binding=writer,
                        lease=lease, duration=lease_duration)
                except (PreplanningStoreError, OSError):
                    logger.exception("stanza_only_lease_renewal_failed")
                    lost.set()
                    return
                lease = renewed.lease
                if lease is None:
                    lost.set()
                    return

    request = StanzaOnlyRequestV1.for_source(source_id=admission.source_id, source_digest=admission.source_digest,
        source_text=source_text, language=language, selection_digest=selection_digest)
    verified_stanza: StanzaOnlyCandidateV1 | None = None
    journal = StanzaOnlyJournal(atomic_store=store, admission=admission, request=request, writer_binding=writer,
        active_lease=lambda: lease, is_authorized=current,
        verify_stanza=lambda candidate, text: candidate == verified_stanza and text == source_text and current())

    class LockedJournal:
        def read(self):
            with lock:
                return journal.read()

        def advance(self, *, expected: object, updated: object) -> bool:
            with lock:
                return journal.advance(expected=expected, updated=updated)

    worker = Thread(target=renew, name="memorii-stanza-only-lease", daemon=True)
    worker.start()
    try:
        with lock:
            if not journal.initialize():
                return None
        runtime = build_runtime(is_authorized=lambda value: value == request and current())
        result = runtime.extract(request=request, source_text=source_text, journal=LockedJournal())
        if result is None or not current():
            return None
        if result.candidate is not None:
            if result.candidate.origin == "stanza":
                if not verify_stanza(result.candidate, source_text) or not current():
                    return None
                verified_stanza = result.candidate
            with lock:
                if not journal.publish(result.candidate):
                    return None
        else:
            with lock:
                if not journal.finish_source_only():
                    return None
        return result if current() else None
    finally:
        stopped.set()
        worker.join()
