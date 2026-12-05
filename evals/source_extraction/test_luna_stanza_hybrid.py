"""Exercise local citation repair and replay through the existing source binder."""

import json
from types import SimpleNamespace

import pytest
from luna_direct_class_evals import main
from luna_stanza_hybrid import ground_rejected_facts
from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderSemanticProposal,
)
from test_luna_direct_class_evals import (
    _ASSERTIONS,
    _DATASET,
    _completed,
    _controlled_factory,
)


def _token(text, word, number, head, role="dep", upos="NOUN"):
    start = text.index(word)
    return SyntaxToken(number, head, role, word.casefold(), upos, frozenset(), start, start + len(word))


def test_verbatim_incomplete_citation_is_not_expanded():
    text = "Meridian has Mira and Nia reviews."
    tokens = (_token(text, "Meridian", 1, 4), _token(text, "has", 2, 4), _token(text, "Mira", 3, 4),
              _token(text, "and", 4, 0), _token(text, "Nia", 5, 4), _token(text, "reviews", 6, 4),
              _token(text, ".", 7, 4))
    sentence = SyntaxSentence(tokens, ())
    fact = ProviderFact(local_id="r", predicate_id="reviewer", subject_entity_ref="project",
                        object=ProviderEntityObject(entity_ref="person"), assertion_quote="Nia reviews",
                        predicate_anchor_quote="reviews", polarity="positive", commitment="asserted")
    proposal = ProviderSemanticProposal(mentions=(), facts=(fact,), action_states=(), corrections=(),
                                        retractions=(), abstained=False)
    candidate = SimpleNamespace(rejected_members=("r",), quotes=(
        SimpleNamespace(member_id="project", field="mention", start=0, end=8),
        SimpleNamespace(member_id="person", field="mention", start=text.index("Nia"), end=text.index("Nia") + 3),
    ))
    for sentences, rejected in (((), ("r",)), ((sentence, sentence), ("r",)), ((sentence,), ()),
                                ((sentence,), ("r",))):
        unchanged, repairs = ground_rejected_facts({"text": text}, proposal,
            SimpleNamespace(rejected_members=rejected, quotes=candidate.quotes), sentences)
        assert unchanged == proposal and repairs == []


def test_recovers_stitched_quote_only_with_coordinated_source_evidence():
    text = "Project Sol, Ada owns it and Boris reviews it."
    words = ("Project", "Sol", ",", "Ada", "owns", "it", "and", "Boris", "reviews", "it", ".")
    tokens = []
    cursor = 0
    for index, word in enumerate(words, 1):
        start = text.index(word, cursor)
        cursor = start + len(word)
        head = 9 if word == "and" else 5 if index != 5 else 0
        role = "cc" if word == "and" else "conj" if word == "reviews" else "dep"
        tokens.append(SyntaxToken(index, head, role,
                                  word, "CCONJ" if word == "and" else "NOUN", frozenset(), start, cursor))
    sentence = SyntaxSentence(tuple(tokens), ())
    fact = ProviderFact(local_id="r", predicate_id="reviewer", subject_entity_ref="project",
                        object=ProviderEntityObject(entity_ref="person"),
                        assertion_quote="Project Sol, Boris reviews it", predicate_anchor_quote="reviews",
                        polarity="positive", commitment="asserted")
    proposal = ProviderSemanticProposal(mentions=(), facts=(fact,), action_states=(), corrections=(),
                                        retractions=(), abstained=False)
    candidate = SimpleNamespace(rejected_members=("r",), quotes=(
        SimpleNamespace(member_id="project", field="mention", start=text.index("Sol"), end=text.index("Sol") + 3),
        SimpleNamespace(member_id="person", field="mention", start=text.index("Boris"), end=text.index("Boris") + 5),
    ))
    changed, repairs = ground_rejected_facts({"text": text}, proposal, candidate, (sentence,))
    assert changed.facts[0].assertion_quote == text[:-1]
    assert repairs[0]["original_quote"] == fact.assertion_quote
    no_coord = SyntaxSentence(tuple(SyntaxToken(t.id, t.head, "dep", t.lemma, "NOUN", t.features, t.start, t.end)
                                    for t in tokens), ())
    assert ground_rejected_facts({"text": text}, proposal, candidate, (no_coord,))[1] == []
    assert ground_rejected_facts({"text": text}, proposal, candidate, (sentence, sentence))[1] == []
    gap_word = next(token for token in tokens if token.lemma == "owns")
    for role, features in (("aux", frozenset()), ("mark", frozenset()), ("advmod", frozenset()),
                           ("dep", frozenset({"Polarity=Neg"})), ("dep", frozenset({"Mood=Cnd"})),
                           ("dep", frozenset({"Mood=Sub"}))):
        modified = tuple(SyntaxToken(t.id, t.head, role, t.lemma, t.upos, features, t.start, t.end)
                         if t.id == gap_word.id else t for t in tokens)
        assert ground_rejected_facts({"text": text}, proposal, candidate, (SyntaxSentence(modified, ()),))[1] == []
    gap_candidate = SimpleNamespace(rejected_members=("r",), quotes=(candidate.quotes[0],
        SimpleNamespace(member_id="person", field="mention", start=text.index("Ada"), end=text.index("Ada") + 3)))
    assert ground_rejected_facts({"text": text}, proposal, gap_candidate, (sentence,))[1] == []


@pytest.mark.parametrize("modifiers", [("might",), ("did", "not")])
def test_incomplete_citations_do_not_hide_modality_or_negation(modifiers):
    text = f"Mira {' '.join(modifiers)} review Orion."
    root = len(modifiers) + 2
    sentence = SyntaxSentence((
        _token(text, "Mira", 1, root, "nsubj", "PROPN"),
        *(_token(text, word, index, root, "advmod", "PART") if word == "not"
          else _token(text, word, index, root, "aux", "AUX")
          for index, word in enumerate(modifiers, 2)),
        _token(text, "review", root, 0, "root", "VERB"),
        _token(text, "Orion", root + 1, root, "obj", "PROPN"),
    ), ())
    fact = ProviderFact(local_id="r", predicate_id="reviewer", subject_entity_ref="person",
                        object=ProviderEntityObject(entity_ref="project"), assertion_quote="review Orion",
                        predicate_anchor_quote="review", polarity="positive", commitment="asserted")
    proposal = ProviderSemanticProposal(mentions=(), facts=(fact,), action_states=(), corrections=(),
                                        retractions=(), abstained=False)
    candidate = SimpleNamespace(rejected_members=("r",), quotes=(
        SimpleNamespace(member_id="person", field="mention", start=0, end=4),
        SimpleNamespace(member_id="project", field="mention", start=text.index("Orion"),
                        end=text.index("Orion") + 5),
    ))
    assert ground_rejected_facts({"text": text}, proposal, candidate, (sentence,)) == (proposal, [])


def test_three_arm_compare_reuses_one_call_and_replays_offline(tmp_path):
    seen = []

    def respond(**request):
        kind = request["text"]["format"]["name"]
        seen.append(kind)
        entity = {"id": 1, "type": "project", "quote": "Kestrel", "occurrence": 1}
        if kind == "memorii_luna_mentions":
            return _completed({"entities": [entity]})
        if kind == "memorii_luna_assertions":
            return _completed(_ASSERTIONS)
        return _completed({**_ASSERTIONS, "entities": [{**entity, "state": "none", "state_anchor": None,
                                                         "state_evidence": None}]})

    class Analyzer:
        def prepare(self, languages):
            assert set(languages) == {"en", "es"}

        def analyze(self, text, language):
            return ()

    main(["--workflow", "compare-hybrid", "--model", "controlled", "--corpus", str(_DATASET),
          "--limit", "2", "--output", str(tmp_path / "unused.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key", hybrid_analyzer=Analyzer())
    assert seen == ["memorii_open_graph", "memorii_open_graph", "memorii_luna_mentions", "memorii_luna_assertions",
                    "memorii_luna_mentions", "memorii_luna_assertions"]
    baseline = json.loads((tmp_path / "direct-one-call.json").read_text())
    hybrid = json.loads((tmp_path / "direct-luna-stanza.json").read_text())
    comparison = json.loads((tmp_path / "direct-hybrid-comparison.json").read_text())
    assert comparison["additional_hybrid_provider_attempts"] == 0
    assert hybrid["scores"]["all"]["provider_attempts"] == baseline["scores"]["all"]["provider_attempts"] == 2
    assert all(a["proposal"] == b["proposal"] and a["candidate"] == b["candidate"]
               and b["additional_provider_attempts"] == 0
               for a, b in zip(baseline["cases"], hybrid["cases"], strict=True))
    output = tmp_path / "replayed.json"
    main(["--workflow", "replay-hybrid", "--corpus", str(_DATASET), "--limit", "2", "--output", str(output),
          "--one-call-report", str(tmp_path / "direct-one-call.json")], hybrid_analyzer=Analyzer())
    replayed = json.loads(output.read_text())
    assert replayed["scores"]["all"]["additional_provider_attempts"] == 0
    assert [c["candidate"] for c in replayed["cases"]] == [c["candidate"] for c in hybrid["cases"]]
    with pytest.raises(SystemExit):
        main(["--workflow", "replay-hybrid", "--corpus", str(_DATASET), "--limit", "1",
              "--output", str(tmp_path / "bad.json"), "--one-call-report", str(tmp_path / "direct-one-call.json")],
             hybrid_analyzer=Analyzer())


def test_invalid_stanza_preparation_prevents_all_provider_calls(tmp_path):
    attempts = []

    class UnavailableAnalyzer:
        def prepare(self, languages):
            assert set(languages) == {"en", "es"}
            raise ValueError("invalid Stanza assets")

    with pytest.raises(ValueError, match="invalid Stanza assets"):
        main(["--workflow", "compare-hybrid", "--model", "controlled", "--corpus", str(_DATASET),
              "--limit", "2", "--output", str(tmp_path / "unused.json")],
             sdk_factory=_controlled_factory(lambda **request: attempts.append(request)),
             credential_resolver=lambda: "test-key", hybrid_analyzer=UnavailableAnalyzer())
    assert attempts == []
    assert list(tmp_path.iterdir()) == []
