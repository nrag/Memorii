"""Grade the direct incident replay against separate, source-bound expectations."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict

from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage, SourceReference

from .conversation_forms import CURRENT_BOOKING_REVISION
from .equipment_records import RELEASE_CARD
from .opening_fact_evidence import _same_source_overlaps


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ExpectedEvidence(_ClosedModel):
    source: str
    kind: str
    actor: str
    modality: str
    quotes: tuple[str, ...]
    roles: dict[str, str | int]


class ExpectedForward(_ClosedModel):
    delivery: str
    origin: str
    actor: str
    wrapper: str


class ExpectedRelease(_ClosedModel):
    booking_key: str
    asset_key: str
    card_key: str
    booked_party: str
    delivery_day: str
    delivery_at: str
    actor: str


class ExpectedRowEvidence(_ClosedModel):
    section: Literal["nodes", "relationships", "facts"]
    key: tuple[str, ...]
    requires: tuple[str, ...]


class IncidentExpectations(_ClosedModel):
    schema_version: Literal[1]
    corpus_sha256: str
    reference_sha256: str
    release_sha256: str
    public_roster_sha256: str
    evidence: dict[str, ExpectedEvidence]
    question_source: str
    signed_source: str
    card_source: str
    card_quotes: tuple[str, ...]
    forward: ExpectedForward
    release: ExpectedRelease
    booking_issuer_namespace: str
    retained_entities: tuple[str, ...]
    retained_facts: tuple[tuple[str, str], ...]
    row_evidence: tuple[ExpectedRowEvidence, ...]
    graph_effects: tuple[str, ...]
    release_effects: tuple[str, ...]
    deferred_unknown_subjects: tuple[str, ...]


def _ref(message: SourceMessage) -> dict:
    return SourceReference.from_message(message).model_dump(mode="json")


def _literal(span: dict, message: SourceMessage) -> bool:
    start, stop = span.get("start"), span.get("end")
    return (
        type(start) is int and type(stop) is int and 0 <= start < stop <= len(message.text)
        and span.get("quote") == message.text[start:stop]
    )


def _same_value(actual: object, expected: object, role: str) -> bool:
    if role in {"effective_at", "delivery_at", "deadline_at"} and isinstance(actual, str) and isinstance(expected, str):
        try:
            return datetime.fromisoformat(actual) == datetime.fromisoformat(expected)
        except ValueError:
            return False
    return type(actual) is type(expected) and actual == expected


def _evidence_matches(item: dict, expected: ExpectedEvidence, message: SourceMessage) -> bool:
    statement = item.get("statement") or {}
    actor = statement.get("actor") or {}
    spans = item.get("spans", [])
    origin = message.origin
    alias_qualified = expected.kind in {"badge_claim", "radio_handle_claim"}
    alias_gaps = statement.get("unresolved", [])
    return (
        (not alias_qualified or {"field": "literal", "reason": "not_independently_enrolled"} in alias_gaps)
        and message.actor_id == expected.actor and origin is not None and origin.occurrence_id == message.source_id
        and item.get("source") == _ref(message) and item.get("origin") == origin.model_dump(mode="json")
        and actor.get("scope") == message.scope and actor.get("actor_id") == expected.actor
        and bool(actor.get("issuer_namespace")) and bool(item.get("occurrence_id"))
        and statement.get("kind") == expected.kind and statement.get("modality") == expected.modality
        and all(_literal(span, message) for span in spans)
        and all(any(quote in span["quote"] for span in spans) for quote in expected.quotes)
        and all(_same_value(statement.get(role), value, role) for role, value in expected.roles.items())
    )


def _bound_ref(item: dict, message: SourceMessage, quotes: tuple[str, ...]) -> bool:
    evidence = item.get("evidence", [])
    origin = message.origin
    if origin is None or origin.occurrence_id != message.source_id:
        return False
    validated = [
        e["span"]["quote"]
        for e in evidence
        if e.get("source_id") == message.source_id and e.get("actor_id") == message.actor_id
        and e.get("revision") == message.revision and e.get("digest") == message.digest
        and e.get("scope") == message.scope and e.get("source_class") == message.source_class
        and e.get("origin") == origin.model_dump(mode="json") and e.get("stance") == "supporting"
        and e.get("basis") == "direct" and isinstance(e.get("span"), dict) and _literal(e["span"], message)
    ]
    return bool(validated) and all(any(quote in span for span in validated) for quote in quotes)



def _record_matches(row: dict, predicate: str, subject: dict, scope: str) -> bool:
    return (
        row["predicate"] == predicate and row["scope"] == scope and row["subject_id"] == subject.get("entity_id")
        and (row["polarity"], row["modality"], row["status"]) == ("positive", "asserted", "supported")
    )


def _booking_entities(graph: dict, booking: ExpectedEvidence, issuer: str) -> tuple[dict, dict]:
    subjects = [x for x in graph["entities"] if x.get("key") == booking.roles["booking_key"]
                and x.get("issuer_namespace") == issuer]
    assets = [x for x in graph["entities"] if x.get("key") == booking.roles["asset_key"]
              and x.get("issuer_namespace") is None]
    return (subjects[0] if len(subjects) == 1 else {}, assets[0] if len(assets) == 1 else {})


def _booking_effects(graph: dict, booking: ExpectedEvidence, message: SourceMessage, issuer: str) -> tuple[bool, bool]:
    subject, asset = _booking_entities(graph, booking, issuer)
    subject_rows = [r for r in graph["propositions"] if r["lifecycle"] == "active"
                    and r["subject_id"] == subject.get("entity_id")]
    assets = [row for row in subject_rows if row["predicate"] == "booking_asset"]
    times = [row for row in subject_rows if row["predicate"] == "booking_delivery_time"]
    edge = bool(subject and asset) and len(assets) == 1 and (
        _record_matches(assets[0], "booking_asset", subject, message.scope)
        and assets[0]["object"].get("entity_id") == asset["entity_id"]
        and _bound_ref(assets[0], message, (str(booking.roles["booking_key"]), str(booking.roles["asset_key"])))
    )
    time = bool(subject) and len(times) == 1 and (
        _record_matches(times[0], "booking_delivery_time", subject, message.scope)
        and times[0]["object"]["kind"] == "datetime"
        and _same_value(times[0]["object"].get("value"), booking.roles["delivery_at"], "delivery_at")
        and _bound_ref(times[0], message, booking.quotes)
    )
    return edge, time



def _preservation_checked(
    spec: IncidentExpectations, opening: dict, messages: dict[str, SourceMessage], occurrence_ids: list[str],
) -> bool:
    expected = spec.evidence["independent_booking"]
    later = spec.evidence["independent_booking_preserved"]
    original = messages[expected.source]
    subject, _ = _booking_entities(opening["graph"], expected, spec.booking_issuer_namespace)
    target = [row for row in opening["graph"]["propositions"]
              if row["predicate"] == "booking_delivery_time" and row["subject_id"] == subject.get("entity_id")]
    checks = [entry for step in opening["trace"] if step["source"] == _ref(messages[later.source])
              for entry in step["preserved_bookings"] if entry["occurrence_id"] in occurrence_ids]
    if len(target) != 1 or len(checks) != 1:
        return False
    check, = checks
    receipt = check.get("prior_receipt") or {}
    return (
        check["status"] == "verified" and check["booking_key"] == expected.roles["booking_key"]
        and check["asset_key"] == expected.roles["asset_key"] and check["booked_party"] == expected.roles["booked_party"]
        and _same_value(check["delivery_at"], expected.roles["delivery_at"], "delivery_at")
        and check["booking"] == {key: target[0][key] for key in ("proposition_id", "version_id")}
        and receipt.get("source") == _ref(original)
        and receipt.get("envelope_digest") == sha256(original.model_dump_json().encode("utf-8")).hexdigest()
    )


def _revision_checks(
    spec: IncidentExpectations, opening: dict, messages: dict[str, SourceMessage], cutoff: datetime,
) -> dict[str, bool]:
    graph = opening["graph"]
    original = spec.evidence["primary_original_booking"]
    correction = spec.evidence["primary_corrected_booking"]
    subject, _ = _booking_entities(graph, original, spec.booking_issuer_namespace)

    def rows(kind: str, expected: ExpectedEvidence, revision: int) -> list[dict]:
        return [
            row for row in graph[kind] if _record_matches(row, CURRENT_BOOKING_REVISION, subject,
                                                           messages[expected.source].scope)
            and row.get("slot_anchor_id") == subject.get("entity_id") and row.get("slot_value") == row["object"]
            and row["object"]["kind"] == "versioned_datetime" and row["object"]["value"]["revision"] == revision
            and _same_value(row["object"]["value"]["value"], expected.roles["delivery_at"], "delivery_at")
            and _bound_ref(row, messages[expected.source], expected.quotes)
        ]

    before = rows("history", original, 1)
    after = rows("propositions", correction, 2)
    history = len(before) == 1 and before[0]["lifecycle"] == "superseded" and _same_value(
        before[0].get("lifecycle_end"), messages[correction.source].observed_at.isoformat(), "effective_at",
    )
    at_cut = [
        row for row in graph["propositions"] if row["subject_id"] == subject.get("entity_id")
        and row["predicate"] == CURRENT_BOOKING_REVISION and row["lifecycle"] == "active"
        and row["interval"]["precision"] == "timestamp"
        and datetime.fromisoformat(row["interval"]["start"]) <= cutoff
        and (row["interval"]["end"] is None or cutoff < datetime.fromisoformat(row["interval"]["end"]))
    ]
    active = len(after) == 1 and at_cut == after and after[0]["interval"]["end"] is None
    lineage = history and active and sum(
        effect["disposition"] == "correct" and effect["proposition"] == after[0]
        and (effect.get("predecessor") or {}).get("version_id") == before[0]["version_id"]
        and {**effect["predecessor"], "lifecycle": "superseded", "lifecycle_end": before[0]["lifecycle_end"]} == before[0]
        for t in opening["trace"] if t["source"] == _ref(messages[correction.source]) for effect in t["admitted"]
    ) == 1
    return {"archived_revision": history, "current_revision": active, "revision_predecessor": lineage}


def _still_contains(base: list[dict], actual: list[dict]) -> bool:
    return all(base.count(row) == actual.count(row) for row in base)


def _graph_exact(left: dict, right: dict) -> bool:
    return left.keys() == right.keys() and all(
        len(left[k]) == len(right[k]) and _still_contains(left[k], right[k]) for k in left
    )


def _branch_sources(branch: dict, prefix: str, expected: SourceMessage) -> bool:
    trace = branch["trace"]
    return branch["prefix_sha256"] == prefix and trace["delivery"] == expected.source_id and trace["source"] == _ref(expected)


def _branch_evidence_exact(branch: dict, opening: dict, expected: ExpectedEvidence, message: SourceMessage) -> bool:
    prior, current = opening["evidence"], branch["evidence"]
    original_ids = {item["occurrence_id"] for item in prior}
    if len({item["occurrence_id"] for item in current}) != len(current) or not _still_contains(prior, current):
        return False
    if branch["forwarded"] != opening["forwarded"]:
        return False
    new = [item for item in current if item["occurrence_id"] not in original_ids]
    interpreted = [item for item in new if item["statement"] is not None]
    origin = message.origin
    return (
        origin is not None and len(interpreted) == 1 and _evidence_matches(interpreted[0], expected, message)
        and all(item["source"] == _ref(message) and item["origin"] == origin.model_dump(mode="json")
                and item["spans"] and all(_literal(span, message) for span in item["spans"]) for item in new)
    )


def _forward_checked(spec: ExpectedForward, opening: dict, messages: dict[str, SourceMessage]) -> bool:
    original, forwarded = messages[spec.origin], messages[spec.delivery]
    records = opening.get("forwarded", [])
    values = (forwarded.scope, forwarded.source_id, forwarded.revision, forwarded.digest)
    identifier = sha256("".join(f"{len(value)}:{value}" for value in values).encode("utf-8")).hexdigest()
    origin = {
        "origin_id": f"forwarder:{identifier}", "occurrence_id": f"forwarded:{identifier}",
        "actor_id": spec.actor, "source_class": forwarded.source_class,
    }
    original_origin = _ref(original)["origin"]
    verified_ids = {
        item["occurrence_id"] for item in opening["evidence"]
        if item["source"] == _ref(original) and item["origin"] == original_origin
        and item["spans"] and all(_literal(span, original) for span in item["spans"])
    }
    return len(records) == 1 and bool(verified_ids) and all(
        row.get("kind") == "forwarded_report" and row.get("original") == _ref(original)
        and row.get("forwarded") == _ref(forwarded) and row.get("forwarding_origin") == origin
        and row["forwarded"]["actor_id"] == spec.actor and origin != original_origin
        and set(row["original_evidence"]) == verified_ids and len(row["original_evidence"]) == len(verified_ids)
        and _literal(row.get("original_span", {}), original) and _literal(row.get("forwarded_span", {}), forwarded)
        and row["original_span"]["quote"] == row["forwarded_span"]["quote"] == original.text
        and forwarded.text[:row["forwarded_span"]["start"]].startswith(spec.wrapper)
        for row in records
    )



def _card_checked(spec: IncidentExpectations, graph: dict, message: SourceMessage) -> bool:
    def entity(key: str) -> tuple[dict, ...]:
        return tuple(row for row in graph["entities"] if row["key"] == key and row.get("issuer_namespace") is None)

    asset = entity(spec.release.asset_key)
    card = entity(spec.release.card_key)
    if len(asset) != 1 or len(card) != 1:
        return False
    linked = [
        row for row in graph["propositions"] if row["predicate"] == RELEASE_CARD and row["lifecycle"] == "active"
        and (row["subject_id"] == asset[0]["entity_id"] or row["object"].get("entity_id") == card[0]["entity_id"])
    ]
    return (
        len(linked) == 1 and _record_matches(linked[0], RELEASE_CARD, asset[0], message.scope)
        and linked[0]["object"] == {"kind": "canonical", "entity_id": card[0]["entity_id"]}
        and _bound_ref(linked[0], message, spec.card_quotes)
    )


def _release_checked(spec: IncidentExpectations, branch: dict, opening: dict, message: SourceMessage) -> bool:
    base, tail = opening["graph"], branch["graph"]
    if any(not _graph_exact({k: base[k]}, {k: tail[k]}) for k in ("entities", "history", "disputes")):
        return False
    if not _still_contains(base["propositions"], tail["propositions"]):
        return False
    extra = [row for row in tail["propositions"] if row not in base["propositions"]]
    group = branch.get("release_groups", [])
    expected = spec.release
    keys = {row["entity_id"]: row for row in tail["entities"]}
    if len(group) != 1 or len(extra) != len(spec.release_effects):
        return False
    g, = group
    return (
        g["receipt"]["source"] == _ref(message)
        and sum(row["version_id"] == g["booking"]["version_id"] and row["predicate"] == CURRENT_BOOKING_REVISION
                and row["interval"]["end"] is None for row in base["propositions"]) == 1
        and any(item["occurrence_id"] == g["evidence_id"] and item["source"] == _ref(message)
                for item in branch["evidence"])
        and g["booking_key"] == expected.booking_key and g["asset_key"] == expected.asset_key
        and g["card_key"] == expected.card_key and g["booked_party"] == expected.booked_party
        and g["delivery_day"] == expected.delivery_day
        and _same_value(g["delivery_at"], expected.delivery_at, "delivery_at")
        and {v["version_id"] for v in g["condition_versions"]} == {r["version_id"] for r in extra}
        and {r["predicate"] for r in extra} == set(spec.release_effects)
        and all(
            keys.get(row["subject_id"], {}).get("key") == expected.asset_key
            and keys.get(row["object"].get("entity_id"), {}).get("key") == expected.card_key
            and keys[row["subject_id"]].get("issuer_namespace") is None
            and keys[row["object"]["entity_id"]].get("issuer_namespace") is None
            and row["scope"] == message.scope and row["polarity"] == "positive"
            and row["modality"] == "asserted" and row["status"] == "supported"
            and _bound_ref(row, message, spec.evidence["signed_delivery"].quotes)
            for row in extra
        )
    )


def _coverage_rows(
    reference: dict, legacy: dict, technical: dict[str, list[tuple[dict, bool]]],
    graph_required: dict[str, list[dict]], views: dict[str, list[tuple[dict, bool]]],
    opening: dict, messages: dict[str, SourceMessage], partial_facts: list[dict],
) -> dict:
    traces = {step["delivery"]: step for step in opening["trace"]}
    source_text = {identifier: {"text": message.text} for identifier, message in messages.items()}
    report = {}
    for group in ("nodes", "relationships", "facts", "beliefs", "unknowns"):
        prior = legacy.get(group, {}).get("matched_records", [])
        rows = []
        for row in reference[group]:
            scope = "deferred"
            view = "graph"
            verdict = "matched" if row in prior else "unscored"
            reason = "matched_existing_typed_effect" if row in prior else "no_typed_expectation_in_slice"
            for candidate, met in technical.get(group, []):
                if row == candidate:
                    scope, verdict, reason = "required", "matched" if met else "missing", "independent_graph_check"
            if row in graph_required.get(group, []):
                scope = "required"
                if verdict == "unscored":
                    verdict, reason = "missing", "required_graph_effect_absent"
            for candidate, met in views.get(group, []):
                if row == candidate:
                    scope, view = "required", "evidence"
                    verdict, reason = ("matched" if met else "missing"), "attributed_or_derived_evidence_check"
            anchors = [{"label": label, "field": "text", **reference["evidence"][label]}
                       for label in row["evidence"] if reference["evidence"][label]["source"] in traces]
            overlap, _ = _same_source_overlaps(anchors, source_text, traces)
            sources = [traces[anchor["source"]] for anchor in anchors]
            stage = (
                "admitted_effect" if verdict == "matched" and view == "graph" else
                "qualified_evidence" if verdict == "matched" else
                "source_unavailable" if sources and all(trace["outcome"] == "unavailable" for trace in sources) else
                "raw_proposal_unavailable" if overlap == "no_surviving_overlap" else overlap + "_only"
            )
            rows.append({
                "expected": row, "support": scope, "view": view, "verdict": verdict,
                "available": verdict != "unscored",
                "representation": "complete" if verdict == "matched" else
                "partial" if row in prior or (group == "facts" and row in partial_facts) else "unverified",
                "earliest_evidenced_stage": stage,
                "reason": reason,
            })
        report[group] = {
            "expected": len(rows), "rows": rows,
            "verdicts": dict(Counter(row["verdict"] for row in rows)),
            "matched_by_view": dict(Counter(row["view"] for row in rows if row["verdict"] == "matched")),
        }
    return report


def score_incident(spec: IncidentExpectations, reference: dict, messages: dict[str, SourceMessage],
                   opening: dict, branches: dict, legacy: dict, *, canonical_inputs: bool) -> dict:
    horizon = datetime.fromisoformat(reference["cut"]["as_of"])
    graph = opening["graph"]
    prefix = opening["prefix_sha256"]
    evidence_results = {}
    for key, e in spec.evidence.items():
        state = branches["question"] if e.source == spec.question_source else (
            branches["signed_release"] if e.source == spec.signed_source else opening
        )
        matches = [item for item in state.get("evidence", []) if _evidence_matches(item, e, messages[e.source])]
        evidence_results[key] = {
            "source": e.source, "status": "matched" if len(matches) == 1 else "missing" if not matches else "incorrect",
            "matches": [item["occurrence_id"] for item in matches],
        }

    def present(*names: str) -> bool:
        return all(evidence_results[name]["status"] == "matched" for name in names)

    primary = spec.evidence["primary_original_booking"]
    independent = spec.evidence["independent_booking"]
    primary_asset, _ = _booking_effects(graph, primary, messages[primary.source], spec.booking_issuer_namespace)
    independent_asset, independent_time = _booking_effects(
        graph, independent, messages[independent.source], spec.booking_issuer_namespace,
    )
    independent_node, independent_equipment = _booking_entities(graph, independent, spec.booking_issuer_namespace)
    revisions = _revision_checks(spec, opening, messages, horizon)
    preserved = _preservation_checked(spec, opening, messages, evidence_results["independent_booking_preserved"]["matches"])
    origin = _forward_checked(spec.forward, opening, messages)
    workshops = present("floor_patch", "tentative_hose_cause", "dry_hose_inspection") and origin
    staff = present("staff_loading_role", "staff_badge_claim", "staff_radio_handle",
                    "supplier_invoice_role", "supplier_badge_claim", "supplier_distinction")
    report_pending = present("reported_release_role", "required_latch_comparison", "latch_check_pending", "signature_pending")
    booking_pending = primary_asset and revisions["current_revision"] and present(
        "primary_original_booking", "primary_corrected_booking",
    )
    offered = present("conditional_staging")
    card = _card_checked(spec, graph, messages[spec.card_source])
    pending = (report_pending and booking_pending and card and
               all(messages[spec.evidence[name].source].observed_at <= horizon
                   for name in ("latch_check_pending", "signature_pending")))
    readiness = "pending" if pending else "insufficient"
    branch_question = branches["question"]
    branch_release = branches["signed_release"]
    question = (
        canonical_inputs and _branch_sources(branch_question, prefix, messages[spec.question_source])
        and branch_question["trace"]["outcome"] != "unavailable"
        and _branch_evidence_exact(branch_question, opening, spec.evidence["question_operation"],
                                   messages[spec.question_source])
        and present("question_operation") and pending and offered
        and _graph_exact(graph, branch_question["graph"])
        and not branch_question.get("release_groups")
    )
    signed = (
        canonical_inputs and _branch_sources(branch_release, prefix, messages[spec.signed_source])
        and branch_release["trace"]["outcome"] != "unavailable"
        and _branch_evidence_exact(branch_release, opening, spec.evidence["signed_delivery"],
                                   messages[spec.signed_source])
        and present("signed_delivery") and pending
        and _release_checked(spec, branch_release, opening, messages[spec.signed_source])
    )
    allowed = set(spec.graph_effects)
    forbidden = [
        {"phase": phase, "predicate": row["predicate"], "version": row["version_id"]}
        for phase, state in (("opening", opening), *branches.items())
        for row in state["graph"]["propositions"] + state["graph"]["history"]
        if row["predicate"] not in (allowed | set(spec.release_effects) if phase == "signed_release" else allowed)
    ]
    graph_nodes = reference["nodes"]
    node_by_key = {row["id"]: row for row in graph_nodes}

    def fact_rows(keys: tuple[tuple[str, str], ...]) -> list[dict]:
        return [row for row in reference["facts"] if (row["subject"], row["predicate"]) in keys]

    graph_required = {"nodes": [node_by_key[k] for k in spec.retained_entities], "facts": fact_rows(spec.retained_facts)}
    # The authored relation rows use their own directed subjects. Equivalence
    # to the preserved canonical lineage is checked above before scoring.
    relation_results = {
        "retains earlier revision": revisions["archived_revision"],
        "has current revision": revisions["current_revision"],
        "supersedes": revisions["revision_predecessor"],
    }
    relation_results["records the replacement-latch check for"] = card
    required_relations = [
        (row, relation_results[row["predicate"]]) for row in reference["relationships"] if row["predicate"] in relation_results
    ]
    booking_keys = {row["name"]: row["id"] for row in graph_nodes}
    for e, met in ((primary, primary_asset), (independent, independent_asset)):
        booking_id = booking_keys[str(e.roles["booking_key"])]
        asset_id = booking_keys[str(e.roles["asset_key"])]
        required_relations.extend(
            (row, met) for row in reference["relationships"]
            if (row["from"], row["predicate"], row["to"]) == (booking_id, "assigns equipment", asset_id)
        )
    technical = {
        "nodes": [(node_by_key[booking_keys[str(independent.roles["booking_key"])]], bool(independent_node)),
                  (node_by_key[booking_keys[str(independent.roles["asset_key"])]], bool(independent_equipment))],
        "relationships": required_relations,
        "facts": [(row, independent_time) for row in reference["facts"]
                  if row["subject"] == booking_keys[str(independent.roles["booking_key"])]
                  and row["predicate"] == "scheduled delivery"],
    }
    floors = (workshops, report_pending and card, offered and pending, report_pending and card, independent_time and independent_asset and preserved)
    unknown_rows = [row for row in reference["unknowns"] if row["subject"] not in spec.deferred_unknown_subjects]
    unknown_mapping = list(zip(unknown_rows, floors, strict=True))
    beliefs = (
        present("floor_patch"), workshops, origin, present("dry_hose_inspection"), pending and offered,
    )
    views = {"beliefs": list(zip(reference["beliefs"], beliefs, strict=True)), "unknowns": unknown_mapping}
    row_keys = {"nodes": ("id",), "relationships": ("from", "predicate", "to"), "facts": ("subject", "predicate")}
    for binding in spec.row_evidence:
        expected, = (row for row in reference[binding.section]
                     if tuple(row[field] for field in row_keys[binding.section]) == binding.key)
        views.setdefault(binding.section, []).append((expected, present(*binding.requires)))
    partial = [
        row for row in reference["facts"]
        if (row["predicate"] == "delivery result" and legacy["opening"]["facts"].get("partial_observations"))
        or (row["predicate"] == "guard latch" and card)
    ]
    rows = _coverage_rows(reference, legacy["opening"], technical, graph_required, views, opening, messages, partial)
    expected_nodes = len(spec.retained_entities)
    predicates_hold = (
        len(graph["entities"]) == expected_nodes and not forbidden and
        all(len([row for row in group["rows"] if row["support"] == "required" and row["verdict"] == "missing"]) == 0
            for group in rows.values())
    )
    return {
        "status": "passed" if all((canonical_inputs, question, signed, predicates_hold, workshops, staff,
                                   offered, independent_asset, independent_time,
                                   present("independent_booking_preserved"), preserved,
                                   all(value["status"] == "matched" for value in evidence_results.values()))) else "incomplete",
        "canonical_inputs": canonical_inputs,
        "evidence": evidence_results,
        "opening": rows,
        "authoritative_readiness": readiness,
        "readiness_by_branch": {
            "question": "pending" if question else "insufficient",
            "signed_release": "cleared" if signed else "insufficient",
        },
        "observations": {"separate_originals": workshops, "forward_deduplicated": origin},
        "distinct_scoped_speakers": staff,
        "independent_booking": {"asset": independent_asset, "time": independent_time},
        "independent_booking_preserved": preserved,
        "revisions": revisions,
        "branches": {"question": "passed" if question else "incomplete", "signed_release": "passed" if signed else "incomplete"},
        "forbidden_effects": forbidden,
    }


def pinned_inputs(spec: IncidentExpectations, corpus: bytes, reference: bytes, release: bytes, roster: bytes) -> bool:
    return tuple(sha256(contents).hexdigest() for contents in (corpus, reference, release, roster)) == (
        spec.corpus_sha256, spec.reference_sha256, spec.release_sha256, spec.public_roster_sha256,
    )
