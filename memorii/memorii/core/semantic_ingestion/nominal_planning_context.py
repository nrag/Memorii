"""Retained nominal planning inputs; never a standalone authority."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    AuthenticatedSourceIntervalEvidence,
    SemanticArbitrationPolicyBundle,
    SourceAuthorityEvidence,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapPlanningPolicyAuthority


class NominalPlanningContextV1(_ContentAddressedContract):
    """Exact historical planning inputs for authenticated host reconstruction."""
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_authority_evidence: SourceAuthorityEvidence
    source_interval_evidence: AuthenticatedSourceIntervalEvidence | None
    policy_bundle: SemanticArbitrationPolicyBundle
    planning_policy_authority: BootstrapPlanningPolicyAuthority
    context_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.nominal-planning-context.v1"
    _digest_field = "context_digest"

    @classmethod
    def create(cls, **values: object) -> NominalPlanningContextV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def validate_source(self) -> NominalPlanningContextV1:
        authority = self.source_authority_evidence
        if (authority.source_id, authority.source_digest) != (self.source_id, self.source_digest):
            raise ValueError("nominal planning source authority is foreign")
        interval = self.source_interval_evidence
        if interval is not None and (
            (interval.source_id, interval.source_digest, interval.source_authority_evidence_digest)
            != (self.source_id, self.source_digest, authority.evidence_digest)
        ):
            raise ValueError("nominal planning source interval is foreign")
        return self
