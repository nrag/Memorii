"""Closed first-use reservation codec for an externally scoped graph alias."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.directory_source import OwnershipSubjectV1
from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.memory_evolution.semantic_state import LineageEvidenceReference
from memorii.core.semantic_ingestion.contracts import contract_digest

SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE = "memorii.scoped-external-ownership-subject.v1"
_RESERVATION_DOMAIN = b"memorii.bootstrap-graph.scoped-external-alias-reservation.v1"


def scoped_ownership_alias_revision_id(subject: OwnershipSubjectV1) -> str:
    return contract_digest(
        b"memorii.bootstrap-graph.scoped-external-ownership-alias-revision.v1", subject.binding_digest(),
    )


def scoped_ownership_allocation_key(subject: OwnershipSubjectV1) -> str:
    return contract_digest(
        b"memorii.bootstrap-graph.scoped-external-ownership-allocation.v1", subject.binding_digest(),
    )


class ScopedExternalAliasReservationV1(BaseModel):
    """One sealed first-use assignment for an exact scoped external subject."""

    schema_version: Literal[1] = 1
    transaction_group_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_execution_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    subject: OwnershipSubjectV1
    source_evidence: LineageEvidenceReference
    alias_revision_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    logical_entity_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    entity_revision_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    reservation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_identity(self) -> ScopedExternalAliasReservationV1:
        if (
            self.alias_revision_id != scoped_ownership_alias_revision_id(self.subject)
            or self.reservation_digest != contract_digest(
                _RESERVATION_DOMAIN, self.model_dump(mode="python", exclude={"reservation_digest"}),
            )
        ):
            raise ValueError("scoped alias reservation is substituted")
        return self

    @property
    def winner_id(self) -> str:
        return "semantic_ingestion:scoped-external-alias:" + self.subject.binding_digest()

    @classmethod
    def create(cls, **values: object) -> ScopedExternalAliasReservationV1:
        body = {"schema_version": 1, **values}
        return cls.model_validate({**body, "reservation_digest": contract_digest(_RESERVATION_DOMAIN, body)})

    def encode(self) -> bytes:
        return encode_typed_value(self.model_dump(mode="python"))

    @classmethod
    def decode(cls, raw: bytes) -> ScopedExternalAliasReservationV1:
        value = cls.model_validate(decode_typed_value(raw))
        if value.encode() != raw:
            raise ValueError("scoped alias reservation is not canonical")
        return value
