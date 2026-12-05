"""Configured generic paths propose coordinated nouns; two lanes still qualify them."""

from dataclasses import replace

import pytest
from memorii.core.memory_evolution.source_graph_parser import SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis
from memorii.core.semantic_ingestion.relational_noun_candidates import (
    DependencyStep,
    RelationalNounCandidate,
    RelationalNounPattern,
    relational_noun_candidates,
)
from memorii.core.semantic_ingestion.relational_noun_qualification import (
    RawSourceAnalysisV1,
    RelationalNounLanePolicy,
    RelationalNounSelection,
    RelationalScopePolicy,
    source_relational_noun_candidates,
)
from tests.unit.core.semantic_ingestion.test_relational_noun_candidates import _token
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _analysis


def _path(direction, relation):
    return DependencyStep(direction, frozenset({relation}))


def _pair(noun1, noun2, *, negative=False):
    negation = " not" if negative else ""
    text = f"For Alabaster, Mira is{negation} {noun1} and Tess is {noun2}."
    words = [("For", "ADP"), ("Alabaster", "PROPN"), (",", "PUNCT"), ("Mira", "PROPN"), ("is", "AUX")]
    if negative:
        words.append(("not", "PART"))
    words.extend(((noun1, "NOUN"), ("and", "CCONJ"), ("Tess", "PROPN"), ("is", "AUX"),
                  (noun2, "NOUN"), (".", "PUNCT")))
    first, second = 5 + int(negative), 9 + int(negative)
    ud = [(1, "case"), (first, "obl"), (first, "punct"), (first, "nsubj"), (first, "cop")]
    if negative:
        ud.append((first, "advmod"))
    ud.extend(((-1, "root"), (second, "cc"), (second, "nsubj"), (second, "cop"),
               (first, "conj"), (first, "punct")))
    other = 8 + int(negative)
    sp = [(4, "prep"), (0, "pobj"), (4, "punct"), (4, "nsubj"), (-1, "root")]
    if negative:
        sp.append((4, "neg"))
    sp.extend(((4, "attr"), (other, "cc"), (other, "nsubj"), (4, "conj"),
               (other, "attr"), (4, "punct")))
    def material(arcs):
        return tuple((surface, upos, head, relation, ()) for (surface, upos), (head, relation)
                     in zip(words, arcs, strict=True))
    first_analysis, _ = _analysis(text, material(ud))
    second_analysis, _ = _analysis(text, material(sp))
    second_analysis = LinguisticAnalysis.create(**{
        **second_analysis.model_dump(mode="python", exclude={"analysis_digest"}),
        "analyzer_manifest_digest": "b" * 64, "analyzer_fingerprint": "c" * 64,
    })
    def down(value):
        return _path("down", value)
    def up(value):
        return _path("up", value)
    def pattern(subject, obj, assertion):
        return RelationalNounPattern(frozenset({"NOUN"}), subject, obj, assertion,
                                     frozenset({"AUX"}), assertion_scope="prefix_through_roles")
    stanza = (replace(pattern((down("obl"),), (down("nsubj"),), (down("cop"),)),
                       continuation_path=(down("conj"),), continuation_relations=frozenset({"cc", "nsubj", "cop"}),
                       boundary_relations=frozenset({"cc"}),
                       boundary_lemmas=frozenset({"and"})),
              pattern((up("conj"), down("obl")), (down("nsubj"),), (down("cop"),)))
    spacy = (replace(pattern((up("attr"), down("prep"), down("pobj")), (up("attr"), down("nsubj")), (up("attr"),)),
                     continuation_path=(up("attr"), down("conj")), continuation_relations=frozenset({"cc", "nsubj", "attr"}),
                     boundary_relations=frozenset({"cc"}),
                     boundary_lemmas=frozenset({"and"})),
             pattern((up("attr"), up("conj"), down("prep"), down("pobj")),
                     (up("attr"), down("nsubj")), (up("attr"),)))
    scope = RelationalScopePolicy(frozenset({"case", "obl", "punct", "nsubj", "cop", "root", "cc", "conj",
                                            "prep", "pobj", "attr", "advmod", "neg"}),
        frozenset({"not", "no"}), frozenset({("Polarity", "Neg"), ("Mood", "Cnd")}), frozenset({",", "."}))
    selection = RelationalNounSelection("f" * 64, first_analysis.source_id, first_analysis.source_digest,
        first_analysis.preparation_fingerprint, first_analysis.segment_id, first_analysis.segment_language_route_digest,
        RelationalNounLanePolicy(first_analysis.analyzer_manifest_digest, first_analysis.analyzer_fingerprint, stanza, scope),
        RelationalNounLanePolicy(second_analysis.analyzer_manifest_digest, second_analysis.analyzer_fingerprint, spacy, scope))
    lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest=selection.selection_digest, analysis=analysis)
                  for lane, analysis in zip(("stanza", "spacy"), (first_analysis, second_analysis), strict=True))
    return text, selection, lanes


@pytest.mark.parametrize(("first", "second"), [("custodian", "archivist"), ("navigator", "mediator")])
def test_configured_paths_agree_on_generic_coordinated_roles(first, second):
    text, selection, lanes = _pair(first, second)
    candidates = source_relational_noun_candidates(text=text, segment_start=0, segment_end=len(text),
                                                    raw_lanes=lanes, selection=selection)
    assert {(item.predicate, text[slice(*item.subject_span)], text[slice(*item.object_span)],
             text[slice(*item.assertion_span)]) for item in candidates} == {
        (first, "Alabaster", "Mira", f"For Alabaster, Mira is {first}"),
        (second, "Alabaster", "Tess", f"For Alabaster, Mira is {first} and Tess is {second}"),
    }
    assert all(isinstance(item, RelationalNounCandidate) for item in candidates)


def test_negative_scope_and_analyzer_disagreement_do_not_qualify():
    text, selection, lanes = _pair("custodian", "archivist", negative=True)
    assert not source_relational_noun_candidates(text=text, segment_start=0, segment_end=len(text),
                                                 raw_lanes=lanes, selection=selection)
    text, selection, lanes = _pair("custodian", "archivist")
    without_second = replace(selection.spacy, patterns=selection.spacy.patterns[:1])
    candidates = source_relational_noun_candidates(text=text, segment_start=0, segment_end=len(text),
        raw_lanes=lanes, selection=replace(selection, spacy=without_second))
    assert {item.predicate for item in candidates} == {"custodian"}
    reversed_roles = replace(selection.spacy, patterns=tuple(replace(pattern, subject_path=pattern.object_path,
        object_path=pattern.subject_path) for pattern in selection.spacy.patterns))
    assert not source_relational_noun_candidates(text=text, segment_start=0, segment_end=len(text),
        raw_lanes=lanes, selection=replace(selection, spacy=reversed_roles))


def test_scoped_assertion_keeps_a_sentence_final_copula():
    text = "For Alabaster, Mira custodian is."
    tokens = (_token(text, "For", 1, 2, "case", "ADP"),
              _token(text, "Alabaster", 2, 5, "obl", "PROPN"),
              _token(text, ",", 3, 5, "punct", "PUNCT"),
              _token(text, "Mira", 4, 5, "nsubj", "PROPN"),
              _token(text, "custodian", 5, 0, "root", "NOUN"),
              _token(text, "is", 6, 5, "cop", "AUX"),
              _token(text, ".", 7, 5, "punct", "PUNCT"))
    pattern = RelationalNounPattern(frozenset({"NOUN"}), (_path("down", "obl"),),
        (_path("down", "nsubj"),), (_path("down", "cop"),), frozenset({"AUX"}),
        assertion_scope="prefix_through_roles")
    candidate, = relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, ()), patterns=(pattern,))
    assert text[slice(*candidate.assertion_span)] == text[:-1]


@pytest.mark.parametrize("with_sibling", [False, True])
def test_shortened_assertion_cannot_drop_a_trailing_temporal_modifier(with_sibling):
    text = "For Alabaster, Mira is custodian until December"
    if with_sibling:
        text += " and Tess is archivist"
    text += "."
    parts = [("For", 2, "case", "ADP"), ("Alabaster", 6, "obl", "PROPN"), (",", 6, "punct", "PUNCT"),
             ("Mira", 6, "nsubj", "PROPN"), ("is", 6, "cop", "AUX"), ("custodian", 0, "root", "NOUN"),
             ("until", 8, "case", "ADP"), ("December", 6, "obl:tmod", "PROPN")]
    if with_sibling:
        parts.extend((("and", 12, "cc", "CCONJ"), ("Tess", 12, "nsubj", "PROPN"),
                      ("is", 12, "cop", "AUX"), ("archivist", 6, "conj", "NOUN")))
    parts.append((".", 6, "punct", "PUNCT"))
    cursor, tokens = 0, []
    for index, (word, head, relation, upos) in enumerate(parts, start=1):
        start = text.index(word, cursor)
        cursor = start + len(word)
        tokens.append(SyntaxToken(index, head, relation, word.casefold(), upos, frozenset(), start, cursor))
    pattern = RelationalNounPattern(frozenset({"NOUN"}), (_path("down", "obl"),),
        (_path("down", "nsubj"),), (_path("down", "cop"),), frozenset({"AUX"}),
        assertion_scope="prefix_through_roles", continuation_path=(_path("down", "conj"),),
        continuation_relations=frozenset({"cc", "nsubj", "cop"}),
        boundary_relations=frozenset({"cc"}), boundary_lemmas=frozenset({"and"}))
    assert not relational_noun_candidates(text=text, sentence=SyntaxSentence(tuple(tokens), ()), patterns=(pattern,))


def test_shortened_assertion_withholds_ambiguous_sibling_modifier():
    text = "For Alabaster, Mira is custodian and Tess is archivist until December."
    parts = [("For", 2, "case", "ADP"), ("Alabaster", 6, "obl", "PROPN"), (",", 6, "punct", "PUNCT"),
             ("Mira", 6, "nsubj", "PROPN"), ("is", 6, "cop", "AUX"), ("custodian", 0, "root", "NOUN"),
             ("and", 10, "cc", "CCONJ"), ("Tess", 10, "nsubj", "PROPN"), ("is", 10, "cop", "AUX"),
             ("archivist", 6, "conj", "NOUN"), ("until", 12, "case", "ADP"),
             ("December", 10, "obl:tmod", "PROPN"), (".", 6, "punct", "PUNCT")]
    cursor, tokens = 0, []
    for index, (word, head, relation, upos) in enumerate(parts, start=1):
        start = text.index(word, cursor)
        cursor = start + len(word)
        tokens.append(SyntaxToken(index, head, relation, word.casefold(), upos, frozenset(), start, cursor))
    pattern = RelationalNounPattern(frozenset({"NOUN"}), (_path("down", "obl"),),
        (_path("down", "nsubj"),), (_path("down", "cop"),), frozenset({"AUX"}),
        assertion_scope="prefix_through_roles", continuation_path=(_path("down", "conj"),),
        continuation_relations=frozenset({"cc", "nsubj", "cop"}))
    assert not relational_noun_candidates(text=text, sentence=SyntaxSentence(tuple(tokens), ()), patterns=(pattern,))
