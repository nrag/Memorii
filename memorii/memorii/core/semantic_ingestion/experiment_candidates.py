"""Detached source projections for independent extraction experiments."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult, SourceMessage, SourceReference
from memorii.core.semantic_ingestion.context_prompts import Normalization
from memorii.core.semantic_ingestion.context_review import _label
from memorii.core.semantic_ingestion.relationship_candidates import Catalogue, Discovery, prepare_catalogue
from memorii.core.semantic_ingestion.relationship_evidence import Bounds, bounds, contains, literal_span
from memorii.core.semantic_ingestion.relationship_guidance import RefinementBatch, prepare_refinement
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    Frame,
    FrameReply,
    Link,
    LinkReply,
    ProjectionReply,
    TypeReply,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import _occurrence_context


def recover_mentions(
    message: SourceMessage, raw: ExtractionResult, mentions: tuple[tuple[str, int, str], ...],
) -> tuple[ExtractionResult, tuple[str, ...]]:
    """Recover independent mentions only, leaving every original proposal intact."""
    request = prepare_catalogue(message, raw, (), ())
    occupied = {bounds(entity.span) for entity in raw.entities}
    # Count before validating labels so even a malformed competitor prevents selection.
    counts = Counter((quote, occurrence) for quote, occurrence, _ in mentions)
    accepted: list[CatalogueMention] = []
    rejected: list[str] = []
    for quote, occurrence, label in mentions:
        span = literal_span(message.text, quote, occurrence)
        if span is None:
            rejected.append("invalid_span")
        elif counts[quote, occurrence] != 1 or bounds(span) in occupied:
            rejected.append("duplicate_mention")
        elif _occurrence_context(message.text, quote, occurrence) is None:
            rejected.append("ambiguous_context")
        else:
            try:
                accepted.append(CatalogueMention(quote=quote, occurrence=occurrence, label=_label(label)))
            except ValueError:
                rejected.append("invalid_label")
    catalogue = request.bind(CatalogueReply(mentions=accepted))
    return catalogue.expanded, (*rejected, *catalogue.rejections)


@dataclass(frozen=True)
class TypeBatch:
    refinement: RefinementBatch

    @property
    def empty(self) -> bool:
        return self.refinement.empty

    def observation(self) -> dict[str, object]:
        wire = self.refinement.observation()
        del wire["relationships"]
        return wire

    def apply(self, reply: TypeReply) -> ExtractionResult:
        return self.refinement.normalize(Normalization(entities=reply.entities, relationships=[])).typed


def prepare_typing(catalogue: Catalogue, screened: ExtractionResult) -> TypeBatch:
    batch = prepare_refinement(catalogue.message, screened, catalogue.hints, catalogue.aliases)
    return TypeBatch(RefinementBatch(replace(batch.review, relationships=())))


def bind_frames(catalogue: Catalogue, reply: FrameReply) -> tuple[tuple[Frame, ...], tuple[str, ...]]:
    """Retain only complete source-bound frames, in their original order."""
    if catalogue.expanded.source != SourceReference.from_message(catalogue.message):
        raise ValueError("frame source mismatch")
    seen: set[tuple[Bounds, frozenset[tuple[int, str]]]] = set()
    accepted: list[Frame] = []
    rejected: list[str] = []
    for frame in reply.frames:
        claim = literal_span(catalogue.message.text, frame.evidence, frame.occurrence)
        if claim is None:
            rejected.append("invalid_evidence")
            continue
        indices = {item.index for item in frame.participants}
        if len(indices) != len(frame.participants):
            rejected.append("duplicate_participant")
            continue
        if not all(1 <= index <= len(catalogue.slots) for index in indices):
            rejected.append("unknown_participant")
            continue
        slots = [catalogue.slots[index - 1] for index in indices]
        if any(not contains(claim, slot.span) for slot in slots):
            rejected.append("participant_outside_claim")
            continue
        try:
            for item in frame.participants:
                _label(item.role)
        except ValueError:
            rejected.append("invalid_role")
            continue
        key = bounds(claim), frozenset((item.index, item.role) for item in frame.participants)
        if key in seen:
            rejected.append("duplicate_frame")
            continue
        seen.add(key)
        accepted.append(frame)
    return tuple(accepted), tuple(rejected)


def project_links(
    catalogue: Catalogue, frames: tuple[Frame, ...], reply: ProjectionReply,
) -> tuple[Discovery, tuple[int, ...], tuple[str, ...]]:
    """Bind directed proposals to a single accepted frame and inherit its literal citation."""
    links: list[Link] = []
    indices: list[int] = []
    rejected: list[str] = []
    for item in reply.relationships:
        if not 1 <= item.frame <= len(frames):
            rejected.append("unknown_frame")
            continue
        frame = frames[item.frame - 1]
        participants = {participant.index for participant in frame.participants}
        if item.subject not in participants or item.object not in participants:
            rejected.append("operand_outside_frame")
            continue
        if item.attribution is not None and item.attribution not in participants:
            rejected.append("attribution_outside_frame")
            continue
        links.append(Link(
            subject=item.subject, object=item.object, predicate=item.predicate,
            evidence=frame.evidence, occurrence=frame.occurrence, polarity=item.polarity,
            modality=item.modality, attribution=item.attribution,
        ))
        indices.append(item.frame)
    # One index per forwarded row, including rows the catalogue subsequently rejects.
    return catalogue.bind(LinkReply(relationships=links)), tuple(indices), tuple(rejected)
