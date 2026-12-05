"""Versioned, content-addressed nominal role evidence for explicit enrollment."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    SourceSpanReference,
    contract_digest,
)
from memorii.core.semantic_ingestion.nominal_role_qualification import (
    NominalReading,
    NominalRoleEvidence,
    SemanticArgumentEvidence,
)

_DIGEST = r"^[0-9a-f]{64}$"
_DOMAIN = b"memorii.semantic-ingestion.nominal-role-evidence.v1"


class NominalReadingRecord(BaseModel):
    source_sense: str = Field(min_length=1)
    nominal_sense: str = Field(min_length=1)
    role: Literal["subject", "object", "verb", "unknown"]
    alternating: bool
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SemanticArgumentRecord(BaseModel):
    role: str = Field(min_length=1)
    span: SourceSpanReference
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class NominalRoleEvidenceRecordV1(BaseModel):
    """Candidate evidence, bound to one selected profile, source and fact.

    Digest and retained identity protect reconstruction. The separate selected
    replayer must still independently validate the data before every commit.
    """
    schema_id: Literal["memorii.semantic_ingestion.nominal_role_evidence"]
    schema_version: Literal[1]
    selection_digest: str = Field(pattern=_DIGEST)
    proposal_digest: str = Field(pattern=_DIGEST)
    fact_digest: str = Field(pattern=_DIGEST)
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=_DIGEST)
    preparation_fingerprint: str = Field(pattern=_DIGEST)
    segment_id: str = Field(min_length=1)
    predicate_span: SourceSpanReference
    source_lemma: str = Field(min_length=1)
    nominal_label: str = Field(min_length=1)
    source_senses: tuple[str, ...]
    nominal_senses: tuple[str, ...]
    readings: tuple[NominalReadingRecord, ...]
    semantic_arguments: tuple[SemanticArgumentRecord, ...]
    semantic_analyzer_fingerprint: str = Field(pattern=_DIGEST)
    lexical_resource_fingerprints: tuple[str, ...]
    evidence_digest: str = Field(pattern=_DIGEST)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def verify_digest(self) -> NominalRoleEvidenceRecordV1:
        if self.evidence_digest != contract_digest(_DOMAIN, self.model_dump(mode="python", exclude={"evidence_digest"})):
            raise ValueError("nominal role evidence digest does not match its contents")
        if (not self.lexical_resource_fingerprints
                or any(len(x) != 64 or any(c not in "0123456789abcdef" for c in x)
                       for x in self.lexical_resource_fingerprints)):
            raise ValueError("nominal role evidence requires resource digests")
        return self

    @classmethod
    def create(
        cls, *, selection_digest: str, fact: BootstrapProposalFactV3,
        proposal: BootstrapNormalizedProposalV3, evidence: NominalRoleEvidence,
    ) -> NominalRoleEvidenceRecordV1:
        if (fact not in proposal.operation_members
                or (evidence.source_id, evidence.source_digest, evidence.preparation_fingerprint, evidence.segment_id)
                != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)):
            raise ValueError("nominal role evidence does not bind its proposal and fact")
        body = {
            "schema_id": "memorii.semantic_ingestion.nominal_role_evidence", "schema_version": 1,
            "selection_digest": selection_digest, "proposal_digest": proposal.proposal_digest,
            "fact_digest": fact.fact_digest, "source_id": evidence.source_id, "source_digest": evidence.source_digest,
            "preparation_fingerprint": evidence.preparation_fingerprint, "segment_id": evidence.segment_id,
            "predicate_span": evidence.predicate_span, "source_lemma": evidence.source_lemma,
            "nominal_label": evidence.nominal_label, "source_senses": evidence.source_senses,
            "nominal_senses": evidence.nominal_senses,
            "readings": tuple(NominalReadingRecord(source_sense=r.source_sense, nominal_sense=r.nominal_sense,
                                                   role=r.role, alternating=r.alternating) for r in evidence.readings),
            "semantic_arguments": tuple(SemanticArgumentRecord(role=a.role, span=a.span)
                                        for a in evidence.semantic_arguments),
            "semantic_analyzer_fingerprint": evidence.semantic_analyzer_fingerprint,
            "lexical_resource_fingerprints": evidence.lexical_resource_fingerprints,
        }
        return cls.model_validate({**body, "evidence_digest": contract_digest(_DOMAIN, body)})

    def binds(self, *, selection_digest: str, fact: BootstrapProposalFactV3,
              proposal: BootstrapNormalizedProposalV3) -> bool:
        return (self.selection_digest == selection_digest and self.fact_digest == fact.fact_digest
                and self.proposal_digest == proposal.proposal_digest and fact in proposal.operation_members
                and (self.source_id, self.source_digest, self.preparation_fingerprint, self.segment_id)
                == (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id))

    def evidence(self) -> NominalRoleEvidence:
        return NominalRoleEvidence(
            source_id=self.source_id, source_digest=self.source_digest,
            preparation_fingerprint=self.preparation_fingerprint, segment_id=self.segment_id,
            predicate_span=self.predicate_span, source_lemma=self.source_lemma, nominal_label=self.nominal_label,
            source_senses=self.source_senses, nominal_senses=self.nominal_senses,
            readings=tuple(NominalReading(r.source_sense, r.nominal_sense, r.role, r.alternating)
                           for r in self.readings),
            semantic_arguments=tuple(SemanticArgumentEvidence(a.role, a.span) for a in self.semantic_arguments),
            semantic_analyzer_fingerprint=self.semantic_analyzer_fingerprint,
            lexical_resource_fingerprints=self.lexical_resource_fingerprints,
        )
