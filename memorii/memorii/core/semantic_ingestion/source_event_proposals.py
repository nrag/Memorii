"""Translate source-observed event roles into generic semantic candidates.

The separate state evidence is not an execution action. A production caller
must enroll the event policy, retain its source evidence, and independently
revalidate the candidate at normalization and commit before publication.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    PreparedSource,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import owned_segment_text
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_observation import (
    SourceEventObservation,
    SourceEventSelection,
    observe_source_event,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.source_event_capability import SelectedSourceEventProposal
    from memorii.core.semantic_ingestion.stanza_source_proposals import UnverifiedStanzaSourceProposal


class SourceEventProposal(BaseModel):
    """Source-only semantic proposal plus its separately typed evidence."""

    observation: SourceEventObservation
    proposal: ProviderSemanticProposal
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def build_source_event_proposal(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: SourceEventSelection,
) -> SourceEventProposal | None:
    """Build generic event/participant edges, never execution-state writes."""
    observation = observe_source_event(source=source, bundle=bundle, selection=selection)
    if observation is None:
        return None
    context = observation.assertion.quote
    participants = sorted({(item.participant.start, item.participant.end, item.participant.quote)
                           for item in observation.roles})
    references = {span: f"participant:{index}" for index, span in enumerate(participants)}
    mentions = [ProviderMention(local_id="event", mention_quote=observation.event.quote,
                                mention_context_quote=context, proposed_type=None)]
    mentions.extend(ProviderMention(local_id=references[span], mention_quote=span[2],
                                    mention_context_quote=context, proposed_type=None) for span in participants)
    facts = tuple(ProviderFact(
        local_id=f"role:{index}", predicate_id=role.role, subject_entity_ref="event",
        object=ProviderEntityObject(entity_ref=references[(role.participant.start, role.participant.end,
                                                           role.participant.quote)]),
        assertion_quote=context, predicate_anchor_quote=observation.event.quote,
        polarity="positive", commitment="asserted",
    ) for index, role in enumerate(observation.roles))
    return SourceEventProposal(observation=observation, proposal=ProviderSemanticProposal(
        mentions=tuple(mentions), facts=facts, abstained=not facts,
    ))


def augment_with_source_event_candidate(
    *, request: BootstrapSemanticProposalRequestV3,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    candidate: UnverifiedStanzaSourceProposal, selected: SelectedSourceEventProposal,
) -> UnverifiedStanzaSourceProposal:
    """Add a source-derived candidate before independent recovery qualification.

    This does not authorize publication; the selected qualifier and writer must
    separately replay the analyzer evidence for each fact.
    """
    segment = request.segment
    selection = selected.selection
    if ((selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id)
            != (segment.source_id, segment.source_digest, segment.preparation_fingerprint, segment.segment_id)
            or candidate.source_text != owned_segment_text(request)):
        raise ValueError("source event candidate does not bind the requested source")
    rebuilt = build_source_event_proposal(source=source, bundle=selected.bundle, selection=selection)
    if rebuilt is None or rebuilt != selected.candidate:
        raise ValueError("source event candidate differs from its source evidence")
    proposal = candidate.proposal
    extra = rebuilt.proposal
    existing = {item.local_id for group in (proposal.mentions, proposal.facts, proposal.corrections,
                                             proposal.retractions, proposal.action_states,
                                             proposal.identity_operations) for item in group}
    prefix = f"source-event:{selection.selection_digest}:"
    renamed = {item.local_id: prefix + item.local_id for item in (*extra.mentions, *extra.facts)}
    if existing.intersection(renamed.values()):
        raise ValueError("source event candidate identifiers collide")
    mentions = tuple(item.model_copy(update={"local_id": renamed[item.local_id]}) for item in extra.mentions)
    facts = tuple(item.model_copy(update={
        "local_id": renamed[item.local_id], "subject_entity_ref": renamed[item.subject_entity_ref],
        "object": ProviderEntityObject(entity_ref=renamed[item.object.entity_ref]),
    }) for item in extra.facts if isinstance(item.object, ProviderEntityObject))
    if len(facts) != len(extra.facts):
        raise ValueError("source event candidate has a non-entity participant")
    combined = ProviderSemanticProposal(
        mentions=proposal.mentions + mentions, facts=proposal.facts + facts,
        corrections=proposal.corrections, retractions=proposal.retractions,
        action_states=proposal.action_states, identity_operations=proposal.identity_operations,
        abstained=proposal.abstained and not facts,
    )
    return replace(candidate, proposal=combined)
