"""Source-local alternatives preserve the control, its roles and its evidence."""
from dataclasses import replace

import pytest
from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    PropositionVersion,
    ScalarValue,
    UnresolvedItem,
)
from memorii.core.semantic_ingestion.context_prompts import (
    Normalization,
    SchemaHint,
    Verification,
)
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_guidance import (
    prepare_refinement,
    retain_suggestions,
    suggest_pairs,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    LinkReply,
)
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion
from test_relationship_candidates import _decision, _link
from test_relationship_occurrences import _entity, _message, _result


def _suggestions(*items):
    return tuple(MentionSuggestion(i, quote, occurrence) for i, (quote, occurrence) in enumerate(items, 1001))


def _catalogue(text, *mentions):
    message = _message(text)
    rows = [CatalogueMention(quote=quote, occurrence=occurrence, label=None) for quote, occurrence in mentions]
    return prepare_catalogue(message, _result(message), (), ()).bind(CatalogueReply(mentions=rows))


def test_retained_slots_are_detached_unique_literal_and_projected_only_when_used():
    text = "Luz 12 Luz Vega canta"
    message = _message(text)
    linked = _entity(text, 0, 3, "linked")
    literal = _entity(text, 4, 6, "number", literal=ScalarValue(kind="label", value="12"))
    collision = EntityReference(kind="local", entity_id="occurrence:7:10:2")
    raw = _result(message, (linked, literal), unresolved=(UnresolvedItem(reason="open", candidates=(collision,)),))
    suggestions = _suggestions(("canta", 1), ("Luz Vega", 1), ("Luz", 2), ("Luz", 1), ("12", 1), ("Luz", 2))
    base = prepare_catalogue(message, raw, suggestions, ()).bind(CatalogueReply(mentions=[]))
    kept = retain_suggestions(base, suggestions)
    assert kept.expanded == base.expanded == raw
    assert kept.slots[:1] == base.slots == base.aliases
    assert kept.slots == kept.aliases and kept.overflow == 0
    assert [(e.span.quote, e.span.start) for e in kept.slots] == [
        ("Luz", 0), ("Luz", 7), ("Luz Vega", 7), ("canta", 16),
    ]
    assert kept.slots[1].member_id == "occurrence-member:3" and kept.slots[1].reference != collision
    assert all(e.proposed_type is None and e.identity == "unresolved" for e in kept.slots)
    mentions = kept.observation()["mentions"]
    assert isinstance(mentions, list) and mentions[1]["occurrence"] == 2
    assert retain_suggestions(kept, suggestions) == kept
    found = kept.bind(LinkReply.model_validate({"relationships": [_link(
        subject=3, object=4, attribution=None, evidence=text, predicate="realiza",
    )]}))
    assert found.combined.entities == (*raw.entities, *kept.slots[2:])
    assert found.screen(_decision(evidence=text)) == found.combined
    assert found.screen(_decision("unsupported", evidence=text)) == raw
    assert prepare_refinement(message, found.combined, (), kept.aliases).empty


@pytest.mark.parametrize(("count", "added", "omitted"), [(63, 1, 1), (64, 0, 2), (66, 0, 2)])
def test_retention_counts_distinct_omissions_separately_from_existing_overflow(count, added, omitted):
    text = "x " * count + "y z"
    message = _message(text)
    raw = _result(message, [_entity(text, 2 * i, 2 * i + 1, str(i)) for i in range(count)])
    base = prepare_catalogue(message, raw, (), ()).bind(CatalogueReply(mentions=[]))
    kept = retain_suggestions(base, _suggestions(("z", 1), ("y", 1), ("z", 1), ("x", count)))
    assert len(kept.slots) == len(base.slots) + added == 64
    assert kept.overflow - base.overflow == omitted
    assert kept.slots[:len(base.slots)] == base.slots
    if added:
        assert kept.slots[-1].span.quote == "y"


def test_retention_rejects_wrong_source_and_overlapping_ordinal():
    base = _catalogue("aaaa")
    with pytest.raises(ValueError, match="source mismatch"):
        retain_suggestions(replace(base, message=_message("bbbb")), ())
    with pytest.raises(ValueError, match="does not match source"):
        retain_suggestions(base, _suggestions(("aa", 3)))


def _syntax(text, *words):
    return SyntaxSentence(tuple(
        SyntaxToken(i, head, "dep", word, "X", frozenset(), text.index(word), text.index(word) + len(word))
        for i, (word, head) in enumerate(words, 1)
    ), ())


def test_dependency_pairs_rotate_through_partners_before_filling_the_limit():
    text = "aa bb cc dd ee ff gg"
    base = _catalogue(text, *((word, 1) for word in text.split()))
    sentence = _syntax(text, *((word, int(i != 0)) for i, word in enumerate(text.split())))
    assert suggest_pairs(base, (sentence,)) == (
        (1, 2), (1, 3), (1, 4), (1, 5), (1, 6), (1, 7),
        (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (2, 4), (5, 7), (3, 5), (4, 6), (2, 5),
    )
    # No nomination constrains the binder or forces its direction.
    link = _link(subject=7, object=2, evidence=text, attribution=None)
    assert base.bind(LinkReply.model_validate({"relationships": [link]})).new_links


def test_shallowest_head_breaks_ties_by_path_and_allows_other_sentences():
    text = "aa bb cc dd ee. ff"
    base = _catalogue(text, ("bb cc", 1), ("dd", 1), ("ee", 1), ("ff", 1))
    first = _syntax(text, ("aa", 0), ("bb", 1), ("cc", 1), ("dd", 2), ("ee", 3))
    second = _syntax(text, ("ff", 0))
    assert suggest_pairs(base, (first, second)) == ((1, 2), (1, 3), (1, 4), (2, 3), (3, 4), (2, 4))
    assert suggest_pairs(base, (first,)) == ((1, 2), (1, 3), (2, 3))
    changed = replace(first, tokens=tuple(replace(token, head=3) if token.id == 2 else token for token in first.tokens))
    assert suggest_pairs(base, (changed,))[0] == (1, 3)


@pytest.mark.parametrize(("subject", "target"), [(1, 2), (2, 1)])
def test_primary_pairs_are_excluded_in_both_directions_only_for_unique_positions(subject, target):
    text = "Ray joins Kai"
    base = _catalogue(text, ("Ray", 1), ("Kai", 1))
    link = _link(subject=subject, object=target, evidence=text, attribution=None)
    raw = base.bind(LinkReply.model_validate({"relationships": [link]})).combined
    syntax = (_syntax(text, ("Ray", 2), ("joins", 0), ("Kai", 2)),)
    control = prepare_catalogue(base.message, raw, (), ()).bind(CatalogueReply(mentions=[]))
    assert suggest_pairs(control, syntax) == ()
    extra = _entity(text, 4, 9, "other", reference=raw.entities[0].reference)
    ambiguous = raw.model_copy(update={"entities": (*raw.entities, extra)})
    control = prepare_catalogue(base.message, ambiguous, (), ()).bind(CatalogueReply(mentions=[]))
    assert len(suggest_pairs(control, syntax)) == 3


def test_bad_or_missing_syntax_is_unavailable_even_for_tokens_outside_the_slots():
    base = _catalogue("aa bb cc", ("aa", 1))
    sentence = _syntax(base.message.text, ("aa", 0), ("bb", 1), ("cc", 2))
    assert suggest_pairs(base, (sentence,)) == ()
    with pytest.raises(ValueError, match="missing"):
        suggest_pairs(base, ())
    for changes in ({"head": 3}, {"head": 4}, {"id": 1}, {"id": 0}, {"end": 100}):
        bad = replace(sentence.tokens[1], **changes)
        with pytest.raises(ValueError, match="dependency"):
            suggest_pairs(base, (replace(sentence, tokens=(sentence.tokens[0], bad, sentence.tokens[2])),))
    with pytest.raises(ValueError, match="dependency"):
        suggest_pairs(base, (replace(sentence, tokens=(*sentence.tokens[:2], replace(sentence.tokens[2], id=9))),))


def _screened():
    text = "aaaaa dijo que Bea dudaba de Teo."
    base = _catalogue(text, ("aa", 2), ("Bea", 1), ("Teo", 1))
    rows = [_link(predicate=predicate, evidence=text, attribution=3, polarity="negative")
            for predicate in ("sigue", "atiende", "llama")]
    found = base.bind(LinkReply.model_validate({"relationships": rows}))
    return base.message, found.screen(_opinions(text, "supported", "supported", "supported"))


def _opinions(text, *verdicts):
    return Verification(decisions=[_decision(verdict, index=i, evidence=text).decisions[0]
                                   for i, verdict in enumerate(verdicts, 1)])


def _edits(*predicates, reverse=False):
    return Normalization.model_validate({
        "entities": [{"index": i, "label": label} for i, label in enumerate(("persona", None, None), 1)],
        "relationships": [{"index": i, "label": label, "reverse": reverse}
                          for i, label in reversed(list(enumerate(predicates, 1)))],
    })


def test_refinement_rechecks_only_changed_predicates_and_restores_unsupported_originals():
    message, original = _screened()
    hints = (SchemaHint(name="Bea", type_label=None, predicates=("escribe",)),)
    batch = prepare_refinement(message, original, hints, ())
    wire = batch.observation()
    assert wire["context"] == [hints[0].model_dump(mode="json")]
    entities, relationships = wire["entities"], wire["relationships"]
    assert isinstance(entities, list) and isinstance(relationships, list)
    assert entities[0]["occurrence"] == relationships[0]["subject_occurrence"] == 2
    edit = batch.normalize(_edits(None, "ayuda", "llamaba"))
    assert edit.changed == (1, 2)
    assert edit.typed.relationships == original.relationships
    assert original.entities[0].proposed_type is None and edit.typed.entities[0].proposed_type == "persona"
    verification = edit.observation()
    assert set(verification) == {"source_text", "relationships"}
    claims = verification["relationships"]
    assert isinstance(claims, list)
    assert [(row["index"], row["subject_occurrence"], row["predicate"]) for row in claims] == [
        (1, 2, "ayuda"), (2, 2, "llamaba"),
    ]
    for verdict in ("contradicted", "unsupported", "insufficient"):
        screened = edit.screen(_opinions(message.text, verdict, "supported"))
        assert screened.entities == edit.typed.entities
        assert screened.relationships == (*original.relationships[:2],
                                           original.relationships[2].model_copy(update={"predicate": "llamaba"}))
    noop = batch.normalize(_edits("sigue", None, None))
    assert noop.changed == () and noop.observation()["relationships"] == []
    assert noop.screen(Verification(decisions=[])) == noop.typed


def test_duplicate_edits_are_rejected_before_and_after_selective_restoration():
    message, original = _screened()
    batch = prepare_refinement(message, original, (), ())
    for labels in (("atiende", None, None), ("ayuda", "ayuda", None)):
        with pytest.raises(ValueError, match="duplicate"):
            batch.normalize(_edits(*labels))
    swap = batch.normalize(_edits("atiende", "sigue", None))
    assert swap.screen(_opinions(message.text, "supported", "supported")) == swap.normalized
    with pytest.raises(ValueError, match="duplicate"):
        swap.screen(_opinions(message.text, "supported", "insufficient"))


def test_incomplete_unsafe_reversed_and_unbound_refinements_fail_closed():
    message, original = _screened()
    batch = prepare_refinement(message, original, (), ())
    with pytest.raises(ValueError, match="source mismatch"):
        prepare_refinement(_message("other"), original, (), ())
    with pytest.raises(ValueError, match="reversal"):
        batch.normalize(_edits("ayuda", None, None, reverse=True))
    with pytest.raises(ValueError, match="label"):
        batch.normalize(_edits(" bad ", None, None))
    with pytest.raises(ValueError, match="indices"):
        batch.normalize(_edits("ayuda", None))
    edit = batch.normalize(_edits("ayuda", None, None))
    with pytest.raises(ValueError, match="evidence"):
        edit.screen(_decision(evidence="invented"))
    with pytest.raises(ValueError, match="inconsistent"):
        edit.screen(_decision(evidence=message.text, direction=False))
    with pytest.raises(ValueError, match="indices"):
        edit.screen(Verification(decisions=[]))


def test_refinement_excludes_protected_ambiguous_and_nonlocal_material():
    message, original = _screened()
    row, other, last = original.relationships
    proof = other.model_copy(update={"source_evidence_id": "evidence"})
    protected = original.model_copy(update={"relationships": (row, proof, last)})
    assert prepare_refinement(message, protected, (), ()).empty
    competing = _entity(message.text, 2, 4, "another")
    conflict = original.model_copy(update={"entities": (*original.entities, competing)})
    batch = prepare_refinement(message, conflict, (), ())
    assert batch.entities == (1, 2) and batch.relationships == ()
    speaker = original.entities[2]
    for changes in ({"issuer_namespace": "keyed"},
                    {"evidence": (speaker.evidence[0].model_copy(update={"scope": "elsewhere"}),)}):
        view = original.model_copy(update={"entities": (*original.entities[:2], speaker.model_copy(update=changes))})
        batch = prepare_refinement(message, view, (), ())
        assert batch.entities == (0, 1) and batch.relationships == ()
    version = PropositionVersion(proposition_id="p", version_id="v")
    for changes in ({"basis": "inferred"}, {"correction_target": version}, {"compared": (version,)},
                    {"assessment": row.assessment.model_copy(update={"projected_status": "disputed"})},
                    {"evidence": (row.evidence[0].model_copy(update={"scope": "elsewhere"}),)}):
        view = original.model_copy(update={"relationships": (row.model_copy(update=changes), other, last)})
        assert prepare_refinement(message, view, (), ()).relationships == (1, 2)
