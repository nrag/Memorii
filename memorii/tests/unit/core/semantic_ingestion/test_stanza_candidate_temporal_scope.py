"""Source-local event tense and quotation checks for Stanza candidates."""

import pytest

from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor
from memorii.core.semantic_ingestion.stanza_candidate_relations import _has_single_quoted_span


def _extract(text, rows, names=(), language="en"):
    tokens = []
    cursor = 0
    for index, (surface, lemma, upos, head, relation, features) in enumerate(rows, 1):
        start = text.index(surface, cursor)
        tokens.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(features), start, start + len(surface)))
        cursor = start + len(surface)
    spans = tuple(NamedSpan(text.index(name), text.index(name) + len(name), tag) for name, tag in names)
    sentence = SyntaxSentence(tuple(tokens), spans)
    return StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={language: "a" * 64}).extract(
        text=text, language=language).proposal


@pytest.mark.parametrize(("text", "rows", "expected"), [
    ("Ari called Acme and will inspect the report.", [
        ("Ari", "ari", "PROPN", 2, "nsubj", ()), ("called", "call", "VERB", 0, "root", ("Tense=Past",)),
        ("Acme", "acme", "PROPN", 2, "obj", ()), ("and", "and", "CCONJ", 6, "cc", ()),
        ("will", "will", "AUX", 6, "aux", ()), ("inspect", "inspect", "VERB", 2, "conj", ()),
        ("the", "the", "DET", 8, "det", ()), ("report", "report", "NOUN", 6, "obj", ()),
        (".", ".", "PUNCT", 2, "punct", ())], ("completed", "called")),
    ("Ari inspected the report and calls Acme.", [
        ("Ari", "ari", "PROPN", 2, "nsubj", ()), ("inspected", "inspect", "VERB", 0, "root", ("Tense=Past",)),
        ("the", "the", "DET", 4, "det", ()), ("report", "report", "NOUN", 2, "obj", ()),
        ("and", "and", "CCONJ", 6, "cc", ()), ("calls", "call", "VERB", 2, "conj", ("Tense=Pres",)),
        ("Acme", "acme", "PROPN", 6, "obj", ()), (".", ".", "PUNCT", 2, "punct", ())], None),
    ("Ari will call Acme and inspected the report.", [
        ("Ari", "ari", "PROPN", 3, "nsubj", ()), ("will", "will", "AUX", 3, "aux", ()),
        ("call", "call", "VERB", 0, "root", ()), ("Acme", "acme", "PROPN", 3, "obj", ()),
        ("and", "and", "CCONJ", 6, "cc", ()), ("inspected", "inspect", "VERB", 3, "conj", ("Tense=Past",)),
        ("the", "the", "DET", 8, "det", ()), ("report", "report", "NOUN", 6, "obj", ()),
        (".", ".", "PUNCT", 3, "punct", ())], ("planned", "will")),
    ("Ada asked Bea to call Vela.", [
        ("Ada", "ada", "PROPN", 2, "nsubj", ()), ("asked", "ask", "VERB", 0, "root", ("Tense=Past",)),
        ("Bea", "bea", "PROPN", 2, "obj", ()), ("to", "to", "PART", 5, "mark", ()),
        ("call", "call", "VERB", 2, "xcomp", ("VerbForm=Inf",)), ("Vela", "vela", "PROPN", 5, "obj", ()),
        (".", ".", "PUNCT", 2, "punct", ())], None),
    ("Ada proposed that Bea called Vela.", [
        ("Ada", "ada", "PROPN", 2, "nsubj", ()), ("proposed", "propose", "VERB", 0, "root", ("Tense=Past",)),
        ("that", "that", "SCONJ", 5, "mark", ()), ("Bea", "bea", "PROPN", 5, "nsubj", ()),
        ("called", "call", "VERB", 2, "ccomp", ("Tense=Past", "VerbForm=Fin")),
        ("Vela", "vela", "PROPN", 5, "obj", ()), (".", ".", "PUNCT", 2, "punct", ())], None),
    ("Ari will call Acme.", [
        ("Ari", "ari", "PROPN", 3, "nsubj", ()), ("will", "will", "AUX", 3, "aux", ()),
        ("call", "call", "VERB", 0, "root", ()), ("Acme", "acme", "PROPN", 3, "obj", ()),
        (".", ".", "PUNCT", 3, "punct", ())], ("planned", "will")),
    ("Ari was assigned to review draft.", [
        ("Ari", "ari", "PROPN", 3, "nsubj:pass", ()), ("was", "be", "AUX", 3, "aux:pass", ("Tense=Past",)),
        ("assigned", "assign", "VERB", 0, "root", ("Tense=Past",)), ("to", "to", "PART", 5, "mark", ()),
        ("review", "review", "VERB", 3, "xcomp", ("VerbForm=Inf",)), ("draft", "draft", "NOUN", 5, "obj", ()),
        (".", ".", "PUNCT", 3, "punct", ())], ("planned", "assigned")),
    ("The handoff happened.", [
        ("The", "the", "DET", 2, "det", ()), ("handoff", "handoff", "NOUN", 3, "nsubj", ()),
        ("happened", "happen", "VERB", 0, "root", ("Tense=Past",)), (".", ".", "PUNCT", 3, "punct", ())],
        ("completed", "happened")),
])
def test_action_state_uses_only_local_temporal_evidence(text, rows, expected):
    proposal = _extract(text, rows)
    actual = [(item.state_id, item.state_anchor_quote) for item in proposal.action_states]
    assert actual == ([] if expected is None else [expected])
    if expected is None:
        assert not any(item.predicate_id in {"assigned_to", "performed_by", "counterparty", "occurred_at", "scheduled_for"}
                       for item in proposal.facts)


def test_spanish_future_morphology_is_local_to_the_trigger():
    proposal = _extract("Lia llamará a Vera.", [
        ("Lia", "lia", "PROPN", 2, "nsubj", ()),
        ("llamará", "llamar", "VERB", 0, "root", ("Tense=Fut",)),
        ("a", "a", "ADP", 4, "case", ()), ("Vera", "vera", "PROPN", 2, "obj", ()),
        (".", ".", "PUNCT", 2, "punct", ())], language="es")
    assert [(item.state_id, item.state_anchor_quote) for item in proposal.action_states] == [("planned", "llamará")]


@pytest.mark.parametrize(("text", "expected"), [
    ("The note reads 'Nia audits Arlo'.", True),
    ("The note reads ‘Nia audits Arlo’.", True),
    ("Keira audits O'Reilly.", False),
    ("Nia's dogs' notes aren't missing.", False),
    ("Sol’s notes are here.", False),
])
def test_quote_detection_distinguishes_apostrophes(text, expected):
    assert _has_single_quoted_span(text) is expected


@pytest.mark.parametrize(("opening", "closing"), [("'", "'"), ("‘", "’")])
def test_single_quoted_predicate_is_not_asserted(opening, closing):
    text = f"The note reads {opening}Nia audits Arlo{closing}."
    proposal = _extract(text, [
        ("The", "the", "DET", 2, "det", ()), ("note", "note", "NOUN", 3, "nsubj", ()),
        ("reads", "read", "VERB", 0, "root", ()), (opening, opening, "PUNCT", 6, "punct", ()),
        ("Nia", "nia", "PROPN", 6, "nsubj", ()), ("audits", "audit", "VERB", 3, "ccomp", ()),
        ("Arlo", "arlo", "PROPN", 6, "obj", ()), (closing, closing, "PUNCT", 6, "punct", ()),
        (".", ".", "PUNCT", 3, "punct", ())], names=(("Nia", "PER"), ("Arlo", "PER")))
    assert not proposal.facts and not proposal.action_states


def test_unquoted_apostrophe_in_name_keeps_open_relation():
    text = "Keira audits O'Reilly."
    proposal = _extract(text, [
        ("Keira", "keira", "PROPN", 2, "nsubj", ()), ("audits", "audit", "VERB", 0, "root", ()),
        ("O'Reilly", "o'reilly", "PROPN", 2, "obj", ()), (".", ".", "PUNCT", 2, "punct", ())],
        names=(("Keira", "PER"), ("O'Reilly", "PER")))
    assert [fact.predicate_id for fact in proposal.facts] == ["audit"]
