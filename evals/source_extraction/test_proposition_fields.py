"""Synthetic source occurrences for the supplemental field filter."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from belief_worlds.object_population import missing_pages
from belief_worlds.population_binding import bind_pair
from belief_worlds.population_trial import _request
from belief_worlds.proposition_fields import PropositionFields
from belief_worlds.referent_recovery import PAGE_SIZE
from memorii.core.semantic_ingestion.proposition_mapping import Proposition
from memorii.core.semantic_ingestion.referent_fields import FieldExamination, Question
from memorii.core.semantic_ingestion.relationship_evidence import literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_mention_grouping import _mention, _message

_TEXT = "Ciclo Luz estrena Uno y Dos. Ciclo Luz estrena Uno y Tres."


def _span(quote, occurrence=1):
    span = literal_span(_TEXT, quote, occurrence)
    assert span is not None
    return span


def _catalogue(count=1):
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "ciclo": {"references": {f"pieza_{i}": ["obra"] for i in range(count)}, "values": {}},
        "obra": {"references": {}, "values": {}},
    }}))
    mentions = (_mention("Luz", 1, "ciclo"), _mention("Uno", 1, "obra"), _mention("Dos", 1, "obra"),
                _mention("Luz", 2, "ciclo"), _mention("Uno", 2, "obra"), _mention("Tres", 1, "obra"))
    return SchemaPopulation.prepare(_message(_TEXT), mentions, schema), schema


def _reference(**changes):
    row = {"owner": 1, "slot": 1, "target": 2, "evidence": "estrena", "occurrence": 1,
           "attribution": None, "polarity": "positive", "modality": "asserted"}
    return FieldReference.model_validate(row | changes)


@pytest.fixture
def filtered():
    compiler, _ = _catalogue()
    propositions = (
        Proposition(_span("Ciclo Luz estrena Uno y Dos"), ((_span("Ciclo Luz"), "programa"),)),
        Proposition(_span("Luz estrena Uno"), ()),
        # The second owner and its targets are never fully covered together.
        Proposition(_span("Ciclo Luz estrena Un", 2), ()),
        Proposition(_span("uz estrena Uno y Tres"), ()),
    )
    return PropositionFields.prepare(compiler, propositions, list(FieldExamination.pages(compiler)))


def test_shared_proof_uses_refined_spans_without_joining_repeated_names_or_partial_proofs(filtered):
    page, = filtered.pages
    assert page.questions == (Question(1, 1, (2, 3)),)
    assert filtered.audit == {
        "questions_before": 2, "targets_before": 8, "questions_after": 1, "targets_after": 2,
        "witnesses": [
            {"owner": 1, "slot": 1, "target": 2, "propositions": [1, 2]},
            {"owner": 1, "slot": 1, "target": 3, "propositions": [1]},
        ],
    }
    assert filtered.accepts(_reference(evidence="Dos. Ciclo"))
    assert filtered.accepts(_reference(target=3))


@pytest.mark.parametrize("changes", [
    {"occurrence": 2}, {"occurrence": 3}, {"evidence": "."}, {"evidence": "invented"}, {"evidence": " "},
    {"owner": 4}, {"target": 5}, {"slot": 2}, {"owner": 2, "target": 1},
])
def test_only_offered_direction_slot_target_and_overlapping_literal_occurrence_are_eligible(filtered, changes):
    assert not filtered.accepts(_reference(**changes))


def test_missing_siblings_repage_without_reintroducing_bound_triples():
    compiler, schema = _catalogue(PAGE_SIZE + 1)
    request = _request(compiler.message, compiler.mentions, schema)
    joint = PopulationReply(references=[_reference(owner=4, target=5, occurrence=2)], values=[])
    _, repaired, _ = bind_pair(request, schema, joint.model_dump_json())
    pages = missing_pages(compiler, joint, repaired)
    proof = Proposition(_span("Ciclo Luz estrena Uno y Tres"), ())
    result = PropositionFields.prepare(compiler, (proof,), pages)
    assert [len(p.questions) for p in result.pages] == [PAGE_SIZE, 1]
    questions = [q for p in result.pages for q in p.questions]
    assert questions[0] == Question(4, 1, (6,))
    assert questions[1:] == [Question(4, i, (5, 6)) for i in range(2, PAGE_SIZE + 2)]
    assert not result.accepts(joint.references[0])
    assert not PropositionFields.prepare(compiler, (), pages).pages


def test_citation_overlap_leaves_both_endpoint_checks_to_the_binder(filtered):
    compiler, schema = _catalogue()
    request = _request(compiler.message, compiler.mentions, schema)
    ref = _reference()
    assert filtered.accepts(ref)
    reply = PopulationReply(references=[ref], values=[])
    original, repaired, _ = bind_pair(request, schema, reply.model_dump_json())
    assert not original.view.relationships
    assert repaired.view.relationships[0].span == _span("Luz estrena Uno")
    # This overlaps the first proposition but quotes the other owner occurrence.
    ambiguous = _reference(evidence="Dos. Ciclo Luz")
    assert filtered.accepts(ambiguous)
    reply = PopulationReply(references=[ambiguous], values=[])
    _, rejected, _ = bind_pair(request, schema, reply.model_dump_json())
    assert not rejected.view.relationships


def test_other_sources_and_malformed_proofs_or_questions_fail_closed():
    compiler, _ = _catalogue()
    page, = FieldExamination.pages(compiler)
    proof = _span("Luz estrena Uno")
    foreign = replace(compiler, message=compiler.message.model_copy(update={"source_id": "other"}))
    with pytest.raises(ValueError, match="different source"):
        PropositionFields.prepare(compiler, (), [replace(page, compiler=foreign)])
    invalid = proof.model_copy(update={"quote": "?" * len(proof.quote)})
    with pytest.raises(ValueError, match="literal"):
        PropositionFields.prepare(compiler, (Proposition(invalid, ()),), [page])
    with pytest.raises(ValueError, match="outside"):
        PropositionFields.prepare(compiler, (Proposition(proof, ((_span("Uno", 2), "obra"),)),), [page])
    for targets in ((0,), (1,), (2, 2), (7,)):
        with pytest.raises(ValueError, match="field question"):
            PropositionFields.prepare(compiler, (), [replace(page, questions=(Question(1, 1, targets),))])
