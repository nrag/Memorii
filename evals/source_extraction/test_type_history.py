"""Independent histories and source-level regressions for offline discovery and look-back."""
import json

import pytest
from memorii.core.semantic_ingestion.business_type_history import BusinessTypeHistory
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
)
from memorii.core.semantic_ingestion.semantic_type_review import prepare_type_review
from test_semantic_typing import _example
from test_type_catalogue import _answers, _entry


def _history():
    return BusinessTypeHistory("private-scope", lambda _: True)


def _original(graph, day, label="cristal", **options):
    message, control = _entry(day, label, **options)
    review = prepare_type_review(message, control, control)
    answers = _answers(review) if review.pages else ()
    return graph.advance(review, control, {"opinion": answers}, retained=())


def _business(graph, day, name, subtype, *, support=True, field=False, shape="exact",
              recovered=False, **kwargs):
    message, control = _example(day, name, "atributo", field=field, **kwargs)
    if shape != "exact":
        control = control.model_copy(update={"entities": (), "relationships": ()})
        if shape == "nested":
            control = prepare_catalogue(message, control, (), ()).bind(CatalogueReply(mentions=[
                CatalogueMention(quote=message.text, occurrence=1, label="proceso"),
            ])).expanded
    review = prepare_type_review(message, control, control, recovered=recovered)
    pages = []
    for page in review.pages:
        entities = []
        for n, i in enumerate(page.page.entities, 1):
            span = control.entities[i].span
            row: dict[str, str | int | None] = {
                "index": n, "description": None, "function": None, "parent_type": None,
                "evidence": None, "occurrence": None, "label": None,
            }
            if span.quote == name:
                row.update(description="objeto observado", parent_type="cristal", label=subtype,
                           evidence=name, occurrence=1)
            entities.append(row)
        pages.append(page.bind(json.dumps({"entities": entities}), describe=True))
    return graph.advance(review, control, {"one": tuple(pages), "two": tuple(pages)},
                         retained=control.source_evidence, recovered=recovered,
                         supported=frozenset(r.member_id for r in control.relationships) if support else frozenset())


def test_context_requires_distinct_bound_roles_or_supported_relationships_and_keeps_subtype():
    graph = _history()
    _business(graph, 1, "Aria", "berilo", field=True, support=False)
    _business(graph, 2, "Cielo", "granate")
    frozen = _original(graph, 3, "desconocido")
    assert graph.snapshot("source-3", business=False).result == frozen
    view = graph.snapshot("source-3", business=True)
    edit, = view.revisions
    assert edit.canonical == "cristal" and edit.subtype == "azurita"
    assert edit.citation.quote == "gema azul"
    assert {w.source for w in edit.witnesses} == {"input-1", "input-2"}
    assert all(w.basis == "description" and w.citation == w.span for w in edit.witnesses)
    assert view.result.relationships == frozen.relationships
    assert view.result.entities[0].identity == "unresolved"


@pytest.mark.parametrize("kwargs", [
    {"support": False}, {"actor": "speaker-1"}, {"origin": "input-1"}, {"negative": True},
    {"language": "fr"}, {"subtype": "berilo"}, {"name": "Aria"},
])
def test_unusable_evidence_cannot_teach_a_class(kwargs):
    graph = _history()
    _business(graph, 1, "Aria", "berilo")
    _business(graph, 2, **{"name": "Cielo", "subtype": "granate", **kwargs})
    original = _original(graph, 3, "desconocido")
    assert graph.snapshot("source-3", business=True).result == original


def test_two_later_messages_revise_one_fork_without_changing_original_or_other_ending():
    graph = _history()
    frozen = _original(graph, 1, "desconocido")
    _original(graph, 2)
    before = graph.snapshot("source-1", business=False)
    assert before.result == frozen and not before.revisions
    a, b = graph.fork(), graph.fork()
    _original(a, 3)
    _original(b, 4, "otro")
    revised = a.snapshot("source-1", business=False)
    assert revised.result.entities[0].proposed_type == "cristal"
    assert [w.source for w in revised.revisions[0].witnesses] == ["source-2", "source-3"]
    assert graph.snapshot("source-1", business=False) == b.snapshot("source-1", business=False) == before
    assert before.result.entities[0].proposed_type == "desconocido"


def test_new_evidence_never_teaches_from_own_origin_or_a_relay():
    graph = _history()
    initial = _original(graph, 1, "desconocido")
    _original(graph, 2, origin="source-1")
    _original(graph, 3, relay=True)
    _original(graph, 4)
    assert graph.snapshot("source-1", business=True).result == initial


def test_recovery_needs_two_independent_field_repetitions_and_does_not_link_identity():
    graph = _history()
    initial = _business(graph, 1, "Aria", "berilo", field=True, shape="missing")
    _business(graph, 2, "Aria", "berilo", field=True)
    assert graph.snapshot("input-1", business=True, recover=True).result == initial
    _business(graph, 3, "Aria", "berilo", field=True)
    assert graph.snapshot("input-1", business=True).result == initial
    recovered = graph.snapshot("input-1", business=True, recover=True)
    mention, = recovered.result.entities
    assert mention.span.quote == "Aria" and mention.identity == "unresolved"
    assert mention.evidence[0].source_id == "input-1" and mention.evidence[0].span == mention.span
    assert not recovered.result.relationships


def test_protected_nested_span_is_only_a_review_hint():
    graph = _history()
    original = _business(graph, 1, "Aria", "berilo", field=True, shape="nested", recovered=True)
    _business(graph, 2, "Aria", "berilo", field=True)
    assert graph.nested_hints() == ()
    _business(graph, 3, "Aria", "berilo", field=True)
    (target, first, second), = graph.nested_hints()
    assert target.span.quote == "Aria" and (first.source, second.source) == ("input-2", "input-3")
    assert graph.snapshot("input-1", business=True, recover=True).result == original


def test_denial_revokes_current_and_forked_views_and_failed_advance_is_atomic():
    revoked = set()
    graph = BusinessTypeHistory("private-scope", lambda message: message.source_id not in revoked)
    _business(graph, 1, "Aria", "berilo", field=True)
    _, other = _example(2, "Cielo", "otro", field=True)
    message, control = _entry(3)
    review = prepare_type_review(message, control, control)
    with pytest.raises(ValueError, match="Unbound"):
        graph.advance(review, control, {"opinion": _answers(review)}, retained=other.source_evidence)
    with pytest.raises(ValueError, match="Unknown"):
        graph.snapshot("source-3", business=True)
    fork = graph.fork()
    revoked.add("input-1")
    with pytest.raises(PermissionError):
        fork.snapshot("input-1", business=True)
    with pytest.raises(PermissionError):
        graph.nested_hints()
