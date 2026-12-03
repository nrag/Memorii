"""Emit and score note-local entities and relationships with exact source spans."""

import argparse
from collections import defaultdict
from dataclasses import asdict
import json
from pathlib import Path
import socket
from typing import Literal
from unittest.mock import patch

from evaluate import Counts, Example, baseline
from extract import Item, extract
from memorii.core.memory_evolution import SourceObservation, extract_source_graph
from memorii.core.memory_evolution.extraction import EnglishRuleMemoryExtractor
from memorii.domain.enums import SourceType
from pydantic import BaseModel, ConfigDict, model_validator


LABELS = Path(__file__).with_name("labels.jsonl")
EntityType = Literal["person", "project", "organization", "team", "service", "document", "event", "time_expression", "unknown"]


class InconsistentExtractionError(ValueError):
    """The extractor proposed two incompatible entities at one source span."""


class SourceSpan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    start: int
    end: int

    def check(self, source: str) -> None:
        if not 0 <= self.start < self.end <= len(source) or source[self.start:self.end] != self.text:
            raise ValueError(f"Source span does not match the note: {self}")

    def key(self) -> tuple[str, int, int]:
        return self.text, self.start, self.end


class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: EntityType
    mention: SourceSpan
    state: Literal["planned", "completed"] | None = None

    @model_validator(mode="after")
    def validate_state(self):
        if self.state is not None and self.type != "event":
            raise ValueError("Only events have a planned or completed state")
        return self


class Relationship(BaseModel):
    model_config = ConfigDict(extra="forbid")

    predicate: str
    subject_id: str
    object_id: str
    evidence: SourceSpan


class Graph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entities: list[Entity]
    relationships: list[Relationship]

    def entities_by_id(self) -> dict[str, Entity]:
        return {entity.id: entity for entity in self.entities}

    def check(self, source: str) -> None:
        entities = self.entities_by_id()
        if len(entities) != len(self.entities) or any(not identifier for identifier in entities):
            raise ValueError("Entity IDs must be nonempty and unique within the note")
        for entity in self.entities:
            entity.mention.check(source)
        for edge in self.relationships:
            if edge.subject_id not in entities or edge.object_id not in entities:
                raise ValueError(f"Relationship references a missing entity: {edge}")
            edge.evidence.check(source)
            for entity in (entities[edge.subject_id], entities[edge.object_id]):
                if not edge.evidence.start <= entity.mention.start < entity.mention.end <= edge.evidence.end:
                    raise ValueError(f"Relationship evidence must cover both endpoints: {edge}")
        if len(self.entity_keys()) != len(self.entities) or len(self.relationship_keys()) != len(self.relationships):
            raise ValueError("Duplicate entity or relationship labels")

    def entity_keys(self) -> set[tuple]:
        return {(entity.type, entity.state, entity.mention.key()) for entity in self.entities}

    def relationship_keys(self, *, exact_evidence: bool = True) -> set[tuple]:
        entities = self.entities_by_id()
        return {
            (edge.predicate, entities[edge.subject_id].mention.key(), entities[edge.object_id].mention.key())
            + ((edge.evidence.key(),) if exact_evidence else ())
            for edge in self.relationships
        }


class LabeledNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    split: Literal["development", "validation", "independent"]
    language: Literal["en", "es"]
    text: str
    expected: Graph

    @model_validator(mode="after")
    def validate_note(self):
        self.expected.check(self.text)
        return self


def locate(source: str, quote: str, start: int, end: int) -> SourceSpan | None:
    position = source.find(quote, start, end)
    if not quote or position < 0 or source.find(quote, position + 1, end) >= 0:
        return None
    return SourceSpan(text=quote, start=position, end=position + len(quote))


def to_graph(source: str, items: set[Item]) -> Graph:
    entities: dict[str, Entity] = {}
    relationships = []

    def entity(kind: EntityType, mention: SourceSpan, state=None) -> Entity:
        identifier = f"e{mention.start}-{mention.end}"
        candidate = Entity(id=identifier, type=kind, mention=mention, state=state)
        previous = entities.setdefault(identifier, candidate)
        if previous != candidate:
            raise InconsistentExtractionError(f"Conflicting entity types at {identifier} ({mention.text!r}): {previous.type} and {kind}")
        return previous

    def endpoint(mention: SourceSpan | None) -> Entity | None:
        if mention is None:
            return None
        return entities.get(f"e{mention.start}-{mention.end}")

    def relationship(predicate: str, subject: Entity, obj: Entity, evidence: SourceSpan) -> None:
        relationships.append(Relationship(predicate=predicate, subject_id=subject.id, object_id=obj.id, evidence=evidence))

    for item in sorted(items):
        if item.category == "mentions":
            kind, quote = item.values
            if mention := locate(source, quote, item.start, item.end):
                entity(kind, mention)

    for item in sorted(items):
        evidence = SourceSpan(text=source[item.start:item.end], start=item.start, end=item.end)
        if item.category == "relations":
            predicate, subject_text, object_text = item.values
            subject = endpoint(locate(source, subject_text, item.start, item.end))
            obj = endpoint(locate(source, object_text, item.start, item.end))
            if subject and obj:
                relationship(predicate, subject, obj, evidence)
        if item.category == "actions":
            state, actor_text, action_text = item.values
            actor = endpoint(locate(source, actor_text, item.start, item.end))
            if mention := locate(source, action_text, item.start, item.end):
                event = entity("event", mention, state)
                if actor:
                    predicate = "assigned_to" if state == "planned" else "performed_by"
                    relationship(predicate, event, actor, evidence)

    for item in sorted(items):
        if item.category != "times":
            continue
        role, target_text, time_text = item.values
        target_span = locate(source, target_text, 0, len(source))
        if target_span is None:
            continue
        target = endpoint(target_span)
        if role == "deadline" and target is None:
            continue
        if target is None:
            target = entity("event", target_span)
        time = entity("time_expression", SourceSpan(text=time_text, start=item.start, end=item.end))
        predicate = {"deadline": "deadline", "occurred": "occurred_at", "planned": "scheduled_for"}[role]
        start = min(target_span.start, item.start)
        end = max(target_span.end, item.end)
        relationship(predicate, target, time, SourceSpan(text=source[start:end], start=start, end=end))

    graph = Graph(entities=sorted(entities.values(), key=lambda item: item.mention.start), relationships=relationships)
    graph.check(source)
    return graph


def production(note: LabeledNote) -> Graph:
    observation = SourceObservation(source_id=note.id, source_type=SourceType.USER, text=note.text, language=note.language)
    proposal = extract_source_graph(observation)
    graph = Graph.model_validate(proposal.model_dump(include={"entities", "relationships"}))
    graph.check(note.text)
    return graph


def scores(notes: list[LabeledNote], predictions_path: Path | None = None) -> int:
    totals: dict[tuple[str, str, str], Counts] = defaultdict(Counts)
    exact_graphs: defaultdict[str, int] = defaultdict(int)
    current = EnglishRuleMemoryExtractor()
    predictions = []
    failures = []
    for note in notes:
        original = Example(note.id, note.language, note.text)
        outputs = {"existing rule path": baseline(current, original), "frozen prototype": extract(note.text, note.language)}
        graphs = {"Memorii source graph": production(note)}
        row = {"id": note.id, "language": note.language, "outputs": {}, "errors": {}}
        for method, items in outputs.items():
            try:
                actual = to_graph(note.text, items)
            except InconsistentExtractionError as exc:
                failures.append((note.id, method, str(exc)))
                row["errors"][method] = {"message": str(exc), "items": [asdict(item) for item in sorted(items)]}
                actual = Graph(entities=[], relationships=[])
            graphs[method] = actual
        for method, actual in graphs.items():
            if predictions_path and method not in row["errors"]:
                row["outputs"][method] = actual.model_dump(mode="json", exclude_none=True)
            if method not in row["errors"] and (
                actual.entity_keys() == note.expected.entity_keys()
                and actual.relationship_keys() == note.expected.relationship_keys()
            ):
                exact_graphs[method] += 1
            totals[(note.split, method, "entities")].add(note.expected.entity_keys(), actual.entity_keys())
            totals[(note.split, method, "relationships")].add(note.expected.relationship_keys(), actual.relationship_keys())
            totals[(note.split, method, "relationships without exact citation")].add(
                note.expected.relationship_keys(exact_evidence=False), actual.relationship_keys(exact_evidence=False),
            )
        if predictions_path:
            predictions.append(json.dumps(row, ensure_ascii=False) + "\n")
    if predictions_path:
        predictions_path.write_text("".join(predictions), encoding="utf-8")
    print(f"Notes: {len(notes)}")
    for (split, method, category), counts in sorted(totals.items()):
        print(f"{split} | {method} | {category} | {counts.describe()}")
    for method in sorted({key[1] for key in totals}):
        print(f"{method} | exact graphs: {exact_graphs[method]}/{len(notes)}")
    for identifier, method, reason in failures:
        print(f"Invalid graph | {identifier} | {method} | {reason}")
    return sum(method != "frozen prototype" for _, method, _ in failures)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--labels", type=Path, default=LABELS)
    cli.add_argument("--predictions", type=Path, help="Write each extraction path's actual graphs as JSONL")
    cli.add_argument("--case", help="Print the Memorii source graph for a labeled note")
    cli.add_argument("--text", help="Extract structured output from a new note")
    cli.add_argument("--language", choices=("en", "es"))
    args = cli.parse_args()
    if args.predictions and (args.text is not None or args.case or args.predictions.resolve() == args.labels.resolve()):
        cli.error("Use --predictions with a corpus run and a path separate from the labels")
    if args.text is not None:
        if args.case or not args.language:
            cli.error("Use --text with --language and without --case")
        with patch.object(socket.socket, "connect", side_effect=AssertionError("Offline extraction attempted to connect")):
            note = LabeledNote(id="interactive", split="validation", language=args.language, text=args.text, expected=Graph(entities=[], relationships=[]))
            print(production(note).model_dump_json(exclude_none=True, indent=2))
        return
    notes = [LabeledNote.model_validate_json(line) for line in args.labels.read_text(encoding="utf-8").splitlines()]
    if not notes or len({note.id for note in notes}) != len(notes):
        cli.error("Supply a nonempty set of labeled notes with unique IDs")
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Offline extraction attempted to connect")):
        if args.case:
            note = next((note for note in notes if note.id == args.case), None)
            if not note:
                cli.error(f"Unknown case: {args.case}")
            print(production(note).model_dump_json(exclude_none=True, indent=2))
        else:
            if scores(notes, args.predictions):
                raise SystemExit(1)


if __name__ == "__main__":
    main()
