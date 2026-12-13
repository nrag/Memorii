"""Open vocabulary, source-bound descriptions and strictly earlier catalogue evidence."""
import json
from datetime import timedelta

import pytest
from belief_worlds.candidate_inputs import CandidateInput, Receipt
from belief_worlds.type_catalogue import _contrast, _load, _project, _rebind
from belief_worlds.type_comparison import _details
from memorii.core.semantic_ingestion.belief_entity_contracts import AttestedOrigin
from memorii.core.semantic_ingestion.grounded_candidates import GroundedCandidates
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
)
from memorii.core.semantic_ingestion.semantic_type_catalogue import (
    classify_types,
    resolve_types,
)
from memorii.core.semantic_ingestion.semantic_type_review import prepare_type_review
from test_relationship_occurrences import _message, _result


def _entry(day, label="cristal", *, actor=None, origin=None, language="es", relay=False):
    key = f"source-{day}"
    speaker = actor or f"actor-{day}"
    source = _message(f"La gema azul refleja luz en la sala {day}.")
    message = source.model_copy(update={
        "source_id": key, "observed_at": source.observed_at + timedelta(days=day),
        "actor_id": speaker, "source_class": "note", "language": language,
        "origin": AttestedOrigin(origin_id=origin or key, occurrence_id="elsewhere" if relay else key,
                                 actor_id=speaker, source_class="note"),
    })
    result = prepare_catalogue(message, _result(message), (), ()).bind(CatalogueReply(mentions=[
        CatalogueMention(quote="gema azul", occurrence=1, label=label),
    ])).expanded
    return message, result


def _review(day=5, label="initial", **kwargs):
    message, control = _entry(day, label, **kwargs)
    return prepare_type_review(message, control, control)


def _answers(review, label="azurita", parent: str | None = "cristal", evidence="gema azul"):
    wire = {"index": 1, "description": "mineral azul", "function": None, "parent_type": parent,
            "evidence": evidence, "occurrence": 1, "label": label}
    return (review.pages[0].bind(json.dumps({"entities": [wire]}), describe=True),)


def _history(**kwargs):
    graph = GroundedCandidates("private-scope", lambda _: True)
    graph.advance(*_entry(1))
    graph.advance(*_entry(2, **kwargs))
    return graph


def test_two_distinct_earlier_uses_support_parent_while_preserving_subtype():
    graph = _history()
    review = _review()
    result = classify_types(graph, review, _answers(review))
    choice, = result.decisions
    assert (choice.canonical, choice.subtype) == ("cristal", "azurita")
    assert [w.source for w in result.vocabulary["cristal"]] == ["source-1", "source-2"]
    assert choice.citation.quote == "gema azul" and choice.reason == "known_parent"
    assert result.specific.entities[0].proposed_type == "azurita"
    baseline = review.refinement.review.original
    projected = baseline.entities[0].model_copy(update={"proposed_type": "cristal"})
    assert result.canonical == baseline.model_copy(update={"entities": (projected,)})
    assert len(graph.layers()) == 2 and baseline.entities[0].proposed_type == "initial"


@pytest.mark.parametrize("options", [
    {"actor": "actor-1"}, {"origin": "source-1"}, {"relay": True}, {"language": "en"},
])
def test_repetition_forwarding_and_other_languages_cannot_establish_a_class(options):
    review = _review()
    result = classify_types(_history(**options), review, _answers(review))
    assert not result.vocabulary and result.decisions[0].reason == "provisional"
    assert result.parent_first.entities[0].proposed_type == "cristal"
    assert result.canonical == review.refinement.review.original


def test_unknown_parent_is_retained_as_a_proposal_without_teaching_the_graph():
    graph = _history()
    review = _review()
    candidate = classify_types(graph, review, _answers(review, parent="nouveau"))
    assert candidate.decisions[0].proposed_parent == "nouveau" and candidate.decisions[0].subtype is None
    assert candidate.canonical == review.refinement.review.original
    second = classify_types(graph, review, _answers(review, label="cristal", parent=None))
    assert second.decisions[0].reason == "known_label" and "nouveau" not in second.vocabulary
    current = _review(label="nouveau")
    result = classify_types(graph, current, _answers(current, parent="nouveau"))
    assert result.canonical == current.refinement.review.original and result.decisions[0].subtype == "azurita"


def test_same_time_same_origin_recovered_and_future_are_not_witnesses():
    graph = _history()
    for review in (_review(2), _review(origin="source-2")):
        assert not classify_types(graph, review, _answers(review)).vocabulary
    early = _review(0)
    with pytest.raises(ValueError, match="future"):
        classify_types(graph, early, _answers(early))
    graph = GroundedCandidates("private-scope", lambda _: True)
    graph.advance(*_entry(1), recovered=True)
    graph.advance(*_entry(2))
    assert not classify_types(graph, review, _answers(review)).vocabulary


def test_revoked_access_and_scope_mismatch_fail_closed():
    revoked = set()
    history = GroundedCandidates("private-scope", lambda m: m.source_id not in revoked)
    history.advance(*_entry(1))
    revoked.add("source-1")
    review = _review()
    for graph in (history, GroundedCandidates("different-scope", lambda _: True)):
        with pytest.raises(PermissionError):
            classify_types(graph, review, _answers(review))


def test_conflicting_classes_keep_original_and_conflicting_subtypes_keep_only_common_parent():
    graph = _history()
    graph.advance(*_entry(3, "mineral"))
    graph.advance(*_entry(4, "mineral"))
    review = _review()
    _, rows, candidate = resolve_types(graph, review, {
        "first": _answers(review), "second": _answers(review, parent="mineral"),
    })
    assert candidate == review.refinement.review.original
    assert rows[0].conflict == "canonical" and rows[0].subtype is None
    _, rows, candidate = resolve_types(graph, review, {
        "first": _answers(review), "second": _answers(review, label="zafiro"),
    })
    assert candidate.entities[0].proposed_type == "cristal"
    assert rows[0].conflict == "subtype" and rows[0].subtype is None
    with pytest.raises(ValueError, match="Missing all"):
        resolve_types(graph, review, {})


def test_replay_rebinds_citations_and_rejected_rows_never_supply_labels():
    review = _review()
    answers = _answers(review)
    row = _details(answers[0][0])
    case = {"complete": True, "decisions": [row]}
    assert _rebind(review, case) == answers
    with pytest.raises(ValueError, match="Incomplete"):
        _rebind(review, {**case, "complete": False})
    for change in ({"member": "alien"}, {"baseline": "wrong"}, {"citation": None},
                   {"answer": {**row["answer"], "evidence": "luz"}}):
        with pytest.raises(ValueError):
            _rebind(review, {**case, "decisions": [{**row, **change}]})
    rejected = _details(_answers(review, evidence="luz")[0][0])
    result = classify_types(_history(), review, _rebind(review, {**case, "decisions": [rejected]}))
    assert result.decisions == () and result.canonical == review.refinement.review.original


def test_two_siblings_never_teach_one_another_and_missing_treatment_stays_unavailable():
    reviews, cases, inputs = {}, {}, []
    for day in (1, 2, 3):
        message, result = _entry(day)
        inputs.append(CandidateInput(message, result, result, False, (), frozenset(), None, None, False, ()))
        review = prepare_type_review(message, result, result)
        reviews[message.source_id] = review
        cases[message.source_id] = {
            "descriptions": {"complete": False, "decisions": []},
            "combined": {"complete": True, "decisions": [_details(_answers(review)[0][0])]},
        }
    outputs = _project(Receipt(tuple(inputs), 1, {}, {}, "fixture"), reviews, cases)
    assert not outputs.arms["descriptions"] and len(outputs.predictions) == 3
    assert all(not trial.vocabulary for trial in outputs.arms["combined"].values())


def test_strict_comparison_never_counts_a_subtype_as_a_canonical_match():
    review = _review()
    message = review.refinement.review.message
    baseline = review.refinement.review.original
    key = message.source_id
    item = CandidateInput(message, baseline, baseline, False, (), frozenset(), None, None, False, ())
    receipt = Receipt((item,), 1, {}, {}, "fixture")
    trial = classify_types(_history(), review, _answers(review))
    label = {"id": "one", "mention": {"text": "gema azul", "start": 3, "end": 12}, "type": "azurita"}
    labels = {"messages": [{"id": key, "text_sha256": message.digest,
                            "expected": {"entities": [label], "relationships": []}}]}
    original = {key: baseline}
    assert _contrast(receipt, labels, original, {key: trial.specific})["delta"]["entities"]["added"] == 1
    assert _contrast(receipt, labels, original, {key: trial.canonical})["delta"]["entities"]["added"] == 0


def test_refuse_unenrolled_archive_before_reading_predictions(tmp_path):
    report = tmp_path / "report.json"
    report.write_text("{}")
    with pytest.raises(ValueError, match="Unknown or changed"):
        _load(report, Receipt((), 0, {}, {}, "fixture"), "fixture")
