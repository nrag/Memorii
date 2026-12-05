"""Candidate syntax is selected as language-pack data, never domain labels."""
from dataclasses import replace

import pytest
from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.relational_noun_candidates import (
    DependencyStep,
    RelationalNounPattern,
    relational_noun_candidates,
)


def _token(text, word, idx, head, relation, upos, lemma=None):
    start = text.index(word)
    return SyntaxToken(idx, head, relation, lemma or word.casefold(), upos, frozenset(), start, start + len(word))


def _pattern():
    return RelationalNounPattern(
        predicate_upos=frozenset({"NOUN"}),
        subject_path=(DependencyStep("down", frozenset({"nmod"})),),
        object_path=(DependencyStep("up", frozenset({"nsubj"})),),
        assertion_path=(DependencyStep("up", frozenset({"nsubj"})), DependencyStep("down", frozenset({"cop"}))),
        assertion_upos=frozenset({"AUX"}),
    )


@pytest.mark.parametrize(("text", "predicate", "project", "person", "copula"), [
    ("The curator of Meridian is Lina", "curator", "Meridian", "Lina", "is"),
    ("La tutora de Meridian es Lina", "tutora", "Meridian", "Lina", "es"),
    ("La gardienne de Meridian est Lina", "gardienne", "Meridian", "Lina", "est"),
])
def test_pack_paths_generate_arbitrary_multilingual_relational_nouns(text, predicate, project, person, copula):
    tokens = (_token(text, predicate, 1, 4, "nsubj", "NOUN"),
              _token(text, project, 2, 1, "nmod", "PROPN"),
              _token(text, copula, 3, 4, "cop", "AUX"),
              _token(text, person, 4, 0, "root", "PROPN"))
    names = tuple(NamedSpan(text.index(value), text.index(value) + len(value), "PERSON")
                  for value in (project, person))
    candidate, = relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, names), patterns=(_pattern(),))
    assert candidate.predicate == predicate
    assert text[slice(*candidate.subject_span)] == project
    assert text[slice(*candidate.object_span)] == person
    assert not relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, names), patterns=())


def test_ambiguous_argument_path_withholds_candidate():
    text = "The curator of Meridian and Orion is Lina"
    tokens = (_token(text, "curator", 1, 5, "nsubj", "NOUN"),
              _token(text, "Meridian", 2, 1, "nmod", "PROPN"),
              _token(text, "Orion", 3, 1, "nmod", "PROPN"),
              _token(text, "is", 4, 5, "cop", "AUX"),
              _token(text, "Lina", 5, 0, "root", "PROPN"))
    assert not relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, ()), patterns=(_pattern(),))


def test_source_literal_label_survives_independent_lemma_disagreement():
    text = "La curadora de Meridian es Lina"
    def candidate(lemma):
        tokens = (_token(text, "curadora", 1, 4, "nsubj", "NOUN", lemma=lemma),
                  _token(text, "Meridian", 2, 1, "nmod", "PROPN"),
                  _token(text, "es", 3, 4, "cop", "AUX"),
                  _token(text, "Lina", 4, 0, "root", "PROPN"))
        names = tuple(NamedSpan(text.index(value), text.index(value) + len(value), "PERSON")
                      for value in ("Meridian", "Lina"))
        return relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, names), patterns=(_pattern(),))
    stanza, spacy = candidate("curador"), candidate("curadora")
    assert stanza == spacy and stanza[0].predicate == "curadora"


def test_passive_pattern_does_not_guess_an_implicit_agent():
    text = "Orion was repaired."
    tokens = (_token(text, "Orion", 1, 3, "nsubj:pass", "PROPN"),
              _token(text, "was", 2, 3, "aux:pass", "AUX"),
              _token(text, "repaired", 3, 0, "root", "VERB"),
              _token(text, ".", 4, 3, "punct", "PUNCT"))
    pattern = RelationalNounPattern(predicate_upos=frozenset({"ADP"}),
        subject_path=(DependencyStep("up", frozenset({"case"})),),
        object_path=(DependencyStep("up", frozenset({"obl:agent"})),),
        assertion_path=(DependencyStep("up", frozenset({"obl:agent"})),),
        assertion_upos=frozenset({"VERB"}), label_mode="assertion")
    assert not relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, ()), patterns=(pattern,))


def test_stanza_proposer_includes_opt_in_noun_candidate_before_qualification():
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor

    text = "The curator of Meridian is Lina"
    tokens = (_token(text, "curator", 1, 4, "nsubj", "NOUN"),
              _token(text, "Meridian", 2, 1, "nmod", "PROPN"),
              _token(text, "is", 3, 4, "cop", "AUX"),
              _token(text, "Lina", 4, 0, "root", "PROPN"))
    names = tuple(NamedSpan(text.index(value), text.index(value) + len(value), "PERSON")
                  for value in ("Meridian", "Lina"))
    def analyze(text, language):
        return (SyntaxSentence(tokens, names),)
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}),
                                    object_dependencies=frozenset({"obj"}),
                                    argument_dependencies=frozenset({"det"}), terminal_punctuation=frozenset({"."}))
    plain = StanzaSourceProposalExtractor(analyze, structure_policies={"en": policy})
    assert plain.extract(text=text, language="en").proposal.abstained
    selected = StanzaSourceProposalExtractor(analyze, structure_policies={"en": policy},
                                             relational_noun_patterns={"en": (_pattern(),)})
    result = selected.extract(text=text, language="en")
    fact, = result.proposal.facts
    mentions = {m.local_id: m.mention_quote for m in result.proposal.mentions}
    assert fact.predicate_id == "curator"
    assert mentions[fact.subject_entity_ref] == "Meridian"
    assert mentions[fact.object.entity_ref] == "Lina"
    assert {mention.mention_quote: mention.proposed_type for mention in result.proposal.mentions} == {
        "Meridian": "PERSON", "Lina": "PERSON"}
    assert result.diagnostics[-1].reason == "scope_requires_independent_qualification"


def test_relational_noun_proposer_does_not_guess_absent_or_conflicting_ner_type():
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor

    text = "The curator of Meridian is Lina"
    tokens = (_token(text, "curator", 1, 4, "nsubj", "NOUN"),
              _token(text, "Meridian", 2, 1, "nmod", "PROPN"),
              _token(text, "is", 3, 4, "cop", "AUX"),
              _token(text, "Lina", 4, 0, "root", "PROPN"))
    name = NamedSpan(text.index("Lina"), text.index("Lina") + len("Lina"), "PERSON")
    conflicting = NamedSpan(name.start, name.end, "ORG")
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}),
        object_dependencies=frozenset({"obj"}), argument_dependencies=frozenset({"det"}),
        terminal_punctuation=frozenset({"."}))
    selected = StanzaSourceProposalExtractor(lambda *_: (SyntaxSentence(tokens, (name, conflicting)),),
        structure_policies={"en": policy}, relational_noun_patterns={"en": (_pattern(),)})
    result = selected.extract(text=text, language="en")
    assert {mention.mention_quote: mention.proposed_type for mention in result.proposal.mentions} == {
        "Meridian": None, "Lina": None}


def test_source_derived_nominal_candidates_exist_before_recovery_qualification():
    from memorii.core.memory_evolution.source_graph_parser import stanza_document_syntax
    from memorii.core.semantic_ingestion.nominal_role_resources import LexicalInventory, NominalCandidate
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor
    from tests.unit.core.semantic_ingestion.test_source_literal_v3_lanes import _stanza_document

    text = "Lina repaired Orion."
    syntax = tuple(stanza_document_syntax(_stanza_document()))
    inventory = LexicalInventory(("sense-v",), ("sense-n",), (), ("d" * 64,))
    def analyze(text, language):
        return syntax
    def nominal_provider(lemma):
        assert lemma == "repaired"
        return (NominalCandidate("mender", "subject", inventory),)
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}),
                                    object_dependencies=frozenset({"obj"}),
                                    argument_dependencies=frozenset({"det"}), terminal_punctuation=frozenset({"."}))
    extractor = StanzaSourceProposalExtractor(analyze, structure_policies={"en": policy},
        nominal_candidate_providers={"en": nominal_provider})
    proposal = extractor.extract(text=text, language="en").proposal
    source_fact, nominal_fact = proposal.facts
    assert source_fact.predicate_id == "repaired"
    assert nominal_fact.predicate_id == "mender"
    assert nominal_fact.subject_entity_ref == source_fact.object.entity_ref
    assert nominal_fact.object.entity_ref == source_fact.subject_entity_ref
    assert nominal_fact.assertion_quote == source_fact.assertion_quote


def test_nominal_limit_reports_unresolved_expansion_and_keeps_sibling_facts(caplog):
    from memorii.core.semantic_ingestion.nominal_role_resources import NominalCandidateLimitExceeded
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor

    text = "Lina repairs Orion. Amir checks Vega."
    first = (_token(text, "Lina", 1, 2, "nsubj", "PROPN"),
             _token(text, "repairs", 2, 0, "root", "VERB"),
             _token(text, "Orion", 3, 2, "obj", "PROPN"))
    second = (_token(text, "Amir", 1, 2, "nsubj", "PROPN"),
              _token(text, "checks", 2, 0, "root", "VERB"),
              _token(text, "Vega", 3, 2, "obj", "PROPN"))
    calls = []
    def provider(lemma):
        calls.append(lemma)
        if lemma == "repairs":
            raise NominalCandidateLimitExceeded("too many lexical candidates")
        return ()
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}),
        object_dependencies=frozenset({"obj"}), argument_dependencies=frozenset({"det"}),
        terminal_punctuation=frozenset({"."}))
    extractor = StanzaSourceProposalExtractor(lambda *_: (SyntaxSentence(first, ()), SyntaxSentence(second, ())),
        structure_policies={"en": policy}, nominal_candidate_providers={"en": provider})
    result = extractor.extract(text=text, language="en")
    assert {fact.predicate_id for fact in result.proposal.facts} == {"repairs", "checks"}
    assert calls == ["repairs", "checks"]
    issue, = (item for item in result.diagnostics if item.reason == "nominal_candidate_limit_exceeded")
    assert text[issue.anchor_start:issue.anchor_end] == "repairs"
    assert "nominal_candidate_limit_exceeded" in caplog.text


@pytest.mark.parametrize("name_kind", ["multihead", "partial"])
def test_direct_and_derived_relations_share_source_name_boundaries_and_roles(name_kind):
    from memorii.core.semantic_ingestion.nominal_role_resources import LexicalInventory, NominalCandidate
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor

    text = "Daniel owns the Juniper Landing project."
    tokens = (_token(text, "Daniel", 1, 2, "nsubj", "PROPN"), _token(text, "owns", 2, 0, "root", "VERB"),
              _token(text, "the", 3, 6, "det", "DET"), _token(text, "Juniper", 4, 6, "compound", "PROPN"),
              _token(text, "Landing", 5, 6, "compound", "PROPN"), _token(text, "project", 6, 2, "obj", "NOUN"),
              _token(text, ".", 7, 2, "punct", "PUNCT"))
    name = (NamedSpan(text.index("the"), text.index("Landing") + len("Landing"), "ORG")
            if name_kind == "multihead" else
            NamedSpan(text.index("Juniper"), text.index("Juniper") + len("Juniper"), "ORG"))
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}),
        object_dependencies=frozenset({"obj"}), argument_dependencies=frozenset({"compound", "det"}),
        terminal_punctuation=frozenset({"."}))
    pattern = replace(_pattern(), name_component_upos=frozenset({"PROPN"}), type_head_upos=frozenset({"NOUN"}))
    inventory = LexicalInventory(("sense-v",), ("sense-n",), (), ("d" * 64,))
    extractor = StanzaSourceProposalExtractor(lambda *_: (SyntaxSentence(tokens, (name,)),),
        structure_policies={"en": policy}, relational_noun_patterns={"en": (pattern,)},
        nominal_candidate_providers={"en": lambda _: (NominalCandidate("owner", "subject", inventory),)})
    result = extractor.extract(text=text, language="en").proposal
    mentions = {item.local_id: item for item in result.mentions}
    direct, derived = result.facts
    assert (mentions[direct.subject_entity_ref].mention_quote, mentions[direct.object.entity_ref].mention_quote) == (
        "Daniel", "Juniper Landing")
    assert (mentions[derived.subject_entity_ref].mention_quote, mentions[derived.object.entity_ref].mention_quote) == (
        "Juniper Landing", "Daniel")
    assert mentions[derived.subject_entity_ref].proposed_type == "project"
    assert direct.assertion_quote == derived.assertion_quote == text[:-1]


def test_named_entity_descendant_is_selected_over_generic_head():
    text = "The curator of Saffron Quay project is Tessa Park."
    tokens = (_token(text, "The", 1, 2, "det", "DET"),
              _token(text, "curator", 2, 9, "nsubj", "NOUN"),
              _token(text, "of", 3, 6, "case", "ADP"),
              _token(text, "Saffron", 4, 5, "compound", "PROPN"),
              _token(text, "Quay", 5, 6, "compound", "PROPN"),
              _token(text, "project", 6, 2, "nmod", "NOUN"),
              _token(text, "is", 7, 9, "cop", "AUX"),
              _token(text, "Tessa", 8, 9, "flat", "PROPN"),
              _token(text, "Park", 9, 0, "root", "PROPN"),
              _token(text, ".", 10, 9, "punct", "PUNCT"))
    names = (NamedSpan(text.index("Saffron"), text.index("Quay") + len("Quay"), "ORG"),
             NamedSpan(text.index("Tessa"), text.index("Park") + len("Park"), "PERSON"))
    candidate, = relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, names), patterns=(_pattern(),))
    assert text[slice(*candidate.subject_span)] == "Saffron Quay"
    assert text[slice(*candidate.object_span)] == "Tessa Park"


def test_multiroot_ner_span_uses_selected_source_name_components():
    text = "The curator of the Saffron Quay project is Tessa Park."
    tokens = (_token(text, "The", 1, 2, "det", "DET"),
              _token(text, "curator", 2, 9, "nsubj", "NOUN"),
              _token(text, "of", 3, 7, "case", "ADP"),
              _token(text, "the", 4, 7, "det", "DET"),
              _token(text, "Saffron", 5, 7, "compound", "PROPN"),
              _token(text, "Quay", 6, 7, "compound", "PROPN"),
              _token(text, "project", 7, 2, "nmod", "NOUN"),
              _token(text, "is", 8, 9, "cop", "AUX"),
              _token(text, "Tessa", 9, 0, "root", "PROPN"),
              _token(text, "Park", 10, 9, "flat", "PROPN"),
              _token(text, ".", 11, 9, "punct", "PUNCT"))
    names = (NamedSpan(text.index("the Saffron"), text.index("Quay") + len("Quay"), "ORG"),
             NamedSpan(text.index("Tessa"), text.index("Park") + len("Park"), "PERSON"))
    pattern = replace(_pattern(), name_component_upos=frozenset({"PROPN"}))
    candidate, = relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, names), patterns=(pattern,))
    assert text[slice(*candidate.subject_span)] == "Saffron Quay"
    assert text[slice(*candidate.object_span)] == "Tessa Park"
    assert text[slice(*candidate.assertion_span)] == text[:-1]
    # When one analyzer's NER misses the source name, a selected generic POS
    # path can recover a contiguous proper-name subtree without a word list.
    missing_project_name = SyntaxSentence(tokens, names[1:])
    fallback = replace(_pattern(), name_component_upos=frozenset({"PROPN"}))
    candidate, = relational_noun_candidates(text=text, sentence=missing_project_name, patterns=(fallback,))
    assert text[slice(*candidate.subject_span)] == "Saffron Quay"
    assert text[slice(*candidate.object_span)] == "Tessa Park"


@pytest.mark.parametrize(("container", "expected"), [("project", "project"), ("archivo", "archivo")])
def test_selected_enclosing_source_noun_is_only_an_unverified_type_hint(container, expected):
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor

    text = f"The curator of Meridian {container} is Lina."
    tokens = (_token(text, "The", 1, 2, "det", "DET"), _token(text, "curator", 2, 6, "nsubj", "NOUN"),
              _token(text, "of", 3, 5, "case", "ADP"), _token(text, "Meridian", 4, 5, "compound", "PROPN"),
              _token(text, container, 5, 2, "nmod", "NOUN"), _token(text, "is", 6, 7, "cop", "AUX"),
              _token(text, "Lina", 7, 0, "root", "PROPN"), _token(text, ".", 8, 7, "punct", "PUNCT"))
    # The predicate's grammatical parent is the copula's root in this layout.
    tokens = tuple(replace(token, head=7) if token.id == 2 else token for token in tokens)
    start = text.index("Lina")
    names = (NamedSpan(start, start + len("Lina"), "PERSON"),)
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}),
        object_dependencies=frozenset({"obj"}), argument_dependencies=frozenset({"det"}),
        terminal_punctuation=frozenset({"."}))
    pattern = replace(_pattern(), name_component_upos=frozenset({"PROPN"}), type_head_upos=frozenset({"NOUN"}))
    extractor = StanzaSourceProposalExtractor(lambda *_: (SyntaxSentence(tokens, names),),
        structure_policies={"en": policy}, relational_noun_patterns={"en": (pattern,)})
    result = extractor.extract(text=text, language="en")
    assert {item.mention_quote: item.proposed_type for item in result.proposal.mentions} == {
        "Meridian": expected, "Lina": "PERSON"}
    no_type = replace(pattern, type_head_upos=frozenset())
    candidate, = relational_noun_candidates(text=text, sentence=SyntaxSentence(tokens, names), patterns=(no_type,))
    assert candidate.subject_type_hint is None
    # A NER type remains authoritative as a proposal over a noun-derived hint.
    ner = (*names, NamedSpan(text.index("Meridian"), text.index("Meridian") + len("Meridian"), "ORG"))
    with_ner = StanzaSourceProposalExtractor(lambda *_: (SyntaxSentence(tokens, ner),),
        structure_policies={"en": policy}, relational_noun_patterns={"en": (pattern,)})
    result = with_ner.extract(text=text, language="en")
    assert {item.mention_quote: item.proposed_type for item in result.proposal.mentions}["Meridian"] == "ORG"
