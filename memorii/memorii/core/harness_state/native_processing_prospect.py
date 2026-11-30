"""Retained processing eligibility for one original native source admission."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from memorii.core.persistence.key_owner import NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest

if TYPE_CHECKING:
    from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.storage_administration.service import StorageAdministrationService

NATIVE_PROCESSING_PROSPECT_FIELD = "native_processing_prospect"


class NativeProcessingProspect(BaseModel):
    """Positive permission sampled when the exact raw source is first retained."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1]
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    @field_validator("protocol_version", mode="before")
    @classmethod
    def _validate_protocol_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("unknown native processing prospect protocol")
        return value

    @classmethod
    def issue(
        cls, administration: StorageAdministrationService, *, fence: OperationFenceBinding, binding: str,
    ) -> NativeProcessingProspect:
        signature = administration._signing.sign(
            administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
            _prospect_digest(fence, binding),
        )
        return cls(protocol_version=1, binding=binding, signature=signature)


def read_native_processing_prospect(
    administration: StorageAdministrationService, record: CanonicalMemoryRecord, *, fence: OperationFenceBinding,
) -> NativeProcessingProspect | None:
    """Validate the original prospect without consulting today's processing grant."""
    if NATIVE_PROCESSING_PROSPECT_FIELD not in record.content:
        return None
    prospect = NativeProcessingProspect.model_validate(record.content[NATIVE_PROCESSING_PROSPECT_FIELD])
    if record.memory_id != fence.source_id or not administration._signing.verify(
        administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
        _prospect_digest(fence, prospect.binding), prospect.signature,
    ):
        raise ValueError("native processing prospect differs from its retained source")
    return prospect


def _prospect_digest(fence: OperationFenceBinding, binding: str) -> str:
    return canonical_runtime_digest(("native-processing-prospect-v1", fence.binding_digest, binding))
