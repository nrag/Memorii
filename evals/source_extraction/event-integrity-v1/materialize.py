"""Verify and materialize the frozen event-integrity evaluation splits."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
TRAINING_SOURCE = EVALS / "coordinated-extraction-holdout-v1/labels.jsonl"
TRAINING_SOURCE_SHA256 = "c62b4aafe9307293ca882d14f385a3575ae753f55d645c01728f11fda1493002"
RELATIONSHIP_TRAINING = HERE / "relationship-demonstrations.training.json"
PAIRS_PER_SPLIT = 8
LANGUAGES = ("en", "es")
PRIOR_LABELS = (
    "few-shot-holdout-v1/labels.jsonl",
    "prompt-quality-holdout-v1/labels.jsonl",
    "relationship-closure-holdout-v1/labels.jsonl",
)
_prior = run_path(str(EVALS / "few-shot-holdout-v1/materialize.py"))
span = _prior["span"]
source_units = _prior["source_units"]


def _verify_pairs(rows: list[dict], split: str) -> set[str]:
    languages_by_group: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        group, separator, language = row["id"].rpartition("-")
        if not group or not separator or language not in LANGUAGES or row["language"] != language:
            raise ValueError(f"invalid bilingual note ID: {row['id']}")
        group_languages = languages_by_group[group]
        if language in group_languages or row["split"] != split:
            raise ValueError(f"duplicate language or wrong split: {row['id']}")
        group_languages.add(language)
    if len(languages_by_group) != PAIRS_PER_SPLIT or any(
        languages != set(LANGUAGES) for languages in languages_by_group.values()
    ):
        raise ValueError(f"{split} requires {PAIRS_PER_SPLIT} complete bilingual pairs")
    return set(languages_by_group)


def _training_rows() -> list[dict]:
    source = TRAINING_SOURCE.read_bytes()
    if sha256(source).hexdigest() != TRAINING_SOURCE_SHA256:
        raise ValueError("the previously exposed training source has changed")
    return [dict(json.loads(line), split="training") for line in source.splitlines()]


def _fresh_rows(split: str, seen_ids: set[str], seen_units: set[str]) -> list[dict]:
    data = json.loads((HERE / f"{split}.graphs.json").read_bytes())
    if data["schema_version"] != 1 or len(data["graphs"]) != PAIRS_PER_SPLIT:
        raise ValueError(f"{split} requires schema v1 and {PAIRS_PER_SPLIT} scenario graphs")
    rows = []
    for graph in data["graphs"]:
        members = graph["entities"]
        edges = graph["relationships"]
        member_ids = {entity["id"] for entity in members}
        if not member_ids or not all(member_ids) or len(member_ids) != len(members):
            raise ValueError(f"invalid entity IDs: {graph['id']}")
        if set(graph["notes"]) != set(LANGUAGES):
            raise ValueError(f"scenario requires English and Spanish: {graph['id']}")
        for language in LANGUAGES:
            note = graph["notes"][language]
            note_id = f"{graph['id']}-{language}"
            source = note["text"]
            units = source_units(source)
            if note_id in seen_ids or not units or not units.isdisjoint(seen_units):
                raise ValueError(f"duplicate note or source sentence: {note_id}")
            seen_ids.add(note_id)
            seen_units.update(units)
            if set(note["mentions"]) != member_ids or len(note["evidence"]) != len(edges):
                raise ValueError(f"incomplete graph: {note_id}")
            entities = [{**entity, "mention": span(source, note["mentions"][entity["id"]])} for entity in members]
            mentions = {entity["id"]: entity["mention"] for entity in entities}
            if len({(mention["start"], mention["end"]) for mention in mentions.values()}) != len(entities):
                raise ValueError(f"multiple entities select the same source occurrence: {note_id}")
            relationships = []
            for edge, evidence in zip(edges, note["evidence"], strict=True):
                if not isinstance(evidence, str):
                    raise ValueError(f"citation must be a unique literal span: {note_id}")
                citation = span(source, evidence)
                participants = [edge["subject_id"], edge["object_id"]]
                if edge.get("attributed_to_id") is not None:
                    participants.append(edge["attributed_to_id"])
                elif edge.get("commitment") == "quoted":
                    raise ValueError(f"quoted relationship requires attribution: {note_id}")
                for participant in participants:
                    mention = mentions[participant]
                    if not citation["start"] <= mention["start"] < mention["end"] <= citation["end"]:
                        raise ValueError(f"citation omits participant {participant!r}: {note_id}")
                relationships.append({**edge, "evidence": citation})
            rows.append({"id": note_id, "split": split, "language": language, "text": source,
                         "expected": {"entities": entities, "relationships": relationships}})
    return rows


def render() -> dict[str, bytes]:
    training = _training_rows()
    seen_groups = _verify_pairs(training, "training")
    seen_ids, seen_units = _prior["prior_sources"]()
    previous_rows = training + [
        json.loads(line) for path in PRIOR_LABELS for line in (EVALS / path).read_bytes().splitlines()
    ]
    for row in previous_rows:
        seen_ids.add(row["id"])
        seen_units.update(source_units(row["text"]))
    demonstrations = json.loads(RELATIONSHIP_TRAINING.read_bytes())
    for entry in demonstrations:
        if entry["split"] != "training":
            raise ValueError("relationship demonstrations must belong to training")
        seen_units.update(source_units(entry["source"]))

    splits = {"training": training}
    for split in ("validation", "test"):
        rows = _fresh_rows(split, seen_ids, seen_units)
        groups = _verify_pairs(rows, split)
        if not groups.isdisjoint(seen_groups):
            raise ValueError(f"a scenario appears in more than one split: {split}")
        seen_groups.update(groups)
        splits[split] = rows
    return {
        split: "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode("utf-8")
        for split, rows in splits.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for split, rendered in render().items():
        output = HERE / f"{split}.labels.jsonl"
        if args.check:
            if output.read_bytes() != rendered:
                raise ValueError(f"saved labels differ from annotations: {split}")
        else:
            output.write_bytes(rendered)
        print(f"{split}: {len(rendered.splitlines())} notes, SHA-256 {sha256(rendered).hexdigest()}")


if __name__ == "__main__":
    main()
