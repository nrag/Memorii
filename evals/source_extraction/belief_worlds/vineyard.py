"""Vineyard's English decision cut and independent message branches."""

from __future__ import annotations

import json
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    SourceMessage,
)

from .catalog import Delivery, IncidentRequest, RuntimeBundle
from .conversation_forms import (
    DISPATCH_BOOKING,
    EQUIPMENT_DESCRIPTION,
    SCHEDULED_DELIVERY,
    UNLOADED_AT,
)
from .equipment_records import (
    LATCH_MATCHED,
    RELEASE_CARD,
    RELEASE_RECORD,
    RELEASE_SIGNED,
    SERVICE_RECORD,
)

WORLD = "vineyard"
SCOPE = "north-spur"

# Fixture-supplied source metadata. This registry has no extraction rules.
_ACTORS = {
    "Rosa Martinez": ("rosa", "staff"),
    "Linh Vale · North Spur": ("linh-nv-14", "staff"),
    "Ellis Crowe": ("ellis", "staff"),
    "Mo Bell": ("mo", "staff"),
    "Hadi Rahman": ("hadi", "staff"),
    "Elena Ruiz · Fern Wash Cellars receiving": ("elena", "customer"),
    "Linh Vale · Kitt Shed accounts": ("linh-st-33", "supplier"),
    "Kitt Shed service desk": ("kitt-service", "supplier"),
}
SERVICE_ACTORS = ("kitt-service",)
RELEASE_ACTORS = ("ellis",)
_RECORD_CHANNELS = {
    ("Dispatch board · signed booking record", "rosa"): DISPATCH_BOOKING,
    ("Dispatch board · signed correction", "rosa"): DISPATCH_BOOKING,
    ("Supplier service ticket", "kitt-service"): SERVICE_RECORD,
    ("McMinnville equipment job card", "ellis"): RELEASE_RECORD,
}


def _deliver(row: dict, prefix: dict[str, SourceMessage]) -> Delivery:
    actor, source_class = _ACTORS[row["speaker"]]
    source_class = _RECORD_CHANNELS.get((row["channel"], actor), source_class)
    source_id = row["id"]
    text = row["text"]
    observed_at = datetime.fromisoformat(row["at"])
    if source_id in prefix or prefix and observed_at < next(reversed(prefix.values())).observed_at:
        raise ValueError("Vineyard deliveries need unique identifiers and an ordered clock")
    if upstream := row.get("forwarded_from"):
        original = prefix.get(upstream)
        if (
            original is None or original.origin is None or original.origin.occurrence_id != upstream
            or original.actor_id == actor or original.text not in text
        ):
            raise ValueError("Vineyard forward must contain its visible original")
        origin = original.origin
    else:
        origin = AttestedOrigin(
            origin_id=f"observation:{source_id}", occurrence_id=source_id,
            actor_id=actor, source_class=source_class,
        )
    message = SourceMessage(
        source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(), text=text,
        observed_at=observed_at, scope=SCOPE, language="en", timezone="America/Los_Angeles",
        actor_id=actor, source_class=source_class, origin=origin,
    )
    prefix[source_id] = message
    return Delivery(source_id, message)


def load_vineyard(root: Path) -> tuple[RuntimeBundle, Delivery]:
    folder = root / "world_drafts"
    world = json.loads((folder / "vineyard_equipment_depot.json").read_bytes())
    branch = json.loads((folder / "vineyard_release_branch.json").read_bytes())
    sources = {}
    deliveries = tuple(_deliver(row, sources) for chapter in world["chapters"] for row in chapter["messages"])
    question = deliveries[-1]
    if question.locator != "fern-wash-release-question" or deliveries[-2].locator != "release-status":
        raise ValueError("Vineyard must end with the release-status record and incident question")
    prefix = {item.locator: item.message for item in deliveries[:-1]}
    release = _deliver(branch, prefix)
    if release.message.observed_at != question.message.observed_at or release.message.actor_id != "ellis":
        raise ValueError("Vineyard release alternative must share the cut and come from Ellis")
    return RuntimeBundle(
        WORLD, SCOPE, "en", deliveries, len(deliveries) - 1,
        IncidentRequest("fern-wash-clearance", question.locator, question.message.text),
        tuple(actor for actor, kind in _ACTORS.values() if kind == "staff"), ("rosa",), (), (), (), 0,
    ), release


_FACT_PREDICATES = {
    "equipment description": (EQUIPMENT_DESCRIPTION, "label"),
    "scheduled delivery": (SCHEDULED_DELIVERY, "datetime"),
}
_COUNT_WORDS = {word: str(number) for number, word in enumerate(
    ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
)}


def _reference_key(node: dict) -> str:
    return node["name"].rsplit(" · ", 1)[-1]


def _description(value: str) -> str:
    return re.sub(r"^([a-z]+)(?=-[a-z])", lambda m: _COUNT_WORDS.get(m[1], m[1]), value.casefold())


def _matches_fact(fact: dict, row: dict, reference: dict, names: dict[str, str],
                  keys: dict[str, str], messages: dict[str, SourceMessage]) -> bool:
    typed = _FACT_PREDICATES.get(fact["predicate"])
    if typed is None or (row["predicate"], row["object"].get("kind")) != typed:
        return False
    if (names.get(row["subject_id"]) != keys[fact["subject"]]
            or (row["polarity"], row["modality"], row["status"]) != ("positive", "asserted", "supported")):
        return False
    actual, expected = row["object"]["value"], fact["value"]
    if typed[1] == "datetime":
        if datetime.fromisoformat(actual) != datetime.fromisoformat(expected):
            return False
    elif row["predicate"] == EQUIPMENT_DESCRIPTION:
        if _description(actual) != _description(expected):
            return False
    elif actual != expected:
        return False
    return _matches_fact_source(fact, row, reference, messages)


def _matches_fact_source(fact: dict, row: dict, reference: dict, messages: dict[str, SourceMessage]) -> bool:
    for evidence in row["evidence"]:
        message = messages.get(evidence["source_id"])
        span = evidence["span"]
        if (message is None or span is None or message.digest != evidence["digest"]
                or message.revision != evidence["revision"] or message.scope != evidence["scope"]
                or message.actor_id != evidence["actor_id"] or message.source_class != evidence["source_class"]
                or (message.origin.model_dump(mode="json") if message.origin else None) != evidence["origin"]
                or not 0 <= span["start"] < span["end"] <= len(message.text)
                or message.text[span["start"]:span["end"]] != span["quote"]):
            continue
        for label in fact["evidence"]:
            expected_citation = reference["evidence"][label]
            if (expected_citation["source"] == message.source_id and expected_citation.get("field", "text") == "text"
                    and (expected_citation["quote"] in span["quote"] or span["quote"] in expected_citation["quote"])):
                return True
    return False


def _matches_unloading_observation(fact: dict, row: dict, reference: dict, names: dict[str, str],
                                    keys: dict[str, str], messages: dict[str, SourceMessage]) -> bool:
    return (
        fact["predicate"] == "delivery result"
        and row["predicate"] == UNLOADED_AT and row["object"].get("kind") == "label"
        and names.get(row["subject_id"]) == keys[fact["subject"]]
        and (row["polarity"], row["modality"], row["status"]) == ("positive", "asserted", "supported")
        and fact["value"].startswith(f"Unloaded at {row['object']['value']} on ")
        and _matches_fact_source(fact, row, reference, messages)
    )


def compare_vineyard(
    reference: dict, bundle: RuntimeBundle, opening: dict, branches: dict,
) -> dict:
    """Grade definite absences and branch effects without equating mentions with graph matches."""
    cut = reference["cut"]
    if (
        cut["after_source"] != bundle.deliveries[bundle.opening_count - 1].locator
        or cut["before_source"] != bundle.request.trigger_delivery
        or datetime.fromisoformat(cut["as_of"]) != bundle.deliveries[-1].message.observed_at
        or opening["cursor"] != bundle.opening_count
    ):
        raise ValueError("Vineyard reference and learned graph have different knowledge cuts")
    if any(row["prefix_sha256"] != opening["prefix_sha256"] for row in branches.values()):
        raise ValueError("Vineyard comparison requires a shared branch prefix")

    graph = opening["graph"]
    retained_claims = graph["propositions"] or graph["history"]
    names = {row["entity_id"]: row["key"] for row in graph["entities"]}
    expected_nodes = {row["id"]: _reference_key(row) for row in reference["nodes"]}
    messages = {item.locator: item.message for item in bundle.deliveries[:bundle.opening_count]}
    card_relations = [row for row in graph["propositions"] if row["predicate"] == RELEASE_CARD]
    card_pairs = {
        (names.get(row["subject_id"]), names.get(row["object"].get("entity_id")))
        for row in card_relations
    }
    matched_nodes = [row for row in reference["nodes"] if expected_nodes[row["id"]] in names.values()]
    matched_relations = [
        row for row in reference["relationships"]
        if row["predicate"] == "records the replacement-latch check for"
        and (expected_nodes[row["to"]], expected_nodes[row["from"]]) in card_pairs
    ]
    fact_links = [
        (fact, row) for fact in reference["facts"] for row in retained_claims
        if _matches_fact(fact, row, reference, names, expected_nodes, messages)
    ]
    partial_facts = [
        row for row in retained_claims if any(
            _matches_unloading_observation(fact, row, reference, names, expected_nodes, messages)
            for fact in reference["facts"]
        )
    ]
    matched_facts = [fact for fact in reference["facts"] if any(fact == hit for hit, _ in fact_links)]
    reviewed = {"nodes": matched_nodes, "relationships": matched_relations, "facts": matched_facts, "beliefs": []}
    relation_claims = [row for row in retained_claims if row["object"]["kind"] in {"canonical", "local"}]
    scalar_claims = [row for row in retained_claims if row not in relation_claims]
    groups = {
        "nodes": graph["entities"],
        "relationships": relation_claims,
        "facts": scalar_claims,
        "beliefs": retained_claims or graph["disputes"],
    }
    comparisons = {}
    for group, actual in groups.items():
        expected = reference[group]
        aligned_only = (
            not actual or group == "nodes" and len(actual) == len(matched_nodes)
            or group == "relationships" and len(actual) == len(card_relations) == len(matched_relations)
            or group == "facts" and all(row in partial_facts or any(row == hit for _, hit in fact_links) for row in actual)
        )
        comparisons[group] = {
            "expected": len(expected),
            "matched": len(reviewed[group]) if aligned_only or group == "facts" else None,
            "missing": len(expected) - len(reviewed[group]) if aligned_only else None,
            "matched_records": reviewed[group],
            "missing_records": [row for row in expected if row not in reviewed[group]] if aligned_only else [],
            "status": "compared" if aligned_only else "needs_adjudication",
        }
    comparisons["facts"]["adjudication_candidates"] = [
        row for row in scalar_claims if row not in partial_facts and not any(row == hit for _, hit in fact_links)
    ]
    comparisons["facts"]["partial_observations"] = partial_facts
    question = branches["question"]["graph_changed"]
    signed = branches["signed_release"]
    signed_graph = signed["graph"]
    added = [row for row in signed_graph["propositions"] if row not in graph["propositions"]]
    release_source = signed["trace"]["source"]
    release_pairs = {(expected_nodes[row["to"]], expected_nodes[row["from"]]) for row in matched_relations}
    signed_effect = (
        len(added) == 2
        and {row["predicate"] for row in added} == {LATCH_MATCHED, RELEASE_SIGNED}
        and len(release_pairs) == 1
        and all(item in signed_graph["propositions"] for item in graph["propositions"])
        and all(signed_graph[key] == graph[key] for key in ("entities", "history", "disputes"))
        and release_source["actor_id"] in RELEASE_ACTORS
        and all(
            (names.get(row["subject_id"]), names.get(row["object"].get("entity_id"))) in release_pairs
            and row["polarity"] == "positive" and row["modality"] == "asserted"
            and row["status"] == "supported" and row["scope"] == bundle.scope
            and len(row["evidence"]) == 1
            and all(row["evidence"][0][key] == release_source[key]
                    for key in ("scope", "source_id", "revision", "digest", "actor_id", "origin"))
            and row["evidence"][0]["source_class"] == RELEASE_RECORD
            and (span := row["evidence"][0]["span"]) is not None
            and (span["start"], span["end"]) == (0, len(span["quote"]))
            and sha256(span["quote"].encode("utf-8")).hexdigest() == release_source["digest"]
            for row in added
        )
    )
    return {
        "opening": comparisons,
        "unknown_checks": {
            "expected": len(reference["unknowns"]),
            "status": "no_retained_claims_to_violate" if not any(graph.values()) else "needs_adjudication",
        },
        "question": {"expected": "no graph change", "status": "unexpected_change" if question else "no_write"},
        "signed_release": {
            "expected": "record the fitted-latch match and signed release for E-41 only",
            "status": "matched_release_effect" if signed_effect else
            "unexpected_release_effect" if signed["graph_changed"] else "missing_release_effect",
        },
    }
