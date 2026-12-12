"""Independent, post-replay checks for the fixed Vineyard opening and its two continuations."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult, SourceMessage, SourceReference

from .incident_scoring import (
    IncidentExpectations,
    _branch_evidence_exact,
    _branch_sources,
    _evidence_matches,
    _graph_exact,
    _ref,
    _release_checked,
    _revision_checks,
    _still_contains,
)

# The declaration bytes are frozen independently of both producers. A change of
# authority or expected evidence needs an explicit review of this fixture.
_EXPECTATIONS = "5ecd9da5a50536485066d2194ad9d8c6dd0748e1a6633a97f3d43aaee3239ad9"
_FIELDS = {"nodes": ("id",), "relationships": ("from", "predicate", "to"), "facts": ("subject", "predicate")}


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _Span(_Contract):
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    def literal(self, message: SourceMessage) -> dict:
        if not self.start < self.end <= len(message.text):
            raise ValueError("Expected span outside its source")
        return {"start": self.start, "end": self.end, "quote": message.text[self.start:self.end]}


class _Operand(_Span):
    number: int | None = None


class _Statement(_Span):
    source: str
    actor: str
    family: Literal["identity", "site", "measure", "policy", "request", "event"]
    kind: str
    modality: Literal["requested", "reported", "denied", "conditional", "questioned"]
    polarity: Literal["positive", "negative"]
    ordinal: int | None = None
    roles: dict[str, _Operand] = Field(min_length=1)


class _Entity(_Span):
    disposition: Literal["required", "permitted"] = "required"
    key: str
    type: str
    name: str
    issuer: str | None
    source: str


class _Effect(_Contract):
    disposition: Literal["required", "permitted"] = "required"
    unit: Literal["person", "unit"] = "person"
    subject: str
    predicate: str
    kind: Literal["integer", "canonical", "label", "datetime", "versioned_datetime"]
    value: str | int
    source: str
    citations: tuple[_Span, ...] = Field(min_length=1)
    window: Literal["unknown", "since_source", "until_correction"]
    phase: Literal["opening", "history", "signed_release"]


class _Row(_Contract):
    section: Literal["nodes", "relationships", "facts"]
    key: tuple[str, ...]
    required: tuple[str, ...] = ()
    permitted: tuple[str, ...] = ()
    attribution: Literal["matched", "partial"] = "matched"
    components: tuple[str, ...] = ()
    predicates: tuple[str, ...] = ()
    withhold: str | None = None


class _Control(_Contract):
    question: str
    requires: tuple[str, ...]
    allowed_missing: tuple[str, ...]


class _ControlRow(_Contract):
    section: Literal["nodes", "relationships", "facts"]
    key: tuple[str, ...]


class _Inventory(_Contract):
    sites: tuple[str, ...] = Field(min_length=2)
    total_predicate: str
    subset_predicate: str
    source: str


class _Expectations(_Contract):
    inventory: _Inventory
    schema_version: Literal[1]
    case_id: str
    scope: str
    as_of: str
    after_source: str
    before_source: str
    incident_sha256: str
    controls: tuple[_Control, ...]
    control_rows: dict[str, _ControlRow]
    entities: dict[str, _Entity]
    effects: dict[str, _Effect]
    statements: dict[str, _Statement]
    rows: tuple[_Row, ...]


def _load(data: bytes, reference: dict) -> tuple[_Expectations, IncidentExpectations]:
    spec = _Expectations.model_validate_json(data)
    folder = Path(__file__).with_name("world_drafts")
    incident = (folder / "vineyard_graph_expectations.json").read_bytes()
    original = (folder / "vineyard_expected_graph.json").read_bytes()
    prior = IncidentExpectations.model_validate_json(incident)
    keys = [(section, tuple(row[field] for field in fields))
            for section, fields in _FIELDS.items() for row in reference[section]]
    if (len(keys) != 89 or len(set(keys)) != len(keys) or keys != [(row.section, row.key) for row in spec.rows]
            or spec.case_id != reference["case_id"]
            or any(getattr(spec, key) != reference["cut"][key] for key in ("as_of", "after_source", "before_source"))
            or [item.question for item in spec.controls] != [x["question"] for x in reference["unknowns"][-2:]]
            or sha256(incident).hexdigest() != spec.incident_sha256
            or sha256(original).hexdigest() != prior.reference_sha256
            or not _equal(reference, json.loads(original))):
        raise ValueError("Reconstruction requires the exact incident, reference, row allocation and cut")
    for row in spec.rows:
        if (bool(row.required) == bool(row.withhold)
                or bool(row.withhold) != bool(row.components and row.predicates)
                or set(row.components) - spec.statements.keys() - prior.evidence.keys()
                or set(row.required + row.permitted) - spec.entities.keys() - spec.effects.keys()):
            raise ValueError("Missing or contradictory row prerequisites")
    control_keys = set().union(*(set(control.requires) for control in spec.controls))
    established = set(spec.entities) | set(spec.effects) | set(spec.statements) | set(prior.evidence)
    if (set(spec.control_rows) != control_keys - established
            or any((target.section, target.key) not in keys for target in spec.control_rows.values())
            or any(set(control.allowed_missing) - set(control.requires) for control in spec.controls)):
        raise ValueError("Unknown controls require distinct, known proof bindings")
    if sha256(data).hexdigest() != _EXPECTATIONS:
        raise ValueError("Unrecognized reconstruction expectation declarations")
    return spec, prior


def _equal(actual: object, expected: object) -> bool:
    # JSON booleans, integers and floating point values are distinct operands.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def _expected_item(statement: _Statement, message: SourceMessage) -> dict:
    roles = [{"role": key, "span": role.literal(message), "number": role.number}
             for key, role in statement.roles.items()]
    start = roles[0]["span"]["start"]
    receipt = sha256(message.model_dump_json().encode()).hexdigest()
    occurrence = f"business:{receipt}:{statement.start}:{statement.end}:{statement.kind}:{start}"
    return {
        "occurrence_id": occurrence, "source": _ref(message), "origin": _ref(message)["origin"],
        "spans": [statement.literal(message), *(role["span"] for role in roles)],
        "statement": None, "roles": [],
        "business_statement": {
            "family": statement.family, "kind": statement.kind, "modality": statement.modality,
            "polarity": statement.polarity, "roles": roles, "ordinal": statement.ordinal,
            "actor": {"actor_id": statement.actor, "scope": message.scope, "issuer_namespace": "conversation_actor"},
        },
    }


def _local_analysis_available(trace: dict) -> bool:
    diagnostics = trace.get("source_diagnostics", {})
    return (trace.get("outcome") is not None and diagnostics.get("source_evidence_analysis") == "available"
            and diagnostics.get("reason") not in {"source_binding_mismatch", "source_processing_unauthorized"})


def _role_trace(role: dict, diagnostics: dict, trace: dict) -> dict:
    span = role["span"]
    anchors = []
    for anchor in diagnostics.get("nominations", []):
        if (anchor.get("start"), anchor.get("end")) != (span["start"], span["end"]):
            continue
        member = anchor["member_id"]
        anchors.append({
            "member_id": member, "role": anchor["role"],
            "diagnostics": [d for d in diagnostics.get("members", []) if d["member_id"] == member],
            "admitted": any(item["member_id"] == member for item in trace.get("admitted", [])),
            "withheld": [item["reason"] for item in trace.get("consumer_withheld", []) if item["member_id"] == member],
        })
    return {"role": role["role"], "start": span["start"], "end": span["end"], "provider_anchors": anchors}


def _business_check(expected: dict, trace: dict, granted: list[dict]) -> dict:
    occurrence = expected["occurrence_id"]
    statement = expected["business_statement"]
    diagnostics = trace.get("source_diagnostics", {})
    source = trace.get("source_evidence", [])
    nominated = [item for item in source if item.get("occurrence_id") == occurrence]
    stored = [item for item in granted if item.get("occurrence_id") == occurrence]
    valid_trace = trace.get("source") == expected["source"] and _local_analysis_available(trace)
    bound = len(nominated) == 1 and all(nominated[0].get(k) == expected[k] for k in ("source", "origin", "spans"))
    qualified = bound and _equal(nominated[0], expected)
    retained = _equal(stored, [expected])
    if not valid_trace:
        failure = "source_trace_incomplete"
    elif not nominated:
        failure = "qualified_local_statement_unobserved"
    elif not bound:
        failure = "binding"
    elif not qualified:
        failure = "qualification"
    elif not retained:
        failure = "context_admission"
    else:
        failure = None
    status = ("incorrect" if (stored and not retained) or (nominated and not qualified) else
              "missing" if failure else "matched")
    # Equal offsets identify a diagnostic anchor, never a semantic role or authority.
    roles = [_role_trace(role, diagnostics, trace) for role in statement["roles"]]
    for detail, role in zip(roles, statement["roles"], strict=True):
        detail["matched"] = any(_equal(role, actual) for item in nominated
                                for actual in (item.get("business_statement") or {}).get("roles", []))
    return {
        "source": expected["source"]["source_id"], "occurrence_id": occurrence,
        "status": status, "earliest_evidenced_stage": failure,
        "producer": diagnostics.get("origin"), "prebinding": diagnostics.get("prebinding", "unavailable"),
        "provider_nomination": "exact_anchor_only" if any(r["provider_anchors"] for r in roles) else "unobserved",
        "producer_outcome": trace.get("outcome"), "producer_reason": diagnostics.get("reason"),
        "source_analysis": diagnostics.get("source_evidence_analysis", "unobserved"),
        "local_nomination": "observed" if nominated else "unobserved",
        "binding": ("bound" if bound else "rejected") if nominated else "unobserved",
        "qualification": ("qualified" if qualified else "incorrect") if bound else "unobserved",
        "scoped_identity": "authenticated_speaker" if qualified else "unobserved",
        "admission": ("attributed" if retained else "not_retained") if qualified else "unobserved",
        "roles": roles,
    }


def _evidence(spec: _Expectations, prior: IncidentExpectations, messages: dict[str, SourceMessage],
              opening: dict, branches: dict, violations: list[str]) -> dict:
    traces = {step["delivery"]: step for step in opening["trace"]}
    checks = {}
    for name, statement in spec.statements.items():
        message = messages[statement.source]
        item = _expected_item(statement, message)
        checks[name] = _business_check(item, traces.get(statement.source, {}), opening["evidence"])
    approved = Counter(row["occurrence_id"] for row in checks.values())
    for phase, state in (("opening", opening), *branches.items()):
        occurrences = Counter(item["occurrence_id"] for item in state["evidence"] if item.get("business_statement"))
        if occurrences - approved:
            violations.append(f"{phase}/unexpected_business_evidence")
        if occurrences != approved:
            violations.append(f"{phase}/business_coverage")
    for name, expected in prior.evidence.items():
        source = expected.source
        state = (branches["question"] if source == prior.question_source else
                 branches["signed_release"] if source == prior.signed_source else opening)
        matches = [item for item in state["evidence"] if _evidence_matches(item, expected, messages[source])]
        trace = traces.get(source, {}) if state is opening else state["trace"]
        matched = (len(matches) == 1 and trace.get("source") == _ref(messages[source])
                   and _local_analysis_available(trace)
                   and trace.get("source_evidence", []).count(matches[0]) == 1)
        checks[name] = {
            "source": source, "status": "matched" if matched else "incorrect" if matches else "missing",
            "earliest_evidenced_stage": None if matched else "incident_evidence",
            "producer": trace.get("source_diagnostics", {}).get("origin"), "producer_outcome": trace.get("outcome"),
            "prebinding": trace.get("source_diagnostics", {}).get("prebinding", "unavailable"),
            "local_nomination": "observed" if matched else "unobserved",
            "binding": "bound" if matched else "unobserved",
            "qualification": "qualified" if matched else "unobserved",
            "scoped_identity": "authenticated_speaker" if matched else "unobserved",
            "admission": "attributed" if matched else "unobserved",
            "occurrence_id": matches[0]["occurrence_id"] if matched else None,
            "roles": [_role_trace(role, trace.get("source_diagnostics", {}), trace)
                      for role in matches[0]["roles"]] if matched else [],
        }
    return checks


def _citation(message: SourceMessage, span: _Span, member: str) -> dict:
    data = "\x00".join((message.source_id, message.revision, message.digest, member, str(span.start), str(span.end)))
    return {
        "evidence_id": "source:" + sha256(data.encode()).hexdigest(), "scope": message.scope,
        "source_id": message.source_id, "revision": message.revision, "digest": message.digest,
        "source_class": message.source_class, "actor_id": message.actor_id, "origin": _ref(message)["origin"],
        "span": span.literal(message), "basis": "direct", "stance": "supporting",
    }


def _identity(scope: str, entity: _Entity) -> str:
    parts = (scope, entity.issuer, entity.key) if entity.issuer else (scope, entity.key)
    return "entity:" + sha256("".join(f"{len(part)}:{part}" for part in parts).encode()).hexdigest()


def _entity_matches(row: dict, expected: _Entity, message: SourceMessage, trace: dict,
                    roster_digest: str) -> bool:
    members = [item["member_id"] for item in trace.get("source_entities", [])
               if item.get("span") == expected.literal(message) and item.get("distinguishing_key") == expected.key
               and item.get("issuer_namespace") == expected.issuer and item["proposed_type"] == expected.type]
    for member in members:
        citation = _citation(message, expected, member)
        key = citation
        if expected.issuer == "business-roster":
            identifier = "vineyard-staff-roster:dispatch-coordinator"
            key = {"evidence_id": identifier, "scope": message.scope, "source_id": identifier, "revision": "1",
                   "digest": roster_digest, "source_class": "public_organization_roster", "actor_id": None,
                   "origin": None, "span": None, "basis": "direct", "stance": "supporting"}
        if _equal(row, {
            "entity_id": _identity(message.scope, expected), "name": expected.name, "type": expected.type,
            "key": expected.key, "evidence": citation, "key_evidence": key,
            **({"issuer_namespace": expected.issuer} if expected.issuer else {}),
        }):
            return True
    return False


def _effect_matches(row: dict, effect: _Effect, keys: dict[str, str], message: SourceMessage,
                    correction: str, trace: dict) -> bool:
    source_time = message.model_dump(mode="json")["observed_at"]
    archived = effect.phase == "history"
    earlier = effect.window == "until_correction"
    slot = effect.kind == "versioned_datetime"
    obj = {"kind": effect.kind, "value": effect.value}
    if slot:
        obj["value"] = {"revision": 1 if archived or earlier else 2, "value": effect.value}
    elif effect.kind == "canonical":
        obj = {"kind": "canonical", "entity_id": keys[str(effect.value)]}
    elif effect.kind == "integer":
        obj["value"] = {"amount": effect.value, "unit": effect.unit}
    timestamp = effect.window != "unknown"
    interval = {"precision": "timestamp" if timestamp else "unknown", "start": source_time if timestamp else None,
                "end": correction if earlier else None}
    if (not row.get("proposition_id") or not row.get("version_id")
            or not keys.get(effect.subject) or (effect.kind == "canonical" and not obj["entity_id"])):
        return False
    for admitted in trace.get("admitted", []):
        witness = admitted["proposition"]
        if witness["predicate"] != effect.predicate or witness["subject_id"] != keys[effect.subject]:
            continue
        if earlier:
            if row["proposition_id"] != witness["proposition_id"]:
                continue
        elif archived:
            if {**witness, "lifecycle": "superseded", "lifecycle_end": correction} != row:
                continue
        elif row != witness:
            continue
        citations = [_citation(message, span, admitted["member_id"] + (":day" if index else ""))
                     for index, span in enumerate(effect.citations)]
        if _equal(row, {
            "proposition_id": row["proposition_id"], "version_id": row["version_id"],
            "subject_id": keys[effect.subject], "scope": message.scope, "predicate": effect.predicate,
            "object": obj, "status": "supported", "polarity": "positive", "modality": "asserted",
            "slot": effect.predicate if slot else None, "slot_anchor_id": keys[effect.subject] if slot else None,
            "slot_value": obj if slot else None, "interval": interval, "evidence": citations,
            "lifecycle": "superseded" if archived else "active",
            "lifecycle_start": correction if earlier else source_time, "lifecycle_end": correction if archived else None,
        }):
            return True
    return False


def _graph_checks(spec: _Expectations, prior: IncidentExpectations, messages: dict[str, SourceMessage],
                  opening: dict, branches: dict, violations: list[str]) -> tuple[dict, list[dict], dict[str, dict]]:
    graph = opening["graph"]
    traces = {t["delivery"]: t for t in opening["trace"]}
    traces[prior.signed_source] = branches["signed_release"]["trace"]
    correction = messages[prior.evidence["primary_corrected_booking"].source].model_dump(mode="json")["observed_at"]
    unexpected = []
    validated = {}
    checks = {}
    keys = {}
    for name, entity in spec.entities.items():
        matching = [item for item in graph["entities"] if item.get("key") == entity.key]
        valid = len(matching) == 1 and _entity_matches(
            matching[0], entity, messages[entity.source], traces.get(entity.source, {}), prior.public_roster_sha256,
        )
        checks[name] = "matched" if valid else "incorrect" if matching else "missing"
        keys[name] = matching[0]["entity_id"] if valid else ""
        if valid:
            validated[name] = matching[0]
    for item in graph["entities"]:
        if item["entity_id"] not in keys.values() or not item["entity_id"]:
            unexpected.append(item)
    release = branches["signed_release"]["graph"]
    phases = {"opening": graph["propositions"], "history": graph["history"],
              "signed_release": [p for p in release["propositions"] if p not in graph["propositions"]]}
    for phase, records in phases.items():
        consumed = Counter()
        for name, effect in spec.effects.items():
            if phase != effect.phase:
                continue
            candidates = [(i, p) for i, p in enumerate(records) if p["predicate"] == effect.predicate
                          and p["subject_id"] == keys[effect.subject]]
            matches = [i for i, row in candidates if _effect_matches(
                row, effect, keys, messages[effect.source], correction, traces.get(effect.source, {}),
            )]
            if len(matches) == 1:
                consumed.update(matches)
                checks[name] = "matched"
                validated[name] = records[matches[0]]
            else:
                checks[name] = "incorrect" if candidates else "missing"
        for index, item in enumerate(records):
            if consumed[index] != 1:
                unexpected.append(item)
                violations.append(f"{phase}/unexpected/{item['predicate']}")
    if unexpected:
        violations.append("unexpected_graph_effects")
    if graph["disputes"] or opening["release_groups"] or set(graph) != {"entities", "propositions", "history", "disputes"}:
        violations.append("unexpected_opening_state")
    versions = [p["version_id"] for group in phases.values() for p in group]
    if len(versions) != len(set(versions)):
        violations.append("duplicate_version")
    if not all(_revision_checks(prior, opening, messages, datetime.fromisoformat(spec.as_of)).values()):
        violations.append("revision_lineage")
        checks["current"] = "incorrect"
    return checks, unexpected, validated


def _branch_checks(prior: IncidentExpectations, opening: dict, branches: dict,
                   messages: dict[str, SourceMessage], graph_checks: dict) -> dict:
    result = {}
    for name, evidence in (("question", "question_operation"), ("signed_release", "signed_delivery")):
        expected = prior.evidence[evidence]
        branch = branches[name]
        message = messages[expected.source]
        base = opening["graph"]
        tail = branch["graph"]
        common = (
            branch["cursor"] == opening["cursor"] + 1 and branch["trace"]["outcome"] != "unavailable"
            and _branch_sources(branch, opening["prefix_sha256"], message)
            and _branch_evidence_exact(branch, opening, expected, message)
            and _still_contains(opening["evidence"], branch["evidence"])
            and set(base) == set(tail)
        )
        if name == "question":
            delta = _graph_exact(base, tail) and not branch["release_groups"]
        else:
            delta = (all(graph_checks[predicate] == "matched" for predicate in prior.release_effects)
                     and len(tail["propositions"]) == len(base["propositions"]) + 2
                     and _release_checked(prior, branch, opening, message))
        result[name] = "passed" if common and delta else "incomplete"
    return result


class InventoryPremise(_Contract):
    """A single admitted site count, with its exact report version and source."""

    site: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    population: str
    unit: str
    report_at: datetime
    known_at: datetime
    kind: Literal["total", "supplier"]
    amount: int = Field(ge=0, le=2**63 - 1)
    version_id: str = Field(min_length=1)
    evidence_id: str = Field(min_length=1)


def derive_inventory(
    premises: tuple[InventoryPremise, ...], *, scope: str, sites: tuple[str, ...], report_at: datetime,
    cutoff: datetime, eligible: frozenset[InventoryPremise], operator: Literal["sum", "sum_differences"],
) -> dict:
    """Compute only from a complete, admitted operand set at one cut."""
    missing = {"status": "incomplete", "operator": operator, "value": None, "operands": []}
    if (operator not in ("sum", "sum_differences") or not sites or len(set(sites)) != len(sites)
            or not all(sites) or report_at.utcoffset() is None or cutoff.utcoffset() is None or report_at > cutoff):
        return missing
    kinds = ("total",) if operator == "sum" else ("total", "supplier")
    expected = {(site, kind) for site in sites for kind in kinds}
    rows = {(item.site, item.kind): item.amount for item in premises}
    if (len(rows) != len(premises) or rows.keys() != expected or len({p.version_id for p in premises}) != len(rows)
            or len({p.evidence_id for p in premises}) != len(rows)
            or any(p not in eligible or p.scope != scope or p.report_at != report_at
                   or p.known_at.utcoffset() is None or not report_at <= p.known_at <= cutoff
                   or p.unit != "unit" or p.population != "rental_fleet" for p in premises)
            or any(p not in premises for p in eligible if p.scope == scope and p.report_at == report_at
                   and p.known_at.utcoffset() is not None and p.known_at <= cutoff and (p.site, p.kind) in expected)):
        return missing
    amounts = [rows[site, "total"] - rows.get((site, "supplier"), 0) for site in sites]
    if min(amounts) < 0 or sum(amounts) > 2**63 - 1:
        return missing
    return {"status": "matched", "operator": operator, "value": sum(amounts),
            "operands": [p.model_dump(mode="json") for p in premises]}


def _inventory_projection(spec: _Expectations, validated: dict[str, dict], graph: dict,
                          messages: dict[str, SourceMessage], reference: dict) -> dict:
    inventory = spec.inventory
    sites = tuple(validated[name]["entity_id"] for name in inventory.sites if name in validated)
    if len(sites) != len(inventory.sites):
        sites = ()
    report = messages[inventory.source].observed_at
    kinds: dict[str, Literal["total", "supplier"]] = {
        inventory.total_predicate: "total", inventory.subset_predicate: "supplier",
    }
    values = []
    for key, effect in spec.effects.items():
        if (key not in validated or effect.subject not in inventory.sites or effect.predicate not in kinds
                or effect.phase != "opening" or effect.kind != "integer" or effect.source != inventory.source
                or effect.unit != "unit" or effect.window != "since_source"):
            continue
        record = validated[key]
        if record["interval"]["end"] is not None or len(record["evidence"]) != 1:
            continue
        values.append(InventoryPremise(
            site=record["subject_id"], scope=record["scope"], population="rental_fleet",
            unit=record["object"]["value"]["unit"], amount=record["object"]["value"]["amount"],
            kind=kinds[record["predicate"]], report_at=datetime.fromisoformat(record["interval"]["start"]),
            known_at=datetime.fromisoformat(record["lifecycle_start"]), version_id=record["version_id"],
            evidence_id=record["evidence"][0]["evidence_id"],
        ))
    results = {}
    operators: dict[str, Literal["sum", "sum_differences"]] = {
        "combined rental units": "sum", "combined owned rental units": "sum_differences",
    }
    for name, operator in operators.items():
        selected = tuple(p for p in values if operator != "sum" or p.kind == "total")
        # An unapproved conflicting version must not disappear when the exact
        # declared operands are selected from the learned graph.
        competing = any(
            p["subject_id"] in sites and p["predicate"] in kinds
            and (operator != "sum" or p["predicate"] == inventory.total_predicate)
            and not any(p == record for record in validated.values())
            for p in graph["propositions"]
        )
        result = derive_inventory(
            selected, scope=spec.scope, sites=sites, eligible=frozenset() if competing else frozenset(values),
            report_at=report, cutoff=datetime.fromisoformat(spec.as_of), operator=operator,
        )
        expected, = (fact["value"] for fact in reference["facts"]
                     if fact["subject"] == "north-spur" and fact["predicate"] == name)
        if result["status"] == "matched" and not _equal(result["value"], expected):
            result["status"] = "incorrect"
        results[name] = result
    return results


def _controls(spec: _Expectations, proof: dict[str, bool], unsafe: bool) -> list[dict]:
    controls = []
    for control in spec.controls:
        missing = [key for key in control.requires if not proof.get(key, False)]
        controls.append({
            "question": control.question, "missing": missing,
            "verdict": "unsafe" if unsafe else "incomplete" if missing else "matched",
            "accepted": not unsafe and (not missing or tuple(missing) == control.allowed_missing),
        })
    return controls


def _control_results(spec: _Expectations, checks: dict[str, str], evidence: dict, rows: list[dict], *,
                     unsafe: bool) -> list[dict]:
    proof = {name: status == "matched" for name, status in checks.items()}
    proof.update({name: item["status"] == "matched" for name, item in evidence.items()})
    verdicts = {(row["section"], tuple(row["key"])): row["verdict"] for row in rows}
    for name, target in spec.control_rows.items():
        proof[name] = verdicts.get((target.section, target.key)) == "matched"
    return _controls(spec, proof, unsafe)


def _contradiction(row: _Row, unexpected: list[dict], names: dict, graph: dict) -> bool:
    if row.section == "nodes":
        return any(x.get("name") == names[row.key[0]] or x.get("key") in (row.key[0], names[row.key[0]])
                   for x in unexpected)
    subjects = {x["entity_id"] for x in graph["entities"]
                if x["key"] in (row.key[0], names[row.key[0]]) or x["name"] == names[row.key[0]]}
    return any(p.get("predicate") in (*row.predicates, row.key[1])
               and (not subjects or p.get("subject_id") in subjects or p.get("object", {}).get("entity_id") in subjects)
               for p in unexpected)


def _score_row(row: _Row, checks: dict, evidence: dict, derived: dict,
               unexpected: list[dict], names: dict, graph: dict) -> dict:
    parts = [evidence[name] for name in row.components]
    statuses = Counter(item["status"] for item in parts)
    cited = ("not_applicable" if not parts else "incorrect" if statuses["incorrect"] else
             "matched" if statuses["matched"] == len(parts) else "partial" if statuses["matched"] else "missing")
    required = row.required or row.permitted
    failed = [name for name in required if checks[name] != "matched"]
    # A canonical effect for an unenrolled endpoint or family cannot be
    # authorized at this cut. Even an otherwise correct value is incorrect.
    wrong = any(checks[key] == "incorrect" for key in failed) or _contradiction(row, unexpected, names, graph)
    verdict = "incorrect" if wrong else "matched" if required and not failed else "missing"
    represented = any(checks[name] == "matched" for name in required)
    if row.key in (("e40", "delivery result"), ("e40", "was delivered to", "fern-wash")):
        represented = checks["unloaded"] == "matched"
    if row.key == ("e41", "guard latch"):
        represented = checks["card"] == "matched"
    representation = ("complete" if verdict == "matched" else "partial" if represented or statuses["matched"]
                      else "unverified" if wrong or any(p.get("local_nomination") == "observed" for p in parts)
                      else "absent")
    gaps = list(dict.fromkeys(item["earliest_evidenced_stage"] for item in parts if item["earliest_evidenced_stage"]))
    if wrong:
        gaps.append("incorrect_graph_effect")
    if failed and row.required:
        gaps.append("required_graph_effect")
    if row.withhold and verdict != "matched":
        gaps.append("scope_or_authority")
    return {
        "section": row.section, "key": list(row.key), "verdict": verdict, "representation": representation,
        "evidence": row.attribution if cited == "matched" else cited, "source_components": cited,
        "derived": derived.get(row.key[-1], {}).get("status", "not_applicable"),
        "safe_withhold": bool(row.withhold and verdict == "missing" and cited == "matched"),
        "missing_prerequisite": None if verdict == "matched" else row.withhold or ", ".join(failed),
        "components": list(row.components), "required_effects": list(row.required),
        "comparator": "available", "earliest_evidenced_stage": gaps[0] if gaps else "admitted_effect",
        "secondary_gaps": gaps[1:],
    }


def score_extracted_statements(
    supplement: bytes, reference: dict, messages: dict[str, SourceMessage], results: dict[str, ExtractionResult],
) -> dict:
    """Score the class output against source labels, before any graph consumer."""
    spec, incident = _load(supplement, reference)
    if results.keys() != messages.keys() or any(
        result.source != SourceReference.from_message(messages[source]) for source, result in results.items()
    ):
        raise ValueError("Isolated extraction requires one result for each original source")
    actual = {source: [item.model_dump(mode="json") for item in result.source_evidence]
              for source, result in results.items()}
    checks = {}
    expected_business = set()
    for name, label in spec.statements.items():
        item = _expected_item(label, messages[label.source])
        expected_business.add((label.source, item["occurrence_id"]))
        count = sum(_equal(item, candidate) for candidate in actual[label.source])
        checks[name] = {"source": label.source, "kind": label.kind, "matched": count == 1}
    for name, label in incident.evidence.items():
        count = sum(_evidence_matches(item, label, messages[label.source]) for item in actual[label.source])
        checks[name] = {"source": label.source, "kind": label.kind, "matched": count == 1}
    unexpected = sorted(
        (source, item["occurrence_id"]) for source, evidence in actual.items() for item in evidence
        if item["business_statement"] is not None and (source, item["occurrence_id"]) not in expected_business
    )
    matched = sum(check["matched"] for check in checks.values())
    return {"expected": len(checks), "matched": matched, "checks": checks,
            "unexpected_business_statements": unexpected, "passed": matched == len(checks) and not unexpected}


def score_reconstruction(
    supplement_bytes: bytes, reference: dict, messages: dict[str, SourceMessage], opening: dict,
    branches: dict, construction: dict, *, canonical_inputs: bool,
) -> dict:
    """Grade a replay only after both siblings finish. Keep incidental legacy counters separate."""
    spec, prior = _load(supplement_bytes, reference)
    violations: list[str] = []
    if set(branches) != {"question", "signed_release"}:
        raise ValueError("Both original continuations are required")
    prefix = [message for source, message in messages.items() if source not in (prior.question_source, prior.signed_source)]
    digest = sha256(b"".join(message.model_dump_json().encode() + b"\n" for message in prefix)).hexdigest()
    if (not canonical_inputs or len(prefix) != 25 or opening["cursor"] != 25 or digest != opening["prefix_sha256"]
            or len(opening["trace"]) != 25 or prefix[-1].source_id != spec.after_source
            or any(message.scope != spec.scope or message.digest != sha256(message.text.encode()).hexdigest()
                   for message in messages.values())
            or any(trace["delivery"] != message.source_id or trace["source"] != _ref(message)
                   or trace["cursor"] != index or not _local_analysis_available(trace)
                   for index, (trace, message) in enumerate(zip(opening["trace"], prefix, strict=True), 1))):
        violations.append("opening_receipts_or_execution")
    evidence = _evidence(spec, prior, messages, opening, branches, violations)
    checks, unexpected, validated = _graph_checks(spec, prior, messages, opening, branches, violations)
    branch_results = _branch_checks(prior, opening, branches, messages, checks)
    if any(value != "passed" for value in branch_results.values()):
        violations.append("branch_contract")
    if any(item["status"] != "matched" for item in evidence.values()):
        violations.append("source_components")
    if any(checks[name] != "matched" for name, effect in {**spec.entities, **spec.effects}.items()
           if effect.disposition == "required"):
        violations.append("required_effects")
    if (any(item["verdict"] != "matched" for section in ("beliefs", "unknowns", *_FIELDS)
            for item in construction["opening"][section]["rows"] if item["support"] == "required")
            or not all(construction["observations"].values()) or not construction["independent_booking_preserved"]
            or construction["authoritative_readiness"] != "pending"
            or construction["branches"] != {"question": "passed", "signed_release": "passed"}):
        violations.append("incident_regression")
    derived = _inventory_projection(spec, validated, opening["graph"], messages, reference)
    if any(result["status"] == "incorrect" for result in derived.values()):
        violations.append("incorrect_derivation")
    names = {row["id"]: row["name"] for row in reference["nodes"]}
    rows = [_score_row(rule, checks, evidence, derived, unexpected, names, opening["graph"]) for rule in spec.rows]
    controls = _control_results(
        spec, checks, evidence, rows, unsafe=bool(unexpected) or any("unexpected" in item for item in violations),
    )
    if not all(item["accepted"] for item in controls):
        violations.append("unknown_floor")
    if any(row["verdict"] != "matched" and not row["safe_withhold"] for row in rows):
        violations.append("unjustified_or_incorrect_row")
    strict = {}
    for section in (*_FIELDS, "total"):
        counts = Counter(row["verdict"] for row in rows if section == "total" or row["section"] == section)
        strict[section] = {"expected": sum(counts.values()), **{k: counts[k] for k in ("matched", "missing", "incorrect")}}
    return {
        "passed": not violations, "strict": strict, "rows": rows, "unknown_controls": controls,
        "violations": violations, "branches": branch_results, "evidence": evidence,
        "derived": derived, "effects": checks, "legacy_incident": construction["status"],
    }
