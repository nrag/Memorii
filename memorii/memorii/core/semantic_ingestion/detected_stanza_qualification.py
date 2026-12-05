"""Qualify Stanza recovery candidates against retained independent parser lanes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from memorii.core.semantic_ingestion.bootstrap_v3_evidence import BootstrapV3EvidenceProducer
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapProposalFactV3,
    BootstrapSemanticProposalRequestV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    ProviderEntityObject,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable
from memorii.core.semantic_ingestion.proposal_adapter import ProjectionQuoteVerificationAuthority, SpanResolver
from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3Lanes, SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.stanza_source_proposals import UnverifiedStanzaSourceProposal

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1
    from memorii.core.semantic_ingestion.relational_noun_records import RelationalNounRecordV1
    from memorii.core.semantic_ingestion.source_clause_capability import SourceClauseContextV1
    from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
    from memorii.core.semantic_ingestion.source_literal_date_role_capability import SourceDateRoleContextV2
    from memorii.core.semantic_ingestion.source_nominal_date_capability import SourceNominalDateContextV1


@dataclass(frozen=True)
class DetectedQualificationResult:
    status: Literal["qualified", "rejected", "unavailable"]
    proposal: ProviderSemanticProposal | None = None
    nominal_records: tuple[NominalRoleEvidenceRecordV1 | RelationalNounRecordV1, ...] = ()

    def __post_init__(self) -> None:
        if ((self.status == "qualified") != (self.proposal is not None)
                or self.status != "qualified" and self.nominal_records):
            raise ValueError("only qualified evidence can carry a proposal and source records")


def assess_detected_stanza_candidates(
    *, request: BootstrapSemanticProposalRequestV3, candidate: UnverifiedStanzaSourceProposal,
    material: CurrentBootstrapV3Materialization, lanes: SourceLiteralV3Lanes | SourceLiteralV3LaneSet,
    resolve_quote: SpanResolver, projection_quote_verifier: ProjectionQuoteVerificationAuthority,
    is_current: Callable[[], bool], nominal_context: NominalQualificationContext | None = None,
    allow_source_bound_iso_dates: bool = False,
    date_role_context: SourceDateRoleContextV2 | None = None,
    clause_context: SourceClauseContextV1 | None = None,
    event_fact_context: SourceEventFactContextV1 | None = None,
    nominal_date_context: SourceNominalDateContextV1 | None = None,
) -> DetectedQualificationResult:
    """Keep only candidates independently supported by both enrolled parsers.

    This is preliminary recovery validation. The governed stage and writer
    independently repeat their source-bound qualification before publication.
    """
    if nominal_context is not None:
        from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext

        if not isinstance(nominal_context, NominalQualificationContext):
            raise ValueError("nominal recovery requires selected source-bound qualification")
    if date_role_context is not None:
        from memorii.core.semantic_ingestion.source_literal_date_role_capability import SourceDateRoleContextV2

        if not isinstance(date_role_context, SourceDateRoleContextV2) or not allow_source_bound_iso_dates:
            raise ValueError("date role recovery requires selected source-bound date qualification")
    if clause_context is not None:
        from memorii.core.semantic_ingestion.source_clause_capability import SourceClauseContextV1

        if not isinstance(clause_context, SourceClauseContextV1):
            raise ValueError("clause recovery requires selected source-bound qualification")
    if event_fact_context is not None:
        from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1

        if not isinstance(event_fact_context, SourceEventFactContextV1):
            raise ValueError("event fact recovery requires selected source-bound qualification")
    if nominal_date_context is not None:
        from memorii.core.semantic_ingestion.source_nominal_date_capability import SourceNominalDateContextV1

        if not isinstance(nominal_date_context, SourceNominalDateContextV1) or not allow_source_bound_iso_dates:
            raise ValueError("nominal date recovery requires selected source-bound qualification")
    if request not in material.runtime_authority.proposal_requests or not is_current():
        return DetectedQualificationResult("unavailable")
    producer = BootstrapV3EvidenceProducer(
        stanza=lanes.stanza, spacy=lanes.spacy,
        predicate_event_detection=lanes.predicate, temporal_resolution=lanes.temporal,
    )
    limits = material.runtime_authority.payload_limit_authority
    try:
        evidence = producer.produce(
            requests=(request,), linguistic_request=material.linguistic_request,
            predicate_request=material.predicate_request, temporal_request=material.temporal_request,
            payload_limit_authority=limits, renew=is_current,
        )
    except LinguisticAdapterUnavailable:
        return DetectedQualificationResult("unavailable")
    if evidence is None:
        return DetectedQualificationResult("unavailable")
    partial_literal = any(
        isinstance(item.lane_payload, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
        and item.lane_payload.analysis.status != "complete"
        for item in evidence
    )
    if (nominal_context is None and date_role_context is None and clause_context is None
            and event_fact_context is None and nominal_date_context is None and partial_literal):
        return DetectedQualificationResult("unavailable")
    if nominal_context is not None and not nominal_context.is_available(
        lane_results=evidence, source=material.source, segment_id=request.segment.segment_id,
    ):
        return DetectedQualificationResult("unavailable")
    accepted = []
    records = []
    literal_mentions = set()
    for fact in candidate.proposal.facts:
        if isinstance(fact.object, ProviderEntityObject):
            needed = {fact.subject_entity_ref, fact.object.entity_ref}
        elif allow_source_bound_iso_dates:
            matches = tuple(item for item in candidate.proposal.mentions
                            if item.mention_quote == fact.object.canonical_value)
            if len(matches) != 1:
                continue
            needed = {fact.subject_entity_ref, matches[0].local_id}
        else:
            continue
        mentions = tuple(item for item in candidate.proposal.mentions if item.local_id in needed)
        if len(mentions) != len(needed):
            continue
        proposal = ProviderSemanticProposal(mentions=mentions, facts=(fact,), abstained=False)
        marker = sha256((request.request_digest + "\0" + fact.local_id).encode()).hexdigest()
        try:
            normalized = normalize_bootstrap_provider_proposal(
                provider=proposal, request=request, originating_attempt_digest=marker,
                resolve_quote=resolve_quote, projection_quote_verifier=projection_quote_verifier,
                payload_limit_authority=limits,
            )
        except ValueError:
            continue
        if len(normalized.operation_members) != 1 or not isinstance(normalized.operation_members[0], BootstrapProposalFactV3):
            continue
        normalized_fact = normalized.operation_members[0]
        if qualifies_open_source_literal_fact(
            fact=normalized_fact, proposal=normalized, lane_results=evidence, source=material.source,
        ):
            accepted.append(fact)
            continue
        if clause_context is not None and clause_context.qualify(
            fact=normalized_fact, proposal=normalized, lane_results=evidence, source=material.source,
        ) is not None:
            accepted.append(fact)
            continue
        if event_fact_context is not None and event_fact_context.qualify(
            fact=normalized_fact, proposal=normalized, lane_results=evidence, source=material.source,
        ) is not None:
            accepted.append(fact)
            continue
        if allow_source_bound_iso_dates and normalized_fact.object.kind == "literal":
            from memorii.core.semantic_ingestion.source_literal_date_evidence import select_source_literal_date

            date_record = (date_role_context.qualify(fact=normalized_fact, proposal=normalized,
                lane_results=evidence, source=material.source) if date_role_context is not None else
                select_source_literal_date(fact=normalized_fact, proposal=normalized,
                    lane_results=evidence, source=material.source))
            if date_record is not None:
                accepted.append(fact)
                literal_mentions.update(needed - {fact.subject_entity_ref})
                continue
            if nominal_date_context is not None and nominal_date_context.qualify(
                fact=normalized_fact, proposal=normalized, lane_results=evidence, source=material.source,
            ) is not None:
                accepted.append(fact)
                literal_mentions.update(needed - {fact.subject_entity_ref})
                continue
        if nominal_context is not None:
            try:
                record = nominal_context.qualify(fact=normalized_fact, proposal=normalized,
                                                 lane_results=evidence, source=material.source)
            except (OSError, ValueError, LinguisticAdapterUnavailable):
                return DetectedQualificationResult("unavailable")
            if record is not None:
                accepted.append(fact)
                records.append(record)
    if not is_current():
        return DetectedQualificationResult("unavailable")
    if not accepted:
        return DetectedQualificationResult("rejected")
    required = {fact.subject_entity_ref for fact in accepted}
    required.update(fact.object.entity_ref for fact in accepted if isinstance(fact.object, ProviderEntityObject))
    required.update(literal_mentions)
    return DetectedQualificationResult("qualified", ProviderSemanticProposal(
        mentions=tuple(item for item in candidate.proposal.mentions if item.local_id in required),
        facts=tuple(accepted), abstained=False,
    ), nominal_records=tuple(records))


def qualify_detected_stanza_candidates(
    *, request: BootstrapSemanticProposalRequestV3, candidate: UnverifiedStanzaSourceProposal,
    material: CurrentBootstrapV3Materialization, lanes: SourceLiteralV3Lanes | SourceLiteralV3LaneSet,
    resolve_quote: SpanResolver, projection_quote_verifier: ProjectionQuoteVerificationAuthority,
    is_current: Callable[[], bool], nominal_context: NominalQualificationContext | None = None,
    allow_source_bound_iso_dates: bool = False,
    date_role_context: SourceDateRoleContextV2 | None = None,
    clause_context: SourceClauseContextV1 | None = None,
    event_fact_context: SourceEventFactContextV1 | None = None,
    nominal_date_context: SourceNominalDateContextV1 | None = None,
) -> ProviderSemanticProposal | None:
    """Compatibility adapter for callers that only consume qualified proposals."""
    return assess_detected_stanza_candidates(
        request=request, candidate=candidate, material=material, lanes=lanes,
        resolve_quote=resolve_quote, projection_quote_verifier=projection_quote_verifier,
        is_current=is_current, nominal_context=nominal_context,
        allow_source_bound_iso_dates=allow_source_bound_iso_dates,
        date_role_context=date_role_context,
        clause_context=clause_context,
        event_fact_context=event_fact_context,
        nominal_date_context=nominal_date_context,
    ).proposal
