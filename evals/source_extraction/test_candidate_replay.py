"""Offline vocabulary, advisory claim and prefix boundaries on arbitrary occurrences."""
from dataclasses import replace
from datetime import timedelta

import pytest
from belief_worlds import candidate_replay
from belief_worlds.candidate_inputs import CandidateInput, Receipt, _read, load_receipt
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    Polarity,
    PriorAssessment,
)
from memorii.core.semantic_ingestion.grounded_candidates import GroundedCandidates
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    Link,
    LinkReply,
)
from test_relationship_occurrences import _message, _result


def _sample(key, label="nube verde", predicate="gira hacia", *, polarity: Polarity = "positive", origin=None,
            language="es", reversed_roles=False):
    speaker = f"speaker-{key}"
    message = _message("Ada gira hacia Mar.").model_copy(update={
        "source_id": key, "language": language, "actor_id": speaker, "source_class": "note",
        "origin": AttestedOrigin(origin_id=origin or key, occurrence_id=origin or key,
                                 actor_id=speaker, source_class="note"),
    })
    catalogue = prepare_catalogue(message, _result(message), (), ()).bind(CatalogueReply(mentions=[
        CatalogueMention(quote="Ada", occurrence=1, label=label),
        CatalogueMention(quote="Mar", occurrence=1, label="MX/α-33"),
    ]))
    a, b = (2, 1) if reversed_roles else (1, 2)
    answer = Link(subject=a, object=b, predicate=predicate, polarity=polarity, modality="asserted",
                  evidence=message.text, occurrence=1, attribution=None)
    discovery = catalogue.bind(LinkReply(relationships=[answer]))
    assert not discovery.rejections
    return message, discovery.combined


def _graph():
    return GroundedCandidates("private-scope", lambda _: True)


def test_detached_terms_require_comparable_independent_origins_and_keep_advice_local():
    graph = _graph()
    source, control = _sample("first")
    member = control.relationships[0].member_id
    result = graph.advance(source, control, supported=frozenset({member}))
    assert result.layer.claims[0].reviewed_support
    assert result.layer.claims[0].proposal.predicate == "gira hacia"
    assert result.normalized.relationships[0].predicate == "gira_hacia"
    assert result.normalized.relationships[0].qualification == "unverified"
    assert result.normalized.entities[1].proposed_type == "MX/α-33"
    assert len(result.spelling_edits) == 2 and not result.contextual_edits
    graph.advance(*_sample("copy", origin="first"))
    assert not graph.preview(*_sample("next", "cometa")).contextual_edits
    graph.advance(*_sample("second"))
    target = _sample("next", "cometa")
    guess = graph.preview(*target)
    assert guess.normalized.entities[0].proposed_type == "nube_verde"
    assert guess.contextual_edits == (target[1].entities[0].member_id,)
    assert not guess.layer.claims[0].reviewed_support
    assert target[1].entities[0].proposed_type == "cometa"
    assert len(guess.prior) == 3 and len(graph.layers()) == 3
    assert len({hit.source.actor_id for hit in guess.prior}) == 3
    for other_case in (_sample("other", "cometa", polarity="negative"),
                       _sample("other", "cometa", reversed_roles=True),
                       _sample("other", "cometa", language="fr")):
        assert not graph.preview(*other_case).contextual_edits
    other = graph.preview(*_sample("other", predicate="gira desde"))
    assert other.alternatives[0][1] == ("gira_hacia",)
    assert other.normalized.relationships[0].predicate == "gira_desde"
    left, right = graph.fork(), graph.fork()
    left.advance(*_sample("conflict", label="constelación"))
    disputed = left.preview(*target)
    assert disputed.conflicts and not disputed.contextual_edits
    assert right.preview(*target) == graph.preview(*target) == guess


def test_disputed_protected_detached_and_recovered_never_supply_vocabulary_edits():
    graph = _graph()
    message, control = _sample("seed")
    first, second = control.entities
    for changes in ({"type_assessment": PriorAssessment(status="disputed")}, {"disposition": "link"}):
        protected = control.model_copy(update={"entities": (first.model_copy(update=changes), second)})
        assert not graph.preview(message, protected).spelling_edits
    assert not graph.preview(message, control, aliases=(first,)).spelling_edits
    with pytest.raises(ValueError, match="Recovered mentions"):
        graph.advance(message, control, recovered=True)
    solo = control.model_copy(update={"relationships": ()})
    assert graph.advance(message, solo, recovered=True).normalized == solo
    assert not any(m.editable for m in graph.layers()[0].mentions)


def test_invalid_evidence_denial_and_future_delivery_leave_the_prefix_unchanged():
    revoked = set()
    graph = GroundedCandidates("private-scope", lambda m: m.source_id not in revoked)
    source, control = _sample("seed")
    graph.advance(source, control)
    other, result = _sample("other")
    with pytest.raises(ValueError, match="Duplicate"):
        graph.advance(source, control)
    with pytest.raises(ValueError, match="future"):
        graph.lookup(other.model_copy(update={"observed_at": source.observed_at - timedelta(seconds=1)}))
    with pytest.raises(PermissionError):
        graph.lookup(other.model_copy(update={"scope": "foreign"}))
    with pytest.raises(ValueError, match="source mismatch"):
        graph.advance(other.model_copy(update={"text": other.text + "!"}), result)
    first, last = result.entities
    evidence = first.evidence[0].model_copy(update={"actor_id": source.actor_id})
    stale = first.model_copy(update={"evidence": (evidence,)})
    with pytest.raises(ValueError, match="disagrees"):
        graph.advance(other, result.model_copy(update={"entities": (stale, last)}))
    with pytest.raises(ValueError, match="advisory"):
        graph.advance(other, result, supported=frozenset({first.member_id}))
    revoked.add("seed")
    for action in (graph.layers, graph.fork, lambda: graph.lookup(other), lambda: graph.advance(other, result)):
        with pytest.raises(PermissionError):
            action()
    revoked.clear()
    assert len(graph.layers()) == 1


def test_input_rejects_ambiguous_json_and_unpinned_historical_bytes(tmp_path):
    for value in (b'{"id":1,"id":2}', b'{"x":NaN}', b'{"x":1e400}', b'[]'):
        with pytest.raises((TypeError, ValueError)):
            _read(value)
    (tmp_path / "experiments.json").write_text('{"discovery":{"shared":{"code":"old"}}}')
    for name in ("controls", "comparison"):
        (tmp_path / f"{name}.json").write_text("{}")
    with pytest.raises(ValueError, match="historical"):
        load_receipt(tmp_path)
    (tmp_path / "grounded.json").write_text("{}")
    with pytest.raises(ValueError, match="one recovery"):
        load_receipt(tmp_path)


def test_paired_replay_separates_arms_and_unavailable_branches(monkeypatch):
    inputs, labels = [], []
    for key in ("prefix", "question", "sibling"):
        message, result = _sample(key, reversed_roles=key == "prefix")
        first, second = result.entities
        slots = tuple((entity.span.start, entity.span.end) for entity in result.entities)
        pairs = None
        if key == "prefix":
            catalogue = prepare_catalogue(message, result, (), ()).bind(CatalogueReply(mentions=[]))
            link = Link(subject=1, object=2, predicate="gira hacia", evidence=message.text,
                        occurrence=1, attribution=None, polarity="positive", modality="asserted")
            pairs = catalogue.bind(LinkReply(relationships=[link])).combined
        if key == "sibling":
            result = result.model_copy(update={"relationships": ()})
            slots = ()
        inputs.append(CandidateInput(message, result, result, key == "sibling", slots, frozenset(), pairs,
                                     ((1, 2),) if pairs else None, key != "sibling", ()))
        entities = [{"id": str(i), "mention": {"start": e.span.start, "end": e.span.end, "text": e.span.quote},
                     "type": e.proposed_type} for i, e in enumerate((first, second))]
        if key == "prefix":
            entities[0]["type"] = "nube_verde"
        relation = {"subject_id": "0", "predicate": "gira hacia", "object_id": "1",
                    "evidence": {"text": message.text, "start": 0, "end": len(message.text)}}
        labels.append({"id": key, "text_sha256": message.digest,
                       "expected": {"entities": entities, "relationships": [relation]}})
    review = {"messages": labels, "sha256": "synthetic"}
    monkeypatch.setattr(candidate_replay, "read_vineyard_extraction_labels", lambda *args, **kwargs: review)
    receipt = Receipt(tuple(inputs), 1, {}, {}, "synthetic")
    report = candidate_replay.replay(receipt)
    assert report["screened_only"]["available"] == ["prefix", "question"]
    assert report["provisional"]["opening"]["deliveries"] == 1
    assert report["provisional"]["question"]["claims"] == 2
    assert report["provisional"]["signed_release"]["claims"] == 1
    assert report["cases"]["sibling"]["prior_sources"] == ["prefix"]
    assert report["missing_relationships"]["counts"] == {"selected": 1, "no_reviewable_pair": 1}
    arms = report["arms"]
    assert arms["control"]["metrics"]["relationships"]["verdicts"]["reverse_direction_only"] == 1
    normalized = arms["normalization"]["paired"]["delta"]
    assert normalized["entities"] == {"added": 1, "lost": 1}
    assert normalized["relationships"] == normalized["citations"] == {"added": 0, "lost": 1}
    assert arms["pairs"]["unavailable"] == ["question", "sibling"]
    assert arms["pairs"]["metrics"]["relationships"]["expected"] == 3
    assert arms["pairs"]["paired"]["candidate"]["relationships"]["expected"] == 1
    pairs = arms["pairs"]["paired"]["delta"]
    assert pairs["citations"] == pairs["relationships"] == {"added": 1, "lost": 0}
    assert pairs["qualified_citations"] == pairs["entities"] == {"added": 0, "lost": 0}
    combined = arms["combined"]["paired"]["delta"]
    assert combined["entities"] == {"added": 1, "lost": 0}
    assert combined["citations"] == {"added": 0, "lost": 0}
    historical = replace(receipt, inputs=(replace(inputs[0], pairs=None, requested=None), *inputs[1:]))
    previous = candidate_replay.replay(historical)["arms"]
    for arm in ("pairs", "combined"):
        assert previous[arm]["status"] == "unmeasured" and "metrics" not in previous[arm]
