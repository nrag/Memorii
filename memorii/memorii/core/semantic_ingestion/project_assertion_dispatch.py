"""Content-free evidence from the project-assertion SDK boundary."""

from __future__ import annotations

from dataclasses import dataclass, replace
from threading import Lock
from typing import Literal

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3, contract_digest
from memorii.domain.enums import ExtractionFailureCode, ProviderAttemptStatus

ProjectAssertionValidation = Literal["not_evaluated", "accepted", "abstained", "invalid_evidence", "egress_revoked"]


@dataclass(frozen=True)
class ProjectAssertionDispatch:
    attempt_id: str
    ordinal: int
    request_digest: str
    source_id: str
    source_digest: str
    preparation_fingerprint: str
    segment_id: str
    requested_model: str
    actual_model: str | None = None
    outcome: Literal["dispatched", "sdk_error", "response_received"] = "dispatched"
    provider_status: ProviderAttemptStatus = ProviderAttemptStatus.NOT_ATTEMPTED
    semantic_validation: ProjectAssertionValidation = "not_evaluated"
    failure_code: ExtractionFailureCode | None = None


class ProjectAssertionDispatchRecorder:
    """Own the dispatch sequence for one host run, independent of durable terminal count."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._rows: list[ProjectAssertionDispatch] = []

    def begin(self, request: BootstrapSemanticProposalRequestV3, *, model: str) -> int:
        segment = request.segment
        with self._lock:
            ordinal = len(self._rows) + 1
            self._rows.append(ProjectAssertionDispatch(
                attempt_id=contract_digest(b"memorii.project-assertions.sdk-dispatch.v1", {
                    "request_digest": request.request_digest, "ordinal": ordinal,
                }),
                ordinal=ordinal,
                request_digest=request.request_digest,
                source_id=segment.source_id,
                source_digest=segment.source_digest,
                preparation_fingerprint=segment.preparation_fingerprint,
                segment_id=segment.segment_id,
                requested_model=model,
            ))
            return ordinal

    def finish(
        self, ordinal: int, *, actual_model: str | None,
        outcome: Literal["sdk_error", "response_received"], provider_status: ProviderAttemptStatus,
        semantic_validation: ProjectAssertionValidation = "not_evaluated",
        failure_code: ExtractionFailureCode | None = None,
    ) -> None:
        with self._lock:
            if not 1 <= ordinal <= len(self._rows) or self._rows[ordinal - 1].outcome != "dispatched":
                raise ValueError("project assertion dispatch completion has no matching pending attempt")
            self._rows[ordinal - 1] = replace(
                self._rows[ordinal - 1], actual_model=actual_model, outcome=outcome,
                provider_status=provider_status, semantic_validation=semantic_validation, failure_code=failure_code,
            )

    def attempts(self) -> tuple[ProjectAssertionDispatch, ...]:
        with self._lock:
            if any(row.outcome == "dispatched" for row in self._rows):
                raise ValueError("project assertion dispatch evidence is incomplete")
            return tuple(self._rows)
