"""Independent EN/ES examples for source-grounded event phrase behavior."""

import pytest
from memorii.core.semantic_ingestion.source_event_observation import EventStatePattern, SourceEventSelection
from memorii.core.semantic_ingestion.source_event_phrase import (
    EventMorphologyStatePatternV1,
    EventPhraseLanePolicyV1,
    SourceEventPhrasePolicyV1,
    observe_source_event_phrase,
)
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def _context(text, words, *, states=(), morphology=(), other_morphology=None, other_dependencies=None):
    source, bundle, selection = _fixture(text, words, state_patterns=states)
    # These are parser dependency names supplied as language data, not domain labels.
    allowed = tuple(sorted({arc.relation for raw in (bundle.stanza, bundle.spacy)
                            for arc in raw.analysis.dependencies if not arc.enhanced}))
    selection = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}),
        "stanza": selection.stanza.model_copy(update={"allowed_dependencies": allowed}),
        "spacy": selection.spacy.model_copy(update={"allowed_dependencies": allowed}),
    })
    stanza = EventPhraseLanePolicyV1(phrase_dependencies=("det", "obj"), morphology_states=morphology,
                                      max_phrase_tokens=12)
    spacy = EventPhraseLanePolicyV1(phrase_dependencies=other_dependencies or ("det", "obj"),
        morphology_states=morphology if other_morphology is None else other_morphology, max_phrase_tokens=12)
    policy = SourceEventPhrasePolicyV1.create(event_selection_digest=selection.selection_digest, stanza=stanza, spacy=spacy)
    return source, bundle, selection, policy


def test_english_auxiliary_proves_planned_phrase_and_participants():
    text = "Ravi will repair the device."
    words = (("Ravi", "PROPN", 2, "nsubj", ()), ("will", "AUX", 2, "aux", ()),
             ("repair", "VERB", -1, "root", ()), ("the", "DET", 4, "det", ()),
             ("device", "NOUN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ()))
    state = EventStatePattern(state="planned", marker_lemmas=("will",), marker_pos=("AUX",), dependencies=("aux",))
    source, bundle, selection, policy = _context(text, words, states=(state,))
    result = observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=policy)
    assert result is not None
    assert (result.source_observation.event.quote, result.phrase.quote) == ("repair", "repair the device")
    assert result.state is not None and (result.state.state, result.state.marker.quote) == ("planned", "will")
    assert {(item.role, item.participant.quote) for item in result.source_observation.roles} == {
        ("actor", "Ravi"), ("target", "device")}


def test_spanish_future_features_are_selected_only_when_both_lanes_agree():
    text = "Nora reparará el motor."
    features = (("Mood", "Ind"), ("Tense", "Fut"))
    words = (("Nora", "PROPN", 1, "nsubj", ()), ("reparará", "VERB", -1, "root", features),
             ("el", "DET", 3, "det", ()), ("motor", "NOUN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    future = EventMorphologyStatePatternV1(state="planned", required_features=features)
    source, bundle, selection, policy = _context(text, words, morphology=(future,))
    result = observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=policy)
    assert result is not None and result.phrase.quote == "reparará el motor"
    assert result.state is not None and result.state.state == "planned"
    source, bundle, selection, policy = _context(text, words, morphology=(future,), other_morphology=())
    result = observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=policy)
    assert result is not None and result.state is None


def test_past_tense_without_selected_aspect_rule_does_not_infer_completion():
    text = "Mila painted the wall."
    words = (("Mila", "PROPN", 1, "nsubj", ()), ("painted", "VERB", -1, "root", (("Tense", "Past"),)),
             ("the", "DET", 3, "det", ()), ("wall", "NOUN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection, policy = _context(text, words)
    result = observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=policy)
    assert result is not None and result.phrase.quote == "painted the wall" and result.state is None


def test_disagreeing_phrase_or_negative_scope_is_withheld():
    text = "Ravi will not repair the device."
    words = (("Ravi", "PROPN", 3, "nsubj", ()), ("will", "AUX", 3, "aux", ()),
             ("not", "PART", 3, "advmod", ()), ("repair", "VERB", -1, "root", ()),
             ("the", "DET", 5, "det", ()), ("device", "NOUN", 3, "obj", ()), (".", "PUNCT", 3, "punct", ()))
    source, bundle, selection, policy = _context(text, words)
    assert observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=policy) is None

    text = "Mila painted the wall."
    words = (("Mila", "PROPN", 1, "nsubj", ()), ("painted", "VERB", -1, "root", ()),
             ("the", "DET", 3, "det", ()), ("wall", "NOUN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection, policy = _context(text, words, other_dependencies=("obj",))
    assert observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=policy) is None


def test_foreign_selection_cannot_authorize_a_phrase():
    text = "Mila painted the wall."
    words = (("Mila", "PROPN", 1, "nsubj", ()), ("painted", "VERB", -1, "root", ()),
             ("the", "DET", 3, "det", ()), ("wall", "NOUN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection, policy = _context(text, words)
    foreign = SourceEventPhrasePolicyV1.create(event_selection_digest="0" * 64, stanza=policy.stanza, spacy=policy.spacy)
    with pytest.raises(ValueError, match="another source selection"):
        observe_source_event_phrase(source=source, bundle=bundle, selection=selection, policy=foreign)
