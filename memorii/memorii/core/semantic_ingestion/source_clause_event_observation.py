"""Experimental source-only event observations within independently qualified clauses.

This evidence has no publication or execution authority. In particular, it is
not a replacement for the existing whole-segment event replay contract.
"""

from __future__ import annotations

from typing import Literal, Self
from unicodedata import normalize

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_clause_capability import SourceClauseContextV1
from memorii.core.semantic_ingestion.source_clause_evidence import SourceClauseEvidenceV1
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventSourceSpan,
    SourceEventObservation,
    SourceEventRole,
    SourceEventSelection,
    SourceEventState,
)


class SourceClauseEventEvidenceV1(_ContentAddressedContract):
    schema_version: Literal[1]
    clause: SourceClauseEvidenceV1
    observation: SourceEventObservation
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-clause-event-evidence.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _source_binding(self) -> Self:
        clause, event = self.clause, self.observation
        if ((clause.source_id, clause.source_digest, clause.preparation_fingerprint, clause.segment_id)
                != (event.source_id, event.source_digest, event.preparation_fingerprint, event.segment_id)):
            raise ValueError("clause event differs from its source evidence")
        return self


def observe_clause_event(*, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...], clause_context: SourceClauseContextV1,
    selection: SourceEventSelection, bundle: RawAnalysisBundleV1,
) -> SourceClauseEventEvidenceV1 | None:
    """Observe one selected positive conjunct without inferring completion from tense."""
    try:
        selection = SourceEventSelection.model_validate(selection.model_dump(mode="python"))
        bundle = RawAnalysisBundleV1.model_validate(bundle.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return None
    clause = clause_context.qualify(fact=fact, proposal=proposal, lane_results=lane_results, source=source)
    if clause is None or fact.object.kind != "entity":
        return None
    identity = (source.source_id, source.source_digest, source.preparation_fingerprint, proposal.segment_id)
    if (identity != (selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id)
            or identity != (bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint, bundle.segment_id)
            or bundle.selection_digest != selection.capability_digest
            or selection.language_route_digest != clause_context.selection.language_route_digest):
        return None
    mentions = {item.mention_digest: item for item in proposal.mentions}
    subject, obj = mentions.get(fact.subject_mention_digest), mentions.get(fact.object.mention_digest)
    if subject is None or obj is None:
        return None
    anchor, assertion = fact.predicate_anchor.span.projection_span, fact.assertion.span.projection_span
    event = EventSourceSpan(start=anchor.start, end=anchor.end, quote=fact.predicate_anchor.quote)
    text_scope = EventSourceSpan(start=assertion.start, end=assertion.end, quote=fact.assertion.quote)

    def per_lane(name: str, policy: EventLanePolicy):
        raw = getattr(bundle, name)
        clause_raw = getattr(clause_context.bundle, name)
        analysis = raw.analysis
        if (raw.lane != name or raw.selection_digest != selection.capability_digest
                or analysis != clause_raw.analysis or analysis.status != "complete"
                or (analysis.analyzer_manifest_digest, analysis.analyzer_fingerprint)
                != (policy.analyzer_manifest_digest, policy.analyzer_fingerprint)
                or analysis.segment_language_route_digest != selection.language_route_digest):
            return None
        scoped = tuple(token for token in analysis.tokens if assertion.start <= token.source_span.projection_span.start
                       and token.source_span.projection_span.end <= assertion.end)
        matching = tuple(token for token in scoped if token.source_span.projection_span == anchor)
        if len(matching) != 1 or matching[0].upos not in policy.event_pos:
            return None
        head, = matching
        arcs = {arc.dependent_token_id: arc for arc in analysis.dependencies if not arc.enhanced}
        if (any(token.token_id not in arcs or arcs[token.token_id].relation not in policy.allowed_dependencies
                or normalize("NFC", token.lemma).casefold() in policy.forbidden_lemmas
                or any((feature.name, feature.value) in policy.forbidden_features for feature in token.morphological_features)
                for token in scoped)):
            return None
        roles = []
        for pattern in policy.roles:
            heads = tuple(token for token in scoped if arcs[token.token_id].governor_token_id == head.token_id
                          and arcs[token.token_id].relation in pattern.dependencies)
            if len(heads) != 1:
                continue
            role_head = heads[0].source_span.projection_span
            arguments = tuple(mention for mention in (subject, obj) if
                mention.mention_span.projection_span.start <= role_head.start < role_head.end
                <= mention.mention_span.projection_span.end)
            if len(arguments) == 1:
                mention, = arguments
                span = mention.mention_span.projection_span
                roles.append(SourceEventRole(role=pattern.role, participant=EventSourceSpan(
                    start=span.start, end=span.end, quote=mention.mention_quote)))
        # The initial scoped capability accepts only an explicit marker on
        # the event head; it does not guess completion from tense or aspect.
        states = {pattern.state for pattern in policy.states if pattern.on_event_head
                  and head.upos in pattern.marker_pos and normalize("NFC", head.lemma).casefold() in pattern.marker_lemmas}
        state = SourceEventState(state=next(iter(states)), marker=event) if len(states) == 1 else None
        return tuple(sorted(roles, key=lambda item: (item.role, item.participant.start))), state

    first, second = per_lane("stanza", selection.stanza), per_lane("spacy", selection.spacy)
    if first is None or second is None:
        return None
    roles = tuple(sorted(set(first[0]) & set(second[0]), key=lambda item: (item.role, item.participant.start)))
    state = first[1] if first[1] == second[1] else None
    observation = SourceEventObservation.create(source_id=selection.source_id, source_digest=selection.source_digest,
        preparation_fingerprint=selection.preparation_fingerprint, segment_id=selection.segment_id,
        selection_digest=selection.selection_digest, raw_bundle_digest=bundle.bundle_digest,
        event=event, assertion=text_scope, roles=roles, state=state)
    return SourceClauseEventEvidenceV1.create(clause=clause, observation=observation)
