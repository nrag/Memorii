"""Opt-in generic phrase and completed-state qualification from controlled lanes."""

import pytest

from memorii.core.semantic_ingestion.source_event_observation import SourceEventSelection, observe_source_event
from memorii.core.semantic_ingestion.source_event_span_completion import (
    EventCompletionExclusion,
    EventCompletionLanePolicy,
    EventPhraseLanePolicy,
    EventRealizationAssessmentV1,
    EventSpanCompletionSelectionV1,
    observe_event_phrase,
    qualify_completed_event,
)
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def _case(text, words, *, excluded=()):
    source, bundle, original = _fixture(text, words)
    dependencies = tuple(sorted({word[3] for word in words}))
    stanza = original.stanza.model_copy(update={"allowed_dependencies": dependencies})
    spacy = original.spacy.model_copy(update={"allowed_dependencies": dependencies})
    selected = SourceEventSelection.create(**{
        **original.model_dump(mode="python", exclude={"schema_version", "selection_digest", "stanza", "spacy"}),
        "stanza": stanza, "spacy": spacy,
    })
    event = observe_source_event(source=source, bundle=bundle, selection=selected)
    assert event is not None
    phrase_policy = EventPhraseLanePolicy(head_dependencies=("obj",), descendant_dependencies=("compound", "det"))
    completion = EventCompletionLanePolicy(required_head_features=(("Tense", "Past"), ("VerbForm", "Fin")),
        forbidden_lemmas=("if", "no", "not", "try", "would"), exclusions=excluded)
    selection = EventSpanCompletionSelectionV1.create(source_event_selection_digest=selected.selection_digest,
        semantic_model_fingerprint="a" * 64, stanza_phrase=phrase_policy, spacy_phrase=phrase_policy,
        stanza_completion=completion, spacy_completion=completion)
    return source, bundle, selected, event, selection


def _assessor(outcome, calls, *, fingerprint="a" * 64):
    def assess(*, source_text, phrase, selection):
        calls.append((source_text, phrase.event_head.quote, phrase.event_phrase.quote))
        event = phrase.source_event
        return EventRealizationAssessmentV1.create(source_id=event.source_id, source_digest=event.source_digest,
            preparation_fingerprint=event.preparation_fingerprint, segment_id=event.segment_id,
            selection_digest=selection.selection_digest, semantic_model_fingerprint=fingerprint,
            event_head=phrase.event_head, event_phrase=phrase.event_phrase, assertion=event.assertion, outcome=outcome)
    return assess


@pytest.mark.parametrize(("text", "verb"), [
    ("Ada called vendor Meridian Supply.", "called"),
    ("Ada llamó proveedor Meridian Supply.", "llamó"),
])
def test_independent_lanes_bind_head_and_full_phrase_then_semantic_evidence(text, verb):
    words = (("Ada", "PROPN", 1, "nsubj", ()),
             (verb, "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
             ("vendor" if verb == "called" else "proveedor", "NOUN", 1, "obj", ()),
             ("Meridian", "PROPN", 4, "compound", ()), ("Supply", "PROPN", 2, "compound", ()),
             (".", "PUNCT", 1, "punct", ()))
    source, bundle, selected, event, policy = _case(text, words)
    calls = []
    result = qualify_completed_event(source=source, bundle=bundle, source_selection=selected, source_event=event,
        selection=policy, assess=_assessor("completed", calls), is_current=lambda: True)
    assert result is not None
    assert result.phrase.event_head.quote == verb
    assert result.phrase.event_phrase.quote == text[text.index(verb):-1]
    assert result.phrase.event_head != result.phrase.event_phrase
    assert result.assessment.assertion.quote == text[:-1]
    assert calls == [(text[:-1], verb, text[text.index(verb):-1])]


def test_phrase_excludes_separately_attached_time_and_disagreement_abstains():
    text = "Ada called Vega on Monday."
    words = (("Ada", "PROPN", 1, "nsubj", ()),
             ("called", "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
             ("Vega", "PROPN", 1, "obj", ()), ("on", "ADP", 4, "case", ()),
             ("Monday", "NOUN", 1, "obl", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selected, event, policy = _case(text, words)
    phrase = observe_event_phrase(source=source, bundle=bundle, source_selection=selected,
                                   source_event=event, selection=policy)
    assert phrase is not None and phrase.event_phrase.quote == "called Vega"
    different = EventSpanCompletionSelectionV1.create(
        source_event_selection_digest=selected.selection_digest, semantic_model_fingerprint="a" * 64,
        stanza_phrase=policy.stanza_phrase,
        spacy_phrase=EventPhraseLanePolicy(head_dependencies=("obl",), descendant_dependencies=("case",)),
        stanza_completion=policy.stanza_completion, spacy_completion=policy.spacy_completion)
    assert observe_event_phrase(source=source, bundle=bundle, source_selection=selected,
                                source_event=event, selection=different) is None


def test_past_morphology_is_not_sufficient_without_semantic_assessor():
    text = "Ada called Vega."
    words = (("Ada", "PROPN", 1, "nsubj", ()),
             ("called", "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selected, event, policy = _case(text, words)
    for outcome in ("unknown", "not_completed"):
        calls = []
        assert qualify_completed_event(source=source, bundle=bundle, source_selection=selected, source_event=event,
            selection=policy, assess=_assessor(outcome, calls), is_current=lambda: True) is None
        assert len(calls) == 1
    assert qualify_completed_event(source=source, bundle=bundle, source_selection=selected, source_event=event,
        selection=policy, assess=_assessor("completed", [], fingerprint="b" * 64), is_current=lambda: True) is None
    assert qualify_completed_event(source=source, bundle=bundle, source_selection=selected, source_event=event,
        selection=policy, assess=_assessor("completed", []), is_current=lambda: False) is None


@pytest.mark.parametrize(("text", "words"), [
    ("Ada did not call Vega.", (("Ada", "PROPN", 3, "nsubj", ()), ("did", "AUX", 3, "aux", ()),
        ("not", "PART", 3, "advmod", (("Polarity", "Neg"),)),
        ("call", "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
        ("Vega", "PROPN", 3, "obj", ()), (".", "PUNCT", 3, "punct", ()))),
    ("If Ada called Vega.", (("If", "SCONJ", 2, "mark", ()), ("Ada", "PROPN", 2, "nsubj", ()),
        ("called", "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
        ("Vega", "PROPN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ()))),
])
def test_negated_and_conditional_events_are_not_completed(text, words):
    source, bundle, selection = _fixture(text, words)
    deps = tuple(sorted({word[3] for word in words}))
    selection = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest", "stanza", "spacy"}),
        "stanza": selection.stanza.model_copy(update={"allowed_dependencies": deps}),
        "spacy": selection.spacy.model_copy(update={"allowed_dependencies": deps}),
    })
    assert observe_source_event(source=source, bundle=bundle, selection=selection) is None


@pytest.mark.parametrize(("text", "words", "exclusions"), [
    ("Ada would call Vega.", (("Ada", "PROPN", 2, "nsubj", ()), ("would", "AUX", 2, "aux", ()),
        ("call", "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
        ("Vega", "PROPN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ())), ()),
    ("Ada was calling Vega.", (("Ada", "PROPN", 2, "nsubj", ()), ("was", "AUX", 2, "aux", ()),
        ("calling", "VERB", -1, "root", (("Aspect", "Prog"), ("Tense", "Past"), ("VerbForm", "Fin"))),
        ("Vega", "PROPN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ())),
        (EventCompletionExclusion(head_features=(("Aspect", "Prog"),), child_dependencies=("aux",),
                                  child_lemmas=("was",), child_pos=("AUX",)),)),
    ("Ada tried to call Vega.", (("Ada", "PROPN", 1, "nsubj", ()),
        ("tried", "VERB", -1, "root", (("Tense", "Past"), ("VerbForm", "Fin"))),
        ("to", "PART", 3, "mark", ()), ("call", "VERB", 1, "xcomp", ()),
        ("Vega", "PROPN", 3, "obj", ()), (".", "PUNCT", 1, "punct", ())), ()),
])
def test_modality_progressive_and_attempt_scope_do_not_reach_semantic_assessor(text, words, exclusions):
    source, bundle, selected, event, policy = _case(text, words, excluded=exclusions)
    if text.startswith("Ada tried"):
        # The controlled fixture uses surface forms as lemmas.
        candidate = policy.stanza_completion.model_copy(update={"forbidden_lemmas": ("if", "no", "not", "tried", "would")})
        phrase = EventPhraseLanePolicy(head_dependencies=("xcomp",), descendant_dependencies=("mark", "obj"))
        policy = EventSpanCompletionSelectionV1.create(source_event_selection_digest=selected.selection_digest,
            semantic_model_fingerprint="a" * 64, stanza_phrase=phrase, spacy_phrase=phrase,
            stanza_completion=candidate, spacy_completion=candidate)
    calls = []
    assert qualify_completed_event(source=source, bundle=bundle, source_selection=selected, source_event=event,
        selection=policy, assess=_assessor("completed", calls), is_current=lambda: True) is None
    assert not calls
