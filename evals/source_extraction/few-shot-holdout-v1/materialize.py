"""Materialize the bilingual few-shot holdout and verify independent source spans."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
_stage = run_path(str(EVALS / "stage-isolation-v1/materialize.py"))
span = _stage["span"]
source_units = _stage["source_units"]


def prior_sources() -> tuple[set[str], set[str]]:
    corpora = (*_stage["PRIOR_CORPORA"], "stage-isolation-v1/labels.jsonl", "entity-typing-v1/labels.jsonl")
    notes = [
        json.loads(line)
        for corpus in corpora
        for line in (EVALS / corpus).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    example_paths = (*_stage["STAGE_EXAMPLES"], "luna_few_shot_examples.json")
    seen_ids = {note["id"] for note in notes if "id" in note}
    seen_units = {unit for note in notes for unit in source_units(note["text"])}
    for path in (_stage["PRODUCTION_EXAMPLES"], *(EVALS / path for path in example_paths)):
        for example in json.loads(path.read_text(encoding="utf-8")):
            seen_units.update(source_units(example["source"]))
    return seen_ids, seen_units


def render() -> bytes:
    source = json.loads((HERE / "graphs.json").read_text(encoding="utf-8"))
    if source["schema_version"] != 1 or len(source["graphs"]) != 8:
        raise ValueError("few-shot holdout v1 requires eight bilingual graph pairs")
    seen_ids, seen_units = prior_sources()
    rows = []
    for graph in source["graphs"]:
        members = graph["entities"]
        member_ids = {member["id"] for member in members}
        if not members or not all(member_ids) or len(member_ids) != len(members):
            raise ValueError(f"invalid entity IDs: {graph['id']}")
        if set(graph["notes"]) != {"en", "es"}:
            raise ValueError(f"graph requires English and Spanish notes: {graph['id']}")
        edges = graph["relationships"]
        for language in ("en", "es"):
            note = graph["notes"][language]
            note_id = f"{graph['id']}-{language}"
            text = note["text"]
            units = source_units(text)
            if note_id in seen_ids or not units or not seen_units.isdisjoint(units):
                raise ValueError(f"invalid or reused ID, source, or sentence: {note_id}")
            seen_ids.add(note_id)
            seen_units.update(units)
            if set(note["mentions"]) != member_ids or len(note["evidence"]) != len(edges):
                raise ValueError(f"incomplete annotations: {note_id}")

            entities = [{**member, "mention": span(text, note["mentions"][member["id"]])} for member in members]
            by_id = {member["id"]: member["mention"] for member in entities}
            if len({(mark["start"], mark["end"]) for mark in by_id.values()}) != len(entities):
                raise ValueError(f"multiple mentions of one occurrence: {note_id}")
            relationships = []
            for edge, evidence in zip(edges, note["evidence"], strict=True):
                if not isinstance(evidence, str):
                    raise TypeError(f"relationship evidence requires a unique verbatim quote: {note_id}")
                citation = span(text, evidence)
                refs = [edge["subject_id"], edge["object_id"]]
                if edge.get("attributed_to_id") is not None:
                    refs.append(edge["attributed_to_id"])
                for ref in refs:
                    mention = by_id.get(ref)
                    if mention is None or not citation["start"] <= mention["start"] < mention["end"] <= citation["end"]:
                        raise ValueError(f"citation omits participant {ref!r}: {note_id}")
                relationships.append({**edge, "evidence": citation})
            rows.append({
                "id": note_id, "split": "holdout", "language": language, "text": text,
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
