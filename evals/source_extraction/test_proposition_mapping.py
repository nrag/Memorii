"""Local tests for partial propositions, candidate history and literal evidence."""
from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from unittest.mock import Mock

import pytest
from belief_worlds import proposition_comparison as runner
from belief_worlds.diagnostic_history import Prefix
from belief_worlds.proposition_history import History
from memorii.core.semantic_ingestion.proposition_mapping import (
    PriorCandidate,
    Proposition,
    PropositionMapping,
    cited_value,
)
from memorii.core.semantic_ingestion.relationship_evidence import literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldValue,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_schema_population import _cohort


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


@pytest.fixture()
def example(cohort):
    source = next(iter(cohort.messages.values()))
    text = "El lote 31. Luz toca Alba. Tiene 1 copia."
    message = source.model_copy(update={"text": text, "digest": sha256(text.encode()).hexdigest()})
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "performer": {"references": {}, "values": {}},
        "work": {"references": {"played_by": ["performer"]}, "values": {"copies": "integer"}},
    }}))
    compiler = SchemaPopulation.prepare(message, (
        CatalogueMention(quote="Luz", occurrence=1, label="performer"),
        CatalogueMention(quote="Alba", occurrence=1, label="work"),
    ), schema)
    proof = literal_span(text, "Luz toca Alba", 1)
    more = literal_span(text, "Tiene 1 copia", 1)
    assert proof and more
    plan = PropositionMapping(compiler, (Proposition(proof, ()), Proposition(more, ())), 1, ())
    common = {"owner": 2, "occurrence": 1, "polarity": "positive", "modality": "asserted", "attribution": None}
    slots = {slot.name: i for i, slot in enumerate(compiler.fields, 1)}
    return plan, schema, {
        "references": [{**common, "proposition": 1, "target": 1, "slot": slots["played_by"],
                        "evidence": proof.quote}],
        "values": [{**common, "proposition": 2, "slot": slots["copies"], "evidence": more.quote,
                    "value": "1", "normalized": 1, "value_occurrence": 1}],
        "identities": [], "unresolved": [],
    }


def test_property_in_later_proposition_keeps_both_owner_and_literal(example):
    plan, schema, reply = example
    message = plan.compiler.message
    req = runner._request(plan, Prefix.empty({message.source_id: message}, reviewed=False), schema)
    req.check()
    result = req.bind(json.dumps(reply))
    assert result.details["proposals"].value_edits == ((1, 1, 2),)
    original, repaired = result.details["pair"]
    assert original.details["rejections"] == ["value/1/owner_outside_claim"]
    assert len(repaired.view.relationships) == 1
    prop, = repaired.details["properties"]
    assert prop["evidence"]["quote"] == "Alba. Tiene 1 copia"
    assert prop["value"]["start"] == message.text.rindex("1")
    assert repaired.view.relationships[0].qualification == "unverified"
    assert [row["bound"] for row in runner._dispositions(
        result.details["proposals"], reply, repaired, {})] == [True, True]


@pytest.mark.parametrize("text,occurrence", [("31", 1), ("1 y 1", 5), ("3", 1)])
def test_numeric_substrings_and_ambiguous_candidates_never_supply_a_value(example, text, occurrence):
    _, _, reply = example
    value = reply["values"][0]
    value.pop("proposition")
    row = FieldValue.model_validate({**value, "value_occurrence": occurrence, "evidence": text})
    assert cited_value(text, row) is None


def test_each_proposition_requires_one_disposition(example):
    plan, _, reply = example
    abstention = {"proposition": 2, "reason": "insufficient"}
    with pytest.raises(ValueError, match="Every proposition"):
        plan.bind(json.dumps({**reply, "values": []}))
    with pytest.raises(ValueError, match="Every proposition"):
        plan.bind(json.dumps({**reply, "unresolved": [abstention]}))
    with pytest.raises(ValueError, match="Every proposition"):
        plan.bind(json.dumps({**reply, "values": [], "unresolved": [abstention, abstention]}))
    assert plan.bind(json.dumps({**reply, "values": [], "unresolved": [abstention]})).population.references
    reply["references"][0]["evidence"] = "Tiene 1 copia"
    bound = plan.bind(json.dumps(reply))
    assert not bound.population.references and bound.rejected == ((1, "unbound_proposition_evidence"),)


def test_prior_is_cited_same_type_and_cannot_substitute_for_local_participants(example):
    plan, _, reply = example
    hint = PriorCandidate("Alba", "work", 1, ("played_by",))
    plan = replace(plan, prior=(hint,))
    match = {"mention": 2, "prior": 1, "evidence": "Luz toca Alba", "occurrence": 1}
    reply["identities"] = [match]
    assert plan.bind(json.dumps(reply)).identities == ((2, 1),)
    for invalid in ({"evidence": "Alba"}, {"mention": 1}, {"prior": 2}, {"evidence": "Luz"}):
        with pytest.raises(ValueError):
            plan.bind(json.dumps({**reply, "identities": [{**match, **invalid}]}))
    with pytest.raises(ValueError, match="repeated"):
        plan.bind(json.dumps({**reply, "identities": [match, match]}))


def test_prefix_is_scoped_ordered_and_forks_without_sibling_access(cohort):
    first, second, third = list(cohort.messages.values())[:3]
    history = History(Prefix.empty(cohort.messages, reviewed=False))
    view = cohort.reviews[first.source_id].typed.expanded
    history = history.advance(first, view, (), ())
    _, options = history.query(second, {e.proposed_type for e in view.entities})
    assert options and {item.source for item in options} == {first.source_id}
    branch = history.fork().advance(second, cohort.reviews[second.source_id].typed.expanded, options, ())
    assert branch.prefix.past == (first, second)
    assert history.fork().prefix.past == (first,)
    assert history.query(third, {options[0].hint.label})[1]
    with pytest.raises(ValueError):
        history.query(first, set())
    with pytest.raises(ValueError):
        history.query(second.model_copy(update={"scope": "elsewhere"}), set())
    with pytest.raises(ValueError, match="Reviewed"):
        History(Prefix.empty(cohort.messages, reviewed=True)).query(first, set())


def test_live_projection_never_injects_fake_transport(tmp_path):
    with pytest.raises(ValueError, match="inject"):
        runner.run(tmp_path, live=True, opener=Mock())
