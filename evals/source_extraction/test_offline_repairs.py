"""Prototypes use unseen text and variable labels, with no live model or fixture truth."""

from dataclasses import replace

import pytest
from belief_worlds.literal_qualification import LiteralQualifier
from belief_worlds.occurrence_trial import OccurrenceTrial, Readings
from belief_worlds.offline_schema import Sample
from belief_worlds.prefix_recovery import ReplayCursor
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
)
from test_semantic_typing import _example


def _syntax(message):
    verb = SyntaxToken(2, 0, "root", "operar", "VERB", frozenset({"Mood=Ind", "VerbForm=Fin"}), 4, 9)
    return (SyntaxSentence((
        SyntaxToken(1, 2, "nsubj", "Luz", "PROPN", frozenset(), 0, 3),
        verb,
        SyntaxToken(3, 2, "obj", "Arco", "NOUN", frozenset(), 10, len(message.text)),
    ), ()),)


def _readings(view):
    sample = Sample(view, frozenset(row.member_id for row in view.relationships), ())
    return Readings((sample,), (sample,))


def test_nested_mentions_keep_parent_and_do_not_redirect_or_inherit_identity():
    m, baseline = _example(1, "Arco Norte", "gremio")
    sample = prepare_catalogue(m, baseline, (), ()).bind(CatalogueReply(mentions=[
        CatalogueMention(quote="Arco", label="tramo", occurrence=1),
    ])).expanded
    syntax = (replace(_syntax(m)[0], names=(NamedSpan(10, 14, "ORG"),)),)
    variants = OccurrenceTrial().extract(m, baseline, syntax, _readings(sample))
    for view in [variants.mentions, variants.selective, variants.combined]:
        validate_source(m, view)
        assert view.entities[:-1] == baseline.entities
        child = view.entities[-1]
        assert child.span.quote == "Arco" and child.reference != baseline.entities[-1].reference
        assert child.identity == "unresolved" and child.proposed_type == "tramo"
        assert view.relationships == baseline.relationships
    assert OccurrenceTrial().extract(m, baseline, (), _readings(sample)).selective == baseline


def test_predicates_require_shared_anchors_exact_direction_and_force():
    message, baseline = _example(1, "Arco", "gremio", predicate="opera")
    _, other = _example(1, "Arco", "gremio", predicate="operar")
    trial = OccurrenceTrial()
    out = trial.extract(message, baseline, _syntax(message), _readings(other))
    original, = baseline.relationships
    assert out.meanings.relationships == (original.model_copy(update={"predicate": "operar"}),)
    for _, conflict in (
        _example(1, "Arco", "gremio", predicate="operar", negative=True),
        _example(1, "Arco", "gremio", predicate="operar", reverse=True),
        _example(1, "Arco", "gremio", predicate="supervisa"),
    ):
        out = trial.extract(message, baseline, _syntax(message), _readings(conflict))
        assert out.meanings.relationships == (original,)
    one = _readings(other)
    assert trial.extract(message, baseline, _syntax(message), Readings(one.flat, ())).meanings == baseline
    with pytest.raises(ValueError, match="mismatch"):
        trial.extract(message, baseline, (), _readings(_example(2, "Arco", "gremio")[1]))


def test_shared_determiner_trimming_does_not_count_as_an_exact_reading():
    m, baseline = _example(1, "el taller", "lugar")
    subject, verb, _ = _syntax(m)[0].tokens
    syntax = (SyntaxSentence((
        subject, verb,
        SyntaxToken(3, 4, "det", "el", "DET", frozenset(), 10, 12),
        SyntaxToken(4, 2, "obj", "taller", "NOUN", frozenset(), 13, 19),
    ), ()),)
    trial = OccurrenceTrial().extract(m, baseline, syntax, _readings(baseline))
    assert trial.mentions.entities[-1].span.quote == "taller"
    assert trial.details["mentions"]["suggested"][0]["exact_readings"] == []
    assert trial.selective == baseline


def test_literal_reader_checks_real_binding_but_never_grants_authority():
    m, view = _example(1, "Arco", "gremio", predicate="opera")
    reader = LiteralQualifier.read(m, _syntax(m))
    row, = reader.check(m, view)
    assert row["shadow_support"] and row["reason"] == "unsupported_source_form"
    assert view.relationships[0].qualification == "unverified"
    for _, conflict in (
        _example(1, "Arco", "gremio", predicate="opera", negative=True),
        _example(1, "Arco", "gremio", predicate="opera", reverse=True),
        _example(1, "Arco", "gremio", predicate="supervisa"),
    ):
        assert not reader.check(m, conflict)[0]["shadow_support"]
    sentence, = _syntax(m)
    for feature in ("Polarity=Neg", "Voice=Pass", "Tense=Fut"):
        a, b, c = sentence.tokens
        unsafe = replace(sentence, tokens=(a, replace(b, features=b.features | {feature}), c))
        assert not LiteralQualifier.read(m, (unsafe,)).readings
    forwarded, _ = _example(1, "Arco", "gremio", origin="another")
    assert not LiteralQualifier.read(forwarded, _syntax(m)).readings


def test_paraphrases_need_two_prior_sources_and_matching_typed_roles():
    trial = OccurrenceTrial()

    def observe(day, actor, label="dirige"):
        m, left = _example(day, "Torre", "taller", actor=actor, predicate="gestiona")
        _, right = _example(day, "Torre", "taller", actor=actor, predicate=label)
        trial.history.learn(m, Readings(_readings(left).flat + _readings(right).flat, _readings(right).situations))

    def propose(label="taller"):
        m, old = _example(5, "Bahia", label, predicate="gestiona")
        _, new = _example(5, "Bahia", label, predicate="dirige")
        return trial.extract(m, old, _syntax(m), _readings(new)).meanings.relationships[0]

    observe(1, "a")
    observe(2, "a")
    observe(6, "c")
    assert propose().predicate == "gestiona"
    observe(3, "b")
    assert propose().predicate == "dirige"
    assert propose("other").predicate == "gestiona"
    observe(4, "c", "coordina")
    assert propose().predicate == "gestiona"


def test_restart_rechecks_exact_stream_and_does_not_skip_or_duplicate():
    first, a = _example(1, "Arco", "gremio")
    second, b = _example(2, "Mirador", "estudio")
    messages = first, second
    cursor = ReplayCursor(messages, "Oficios", "one")
    key, _ = cursor.request()
    cursor.receive(key, a)
    second_key, wire = cursor.request()
    with pytest.raises(ValueError, match="another request"):
        cursor.receive(key, a)
    cursor.receive(second_key, None)
    snapshot = cursor.checkpoint()
    with pytest.raises(ValueError, match="Incomplete"):
        cursor.branch(second)
    with pytest.raises(ValueError, match="Different stream"):
        ReplayCursor.restore(messages, cursor.domain, "changed", snapshot, {key.request: a})
    with pytest.raises(ValueError, match="changed archived"):
        ReplayCursor.restore(messages, cursor.domain, cursor.producer, snapshot, {key.request: b})
    resume = ReplayCursor.restore(messages, cursor.domain, cursor.producer, snapshot, {key.request: a})
    retry, retry_wire = resume.request()
    assert retry.ordinal == 2 and retry.request == second_key.request and retry_wire == wire
    with pytest.raises(ValueError, match="another request"):
        resume.receive(second_key, b)
    with pytest.raises(ValueError, match="mismatch"):
        resume.receive(retry, a)
    bad = b.relationships[0].model_copy(update={"object": b.relationships[0].subject})
    with pytest.raises(ValueError, match="detached"):
        resume.receive(retry, b.model_copy(update={"relationships": (bad,)}))
    assert resume.checkpoint() == snapshot
    resume.receive(retry, b)
    assert resume.prefix.past == messages
    cursor.receive(retry, None)
    with pytest.raises(ValueError, match="exhausted"):
        cursor.request()
    assert cursor.prefix.past == (first,)


def test_forked_answers_are_isolated_and_bound_to_their_own_request():
    m, a = _example(1, "Arco", "gremio")
    second, b = _example(2, "Mirador", "estudio")
    third, c = _example(3, "Plaza", "torre")
    cursor = ReplayCursor((m,), "Oficios", "one")
    cursor.receive(cursor.request()[0], a)
    left, right = cursor.branch(second), cursor.branch(third)
    assert left.prefix.receipt() == right.prefix.receipt()
    l, r = left.request()[0], right.request()[0]
    left.receive(l, b)
    with pytest.raises(ValueError, match="another request"):
        right.receive(l, b)
    right.receive(r, c)
    assert left.prefix.past == (m, second) and right.prefix.past == (m, third) and cursor.prefix.past == (m,)
