"""Measure terminology mismatches after extraction. Similarity is never equivalence proof."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
)
from memorii.core.semantic_ingestion.relationship_evidence import bounds

from .offline_schema import Similarity, Vocabulary, _key


def word_similarity(assets: Path, pack: dict) -> Similarity:
    """Use only the checked local word table from the selected syntax pack."""
    from stanza.models.common.pretrain import Pretrain

    entry, = [e for e in pack["assets"] if "/pretrain/" in e["relative_path"]]
    path = (assets / entry["relative_path"]).resolve(strict=True)
    if not path.is_relative_to(assets.resolve()) or sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError("Mismatched local word table")
    model = Pretrain(str(path))
    vocab, table = model.vocab, model.emb

    @lru_cache(maxsize=4096)
    def vector(term: str):
        words = _key(term).split("_")
        if not all(word.isalpha() and word in vocab for word in words):
            return None
        rows = table[[vocab.unit2id(w) for w in words]]
        return rows.mean(dim=0)

    @lru_cache(maxsize=16384)
    def cosine(a: str, b: str) -> float | None:
        x, y = vector(a), vector(b)
        if x is None or y is None:
            return None
        score = float(x.dot(y) / (x.norm() * y.norm()))
        return round(score, 5) if math.isfinite(score) else None

    return cosine


def coverage(labels: dict, inventories: dict[str, Vocabulary]) -> dict:
    totals = Counter()
    for row in labels["messages"]:
        prior = inventories[row["id"]]
        types = {key[1] for key in prior if key[0] in ("class", "head")}
        roles = {key[1] for key in prior if key[0] == "predicate"}
        for item in row["expected"]["entities"]:
            totals["entities"] += 1
            totals["available_types"] += item["type"].casefold() in types
        for item in row["expected"]["relationships"]:
            totals["relationships"] += 1
            totals["available_predicates"] += item["predicate"].casefold() in roles
    return dict(totals)


def _kind(expected: str, actual: str, score: float | None) -> str:
    if _key(expected) == _key(actual):
        return "separators"
    if score is not None and score >= 0.70:
        return "semantic_neighbor"
    return "unresolved"


def _diffs(source: str, label: dict, scored: dict, view: ExtractionResult, similarity: Similarity) -> list[dict]:
    """Audit only exact ordered pairs from the frozen strict scorer, preserving statement force."""
    changes = []
    for entity in scored["entities"]:
        if entity["verdict"] != "wrong_or_missing_type":
            continue
        expected = entity["expected_type"]
        for actual in entity["actual_types"]:
            score = similarity(expected, actual)
            changes.append({"source": source, "member": entity["id"], "kind": "entity",
                            "quote": entity["mention"]["text"], "expected": expected, "actual": actual,
                            "cosine": score, "category": _kind(expected, actual, score)})

    refs: dict[EntityReference, set[tuple[int, int]]] = defaultdict(set)
    for mention in view.entities:
        if mention.reference:
            refs[mention.reference].add(bounds(mention.span))
    spans = {e["id"]: (e["mention"]["start"], e["mention"]["end"]) for e in label["expected"]["entities"]}
    for i, (edge, check) in enumerate(zip(label["expected"]["relationships"], scored["relationships"], strict=True)):
        if check["verdict"] != "semantics_differ":
            continue
        left, right = spans[edge["subject_id"]], spans[edge["object_id"]]
        origin = spans.get(edge.get("attributed_to_id"))
        for link in view.relationships:
            if (not isinstance(link.object, EntityReference) or left not in refs[link.subject]
                    or right not in refs[link.object] or link.span.start > min(left[0], right[0])
                    or link.span.end < max(left[1], right[1])):
                continue
            flags = {
                "polarity": edge.get("polarity", "positive") != link.polarity,
                "modality": edge.get("commitment", "asserted") != link.modality,
                "attribution": origin != (bounds(link.attribution_span) if link.attribution_span else None),
            }
            expected, actual = edge["predicate"], link.predicate
            score = similarity(expected, actual)
            changes.append({"source": source, "kind": "relationship", "row": i, "member": link.member_id,
                            "expected": expected, "actual": actual, "cosine": score, "quote": link.span.quote,
                            "conflicts": [k for k in flags if flags[k]],
                            "category": "force_or_attribution" if any(flags.values()) else _kind(expected, actual, score)})
    return changes


def audit(labels: dict, scores: dict, views: dict[str, ExtractionResult], similarity: Similarity) -> dict:
    rows = [review for label in labels["messages"]
            for review in _diffs(label["id"], label, scores[label["id"]], views[label["id"]], similarity)]
    return {"pairs": {kind: dict(Counter(r["category"] for r in rows if r["kind"] == kind))
                      for kind in ("entity", "relationship")}, "rows": rows}


def citation_audit(labels: dict, evidence: dict[str, list[dict]]) -> dict:
    """Report matching endpoint coordinates separately from strict predicate or citation correctness."""
    counts = Counter()
    for label in labels["messages"]:
        key = label["id"]
        spans = {e["id"]: (e["mention"]["start"], e["mention"]["end"]) for e in label["expected"]["entities"]}
        edges = defaultdict(set)
        for edge in label["expected"]["relationships"]:
            coordinates = (spans[edge["subject_id"]], spans[edge["object_id"]])
            if "attributed_to_id" in edge:
                coordinates += (spans[edge["attributed_to_id"]],)
            proof = edge["evidence"]
            edges[coordinates].add((proof["start"], proof["end"]))
        for row in evidence[key]:
            matches = edges[tuple(row["operands"])]
            counts[row["group"] + "_available"] += bool(matches)
            if row["window"] is None:
                continue
            counts[row["group"] + "_same_endpoints"] += bool(matches)
            counts[row["group"] + "_same_offsets"] += row["window"] in matches
    return dict(counts)
