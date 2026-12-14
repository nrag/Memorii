"""Registered, source-bound mention and relationship discovery prompts."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer, redact_variables
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion.belief_entity_contracts import Modality, Polarity
from memorii.core.semantic_ingestion.context_prompts import EntityNormalization, Normalization, _decode

PAIR_LIMIT = 16


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class CatalogueMention(_Strict):
    quote: str = Field(min_length=1, max_length=1024)
    occurrence: int = Field(ge=1)
    label: str | None = Field(max_length=160)


class CatalogueReply(_Strict):
    mentions: list[CatalogueMention] = Field(max_length=64)


class Link(_Strict):
    subject: int = Field(ge=1, le=64)
    object: int = Field(ge=1, le=64)
    predicate: str = Field(min_length=1, max_length=160)
    evidence: str = Field(min_length=1, max_length=4096)
    occurrence: int = Field(ge=1)
    polarity: Polarity
    modality: Modality
    attribution: int | None = Field(ge=1, le=64)


class LinkReply(_Strict):
    relationships: list[Link] = Field(max_length=48)


class TypeReply(_Strict):
    entities: list[EntityNormalization] = Field(max_length=64)


TYPE_REVIEW_LIMIT = 12
TYPE_REVIEW_STAGES = ("classify", "describe")


class CitedType(_Strict):
    index: int = Field(ge=1, le=TYPE_REVIEW_LIMIT)
    evidence: str | None = Field(min_length=1, max_length=4096)
    occurrence: int | None = Field(ge=1)
    label: str | None = Field(min_length=1, max_length=160)


class DescribedType(_Strict):
    index: int = Field(ge=1, le=TYPE_REVIEW_LIMIT)
    description: str | None = Field(min_length=1, max_length=240)
    function: str | None = Field(min_length=1, max_length=160)
    parent_type: str | None = Field(min_length=1, max_length=160)
    evidence: str | None = Field(min_length=1, max_length=4096)
    occurrence: int | None = Field(ge=1)
    label: str | None = Field(min_length=1, max_length=160)


class CitedTypes(_Strict):
    entities: list[CitedType] = Field(min_length=1, max_length=TYPE_REVIEW_LIMIT)


class DescribedTypes(_Strict):
    entities: list[DescribedType] = Field(min_length=1, max_length=TYPE_REVIEW_LIMIT)


class Participant(_Strict):
    index: int = Field(ge=1, le=64)
    role: str = Field(min_length=1, max_length=160)


class Frame(_Strict):
    evidence: str = Field(min_length=1, max_length=4096)
    occurrence: int = Field(ge=1)
    participants: list[Participant] = Field(min_length=2, max_length=16)


class FrameReply(_Strict):
    frames: list[Frame] = Field(max_length=24)


class Projection(_Strict):
    frame: int = Field(ge=1, le=24)
    subject: int = Field(ge=1, le=64)
    object: int = Field(ge=1, le=64)
    predicate: str = Field(min_length=1, max_length=160)
    polarity: Polarity
    modality: Modality
    attribution: int | None = Field(ge=1, le=64)


class ProjectionReply(_Strict):
    relationships: list[Projection] = Field(max_length=48)


SITUATION_STAGES = ("vocabulary", "flat", "joint")
DIAGNOSTIC_STAGES = ("cite", "with_history")
_Name = Annotated[str, Field(min_length=1, max_length=160)]
_Index = Annotated[int, Field(ge=1, le=64)]
_FieldIndex = Annotated[int, Field(ge=1, le=512)]
_LiteralText = Annotated[str, Field(min_length=1, max_length=1024)]


class Concept(_Strict):
    name: _Name
    meaning: _Name
    fields: list[_Name] = Field(max_length=8)


class DirectedRole(_Strict):
    subject: _Name
    predicate: _Name
    object: _Name
    meaning: _Name


class Vocabulary(_Strict):
    concepts: list[Concept] = Field(min_length=1, max_length=32)
    roles: list[DirectedRole] = Field(min_length=1, max_length=48)


class CitedSlot(_Strict):
    evidence: str = Field(min_length=1, max_length=4096)
    occurrence: int = Field(ge=1)
    polarity: Polarity
    modality: Modality
    attribution: _Index | None


class FieldReference(CitedSlot):
    owner: _Index
    slot: _FieldIndex
    target: _Index


class FieldValue(CitedSlot):
    owner: _Index
    slot: _FieldIndex
    value: _LiteralText
    value_occurrence: int = Field(ge=1)
    normalized: _LiteralText | int | bool | None


class PopulationReply(_Strict):
    references: list[FieldReference] = Field(max_length=48)
    values: list[FieldValue] = Field(max_length=48)


class DiscoveredParticipant(_Strict):
    quote: str = Field(min_length=1, max_length=1024)
    occurrence: int = Field(ge=1)
    role: str = Field(min_length=1, max_length=160)
    label: str | None = Field(min_length=1, max_length=160)


class DiscoveredProposition(_Strict):
    evidence: str = Field(min_length=1, max_length=4096)
    occurrence: int = Field(ge=1)
    participants: list[DiscoveredParticipant] = Field(min_length=1, max_length=16)


class ParticipantDiscoveryReply(_Strict):
    propositions: list[DiscoveredProposition] = Field(max_length=24)


class ContextualTypingDecision(_Strict):
    index: int = Field(ge=1, le=16)
    choice: int | None = Field(ge=1, le=512)
    evidence: str | None = Field(min_length=1, max_length=4096)
    occurrence: int | None = Field(ge=1)


class ContextualTypingReply(_Strict):
    decisions: list[ContextualTypingDecision] = Field(min_length=1, max_length=16)


class ScalarSlot(CitedSlot):
    field: _Name
    value: str = Field(min_length=1, max_length=1024)
    value_occurrence: int = Field(ge=1)


class FlatProperty(ScalarSlot):
    subject: _Index


class FlatGraph(_Strict):
    mentions: list[CatalogueMention] = Field(max_length=64)
    relationships: list[Link] = Field(max_length=48)
    properties: list[FlatProperty] = Field(max_length=48)


class SelectedCitation(_Strict):
    index: int = Field(ge=1, le=48)
    evidence: str = Field(min_length=1, max_length=4096)
    occurrence: int = Field(ge=1)
    anchor: str = Field(min_length=1, max_length=4096)


class CitationReply(_Strict):
    citations: list[SelectedCitation] = Field(max_length=48)


class SituationRole(CitedSlot):
    participant: _Index
    predicate: _Name
    reverse: bool


class Situation(_Strict):
    focus: _Index
    roles: list[SituationRole] = Field(max_length=48)
    properties: list[ScalarSlot] = Field(max_length=48)


class SituationGraph(_Strict):
    mentions: list[CatalogueMention] = Field(max_length=64)
    situations: list[Situation] = Field(max_length=48)


def relationship_contract(stage: str) -> RegisteredPromptContract:
    refs = {
        "cite": ("relationship_citations:v1", CitationReply),
        "with_history": ("prior_graph_extraction:v1", FlatGraph),
        "syntax": ("syntax_flat_graph:v1", FlatGraph),
        "populate": ("schema_population:v1", PopulationReply),
        "participant_discovery": ("participant_discovery:v1", ParticipantDiscoveryReply),
        "contextual_typing": ("contextual_typing:v1", ContextualTypingReply),
        "vocabulary": ("domain_vocabulary:v1", Vocabulary),
        "flat": ("direct_flat_graph:v1", FlatGraph),
        "joint": ("direct_situations:v1", SituationGraph),
        "catalogue": ("mention_catalogue:v1", CatalogueReply),
        "links": ("catalogue_relationships:v1", LinkReply),
        "guided": ("guided_relationships:v1", LinkReply),
        "refine": ("semantic_refinement:v1", Normalization),
        "types": ("mention_typing:v1", TypeReply),
        "classify": ("cited_mention_types:v1", CitedTypes),
        "describe": ("described_mention_types:v1", DescribedTypes),
        "frames": ("proposition_frames:v1", FrameReply),
        "project": ("proposition_links:v1", ProjectionReply),
    }
    if stage not in refs:
        raise ValueError("unsupported relationship stage")
    ref, model = refs[stage]
    return PromptRegistry().load(ref, owner=PromptOwner.STANZA_ONLY_LUNA_TRANSPORT, output_model=model)


def _check_positions(rows: object, *ordinals: str) -> int:
    # JSON Schema allows integral floats. Slot and occurrence numbers must be strict integers.
    if not isinstance(rows, list):
        raise ValueError("expected indexed observation rows")
    for index, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.get("index") != index
                or any(type(row.get(key)) is not int for key in ("index", *ordinals))):
            raise ValueError("invalid observation index or occurrence")
    return len(rows)


def _check_pairs(pairs: object, count: int) -> None:
    if not isinstance(pairs, list) or len(pairs) > PAIR_LIMIT:
        raise ValueError("invalid relationship shortlist")
    seen: set[tuple[int, int]] = set()
    for pair in pairs:
        if not isinstance(pair, dict):
            raise ValueError("expected a relationship pair")
        left, right = pair.get("left"), pair.get("right")
        if (type(left) is not int or type(right) is not int or left == right
                or not 1 <= left <= count or not 1 <= right <= count):
            raise ValueError("pair requires distinct catalogue positions")
        key = (min(left, right), max(left, right))
        if key in seen:
            raise ValueError("duplicate relationship pair")
        seen.add(key)


def render_relationship(stage: str, observation: dict[str, object]) -> RenderedPrompt:
    contract = relationship_contract(stage)
    variables: dict[str, object] = {"observation": observation}
    policy = contract.runtime_registration.visibility_policy
    if redact_variables(variables=variables, policy=contract.redaction,
                        forbidden_input_fields=set(policy.forbidden_input_fields)) != variables:
        raise ValueError("observation changes under prompt sanitization")
    rendered = PromptRenderer().render(contract=contract, variables=variables)
    if _decode(rendered.user) != observation:
        raise ValueError("rendered observation changed")
    if stage == "contextual_typing":
        _check_positions(observation["mentions"], "occurrence")
        classes = observation["classes"]
        if not isinstance(classes, list):
            raise ValueError("Expected an indexed class list")
        _check_positions(classes)
        names = [row["name"] for row in classes]
        if names != sorted(names) or len(names) != len({name.casefold() for name in names}):
            raise ValueError("classes must have unique sorted names")
    elif stage == "guided":
        _check_pairs(observation["pairs"], _check_positions(observation["mentions"], "occurrence"))
    elif stage == "populate":
        _check_positions(observation["mentions"], "occurrence")
        _check_positions(observation["fields"])
        # JSON Schema's date-time checker is an optional dependency.
        observed_at = observation["observed_at"]
        if not isinstance(observed_at, str) or datetime.fromisoformat(observed_at).utcoffset() is None:
            raise ValueError("observation time must include its offset")
    elif stage in ("refine", "types", *TYPE_REVIEW_STAGES):
        _check_positions(observation["entities"], "occurrence")
        if stage == "refine" or stage in TYPE_REVIEW_STAGES:
            _check_positions(observation["relationships"], "subject_occurrence", "object_occurrence")
    elif stage in ("frames", "project"):
        count = _check_positions(observation["mentions"], "occurrence")
        if stage == "project":
            for frame in FrameReply.model_validate({"frames": observation["frames"]}).frames:
                indices = {item.index for item in frame.participants}
                if len(indices) != len(frame.participants) or max(indices) > count:
                    raise ValueError("frame requires distinct catalogue positions")
    return rendered


def parse_catalogue(text: str) -> CatalogueReply:
    return CatalogueReply.model_validate(_decode(text))


def parse_links(text: str) -> LinkReply:
    return LinkReply.model_validate(_decode(text))


def parse_types(text: str) -> TypeReply:
    return TypeReply.model_validate(_decode(text))


def parse_frames(text: str) -> FrameReply:
    return FrameReply.model_validate(_decode(text))


def parse_project(text: str) -> ProjectionReply:
    return ProjectionReply.model_validate(_decode(text))
