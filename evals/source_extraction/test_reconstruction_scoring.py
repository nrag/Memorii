"""Independent reconstruction expectations and negative controls at the real replay boundary."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal

import pytest
from belief_worlds.producer import make_session
from belief_worlds.reconstruction_scoring import (
    InventoryPremise,
    _citation,
    _Control,
    _control_results,
    _ControlRow,
    _controls,
    _Effect,
    _effect_matches,
    _inventory_projection,
    _load,
    _Row,
    _score_row,
    _Span,
    derive_inventory,
    score_reconstruction,
)
from belief_worlds.replay import replay
from belief_worlds.vineyard import load_vineyard
from run_belief_world_evals import BUNDLE_ROOT, DEFAULT_MODEL, RunSettings, _vineyard_report

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BusinessEvidenceProfile,
    ConversationProofIssuer,
    EvidenceRule,
    SourceMessage,
)


@pytest.fixture(scope="module")
def inputs():
    bundle, release = load_vineyard(BUNDLE_ROOT)
    messages = {item.locator: item.message for item in (*bundle.deliveries, release)}
    folder = BUNDLE_ROOT / "world_drafts"
    raw = (folder / "vineyard_reconstruction_expectations.json").read_bytes()
    reference = json.loads((folder / "vineyard_expected_graph.json").read_bytes())
    return raw, reference, messages


@pytest.fixture(scope="module")
def direct():
    return _vineyard_report(BUNDLE_ROOT, RunSettings("controlled", DEFAULT_MODEL, None, None), None)


def _grade(inputs, report):
    raw, reference, messages = inputs
    return score_reconstruction(raw, reference, messages, report["opening"], report["branches"], report["construction"],
                                canonical_inputs=True)


def _row(result, *key):
    row, = (row for row in result["rows"] if row["key"] == list(key))
    return row


def test_all_original_keys_have_independent_verdicts_and_every_component_is_bound(direct, inputs):
    result = _grade(inputs, direct)
    assert [result["strict"][s]["expected"] for s in ("nodes", "relationships", "facts", "total")] == [24, 27, 38, 89]
    assert len(result["rows"]) == len({(r["section"], tuple(r["key"])) for r in result["rows"]}) == 89
    assert len(result["evidence"]) == 69
    assert all(component["status"] == "matched" for component in result["evidence"].values())
    assert all(row["verdict"] in {"matched", "missing", "incorrect"} for row in result["rows"])
    assert _row(result, "e40", "delivery result")["representation"] == "partial"
    assert _row(result, "e40", "delivery result")["verdict"] == "missing"
    assert _row(result, "e41", "last reported bay")["safe_withhold"]
    assert _row(result, "north-spur", "combined owned rental units")["derived"] == "incomplete"
    assert result["branches"] == {"question": "passed", "signed_release": "passed"}
    assert not any(x["operands"] for x in result["derived"].values())


@pytest.mark.parametrize("change", ["missing", "duplicate", "unrecognized", "wrong_binding", "wrong_cut", "floor"])
def test_declarations_are_frozen_and_not_inferred_from_the_candidate(inputs, change):
    raw, gold, _ = inputs
    spec = json.loads(raw)
    if change == "missing":
        spec["rows"].pop()
    elif change == "duplicate":
        spec["rows"][1] = spec["rows"][0]
    elif change == "unrecognized":
        spec["rows"][1]["anything"] = True
    elif change == "wrong_binding":
        spec["statements"]["rank_second"]["ordinal"] = 1
    elif change == "wrong_cut":
        spec["after_source"] = "other"
    else:
        spec["controls"][0]["requires"] = []
    with pytest.raises(ValueError):
        _load(json.dumps(spec).encode(), gold)


@pytest.mark.parametrize("mutation", ["role", "scope", "anchor", "modality", "actor", "missing", "stage", "duplicated"])
def test_missing_or_corrupt_statements_never_count_as_a_safe_withhold(direct, inputs, mutation):
    report = deepcopy(direct)
    opening = report["opening"]
    item, = (x for x in opening["evidence"] if (x.get("business_statement") or {}).get("kind") == "signature")
    statement = item["business_statement"]
    if mutation == "role":
        statement["roles"][0]["role"] = "recipient"
    elif mutation == "scope":
        item["source"]["scope"] = "other"
    elif mutation == "anchor":
        statement["roles"][-1]["span"]["start"] -= 1
    elif mutation == "modality":
        statement["modality"] = "requested"
    elif mutation == "actor":
        statement["actor"]["actor_id"] = "elena"
    elif mutation == "missing":
        opening["evidence"].remove(item)
    elif mutation == "duplicated":
        opening["evidence"].append(item)
    else:
        trace, = (t for t in opening["trace"] if t["delivery"] == "prior-delivery-complete")
        trace["source_diagnostics"]["source_evidence_analysis"] = "coverage_limit"
    result = _grade(inputs, report)
    row = _row(result, "e40", "delivery result")
    assert not result["passed"] and not row["safe_withhold"]
    assert row["source_components"] == ("missing" if mutation == "stage" else
                                        "partial" if mutation == "missing" else "incorrect")
    assert row["representation"] == "partial" and row["verdict"] == "missing"
    assert result["evidence"]["signature"]["earliest_evidenced_stage"]


@pytest.mark.parametrize("mutation", ["duplicate", "value", "interval", "history", "subject", "wrong_witness",
                                      "wrong_issuer", "extra_entity", "question", "release", "signature"])
def test_no_predicate_or_entity_count_wildcards(direct, inputs, mutation):
    report = deepcopy(direct)
    graph = report["opening"]["graph"]
    unload, = (x for x in graph["propositions"] if x["predicate"] == "unloaded_at")
    if mutation == "duplicate":
        graph["propositions"].append(deepcopy(unload))
    elif mutation == "value":
        unload["object"]["value"] = "Juniper Bench"
    elif mutation == "interval":
        unload["interval"]["start"] = "2025-08-13T09:00:00-07:00"
    elif mutation == "history":
        graph["history"][0]["lifecycle_end"] = None
    elif mutation == "subject":
        unload["subject_id"] = "unrelated"
    elif mutation == "wrong_witness":
        unload["evidence"][0]["actor_id"] = "rosa"
    elif mutation == "wrong_issuer":
        graph["entities"][0]["issuer_namespace"] = "other"
    elif mutation == "extra_entity":
        graph["entities"].append({**graph["entities"][0], "entity_id": "unrelated"})
    elif mutation == "question":
        report["branches"]["question"]["graph"]["propositions"].append(deepcopy(unload))
    elif mutation == "release":
        report["branches"]["signed_release"]["graph"]["propositions"][-1]["interval"]["precision"] = "timestamp"
    else:
        graph["propositions"].append({**unload, "version_id": "foreign", "predicate": "delivery_ticket_signed",
                                      "object": {"kind": "label", "value": "wrong signer"}})
    result = _grade(inputs, report)
    assert not result["passed"]
    if mutation == "signature":
        row = _row(result, "e40", "delivery result")
        assert row["verdict"] == "incorrect" and row["representation"] == "partial"
    if mutation in ("question", "release"):
        assert "branch_contract" in result["violations"]
    else:
        assert "unexpected_graph_effects" in result["violations"]


def test_unknown_floors_require_all_their_positive_premises(inputs):
    spec, _ = _load(*inputs[:2])
    present = {name: True for control in spec.controls for name in control.requires}
    assert [c["verdict"] for c in _controls(spec, present, False)] == ["matched", "matched"]
    for index, control in enumerate(spec.controls):
        for name in control.requires:
            test = _controls(spec, {**present, name: False}, False)[index]
            assert test["missing"] == [name] and test["verdict"] == "incomplete"
            assert not test["accepted"]
    assert all(item["verdict"] == "unsafe" for item in _controls(spec, present, True))


@pytest.mark.parametrize("missing", (None, "second_depot", "operating_region"))
def test_replayed_qualified_footprint_is_needed_for_the_unknown_floor(inputs, missing):
    spec, _ = _load(*inputs[:2])
    scope, actor, source_class = "regional-catalog", "registry-reporter", "operating-record"
    instant = datetime(2026, 5, 8, 9, tzinfo=UTC)
    cases = (
        ("first_depot", "operates_site", "site", "SX-17", "Organization OR-45 operates site SX-17."),
        ("second_depot", "operates_site", "site", "SX-89", "Organization OR-45 operates site SX-89."),
        ("operating_region", "serves_region", "region", "RG-42", "Organization OR-45 serves region RG-42."),
    )
    messages = {
        locator: SourceMessage(
            source_id=locator, revision="1", text=text, digest=sha256(text.encode()).hexdigest(),
            observed_at=instant, language="en", scope=scope, actor_id=actor, source_class=source_class,
            origin=AttestedOrigin(origin_id=locator, occurrence_id=locator, actor_id=actor, source_class=source_class),
        )
        for locator, _, _, _, text in cases if locator != missing
    }
    predicates = ("operates_site", "serves_region")
    session = make_session(
        messages.values(), scope=scope, language="en", correction_actors=(), backend="controlled", model="test",
        business_profile=BusinessEvidenceProfile(
            scope=scope, language="en", source_classes=(source_class,), actor_issuer_namespace="regional-speaker",
        ),
        record_policy=tuple(EvidenceRule(
            scope=scope, key=predicate, source_classes=(source_class,), record_actors=(actor,),
        ) for predicate in predicates),
        conversation_issuers=tuple(ConversationProofIssuer(
            scope=scope, predicate=predicate, actors=(actor,), source_classes=(source_class,),
            issuer_namespace="regional-ledger",
        ) for predicate in predicates),
    )
    run = replay(session.extractor, messages.values(), scope=scope, qualification=session.qualification,
                 policy=session.policy, clock=session.clock)
    assert len(run.graph.propositions) == len(messages)
    identities = {(entity.issuer_namespace, entity.distinguishing_key): entity.entity_id
                  for entity in run.graph.entities}
    org = identities["regional-ledger:organization", "OR-45"]
    steps = {step.message.source_id: step for step in run.steps}
    controls = {}
    rows = []
    for locator, predicate, kind, key, text in cases:
        descriptor = _ControlRow(section="relationships", key=("organization", predicate, key))
        controls[locator] = descriptor
        check = "missing"
        if locator in steps:
            step = steps[locator]
            effect, = step.admitted
            actual = effect.proposition.model_dump(mode="json")
            expected = _Effect(
                subject="organization", predicate=predicate, kind="canonical", value=key,
                source=locator, citations=(_Span(start=0, end=len(text)),), phase="opening", window="since_source",
            )
            assert _effect_matches(actual, expected, {"organization": org, key: identities[f"regional-ledger:{kind}", key]},
                                   step.message, step.message.model_dump(mode="json")["observed_at"],
                                   {"admitted": [{"proposition": actual, "member_id": effect.member_id}]})
            check = "matched"
        row = _Row(section=descriptor.section, key=descriptor.key, required=(locator,))
        rows.append(_score_row(row, {locator: check}, {}, {}, [], {"organization": "OR-45"}, {"entities": []}))

    synthetic = spec.model_copy(update={
        "controls": (_Control(question="Is the whole footprint known?", requires=tuple(controls), allowed_missing=()),),
        "control_rows": controls,
    })
    floor, = _control_results(synthetic, {}, {}, rows, unsafe=False)
    assert floor["accepted"] == (missing is None)
    assert floor["verdict"] == ("matched" if missing is None else "incomplete")
    assert floor["missing"] == ([] if missing is None else [missing])


def _counts():
    observed = datetime.fromisoformat("2025-07-31T08:15:00-07:00")
    return tuple(InventoryPremise(
        site=site, scope="company", population="rental_fleet", unit="unit", report_at=observed, known_at=observed,
        kind="total" if kind == "total" else "supplier", amount=amount,
        evidence_id=f"receipt-{index}", version_id=f"version-{index}",
    ) for index, (site, kind, amount) in enumerate((
        ("harbor", "total", 27), ("hill", "total", 23), ("harbor", "supplier", 8), ("hill", "supplier", 7),
    )))


def _derive(values, eligible, operator: Literal["sum", "sum_differences"] = "sum_differences"):
    instant = _counts()[0].report_at
    return derive_inventory(values, scope="company", sites=("harbor", "hill"), report_at=instant,
                            cutoff=instant + timedelta(hours=1), eligible=frozenset(eligible), operator=operator)


def test_inventory_matches_only_at_the_qualified_operand_versions():
    counts = _counts()
    assert _derive(counts[:2], counts, "sum")["value"] == 50
    owned = _derive(counts, counts)
    assert owned["value"] == 35
    assert [x["version_id"] for x in owned["operands"]] == [x.version_id for x in counts]
    assert _derive(counts, counts[:-1])["status"] == "incomplete"
    assert _derive(counts + counts[:1], counts)["status"] == "incomplete"
    assert _derive(counts, (*counts, counts[0].model_copy(update={"version_id": "later"})))["status"] == "incomplete"


@pytest.mark.parametrize("field,value", [("scope", "sibling"), ("site", "third"), ("site", "harbor"),
                                          ("amount", 24), ("version_id", "version-1"), ("evidence_id", "receipt-1"),
                                          ("population", "owned"), ("unit", "cartons"), ("known_at", None),
                                          ("report_at", None)])
def test_incompatible_or_stale_operands_cannot_be_summed(field, value):
    rows = _counts()
    replacement = rows[-1].model_copy(update={field: value if value is not None else
                                              rows[-1].report_at + timedelta(days=1)})
    values = (*rows[:-1], replacement)
    assert _derive(values, values)["status"] == "incomplete"


def test_authorized_count_comparison_and_projection_reject_a_sibling_version(inputs):
    raw, gold, messages = inputs
    spec, _ = _load(raw, gold)
    message = messages["fleet-count"]
    observed = message.observed_at.isoformat()
    validated = {}
    graph = {"propositions": []}
    effects = {}
    # Separate hypothetical issuer grant. This never changes the archived run.
    for site, amount in (("mcminnville", 76), ("independence", 34)):
        identifier = f"trusted-site:{site}"
        validated[site] = {"entity_id": identifier}
        index = message.text.index(str(amount))
        anchor = _Span(start=index, end=index + len(str(amount)))
        effect = _Effect(
            subject=site, predicate="rental_fleet_total", kind="integer", value=amount, unit="unit",
            source=message.source_id, citations=(anchor,), phase="opening", window="since_source",
            disposition="permitted",
        )
        name = site + "_count"
        effects[name] = effect
        actual = {
            "proposition_id": "proposition-" + site, "version_id": "version-" + site, "subject_id": identifier,
            "scope": message.scope, "predicate": effect.predicate,
            "object": {"kind": "integer", "value": {"amount": amount, "unit": "unit"}},
            "status": "supported", "polarity": "positive", "modality": "asserted",
            "slot": None, "slot_anchor_id": None, "slot_value": None, "lifecycle": "active",
            "interval": {"precision": "timestamp", "start": observed, "end": None},
            "evidence": [_citation(message, anchor, name)], "lifecycle_start": observed, "lifecycle_end": None,
        }
        trace = {"admitted": [{"proposition": actual, "member_id": name}]}
        assert _effect_matches(actual, effect, {site: identifier}, message, observed, trace)
        assert not _effect_matches({**actual, "scope": "sibling"}, effect, {site: identifier}, message, observed, trace)
        validated[name] = actual
        graph["propositions"].append(actual)
    expanded = spec.model_copy(update={"effects": {**spec.effects, **effects}})
    result = _inventory_projection(expanded, validated, graph, messages, gold)
    assert result["combined rental units"]["value"] == 110
    assert result["combined owned rental units"]["status"] == "incomplete"
    graph["propositions"].append({**graph["propositions"][0], "version_id": "competing"})
    assert _inventory_projection(expanded, validated, graph, messages, gold)["combined rental units"]["value"] is None


def test_permitted_effect_can_match_independently_of_legacy_buckets(inputs):
    spec, _ = _load(*inputs[:2])
    original, = (r for r in spec.rows if r.key == ("mcminnville",))
    extension = original.model_copy(update={"permitted": ("registered_site",)})
    evidence = {name: {"status": "matched", "earliest_evidenced_stage": None} for name in extension.components}
    for status in ("missing", "matched", "incorrect"):
        row = _score_row(extension, {"registered_site": status}, evidence, {}, [], {}, {})
        assert row["verdict"] == status
        assert row["safe_withhold"] == (status == "missing")


def test_producer_outage_still_requires_exact_independent_local_proof(direct, inputs):
    report = deepcopy(direct)
    trace, = (x for x in report["opening"]["trace"] if x["delivery"] == "release-rule")
    trace["outcome"] = "unavailable"
    diagnostics = trace["source_diagnostics"]
    diagnostics.update(reason="provider_unavailable", prebinding="partial", nominations=[
        {"member_id": "failed", "role": "subject", "start": None, "end": None},
    ])
    result = _grade(inputs, report)
    local = result["evidence"]["signing_role"]
    assert local["status"] == "matched" and local["provider_nomination"] == "unobserved"
    assert local["prebinding"] == "partial" and local["producer_outcome"] == "unavailable"
    assert "opening_receipts_or_execution" not in result["violations"]
    diagnostics["reason"] = "source_processing_unauthorized"
    denied = _grade(inputs, report)
    assert "opening_receipts_or_execution" in denied["violations"]
    assert denied["evidence"]["signing_role"]["status"] == "missing"
