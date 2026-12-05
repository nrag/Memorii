"""Score saved prototype and direct Luna results with the same exact graph scorer."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1, verify_stanza_only_candidate
from stanza_runtime_class_evals import (
    ScoredGraph, candidate_graph, labeled_graph, load_corpus, score_graphs, scored_graph_exact,
)


def _index(rows, notes):
    by_id = {row["id"]: row for row in rows}
    if len(rows) != len(notes) or len(by_id) != len(notes) or any(
        by_id.get(note["id"], {}).get("language") != note["language"] for note in notes
    ):
        raise ValueError("The saved run and corpus must contain exactly the same note IDs and languages")
    return by_id


def _prototype_graph(row, source: str) -> ScoredGraph:
    graph = row["graph"]
    entities = {entity["id"]: entity["mention"] for entity in graph["entities"]}
    if len(entities) != len(graph["entities"]):
        raise ValueError(f"Duplicate prototype entity ID in {row['id']}")
    spans = [*entities.values(), *(edge["evidence"] for edge in graph["relationships"])]
    if any(not 0 <= s["start"] < s["end"] <= len(source) or source[s["start"]:s["end"]] != s["text"] for s in spans):
        raise ValueError(f"Prototype graph does not match source text in {row['id']}")
    for edge in graph["relationships"]:
        citation = edge["evidence"]
        for reference in ("subject_id", "object_id"):
            mention = entities[edge[reference]]
            if not citation["start"] <= mention["start"] < mention["end"] <= citation["end"]:
                raise ValueError(f"Prototype citation omits a relationship participant in {row['id']}")
    return labeled_graph(graph)


def _compare_case(expected: ScoredGraph, actual: ScoredGraph, *, rejected: bool, available: bool):
    counts = score_graphs(expected, actual)
    # The original prototype emits affirmative edges only. This projection
    # isolates the effect of scope without changing the exact graph result.
    affirmed = replace(actual, edges={edge for edge in actual.edges if edge[5:9] == ("positive", "asserted", None, None)})
    expected_directions = {edge[:9] for edge in expected.edges}
    actual_directions = {edge[:9] for edge in actual.edges}
    exact_citation_directions = {edge[:9] for edge in expected.edges & actual.edges}
    directed_extra = actual_directions - expected_directions
    affirmed_extra = {edge[:9] for edge in affirmed.edges} - expected_directions
    return {
        **counts,
        "scored_graph_exact": available and not rejected and scored_graph_exact(counts),
        "affirmative_projection_exact": available and not rejected and scored_graph_exact(score_graphs(expected, affirmed)),
        "missing_entities": len(expected.entities - actual.entities),
        "extra_entities": len(actual.entities - expected.entities),
        "missing_directed_edges": len(expected_directions - actual_directions),
        "extra_directed_edges": len(directed_extra),
        "extra_affirmative_directed_edges": len(affirmed_extra),
        "directed_matches_without_exact_citation": len((expected_directions & actual_directions) - exact_citation_directions),
        "missing_states": len(expected.states - actual.states),
        "extra_states": len(actual.states - expected.states),
        "rejected_output": rejected,
        "available": available,
    }


def compare(notes, digest, *, prototype_rows, direct_report):
    """Use the same graph keys, exactness rules, and rejection gate for both runs."""
    if not direct_report.get("complete") or direct_report.get("corpus_sha256") != digest:
        raise ValueError("The direct report must cover the entire selected corpus")
    prototype = _index(prototype_rows, notes)
    direct = _index(direct_report["cases"], notes)
    cases = []
    summary = {run: {group: Counter() for group in ("all", "en", "es")} for run in ("prototype", "direct")}
    for note in notes:
        identifier, language = note["id"], note["language"]
        reference = labeled_graph(note["expected"])
        historic, current = prototype[identifier], direct[identifier]
        candidate = StanzaOnlyCandidateV1.model_validate_json(json.dumps(current["candidate"])) if current["candidate"] else None
        if candidate is not None:
            source = note["text"]
            if (candidate.source_id != identifier or candidate.language != language or candidate.origin != "luna"
                    or (candidate.source_start, candidate.source_end) != (0, len(source))
                    or candidate.rejected_members != tuple(current["binding_rejected_members"])
                    or not verify_stanza_only_candidate(candidate=candidate, source_text=source)):
                raise ValueError(f"Direct candidate does not match source evidence and report in {identifier}")
        prototype_available = "graph" in historic and "error" not in historic
        assessments = {
            "prototype": _compare_case(reference, _prototype_graph(historic, note["text"]) if prototype_available
                                       else ScoredGraph(set(), set(), set()),
                                       rejected=bool(historic.get("invalid")), available=prototype_available),
            "direct": _compare_case(reference, candidate_graph(candidate), available=candidate is not None,
                                    rejected=bool(current["transport_rejected_members"] or current["binding_rejected_members"])),
        }
        for run, assessment in assessments.items():
            for group in ("all", language):
                summary[run][group].update(assessment)
                summary[run][group]["notes"] += 1
                summary[run][group].update({f"notes_with_{key}": 1 for key in (
                    "missing_entities", "extra_entities", "missing_directed_edges", "extra_directed_edges",
                    "extra_affirmative_directed_edges", "directed_matches_without_exact_citation",
                    "missing_states", "extra_states", "rejected_output",
                ) if assessment[key]})
        cases.append({"id": identifier, "language": language, **assessments})
    return {"corpus_sha256": digest, "scores": summary, "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).with_name("labels.jsonl"))
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--direct", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    notes, digest = load_corpus(args.corpus)
    prototype = [json.loads(line) for line in args.prototype.read_text(encoding="utf-8").splitlines() if line.strip()]
    direct = json.loads(args.direct.read_text(encoding="utf-8"))
    results = compare(notes, digest, prototype_rows=prototype, direct_report=direct)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(results, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
