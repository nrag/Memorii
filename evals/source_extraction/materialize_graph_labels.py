"""Project graph-first annotations onto exact spans in the authored notes."""

import argparse
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, PositiveInt
from structured import Entity, EntityType, Graph, LabeledNote, Relationship, SourceSpan


CORPUS = Path(__file__).parent
LanguageCode = Literal["en", "es"]


class EntitySeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: EntityType
    concept: str
    state: Literal["planned", "completed"] | None = None


class EdgeSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    predicate: str
    subject_id: str
    object_id: str


class GraphSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    family: str
    intent: str
    entities: list[EntitySeed]
    relationships: list[EdgeSeed]


class QuotedOccurrence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote: str
    occurrence: PositiveInt


class Realization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    graph_id: str
    language: LanguageCode
    text: str
    mentions: dict[str, str | QuotedOccurrence]
    evidence: list[str]


def source_span(text: str, annotation: str | QuotedOccurrence) -> SourceSpan:
    quote = annotation if isinstance(annotation, str) else annotation.quote
    matches = tuple(re.finditer(re.escape(quote), text))
    if not quote.strip() or not matches:
        raise ValueError(f"Missing verbatim source quote: {quote!r}")
    if isinstance(annotation, str):
        if len(matches) != 1:
            raise ValueError(f"Ambiguous source quote needs an explicit occurrence: {quote!r}")
        match = matches[0]
    else:
        if annotation.occurrence > len(matches):
            raise ValueError(f"Missing source occurrence {annotation.occurrence} of {quote!r}")
        match = matches[annotation.occurrence - 1]
    return SourceSpan(text=quote, start=match.start(), end=match.end())


def materialize(seed: GraphSeed, note: Realization) -> LabeledNote:
    entity_ids = {entity.id for entity in seed.entities}
    if len(entity_ids) != len(seed.entities) or note.mentions.keys() != entity_ids:
        raise ValueError(f"Every seed entity needs exactly one mention: {seed.id} [{note.language}]")
    if len(note.evidence) != len(seed.relationships):
        raise ValueError(f"Every seed relationship needs exactly one citation: {seed.id} [{note.language}]")
    graph = Graph(
        entities=[
            Entity(id=entity.id, type=entity.type, state=entity.state, mention=source_span(note.text, note.mentions[entity.id]))
            for entity in seed.entities
        ],
        relationships=[
            Relationship(
                predicate=edge.predicate, subject_id=edge.subject_id, object_id=edge.object_id,
                evidence=source_span(note.text, quote),
            )
            for edge, quote in zip(seed.relationships, note.evidence, strict=True)
        ],
    )
    return LabeledNote(id=f"{seed.id}-{note.language}", split="validation", language=note.language, text=note.text, expected=graph)


def render_corpus(folder: Path) -> str:
    seeds = [GraphSeed.model_validate_json(line) for line in (folder / "graphs.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(seeds) != 25 or len({seed.id for seed in seeds}) != 25:
        raise ValueError("Expected 25 unique graph seeds")
    realizations: dict[tuple[str, str], Realization] = {}
    for filename, language in (("english.jsonl", "en"), ("spanish.jsonl", "es")):
        for line in (folder / filename).read_text(encoding="utf-8").splitlines():
            note = Realization.model_validate_json(line)
            key = (note.graph_id, note.language)
            if note.language != language or key in realizations:
                raise ValueError(f"Duplicate or wrong-language realization: {key}")
            realizations[key] = note
    pairs = [(seed.id, language) for seed in seeds for language in ("en", "es")]
    if realizations.keys() != set(pairs) or len({note.text for note in realizations.values()}) != 50:
        raise ValueError("Expected one distinct English and Spanish note for each seed")
    output = []
    for seed in seeds:
        for language in ("en", "es"):
            try:
                label = materialize(seed, realizations[(seed.id, language)])
            except ValueError as exc:
                raise ValueError(f"Could not label {seed.id} [{language}]: {exc}") from exc
            output.append(label.model_dump_json(exclude_none=True))
    return "\n".join(output) + "\n"


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Check the saved labels against the graph and prose inputs")
    args = cli.parse_args()
    rendered = render_corpus(CORPUS)
    if args.check:
        if rendered != (CORPUS / "labels.jsonl").read_text(encoding="utf-8"):
            cli.error("Saved labels differ from the authored inputs")
        print("Verified 50 labels for 25 paired graphs")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
