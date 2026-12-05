"""Materialize and verify the bilingual workflow comparison labels."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
FEWSHOTS = EVALS.parent.parent / (
    "memorii/memorii/core/semantic_ingestion/resources/luna_open_examples.v1.json"
)
span = run_path(str(EVALS / "challenge-v1/materialize.py"))["span"]


def source_key(text: str) -> str:
    return " ".join(text.casefold().split())


def render() -> bytes:
    source = json.loads((HERE / "graphs.json").read_text(encoding="utf-8"))
    if source["schema_version"] != 1:
        raise ValueError("unknown workflow comparison corpus version")
    if len(source["graphs"]) != 8:
        raise ValueError("workflow comparison v1 requires eight graph pairs")

    prior_notes = [
        json.loads(line)
        for path in ("labels.jsonl", "challenge-v1/labels.jsonl", "english.jsonl", "spanish.jsonl")
        for line in (EVALS / path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    prior_ids = {note["id"] for note in prior_notes if "id" in note}
    prior_sources = {source_key(note["text"]) for note in prior_notes}
    prior_sources.update(
        source_key(example["source"]) for example in json.loads(FEWSHOTS.read_text(encoding="utf-8"))
    )

    rows = []
    for graph in source["graphs"]:
        members = graph["entities"]
        entity_ids = {member["id"] for member in members}
        if not all(entity_ids) or len(entity_ids) != len(members):
            raise ValueError(f"invalid entity IDs: {graph['id']}")
        if set(graph["notes"]) != {"en", "es"}:
            raise ValueError(f"graph requires an English and a Spanish note: {graph['id']}")

        for language in ("en", "es"):
            note = graph["notes"][language]
            note_id = f"{graph['id']}-{language}"
            text = note["text"]
            key = source_key(text)
            if note_id in prior_ids or not key or key in prior_sources:
                raise ValueError(f"invalid or reused note ID or text: {note_id}")
            prior_ids.add(note_id)
            prior_sources.add(key)

            if set(note["mentions"]) != entity_ids or len(note["evidence"]) != len(graph["relationships"]):
                raise ValueError(f"incomplete annotations: {note_id}")
            entities = [
                {**member, "mention": span(text, note["mentions"][member["id"]])} for member in members
            ]
            by_id = {member["id"]: member["mention"] for member in entities}
            relationships = []
            for edge, evidence in zip(graph["relationships"], note["evidence"]):
                citation = span(text, evidence)
                participant_ids = [edge["subject_id"], edge["object_id"]]
                if edge.get("attributed_to_id") is not None:
                    participant_ids.append(edge["attributed_to_id"])
                for participant_id in participant_ids:
                    participant = by_id.get(participant_id)
                    if participant is None or not (
                        citation["start"] <= participant["start"] < participant["end"] <= citation["end"]
                    ):
                        raise ValueError(f"citation omits participant {participant_id!r}: {note_id}")
                relationships.append({**edge, "evidence": citation})
            rows.append({
                "id": note_id, "split": "development", "language": language, "text": text,
                "expected": {"entities": entities, "relationships": relationships},
            })
    return "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows
    ).encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = render()
    output = HERE / "labels.jsonl"
    if args.check:
        if output.read_bytes() != rendered:
            raise ValueError("saved labels differ from graph-first annotations")
    else:
        output.write_bytes(rendered)
    print(f"{len(rendered.splitlines())} notes, {len(rendered)} bytes, SHA-256 {sha256(rendered).hexdigest()}")


if __name__ == "__main__":
    main()
