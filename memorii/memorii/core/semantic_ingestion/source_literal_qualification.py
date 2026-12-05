"""Compare retained independent parser evidence for one source-literal fact."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING
from unicodedata import name, normalize

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    PreparedSource,
    SourceSpanReference,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )


def _contains(outer: SourceSpanReference, inner: SourceSpanReference) -> bool:
    return (
        outer.source_id == inner.source_id
        and outer.projection_digest == inner.projection_digest
        and outer.projection_segment_id == inner.projection_segment_id
        and outer.retained_text_artifact == inner.retained_text_artifact
        and outer.projection_span.start <= inner.projection_span.start
        and inner.projection_span.end <= outer.projection_span.end
    )


def _same_span(first: SourceSpanReference, second: SourceSpanReference) -> bool:
    return _contains(first, second) and _contains(second, first)


def _source_matches(span: SourceSpanReference, text: str, expected: str) -> bool:
    start, end = span.projection_span.start, span.projection_span.end
    return (
        0 <= start < end <= len(text)
        and text[start:end] == expected
        and sha256(expected.encode("utf-8")).hexdigest() == span.projection_span.substring_digest
    )


@dataclass(frozen=True)
class SourceRelationEvidence:
    """Grammatical roles jointly established by source-bound analyzers."""
    grammatical_subject: SourceSpanReference
    grammatical_object: SourceSpanReference
    candidate_subject: SourceSpanReference
    candidate_object: SourceSpanReference
    predicate_lemmas: tuple[str, str]


def source_relation_evidence(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
) -> SourceRelationEvidence | None:
    """Check source and scope; callers must separately validate meaning and direction."""
    source_text = source.semantic_text
    segments = tuple(segment for segment in source.segments if segment.segment_id == proposal.segment_id)
    if (
        (source.source_id, source.source_digest, source.preparation_fingerprint)
        != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint)
        or len(segments) != 1
        or fact not in proposal.operation_members
        or fact.assertion.span.source_id != proposal.source_id
        or fact.object.kind != "entity" or fact.polarity != "positive" or fact.commitment != "asserted"
        or fact.attributed_to_mention_digest is not None or fact.temporal_qualifiers
        or not _source_matches(fact.assertion.span, source_text, fact.assertion.quote)
        or not _source_matches(fact.predicate_anchor.span, source_text, fact.predicate_anchor.quote)
    ):
        return None
    segment, = segments

    def in_owned_segment(span: SourceSpanReference) -> bool:
        return (
            segment.owned_projection_span.start <= span.projection_span.start
            and span.projection_span.end <= segment.owned_projection_span.end
        )

    if not in_owned_segment(fact.assertion.span) or not in_owned_segment(fact.predicate_anchor.span):
        return None
    mentions = {item.mention_digest: item for item in proposal.mentions}
    subject = mentions.get(fact.subject_mention_digest)
    obj = mentions.get(fact.object.mention_digest)
    if subject is None or obj is None or subject.mention_digest == obj.mention_digest:
        return None
    if any(
        not _source_matches(item.mention_span, source_text, item.mention_quote)
        or not _contains(fact.assertion.span, item.mention_span)
        or not in_owned_segment(item.mention_span)
        for item in (subject, obj)
    ) or not _contains(fact.assertion.span, fact.predicate_anchor.span):
        return None
    relevant_lanes = tuple(
        item for item in lane_results if item.segment_id == proposal.segment_id and item.lane in {"stanza", "spacy"}
    )
    lanes = {item.lane: item for item in relevant_lanes}
    if set(lanes) != {"stanza", "spacy"} or len(relevant_lanes) != 2:
        return None
    fingerprints = set()
    resolved = []
    lemmas = []
    for lane_name in ("stanza", "spacy"):
        lane = lanes[lane_name]
        payload = lane.lane_payload
        if (
            lane.segment_id != proposal.segment_id
            or not isinstance(payload, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
            or payload.kind != lane_name
            or lane.bootstrap_analysis_provenance != proposal.bootstrap_analysis_provenance
        ):
            return None
        analysis = payload.analysis
        provenance = proposal.bootstrap_analysis_provenance
        expected_manifest = (
            provenance.stanza_analyzer_manifest_digest if lane_name == "stanza"
            else provenance.spacy_analyzer_manifest_digest
        )
        if (
            (analysis.source_id, analysis.source_digest, analysis.preparation_fingerprint, analysis.segment_id)
            != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
            or analysis.segment_language_route_digest != provenance.bootstrap_route_digest
            or analysis.analyzer_manifest_digest != expected_manifest
            or analysis.analyzer_fingerprint != payload.analyzer_fingerprint
            or analysis.status != "complete" or len(analysis.clauses) != 1
            or any(not _source_matches(token.source_span, source_text, token.surface_text) for token in analysis.tokens)
            or any(
                (feature.name, feature.value) in {("Polarity", "Neg"), ("PronType", "Neg")}
                for token in analysis.tokens for feature in token.morphological_features
            )
        ):
            return None
        fingerprints.add(analysis.analyzer_fingerprint)
        clause, = analysis.clauses
        tokens = {token.token_id: token for token in analysis.tokens}
        predicate = tokens.get(clause.predicate_head_token_id)
        basic_arcs = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
        roots = tuple(arc for arc in basic_arcs if arc.governor_token_id is None)
        if (
            clause.voice != "active" or clause.parent_clause_id is not None or clause.negation_token_ids
            or clause.morphological_polarity_features or clause.mood_features or clause.modality_features
            or clause.quotation_evidence is not None or clause.limitations
            or predicate is None or predicate.upos != "VERB"
            or len(roots) != 1 or roots[0].dependent_token_id != clause.predicate_head_token_id
            or set(clause.dependency_arc_ids) != {arc.arc_id for arc in analysis.dependencies}
            or any(not _contains(clause.source_span, token.source_span) for token in analysis.tokens)
            or any(
                feature.name == "Mood" and feature.value != "Ind"
                or feature.name == "Voice" and feature.value == "Pass"
                for feature in predicate.morphological_features
            )
            or not _same_span(clause.predicate_span, fact.predicate_anchor.span)
            or not _same_span(predicate.source_span, fact.predicate_anchor.span)
            or not _contains(clause.source_span, fact.assertion.span)
            or not in_owned_segment(clause.source_span)
            or any(
                "QUESTION MARK" in name(char, "")
                for char in source_text[clause.source_span.projection_span.start:clause.source_span.projection_span.end]
            )
        ):
            return None
        arguments = {item.grammatical_role: item for item in clause.arguments}
        if (
            len(clause.arguments) != 2 or set(arguments) != {"subject", "object"}
            or any(
                sum(arc.dependent_token_id == argument.head_token_id
                    and arc.governor_token_id == clause.predicate_head_token_id for arc in basic_arcs) != 1
                or not _contains(argument.source_span, tokens[argument.head_token_id].source_span)
                for argument in clause.arguments
            )
        ):
            return None
        resolved.append((arguments["subject"].source_span, arguments["object"].source_span))
        lemmas.append(normalize("NFC", predicate.lemma).casefold() if predicate.lemma else "")
    if (len(fingerprints) != 2
            or not _same_span(resolved[0][0], resolved[1][0])
            or not _same_span(resolved[0][1], resolved[1][1])):
        return None
    return SourceRelationEvidence(
        resolved[0][0], resolved[0][1], subject.mention_span, obj.mention_span,
        (lemmas[0], lemmas[1]),
    )


def relation_direction_matches(evidence: SourceRelationEvidence, *, reversed_roles: bool) -> bool:
    """Check proposed endpoints against the independently parsed roles."""
    first, second = (evidence.grammatical_object, evidence.grammatical_subject) if reversed_roles else (
        evidence.grammatical_subject, evidence.grammatical_object
    )
    return (
        _contains(first, evidence.candidate_subject)
        and _contains(second, evidence.candidate_object)
        and not _contains(first, evidence.candidate_object)
        and not _contains(second, evidence.candidate_subject)
    )


def qualifies_open_source_literal_fact(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
) -> bool:
    """Qualify an explicit source-literal or independently agreed head lemma."""
    evidence = source_relation_evidence(fact=fact, proposal=proposal, lane_results=lane_results, source=source)
    if evidence is None or not relation_direction_matches(evidence, reversed_roles=False):
        return False
    proposed = normalize("NFC", fact.predicate_id).casefold()
    literal = normalize("NFC", fact.predicate_anchor.quote).casefold()
    return proposed == literal or evidence.predicate_lemmas == (proposed, proposed) and bool(proposed)
