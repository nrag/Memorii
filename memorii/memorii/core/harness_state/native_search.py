"""Capture and validate a complete native population before ranking detached originals."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from math import isfinite
from secrets import token_hex
from time import monotonic

from memorii.core.harness_state.consumer import ManagedRuntimeSpool
from memorii.core.harness_state.managed_enrollment import HostEnrollmentError
from memorii.core.harness_state.native_search_socket import OperatorSearch, SearchPacket, require_time
from memorii.core.harness_state.native_source_release import native_receipt_coordinates
from memorii.core.harness_state.native_sources import admission_receipt
from memorii.core.harness_state.write_authority import ResolvedHostCommandAuthority
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.runtime_api import managed_receipt_namespace, operation_origin_namespace
from memorii.core.persistence.runtime_contracts import RuntimeCommandReceipt
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.provider.runtime_source_authority import IndeterminateRuntimeSource, classify_runtime_source
from memorii.core.retrieval.evidence_selection import InsufficientBudget
from memorii.core.retrieval.message_search import Message, search_native
from memorii.core.retrieval.planner import RetrievalPlanner
from memorii.core.retrieval.query_plans import make_query
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView, RevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.domain.enums import MemoryDomain
from memorii.domain.retrieval import RetrievalIntent, RetrievalScope
from memorii.stores.sqlite.native_receipts import native_recall_candidates
from memorii.stores.sqlite.partition import VerificationCookie


@dataclass(frozen=True)
class SearchCut:
    task_version: int
    publication_digest: str
    cookie: VerificationCookie
    request_digest: bytes
    profile_digest: bytes


@dataclass(frozen=True)
class SearchCoverage:
    cut: SearchCut
    reference_time: datetime
    next_boundary: datetime
    observations: tuple[bytes, ...]

    def require_current(self, cut: SearchCut | None) -> None:
        now = datetime.now(UTC)
        if self.cut != cut or now < self.reference_time or now >= self.next_boundary:
            raise StorageAdministrationError("unavailable: native source coverage expired")


@dataclass(frozen=True)
class NativeSearchAssembly:
    payload: bytes
    coverage: SearchCoverage


def search_cut(
    connection: sqlite3.Connection, repository: RuntimeStateRepository, invocation: OperatorSearch,
    state: InstallationControlState, publication: RuntimePublicationState,
) -> SearchCut:
    """The verified publication and SQLite cookie cover excluded and unselected rows too."""
    task = repository.get_task_in(connection, invocation.request.task_id)
    if (
        state.mode != "active" or task is None or task.lifecycle != "active"
        or task.principal != invocation.profile.principal or task.task_id != invocation.request.task_id
    ):
        raise HostEnrollmentError("denied: active task not available to this operator")
    row = repository.partition.read_publication_row(connection)
    digest = publication.payload_digest()
    if row is None or row["tuple_digest"] != digest:
        raise StorageAdministrationError("unavailable: native search publication changed")
    return SearchCut(
        task.version, digest, repository.partition.verification_cookie(connection),
        invocation.request_digest, invocation.pin[-1],
    )


def _revocations(
    connection: sqlite3.Connection, repository: RuntimeStateRepository, revoked: RefreshingRevokedIdentityView,
) -> RevokedIdentityView:
    records = []
    remaining = 12 << 20
    kind = "semantic_ingestion_revocation_directive"
    for row in repository.partition.iter_memory_authority_rows(
        connection, source_kinds=(kind,), limit=513, row_bytes=remaining,
    ):
        body = row[2]
        if not isinstance(body, str) or len(records) >= 512:
            raise ValueError("unavailable suppression inventory")
        remaining -= len(body.encode("utf-8"))
        if remaining < 0:
            raise ValueError("oversized suppression inventory")
        record = CanonicalMemoryRecord.model_validate_json(body)
        if record.memory_id != row[0] or record.source_kind != kind:
            raise ValueError("inconsistent suppression inventory")
        records.append(record)
    return revoked.sample_snapshot(tuple(records))


def capture_search(
    administration: StorageAdministrationService, spool: ManagedRuntimeSpool, invocation: OperatorSearch,
    grant: ResolvedHostCommandAuthority, state: InstallationControlState, publication: RuntimePublicationState,
    revoked: RefreshingRevokedIdentityView, *, expires_at: datetime,
) -> tuple[SearchCoverage, tuple[Message, ...]]:
    profile, request = invocation.profile, invocation.request
    scope = RetrievalScope(
        task_id=request.task_id, session_id=profile.source.session_id, agent_id=profile.agent_id,
    )
    intent = RetrievalIntent.ANSWER_WITH_USER_CONTEXT
    plan = RetrievalPlanner().build_plan(
        intent=intent, scope=scope, include_raw_transcript=True, include_candidates=False,
    )
    transcript = [query for query in plan.queries if query.domain == MemoryDomain.TRANSCRIPT]
    if plan.intent != intent or transcript != [make_query(MemoryDomain.TRANSCRIPT, scope, require_raw_transcript=True)]:
        raise ValueError("no exact transcript search plan")
    namespace = managed_receipt_namespace(
        installation_id=publication.installation_id, repository_id=publication.repository_id,
        generation_id=publication.data_generation_id, principal=grant.principal, client_namespace=grant.client_namespace,
    )
    repository = RuntimeStateRepository(administration.partition())
    originals: dict[str, Message] = {}
    receipts: list[bytes] = []
    next_boundary = expires_at
    remaining = profile.population_bytes
    with repository.partition.transaction(write=False) as connection:
        cut = search_cut(connection, repository, invocation, state, publication)
        now = datetime.now(UTC)
        connection.set_progress_handler(lambda: int(monotonic() >= invocation.deadline), 1000)
        try:
            view = _revocations(connection, repository, revoked)
            if view.is_revoked_task(request.task_id):
                raise HostEnrollmentError("denied: operator task unavailable")
            rows = native_recall_candidates(
                connection, namespace=namespace, task_id=request.task_id, stop_after=profile.scan + 1,
            )
            for row in rows:
                require_time(invocation.deadline)
                if len(receipts) == profile.scan:
                    raise ValueError("incomplete native search population")
                body = row["record_json"]
                receipt = RuntimeCommandReceipt.model_validate_json(body)
                origin, admitted = receipt.operation_origin, receipt.source_admission
                if (
                    origin is None or admitted is None or receipt.status != "committed"
                    or admitted.task_id != request.task_id or operation_origin_namespace(origin) != namespace
                    or receipt.current_revision != receipt.base_revision + 1
                    or repository.get_command_receipt_in(connection, namespace, origin.operation_id) != receipt
                ):
                    raise ValueError("inconsistent native search receipt")
                entry = spool.find(origin)
                if entry is None:
                    raise ValueError("missing native observation")
                ingress, fence, binding = native_receipt_coordinates(administration, entry, receipt, state, publication)
                result = classify_runtime_source(
                    connection, repository.partition, finalized=publication, origin=origin,
                    runtime_task_id=request.task_id, source_digest=fence.source_digest, operation_fence=fence,
                    resolve_ingress=lambda ingress=ingress: ingress, binding=binding, revoked=view, now=now,
                )
                if (
                    isinstance(result, IndeterminateRuntimeSource)
                    or admission_receipt(binding, result.evidence) != admitted or admitted.retained_at > now
                ):
                    raise ValueError("unverified native search observation")
                receipts.append(sha256(body.encode("utf-8")).digest())
                if result.next_boundary is not None:
                    next_boundary = min(next_boundary, result.next_boundary)
                if result.text is None:
                    continue
                remaining -= len(result.text.encode("utf-8"))
                if remaining < 0:
                    raise ValueError("native search population exceeds byte limit")
                message = Message(
                    admitted.source_id, result.text, admitted.retained_at.astimezone(UTC),
                    language=ingress.language_declaration,
                )
                if originals.setdefault(message.source_id, message) != message:
                    raise ValueError("conflicting native source versions")
        finally:
            connection.set_progress_handler(None, 0)
    coverage = SearchCoverage(cut, now, next_boundary, tuple(receipts))
    return coverage, tuple(reversed(originals.values()))


def assemble_search(
    invocation: OperatorSearch, coverage: SearchCoverage, originals: tuple[Message, ...],
) -> NativeSearchAssembly:
    require_time(invocation.deadline)
    versions = {message.source_id: message.version for message in originals}
    profile = invocation.profile
    snapshot = token_hex(16)

    def render(messages: tuple[Message, ...], limitations: tuple[str, ...]) -> bytes:
        return SearchPacket(
            protocol_version=1, status="evidence" if messages else "no_match", snapshot=snapshot,
            reference_time=coverage.reference_time, messages=messages, links=(), limitations=limitations,
        ).model_dump_json().encode("utf-8")

    def fits(messages: tuple[Message, ...], limitations: tuple[str, ...]) -> bool:
        require_time(invocation.deadline)
        return len(render(messages, limitations)) + 4 <= profile.response_bytes

    result = search_native(
        invocation.request.query, originals, reference_time=coverage.reference_time, limits=profile.limits(), fits=fits,
    )
    require_time(invocation.deadline)
    candidates = set(result.candidates)
    bodies = {message.source_id: message.text.encode("utf-8") for message in originals}
    for hit in result.hits:
        if (
            hit.source_id not in bodies or (hit.via is not None and hit.via not in bodies)
            or not isfinite(hit.score) or hit.rank < 1
        ):
            raise ValueError("invalid native hit")
        body = bodies[hit.source_id]
        for start, end in hit.ranges:
            if not 0 <= start < end <= len(body):
                raise ValueError("invalid native match range")
            body[start:end].decode("utf-8")
    if (
        result.links or not candidates <= versions.keys() or len(candidates) != len(result.candidates)
        or len(candidates) > profile.candidates or bool(candidates) != bool(result.messages)
        or any(m.source_id not in candidates or versions.get(m.source_id) != m.version for m in result.messages)
        or len(result.messages) > profile.messages
        or sum(len(message.text.encode("utf-8")) for message in result.messages) > profile.text_bytes
    ):
        raise ValueError("invalid native selection")
    payload = render(result.messages, result.limitations)
    if len(payload) + 4 > profile.response_bytes:
        raise InsufficientBudget("whole native packet exceeds response limit")
    return NativeSearchAssembly(payload, coverage)
