"""Freeze bilingual relationship and event-reference labels as exact source spans."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "few-shot-holdout-v1"
_prior = run_path(str(PRIOR / "materialize.py"))
span = _prior["span"]
source_units = _prior["source_units"]


def render() -> bytes:
    source = json.loads((HERE / "graphs.json").read_bytes())
    if source["schema_version"] != 1 or len(source["graphs"]) != 8:
        raise ValueError("relationship closure v1 requires eight bilingual graph pairs")
    seen_ids, seen_units = _prior["prior_sources"]()
    for prior in (PRIOR, HERE.parent / "prompt-quality-holdout-v1"):
        for line in (prior / "labels.jsonl").read_bytes().splitlines():
            note = json.loads(line)
            seen_ids.add(note["id"])
            seen_units.update(source_units(note["text"]))

    rows = []
    for graph in source["graphs"]:
        members = graph["entities"]
        edges = graph["relationships"]
        member_ids = {member["id"] for member in members}
        if not members or not all(member_ids) or len(member_ids) != len(members):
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
            by_id = {member["id"]: member["mention"] for member in entities}
            if len({(mark["start"], mark["end"]) for mark in by_id.values()}) != len(entities):
                raise ValueError(f"multiple entities select the same occurrence: {note_id}")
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
                    mention = by_id[ref]
                    if not citation["start"] <= mention["start"] < mention["end"] <= citation["end"]:
                        raise ValueError(f"citation omits participant {ref!r}: {note_id}")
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
