"""Optional replay against externally provisioned, pinned public assets."""
import os
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.nominal_role_qualification import (
    NominalRoleEnrollment,
    NominalRoleEvidence,
    SemanticArgumentEvidence,
    qualifies_nominal_role_fact,
)
from memorii.core.semantic_ingestion.nominal_role_replay import (
    LocalTokenRoleAnalyzer,
    NominalResourceReplayer,
    RoleToken,
    directory_fingerprint,
    prepare_nominal_role_record,
)
from memorii.core.semantic_ingestion.nominal_role_resources import (
    LanguageIndex,
    ResourceFile,
    load_nominalized_role_entries,
    source_nominal_candidates,
)
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup

_ASSETS = os.environ.get("MEMORII_NOMINAL_TEST_ASSETS")
_MODEL = os.environ.get("MEMORII_NOMINAL_TEST_MODEL")
pytestmark = pytest.mark.skipif(not _ASSETS, reason="public lexical assets not provisioned")


def _files():
    root = Path(_ASSETS)
    return (
        ResourceFile(root / "wordnet.zip", "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59"),
        ResourceFile(root / "omw-1.4.zip", "3b941e664852f3297b6040236626065796a2aaf7d7f9eec8779a3beaa1096c2d"),
        ResourceFile(root / "NOMLEX-plus-clean.1.0", "1abb611d3e78f046b9601181d38b7214618cb1b38e6b024bdfffe4057575f224"),
    )


class FixtureRoleAnalyzer:
    fingerprint = sha256(b"test-only source-role classifier").hexdigest()

    def analyze(self, text):
        assert text == "Lina owns Orion."
        return (RoleToken(0, 4, "r0:arg0|agt"), RoleToken(5, 9, "r0:root"),
                RoleToken(10, 15, "r0:arg1|pat"))


def _exercise(analyzer):
    text = "Lina owns Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("owns", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    fact, proposal, lanes, source = _setup(predicate="owner", reverse=True, text=text, words=words,
                                           anchor="owns", lemmas=("own", "own"))
    wordnet, multilingual, nomlex = _files()
    language = LanguageIndex(language="en", kind="wordnet_direct")
    inventory = load_nominalized_role_entries(wordnet=wordnet, omw=multilingual, nomlex=nomlex,
                                             source_pack=language, target_pack=language,
                                             source_lemma="own", nominal_label="owner")
    mentions = {m.mention_quote: m.mention_span for m in proposal.mentions}
    evidence = NominalRoleEvidence(
        source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint, segment_id=proposal.segment_id,
        predicate_span=fact.predicate_anchor.span, source_lemma="own", nominal_label="owner",
        source_senses=inventory.source_senses, nominal_senses=inventory.nominal_senses,
        readings=inventory.readings,
        semantic_arguments=(SemanticArgumentEvidence("r0:arg0|agt", mentions["Lina"]),
                            SemanticArgumentEvidence("r0:arg1|pat", mentions["Orion"])),
        semantic_analyzer_fingerprint=analyzer.fingerprint,
        lexical_resource_fingerprints=inventory.resource_fingerprints,
    )
    replayer = NominalResourceReplayer(wordnet, multilingual, nomlex, language, language, analyzer)
    enrollment = NominalRoleEnrollment(replayer, analyzer.fingerprint, inventory.resource_fingerprints)
    assert qualifies_nominal_role_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source,
                                       evidence=evidence, enrollment=enrollment)
    record = prepare_nominal_role_record(selection_digest="f" * 64, fact=fact, proposal=proposal,
                                         lane_results=lanes, source=source, replayer=replayer)
    assert record is not None
    assert record.binds(selection_digest="f" * 64, fact=fact, proposal=proposal)
    assert tuple((x.role, x.span.projection_span.start, x.span.projection_span.end)
                 for x in record.evidence().semantic_arguments) == tuple(
        (x.role, x.span.projection_span.start, x.span.projection_span.end) for x in evidence.semantic_arguments
    )
    return evidence, replayer, proposal


def test_real_lexical_assets_with_controlled_source_roles():
    _exercise(FixtureRoleAnalyzer())


@pytest.mark.skipif(not _MODEL, reason="local pretrained SRL model not provisioned")
def test_real_lexical_assets_and_source_only_model():
    model = Path(_MODEL)
    _exercise(LocalTokenRoleAnalyzer(model_path=model, fingerprint=directory_fingerprint(model)))


def test_real_lexicon_generates_nominal_candidates_without_a_target_label():
    wordnet, multilingual, nomlex = _files()
    language = LanguageIndex(language="en", kind="wordnet_direct")
    candidates = source_nominal_candidates(
        wordnet=wordnet, omw=multilingual, nomlex=nomlex,
        source_pack=language, target_pack=language, source_lemma="own",
    )
    assert any(candidate.label == "owner" and candidate.role == "subject" for candidate in candidates)
    with pytest.raises(ValueError, match="candidate limit"):
        source_nominal_candidates(
            wordnet=wordnet, omw=multilingual, nomlex=nomlex,
            source_pack=language, target_pack=language, source_lemma="operate", max_candidates=1,
        )


def test_replay_uses_only_the_owned_segment_and_translates_offsets():
    evidence, replayer, proposal = _exercise(FixtureRoleAnalyzer())
    text = "Other sentence. Lina owns Orion. Lina owns Orion."
    begin = text.index("Lina")

    def shifted(span, shift):
        projection = span.projection_span
        return span.model_copy(update={"projection_span": projection.model_copy(update={
            "start": projection.start + shift, "end": projection.end + shift,
        })})

    def check_at(offset):
        segment = SimpleNamespace(segment_id=proposal.segment_id,
                                  owned_projection_span=SimpleNamespace(start=offset, end=offset + len("Lina owns Orion.")))
        source = SimpleNamespace(semantic_text=text, segments=(segment,))
        shifted_evidence = replace(
            evidence, predicate_span=shifted(evidence.predicate_span, offset),
            semantic_arguments=tuple(replace(arg, span=shifted(arg.span, offset))
                                     for arg in evidence.semantic_arguments),
        )
        assert replayer.verify(evidence=shifted_evidence, source=source, proposal=proposal)
        wrong = replace(shifted_evidence, predicate_span=shifted(evidence.predicate_span, begin))
        if offset != begin:
            assert not replayer.verify(evidence=wrong, source=source, proposal=proposal)

    check_at(begin)
    check_at(text.index("Lina", begin + 1))


def test_source_only_candidate_generation_uses_agreed_lemma_and_direction():
    from memorii.core.semantic_ingestion.nominal_role_candidates import generate_source_nominal_candidates

    text = "Lina owns Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("owns", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    fact, proposal, lanes, source = _setup(predicate="owns", text=text, words=words, anchor="owns",
                                           lemmas=("own", "own"))
    wordnet, multilingual, nomlex = _files()
    language = LanguageIndex(language="en", kind="wordnet_direct")
    generated = generate_source_nominal_candidates(
        fact=fact, proposal=proposal, lane_results=lanes, source=source,
        wordnet=wordnet, omw=multilingual, nomlex=nomlex, source_pack=language, target_pack=language,
    )
    owner, = (candidate for candidate in generated if candidate.predicate_id == "owner")
    assert owner.subject_mention_digest == fact.object.mention_digest
    assert owner.object_mention_digest == fact.subject_mention_digest
    assert not generate_source_nominal_candidates(
        fact=fact, proposal=proposal, lane_results=lanes[:1], source=source,
        wordnet=wordnet, omw=multilingual, nomlex=nomlex, source_pack=language, target_pack=language,
    )


def test_real_lexicon_candidate_is_in_the_original_stanza_proposal():
    from memorii.core.memory_evolution.source_graph_parser import SyntaxSentence, SyntaxToken
    from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
    from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor

    text = "Lina owns Orion."
    tokens = (SyntaxToken(1, 2, "nsubj", "lina", "PROPN", frozenset(), 0, 4),
              SyntaxToken(2, 0, "root", "own", "VERB", frozenset(), 5, 9),
              SyntaxToken(3, 2, "obj", "orion", "PROPN", frozenset(), 10, 15),
              SyntaxToken(4, 2, "punct", ".", "PUNCT", frozenset(), 15, 16))
    wordnet, multilingual, nomlex = _files()
    language = LanguageIndex(language="en", kind="wordnet_direct")
    def candidates(lemma):
        return source_nominal_candidates(wordnet=wordnet, omw=multilingual, nomlex=nomlex,
                                         source_pack=language, target_pack=language, source_lemma=lemma)
    def analyze(text, language):
        return (SyntaxSentence(tokens, ()),)
    policy = LiteralStructurePolicy(subject_dependencies=frozenset({"nsubj"}), object_dependencies=frozenset({"obj"}),
                                    argument_dependencies=frozenset({"det"}), terminal_punctuation=frozenset({"."}))
    extractor = StanzaSourceProposalExtractor(analyze, structure_policies={"en": policy},
                                               nominal_candidate_providers={"en": candidates})
    proposal = extractor.extract(text=text, language="en").proposal
    by_label = {fact.predicate_id: fact for fact in proposal.facts}
    assert "owns" in by_label and "owner" in by_label
    assert by_label["owner"].subject_entity_ref == by_label["owns"].object.entity_ref
    assert by_label["owner"].object.entity_ref == by_label["owns"].subject_entity_ref
