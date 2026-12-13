"""Independent names, classes and relation positions for semantic type replay."""
from datetime import timedelta

import pytest
from memorii.core.semantic_ingestion.attributed_observations import (
    AttributedObservations,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BusinessRole,
    BusinessStatement,
    ObservedActor,
    SourceEvidence,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    Link,
    LinkReply,
)
from test_relationship_occurrences import _message, _result


def _example(day, name, label, *, actor=None, language="es", origin=None, reverse=False,
             predicate="trabaja en", peer="colectivo", negative=False, field=False):
    key = f"input-{day}"
    speaker = actor or f"speaker-{day}"
    text = f"Luz opera {name}"
    original = _message(text)
    message = original.model_copy(update={
        "observed_at": original.observed_at + timedelta(days=day), "source_id": key,
        "actor_id": speaker, "language": language, "source_class": "note",
        "origin": AttestedOrigin(origin_id=origin or key, occurrence_id=origin or key,
                                 actor_id=speaker, source_class="note"),
    })
    base = _result(message)
    if field:
        bound = BusinessStatement(
            kind="site_operator", family="site", modality="reported", polarity="positive",
            actor=ObservedActor(scope=message.scope, issuer_namespace="archive", actor_id=speaker),
            roles=(BusinessRole(role="operator", span=SourceSpan(start=0, end=3, quote="Luz")),
                   BusinessRole(role="site", span=SourceSpan(start=10, end=len(text), quote=name))),
        )
        observation = SourceEvidence(
            occurrence_id=key, source=SourceReference.from_message(message), origin=message.origin,
            spans=(SourceSpan(start=0, end=len(text), quote=text), *(r.span for r in bound.roles)),
            business_statement=bound,
        )
        base = base.model_copy(update={"source_evidence": (observation,)})
    catalogue = prepare_catalogue(message, base, (), ()).bind(CatalogueReply(mentions=[
        CatalogueMention(quote="Luz", occurrence=1, label=peer),
        CatalogueMention(quote=name, occurrence=1, label=label),
    ]))
    answer = Link(subject=2 if reverse else 1, object=1 if reverse else 2, predicate=predicate,
                  polarity="negative" if negative else "positive", modality="asserted",
                  evidence=message.text, occurrence=1, attribution=None)
    result = catalogue.bind(LinkReply(relationships=[answer]))
    assert not result.rejections
    return message, result.combined


def _graph():
    return AttributedObservations("private-scope", lambda _: True)


def _advance(graph, day, name, label="estación de luz", *, supported=True, retain=True,
             protected=False, **options):
    message, candidate = _example(day, name, label, **options)
    graph.advance(
        message, candidate, retained=candidate.source_evidence if retain else (),
        supported=frozenset({candidate.relationships[0].member_id}) if supported else frozenset(),
        aliases=(candidate.entities[1],) if protected else (),
    )
    return message, candidate


def test_exact_declared_operand_is_a_first_encounter_suggestion_only():
    graph = _graph()
    message, control = _advance(graph, 0, "Faro", "otro", field=True, supported=False)
    view = graph.semantic_types(message, control)
    assert view.declarations == view.combined and view.analogies == control
    assert view.combined.entities[0] == control.entities[0]
    assert view.combined.entities[1] == control.entities[1].model_copy(update={"proposed_type": "site"})
    assert view.combined.relationships == control.relationships and view.combined.source_evidence == control.source_evidence
    decision, = view.decisions
    assert decision.witnesses[0].span == decision.span == (10, 14)
    assert control.entities[1].proposed_type == "otro" and not graph.review()[0][1].reviewed_support
    assert graph.semantic_types(message, control, excluded=frozenset({decision.member})).combined == control


@pytest.mark.parametrize("options", [{"retain": False}, {"protected": True}])
def test_absent_or_protected_operand_cannot_be_retyped(options):
    graph = _graph()
    message, control = _advance(graph, 0, "Arco", field=True, **options)
    assert graph.semantic_types(message, control).combined == control


def test_two_independent_examples_generalize_to_unseen_name_without_mutating_graph():
    graph = _graph()
    _advance(graph, 0, "Sol")
    _advance(graph, 1, "Luna")
    sibling = graph.fork()
    message, candidate = _advance(graph, 2, "Vía", "sin clase", predicate="trabaja_en")
    before = graph.review()
    result = graph.semantic_types(message, candidate)
    assert result.combined.entities[1].proposed_type == "estación_de_luz"
    assert result.declarations == candidate and result.analogies == result.combined
    assert result.combined.relationships == candidate.relationships
    assert {w.source_id for w in result.decisions[0].witnesses} == {"input-0", "input-1"}
    assert graph.review() == before and len(sibling.review()) == 2
    with pytest.raises(ValueError, match="current delivery"):
        sibling.semantic_types(message, candidate)
    # A prior semantic suggestion must never become training material for its own successors.
    latest, control = _advance(graph, 3, "Río", "otro")
    abstention = graph.semantic_types(latest, control)
    assert abstention.combined == control and abstention.decisions[0].reason == "conflict"


@pytest.mark.parametrize("options", [
    {"actor": "speaker-0"}, {"origin": "input-0"}, {"language": "fr"}, {"supported": False},
    {"reverse": True}, {"negative": True}, {"peer": "otro"}, {"predicate": "viaja"},
    {"protected": True}, {"name": "Sol"}, {"name": "Vía"},
])
def test_lack_of_independent_comparable_support_preserves_the_current_type(options):
    graph = _graph()
    _advance(graph, 0, "Sol")
    _advance(graph, 1, **{"name": "Luna", **options})
    message, candidate = _advance(graph, 2, "Vía", "otro")
    result = graph.semantic_types(message, candidate)
    assert result.combined == candidate and result.analogies == candidate
    assert all(d.reason == "insufficient" for d in result.decisions)


def test_conflicting_contract_and_relational_witnesses_are_visible_but_abstain():
    graph = _graph()
    _advance(graph, 0, "Sol")
    _advance(graph, 1, "Luna")
    message, candidate = _advance(graph, 2, "Vía", "otro", field=True)
    result = graph.semantic_types(message, candidate)
    assert result.declarations.entities[1].proposed_type == "site"
    assert result.analogies.entities[1].proposed_type == "estación_de_luz"
    assert result.decisions[0].reason == "conflict" and result.combined == candidate


def test_type_read_rechecks_authorization_and_exact_delivery():
    allowed = {"input-0", "input-1"}
    graph = AttributedObservations("private-scope", lambda m: m.source_id in allowed)
    _advance(graph, 0, "Sol")
    message, candidate = _advance(graph, 1, "Luna")
    with pytest.raises(ValueError, match="differ"):
        graph.semantic_types(message, candidate.model_copy(update={"entities": tuple(reversed(candidate.entities))}))
    allowed.remove("input-0")
    with pytest.raises(PermissionError):
        graph.semantic_types(message, candidate)
