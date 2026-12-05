"""Two complete source-bound raw lanes and explicit scope policy are required."""

from dataclasses import replace

import pytest
from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis
from memorii.core.semantic_ingestion.relational_noun_candidates import (
    DependencyStep,
    RelationalNounCandidate,
    RelationalNounPattern,
)
from memorii.core.semantic_ingestion.relational_noun_qualification import (
    RawSourceAnalysisV1,
    RelationalNounLanePolicy,
    RelationalNounSelection,
    RelationalScopePolicy,
    qualifies_relational_noun_candidate,
)
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _analysis


def _case(text, words, noun, entity, person, negative=()):
    first, _ = _analysis(text, words)
    fields = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**fields, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    pattern = RelationalNounPattern(
        predicate_upos=frozenset({"NOUN"}),
        subject_path=(DependencyStep("down", frozenset({"nmod"})),),
        object_path=(DependencyStep("up", frozenset({"nsubj"})),),
        assertion_path=(DependencyStep("up", frozenset({"nsubj"})), DependencyStep("down", frozenset({"cop"}))),
        assertion_upos=frozenset({"AUX"}),
    )
    scope = RelationalScopePolicy(
        allowed_dependencies=frozenset({"det", "case", "nmod", "nsubj", "cop", "root", "punct", "advmod"}),
        forbidden_lemmas=frozenset({"not", "no", "pas"}),
        forbidden_features=frozenset({("Polarity", "Neg"), ("PronType", "Neg"), ("Mood", "Cnd")}),
        terminal_punctuation=frozenset({"."}),
    )
    policies = tuple(RelationalNounLanePolicy(a.analyzer_manifest_digest, a.analyzer_fingerprint, (pattern,), scope)
                     for a in (first, second))
    selection = RelationalNounSelection("f" * 64, first.source_id, first.source_digest, first.preparation_fingerprint,
                                        first.segment_id, first.segment_language_route_digest, *policies)
    lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=a)
                  for lane, a in zip(("stanza", "spacy"), (first, second), strict=True))
    def span(word):
        start = text.index(word)
        return start, start + len(word)
    candidate = RelationalNounCandidate(noun.casefold(), span(noun), span(entity), span(person),
                                        (0, len(text.rstrip("."))))
    return selection, lanes, candidate


def _qualify(text, case):
    selection, lanes, candidate = case
    return qualifies_relational_noun_candidate(candidate=candidate, text=text, segment_start=0, segment_end=len(text),
                                              raw_lanes=lanes, selection=selection)


@pytest.mark.parametrize(("text", "words", "noun", "entity", "person"), [
    ("The curator of Meridian is Lina.", (("The", "DET", 1, "det", ()), ("curator", "NOUN", 5, "nsubj", ()),
     ("of", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()), ("is", "AUX", 5, "cop", ()),
     ("Lina", "PROPN", -1, "root", ()), (".", "PUNCT", 5, "punct", ())), "curator", "Meridian", "Lina"),
    ("La tutora de Meridian es Lina.", (("La", "DET", 1, "det", ()), ("tutora", "NOUN", 5, "nsubj", ()),
     ("de", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()), ("es", "AUX", 5, "cop", ()),
     ("Lina", "PROPN", -1, "root", ()), (".", "PUNCT", 5, "punct", ())), "tutora", "Meridian", "Lina"),
    ("La gardienne de Meridian est Lina.", (("La", "DET", 1, "det", ()), ("gardienne", "NOUN", 5, "nsubj", ()),
     ("de", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()), ("est", "AUX", 5, "cop", ()),
     ("Lina", "PROPN", -1, "root", ()), (".", "PUNCT", 5, "punct", ())), "gardienne", "Meridian", "Lina"),
])
def test_complete_independent_raw_lanes_qualify_generic_nouns(text, words, noun, entity, person):
    case = _case(text, words, noun, entity, person)
    assert _qualify(text, case)
    selection, lanes, candidate = case
    swapped = RelationalNounCandidate(candidate.predicate, candidate.predicate_span, candidate.object_span,
                                      candidate.subject_span, candidate.assertion_span)
    assert not _qualify(text, (selection, lanes, swapped))
    first = lanes[0].analysis
    body = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    incomplete = LinguisticAnalysis.create(**{**body, "status": "partial", "diagnostics": ("analyzer_failed",)})
    changed = RawSourceAnalysisV1.create(lane="stanza", selection_digest=selection.selection_digest, analysis=incomplete)
    assert not _qualify(text, (selection, (changed, lanes[1]), candidate))


def test_negative_scope_is_withheld():
    text = "The curator of Meridian is not Lina."
    words = (("The", "DET", 1, "det", ()), ("curator", "NOUN", 6, "nsubj", ()),
             ("of", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()),
             ("is", "AUX", 6, "cop", ()), ("not", "PART", 6, "advmod", ()),
             ("Lina", "PROPN", -1, "root", ()), (".", "PUNCT", 6, "punct", ()))
    assert not _qualify(text, _case(text, words, "curator", "Meridian", "Lina"))


@pytest.mark.parametrize(("resource", "first", "second", "first_role", "second_role"), [
    ("Harbor", "Mina", "Leon", "curator", "archivist"),
    ("Cobalt", "Nia", "Omar", "steward", "registrar"),
])
@pytest.mark.parametrize("detached_second_subject", (False, True))
def test_independent_coordinated_copulas_retain_each_generic_role_and_exact_scope(
    resource, first, second, first_role, second_role, detached_second_subject,
):
    text = f"For {resource}, {first} is the {first_role} and {second} is the {second_role}."
    def word(surface, upos, head, relation):
        return surface, upos, head, relation, ()
    # The two independently selected parsers may attach the second person
    # and copula under different siblings, while agreeing on the source spans.
    stanza = (word("For", "ADP", 1, "case"), word(resource, "PROPN", 6, "obl"),
        word(",", "PUNCT", 1, "punct"), word(first, "PROPN", 6, "nsubj"),
        word("is", "AUX", 6, "cop"), word("the", "DET", 6, "det"),
        word(first_role, "NOUN", -1, "root"), word("and", "CCONJ", 11, "cc"),
        word(second, "PROPN", 11, "nsubj"), word("is", "AUX", 11, "cop"),
        word("the", "DET", 11, "det"), word(second_role, "NOUN", 6, "conj"),
        word(".", "PUNCT", 6, "punct"))
    spacy = (word("For", "ADP", 4, "prep"), word(resource, "PROPN", 0, "pobj"),
        word(",", "PUNCT", 4, "punct"), word(first, "PROPN", 4, "nsubj"),
        word("is", "AUX", -1, "root"), word("the", "DET", 6, "det"),
        word(first_role, "NOUN", 4, "attr"), word("and", "CCONJ", 6 if detached_second_subject else 4, "cc"),
        word(second, "PROPN", 6 if detached_second_subject else 9, "conj" if detached_second_subject else "nsubj"),
        word("is", "AUX", 4, "conj"),
        word("the", "DET", 11, "det"), word(second_role, "NOUN", 9, "attr"),
        word(".", "PUNCT", 4, "punct"))
    a, _ = _analysis(text, stanza)
    b, _ = _analysis(text, spacy)
    fields = {name: getattr(b, name) for name in type(b).model_fields if name != "analysis_digest"}
    b = LinguisticAnalysis.create(**{**fields, "analyzer_manifest_digest": "b" * 64,
                                     "analyzer_fingerprint": "c" * 64})
    def up(relation):
        return DependencyStep("up", frozenset({relation}))
    def down(relation):
        return DependencyStep("down", frozenset({relation}))
    stanza_first = RelationalNounPattern(frozenset({"NOUN"}), (down("obl"),), (down("nsubj"),),
        (down("cop"),), frozenset({"AUX"}), assertion_scope="prefix_through_roles",
        continuation_path=(down("conj"),), continuation_relations=frozenset({"cc", "nsubj", "cop", "det", "advmod"}),
        following_subject_path=(down("conj"), down("nsubj")),
        following_marker_path=(down("conj"), down("cop")), following_marker_upos=frozenset({"AUX"}))
    spacy_first = RelationalNounPattern(frozenset({"NOUN"}), (up("attr"), down("prep"), down("pobj")),
        (up("attr"), down("nsubj")), (up("attr"),), frozenset({"AUX"}), assertion_scope="prefix_through_roles",
        continuation_path=(up("attr"), down("conj")), continuation_relations=frozenset({"attr", "conj", "det", "nsubj", "advmod"}),
        boundary_relations=frozenset({"cc"}), boundary_lemmas=frozenset({"and"}),
        continuation_extra_paths=((down("conj"),),) if detached_second_subject else (),
        following_subject_path=((down("conj"),) if detached_second_subject
                                else (up("attr"), down("conj"), down("nsubj"))),
        following_marker_path=(up("attr"), down("conj")), following_marker_upos=frozenset({"AUX"}))
    stanza_second = RelationalNounPattern(frozenset({"NOUN"}), (up("conj"), down("obl")),
        (down("nsubj"),), (down("cop"),), frozenset({"AUX"}))
    spacy_second = RelationalNounPattern(frozenset({"NOUN"}), (up("attr"), up("conj"), down("prep"), down("pobj")),
        ((up("attr"), up("conj"), down("attr"), down("conj")) if detached_second_subject
         else (up("attr"), down("nsubj"))), (up("attr"),), frozenset({"AUX"}))
    scope = RelationalScopePolicy(frozenset({"case", "obl", "punct", "nsubj", "cop", "det", "root", "cc",
        "conj", "prep", "pobj", "attr", "advmod"}), frozenset({"not", "no"}),
        frozenset({("Polarity", "Neg")}), frozenset({".", ","}))
    selection = RelationalNounSelection("f" * 64, a.source_id, a.source_digest, a.preparation_fingerprint,
        a.segment_id, a.segment_language_route_digest,
        RelationalNounLanePolicy(a.analyzer_manifest_digest, a.analyzer_fingerprint, (stanza_first, stanza_second), scope),
        RelationalNounLanePolicy(b.analyzer_manifest_digest, b.analyzer_fingerprint, (spacy_first, spacy_second), scope))
    lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=analysis)
                  for lane, analysis in zip(("stanza", "spacy"), (a, b), strict=True))
    def span(value):
        start = text.index(value)
        return start, start + len(value)
    first_candidate = RelationalNounCandidate(first_role, span(first_role), span(resource), span(first),
                                               (0, span(first_role)[1]))
    second_candidate = RelationalNounCandidate(second_role, span(second_role), span(resource), span(second),
                                                (0, len(text) - 1))
    assert _qualify(text, (selection, lanes, first_candidate))
    assert _qualify(text, (selection, lanes, second_candidate))
    if detached_second_subject:
        missing_sibling = replace(spacy_first, continuation_extra_paths=())
        missing_selection = replace(selection, spacy=replace(selection.spacy, patterns=(missing_sibling,)))
        assert not _qualify(text, (missing_selection, lanes, first_candidate))
    duplicated_sibling = replace(spacy_first, continuation_extra_paths=((down("conj"),), (down("conj"),)))
    ambiguous_selection = replace(selection, spacy=replace(selection.spacy, patterns=(duplicated_sibling,)))
    assert not _qualify(text, (ambiguous_selection, lanes, first_candidate))
    reversed_first = RelationalNounCandidate(first_role, span(first_role), span(first), span(resource),
                                             first_candidate.assertion_span)
    assert not _qualify(text, (selection, lanes, reversed_first))
    negative_text = text.replace(f"{first} is the", f"{first} is not the")
    def insert_negation(words, head):
        adjusted = [(surface, upos, index + 1 if index >= 5 else index, relation, features)
                    for surface, upos, index, relation, features in words]
        adjusted.insert(5, word("not", "PART", head, "advmod"))
        return tuple(adjusted)
    negative_a, _ = _analysis(negative_text, insert_negation(stanza, 7))
    negative_b, _ = _analysis(negative_text, insert_negation(spacy, 4))
    body = {name: getattr(negative_b, name) for name in type(negative_b).model_fields if name != "analysis_digest"}
    negative_b = LinguisticAnalysis.create(**{**body, "analyzer_manifest_digest": "b" * 64,
                                               "analyzer_fingerprint": "c" * 64})
    negative_selection = replace(selection, source_id=negative_a.source_id, source_digest=negative_a.source_digest,
        preparation_fingerprint=negative_a.preparation_fingerprint, segment_id=negative_a.segment_id,
        language_route_digest=negative_a.segment_language_route_digest)
    negative_lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=analysis)
                           for lane, analysis in zip(("stanza", "spacy"), (negative_a, negative_b), strict=True))
    negative_role_start = negative_text.index(first_role)
    negative_candidate = RelationalNounCandidate(first_role,
        (negative_role_start, negative_role_start + len(first_role)), span(resource), span(first),
        (0, negative_role_start + len(first_role)))
    assert not _qualify(negative_text, (negative_selection, negative_lanes, negative_candidate))
    later_negative_text = text.replace(f"{second} is the", f"{second} is not the")
    def insert_later_negation(words, head):
        adjusted = [(surface, upos, index + 1 if index >= 10 else index, relation, features)
                    for surface, upos, index, relation, features in words]
        adjusted.insert(10, word("not", "PART", head, "advmod"))
        return tuple(adjusted)
    later_a, _ = _analysis(later_negative_text, insert_later_negation(stanza, 12))
    later_b, _ = _analysis(later_negative_text, insert_later_negation(spacy, 9))
    body = {name: getattr(later_b, name) for name in type(later_b).model_fields if name != "analysis_digest"}
    later_b = LinguisticAnalysis.create(**{**body, "analyzer_manifest_digest": "b" * 64,
                                            "analyzer_fingerprint": "c" * 64})
    later_selection = replace(selection, source_id=later_a.source_id, source_digest=later_a.source_digest,
        preparation_fingerprint=later_a.preparation_fingerprint, segment_id=later_a.segment_id,
        language_route_digest=later_a.segment_language_route_digest)
    later_lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=analysis)
                        for lane, analysis in zip(("stanza", "spacy"), (later_a, later_b), strict=True))
    assert _qualify(later_negative_text, (later_selection, later_lanes, first_candidate))
    second_start = later_negative_text.index(second_role)
    later_candidate = RelationalNounCandidate(second_role, (second_start, second_start + len(second_role)),
        span(resource), span(second), (0, len(later_negative_text) - 1))
    assert not _qualify(later_negative_text, (later_selection, later_lanes, later_candidate))


@pytest.mark.parametrize(("text", "negative"), [("Lina reports to Orion.", False),
                                                ("Lina does not report to Orion.", True)])
def test_selected_preposition_paths_keep_marker_and_independently_check_direction(text, negative):
    def word(surface, upos, head, relation):
        return surface, upos, head, relation, ()
    if negative:
        stanza_words = (word("Lina", "PROPN", 3, "nsubj"), word("does", "AUX", 3, "aux"),
                        word("not", "PART", 3, "advmod"), word("report", "VERB", -1, "root"),
                        word("to", "ADP", 5, "case"), word("Orion", "PROPN", 3, "obl"),
                        word(".", "PUNCT", 3, "punct"))
        spacy_words = (*stanza_words[:4], word("to", "ADP", 3, "prep"),
                       word("Orion", "PROPN", 4, "pobj"), stanza_words[-1])
        anchor = "report to"
    else:
        stanza_words = (word("Lina", "PROPN", 1, "nsubj"), word("reports", "VERB", -1, "root"),
                        word("to", "ADP", 3, "case"), word("Orion", "PROPN", 1, "obl"),
                        word(".", "PUNCT", 1, "punct"))
        spacy_words = (*stanza_words[:2], word("to", "ADP", 1, "prep"),
                       word("Orion", "PROPN", 2, "pobj"), stanza_words[-1])
        anchor = "reports to"
    first, _ = _analysis(text, stanza_words)
    second, _ = _analysis(text, spacy_words)
    fields = {name: getattr(second, name) for name in type(second).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**fields, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    def up(relation):
        return DependencyStep("up", frozenset({relation}))
    def down(relation):
        return DependencyStep("down", frozenset({relation}))
    stanza_pattern = RelationalNounPattern(frozenset({"ADP"}),
        (up("case"), up("obl"), down("nsubj")), (up("case"),),
        (up("case"), up("obl")), frozenset({"VERB"}), label_mode="verb_marker")
    spacy_pattern = RelationalNounPattern(frozenset({"ADP"}),
        (up("prep"), down("nsubj")), (down("pobj"),), (up("prep"),),
        frozenset({"VERB"}), label_mode="verb_marker")
    scope = RelationalScopePolicy(frozenset({"nsubj", "root", "case", "obl", "prep", "pobj", "punct", "aux", "advmod"}),
        frozenset({"not", "no"}), frozenset({("Polarity", "Neg")}), frozenset({"."}))
    selection = RelationalNounSelection("f" * 64, first.source_id, first.source_digest, first.preparation_fingerprint,
        first.segment_id, first.segment_language_route_digest,
        RelationalNounLanePolicy(first.analyzer_manifest_digest, first.analyzer_fingerprint, (stanza_pattern,), scope),
        RelationalNounLanePolicy(second.analyzer_manifest_digest, second.analyzer_fingerprint, (spacy_pattern,), scope))
    lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=analysis)
                  for lane, analysis in zip(("stanza", "spacy"), (first, second), strict=True))
    def span(value):
        start = text.index(value)
        return start, start + len(value)
    candidate = RelationalNounCandidate(anchor, span(anchor), span("Lina"), span("Orion"), (0, len(text) - 1))
    assert _qualify(text, (selection, lanes, candidate)) is not negative
    reversed_candidate = RelationalNounCandidate(anchor, span(anchor), span("Orion"), span("Lina"), (0, len(text) - 1))
    assert not _qualify(text, (selection, lanes, reversed_candidate))
    substituted = RelationalNounCandidate(anchor.replace("to", "about"), span(anchor), span("Lina"),
                                           span("Orion"), (0, len(text) - 1))
    assert not _qualify(text, (selection, lanes, substituted))


@pytest.mark.parametrize(("text", "negative"), [("Orion was repaired by Lina.", False),
                                                ("Orion was not repaired by Lina.", True)])
def test_selected_passive_paths_require_an_explicit_agent_and_preserve_direction(text, negative):
    def word(surface, upos, head, relation):
        return surface, upos, head, relation, ()
    root = 3 if negative else 2
    marker, agent = root + 1, root + 2
    prefix = [word("Orion", "PROPN", root, "nsubj:pass"), word("was", "AUX", root, "aux:pass")]
    if negative:
        prefix.append(word("not", "PART", root, "advmod"))
    stanza_words = (*prefix, word("repaired", "VERB", -1, "root"), word("by", "ADP", agent, "case"),
                    word("Lina", "PROPN", root, "obl:agent"), word(".", "PUNCT", root, "punct"))
    spacy_words = (word("Orion", "PROPN", root, "nsubjpass"), word("was", "AUX", root, "auxpass"),
                   *((word("not", "PART", root, "advmod"),) if negative else ()),
                   word("repaired", "VERB", -1, "root"), word("by", "ADP", root, "agent"),
                   word("Lina", "PROPN", marker, "pobj"), word(".", "PUNCT", root, "punct"))
    first, _ = _analysis(text, stanza_words)
    second, _ = _analysis(text, spacy_words)
    fields = {name: getattr(second, name) for name in type(second).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**fields, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    def up(relation):
        return DependencyStep("up", frozenset({relation}))
    def down(relation):
        return DependencyStep("down", frozenset({relation}))
    stanza_pattern = RelationalNounPattern(frozenset({"ADP"}), (up("case"),),
        (up("case"), up("obl:agent"), down("nsubj:pass")), (up("case"), up("obl:agent")),
        frozenset({"VERB"}), label_mode="assertion")
    spacy_pattern = RelationalNounPattern(frozenset({"ADP"}), (down("pobj"),),
        (up("agent"), down("nsubjpass")), (up("agent"),), frozenset({"VERB"}), label_mode="assertion")
    scope = RelationalScopePolicy(frozenset({"nsubj:pass", "nsubjpass", "aux:pass", "auxpass", "root", "case",
        "obl:agent", "agent", "pobj", "punct", "advmod"}), frozenset({"not", "no"}),
        frozenset({("Polarity", "Neg")}), frozenset({"."}))
    selection = RelationalNounSelection("f" * 64, first.source_id, first.source_digest, first.preparation_fingerprint,
        first.segment_id, first.segment_language_route_digest,
        RelationalNounLanePolicy(first.analyzer_manifest_digest, first.analyzer_fingerprint, (stanza_pattern,), scope),
        RelationalNounLanePolicy(second.analyzer_manifest_digest, second.analyzer_fingerprint, (spacy_pattern,), scope))
    lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=analysis)
                  for lane, analysis in zip(("stanza", "spacy"), (first, second), strict=True))
    def span(value):
        start = text.index(value)
        return start, start + len(value)
    candidate = RelationalNounCandidate("repaired", span("repaired"), span("Lina"), span("Orion"), (0, len(text) - 1))
    assert _qualify(text, (selection, lanes, candidate)) is not negative
    reversed_candidate = RelationalNounCandidate("repaired", span("repaired"), span("Orion"), span("Lina"), (0, len(text) - 1))
    assert not _qualify(text, (selection, lanes, reversed_candidate))


@pytest.mark.parametrize(("text", "verb", "marker", "head", "blocked"), [
    ("Lina tiene a su cargo Orion.", "tiene", "a", "cargo", False),
    ("Lina lleva bajo su mando Orion.", "lleva", "bajo", "mando", False),
    ("Lina no tiene a su cargo Orion.", "tiene", "a", "cargo", True),
    ("Si Lina tiene a su cargo Orion.", "tiene", "a", "cargo", True),
])
def test_selected_verb_argument_phrase_preserves_source_meaning_and_scope(text, verb, marker, head, blocked):
    # Give both independent lanes the same structural topology; each still
    # has a distinct selected analyzer identity and exact source coordinates.
    conditional = text.startswith("Si ")
    negative = " no " in text
    items = []
    if conditional:
        items.append(("Si", "SCONJ", "mark"))
    items.append(("Lina", "PROPN", "nsubj"))
    if negative:
        items.append(("no", "PART", "advmod"))
    items.extend(((verb, "VERB", "root"), (marker, "ADP", "case"), ("su", "DET", "det"),
                  (head, "NOUN", "obl"), ("Orion", "PROPN", "obj"), (".", "PUNCT", "punct")))
    root = next(i for i, item in enumerate(items) if item[0] == verb)
    object_head = next(i for i, item in enumerate(items) if item[0] == head)
    words = tuple((surface, upos, -1 if dep == "root" else object_head if dep in {"case", "det"} else root, dep, ())
                  for surface, upos, dep in items)
    first, _ = _analysis(text, words)
    fields = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**fields, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    def up(relation):
        return DependencyStep("up", frozenset({relation}))
    def down(relation):
        return DependencyStep("down", frozenset({relation}))
    pattern = RelationalNounPattern(frozenset({"ADP"}), (up("case"), up("obl"), down("nsubj")),
        (up("case"), up("obl"), down("obj")), (up("case"), up("obl")), frozenset({"VERB"}),
        label_mode="verb_argument", label_end_path=(up("case"),))
    scope = RelationalScopePolicy(frozenset({"nsubj", "root", "case", "det", "obl", "obj", "punct", "advmod", "mark"}),
        frozenset({"no", "si"}), frozenset({("Polarity", "Neg"), ("Mood", "Cnd")}), frozenset({"."}))
    selection = RelationalNounSelection("f" * 64, first.source_id, first.source_digest, first.preparation_fingerprint,
        first.segment_id, first.segment_language_route_digest,
        RelationalNounLanePolicy(first.analyzer_manifest_digest, first.analyzer_fingerprint, (pattern,), scope),
        RelationalNounLanePolicy(second.analyzer_manifest_digest, second.analyzer_fingerprint, (pattern,), scope))
    lanes = tuple(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=analysis)
                  for lane, analysis in zip(("stanza", "spacy"), (first, second), strict=True))
    def span(value):
        start = text.index(value)
        return start, start + len(value)
    predicate = text[text.index(verb):text.index(head) + len(head)]
    candidate = RelationalNounCandidate(predicate, span(predicate), span("Lina"), span("Orion"), (0, len(text) - 1))
    assert _qualify(text, (selection, lanes, candidate)) is not blocked
    reverse = RelationalNounCandidate(predicate, span(predicate), span("Orion"), span("Lina"), (0, len(text) - 1))
    assert not _qualify(text, (selection, lanes, reverse))


def test_reported_or_quoted_statement_is_not_qualified():
    text = 'The report says the curator of Meridian is Lina.'
    words = (("The", "DET", 1, "det", ()), ("report", "NOUN", 2, "nsubj", ()),
             ("says", "VERB", -1, "root", ()), ("the", "DET", 4, "det", ()),
             ("curator", "NOUN", 8, "nsubj", ()), ("of", "ADP", 6, "case", ()),
             ("Meridian", "PROPN", 4, "nmod", ()), ("is", "AUX", 8, "cop", ()),
             ("Lina", "PROPN", 2, "ccomp", ()), (".", "PUNCT", 2, "punct", ()))
    assert not _qualify(text, _case(text, words, "curator", "Meridian", "Lina"))


def test_record_binds_qualified_source_fact_to_exact_raw_bundle():
    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.relational_noun_records import (
        RelationalNounRecordV1,
        qualifies_relational_noun_fact,
    )
    from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup

    text = "The curator of Meridian is Lina"
    words = (("The", "DET", 1, "det", ()), ("curator", "NOUN", 5, "nsubj", ()),
             ("of", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()),
             ("is", "AUX", 5, "cop", ()), ("Lina", "PROPN", -1, "root", ()))
    selection, lanes, candidate = _case(text, words, "curator", "Meridian", "Lina")
    fact, proposal, _, source = _setup(predicate="curator", text=text, words=words, anchor="curator",
                                        subject="Meridian", obj="Lina")
    bundle = RawAnalysisBundleV1.create(selection_digest=selection.selection_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, stanza=lanes[0], spacy=lanes[1])
    record = RelationalNounRecordV1.create(selection_digest=selection.selection_digest,
        raw_bundle_digest=bundle.bundle_digest, proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
        predicate=candidate.predicate, predicate_span=candidate.predicate_span, subject_span=candidate.subject_span,
        object_span=candidate.object_span, assertion_span=candidate.assertion_span)
    assert qualifies_relational_noun_fact(record=record, fact=fact, proposal=proposal,
                                           bundle=bundle, source=source, selection=selection)
    wrong = RelationalNounRecordV1.create(selection_digest=selection.selection_digest,
        raw_bundle_digest="a" * 64, proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
        predicate=candidate.predicate, predicate_span=candidate.predicate_span, subject_span=candidate.subject_span,
        object_span=candidate.object_span, assertion_span=candidate.assertion_span)
    assert not qualifies_relational_noun_fact(record=wrong, fact=fact, proposal=proposal,
                                               bundle=bundle, source=source, selection=selection)
