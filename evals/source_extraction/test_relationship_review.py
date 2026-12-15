"""Independent direct comparisons with arbitrary symbols and repeated source occurrences."""
from __future__ import annotations

import json
from unittest.mock import Mock

import pytest
from belief_worlds import object_comparison, object_pairs, review_pages
from belief_worlds.contextual_population import _verification_key
from belief_worlds.diagnostic_requests import Result
from belief_worlds.object_archive import Control
from belief_worlds.occurrence_population import _bind
from belief_worlds.relationship_review import SINGLE, _review
from memorii.core.semantic_ingestion.proposition_mapping import Proposition
from memorii.core.semantic_ingestion.relationship_evidence import literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    MentionGroupingReply,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_mention_grouping import _mention, _message
from test_population_verification import _SUPPORT, _discovery


def _select(*, already=False, last_only=False, invalid=False):
    message = _message("云 松. 雲 松 竹.")
    schema = BusinessSchema.parse('{"objects":{"arte":{"values":{},"references":{"cita":["arte"]}}}}')
    mentions = tuple(_mention(word, n, "arte") for word, n in (("云", 1), ("松", 1), ("雲", 1), ("松", 2), ("竹", 1)))
    full = SchemaPopulation.prepare(message, mentions, schema)
    groups = MentionGroupingReply.model_validate({"groups": [
        {"representative": 1, "aliases": [3], "evidence": message.text, "occurrence": 1},
        {"representative": 2, "aliases": [3 if invalid else 4], "evidence": message.text, "occurrence": 1},
    ]})
    link = FieldReference(owner=1, slot=1, target=2, evidence="云 松", occurrence=1,
                          polarity="positive", modality="asserted", attribution=None)
    reply = PopulationReply(references=[link] if already else [], values=[])
    _, fixed, _ = _bind(full, schema, reply)
    proof = literal_span(message.text, "雲 松 竹" if last_only else message.text, 1)
    assert proof is not None
    audit = {}
    fields = object_pairs.select(full, (Proposition(proof, ()),), groups, reply, fixed, audit)
    assert tuple(m.span.quote for m in fixed.view.entities) == tuple(m.quote for m in mentions)
    return fields, audit


def test_one_witness_per_distinct_open_direction_and_sibling_target():
    fields, audit = _select()
    assert audit["objects"] == 3 and audit["aliases"] == 2
    assert audit["eligible"] == 20 and audit["self_pairs"] == 4
    assert audit["redundant"] == 10 and audit["selected"] == 6
    assert [(q.owner, q.targets) for p in fields.pages for q in p.questions] == [
        (1, (2, 5)), (2, (1, 5)), (5, (1, 2))]
    _, bound = _select(already=True)
    assert bound["already_bound"] == 3 and bound["selected"] == 5
    assert [1, 1, 2] not in [w["identity"] for w in bound["witnesses"]]
    assert [2, 1, 1] in [w["identity"] for w in bound["witnesses"]]
    with pytest.raises(ValueError, match="Repeated group member"):
        _select(invalid=True)


def test_alias_witness_never_transfers_proof_to_an_earlier_occurrence():
    fields, audit = _select(last_only=True)
    assert audit["alias_witnesses"] == 6
    link = FieldReference(owner=3, slot=1, target=4, evidence="雲 松", occurrence=1,
                          polarity="positive", modality="asserted", attribution=None)
    assert fields.accepts(link)
    assert not fields.accepts(link.model_copy(update={"owner": 1}))
    assert not fields.accepts(link.model_copy(update={"evidence": "云 松"}))


def _response(page, *rows):
    return review_pages.Response(page.digest, json.dumps({"decisions": list(rows)}))


def test_rebase_only_indices_and_check_all_pages_before_screening():
    graph = _discovery(slots=(1, 2, 3))
    first, last = review_pages.prepare(graph, size=2)
    assert first.graph.new_links + last.graph.new_links == graph.new_links
    rows = graph.observation()["relationships"]
    assert isinstance(rows, list)
    assert last.request.observation["relationships"] == [{**rows[2], "index": 1}]
    reject = {**_SUPPORT, "verdict": "unsupported", "evidence": None, "force": False}
    answers = (_response(first, {**reject, "index": 2}, _SUPPORT), _response(last, _SUPPORT))
    result = review_pages.screen(graph, answers, size=2)
    assert result.screened.relationships == graph.new_links[::2]
    assert [v.index for v in result.decisions] == [1, 2, 3]
    for wrong in (answers[::-1], answers[:1], (*answers, answers[1]),
                  (answers[0], _response(last, {**_SUPPORT, "evidence": "Vale"})),
                  (_response(first, _SUPPORT, _SUPPORT), answers[1])):
        with pytest.raises(ValueError):
            review_pages.screen(graph, wrong, size=2)
    with pytest.raises(ValueError, match="another page"):
        review_pages.screen(_discovery(slots=(1, 2, 3), revision="next"), answers, size=2)


def test_typed_batch_comes_only_from_declared_direction_and_retains_all_checks():
    graph = _discovery()
    schema = BusinessSchema.parse('{"objects":{"artist":{"values":{},"references":'
                                  '{"arranged":["piece","artist"],"composed":["piece"]}},'
                                  '"piece":{"references":{},"values":{}}}}')
    original = graph.observation()
    page, = review_pages.prepare(graph, schema=schema)
    assert page.request.stage == "verify_typed" and graph.observation() == original
    before, after = original["relationships"], page.request.observation["relationships"]
    assert isinstance(before, list) and isinstance(after, list)
    for old, row in zip(before, after, strict=True):
        assert row == {**old, "subject_type": "artist", "object_type": "piece",
                       "definition": {"name": old["predicate"], "owner_type": "artist",
                                      "targets": schema.objects["artist"].references[old["predicate"]]}}
    with pytest.raises(ValueError, match="inconsistent support"):
        page.request.bind(_response(page, _SUPPORT, {**_SUPPORT, "index": 2, "identity": False}).text)
    with pytest.raises(ValueError, match="one verification"):
        review_pages.prepare(graph, size=1, schema=schema)
    schema.objects["artist"].references.pop("composed")
    with pytest.raises(ValueError, match="directed reference"):
        review_pages.prepare(graph, schema=schema)


def test_partial_review_withholds_whole_source_and_does_not_skip_later_pages():
    graph = _discovery()
    fixed = Result(graph.combined, graph, {"properties": [], "rejections": []})
    control = Control(PopulationReply(references=[], values=[]), (fixed, fixed), {}, _verification_key(graph), [])
    key = graph.catalogue.message.source_id
    runner = Mock(report={"mode": "controlled", "cases": {key: {SINGLE: {}}}},
                  stages={s: {SINGLE: {}} for s in ("original", "repaired", "screened")})
    _, last = review_pages.prepare(graph, size=1)
    runner.request.side_effect = [None, last.request.bind(_response(last, _SUPPORT).text)]
    _review(runner, key, SINGLE, control)
    assert runner.request.call_count == 2 and not runner.stages["screened"][SINGLE]
    assert runner.report["cases"][key][SINGLE]["verification"] == "incomplete"
    assert runner.stages["repaired"][SINGLE][key] == graph.combined


def test_arms_cannot_be_stacked():
    with pytest.raises(ValueError, match="one comparison"):
        object_comparison.run(review=True, preserve_mentions=True)
