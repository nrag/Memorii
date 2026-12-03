"""Invocation-scoped evidence of calls to the structured-query SDK."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
from re import fullmatch
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.llm_provider.models import LLMStructuredRequest
from memorii.core.llm_provider.parser import assess_structured_wire
from memorii.domain.enums import ProviderAttemptStatus

_MODEL_PATTERN = r"[a-zA-Z0-9._:-]{1,128}"
_ModelName = Annotated[str, Field(pattern=f"^{_MODEL_PATTERN}$")]


class StructuredQueryDispatch(BaseModel):
    """One physical SDK dispatch, with no request or response payload."""

    invocation_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    ordinal: int = Field(ge=1)
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    requested_model: _ModelName
    actual_model: _ModelName | None = None
    outcome: Literal["sdk_error", "response_received"]
    provider_status: ProviderAttemptStatus = Field(strict=False)

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_dispatch_status(self) -> StructuredQueryDispatch:
        if self.provider_status == ProviderAttemptStatus.NOT_ATTEMPTED:
            raise ValueError("structured query dispatch evidence requires an SDK call")
        if self.outcome == "sdk_error" and (
            self.actual_model is not None or self.provider_status != ProviderAttemptStatus.PROVIDER_ERROR
        ):
            raise ValueError("an SDK error requires a provider error without a response model")
        return self


@dataclass
class _PendingDispatch:
    received_response: bool = False
    actual_model: str | None = None
    provider_status: ProviderAttemptStatus | None = None

    def response_received(self) -> None:
        self.received_response = True

    def assess_response(self, *, actual_model: str | None, body: str | None, schema: dict[str, object]) -> None:
        if actual_model is not None and fullmatch(_MODEL_PATTERN, actual_model):
            self.actual_model = actual_model
        if body is None:
            self.provider_status = ProviderAttemptStatus.PROVIDER_ERROR
            return
        assessment = assess_structured_wire(body, output_schema=schema)
        if not assessment.valid_json:
            self.provider_status = ProviderAttemptStatus.INVALID_JSON
        elif not assessment.schema_valid:
            self.provider_status = ProviderAttemptStatus.SCHEMA_ERROR
        else:
            self.provider_status = ProviderAttemptStatus.SUCCEEDED


class StructuredQueryDispatchRecorder:
    """Isolate concurrent read invocations even if their request IDs are equal."""

    def __init__(self) -> None:
        self._invocation = ContextVar[str | None]("structured_query_invocation", default=None)
        self._lock = Lock()
        self._rows: dict[str, list[StructuredQueryDispatch | None]] = {}
        self._open: set[str] = set()

    @contextmanager
    def invocation(self) -> Iterator[str]:
        """Give the read caller a correlation ID before any provider work."""
        if self._invocation.get() is not None:
            raise ValueError("structured query invocation scopes cannot be nested")
        invocation_id = uuid4().hex
        with self._lock:
            self._rows[invocation_id] = []
            self._open.add(invocation_id)
        token = self._invocation.set(invocation_id)
        try:
            yield invocation_id
        finally:
            with self._lock:
                self._open.remove(invocation_id)
            self._invocation.reset(token)

    @contextmanager
    def dispatch(self, request: LLMStructuredRequest, *, requested_model: str) -> Iterator[_PendingDispatch]:
        """Bind evidence immediately before calling the SDK response endpoint."""
        invocation_id = self._invocation.get()
        if invocation_id is None:
            raise ValueError("structured query dispatch requires a caller invocation")
        if not fullmatch(_MODEL_PATTERN, requested_model):
            raise ValueError("structured query dispatch requires a valid requested model")
        coordinate = json.dumps((request.request_id, request.prompt_hash), separators=(",", ":")).encode("utf-8")
        request_digest = sha256(b"memorii.structured-query.dispatch-request.v1\0" + coordinate).hexdigest()
        with self._lock:
            if invocation_id not in self._open:
                raise ValueError("structured query invocation is closed")
            rows = self._rows[invocation_id]
            ordinal = len(rows) + 1
            rows.append(None)
        pending = _PendingDispatch()
        try:
            yield pending
        finally:
            provider_status = pending.provider_status if pending.received_response else ProviderAttemptStatus.PROVIDER_ERROR
            if provider_status is not None:
                row = StructuredQueryDispatch(
                    invocation_id=invocation_id,
                    ordinal=ordinal,
                    request_digest=request_digest,
                    requested_model=requested_model,
                    actual_model=pending.actual_model,
                    outcome="response_received" if pending.received_response else "sdk_error",
                    provider_status=provider_status,
                )
                with self._lock:
                    rows[ordinal - 1] = row

    def attempts(self, invocation_id: str) -> tuple[StructuredQueryDispatch, ...]:
        """Return complete attempts for a known, closed invocation."""
        with self._lock:
            rows = self._rows.get(invocation_id)
            if rows is None:
                raise ValueError("structured query invocation is unknown")
            if invocation_id in self._open or any(row is None for row in rows):
                raise ValueError("structured query invocation evidence is incomplete")
            return tuple(row for row in rows if row is not None)
