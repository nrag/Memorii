"""Typed, source-fenced journal and candidate publication for Stanza-only intake."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.admission import source_admission_source_digest
from memorii.core.memory_evolution.atomic_store import (
    OperationLeaseBinding,
    _control_from_record,
    _control_id,
    _operation_lease_binding,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    SemanticWriterCommitBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV2,
    is_luna_recovery_dispatch_transition,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    StanzaOnlyCandidateV1,
    create_stanza_only_candidate,
    verify_stanza_only_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility


class StanzaOnlyPublicationV1(_ContentAddressedContract):
    """Retained provider attempts and an optional unverified source candidate."""

    schema_version: Literal[1]
    operation_fence: OperationFenceBinding
    operation_lease: OperationLeaseBinding
    request: StanzaOnlyRequestV1
    progress: LunaRecoveryDispatchProgressV2
    candidate: StanzaOnlyCandidateV1 | None
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.stanza-only-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _join(self) -> Self:
        request, fence, progress, candidate = self.request, self.operation_fence, self.progress, self.candidate
        if ((request.source_id, request.source_digest) != (fence.source_id, fence.source_digest)
                or self.operation_lease.operation_fence_binding != fence
                or (progress.profile_digest, progress.request_digest) != (request.selection_digest, request.request_digest)):
            raise ValueError("Stanza-only publication does not bind its source and dispatch")
        if candidate is not None:
            if ((candidate.source_id, candidate.source_digest, candidate.source_text_digest, candidate.language,
                 candidate.selection_digest) != (request.source_id, request.source_digest, request.source_text_digest,
                                                  request.language, request.selection_digest)
                    or candidate.semantic_status != "unverified"):
                raise ValueError("Stanza-only candidate differs from its request")
            if candidate.origin == "luna" and progress.primary_evidence is None:
                raise ValueError("Luna candidate requires retained primary response")
            if candidate.origin == "stanza" and not progress.recovery_permitted:
                raise ValueError("Stanza candidate requires three confirmed failed dispatches")
        return self


class StanzaOnlyPublicationV2(_ContentAddressedContract):
    """Journal with an explicit completion for source-only and unknown outcomes."""

    schema_version: Literal[2]
    operation_fence: OperationFenceBinding
    operation_lease: OperationLeaseBinding
    request: StanzaOnlyRequestV1
    progress: LunaRecoveryDispatchProgressV2
    candidate: StanzaOnlyCandidateV1 | None
    terminal: Literal["candidate", "source_only", "indeterminate"] | None
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.stanza-only-publication.v2"
    _digest_field = "publication_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=2, **values)

    @model_validator(mode="after")
    def _join(self) -> Self:
        # Reuse V1's source, selection and candidate joins without changing V1 bytes.
        StanzaOnlyPublicationV1.create(operation_fence=self.operation_fence, operation_lease=self.operation_lease,
            request=self.request, progress=self.progress, candidate=self.candidate)
        last = self.progress.dispatches[-1:]
        if ((self.terminal == "candidate") != (self.candidate is not None)
                or (self.terminal == "indeterminate" and last != ("reserved",))
                or (self.terminal == "source_only" and last not in {
                    ("abstained",), ("rejected",), ("qualification_unavailable",), ("retryable_failure",),
                })
                or (self.terminal == "source_only" and last == ("retryable_failure",)
                    and not self.progress.recovery_permitted)):
            raise ValueError("Stanza-only terminal does not match its dispatch history")
        return self


StanzaOnlyPublication = StanzaOnlyPublicationV1 | StanzaOnlyPublicationV2


def encode_stanza_only_publication(publication: StanzaOnlyPublication) -> bytes:
    checked = type(publication).model_validate(publication.model_dump(mode="python"))
    return encode_typed_value({"schema": f"memorii.semantic-ingestion.stanza-only-publication-codec.v{checked.schema_version}",
                               "payload": canonical_contract_value(checked)})


def decode_stanza_only_publication(raw: bytes) -> StanzaOnlyPublication:
    value = decode_typed_value(raw)
    if not isinstance(value, dict) or set(value) != {"schema", "payload"}:
        raise ValueError("invalid Stanza-only publication envelope")
    model = {"memorii.semantic-ingestion.stanza-only-publication-codec.v1": StanzaOnlyPublicationV1,
             "memorii.semantic-ingestion.stanza-only-publication-codec.v2": StanzaOnlyPublicationV2}.get(value["schema"])
    if model is None:
        raise ValueError("invalid Stanza-only publication version")
    publication = model.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_stanza_only_publication(publication) != raw:
        raise ValueError("noncanonical Stanza-only publication")
    return publication


def stanza_only_publication_record(*, publication: StanzaOnlyPublication,
                                   source: CanonicalMemoryRecord) -> CanonicalMemoryRecord:
    """Create an internal record; the atomic writer still checks the full fence."""
    if source.memory_id != publication.operation_fence.source_id:
        raise ValueError("Stanza-only publication is bound to a different retained source")
    return CanonicalMemoryRecord(
        memory_id=f"semantic_ingestion:stanza-only:{publication.operation_fence.binding_digest}",
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_stanza_only_publication(publication).hex()},
        status=CommitStatus.COMMITTED, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        source_kind="semantic_ingestion_stanza_only_publication", timestamp=source.timestamp,
        user_id=source.user_id, agent_id=source.agent_id, task_id=source.task_id, session_id=source.session_id,
        source_record_ids=[source.memory_id], language=publication.request.language,
    )


def decode_stanza_only_publication_record(record: CanonicalMemoryRecord) -> StanzaOnlyPublication:
    if (record.source_kind != "semantic_ingestion_stanza_only_publication"
            or set(record.content) != {"canonical_hex"} or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid Stanza-only publication record")
    try:
        publication = decode_stanza_only_publication(bytes.fromhex(record.content["canonical_hex"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid Stanza-only publication record bytes") from exc
    if (record.memory_id != f"semantic_ingestion:stanza-only:{publication.operation_fence.binding_digest}"
            or record.domain != MemoryDomain.EXECUTION or record.status != CommitStatus.COMMITTED
            or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.source_record_ids != [publication.operation_fence.source_id] or record.text):
        raise ValueError("Stanza-only publication record does not bind its source")
    return publication


def validates_stanza_only_write(*, records: tuple[CanonicalMemoryRecord, ...],
                                current: tuple[CanonicalMemoryRecord, ...], now: datetime,
                                writer_binding: SemanticWriterCommitBinding) -> bool:
    """Validate one exact source/lease-bound journal transition under storage CAS."""
    if len(records) != 1 or records[0].source_kind != "semantic_ingestion_stanza_only_publication":
        return False
    record = records[0]
    try:
        publication = decode_stanza_only_publication_record(record)
        fence = publication.operation_fence
        source = next(item for item in current if item.memory_id == fence.source_id)
        control_record = next(item for item in current if item.memory_id == _control_id(fence))
        control = _control_from_record(control_record)
        if (source_admission_source_digest(source) != fence.source_digest
                or record != stanza_only_publication_record(publication=publication, source=source)
                or control.operation_fence != fence or control.writer_binding != writer_binding or control.lease is None
                or control.lease.expires_at <= now or _operation_lease_binding(control) != publication.operation_lease):
            return False
        previous = next((item for item in current if item.memory_id == record.memory_id), None)
        old = None if previous is None else decode_stanza_only_publication_record(previous)
        if old is not None and (old.operation_fence != fence or old.request != publication.request):
            return False
        if publication.candidate is None:
            if old is not None and old.candidate is not None:
                return False
            if isinstance(old, StanzaOnlyPublicationV2) and old.terminal is not None:
                return False
            if isinstance(publication, StanzaOnlyPublicationV2):
                if old is None and not publication.progress.dispatches:
                    return publication.terminal is None
                if publication.terminal is not None:
                    return old is not None and old.progress == publication.progress
            before = None if old is None else old.progress.model_dump(mode="json")
            return is_luna_recovery_dispatch_transition(before, publication.progress.model_dump(mode="json"))
        if (old is None or old.candidate is not None or old.progress != publication.progress
                or (isinstance(old, StanzaOnlyPublicationV2) and old.terminal is not None)):
            return False
        candidate = publication.candidate
        if not verify_stanza_only_candidate(candidate=candidate, source_text=source.text):
            return False
        if candidate.origin == "luna":
            evidence = publication.progress.primary_evidence
            if evidence is None:
                return False
            return candidate == create_stanza_only_candidate(source_id=candidate.source_id,
                source_digest=candidate.source_digest, source_text=source.text, source_start=candidate.source_start,
                source_end=candidate.source_end, language=candidate.language, selection_digest=candidate.selection_digest,
                origin="luna", proposal=evidence.proposal)
        return publication.progress.recovery_permitted
    except (AttributeError, StopIteration, TypeError, ValueError):
        return False
