"""Typed scoped read result for unverified source candidates."""
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1


class StanzaOnlyReadRequest(BaseModel):
    operation_fence_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    source_id: str | None = Field(default=None, min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_coordinate(self) -> Self:
        if (self.operation_fence_digest is None) == (self.source_id is None):
            raise ValueError("candidate read requires exactly one source or operation coordinate")
        return self


class StanzaOnlyReadResult(BaseModel):
    status: Literal["ok", "source_only", "indeterminate", "pending", "unavailable"]
    candidate: StanzaOnlyCandidateV1 | None = None
    provider_attempts_lower_bound: int = Field(default=0, ge=0)
    provider_attempts_upper_bound: int = Field(default=0, ge=0)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        if ((self.status == "ok") != (self.candidate is not None)
                or self.provider_attempts_lower_bound > self.provider_attempts_upper_bound
                or (self.status == "unavailable" and self.provider_attempts_upper_bound != 0)):
            raise ValueError("candidate read status does not match its evidence")
        return self
