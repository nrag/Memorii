"""Check citation normalization against source-bound proposals."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import (
    _candidate,
    normalize_citation_scope,
    normalize_leading_articles,
    normalize_target_citations,
    normalize_terminal_punctuation,
)

from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)


def _example(*, protected_article=False):
    text = "The editor Alex reviews Harbor."
    note = {"id": "sample", "language": "en", "text": text}
    def token(word, identifier, head, role, upos, features=frozenset()):
        start = text.index(word)
        return SyntaxToken(identifier, head, role, word, upos, features, start, start + len(word))
    tokens = (
        token("The", 1, 2, "det", "DET", frozenset({"Definite=Def", "PronType=Art"})),
        token("editor", 2, 4, "nsubj", "NOUN"),
        token("Alex", 3, 2, "appos", "PROPN"),
        token("reviews", 4, 0, "root", "VERB"),
        token("Harbor", 5, 4, "obj", "PROPN"),
        token(".", 6, 4, "punct", "PUNCT"),
    )
    first = "The editor Alex" if protected_article else "Alex"
    proposal = ProviderSemanticProposal(
        mentions=(ProviderMention(local_id="a", mention_quote=first, mention_context_quote=first, proposed_type="person"),
                  ProviderMention(local_id="b", mention_quote="Harbor", mention_context_quote="Harbor",
                                  proposed_type="project")),
        facts=(ProviderFact(local_id="r", predicate_id="reviews", subject_entity_ref="a",
                            object=ProviderEntityObject(entity_ref="b"), assertion_quote=text[:-1],
                            predicate_anchor_quote="reviews", polarity="positive", commitment="asserted"),),
        action_states=(), corrections=(), retractions=(), abstained=False,
    )
    return note, proposal, SyntaxSentence(tokens, ())


def test_only_definite_article_outside_evidence_is_trimmed():
    note, proposal, sentence = _example()
    candidate = _candidate(note, proposal, "a" * 64)
    changed, rebound, repairs = normalize_leading_articles(note, proposal, candidate, (sentence,), "a" * 64)
    assert changed.facts[0].assertion_quote == "editor Alex reviews Harbor"
    assert not rebound.rejected_members
    assert repairs[0]["original_quote"] == "The editor Alex reviews Harbor"
    assert repairs[0]["repaired_quote"] == "editor Alex reviews Harbor"


def test_protected_names_ambiguity_and_unsupported_article_are_preserved():
    note, proposal, sentence = _example(protected_article=True)
    candidate = _candidate(note, proposal, "a" * 64)
    assert normalize_leading_articles(note, proposal, candidate, (sentence,), "a" * 64)[2] == []
    note, proposal, sentence = _example()
    candidate = _candidate(note, proposal, "a" * 64)
    assert normalize_leading_articles(note, proposal, candidate, (sentence, sentence), "a" * 64)[2] == []
    missing_feature = replace(sentence.tokens[0], features=frozenset({"PronType=Art"}))
    sentence = replace(sentence, tokens=(missing_feature, *sentence.tokens[1:]))
    assert normalize_leading_articles(note, proposal, candidate, (sentence,), "a" * 64)[2] == []


def test_named_span_and_proper_noun_head_preserve_article_outside_luna_mention():
    note, proposal, sentence = _example()
    candidate = _candidate(note, proposal, "a" * 64)
    named = replace(sentence, names=(NamedSpan(0, len("The editor Alex"), "PERSON"),))
    assert normalize_leading_articles(note, proposal, candidate, (named,), "a" * 64)[2] == []
    proper = replace(sentence.tokens[1], upos="PROPN")
    sentence = replace(sentence, tokens=(sentence.tokens[0], proper, *sentence.tokens[2:]))
    assert normalize_leading_articles(note, proposal, candidate, (sentence,), "a" * 64)[2] == []


def _sentence(text, parts):
    end = 0
    tokens = []
    for identifier, (word, head, role, upos) in enumerate(parts, 1):
        start = text.index(word, end)
        end = start + len(word)
        tokens.append(SyntaxToken(identifier, head, role, word, upos, frozenset(), start, end))
    return SyntaxSentence(tuple(tokens), ())


def _proposal(mentions, facts):
    return ProviderSemanticProposal(
        mentions=tuple(ProviderMention(local_id=local_id, mention_quote=quote, mention_context_quote=quote)
                       for local_id, quote in mentions.items()),
        facts=tuple(facts), action_states=(), corrections=(), retractions=(), abstained=False,
    )


def _fact(predicate, subject, object_, assertion, anchor, **fields):
    return ProviderFact(
        local_id=predicate, predicate_id=predicate, subject_entity_ref=subject,
        object=ProviderEntityObject(entity_ref=object_), assertion_quote=assertion,
        predicate_anchor_quote=anchor, **{"polarity": "positive", "commitment": "asserted", **fields},
    )


@pytest.mark.parametrize("language, connecting_words, parts, description", [
    (
        "en", "serves on",
        [("Mina", 2, "nsubj", "PROPN"), ("serves", 0, "root", "VERB"), ("on", 4, "case", "ADP"),
         ("Harbor", 2, "obl", "PROPN"), (",", 8, "punct", "PUNCT"), ("the", 8, "det", "DET"),
         ("review", 8, "compound", "NOUN"), ("committee", 4, "appos", "NOUN")],
        "the review committee",
    ),
    (
        "es", "integra",
        [("Mina", 2, "nsubj", "PROPN"), ("integra", 0, "root", "VERB"), ("Harbor", 2, "obj", "PROPN"),
         (",", 6, "punct", "PUNCT"), ("el", 6, "det", "DET"), ("comité", 3, "appos", "NOUN"),
         ("de", 8, "case", "ADP"), ("revisión", 6, "nmod", "NOUN")],
        "el comité de revisión",
    ),
])
def test_scope_trims_simple_trailing_apposition_but_keeps_qualifiers(language, connecting_words, parts, description):
    retained = f"Mina {connecting_words} Harbor"
    original = f"{retained}, {description}"
    note = {"id": "committee", "language": language, "text": f"{original}."}
    sentence = _sentence(note["text"], parts)
    fact = _fact("member_of", "person", "group", original, connecting_words.partition(" ")[0])
    proposal = _proposal({"person": "Mina", "group": "Harbor"}, (fact,))
    selection = "a" * 64
    candidate = _candidate(note, proposal, selection)
    amended, rebound, repairs = normalize_citation_scope(note, proposal, candidate, (sentence,), selection)
    expected = fact.model_copy(update={"assertion_quote": retained})
    assert amended == proposal.model_copy(update={"facts": (expected,)})
    assert rebound.proposal == amended
    assert repairs == [{
        "member_id": fact.local_id, "rule": "trailing_nominal_apposition",
        "original_quote": original, "repaired_quote": retained, "start": 0, "end": len(retained),
    }]

    with_qualifier = _proposal({"person": "Mina", "group": "Harbor"}, (
        fact.model_copy(update={"temporal_qualifier_quotes": (description,)}),
    ))
    candidate = _candidate(note, with_qualifier, selection)
    assert normalize_citation_scope(note, with_qualifier, candidate, (sentence,), selection)[2] == []

    with_other_mention = _proposal({"person": "Mina", "group": "Harbor", "dependent": description}, (fact,))
    candidate = _candidate(note, with_other_mention, selection)
    assert normalize_citation_scope(note, with_other_mention, candidate, (sentence,), selection)[2] == []

    tokens = (*sentence.tokens[:-1], replace(sentence.tokens[-1], features=frozenset({"Polarity=Neg"})))
    modified = replace(sentence, tokens=tokens)
    candidate = _candidate(note, proposal, selection)
    assert normalize_citation_scope(note, proposal, candidate, (modified,), selection)[2] == []


@pytest.mark.parametrize("include_actor, polarity", [(True, "positive"), (False, "positive"), (True, "negative")])
def test_scope_trims_standalone_actor_from_its_own_supported_event(include_actor, polarity):
    retained = "replaced valve Q18"
    note = {"id": "repair", "language": "en", "text": f"Rita Sol {retained}."}
    assertion = note["text"][:-1]
    sentence = _sentence(note["text"], [
        ("Rita", 3, "nsubj", "PROPN"), ("Sol", 1, "flat:name", "PROPN"), ("replaced", 0, "root", "VERB"),
        ("valve", 3, "obj", "NOUN"), ("Q18", 4, "flat", "PROPN"),
    ])
    target = _fact("target", "event", "valve", assertion, "replaced", polarity=polarity)
    actor = _fact("performed_by", "event", "actor", assertion, "replaced")
    proposal = _proposal({"actor": "Rita Sol", "event": retained, "valve": "Q18"},
                         (target, actor) if include_actor else (target,))
    selection = "a" * 64
    candidate = _candidate(note, proposal, selection)
    amended, rebound, repairs = normalize_citation_scope(note, proposal, candidate, (sentence,), selection)
    if include_actor and polarity == "positive":
        assert amended.facts == (target.model_copy(update={"assertion_quote": retained}), actor)
        assert not rebound.rejected_members
        assert repairs[0]["rule"] == "event_target_without_actor"
        assert note["text"][repairs[0]["start"]:repairs[0]["end"]] == retained
    else:
        assert not repairs
        assert amended == proposal
        assert rebound == candidate


@pytest.mark.parametrize("language, text, assertion, retained, speaker, signer, anchor, parts", [
    (
        "en", 'Jia Moreno said, “Permit PT-631 was not signed by Omar Liu.”',
        'Jia Moreno said, “Permit PT-631 was not signed by Omar Liu.”',
        'Jia Moreno said, “Permit PT-631 was not signed by Omar Liu', "Jia Moreno", "Omar Liu", "signed by",
        [("Jia", 3, "nsubj", "PROPN"), ("Moreno", 1, "flat", "PROPN"), ("said", 0, "root", "VERB"),
         (",", 3, "punct", "PUNCT"), ("“", 9, "punct", "PUNCT"), ("Permit", 9, "nsubj", "NOUN"),
         ("PT-631", 6, "appos", "PROPN"), ("was not", 9, "aux", "AUX"), ("signed", 3, "ccomp", "VERB"),
         ("by", 11, "case", "ADP"), ("Omar", 9, "obl", "PROPN"), ("Liu", 11, "flat", "PROPN"),
         (".", 9, "punct", "PUNCT"), ("”", 9, "punct", "PUNCT")],
    ),
    (
        "es", "Carla Soler dijo: «Joel Patiño no firmó el permiso PT-631».",
        "Carla Soler dijo: «Joel Patiño no firmó el permiso PT-631»",
        "Carla Soler dijo: «Joel Patiño no firmó el permiso PT-631", "Carla Soler", "Joel Patiño", "firmó",
        [("Carla", 3, "nsubj", "PROPN"), ("Soler", 1, "flat", "PROPN"), ("dijo", 0, "root", "VERB"),
         (":", 3, "punct", "PUNCT"), ("«", 9, "punct", "PUNCT"), ("Joel", 9, "nsubj", "PROPN"),
         ("Patiño", 6, "flat", "PROPN"), ("no", 9, "advmod", "ADV"), ("firmó", 3, "ccomp", "VERB"),
         ("el", 11, "det", "DET"), ("permiso", 9, "obj", "NOUN"), ("PT-631", 11, "appos", "PROPN"),
         ("»", 9, "punct", "PUNCT"), (".", 3, "punct", "PUNCT")],
    ),
])
def test_punctuation_keeps_attributed_denial_evidence(language, text, assertion, retained, speaker, signer, anchor, parts):
    note = {"id": "permit-denial", "language": language, "text": text}
    signer_start = text.index(signer)
    sentence = replace(_sentence(text, parts), names=(NamedSpan(signer_start, signer_start + len(signer), "PERSON"),))
    fact = _fact("signed_by", "permit", "signer", assertion, anchor, polarity="negative", commitment="quoted",
                 attributed_to_entity_ref="speaker")
    proposal = _proposal({"speaker": speaker, "signer": signer, "permit": "PT-631"}, (fact,))
    selection = "a" * 64
    original = _candidate(note, proposal, selection)
    amended, rebound, repairs = normalize_terminal_punctuation(note, proposal, original, (sentence,), selection)
    assert amended == proposal.model_copy(update={"facts": (fact.model_copy(update={"assertion_quote": retained}),)})
    assert rebound.rejected_members == original.rejected_members == ()
    assert [quote for quote in rebound.quotes if not quote.field.endswith(".assertion")] == [
        quote for quote in original.quotes if not quote.field.endswith(".assertion")
    ]
    assert repairs == [{"member_id": "signed_by", "rule": "terminal_punctuation", "original_quote": assertion,
                        "repaired_quote": retained, "start": 0, "end": len(retained)}]


@pytest.mark.parametrize("ending, protected, expected", [
    (".", False, True), (".", True, False), ("?", False, False), ("!", False, False), ("...", False, False),
])
def test_punctuation_only_trims_unprotected_terminal_full_stop(ending, protected, expected):
    text = f"Alex reviewed Harbor{ending}"
    note = {"id": "terminal-mark", "language": "en", "text": text}
    sentence = _sentence(text, [("Alex", 2, "nsubj", "PROPN"), ("reviewed", 0, "root", "VERB"),
                                ("Harbor", 2, "obj", "PROPN"), (ending, 2, "punct", "PUNCT")])
    target = f"Harbor{ending}" if protected else "Harbor"
    proposal = _proposal({"person": "Alex", "target": target}, (_fact("reviewed", "person", "target", text, "reviewed"),))
    selection = "a" * 64
    candidate = _candidate(note, proposal, selection)
    amended, _, repairs = normalize_terminal_punctuation(note, proposal, candidate, (sentence,), selection)
    assert bool(repairs) == expected
    assert amended.facts[0].assertion_quote == (text[:-1] if expected else text)


def test_punctuation_preserves_abbreviation_and_nested_quote():
    for text, target, words in (
        ("Alex called N.P. Ltd.", "N.P. Ltd", [("N.P.", 2, "obj", "PROPN"), ("Ltd", 3, "flat", "PROPN"),
                                              (".", 2, "punct", "PUNCT")]),
        ('Alex said, “I called «North» and Harbor.”', "Harbor",
         [(",", 2, "punct", "PUNCT"), ("“", 2, "punct", "PUNCT"), ("I called", 2, "ccomp", "VERB"),
          ("«", 5, "punct", "PUNCT"), ("North", 5, "obj", "PROPN"), ("»", 5, "punct", "PUNCT"),
          ("and", 9, "cc", "CCONJ"), ("Harbor", 5, "obj", "PROPN"), (".", 5, "punct", "PUNCT"),
          ("”", 5, "punct", "PUNCT")]),
    ):
        note = {"id": "protected-mark", "language": "en", "text": text}
        reporting = "said" in text
        root = "said" if reporting else "called"
        sentence = _sentence(text, [("Alex", 2, "nsubj", "PROPN"), (root, 0, "root", "VERB"), *words])
        attribution = {"commitment": "quoted", "attributed_to_entity_ref": "person"} if reporting else {}
        fact = _fact("called", "person", "target", text, "called", **attribution)
        proposal = _proposal({"person": "Alex", "target": target}, (fact,))
        selection = "a" * 64
        candidate = _candidate(note, proposal, selection)
        assert not candidate.rejected_members
        assert normalize_terminal_punctuation(note, proposal, candidate, (sentence,), selection) == (proposal, candidate, [])


def _target_proposal(mentions, facts, event_ids):
    proposal = _proposal(mentions, facts)
    return proposal.model_copy(update={"mentions": tuple(mention.model_copy(update={"proposed_type": "event"})
                                                          if mention.local_id in event_ids else mention
                                                          for mention in proposal.mentions)})


@pytest.mark.parametrize("guard", [None, "no_bound_actor", "temporal_dependency", "typed_qualifier", "attributed"])
def test_target_trimming_preserves_tail_and_independent_actor(guard):
    text = "Nila Vale swabbed tray X18 in Room Nine."
    note = {"id": "target-at-station", "language": "en", "text": text}
    assertion = text[:-1]
    event = "swabbed tray X18"
    sentence = _sentence(text, [
        ("Nila", 3, "nsubj", "PROPN"), ("Vale", 1, "flat", "PROPN"), ("swabbed", 0, "root", "VERB"),
        ("tray", 3, "obj", "NOUN"), ("X18", 4, "flat", "PROPN"), ("in", 7, "case", "ADP"),
        ("Room", 3, "obl:tmod" if guard == "temporal_dependency" else "obl", "PROPN"),
        ("Nine", 7, "flat", "PROPN"), (".", 3, "punct", "PUNCT"),
    ])
    target = _fact("target", "e", "tray", assertion, "swabbed")
    if guard == "typed_qualifier":
        target = target.model_copy(update={"temporal_qualifier_quotes": ("Room Nine",)})
    if guard == "attributed":
        target = target.model_copy(update={"commitment": "quoted", "attributed_to_entity_ref": "actor"})
    actor = _fact("performed_by", "e", "actor", f"Nila Vale {event}", "swabbed")
    facts = (target,) if guard == "no_bound_actor" else (target, actor)
    proposal = _target_proposal({"actor": "Nila Vale", "e": event, "tray": "X18"}, facts, {"e"})
    selection = "a" * 64
    original = _candidate(note, proposal, selection)
    assert not original.rejected_members
    amended, rebound, repairs = normalize_target_citations(note, proposal, original, (sentence,), selection)

    if guard:
        assert (amended, rebound, repairs) == (proposal, original, [])
    else:
        retained = "swabbed tray X18 in Room Nine"
        assert amended.facts == (target.model_copy(update={"assertion_quote": retained}), actor)
        assert not rebound.rejected_members
        assert repairs[0]["repaired_quote"] == retained


def test_target_trimming_does_not_treat_an_object_modifier_as_its_identifier():
    assertion = "Ava catalogued binder beside gauge Z9"
    text = assertion + "."
    note = {"id": "object-modifier", "language": "en", "text": text}
    event = "catalogued binder"
    sentence = _sentence(text, [
        ("Ava", 2, "nsubj", "PROPN"), ("catalogued", 0, "root", "VERB"), ("binder", 2, "obj", "NOUN"),
        ("beside", 5, "case", "ADP"), ("gauge", 3, "nmod", "NOUN"), ("Z9", 5, "flat", "PROPN"),
        (".", 2, "punct", "PUNCT"),
    ])
    target = _fact("target", "event", "gauge", assertion, "catalogued")
    actor = _fact("performed_by", "event", "actor", f"Ava {event}", "catalogued")
    proposal = _target_proposal({"event": event, "actor": "Ava", "gauge": "Z9"}, (target, actor), {"event"})
    selection = "a" * 64
    candidate = _candidate(note, proposal, selection)
    assert not candidate.rejected_members
    assert normalize_target_citations(note, proposal, candidate, (sentence,), selection) == (proposal, candidate, [])


@pytest.mark.parametrize("coordinator, include_coordinator", [("and", False), ("and", True), ("or", True)])
def test_target_fails_closed_on_coordinator_without_semantic_proof(coordinator, include_coordinator):
    text = f"Ari Sol rinsed tub B2 {coordinator} Lio Már wrapped jar Q91."
    note = {"id": "conjunct-target", "language": "en", "text": text}
    event = "wrapped jar Q91"
    actor_quote = f"{coordinator} Lio Már {event}"
    assertion = actor_quote if include_coordinator else f"Lio Már {event}"
    sentence = _sentence(text, [
        ("Ari", 3, "nsubj", "PROPN"), ("Sol", 1, "flat", "PROPN"), ("rinsed", 0, "root", "VERB"),
        ("tub", 3, "obj", "NOUN"), ("B2", 4, "flat", "PROPN"), (coordinator, 9, "cc", "CCONJ"),
        ("Lio", 9, "nsubj", "PROPN"), ("Már", 7, "flat", "PROPN"), ("wrapped", 3, "conj", "VERB"),
        ("jar", 9, "obj", "NOUN"), ("Q91", 10, "flat", "PROPN"), (".", 3, "punct", "PUNCT"),
    ])
    target = _fact("target", "e", "jar", assertion, "wrapped")
    actor = _fact("performed_by", "e", "actor", actor_quote, "wrapped")
    proposal = _target_proposal({"actor": "Lio Már", "e": event, "jar": "Q91"}, (target, actor), {"e"})
    selection = "a" * 64
    original = _candidate(note, proposal, selection)
    assert not original.rejected_members
    amended, rebound, repairs = normalize_target_citations(note, proposal, original, (sentence,), selection)
    if not include_coordinator:
        assert amended.facts == (target.model_copy(update={"assertion_quote": event}), actor)
        assert rebound.proposal == amended
        assert repairs[0]["repaired_quote"] == event
    else:
        assert (amended, rebound, repairs) == (proposal, original, [])


@pytest.mark.parametrize("independently_bound_target", [False, True])
def test_target_trims_before_an_event_to_shared_object_span(independently_bound_target):
    text = "Nora Vale sealed and tagged parcel Q7."
    note = {"id": "shared-object", "language": "en", "text": text}
    assertion = text[:-1]
    sentence = _sentence(text, [
        ("Nora", 3, "nsubj", "PROPN"), ("Vale", 1, "flat", "PROPN"), ("sealed", 0, "root", "VERB"),
        ("and", 5, "cc", "CCONJ"), ("tagged", 3, "conj", "VERB"), ("parcel", 5, "obj", "NOUN"),
        ("Q7", 6, "flat", "PROPN"), (".", 3, "punct", "PUNCT"),
    ])
    first = _fact("target", "e1", "object", assertion, "sealed")
    actor = _fact("performed_by", "e1", "actor", "Nora Vale sealed", "sealed")
    second = _fact("target", "e2", "object", "tagged parcel Q7", "tagged").model_copy(update={"local_id": "target2"})
    facts = (first, actor, second) if independently_bound_target else (first, actor)
    mentions = {"actor": "Nora Vale", "e1": "sealed", "e2": "tagged parcel Q7", "object": "Q7"}
    proposal = _target_proposal(mentions, facts, {"e1", "e2"})
    selection = "a" * 64
    original = _candidate(note, proposal, selection)
    assert not original.rejected_members
    amended, rebound, repairs = normalize_target_citations(note, proposal, original, (sentence,), selection)
    if independently_bound_target:
        retained = "sealed and tagged parcel Q7"
        assert amended.facts == (first.model_copy(update={"assertion_quote": retained}), actor, second)
        assert rebound.proposal == amended
        assert repairs[0]["repaired_quote"] == retained
    else:
        assert (amended, rebound, repairs) == (proposal, original, [])
