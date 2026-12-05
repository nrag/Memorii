"""Materialize and verify exact spans for the isolated Luna stage corpus."""

from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
PRODUCTION_EXAMPLES = EVALS.parent.parent / (
    "memorii/memorii/core/semantic_ingestion/resources/luna_open_examples.v1.json"
)
PRIOR_CORPORA = (
    "labels.jsonl", "challenge-v1/labels.jsonl", "workflow-comparison-v1/labels.jsonl", "english.jsonl", "spanish.jsonl",
)
STAGE_EXAMPLES = (
    "luna_workflow_prompts/mentions.json", "luna_workflow_prompts/assertions.json",
    "luna_isolation_prompts/mentions.json", "luna_isolation_prompts/assertions.json",
)
span = run_path(str(EVALS / "challenge-v1/materialize.py"))["span"]


def source_units(source: str) -> set[str]:
    sentences = re.split(r'(?<=[.!?])["»”]?\s+', source)
    units = (" ".join(part.casefold().split()).strip(' .!?"«»“”') for part in (source, *sentences))
    return {unit for unit in units if unit}


def render() -> bytes:
    source = json.loads((HERE / "graphs.json").read_text(encoding="utf-8"))
    if source["schema_version"] != 1 or len(source["graphs"]) != 6:
        raise ValueError("stage isolation v1 requires six graph pairs")

    prior_notes = [
        json.loads(line)
        for path in PRIOR_CORPORA
        for line in (EVALS / path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    seen_ids = {note["id"] for note in prior_notes if "id" in note}
    seen_units = {unit for note in prior_notes for unit in source_units(note["text"])}
    for path in (PRODUCTION_EXAMPLES, *(EVALS / path for path in STAGE_EXAMPLES)):
        for example in json.loads(path.read_text(encoding="utf-8")):
            seen_units.update(source_units(example["source"]))

    rows = []
    for graph in source["graphs"]:
        members = graph["entities"]
        member_ids = {member["id"] for member in members}
        if not members or not all(member_ids) or len(member_ids) != len(members):
            raise ValueError(f"invalid entity IDs: {graph['id']}")
        if set(graph["notes"]) != {"en", "es"}:
            raise ValueError(f"graph requires an English and a Spanish note: {graph['id']}")

        for language in ("en", "es"):
            note = graph["notes"][language]
            note_id = f"{graph['id']}-{language}"
            text = note["text"]
            units = source_units(text)
            if note_id in seen_ids or not units or not seen_units.isdisjoint(units):
                raise ValueError(f"invalid or reused note ID, source, or sentence: {note_id}")
            seen_ids.add(note_id)
            seen_units.update(units)

            edges = graph["relationships"]
            if set(note["mentions"]) != member_ids or len(note["evidence"]) != len(edges):
                raise ValueError(f"incomplete annotations: {note_id}")
            entities = [{**member, "mention": span(text, note["mentions"][member["id"]])} for member in members]
            by_id = {member["id"]: member["mention"] for member in entities}
            if len({(mark["start"], mark["end"]) for mark in by_id.values()}) != len(entities):
                raise ValueError(f"multiple entities select the same exact occurrence: {note_id}")
            relationships = []
            for edge, evidence in zip(edges, note["evidence"], strict=True):
                if not isinstance(evidence, str):
                    raise ValueError(f"relationship evidence requires a unique verbatim quote: {note_id}")
                citation = span(text, evidence)
                refs = [edge["subject_id"], edge["object_id"]]
                if edge.get("attributed_to_id") is not None:
                    refs.append(edge["attributed_to_id"])
                elif edge.get("commitment") == "quoted":
                    raise ValueError(f"quoted relationship needs a speaker: {note_id}")
                for ref in refs:
                    participant = by_id.get(ref)
                    if participant is None or not (
                        citation["start"] <= participant["start"] < participant["end"] <= citation["end"]
                    ):
                        raise ValueError(f"citation omits participant {ref!r}: {note_id}")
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
