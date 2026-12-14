"""No domain or provider fixtures are needed for offline projection checks."""
from dataclasses import replace

import pytest
from belief_worlds.offline_comparison import _pinned
from belief_worlds.offline_evidence import construct
from belief_worlds.offline_schema import (
    Sample,
    SchemaHistory,
    nearest,
    project,
    simulate_neighbors,
)
from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceSpan
from test_semantic_typing import _example


def _syntax(text):
    tokens = []
    offset = 0
    for i, word in enumerate(text.split(), 1):
        start = text.index(word, offset)
        offset = start + len(word)
        tokens.append(SyntaxToken(i, 0 if i == 2 else 2, "dep", word.casefold(), "VERB" if i == 2 else "NOUN",
                                  frozenset(), start, offset))
    return (SyntaxSentence(tuple(tokens), ()),)


def _learn(history, day, label="regulador", **kwargs):
    message, result = _example(day, "Arco", label, **kwargs)
    row = result.relationships[0]
    sample = Sample(result, frozenset({row.member_id}), ())
    history.learn(message, _syntax(message.text), (sample, sample))
    return message


def test_history_excludes_same_origin_same_speaker_future_scope_language_and_forwards():
    history = SchemaHistory()
    current, result = _example(4, "Arco", "cosa")
    _learn(history, 1, actor="a")
    _learn(history, 2, actor="a")
    _learn(history, 3, origin="relay")
    _learn(history, 5)
    assert not history.prior(current)
    _learn(history, 4)
    assert not history.prior(current)
    _learn(history, 0, actor="b")
    prior = history.prior(current)
    assert ("surface", "arco", "regulador") in prior
    assert ("role", "colectivo", "trabaja_en", "regulador") in prior
    assert not history.prior(current.model_copy(update={"scope": "other"}))
    assert not history.prior(current.model_copy(update={"language": "other"}))
    view, edits = project(current, result, _syntax(current.text), prior, history=True, similarity=None)
    assert view.entities[1].proposed_type == "regulador" and result.entities[1].proposed_type == "cosa"
    assert len(edits) == 1 and len(edits[0]["witnesses"]) == 2
    assert view.relationships == result.relationships


def test_conflict_abstains_and_negation_never_teaches_a_positive_role():
    history = SchemaHistory()
    for day, name in enumerate(("primero", "primero", "segundo", "segundo")):
        _learn(history, day, name, negative=True)
    message, original = _example(5, "Arco", "incógnita")
    prior = history.prior(message)
    assert not any(term[0] in {"role", "predicate"} for term in prior)
    assert project(message, original, _syntax(message.text), prior, history=True, similarity=None) == (original, [])


def test_alignment_separates_similarity_from_evidence_and_qualification():
    message, original = _example(3, "Arco", "objeto nuevo", negative=True)
    history = SchemaHistory()
    _learn(history, 1)
    _learn(history, 2)

    def score(a, b):
        return 0.9 if a == "objeto_nuevo" and b == "regulador" else None

    result, edits = project(message, original, _syntax(message.text), history=False,
                            prior=history.prior(message), similarity=score)
    assert result.entities[1].proposed_type == "objeto_nuevo"
    assert result.relationships[0].predicate == "trabaja_en"
    assert result.relationships[0].polarity == "negative"
    assert result.relationships[0].qualification == "unverified"
    assert result.relationships[0].evidence == original.relationships[0].evidence
    assert simulate_neighbors(message, result, edits).entities[1].proposed_type == "regulador"
    assert nearest("x", {"a", "b"}, lambda x, y: 0.91) is None
    assert nearest("x", {"a"}, lambda x, y: None) is None
    with pytest.raises(ValueError, match="protected"):
        simulate_neighbors(message, result, [{"member": "unknown", "review_only": "other"}])


def _quote(text, value):
    start = text.index(value)
    return SourceSpan(start=start, end=start + len(value), quote=value)


def test_masked_window_uses_paths_and_keeps_existing_evidence_and_attribution():
    text = "Ivo observa luz roja"
    slots = tuple(_quote(text, v) for v in ("luz", "roja"))
    assert construct(text, _syntax(text), slots).interval == (4, len(text))
    assert construct(text, _syntax(text), slots, _quote(text, text)).interval == (0, len(text))
    assert construct(text, _syntax(text), (*slots, _quote(text, "Ivo"))).interval == (0, len(text))
    with pytest.raises(ValueError, match="source"):
        construct(text, _syntax(text), (slots[0].model_copy(update={"quote": "xyz"}), slots[1]))


def test_cross_sentence_span_is_a_separate_diagnostic_and_repeats_are_ambiguous():
    text = "Mira canta. Luz mira."
    words = _syntax(text)[0].tokens
    sentences = (SyntaxSentence(words[:2], ()), SyntaxSentence(words[2:], ()))
    operands = (_quote(text, "Mira"), _quote(text, "Luz"))
    assert construct(text, sentences, operands).reason == "outside_one_sentence"
    assert construct(text, sentences, operands, envelope=True).interval == (0, 15)
    text = "Sol ve Sol"
    operands = (_quote(text, "Sol"), _quote(text, "ve"))
    for envelope in (False, True):
        assert construct(text, _syntax(text), operands, _quote(text, "ve Sol"),
                         envelope=envelope).reason == "ambiguous_occurrence"
    sentence = _syntax(text)[0]
    invalid = (replace(sentence, tokens=(replace(sentence.tokens[0], head=1), *sentence.tokens[1:])),)
    with pytest.raises(ValueError, match="path"):
        construct(text, invalid, operands)


def test_archive_rejects_changed_bytes(tmp_path):
    receipt = tmp_path / "input"
    receipt.write_bytes(b"changed")
    with pytest.raises(ValueError, match="modified"):
        _pinned(receipt, "0" * 64)
