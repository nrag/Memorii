"""Protected source-syntax views that make no entity, event, or time claim."""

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
from memorii.core.semantic_ingestion.source_syntax_publication import (
    SourceSyntaxOverlayV1,
    SourceSyntaxPublicationV1,
    verify_syntax_publication,
)


class SourceSyntaxReadRequest(BaseModel):
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceSyntaxView(BaseModel):
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    coordinate: str = Field(pattern=r"^[0-9a-f]{64}$")
    quote: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    evidence_kind: Literal["shared_token", "stanza_subtree_spacy_noun_phrase"]
    semantic_status: Literal["unverified"] = "unverified"
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _valid_span(self) -> Self:
        if self.end - self.start != len(self.quote):
            raise ValueError("source syntax view must cover its exact quote")
        return self


class SourceSyntaxReadResult(BaseModel):
    status: Literal["ok", "unavailable"]
    observations: tuple[SourceSyntaxView, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _closed(self) -> Self:
        if (self.status == "ok") != bool(self.observations):
            raise ValueError("source syntax read must release a complete authorized result")
        return self


def syntax_terminal_joins(*, publication: SourceSyntaxPublicationV1, terminal: BootstrapGraphTerminalReloadV3,
                          replay: BootstrapRecoveryReplayRecordV3) -> bool:
    request, identity = publication.request, terminal.final_write_identity
    return (replay.recovery_key_digest == publication.recovery_key_digest
        and replay.source_normalization_request == request.source_normalization_request
        and replay.source_normalization_result == request.source_normalization_result
        and replay.replay_digest == identity.normalization_replay_digest
        and replay.replay_digest == terminal.canonical_source_result.normalization_replay_digest
        and identity.preparation_fingerprint == request.bootstrap_recovery_key.preparation_fingerprint
        and identity.operation_fence_binding_digest == publication.operation_fence_binding.binding_digest)


def read_source_syntax(*, publication: SourceSyntaxPublicationV1, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    retained_source: object, retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceSyntaxOverlayV1],
    authorize: Callable[[SourceSyntaxPublicationV1, CanonicalMemoryRecord], bool], is_current: Callable[[], bool],
) -> SourceSyntaxReadResult:
    unavailable = SourceSyntaxReadResult(status="unavailable")
    try:
        if not is_current() or not authorize(publication, retained_source_record):
            return unavailable
        overlay = verify_syntax_publication(publication=publication, request=request, retained_source=retained_source,
                                            retained_source_record=retained_source_record, rederive=rederive)
        observations = tuple(SourceSyntaxView(source_id=row.selection.source_id, source_digest=row.selection.source_digest,
            coordinate=row.coordinate, quote=row.observation.quote, start=row.observation.source_span.projection_span.start,
            end=row.observation.source_span.projection_span.end, evidence_kind=row.observation.kind)
            for row in overlay.observations)
        if not is_current() or not authorize(publication, retained_source_record):
            return unavailable
        return SourceSyntaxReadResult(status="ok", observations=observations)
    except (AttributeError, OSError, TypeError, ValueError):
        return unavailable
