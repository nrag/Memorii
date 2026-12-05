"""Source-bound ISO date evidence for an independently qualified open fact.

This versioned record is evidence only. A selected atomic writer must bind and
rederive it before accepting a literal fact; this module cannot publish one.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.memory_evolution.models import ClaimValueType
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalEntityObjectV3,
    BootstrapProposalEvidenceItemV3,
    BootstrapProposalFactV3,
    BootstrapProposalMentionV3,
    PreparedSource,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact


class SourceLiteralDateEvidenceV1(_ContentAddressedContract):
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    proposal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    literal_evidence: BootstrapProposalEvidenceItemV3
    stanza_payload_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    spacy_payload_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-literal-date-evidence.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> SourceLiteralDateEvidenceV1:
        return super().create(schema_version=1, **values)


def is_exact_iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def qualify_source_literal_date(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    literal_evidence: BootstrapProposalEvidenceItemV3, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
) -> SourceLiteralDateEvidenceV1 | None:
    """Qualify an exact ISO date and its directed source relation with both lanes."""
    try:
        literal_evidence = BootstrapProposalEvidenceItemV3.model_validate(literal_evidence.model_dump(mode="python"))
        proposal = BootstrapNormalizedProposalV3.model_validate(proposal.model_dump(mode="python"))
        fact = BootstrapProposalFactV3.model_validate(fact.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return None
    if fact not in proposal.operation_members or fact.object.kind != "literal":
        return None
    value = fact.object.value
    if value.literal_type not in {ClaimValueType.DATE, ClaimValueType.LOCAL_DATE} or value.unit is not None:
        return None
    if not is_exact_iso_date(value.canonical_value) or literal_evidence.quote != value.canonical_value:
        return None
    # Reuse the same source, endpoint, voice, scope and predicate checks as the
    # existing open fact path. The synthetic mention is an ephemeral checking
    # view only; the original literal remains the published candidate.
    original_mentions = tuple(item for item in proposal.mentions if item.mention_digest == fact.subject_mention_digest)
    if len(original_mentions) != 1:
        return None
    mention = BootstrapProposalMentionV3.create(
        mention_span=literal_evidence.span, mention_quote=literal_evidence.quote,
        mention_context_span=fact.assertion.span, mention_context_quote=fact.assertion.quote, proposed_type=None,
    )
    replacement = BootstrapProposalEntityObjectV3.create(mention_digest=mention.mention_digest)
    fact_values = {name: getattr(fact, name) for name in type(fact).model_fields if name not in {"schema_version", "kind", "fact_digest"}}
    shadow_fact = BootstrapProposalFactV3.create(**{**fact_values, "object": replacement})
    proposal_values = {name: getattr(proposal, name) for name in type(proposal).model_fields
                       if name not in {"schema_version", "proposal_digest"}}
    shadow = BootstrapNormalizedProposalV3.create(**{**proposal_values,
        "mentions": tuple(sorted((*original_mentions, mention), key=lambda item: (item.mention_span.reference_digest, item.mention_digest))),
        "operation_members": (shadow_fact,), "status": "complete"})
    if not qualifies_open_source_literal_fact(fact=shadow_fact, proposal=shadow, lane_results=lane_results, source=source):
        return None
    lanes = {item.lane: item for item in lane_results if item.segment_id == proposal.segment_id and item.lane in {"stanza", "spacy"}}
    return SourceLiteralDateEvidenceV1.create(source_id=proposal.source_id, source_digest=proposal.source_digest,
        preparation_fingerprint=proposal.preparation_fingerprint, segment_id=proposal.segment_id,
        proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest, literal_evidence=literal_evidence,
        stanza_payload_digest=lanes["stanza"].payload_digest, spacy_payload_digest=lanes["spacy"].payload_digest)


def verify_source_literal_date(*, evidence: SourceLiteralDateEvidenceV1, fact: BootstrapProposalFactV3,
    proposal: BootstrapNormalizedProposalV3, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) -> bool:
    """Rebuild from authenticated source and independently selected retained lanes."""
    try:
        checked = SourceLiteralDateEvidenceV1.model_validate(evidence.model_dump(mode="python"))
        rebuilt = qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=checked.literal_evidence,
                                              lane_results=lane_results, source=source)
    except (AttributeError, TypeError, ValueError):
        return False
    return rebuilt == checked


def select_source_literal_date(*, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) -> SourceLiteralDateEvidenceV1 | None:
    """Select one exact date mention, never choosing among ambiguous source spans."""
    if fact.object.kind != "literal":
        return None
    matches = tuple(item for item in proposal.mentions if item.mention_quote == fact.object.value.canonical_value
                    and fact.assertion.span.projection_span.start <= item.mention_span.projection_span.start
                    and item.mention_span.projection_span.end <= fact.assertion.span.projection_span.end)
    if len(matches) != 1:
        return None
    mention, = matches
    evidence = BootstrapProposalEvidenceItemV3.create(span=mention.mention_span, quote=mention.mention_quote)
    return qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=evidence,
                                       lane_results=lane_results, source=source)


def encode_source_literal_date_evidence(value: SourceLiteralDateEvidenceV1) -> bytes:
    checked = SourceLiteralDateEvidenceV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-literal-date-evidence-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_literal_date_evidence(raw: bytes) -> SourceLiteralDateEvidenceV1:
    envelope = decode_typed_value(raw)
    if (not isinstance(envelope, dict) or set(envelope) != {"schema", "payload"}
            or envelope["schema"] != "memorii.semantic-ingestion.source-literal-date-evidence-codec.v1"):
        raise ValueError("invalid source literal date evidence envelope")
    value = SourceLiteralDateEvidenceV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_source_literal_date_evidence(value) != raw:
        raise ValueError("noncanonical source literal date evidence")
    return value
