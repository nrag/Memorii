"""Typed, source-scoped release of requalified event-state observations.

This helper does not access storage or issue grants. Its installed caller must
resolve and authenticate the complete terminal, source and scope closure.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphTerminalReloadV3,
    BootstrapRecoveryReplayRecordV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
)
from memorii.core.semantic_ingestion.source_event_observation import EventSourceSpan, SourceEventRole
from memorii.core.semantic_ingestion.source_event_state_overlay import SourceEventStateOverlayV1
from memorii.core.semantic_ingestion.source_event_state_publication import (
    SourceEventStatePublicationV1,
    verify_event_state_publication,
)
from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
    SourceEventStateOverlayV2,
    SourceEventStatePublicationV2,
    verify_event_state_publication_v2,
)


class SourceEventStateReadRequest(BaseModel):
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceEventStateView(BaseModel):
    """A source attribution, not the current status of an execution action."""

    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_coordinate: str = Field(pattern=r"^[0-9a-f]{64}$")
    event: EventSourceSpan
    assertion: EventSourceSpan
    state: str = Field(min_length=1, max_length=128)
    marker: EventSourceSpan
    roles: tuple[SourceEventRole, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceEventStateReadResult(BaseModel):
    status: Literal["ok", "unavailable"]
    states: tuple[SourceEventStateView, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _closed(self) -> Self:
        if (self.status == "ok") != bool(self.states):
            raise ValueError("event state read must release a complete authorized result")
        return self


def event_state_terminal_joins(
    *, publication: SourceEventStatePublicationV1 | SourceEventStatePublicationV2, terminal: BootstrapGraphTerminalReloadV3,
    replay: BootstrapRecoveryReplayRecordV3,
) -> bool:
    """Bind the independently verified terminal to this exact normalization."""
    request = publication.request
    identity = terminal.final_write_identity
    return (
        replay.recovery_key_digest == publication.recovery_key_digest
        and replay.source_normalization_request == request.source_normalization_request
        and replay.source_normalization_result == request.source_normalization_result
        and replay.replay_digest == identity.normalization_replay_digest
        and replay.replay_digest == terminal.canonical_source_result.normalization_replay_digest
        and identity.preparation_fingerprint == request.bootstrap_recovery_key.preparation_fingerprint
        and identity.operation_fence_binding_digest == publication.operation_fence_binding.binding_digest
    )


def read_source_event_states(
    *, publication: SourceEventStatePublicationV1, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    retained_source: object, retained_source_record: CanonicalMemoryRecord,
    rederive: Callable[..., SourceEventStateOverlayV1],
    authorize: Callable[[SourceEventStatePublicationV1, CanonicalMemoryRecord], bool],
    is_current: Callable[[], bool],
) -> SourceEventStateReadResult:
    """Release the full observation only after host authority and requalification.

    The host's authorization callback must verify the committed terminal,
    source admission, visibility and live scope. It must not be supplied by the
    requesting agent. All failure paths return the same content-free result.
    """
    unavailable = SourceEventStateReadResult(status="unavailable")
    try:
        if not is_current() or not authorize(publication, retained_source_record):
            return unavailable
        checked = verify_event_state_publication(publication=publication, request=request, retained_source=retained_source,
                                                 retained_source_record=retained_source_record, rederive=rederive)
        states = tuple(SourceEventStateView(source_id=record.observation.source_id,
            source_digest=record.observation.source_digest, event_coordinate=record.event_coordinate,
            event=record.observation.event, assertion=record.observation.assertion,
            state=record.state.state, marker=record.state.marker, roles=record.observation.roles) for record in checked.states)
        if not is_current() or not authorize(publication, retained_source_record):
            return unavailable
        return SourceEventStateReadResult(status="ok", states=states)
    except (AttributeError, OSError, TypeError, ValueError):
        return unavailable


def read_source_event_states_v2(
    *, publication: SourceEventStatePublicationV2, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    retained_source: object, retained_source_record: CanonicalMemoryRecord,
    rederive: Callable[..., SourceEventStateOverlayV2],
    authorize: Callable[[SourceEventStatePublicationV2, CanonicalMemoryRecord], bool],
    is_current: Callable[[], bool],
) -> SourceEventStateReadResult:
    """Requalify the selected mention-only outcome before scoped release."""
    unavailable = SourceEventStateReadResult(status="unavailable")
    try:
        if not is_current() or not authorize(publication, retained_source_record):
            return unavailable
        checked = verify_event_state_publication_v2(publication=publication, request=request,
            retained_source=retained_source, retained_source_record=retained_source_record, rederive=rederive)
        states = tuple(SourceEventStateView(source_id=record.observation.source_id,
            source_digest=record.observation.source_digest, event_coordinate=record.event_coordinate,
            event=record.observation.event, assertion=record.observation.assertion, state=record.state.state,
            marker=record.state.marker, roles=record.observation.roles) for record in checked.evidence.states)
        if not is_current() or not authorize(publication, retained_source_record):
            return unavailable
        return SourceEventStateReadResult(status="ok", states=states)
    except (AttributeError, OSError, TypeError, ValueError):
        return unavailable
