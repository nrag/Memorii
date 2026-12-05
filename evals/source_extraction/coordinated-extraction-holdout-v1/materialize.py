"""Verify and materialize the coordinated extraction holdout."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
_prior = run_path(str(EVALS / "few-shot-holdout-v1/materialize.py"))
span = _prior["span"]
source_units = _prior["source_units"]


def render() -> bytes:
    data = json.loads((HERE / "graphs.json").read_bytes())
    if data["schema_version"] != 1 or len(data["graphs"]) != 8:
        raise ValueError("coordinated extraction v1 requires eight bilingual graph pairs")
    seen_ids, seen_units = _prior["prior_sources"]()
    for corpus in ("few-shot-holdout-v1", "prompt-quality-holdout-v1", "relationship-closure-holdout-v1"):
        for line in (EVALS / corpus / "labels.jsonl").read_bytes().splitlines():
            note = json.loads(line)
            seen_ids.add(note["id"])
            seen_units.update(source_units(note["text"]))

    rows = []
    for graph in data["graphs"]:
        members = graph["entities"]
        edges = graph["relationships"]
        member_ids = {member["id"] for member in members}
        if not all(member_ids) or len(member_ids) != len(members) or not member_ids:
            raise ValueError(f"invalid entity IDs: {graph['id']}")
        if set(graph["notes"]) != {"en", "es"}:
            raise ValueError(f"graph requires English and Spanish notes: {graph['id']}")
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
            mentions = {member["id"]: member["mention"] for member in entities}
            if len({(mark["start"], mark["end"]) for mark in mentions.values()}) != len(entities):
                raise ValueError(f"multiple entities select the same source occurrence: {note_id}")

            relationships = []
            for edge, quote in zip(edges, note["evidence"], strict=True):
                if not isinstance(quote, str):
                    raise ValueError(f"relationship evidence requires a unique verbatim quote: {note_id}")
                citation = span(text, quote)
                refs = [edge["subject_id"], edge["object_id"]]
                if "attributed_to_id" in edge:
                    refs.append(edge["attributed_to_id"])
                elif edge.get("commitment") == "quoted":
                    raise ValueError(f"quoted relationship needs a speaker: {note_id}")
                for ref in refs:
                    mark = mentions[ref]
                    if not citation["start"] <= mark["start"] < mark["end"] <= citation["end"]:
                        raise ValueError(f"citation omits {ref!r}: {note_id}")
                relationships.append({**edge, "evidence": citation})
            rows.append({"id": note_id, "split": "holdout", "language": language, "text": text,
                         "expected": {"entities": entities, "relationships": relationships}})
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode("utf-8")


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
