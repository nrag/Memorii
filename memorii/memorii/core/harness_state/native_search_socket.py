"""One owner request, one anonymous Unix socketpair and one bounded response."""

from __future__ import annotations

import os
import socket
import struct
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from select import select
from threading import Lock
from time import monotonic, sleep
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.harness_state.managed_enrollment import HostEnrollmentError
from memorii.core.harness_state.native_sources import NativeSourceRequest
from memorii.core.harness_state.write_authority import NativeSourceScope, ResolvedHostCommandAuthority
from memorii.core.persistence.contracts import RuntimePublicationState
from memorii.core.retrieval.message_records import Link, Message, SearchLimits
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.recovery_authority import decode_recovery_json
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.stores.sqlite.private_storage import open_private_file

MAX_FRAME = 1 << 20
_HEADER = struct.Struct("!I")
_Coordinate = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"^[^\x00]+$")]
_ProfilePin = tuple[int, int, int, bytes]
FailureStatus = Literal["invalid_request", "denied", "unavailable", "insufficient_budget"]


class NativeSearchRequest(NativeSourceRequest):
    protocol_version: Literal[1] = Field(...)
    query: str = Field(min_length=1)


class NativeSearchProfile(BaseModel):
    """All choices are explicit. The pinned policy fixes the local algorithms."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    protocol_version: Literal[1]
    installation_id: _Coordinate
    repository_id: _Coordinate
    generation_id: _Coordinate
    credential_id: _Coordinate
    principal: _Coordinate
    client_namespace: _Coordinate
    agent_id: _Coordinate | None
    task_id: _Coordinate
    source: NativeSourceScope
    processing: Literal["native_deterministic"]
    backend: Literal["local_lexical"]
    policy: Literal["message_search_v1"]
    scan: int = Field(gt=0, le=256)
    query_bytes: int = Field(gt=0, le=MAX_FRAME)
    candidates: int = Field(gt=0, le=256)
    messages: int = Field(gt=0, le=256)
    text_bytes: int = Field(gt=0, le=MAX_FRAME)
    hops: int = Field(ge=0, le=256)
    follow_ups: int = Field(ge=0, le=256)
    rewrites: int = Field(ge=0, le=256)
    timeout_ms: int = Field(gt=0, le=2000)
    population_bytes: int = Field(gt=0, le=16 << 20)
    response_bytes: int = Field(ge=64, le=MAX_FRAME)

    def limits(self) -> SearchLimits:
        return SearchLimits(
            self.scan, self.query_bytes, self.candidates, self.messages, self.text_bytes,
            self.hops, self.follow_ups, self.rewrites,
        )


class SearchFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    protocol_version: Literal[1]
    status: FailureStatus


class SearchPacket(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    protocol_version: Literal[1]
    status: Literal["evidence", "no_match"]
    snapshot: str = Field(min_length=1)
    reference_time: datetime
    messages: tuple[Message, ...]
    links: tuple[Link, ...]
    limitations: tuple[str, ...]

    @model_validator(mode="after")
    def _valid_selection(self) -> SearchPacket:
        order = ("lexical_only", "optional_channel_unavailable", "context_limited", "incomplete_support", "follow_up_exhausted")
        # Native admission currently attests no reply, revision or forwarding edges.
        if (
            self.links or bool(self.messages) != (self.status == "evidence")
            or len({m.source_id for m in self.messages}) != len(self.messages)
            or tuple(item for item in order if item in self.limitations) != self.limitations
            or self.reference_time.utcoffset() != timedelta(0)
        ):
            raise ValueError("invalid local evidence packet")
        return self


def _decode(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= MAX_FRAME or b"\0" in raw:
        raise ValueError("invalid local input")
    raw.decode("utf-8")
    try:
        obj = decode_recovery_json(raw)
    except RecursionError as exc:
        raise ValueError("invalid local input depth") from exc
    if not isinstance(obj, dict) or type(obj.get("protocol_version")) is not int:
        raise ValueError("invalid local protocol version")
    return obj


def _profile(path: Path) -> tuple[NativeSearchProfile, _ProfilePin]:
    with open_private_file(path) as file:
        info = os.fstat(file.fileno())
        body = file.read(16385)
    if len(body) > 16384:
        raise ValueError("oversized local search profile")
    profile = NativeSearchProfile.model_validate(_decode(body), strict=True)
    profile.limits()
    return profile, (info.st_dev, info.st_ino, info.st_ctime_ns, sha256(body).digest())


def _private_peer(peer: socket.socket) -> int:
    """Check kernel credentials of the creator of the unnamed socketpair."""
    if peer.family != socket.AF_UNIX or peer.type != socket.SOCK_STREAM or peer.getsockname() or peer.getpeername():
        raise HostEnrollmentError("denied: private operator socketpair required")
    if sys.platform == "darwin":
        # Darwin LOCAL_PEERPID and the version/uid prefix of LOCAL_PEERCRED (xucred).
        pid = peer.getsockopt(0, 2)
        version, uid = struct.unpack_from("=II", peer.getsockopt(0, 1, 128))
        if version != 0:
            raise HostEnrollmentError("denied: unknown operator peer credentials")
    elif sys.platform == "linux":
        pid, uid, _ = struct.unpack("=iII", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    else:
        raise HostEnrollmentError("denied: operator peer verification unavailable")
    if uid != os.geteuid() or pid not in (os.getppid(), os.getpid()) or select([peer], [], [], 0)[0]:
        raise HostEnrollmentError("denied: different operator peer")
    return pid


def require_time(deadline: float) -> None:
    if monotonic() >= deadline:
        raise StorageAdministrationError("unavailable: operator search deadline expired")


@dataclass(frozen=True)
class SearchConfiguration:
    """Pin the profile and start the budget before opening the installation."""

    path: Path
    profile: NativeSearchProfile
    pin: _ProfilePin
    deadline: float

    @classmethod
    def load(cls, path: Path, *, started: float) -> SearchConfiguration:
        profile, pin = _profile(path)
        deadline = started + profile.timeout_ms / 1000
        require_time(deadline)
        return cls(path, profile, pin, deadline)


@dataclass(frozen=True)
class OperatorSearch:
    capability: OwnerCapability = field(repr=False)
    profile: NativeSearchProfile
    request: NativeSearchRequest = field(repr=False)
    profile_path: Path
    pin: _ProfilePin
    request_digest: bytes
    peer: socket.socket = field(repr=False)
    peer_pid: int
    deadline: float
    _once: Lock = field(default_factory=Lock, compare=False, repr=False)

    @classmethod
    def bind(
        cls, capability: OwnerCapability, config: SearchConfiguration, body: bytes, peer: socket.socket,
    ) -> OperatorSearch:
        pid = _private_peer(peer)
        profile, deadline = config.profile, config.deadline
        require_time(deadline)
        if capability.owner_principal != profile.principal:
            raise HostEnrollmentError("denied: operator search scope mismatch")
        try:
            request = NativeSearchRequest.model_validate(_decode(body), strict=True)
            if not request.query.strip() or len(request.query.encode("utf-8")) > profile.query_bytes:
                raise ValueError("invalid local query")
        except ValueError:
            send_failure(peer, "invalid_request", deadline)
            raise
        if request.task_id != profile.task_id or request.source != profile.source:
            send_failure(peer, "denied", deadline)
            raise HostEnrollmentError("denied: operator search scope mismatch")
        return cls(capability, profile, request, config.path, config.pin, sha256(body).digest(), peer, pid, deadline)

    def consume(self) -> None:
        if not self._once.acquire(blocking=False):
            raise HostEnrollmentError("denied: operator search invocation consumed")

    def require_current(
        self, administration: StorageAdministrationService, grant: ResolvedHostCommandAuthority,
        publication: RuntimePublicationState,
    ) -> None:
        require_time(self.deadline)
        require_owner_capability(administration, self.capability)
        p = self.profile
        capture = grant.native_capture_profile
        if (
            self.peer_pid != _private_peer(self.peer) or _profile(self.profile_path) != (p, self.pin)
            or self.capability.owner_principal != grant.principal or p.principal != grant.principal
            or p.installation_id != publication.installation_id or p.repository_id != publication.repository_id
            or p.generation_id != publication.data_generation_id or p.credential_id != grant.credential_id
            or p.client_namespace != grant.client_namespace or p.source != grant.native_source
            or p.agent_id != (None if capture is None else capture.agent_id)
        ):
            raise HostEnrollmentError("denied: operator search authority changed")


def send_frame(
    peer: socket.socket, payload: bytes, *, deadline: float,
    guard: Callable[[], AbstractContextManager[None]], chunk_size: int,
) -> None:
    frame = memoryview(_HEADER.pack(len(payload)) + payload)
    if len(frame) > MAX_FRAME:
        raise ValueError("oversized operator response")
    peer.setblocking(False)
    while frame:
        require_time(deadline)
        try:
            with guard():
                require_time(deadline)
                try:
                    sent = peer.send(frame[:chunk_size])
                except BlockingIOError:
                    sent = None
        except BlockingIOError:
            sleep(min(0.005, max(0.0, deadline - monotonic())))
            continue
        if sent is None:
            select([], [peer], [], max(0.0, deadline - monotonic()))
        elif sent == 0:
            raise ConnectionError("operator peer closed")
        else:
            frame = frame[sent:]


def send_failure(peer: socket.socket, status: FailureStatus, deadline: float) -> None:
    payload = SearchFailure(protocol_version=1, status=status).model_dump_json().encode()
    send_frame(peer, payload, deadline=deadline, guard=nullcontext, chunk_size=MAX_FRAME)


def receive_search_frame(peer: socket.socket, *, deadline: float) -> SearchPacket | SearchFailure:
    """A partial read never returns any part of a message to the caller."""
    def read_exact(size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            require_time(deadline)
            if not select([peer], [], [], max(0.0, deadline - monotonic()))[0]:
                raise TimeoutError("operator response expired")
            chunk = peer.recv(size - len(data))
            if not chunk:
                raise ConnectionError("incomplete operator response")
            data.extend(chunk)
        return bytes(data)

    (size,) = _HEADER.unpack(read_exact(_HEADER.size))
    if not 0 < size <= MAX_FRAME - _HEADER.size:
        raise ValueError("invalid operator response length")
    payload = read_exact(size)
    fields = _decode(payload)
    if fields.get("status") in ("evidence", "no_match"):
        return SearchPacket.model_validate_json(payload, strict=True)
    return SearchFailure.model_validate_json(payload, strict=True)
