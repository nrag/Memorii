"""Bounded original checkpoint signatures admitted by a historical receipt."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
MAX_HISTORICAL_CHECKPOINTS = 1024


class HistoricalCheckpointSignature(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")

    checkpoint_digest: _Digest
    signature: _Digest


class HistoricalCheckpointMembership(BaseModel):
    """Exact original signature inputs for one verified checkpoint lifecycle."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")

    key_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,511}$")
    key_fingerprint: _Digest
    lifecycle_digest: _Digest
    entries: tuple[HistoricalCheckpointSignature, ...] = Field(min_length=1, max_length=MAX_HISTORICAL_CHECKPOINTS)

    @field_validator("entries", mode="before")
    @classmethod
    def decode_inventory_array(cls, value: object) -> object:
        """JSON recovery media carries arrays rather than Python tuples."""
        return tuple(value) if isinstance(value, list) else value

    @model_validator(mode="after")
    def require_canonical_inventory(self) -> Self:
        digests = tuple(entry.checkpoint_digest for entry in self.entries)
        if digests != tuple(sorted(set(digests))):
            raise ValueError("historical checkpoint signatures must be unique and ordered")
        return self

    def digest(self) -> str:
        payload = json.dumps(self.model_dump(mode="json"), ensure_ascii=True, separators=(",", ":"), sort_keys=True)
        return sha256(b"memorii.historical-checkpoint-membership.v1\0" + payload.encode("ascii")).hexdigest()
