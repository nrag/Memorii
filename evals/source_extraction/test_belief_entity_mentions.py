"""Exercise open mention nomination through the direct class and its actual binder."""

import pytest
from belief_extractor_eval_fixture import (
    ControlledTransport,
    GraphFixture,
    class_under_test,
    message,
)
from belief_extractor_eval_notes import NOTES, entity, envelope
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)


def _syntax(monkeypatch, text, words, names=()):
    tokens = []
    offset = 0
    for number, (surface, parent, relation, pos, *features) in enumerate(words, 1):
        start = text.index(surface, offset)
        offset = start + len(surface)
        tokens.append(SyntaxToken(number, parent, relation, surface.casefold(), pos, frozenset(features), start, offset))

    def analyze(control, source, language):
        assert source == text
        control.events.append(("stanza", language))
        return (SyntaxSentence(tuple(tokens), names),)

    monkeypatch.setattr(ControlledTransport, "analyze", analyze)


@pytest.mark.parametrize(("note", "text", "words", "expected"), [
    (NOTES[0], "I catalogued silk samples and amber beads.", (
        ("I", 2, "nsubj", "PRON", "Person=1"), ("catalogued", 0, "root", "VERB"),
        ("silk", 4, "compound", "NOUN"), ("samples", 2, "obj", "NOUN"),
        ("and", 7, "cc", "CCONJ"), ("amber", 7, "amod", "ADJ"), ("beads", 4, "conj", "NOUN"),
    ), ["I", "silk samples", "amber beads"]),
    (NOTES[1], "Yo clasifiqué piezas únicas y piezas únicas.", (
        ("Yo", 2, "nsubj", "PRON", "Person=1"), ("clasifiqué", 0, "root", "VERB"),
        ("piezas", 2, "obj", "NOUN"), ("únicas", 3, "amod", "ADJ"),
        ("y", 6, "cc", "CCONJ"), ("piezas", 3, "conj", "NOUN"), ("únicas", 6, "amod", "ADJ"),
    ), ["Yo", "piezas únicas", "piezas únicas"]),
])
def test_direct_fallback_keeps_nominal_occurrences_without_claims(monkeypatch, note, text, words, expected):
    _syntax(monkeypatch, text, words)
    extractor, control = class_under_test(note, "failed", "failed", "failed")
    result = extractor.extract(message(note, text), GraphFixture())
    assert [kind for kind, _ in control.events if kind != "permit"] == ["sdk", "sdk", "sdk", "stanza"]
    assert result.source_diagnostics.origin == "stanza"
    assert [item.span.quote for item in result.entities] == expected
    assert len({item.span.start for item in result.entities}) == len(expected)
    for item in result.entities:
        assert text[item.span.start:item.span.end] == item.span.quote
        assert item.type_assessment.status == "insufficient" and item.identity == "unresolved"
    assert result.entities[0].proposed_type is None
    assert not result.relationships


def test_named_span_survives_and_quantities_and_unrelated_tokens_are_not_mentions(monkeypatch):
    text = "Nila counted 37 glass beads and copper, possibly silver, discs."
    _syntax(monkeypatch, text, (
        ("Nila", 2, "nsubj", "PROPN"), ("counted", 0, "root", "VERB"),
        ("37", 5, "nummod", "NUM"), ("glass", 5, "compound", "NOUN"), ("beads", 2, "obj", "NOUN"),
        ("and", 10, "cc", "CCONJ"), ("copper", 10, "compound", "NOUN"),
        ("possibly", 9, "advmod", "ADV"), ("silver", 10, "amod", "ADJ"), ("discs", 5, "conj", "NOUN"),
    ), (NamedSpan(0, 4, "PERSON"),))
    extractor, _ = class_under_test(NOTES[0], "failed", "failed", "failed")
    result = extractor.extract(message(NOTES[0], text), GraphFixture())
    assert [item.span.quote for item in result.entities] == ["Nila"]


def test_compound_keeps_identifier_and_distinct_bare_argument(monkeypatch):
    text = "AX-57's acoustic sensor detected a signal."
    _syntax(monkeypatch, text, (
        ("AX", 6, "nmod:poss", "PROPN"), ("-", 1, "punct", "PUNCT"), ("57", 1, "flat", "NUM"),
        ("'s", 1, "case", "PART"), ("acoustic", 6, "compound", "NOUN"),
        ("sensor", 7, "nsubj", "NOUN"), ("detected", 0, "root", "VERB"),
        ("a", 9, "det", "DET", "Definite=Ind"), ("signal", 7, "obj", "NOUN"),
    ), (NamedSpan(0, 5, "PRODUCT"),))
    extractor, _ = class_under_test(NOTES[0], "failed", "failed", "failed")
    result = extractor.extract(message(NOTES[0], text), GraphFixture())
    assert [item.span.quote for item in result.entities] == ["AX-57", "AX-57's acoustic sensor", "signal"]
    assert all(item.disposition == "unresolved" for item in result.entities)


def test_referential_pronoun_remains_local_and_expletive_is_ignored(monkeypatch):
    text = "It is near, but there is fog."
    _syntax(monkeypatch, text, (
        ("It", 3, "nsubj", "PRON", "PronType=Prs"), ("is", 3, "cop", "AUX"), ("near", 0, "root", "ADV"),
        ("but", 6, "cc", "CCONJ"), ("there", 6, "expl", "PRON", "PronType=Prs"),
        ("is", 3, "conj", "VERB"), ("fog", 6, "nsubj", "NOUN"),
    ))
    extractor, _ = class_under_test(NOTES[0], "failed", "failed", "failed")
    result = extractor.extract(message(NOTES[0], text), GraphFixture())
    mention, = result.entities
    assert mention.span.quote == "It" and mention.proposed_type is None
    assert mention.identity == "unresolved"


def test_successful_provider_does_not_add_local_noun_phrases(monkeypatch):
    text = "Koa catalogued ceramic tiles."
    _syntax(monkeypatch, text, (
        ("Koa", 2, "nsubj", "PROPN"), ("catalogued", 0, "root", "VERB"),
        ("ceramic", 4, "amod", "ADJ"), ("tiles", 2, "obj", "NOUN"),
    ))
    extractor, control = class_under_test(NOTES[0], envelope((entity(1, "Koa", "curator"),)))
    result = extractor.extract(message(NOTES[0], text), GraphFixture())
    assert result.source_diagnostics.origin == "luna"
    assert [item.span.quote for item in result.entities] == ["Koa"]
    assert not any(kind == "stanza" for kind, _ in control.events)
