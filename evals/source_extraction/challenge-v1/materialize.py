"""Materialize the graph-first challenge examples with exact source spans."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).parent


def span(text: str, annotation: str | dict) -> dict:
    quote = annotation if isinstance(annotation, str) else annotation["quote"]
    matches = tuple(re.finditer(re.escape(quote), text))
    if not quote or not matches:
        raise ValueError(f"missing source quote: {quote!r}")
    if isinstance(annotation, str):
        if len(matches) != 1:
            raise ValueError(f"ambiguous source quote: {quote!r}")
        match = matches[0]
    else:
        occurrence = annotation["occurrence"]
        if not isinstance(occurrence, int) or not 1 <= occurrence <= len(matches):
            raise ValueError(f"invalid source occurrence: {annotation!r}")
        match = matches[occurrence - 1]
    return {"text": quote, "start": match.start(), "end": match.end()}


def render() -> str:
    source = json.loads((HERE / "graphs.json").read_text(encoding="utf-8"))
    if source["schema_version"] != 1:
        raise ValueError("unknown challenge version")
    rows, seen = [], set()
    for graph in source["graphs"]:
        graph_id = graph["id"]
        entities = graph["entities"]
        entity_ids = {entity["id"] for entity in entities}
        if graph_id in seen or len(entity_ids) != len(entities) or not all(entity_ids):
            raise ValueError(f"duplicate graph or entity ID: {graph_id}")
        seen.add(graph_id)
        if set(graph["notes"]) != {"en", "es"}:
            raise ValueError(f"graph needs both languages: {graph_id}")
        for language in ("en", "es"):
            note = graph["notes"][language]
            text = note["text"]
            if set(note["mentions"]) != entity_ids or len(note["evidence"]) != len(graph["relationships"]):
                raise ValueError(f"incomplete annotations: {graph_id} [{language}]")
            labeled_entities = [{**entity, "mention": span(text, note["mentions"][entity["id"]])}
                                for entity in entities]
            by_id = {entity["id"]: entity for entity in labeled_entities}
            relationships = []
            for edge, evidence in zip(graph["relationships"], note["evidence"]):
                evidence_span = span(text, evidence)
                for key in ("subject_id", "object_id"):
                    endpoint = by_id[edge[key]]["mention"]
                    if not evidence_span["start"] <= endpoint["start"] < endpoint["end"] <= evidence_span["end"]:
                        raise ValueError(f"citation omits endpoint: {graph_id} [{language}]")
                relationships.append({**edge, "evidence": evidence_span})
            rows.append({"id": f"{graph_id}-{language}", "split": "development", "language": language,
                         "text": text, "expected": {"entities": labeled_entities, "relationships": relationships}})
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = render()
    output = HERE / "labels.jsonl"
    if args.check:
        if output.read_text(encoding="utf-8") != rendered:
            raise ValueError("saved labels differ from graph-first annotations")
        print(f"Verified {len(rendered.splitlines())} challenge notes")
    else:
        output.write_text(rendered, encoding="utf-8")
        print(f"Wrote {len(rendered.splitlines())} challenge notes")


if __name__ == "__main__":
    main()
