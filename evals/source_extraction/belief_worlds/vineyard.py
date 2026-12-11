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
from memorii.core.semantic_ingestion.belief_entity_source_evidence import BOOKING_DELIVERY_TIME

from .catalog import Delivery, IncidentRequest, RuntimeBundle
from .conversation_forms import (
    BOOKING_ISSUER_NAMESPACE,
    CURRENT_BOOKING_REVISION,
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
from .opening_fact_evidence import (
    STAFFING_PREDICATES,
    matches_staffing_identity,
    matches_staffing_time,
    matches_staffing_value,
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


def _matches_fact(
    fact: dict, row: dict, reference: dict, entities: dict[str, dict], keys: dict[str, str],
    messages: dict[str, SourceMessage], scope: str,
) -> bool:
    entity = entities.get(row["subject_id"], {})
    if fact["predicate"] in STAFFING_PREDICATES:
        return (
            matches_staffing_value(fact, row, entity, scope)
            and _matches_fact_source(fact, row, reference, messages, exact_staffing=True)
        )
    typed = _FACT_PREDICATES.get(fact["predicate"])
    if fact["predicate"] == "scheduled delivery" and row["predicate"] == BOOKING_DELIVERY_TIME:
        if entity.get("issuer_namespace") != BOOKING_ISSUER_NAMESPACE:
            return False
        typed = (BOOKING_DELIVERY_TIME, "datetime")
    if typed is None or (row["predicate"], row["object"].get("kind")) != typed:
        return False
    if (entity.get("key") != keys[fact["subject"]] or row["scope"] != scope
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


def _matches_fact_source(
    fact: dict, row: dict, reference: dict, messages: dict[str, SourceMessage], *, exact_staffing: bool = False,
) -> bool:
    for evidence in row["evidence"]:
        message = messages.get(evidence["source_id"])
        span = evidence["span"]
        if (message is None or span is None or message.digest != evidence["digest"]
                or message.revision != evidence["revision"] or message.scope != evidence["scope"]
                or message.actor_id != evidence["actor_id"] or message.source_class != evidence["source_class"]
                or evidence["basis"] != "direct" or evidence["stance"] != "supporting"
                or (message.origin.model_dump(mode="json") if message.origin else None) != evidence["origin"]
                or not 0 <= span["start"] < span["end"] <= len(message.text)
                or message.text[span["start"]:span["end"]] != span["quote"]):
            continue
        for label in fact["evidence"]:
            expected_citation = reference["evidence"][label]
            if expected_citation["source"] != message.source_id or expected_citation.get("field", "text") != "text":
                continue
            if exact_staffing:
                if (span["quote"] == expected_citation["quote"] and message.text.count(span["quote"]) == 1
                        and evidence["basis"] == "direct" and evidence["stance"] == "supporting"
                        and message.origin is not None and message.origin.occurrence_id == message.source_id
                        and matches_staffing_time(row, message.observed_at)):
                    return True
            elif expected_citation["quote"] in span["quote"] or span["quote"] in expected_citation["quote"]:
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


def _revision_value(row: dict, booking: str, revision: str, scheduled: str) -> bool:
    prefix = f"{booking} revision "
    if not revision.startswith(prefix) or not revision[len(prefix):].isdecimal():
        return False
    endpoint = row["object"]
    if endpoint["kind"] != "versioned_datetime":
        return False
    return (
        endpoint["value"]["revision"] == int(revision[len(prefix):])
        and datetime.fromisoformat(endpoint["value"]["value"]) == datetime.fromisoformat(scheduled)
    )


def _current_pointer(row: dict, when: datetime) -> bool:
    interval = row["interval"]
    return (
        row["lifecycle"] == "active" and interval["precision"] == "timestamp" and interval["start"] is not None
        and datetime.fromisoformat(interval["start"]) <= when
        and (interval["end"] is None or when < datetime.fromisoformat(interval["end"]))
    )


def _pointer_identity(row: dict) -> tuple[str, str, str]:
    return row["subject_id"], row["slot_anchor_id"], row["version_id"]


def _booking_transitions(reference: dict, opening: dict, messages: dict[str, SourceMessage], scope: str) -> dict:
    graph = opening["graph"]
    known = {row["id"]: row["name"] for row in reference["nodes"]}
    scheduled = {row["subject"]: row for row in reference["facts"] if row["predicate"] == "scheduled delivery"}
    active_effects = [effect for step in opening["trace"] for effect in step["admitted"]
                      if effect["proposition"]["slot"] == CURRENT_BOOKING_REVISION]
    entities = {row["entity_id"]: row for row in graph["entities"]}
    when = datetime.fromisoformat(reference["cut"]["as_of"])
    expected = [row for row in reference["relationships"] if row["predicate"] == "has current revision"]
    checked = []
    proven_pointers = set()
    for current in expected:
        booking, successor = known[current["from"]], known[current["to"]]
        prior_links = [row for row in reference["relationships"]
                       if row["predicate"] == "supersedes" and row["from"] == current["to"]]
        if len(prior_links) != 1:
            raise ValueError("A booking transition requires one independently labeled predecessor")
        old_key = prior_links[0]["to"]
        previous = known[old_key]
        before, after = scheduled[old_key], scheduled[current["to"]]
        subject_ids = {identity for identity, row in entities.items()
                       if row.get("issuer_namespace") == BOOKING_ISSUER_NAMESPACE and row["key"] == booking}
        related = [effect for effect in active_effects if set((effect["proposition"]["subject_id"],
                   effect["proposition"]["slot_anchor_id"])) & subject_ids]
        additions = [effect["proposition"] for effect in related if effect["disposition"] == "add"]
        corrections = [effect for effect in related if effect["disposition"] == "correct"]
        current_rows = [row for row in graph["propositions"] if {row["subject_id"], row["slot_anchor_id"]} & subject_ids
                        and row["slot"] == CURRENT_BOOKING_REVISION and _current_pointer(row, when)]
        correct, prior, active = (None, None, None)
        if len(additions) == len(corrections) == len(current_rows) == 1:
            correct, prior, active = corrections[0], additions[0], current_rows[0]
        matched = (
            len(subject_ids) == 1 and correct is not None and correct["predecessor"] == prior and correct["proposition"] == active
            and all(row["scope"] == scope and row["predicate"] == CURRENT_BOOKING_REVISION
                    and row["subject_id"] in subject_ids and row["slot_anchor_id"] == row["subject_id"]
                    and row["slot_value"] == row["object"]
                    and (row["polarity"], row["modality"], row["status"]) == ("positive", "asserted", "supported")
                    for row in (prior, active))
            and _revision_value(prior, booking, previous, before["value"])
            and _revision_value(active, booking, successor, after["value"])
            and _matches_fact_source(before, prior, reference, messages)
            and _matches_fact_source(after, active, reference, messages)
            and {**prior, "lifecycle": "superseded", "lifecycle_end": active["lifecycle_start"]} in graph["history"]
        )
        if matched:
            proven_pointers.add(_pointer_identity(active))
        checked.append({
            "booking": booking, "expected_current": successor, "expected_predecessor": previous,
            "status": "matched_transition" if matched else "missing_or_incorrect_transition",
            "expected_current_time": after["value"], "expected_previous_time": before["value"],
            "predecessor_version": prior["version_id"] if prior else None,
            "current_version": active["version_id"] if active else None,
        })

    unexpected_corrections = [effect["proposition"]["version_id"] for effect in active_effects
                              if effect["disposition"] == "correct"
                              and _pointer_identity(effect["proposition"]) not in proven_pointers]
    return {"expected_transitions": checked, "unexpected_corrections": unexpected_corrections}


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
    entities = {row["entity_id"]: row for row in graph["entities"]}
    names = {identifier: row["key"] for identifier, row in entities.items()}
    expected_nodes = {row["id"]: _reference_key(row) for row in reference["nodes"]}
    messages = {item.locator: item.message for item in bundle.deliveries[:bundle.opening_count]}
    card_relations = [row for row in graph["propositions"] if row["predicate"] == RELEASE_CARD]
    card_pairs = {
        (names.get(row["subject_id"]), names.get(row["object"].get("entity_id")))
        for row in card_relations
    }
    matched_nodes = [
        row for row in reference["nodes"]
        if expected_nodes[row["id"]] in names.values()
        or any(matches_staffing_identity(entity, row["id"]) for entity in entities.values())
    ]
    matched_relations = [
        row for row in reference["relationships"]
        if row["predicate"] == "records the replacement-latch check for"
        and (expected_nodes[row["to"]], expected_nodes[row["from"]]) in card_pairs
    ]
    fact_links = [
        (fact, row) for fact in reference["facts"] for row in retained_claims
        if _matches_fact(fact, row, reference, entities, expected_nodes, messages, bundle.scope)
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
    scalar_claims = [row for row in retained_claims if row not in relation_claims and row["slot"] != CURRENT_BOOKING_REVISION]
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
        "booking_revisions": _booking_transitions(reference, opening, messages, bundle.scope),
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
