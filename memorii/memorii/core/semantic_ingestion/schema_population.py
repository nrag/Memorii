"""Fill a caller-supplied schema against known mentions. No persistence or automatic qualification."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .belief_entity_contracts import SourceMessage, SourceSpan
from .context_prompts import _decode
from .context_review import _label
from .grounded_candidates import validate_source
from .relationship_candidates import Discovery
from .relationship_evidence import contains, literal_span
from .relationship_prompts import (
    CatalogueMention,
    FieldValue,
    FlatGraph,
    Link,
    LinkReply,
    PopulationReply,
)
from .situation_extraction import SituationExtractor

Scalar = Literal["text", "integer", "boolean", "date", "date_time", "local_time", "checklist"]


class ObjectSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    references: dict[str, list[str]] = Field(max_length=512)
    values: dict[str, Scalar] = Field(max_length=512)


class BusinessSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    objects: dict[str, ObjectSchema] = Field(min_length=1, max_length=512)

    @classmethod
    def parse(cls, data: str) -> BusinessSchema:
        schema = cls.model_validate(_decode(data))
        for name, obj in schema.objects.items():
            _label(name)
            names = [*obj.references, *obj.values]
            for key in names:
                _label(key)
            if len(set(key.casefold() for key in names)) != len(names):
                raise ValueError("Ambiguous field name")
            for targets in obj.references.values():
                if (not targets or len(set(targets)) != len(targets)
                        or any(target not in schema.objects for target in targets)):
                    raise ValueError("Reference needs distinct, declared target types")
        if len({name.casefold() for name in schema.objects}) != len(schema.objects):
            raise ValueError("Ambiguous schema type")
        return schema


@dataclass(frozen=True)
class Slot:
    owner_type: str
    name: str
    targets: tuple[str, ...]
    scalar: Scalar | None


@dataclass(frozen=True)
class ScalarProposal:
    owner: int
    field: str
    value: SourceSpan
    normalized: str | int | bool | None
    evidence: SourceSpan
    modality: str
    polarity: str
    attribution: int | None


@dataclass(frozen=True)
class Population:
    discovery: Discovery
    properties: tuple[ScalarProposal, ...]
    rejections: tuple[str, ...]
    proposed_references: int
    proposed_values: int


def _valid_value(kind: Scalar, value: str | int | bool | None) -> bool:
    if value is None:
        return True
    if kind == "integer":
        return type(value) is int
    if kind == "boolean":
        return type(value) is bool
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        return False
    try:
        if kind == "date":
            return date.fromisoformat(value).isoformat() == value
        if kind == "date_time":
            return "T" in value and datetime.fromisoformat(value).utcoffset() is not None
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class SchemaPopulation:
    message: SourceMessage
    mentions: tuple[CatalogueMention, ...]
    fields: tuple[Slot, ...]

    @classmethod
    def prepare(cls, message: SourceMessage, mentions: tuple[CatalogueMention, ...],
                schema: BusinessSchema) -> SchemaPopulation:
        # A type carries its full set of fields, even when no target occurs in this message.
        owners = {m.label for m in mentions}
        if not owners or not owners.issubset(schema.objects):
            raise ValueError("All occurrences require a declared type")
        fields = []
        for owner, obj in sorted(schema.objects.items()):
            if owner in owners:
                for name in sorted([*obj.references, *obj.values]):
                    fields.append(Slot(owner, name, tuple(obj.references.get(name, ())), obj.values.get(name)))
        if len(fields) > 512:
            raise ValueError("Too many applicable fields")
        trial = cls(message, mentions, tuple(fields))
        trial._empty()
        return trial

    def _empty(self) -> Discovery:
        empty = FlatGraph(mentions=list(self.mentions), relationships=[], properties=[])
        graph = SituationExtractor("Schema population", False).bind(self.message, empty.model_dump_json())
        if graph.rejected or graph.positions != tuple(range(1, len(self.mentions) + 1)):
            raise ValueError("Supplied occurrences must bind uniquely and in order")
        return graph.discovery

    def observation(self) -> dict[str, object]:
        return {
            "source_text": self.message.text,
            "observed_at": self.message.observed_at.isoformat(),
            "mentions": [dict(index=i, **m.model_dump()) for i, m in enumerate(self.mentions, 1)],
            "fields": [{"index": i, "owner_type": s.owner_type, "name": s.name,
                        "targets": list(s.targets), "scalar": s.scalar} for i, s in enumerate(self.fields, 1)],
        }

    def _slot(self, owner: int, slot: int) -> Slot | None:
        if owner > len(self.mentions) or slot > len(self.fields):
            return None
        definition = self.fields[slot - 1]
        return definition if self.mentions[owner - 1].label == definition.owner_type else None

    def _property(self, row: FieldValue, spans: tuple[SourceSpan, ...]) -> ScalarProposal | str:
        definition = self._slot(row.owner, row.slot)
        if definition is None or definition.scalar is None:
            return "invalid_field"
        if not _valid_value(definition.scalar, row.normalized):
            return "invalid_scalar"
        proof = literal_span(self.message.text, row.evidence, row.occurrence)
        value = literal_span(self.message.text, row.value, row.value_occurrence)
        if not proof or not value or not contains(proof, value):
            return "unbound_value"
        if not contains(proof, spans[row.owner - 1]):
            return "owner_outside_claim"
        if row.attribution and (row.attribution > len(spans) or not contains(proof, spans[row.attribution - 1])):
            return "speaker_outside_claim"
        return ScalarProposal(row.owner, definition.name, value, row.normalized, proof,
                              row.modality, row.polarity, row.attribution)

    def bind(self, response: str) -> Population:
        answer = PopulationReply.model_validate(_decode(response))
        catalogue = self._empty().catalogue
        rejected: list[str] = []
        links = []
        for i, item in enumerate(answer.references, 1):
            field = self._slot(item.owner, item.slot)
            if (field is None or item.target > len(self.mentions)
                    or self.mentions[item.target - 1].label not in field.targets):
                rejected.append(f"reference/{i}/invalid_field_or_target")
                continue
            links.append(Link(subject=item.owner, object=item.target, predicate=field.name,
                              evidence=item.evidence, occurrence=item.occurrence, polarity=item.polarity,
                              modality=item.modality, attribution=item.attribution))
        discovery = catalogue.bind(LinkReply(relationships=links))
        validate_source(self.message, discovery.combined)
        spans = tuple(slot.span for slot in catalogue.slots)
        values: list[ScalarProposal] = []
        seen = set()
        for i, row in enumerate(answer.values, 1):
            prop = self._property(row, spans)
            if isinstance(prop, str):
                rejected.append(f"value/{i}/{prop}")
                continue
            key = (prop.owner, prop.field, prop.value.start, prop.value.end, prop.modality,
                   prop.polarity, prop.attribution)
            if key in seen:
                rejected.append(f"value/{i}/duplicate_value")
                continue
            seen.add(key)
            values.append(prop)
        return Population(discovery, tuple(values), tuple(rejected), len(answer.references), len(answer.values))
