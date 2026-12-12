"""Stanza-only source candidates retain open labels and exact coordinates."""
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor


@pytest.mark.parametrize(("language", "text", "name", "tag"), [
    ("en", "Zara arrived.", "Zara", "PER"),
    ("es", "Álvaro llegó.", "Álvaro", "PERSONA_DESCONOCIDA"),
    ("fr", "Élodie arrive.", "Élodie", "unseen-open-category"),
])
def test_standalone_name_is_unverified_open_data(language, text, name, tag):
    first_end = len(name)
    sentence = SyntaxSentence(tokens=(SyntaxToken(1, 0, "root", name.casefold(), "PROPN", frozenset(), 0, first_end),),
                              names=(NamedSpan(0, first_end, tag),))
    calls = []
    extractor = StanzaCandidateExtractor(lambda value, lang: calls.append((value, lang)) or (sentence,),
                                         fingerprints={language: "a" * 64})
    result = extractor.extract(text=text, language=language)
    assert calls == [(text, language)]
    assert result.status == "unverified" and result.source_digest == sha256(text.encode()).hexdigest()
    assert result.names[0].quote == name and result.names[0].raw_label == tag
    assert result.proposal.abstained and result.proposal.mentions[0].proposed_type == ({"PER": "person"}.get(tag, tag))
    assert not result.proposal.facts


def test_repeated_names_keep_separate_exact_source_coordinates():
    text = "Mira met Mira."
    sentence = SyntaxSentence(tokens=(
        SyntaxToken(1, 2, "nsubj", "mira", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "meet", "VERB", frozenset(), 5, 8),
        SyntaxToken(3, 2, "obj", "mira", "PROPN", frozenset(), 9, 13)),
        names=(NamedSpan(0, 4, "PER"), NamedSpan(9, 13, "PER")))
    extractor = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64})
    result = extractor.extract(text=text, language="en")
    assert [(item.start, item.end) for item in result.names] == [(0, 4), (9, 13)]
    assert len({item.local_id for item in result.proposal.mentions}) == 2


@pytest.mark.parametrize(("language", "verb", "lemma", "separator"), [
    ("en", "moved", "move", "-"),
    ("es", "movió", "mover", "\u2011"),
])
def test_split_identifier_keeps_its_full_span_and_relationship_endpoint(language, verb, lemma, separator):
    identifier = f"ÁX{separator}17"
    text = f"Nuria {verb} {identifier}."
    verb_start, start = text.index(verb), text.index(identifier)
    end = start + len(identifier)
    sentence = SyntaxSentence((
        SyntaxToken(1, 2, "nsubj", "nuria", "PROPN", frozenset(), 0, 5),
        SyntaxToken(2, 0, "root", lemma, "VERB", frozenset(), verb_start, verb_start + len(verb)),
        SyntaxToken(3, 2, "obj", "áx", "PROPN", frozenset(), start, start + 2),
        SyntaxToken(4, 3, "punct", separator, "PUNCT", frozenset(), start + 2, start + 3),
        SyntaxToken(5, 3, "flat", "17", "NUM", frozenset(), start + 3, end),
        SyntaxToken(6, 2, "punct", ".", "PUNCT", frozenset(), end, end + 1),
    ), (NamedSpan(0, 5, "PERSON"),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={language: "a" * 64}).extract(
        text=text, language=language)
    mentions = {mention.mention_quote: mention for mention in batch.proposal.mentions}
    assert set(mentions) == {"Nuria", identifier}
    assert mentions[identifier].proposed_type is None
    fact, = batch.proposal.facts
    assert fact.object.entity_ref == mentions[identifier].local_id == f"mention:{start}:{end}"
    assert fact.assertion_quote == text[:-1]


@pytest.mark.parametrize(("text", "tokens", "expected"), [
    ("sector 12", (
        SyntaxToken(1, 0, "root", "sector", "NOUN", frozenset(), 0, 6),
        SyntaxToken(2, 1, "flat", "12", "NUM", frozenset(), 7, 9),
    ), "sector 12"),
    ("12 sectors", (
        SyntaxToken(1, 2, "nummod", "12", "NUM", frozenset(), 0, 2),
        SyntaxToken(2, 0, "root", "sector", "NOUN", frozenset(), 3, 10),
    ), "12"),
])
def test_numbered_name_boundary_uses_flat_attachment_and_preserves_plain_quantities(text, tokens, expected):
    start = text.index("12")
    sentence = SyntaxSentence(tokens, (NamedSpan(start, start + 2, "CARDINAL"),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"es": "a" * 64}).extract(
        text=text, language="es")
    assert [mention.mention_quote for mention in batch.proposal.mentions] == [expected]
    assert batch.proposal.mentions[0].proposed_type == ("sector" if expected == "sector 12" else "CARDINAL")
    assert batch.names[0].quote == "12"


@pytest.mark.parametrize(("language", "noun", "modifier", "link", "gap", "expected"), [
    ("en", "voucher", "travel", "flat", " ", "travel_voucher"),
    ("es", "telescopio", "", "appos", " ", "telescopio"),
    ("fr", "échantillon", "", "flat", " ", "échantillon"),
    ("en", "voucher", "travel", "nmod", " ", None),
    ("es", "telescopio", "", "flat", "\n", None),
])
def test_identifier_uses_only_a_bound_nominal_class(language, noun, modifier, link, gap, expected):
    code = "ZQ-89"
    prefix = (modifier + " ") if modifier else ""
    text = prefix + noun + gap + code
    start = text.index(code)
    tokens = [SyntaxToken(1, 2, "compound", modifier, "NOUN", frozenset(), 0, len(modifier))] if modifier else []
    head = len(tokens) + 1
    tokens.extend((
        SyntaxToken(head, 0, "root", noun, "NOUN", frozenset(), len(prefix), len(prefix) + len(noun)),
        SyntaxToken(head + 1, head, link, code.casefold(), "PROPN", frozenset(), start, len(text)),
    ))
    raw = "unseen-tag"
    sentence = SyntaxSentence(tuple(tokens), (NamedSpan(start, len(text), raw),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={language: "a" * 64}).extract(
        text=text, language=language)
    mention, = batch.proposal.mentions
    assert (mention.mention_quote, mention.proposed_type) == (code, expected or raw)
    assert batch.names[0].raw_label == raw
    assert not batch.proposal.facts


def test_identifier_types_are_local_case_sensitive_and_stop_on_conflict():
    def analyze(text, _language):
        start = 0
        for line in text.splitlines():
            end = start + len(line)
            code = line.split()[-1]
            offset = end - len(code)
            tokens = []
            if start < offset:
                tokens.append(SyntaxToken(1, 0, "root", line.split()[0], "NOUN", frozenset(), start, offset - 1))
            tokens.append(SyntaxToken(len(tokens) + 1, len(tokens), "flat" if tokens else "root",
                                      code.casefold(), "PROPN", frozenset(), offset, end))
            yield SyntaxSentence(tuple(tokens), (NamedSpan(offset, end, "raw"),))
            start = end + 1

    extractor = StanzaCandidateExtractor(analyze, fingerprints={"en": "a" * 64})
    text = "crystal GX8\nGX8\ngx8\nprism GX8\nGX8"
    batch = extractor.extract(text=text, language="en")
    assert [item.proposed_type for item in batch.proposal.mentions] == ["crystal", "crystal", "raw", "prism", "raw"]
    assert extractor.extract(text="GX8", language="en").proposal.mentions[0].proposed_type == "raw"


def test_attached_case_marker_is_excluded_without_altering_raw_ner_or_an_internal_apostrophe():
    text = "D’Arcy’s badge arrived."
    sentence = SyntaxSentence((
        SyntaxToken(1, 3, "nmod:poss", "d’arcy", "PROPN", frozenset(), 0, 6),
        SyntaxToken(2, 1, "case", "’s", "PART", frozenset(), 6, 8),
        SyntaxToken(3, 4, "nsubj", "badge", "NOUN", frozenset(), 9, 14),
        SyntaxToken(4, 0, "root", "arrive", "VERB", frozenset(), 15, 22),
        SyntaxToken(5, 4, "punct", ".", "PUNCT", frozenset(), 22, 23),
    ), (NamedSpan(0, 8, "open-analyzer-type"),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en")
    assert batch.names[0].quote == "D’Arcy’s"
    mention, = batch.proposal.mentions
    assert (mention.mention_quote, mention.proposed_type) == ("D’Arcy", "open-analyzer-type")


def test_proper_name_excludes_its_copula_and_pronominal_subject():
    text = "I'm Tavi Rowan."
    sentence = SyntaxSentence((
        SyntaxToken(1, 3, "nsubj", "i", "PRON", frozenset(), 0, 1),
        SyntaxToken(2, 3, "cop", "be", "AUX", frozenset(), 1, 3),
        SyntaxToken(3, 0, "root", "tavi", "PROPN", frozenset(), 4, 8),
        SyntaxToken(4, 3, "flat", "rowan", "PROPN", frozenset(), 9, 14),
        SyntaxToken(5, 3, "punct", ".", "PUNCT", frozenset(), 14, 15),
    ), (NamedSpan(0, 14, "PERSON"),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en")
    assert batch.names[0].quote == "I'm Tavi Rowan"
    mention, = batch.proposal.mentions
    assert (mention.local_id, mention.mention_quote, mention.proposed_type) == ("mention:4:14", "Tavi Rowan", "person")


def test_out_of_sentence_name_and_unselected_language_are_rejected():
    sentence = SyntaxSentence(tokens=(SyntaxToken(1, 0, "root", "one", "NOUN", frozenset(), 0, 3),),
                              names=(NamedSpan(0, 5, "unseen"),))
    extractor = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64})
    with pytest.raises(ValueError, match="source sentence"):
        extractor.extract(text="one two", language="en")
    with pytest.raises(ValueError, match="language"):
        extractor.extract(text="one two", language="es")


@pytest.mark.parametrize(("negative", "expected"), [(False, "navigator"), (True, None)])
def test_open_relational_noun_candidates_keep_scope_and_raw_labels(negative, expected):
    text = "The navigator of Orion project is " + ("not " if negative else "") + "Nia."
    pieces = [("The", 2, "det", "the", "DET"), ("navigator", 9 if negative else 8, "nsubj", "navigator", "NOUN"),
              ("of", 5, "case", "of", "ADP"), ("Orion", 5, "compound", "orion", "PROPN"),
              ("project", 2, "nmod", "project", "NOUN"), ("is", 9 if negative else 8, "cop", "be", "AUX")]
    if negative:
        pieces.append(("not", 9, "advmod", "not", "PART"))
    # Stanza token IDs are positional; account for the predicate root and punctuation.
    root = len(pieces) + 1
    pieces = [(word, root if head in {8, 9} else head, rel, lemma, upos)
              for word, head, rel, lemma, upos in pieces]
    pieces.extend([("Nia", 0, "root", "nia", "PROPN"), (".", root, "punct", ".", "PUNCT")])
    tokens = []
    offset = 0
    for index, (word, head, relation, lemma, upos) in enumerate(pieces, 1):
        start = text.index(word, offset)
        tokens.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(), start, start + len(word)))
        offset = start + len(word)
    spans = tuple(NamedSpan(text.index(word), text.index(word) + len(word), tag)
                  for word, tag in (("Orion", "MISC"), ("Nia", "PERSON")))
    sentence = SyntaxSentence(tuple(tokens), spans)
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en")
    assert batch.names[0].raw_label == "MISC"
    if expected is None:
        assert not batch.proposal.facts
    else:
        assert [fact.predicate_id for fact in batch.proposal.facts] == [expected]
        assert batch.proposal.facts[0].assertion_quote == text[:-1]


def test_existing_profile_fingerprints_bind_native_stanza_adapter(monkeypatch):
    from memorii.core.semantic_ingestion import luna_stanza_profile, open_luna_stanza_profile

    for module, function_name in ((luna_stanza_profile, "luna_stanza_checker_fingerprint"),
                                  (open_luna_stanza_profile, "open_graph_component_fingerprint"),
                                  (open_luna_stanza_profile, "open_graph_component_fingerprint_v2")):
        fingerprint = getattr(module, function_name)
        before = fingerprint()
        original_files = module.files
        original = original_files("memorii.core")

        class Root:
            def __init__(self, value):
                self._value = value

            def joinpath(self, name):
                target = self._value.joinpath(name)
                if name != "memory_evolution/stanza_native_syntax.py":
                    return target

                class Changed:
                    def read_bytes(self):
                        return target.read_bytes() + b"\n# changed"

                return Changed()

        changed_root = Root(original)
        with monkeypatch.context() as patch:
            patch.setattr(module, "files", lambda name, value=changed_root, delegate=original_files:
                          value if name == "memorii.core" else delegate(name))
            assert fingerprint() != before


def test_selected_stanza_model_is_loaded_once_across_extractor_instances(tmp_path, monkeypatch):
    from memorii.core.semantic_ingestion import stanza_candidate_extraction as module

    manifest = SimpleNamespace(analyzer_kind="stanza", supported_languages=("xx",),
        processor_configuration=("tokenize", "pos", "lemma", "depparse", "ner"),
        resource_manifest_digest="a" * 64, contract=lambda: SimpleNamespace(analyzer_fingerprint="b" * 64))
    pack = module.StanzaCandidatePack(manifest=manifest, asset_root=tmp_path)
    loads, rechecks = [], []
    monkeypatch.setattr(module, "load_stanza_pipeline", lambda **kwargs: loads.append(kwargs) or (lambda text: text))
    monkeypatch.setattr(module, "verify_local_assets", lambda **kwargs: rechecks.append(kwargs))
    monkeypatch.setattr(module, "stanza_document_syntax", lambda _document: ())
    first = module.StanzaCandidateExtractor.from_packs({"xx": pack})
    second = module.StanzaCandidateExtractor.from_packs({"xx": pack})
    first.extract(text="alpha", language="xx")
    first.extract(text="alpha again", language="xx")
    second.extract(text="beta", language="xx")
    second.extract(text="beta again", language="xx")
    assert len(loads) == 1 and len(rechecks) == 1


def test_sentence_repair_reuses_loaded_model_and_keeps_source_offsets(monkeypatch):
    from memorii.core.semantic_ingestion import stanza_candidate_extraction as module

    text = "Before. Daniel Wu owns."
    def token(index, head, relation, start, end, upos="PROPN"):
        return SyntaxToken(index, head, relation, text[start:end].casefold(), upos, frozenset(), start, end)
    original = (
        SyntaxSentence((token(1, 0, "root", 0, 6), token(2, 1, "punct", 6, 7, "PUNCT")), ()),
        SyntaxSentence((token(1, 0, "root", 8, 14),), (NamedSpan(8, 14, "PER"),)),
        SyntaxSentence((token(1, 2, "nsubj", 15, 17), token(2, 0, "root", 18, 22, "VERB"),
                        token(3, 2, "punct", 22, 23, "PUNCT")), (NamedSpan(15, 17, "PER"),)),
    )
    corrected = (SyntaxSentence((
        SyntaxToken(1, 3, "nsubj", "daniel", "PROPN", frozenset(), 0, 6),
        SyntaxToken(2, 1, "flat", "wu", "PROPN", frozenset(), 7, 9),
        SyntaxToken(3, 0, "root", "own", "VERB", frozenset(), 10, 14),
        SyntaxToken(4, 3, "punct", ".", "PUNCT", frozenset(), 14, 15),
    ), (NamedSpan(0, 9, "PER"),)),)
    config = {"no_ssplit": False}
    calls = []
    class Pipeline:
        processors = {"tokenize": SimpleNamespace(config=config)}
        def __call__(self, value):
            calls.append((value, config["no_ssplit"]))
            return corrected if config["no_ssplit"] else original
    monkeypatch.setattr(module, "stanza_document_syntax", lambda document: document)
    result = module._analyze_with_sentence_repair(Pipeline(), text)
    assert calls == [(text, False), ("Daniel Wu owns.", True)]
    assert config["no_ssplit"] is False
    assert [(name.start, name.end) for name in result[1].names] == [(8, 17)]
    assert result[0] == original[0]


@pytest.mark.parametrize("separator", [". ", "\n"])
def test_sentence_repair_preserves_explicit_sentence_boundaries(monkeypatch, separator):
    from memorii.core.semantic_ingestion import stanza_candidate_extraction as module

    text = f"Nia{separator}Kai arrived"
    second = 3 + len(separator)
    first_tokens = [SyntaxToken(1, 0, "root", "nia", "PROPN", frozenset(), 0, 3)]
    if separator.startswith("."):
        first_tokens.append(SyntaxToken(2, 1, "punct", ".", "PUNCT", frozenset(), 3, 4))
    sentences = (
        SyntaxSentence(tuple(first_tokens), (NamedSpan(0, 3, "PERSON"),)),
        SyntaxSentence((SyntaxToken(1, 2, "nsubj", "kai", "PROPN", frozenset(), second, second + 3),
                        SyntaxToken(2, 0, "root", "arrive", "VERB", frozenset(), second + 4, len(text))),
                       (NamedSpan(second, second + 3, "PERSON"),)),
    )
    config = {"no_ssplit": False}
    calls = []
    class Pipeline:
        processors = {"tokenize": SimpleNamespace(config=config)}
        def __call__(self, value):
            calls.append(value)
            return sentences
    monkeypatch.setattr(module, "stanza_document_syntax", lambda document: document)
    assert module._analyze_with_sentence_repair(Pipeline(), text) == sentences
    assert calls == [text] and config == {"no_ssplit": False}


@pytest.mark.parametrize("negated", [False, True])
def test_unknown_transitive_verb_preserves_open_relation_and_scope(negated):
    text = "Mira " + ("did not " if negated else "") + "curates Orion."
    verb_start = text.index("curates")
    object_start = text.index("Orion")
    subject = SyntaxToken(1, 4 if negated else 2, "nsubj", "mira", "PROPN", frozenset(), 0, 4)
    verb = SyntaxToken(4 if negated else 2, 0, "root", "curate", "VERB", frozenset(), verb_start, verb_start + 7)
    obj = SyntaxToken(5 if negated else 3, verb.id, "obj", "orion", "PROPN", frozenset(), object_start, object_start + 5)
    tokens = [subject]
    if negated:
        tokens.extend((SyntaxToken(2, verb.id, "aux", "do", "AUX", frozenset(), 5, 8),
                       SyntaxToken(3, verb.id, "advmod", "not", "PART", frozenset(), 9, 12)))
    tokens.extend((verb, obj, SyntaxToken(obj.id + 1, verb.id, "punct", ".", "PUNCT", frozenset(), len(text) - 1, len(text))))
    sentence = SyntaxSentence(tuple(tokens), (NamedSpan(0, 4, "PER"), NamedSpan(object_start, object_start + 5, "MISC")))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(text=text, language="en")
    if negated:
        assert not batch.proposal.facts
    else:
        assert len(batch.proposal.facts) == 1
        fact = batch.proposal.facts[0]
        assert (fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref) == (
            "curate", "mention:0:4", f"mention:{object_start}:{object_start + 5}")


def test_relation_alias_does_not_emit_a_reversed_duplicate():
    text = "Nora is part of the Aster team."
    tokens = (
        SyntaxToken(1, 3, "nsubj", "nora", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 3, "cop", "be", "AUX", frozenset(), 5, 7),
        SyntaxToken(3, 0, "root", "part", "NOUN", frozenset(), 8, 12),
        SyntaxToken(4, 7, "case", "of", "ADP", frozenset(), 13, 15),
        SyntaxToken(5, 7, "det", "the", "DET", frozenset(), 16, 19),
        SyntaxToken(6, 7, "compound", "aster", "PROPN", frozenset(), 20, 25),
        SyntaxToken(7, 3, "nmod", "team", "NOUN", frozenset(), 26, 30),
        SyntaxToken(8, 3, "punct", ".", "PUNCT", frozenset(), 30, 31),
    )
    sentence = SyntaxSentence(tokens, (NamedSpan(0, 4, "PER"), NamedSpan(20, 25, "ORG")))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert [(fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref) for fact in proposal.facts] == [
        ("member_of", "mention:0:4", "mention:20:25")]


@pytest.mark.parametrize(("words", "expected_facts"), [
    ([("Nora", "nora", "PROPN", 2, "nsubj"), ("offered", "offer", "VERB", 0, "root"),
      ("to", "to", "PART", 4, "mark"), ("review", "review", "VERB", 2, "xcomp"),
      ("the", "the", "DET", 6, "det"), ("brief", "brief", "NOUN", 4, "obj")], ()),
    ([("Nora", "nora", "PROPN", 3, "nsubj"), ("would", "would", "AUX", 3, "aux"),
      ("review", "review", "VERB", 0, "root"), ("the", "the", "DET", 5, "det"),
      ("brief", "brief", "NOUN", 3, "obj")], ()),
    ([("Nora", "nora", "PROPN", 4, "nsubj"), ("did", "do", "AUX", 4, "aux"),
      ("not", "not", "PART", 4, "advmod"), ("review", "review", "VERB", 0, "root"),
      ("the", "the", "DET", 6, "det"), ("brief", "brief", "NOUN", 4, "obj")], ()),
    ([("Nora", "nora", "PROPN", 2, "nsubj"), ("preferred", "prefer", "VERB", 0, "root"),
      ("Orion", "orion", "PROPN", 2, "obj")], ("prefer",)),
])
def test_uncommitted_or_stative_verbs_do_not_create_action_states(words, expected_facts):
    text = " ".join(word[0] for word in words) + "."
    tokens = []
    cursor = 0
    for index, (surface, lemma, upos, head, relation) in enumerate(words, 1):
        start = text.index(surface, cursor)
        tokens.append(SyntaxToken(index, head, relation, lemma, upos,
                                  frozenset({"Tense=Past"}) if surface in {"offered", "preferred"} else frozenset(),
                                  start, start + len(surface)))
        cursor = start + len(surface)
    tokens.append(SyntaxToken(len(tokens) + 1, 1, "punct", ".", "PUNCT", frozenset(), len(text) - 1, len(text)))
    names = [NamedSpan(0, 4, "PER")]
    if "Orion" in text:
        start = text.index("Orion")
        names.append(NamedSpan(start, start + 5, "MISC"))
    sentence = SyntaxSentence(tuple(tokens), tuple(names))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert not proposal.action_states
    assert tuple(fact.predicate_id for fact in proposal.facts) == expected_facts


def test_untyped_proper_names_can_participate_in_open_verb_relations():
    text = "Xylara audits Zephex."
    tokens = (
        SyntaxToken(1, 2, "nsubj", "xylara", "PROPN", frozenset(), 0, 6),
        SyntaxToken(2, 0, "root", "audit", "VERB", frozenset(), 7, 13),
        SyntaxToken(3, 2, "obj", "zephex", "PROPN", frozenset(), 14, 20),
        SyntaxToken(4, 2, "punct", ".", "PUNCT", frozenset(), 20, 21),
    )
    sentence = SyntaxSentence(tokens, ())
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert [(mention.mention_quote, mention.proposed_type) for mention in proposal.mentions] == [
        ("Xylara", None), ("Zephex", None)]
    assert [(fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref) for fact in proposal.facts] == [
        ("audit", "mention:0:6", "mention:14:20")]


def test_ner_span_covering_finite_clause_keeps_raw_evidence_and_recovers_arguments():
    text = "Nika curates Pavo."
    tokens = (
        SyntaxToken(1, 2, "nsubj", "nika", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "curate", "VERB", frozenset({"Tense=Pres", "VerbForm=Fin"}), 5, 12),
        SyntaxToken(3, 2, "obj", "pavo", "PROPN", frozenset(), 13, 17),
        SyntaxToken(4, 2, "punct", ".", "PUNCT", frozenset(), 17, 18),
    )
    sentence = SyntaxSentence(tokens, (NamedSpan(0, 17, "ORG"),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en")
    assert [(name.quote, name.raw_label) for name in batch.names] == [("Nika curates Pavo", "ORG")]
    assert [(mention.mention_quote, mention.proposed_type) for mention in batch.proposal.mentions] == [
        ("Nika", None), ("Pavo", None)]
    assert [(fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref) for fact in batch.proposal.facts] == [
        ("curate", "mention:0:4", "mention:13:17")]


def test_named_entity_containing_a_verb_remains_whole_without_a_complete_clause():
    text = "We support Run For Good."
    tokens = (
        SyntaxToken(1, 2, "nsubj", "we", "PRON", frozenset(), 0, 2),
        SyntaxToken(2, 0, "root", "support", "VERB", frozenset({"Tense=Pres"}), 3, 10),
        SyntaxToken(3, 2, "obj", "run", "VERB", frozenset({"VerbForm=Inf"}), 11, 14),
        SyntaxToken(4, 5, "case", "for", "ADP", frozenset(), 15, 18),
        SyntaxToken(5, 3, "obl", "good", "PROPN", frozenset(), 19, 23),
        SyntaxToken(6, 2, "punct", ".", "PUNCT", frozenset(), 23, 24),
    )
    sentence = SyntaxSentence(tokens, (NamedSpan(11, 23, "ORG"),))
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en")
    assert [(name.quote, name.raw_label) for name in batch.names] == [("Run For Good", "ORG")]
    assert [(item.mention_quote, item.proposed_type) for item in batch.proposal.mentions] == [
        ("Run For Good", "organization")]


def test_named_entity_head_is_not_invented_as_relational_noun():
    text = "For the Atlas project, the document is Redwood Handbook."
    words = (
        ("For", "for", "ADP", 4, "case"), ("the", "the", "DET", 4, "det"),
        ("Atlas", "atlas", "PROPN", 4, "compound"), ("project", "project", "NOUN", 10, "obl"),
        (",", ",", "PUNCT", 4, "punct"), ("the", "the", "DET", 7, "det"),
        ("document", "document", "NOUN", 10, "nsubj"), ("is", "be", "AUX", 10, "cop"),
        ("Redwood", "redwood", "PROPN", 10, "compound"), ("Handbook", "handbook", "NOUN", 0, "root"),
        (".", ".", "PUNCT", 10, "punct"),
    )
    tokens = []
    cursor = 0
    for index, (surface, lemma, upos, head, relation) in enumerate(words, 1):
        start = text.index(surface, cursor)
        tokens.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(), start, start + len(surface)))
        cursor = start + len(surface)
    first, second = text.index("Atlas"), text.index("Redwood Handbook")
    sentence = SyntaxSentence(tuple(tokens), (NamedSpan(first, first + 5, "ORG"),
                              NamedSpan(second, second + len("Redwood Handbook"), "ORG")))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert not any(fact.predicate_id == "handbook" for fact in proposal.facts)


def test_each_role_uses_its_own_subject_when_same_type_is_repeated():
    text = "Arden is owner of Horizon project and Casey is reviewer."
    words = (
        ("Arden", "arden", "PROPN", 3, "nsubj"), ("is", "be", "AUX", 3, "cop"),
        ("owner", "owner", "NOUN", 0, "root"), ("of", "of", "ADP", 6, "case"),
        ("Horizon", "horizon", "PROPN", 6, "compound"), ("project", "project", "NOUN", 3, "nmod"),
        ("and", "and", "CCONJ", 10, "cc"), ("Casey", "casey", "PROPN", 10, "nsubj"),
        ("is", "be", "AUX", 10, "cop"), ("reviewer", "reviewer", "NOUN", 3, "conj"),
        (".", ".", "PUNCT", 3, "punct"),
    )
    tokens = []
    cursor = 0
    for index, (surface, lemma, upos, head, relation) in enumerate(words, 1):
        start = text.index(surface, cursor)
        tokens.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(), start, start + len(surface)))
        cursor = start + len(surface)
    names = tuple(NamedSpan(text.index(name), text.index(name) + len(name), tag)
                  for name, tag in (("Arden", "PER"), ("Horizon", "ORG"), ("Casey", "PER")))
    proposal = StanzaCandidateExtractor(lambda *_: (SyntaxSentence(tuple(tokens), names),),
                                       fingerprints={"en": "a" * 64}).extract(text=text, language="en").proposal
    mentions = {item.local_id: item.mention_quote for item in proposal.mentions}
    edges = {(item.predicate_id, mentions[item.subject_entity_ref], mentions[item.object.entity_ref])
             for item in proposal.facts}
    assert ("owner", "Horizon", "Arden") in edges
    assert ("reviewer", "Horizon", "Casey") in edges


def test_relation_target_can_be_three_dependency_hops_above_anchor():
    from memorii.core.semantic_ingestion.stanza_graph_candidates import _Entity, _related

    sentence = SyntaxSentence((
        SyntaxToken(1, 2, "amod", "anchor", "ADJ", frozenset(), 0, 6),
        SyntaxToken(2, 3, "nsubj", "subject", "NOUN", frozenset(), 7, 14),
        SyntaxToken(3, 4, "cop", "be", "AUX", frozenset(), 15, 17),
        SyntaxToken(4, 0, "root", "target", "NOUN", frozenset(), 18, 24),
    ), ())
    target = _Entity(18, 24, "unfamiliar")
    assert _related(target, sentence.tokens[0], sentence)
    assert not _related(target, sentence.tokens[0], sentence, frozenset({"nsubj"}))


def test_relation_target_can_be_numeric_modifier_of_a_dependent():
    from memorii.core.semantic_ingestion.stanza_graph_candidates import _Entity, _related

    sentence = SyntaxSentence((
        SyntaxToken(1, 0, "root", "publish", "VERB", frozenset(), 0, 9),
        SyntaxToken(2, 1, "obl", "date", "NOUN", frozenset(), 10, 14),
        SyntaxToken(3, 2, "nummod", "2030", "NUM", frozenset(), 15, 19),
    ), ())
    assert _related(_Entity(15, 19, "time_expression"), sentence.tokens[0], sentence)


def test_action_actor_does_not_require_a_known_entity_type():
    text = "Orion will review the report."
    tokens = (
        SyntaxToken(1, 3, "nsubj", "orion", "PROPN", frozenset(), 0, 5),
        SyntaxToken(2, 3, "aux", "will", "AUX", frozenset(), 6, 10),
        SyntaxToken(3, 0, "root", "review", "VERB", frozenset(), 11, 17),
        SyntaxToken(4, 5, "det", "the", "DET", frozenset(), 18, 21),
        SyntaxToken(5, 3, "obj", "report", "NOUN", frozenset(), 22, 28),
        SyntaxToken(6, 3, "punct", ".", "PUNCT", frozenset(), 28, 29),
    )
    sentence = SyntaxSentence(tokens, (NamedSpan(0, 5, "UNFAMILIAR"),))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert any(item.mention_quote == "Orion" and item.proposed_type == "UNFAMILIAR" for item in proposal.mentions)
    assert any(item.predicate_id == "assigned_to" and item.object.entity_ref == "mention:0:5"
               for item in proposal.facts)


@pytest.mark.parametrize("with_agent", [True, False])
def test_unknown_passive_verb_requires_an_explicit_agent(with_agent):
    text = "Orion was audited" + (" by Keira" if with_agent else "") + "."
    tokens = [
        SyntaxToken(1, 3, "nsubj:pass", "orion", "PROPN", frozenset(), 0, 5),
        SyntaxToken(2, 3, "aux:pass", "be", "AUX", frozenset(), 6, 9),
        SyntaxToken(3, 0, "root", "audit", "VERB", frozenset({"Voice=Pass"}), 10, 17),
    ]
    names = [NamedSpan(0, 5, "MISC")]
    if with_agent:
        tokens.extend((SyntaxToken(4, 5, "case", "by", "ADP", frozenset(), 18, 20),
                       SyntaxToken(5, 3, "obl:agent", "keira", "PROPN", frozenset(), 21, 26)))
        names.append(NamedSpan(21, 26, "PER"))
    tokens.append(SyntaxToken(len(tokens) + 1, 3, "punct", ".", "PUNCT", frozenset(), len(text) - 1, len(text)))
    sentence = SyntaxSentence(tuple(tokens), tuple(names))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    if with_agent:
        assert [(fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref) for fact in proposal.facts] == [
            ("audit", "mention:21:26", "mention:0:5")]
    else:
        assert not proposal.facts


def test_open_verb_does_not_promote_nested_modifier_to_direct_object():
    text = "Talia receives advice from Sol."
    tokens = (
        SyntaxToken(1, 2, "nsubj", "talia", "PROPN", frozenset(), 0, 5),
        SyntaxToken(2, 0, "root", "receive", "VERB", frozenset(), 6, 14),
        SyntaxToken(3, 2, "obj", "advice", "NOUN", frozenset(), 15, 21),
        SyntaxToken(4, 5, "case", "from", "ADP", frozenset(), 22, 26),
        SyntaxToken(5, 3, "nmod", "sol", "PROPN", frozenset(), 27, 30),
        SyntaxToken(6, 2, "punct", ".", "PUNCT", frozenset(), 30, 31),
    )
    sentence = SyntaxSentence(tokens, (NamedSpan(0, 5, "PER"), NamedSpan(27, 30, "PER")))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert not proposal.facts


def test_open_verb_accepts_named_compound_as_direct_object():
    text = "Lena curates the Lyra archive."
    tokens = (
        SyntaxToken(1, 2, "nsubj", "lena", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "curate", "VERB", frozenset(), 5, 12),
        SyntaxToken(3, 5, "det", "the", "DET", frozenset(), 13, 16),
        SyntaxToken(4, 5, "compound", "lyra", "PROPN", frozenset(), 17, 21),
        SyntaxToken(5, 2, "obj", "archive", "NOUN", frozenset(), 22, 29),
        SyntaxToken(6, 2, "punct", ".", "PUNCT", frozenset(), 29, 30),
    )
    sentence = SyntaxSentence(tokens, (NamedSpan(0, 4, "PER"), NamedSpan(17, 21, "MISC")))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "a" * 64}).extract(
        text=text, language="en").proposal
    assert [(item.predicate_id, item.subject_entity_ref, item.object.entity_ref) for item in proposal.facts] == [
        ("curate", "mention:0:4", "mention:17:21")]


@pytest.mark.parametrize(("language", "negative"), [("en", False), ("en", True), ("es", False), ("es", True)])
def test_unknown_role_noun_is_directed_from_holder_to_scope(language, negative):
    if language == "en":
        words = ["Iris", "is", *(["not"] if negative else []), "steward", "of", "Soren"]
        role, cop, marker, neg = "steward", "is", "of", "not"
    else:
        words = ["Iris", *(["no"] if negative else []), "es", "tutora", "de", "Soren"]
        role, cop, marker, neg = "tutora", "es", "de", "no"
    text = " ".join(words) + "."
    role_id, object_id = words.index(role) + 1, words.index("Soren") + 1
    tokens = []
    cursor = 0
    for index, surface in enumerate(words, 1):
        start = text.index(surface, cursor)
        if surface == "Iris":
            lemma, upos, head, relation = "iris", "PROPN", role_id, "nsubj"
        elif surface == cop:
            lemma, upos, head, relation = "be", "AUX", role_id, "cop"
        elif surface == neg:
            lemma, upos, head, relation = neg, "PART", role_id, "advmod"
        elif surface == role:
            lemma, upos, head, relation = role, "NOUN", 0, "root"
        elif surface == marker:
            lemma, upos, head, relation = marker, "ADP", object_id, "case"
        else:
            lemma, upos, head, relation = "soren", "PROPN", role_id, "nmod"
        tokens.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(), start, start + len(surface)))
        cursor = start + len(surface)
    tokens.append(SyntaxToken(len(words) + 1, role_id, "punct", ".", "PUNCT", frozenset(), len(text) - 1, len(text)))
    soren = text.index("Soren")
    sentence = SyntaxSentence(tuple(tokens), (NamedSpan(0, 4, "PER"), NamedSpan(soren, soren + 5, "PER")))
    proposal = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={language: "a" * 64}).extract(
        text=text, language=language).proposal
    if negative:
        assert not proposal.facts
    else:
        assert [(fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref) for fact in proposal.facts] == [
            (role, "mention:0:4", f"mention:{soren}:{soren + 5}")]


@pytest.mark.parametrize("language", ["en", "es"])
def test_affirmative_root_survives_separately_negated_coordinated_clause(language):
    if language == "en":
        text = "Iris is steward of Soren, but Nia is not steward."
        words = (("Iris", "iris", "PROPN", 3, "nsubj"), ("is", "be", "AUX", 3, "cop"),
                 ("steward", "steward", "NOUN", 0, "root"), ("of", "of", "ADP", 5, "case"),
                 ("Soren", "soren", "PROPN", 3, "nmod"), (",", ",", "PUNCT", 11, "punct"),
                 ("but", "but", "CCONJ", 11, "cc"), ("Nia", "nia", "PROPN", 11, "nsubj"),
                 ("is", "be", "AUX", 11, "cop"), ("not", "not", "PART", 11, "advmod"),
                 ("steward", "steward", "NOUN", 3, "conj"), (".", ".", "PUNCT", 3, "punct"))
        names = ("Iris", "Soren", "Nia")
        role, citation = "steward", "Iris is steward of Soren"
    else:
        text = "Lia es tutora de Sol, pero Leo no es tutor."
        words = (("Lia", "lia", "PROPN", 3, "nsubj"), ("es", "ser", "AUX", 3, "cop"),
                 ("tutora", "tutor", "NOUN", 0, "root"), ("de", "de", "ADP", 5, "case"),
                 ("Sol", "sol", "PROPN", 3, "nmod"), (",", ",", "PUNCT", 11, "punct"),
                 ("pero", "pero", "CCONJ", 11, "cc"), ("Leo", "leo", "PROPN", 11, "nsubj"),
                 ("no", "no", "ADV", 11, "advmod"), ("es", "ser", "AUX", 11, "cop"),
                 ("tutor", "tutor", "NOUN", 3, "conj"), (".", ".", "PUNCT", 3, "punct"))
        names = ("Lia", "Sol", "Leo")
        role, citation = "tutora", "Lia es tutora de Sol"
    tokens = []
    cursor = 0
    for index, (surface, lemma, upos, head, relation) in enumerate(words, 1):
        start = text.index(surface, cursor)
        tokens.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(), start, start + len(surface)))
        cursor = start + len(surface)
    spans = tuple(NamedSpan(text.index(name), text.index(name) + len(name), "PER") for name in names)
    sentence = SyntaxSentence(tuple(tokens), spans)
    batch = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={language: "a" * 64}).extract(
        text=text, language=language)
    mentions = {item.local_id: item.mention_quote for item in batch.proposal.mentions}
    assert [(fact.predicate_id, mentions[fact.subject_entity_ref], mentions[fact.object.entity_ref], fact.assertion_quote)
            for fact in batch.proposal.facts] == [(role, names[0], names[1], citation)]
    assert {item.mention_quote for item in batch.proposal.mentions} == set(names)
    assert all(item.mention_context_quote == text for item in batch.proposal.mentions)


def test_coordinated_negation_remains_blocked_when_scope_is_conditional():
    from memorii.core.semantic_ingestion.stanza_candidate_relations import affirmative_scope

    text = "If so, Ada is lead but Ben is not."
    tokens = (
        SyntaxToken(1, 5, "mark", "if", "SCONJ", frozenset(), 0, 2),
        SyntaxToken(2, 5, "advmod", "so", "ADV", frozenset(), 3, 5),
        SyntaxToken(3, 5, "punct", ",", "PUNCT", frozenset(), 5, 6),
        SyntaxToken(4, 5, "nsubj", "ada", "PROPN", frozenset(), 7, 10),
        SyntaxToken(5, 0, "root", "lead", "NOUN", frozenset(), 14, 18),
        SyntaxToken(6, 9, "cc", "but", "CCONJ", frozenset(), 19, 22),
        SyntaxToken(7, 9, "nsubj", "ben", "PROPN", frozenset(), 23, 26),
        SyntaxToken(8, 9, "cop", "be", "AUX", frozenset(), 27, 29),
        SyntaxToken(9, 5, "conj", "not", "ADV", frozenset({"Polarity=Neg"}), 30, 33),
        SyntaxToken(10, 5, "punct", ".", "PUNCT", frozenset(), 33, 34),
    )
    assert affirmative_scope(text=text, language="en", sentence=SyntaxSentence(tokens, ())) is None
