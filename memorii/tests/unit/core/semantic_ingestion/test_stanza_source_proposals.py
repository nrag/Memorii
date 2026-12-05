"""Open source-literal Stanza candidates are not committed semantic facts."""

from __future__ import annotations

import os
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.linguistic_adapters import AnalyzerAssetManifest
from memorii.core.semantic_ingestion.luna_stanza_profile import (
    LunaStanzaAssetInventory,
    LunaStanzaSpanishAssetInventory,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
from memorii.core.semantic_ingestion.stanza_source_proposals import (
    StanzaSourcePack,
    StanzaSourceProposalExtractor,
    StanzaSourceRecovery,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)

_POLICY = LiteralStructurePolicy(
    subject_dependencies=frozenset({"nsubj"}), object_dependencies=frozenset({"obj"}),
    argument_dependencies=frozenset({"compound", "det"}), terminal_punctuation=frozenset({"."}),
)


def _extractor(analyze, *, available_languages=("en", "es", "fr", "de")):
    return StanzaSourceProposalExtractor(
        analyze, structure_policies={language: _POLICY for language in available_languages},
    )


def _syntax(text: str, subject: str, predicate: str, obj: str, *, label: str = "ARTIFACT") -> SyntaxSentence:
    def token(index: int, word: str, head: int, relation: str, upos: str) -> SyntaxToken:
        start = text.index(word)
        return SyntaxToken(index, head, relation, word.casefold(), upos, frozenset(), start, start + len(word))

    first = token(1, subject, 2, "nsubj", "PROPN")
    verb = token(2, predicate, 0, "root", "VERB")
    last = token(3, obj, 2, "obj", "PROPN")
    return SyntaxSentence((first, verb, last), (NamedSpan(first.start, first.end, label),))


def _structured_syntax(text: str, entries: tuple[tuple[str, int, str, str, tuple[str, ...]], ...]) -> SyntaxSentence:
    cursor = 0
    tokens = []
    for index, (word, head, relation, upos, features) in enumerate(entries, 1):
        start = text.index(word, cursor)
        cursor = start + len(word)
        tokens.append(SyntaxToken(index, head, relation, word.casefold(), upos, frozenset(features), start, cursor))
    return SyntaxSentence(tuple(tokens), ())


def test_exact_iso_literal_candidate_is_explicitly_selected_and_keeps_source_mention():
    text = "Lina scheduled 2027-12-04"
    sentence = _syntax(text, "Lina", "scheduled", "2027-12-04")
    def analyze(_text, _language):
        return (sentence,)
    ordinary = StanzaSourceProposalExtractor(analyze, structure_policies={"en": _POLICY}).extract(text=text, language="en")
    selected = StanzaSourceProposalExtractor(analyze, structure_policies={"en": _POLICY},
        allow_source_bound_iso_dates=True).extract(text=text, language="en")
    assert ordinary.proposal.facts[0].object.kind == "entity"
    assert selected.proposal.facts[0].object.kind == "literal"
    assert selected.proposal.facts[0].object.literal_type == "date"
    assert selected.proposal.facts[0].object.canonical_value == "2027-12-04"
    assert any(item.mention_quote == "2027-12-04" and item.proposed_type is None for item in selected.proposal.mentions)


@pytest.mark.parametrize(("date", "expected"), [("2027-12-04", True), ("2027-02-30", False)])
def test_selected_pack_proposes_split_iso_oblique_date_only(date, expected):
    from tests.unit.core.semantic_ingestion.test_source_literal_date_role import _case

    text = "Lina scheduled " + date + "."
    year, month, day = date.split("-")
    sentence = _structured_syntax(text, (("Lina", 2, "nsubj", "PROPN", ()),
        ("scheduled", 0, "root", "VERB", ()), (year, 2, "obl:unmarked", "NUM", ()),
        ("-", 5, "case", "SYM", ()), (month, 3, "nmod", "NUM", ()),
        ("-", 7, "case", "SYM", ()), (day, 5, "nmod", "NUM", ()),
        (".", 2, "punct", "PUNCT", ())))
    def analyze(_text, _language):
        return (sentence,)
    arguments = dict(structure_policies={"en": _POLICY}, allow_source_bound_iso_dates=True)
    assert not StanzaSourceProposalExtractor(analyze, **arguments).extract(text=text, language="en").proposal.facts
    selected = StanzaSourceProposalExtractor(analyze, **arguments, source_date_role_packs={"en": _case()["pack"]})
    proposal = selected.extract(text=text, language="en").proposal
    assert bool(proposal.facts) == expected
    if expected:
        assert proposal.facts[0].object.kind == "literal"
        assert proposal.facts[0].object.canonical_value == date
        assert any(item.mention_quote == date for item in proposal.mentions)
    else:
        assert not proposal.mentions


@pytest.mark.parametrize(("language", "verb", "connector", "other"), [
    ("en", "repaired", "and", "called"), ("es", "reparó", "y", "llamó"),
])
def test_selected_clause_pack_excludes_leading_coordinator_from_second_assertion(language, verb, connector, other):
    from tests.unit.core.semantic_ingestion.test_source_clause_evidence import _case

    text = f"Lina {verb} Orion {connector} Mira {other} Vega."
    sentence = _structured_syntax(text, (("Lina", 2, "nsubj", "PROPN", ()),
        (verb, 0, "root", "VERB", ()), ("Orion", 2, "obj", "PROPN", ()),
        (connector, 6, "cc", "CCONJ", ()), ("Mira", 6, "nsubj", "PROPN", ()),
        (other, 2, "conj", "VERB", ()), ("Vega", 6, "obj", "PROPN", ()),
        (".", 2, "punct", "PUNCT", ())))

    def analyze(_text, _language):
        return (sentence,)

    selected = StanzaSourceProposalExtractor(analyze, structure_policies={language: _POLICY},
        source_clause_packs={language: _case(spanish=language == "es")["pack"]})
    proposal = selected.extract(text=text, language=language).proposal
    assert {fact.assertion_quote for fact in proposal.facts} == {f"Lina {verb} Orion", f"Mira {other} Vega"}


@pytest.mark.parametrize(("language", "text", "subject", "predicate", "obj"), [
    ("en", "Mira repairs Orion", "Mira", "repairs", "Orion"),
    ("es", "Mira repara Orion", "Mira", "repara", "Orion"),
    ("fr", "Mira répare Orion", "Mira", "répare", "Orion"),
    ("de", "Mira repariert Orion", "Mira", "repariert", "Orion"),
])
def test_open_literal_proposal_uses_supplied_language_and_source_words(language, text, subject, predicate, obj):
    calls = []

    def analyze(value, selected):
        calls.append((value, selected))
        return (_syntax(text, subject, predicate, obj),)

    result = _extractor(analyze).extract(text=text, language=language)
    assert calls == [(text, language)]
    assert not result.proposal.abstained and len(result.proposal.facts) == 1
    fact, = result.proposal.facts
    assert fact.predicate_id == fact.predicate_anchor_quote == predicate
    assert fact.assertion_quote == text
    assert {mention.proposed_type for mention in result.proposal.mentions} == {"ARTIFACT", None}
    assert not hasattr(result, "artifact_bytes")


def test_detector_selects_only_configured_pack_and_binds_exact_source():
    text = "Mira répare Orion"
    calls = []

    def analyze(value, selected):
        calls.append((value, selected))
        return (_syntax(value, "Mira", "répare", "Orion"),)

    class Detector:
        def detect(self, source, *, available_languages):
            assert set(available_languages) == {"fr", "de"}
            return SimpleNamespace(status="selected", language="fr", source_digest=sha256(source.encode()).hexdigest())

    extractor = _extractor(analyze, available_languages=("fr", "de"))
    result = extractor.extract_detected(text=text, detector=Detector())
    assert result.candidate is not None and result.candidate.language == "fr"
    assert result.candidate.proposal.facts[0].predicate_id == "répare" and calls == [(text, "fr")]

    class Uncertain:
        def detect(self, source, *, available_languages):
            return SimpleNamespace(status="uncertain", language=None, source_digest=sha256(source.encode()).hexdigest())

    assert extractor.extract_detected(text=text, detector=Uncertain()).candidate is None
    assert len(calls) == 1

    class Substituted:
        def detect(self, source, *, available_languages):
            return SimpleNamespace(status="selected", language="fr", source_digest="0" * 64)

    with pytest.raises(ValueError, match="does not match"):
        extractor.extract_detected(text=text, detector=Substituted())
    with pytest.raises(ValueError, match="configured packs"):
        StanzaSourceProposalExtractor(analyze, structure_policies={}).extract_detected(text=text, detector=Detector())


def test_join_and_departure_keep_distinct_source_predicates():
    def analyze(text, _language):
        predicate = text.split()[1]
        return (_syntax(text, "Ada", predicate, "Cedar"),)

    extractor = _extractor(analyze)
    joined = extractor.extract(text="Ada joined Cedar", language="en").proposal.facts[0]
    left = extractor.extract(text="Ada left Cedar", language="en").proposal.facts[0]
    assert joined.predicate_id == "joined" and left.predicate_id == "left"


def test_pack_supplied_structure_roles_control_candidate_extraction():
    text = "Mira repairs Orion"
    syntax = _structured_syntax(text, (
        ("Mira", 2, "agent-role", "PROPN", ()), ("repairs", 0, "root", "VERB", ()),
        ("Orion", 2, "patient-role", "PROPN", ()),
    ))
    policy = LiteralStructurePolicy(
        subject_dependencies=frozenset({"agent-role"}), object_dependencies=frozenset({"patient-role"}),
        argument_dependencies=frozenset(), terminal_punctuation=frozenset(),
    )
    extractor = StanzaSourceProposalExtractor(
        lambda _text, _language: (syntax,), structure_policies={"xx": policy},
    )
    result = extractor.extract(text=text, language="xx")
    assert result.proposal.facts[0].predicate_id == "repairs"
    with pytest.raises(ValueError, match="structure policy"):
        extractor.extract(text=text, language="en")


def test_mixed_negation_is_local_to_each_coordinated_predicate():
    text = "Lina repaired Orion, and Nora did not repair Vega."
    syntax = _structured_syntax(text, (
        ("Lina", 2, "nsubj", "PROPN", ()), ("repaired", 0, "root", "VERB", ()),
        ("Orion", 2, "obj", "PROPN", ()), ("and", 8, "cc", "CCONJ", ()),
        ("Nora", 8, "nsubj", "PROPN", ()), ("did", 8, "aux", "AUX", ()),
        ("not", 8, "advmod", "PART", ("Polarity=Neg",)), ("repair", 2, "conj", "VERB", ()),
        ("Vega", 8, "obj", "PROPN", ()),
    ))
    result = _extractor(lambda _text, _language: (syntax,)).extract(text=text, language="en")
    assert {fact.predicate_id: fact.polarity for fact in result.proposal.facts} == {
        "repaired": "positive", "repair": "negative",
    }
    assert {fact.predicate_id: fact.assertion_quote for fact in result.proposal.facts} == {
        "repaired": "Lina repaired Orion", "repair": "and Nora did not repair Vega",
    }


def test_passive_is_unresolved_instead_of_guessing_actor_direction():
    text = "Orion was repaired by Lina."
    syntax = _structured_syntax(text, (
        ("Orion", 3, "nsubj:pass", "PROPN", ()), ("was", 3, "aux:pass", "AUX", ()),
        ("repaired", 0, "root", "VERB", ("Voice=Pass",)), ("by", 5, "case", "ADP", ()),
        ("Lina", 3, "obl:agent", "PROPN", ()),
    ))
    result = _extractor(lambda _text, _language: (syntax,)).extract(text=text, language="en")
    assert result.proposal.abstained
    assert [item.reason for item in result.diagnostics] == ["passive_voice_unresolved"]


def test_coordination_does_not_fabricate_an_elided_subject():
    text = "Lina repaired Orion and restored Vega."
    syntax = _structured_syntax(text, (
        ("Lina", 2, "nsubj", "PROPN", ()), ("repaired", 0, "root", "VERB", ()),
        ("Orion", 2, "obj", "PROPN", ()), ("and", 5, "cc", "CCONJ", ()),
        ("restored", 2, "conj", "VERB", ()), ("Vega", 5, "obj", "PROPN", ()),
    ))
    result = _extractor(lambda _text, _language: (syntax,)).extract(text=text, language="en")
    assert [fact.predicate_id for fact in result.proposal.facts] == ["repaired"]
    assert [item.reason for item in result.diagnostics] == [
        "scope_requires_independent_qualification", "missing_explicit_subject",
    ]


def test_argument_span_keeps_its_source_noun_phrase():
    text = "Amir will handle the vendor call."
    syntax = _structured_syntax(text, (
        ("Amir", 3, "nsubj", "PROPN", ()), ("will", 3, "aux", "AUX", ()),
        ("handle", 0, "root", "VERB", ()), ("the", 6, "det", "DET", ()),
        ("vendor", 6, "compound", "NOUN", ()), ("call", 3, "obj", "NOUN", ()),
    ))
    result = _extractor(lambda _text, _language: (syntax,)).extract(text=text, language="en")
    fact, = result.proposal.facts
    by_id = {mention.local_id: mention for mention in result.proposal.mentions}
    assert fact.predicate_id == "handle"
    assert by_id[fact.object.entity_ref].mention_quote == "the vendor call"


def test_ambiguous_argument_and_unbound_offsets_do_not_become_candidates():
    text = "Ada sees Ada"
    analyzer = _extractor(lambda value, _language: (_syntax(value, "Ada", "sees", "Ada"),))
    assert analyzer.extract(text=text, language="en").proposal.abstained
    invalid = _syntax("Ada sees Cedar", "Ada", "sees", "Cedar")
    with pytest.raises(ValueError, match="not bound"):
        _extractor(lambda _text, _language: (invalid,)).extract(text="short", language="en")


def _request(text: str):
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:open-stanza", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    return request


def test_recovery_requires_an_explicit_qualifier_and_rejects_fabricated_facts():
    text = "Mira repairs Orion"
    extractor = _extractor(lambda value, _language: (_syntax(value, "Mira", "repairs", "Orion"),))
    request = _request(text)
    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                    qualify=lambda _request, _candidate: None)
    assert recovery.recover(request) is None

    def fabricated(_request, candidate):
        proposal = candidate.proposal
        changed = proposal.facts[0].model_copy(update={"predicate_id": "invented"})
        return proposal.model_copy(update={"facts": (changed,)})

    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64, qualify=fabricated)
    with pytest.raises(ValueError, match="subset"):
        recovery.recover(request)

    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                    qualify=lambda _request, candidate: candidate.proposal)
    result = recovery.recover(request)
    assert result is not None and result.proposal.facts[0].predicate_id == "repairs"
    assert result.analyzer_manifest_digest == "a" * 64 and result.artifact_bytes


def test_recovery_refines_before_qualification_but_never_changes_operations():
    from dataclasses import replace

    text = "Mira repairs Orion"
    extractor = _extractor(lambda value, _language: (_syntax(value, "Mira", "repairs", "Orion"),))
    request = _request(text)
    seen = []
    def refine(_request, candidate):
        return replace(candidate, proposal=candidate.proposal.model_copy(update={
            "mentions": tuple(item.model_copy(update={"proposed_type": "unverified"})
                              for item in candidate.proposal.mentions)}))
    def qualify(_request, candidate):
        seen.append(candidate)
        return candidate.proposal
    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                    qualify=qualify, refine_candidate=refine)
    assert recovery.recover(request) is not None
    assert all(item.proposed_type == "unverified" for item in seen[0].proposal.mentions)
    def fabricate(_request, candidate):
        changed = candidate.proposal.facts[0].model_copy(update={"predicate_id": "invented"})
        return replace(candidate, proposal=candidate.proposal.model_copy(update={"facts": (changed,)}))
    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                    qualify=qualify, refine_candidate=fabricate)
    with pytest.raises(ValueError, match="cannot change"):
        recovery.recover(request)


def test_recovery_qualifies_augmented_candidates_even_when_extractor_abstains():
    from dataclasses import replace

    from memorii.core.semantic_ingestion.contracts import (
        ProviderEntityObject,
        ProviderFact,
        ProviderMention,
        ProviderSemanticProposal,
    )

    text = "Mira repairs Orion"
    extractor = _extractor(lambda _text, _language: ())
    request = _request(text)
    mentions = (ProviderMention(local_id="event", mention_quote="repairs", mention_context_quote=text),
                ProviderMention(local_id="actor", mention_quote="Mira", mention_context_quote=text))
    fact = ProviderFact(local_id="role", predicate_id="actor", subject_entity_ref="event",
        object=ProviderEntityObject(entity_ref="actor"), assertion_quote=text, predicate_anchor_quote="repairs",
        polarity="positive", commitment="asserted")
    def augment(_request, candidate):
        assert candidate.proposal.abstained
        return replace(candidate, proposal=ProviderSemanticProposal(mentions=mentions, facts=(fact,), abstained=False))
    seen = []
    def qualify(_request, candidate):
        seen.append(candidate.proposal)
        return candidate.proposal
    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                    augment_candidate=augment, qualify=qualify)
    assert recovery.recover(request) is not None
    assert seen[0].facts == (fact,)
    denied = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                  augment_candidate=augment, qualify=lambda *_: None)
    assert denied.recover(request) is None


def test_recovery_augmentation_cannot_change_existing_fact():
    from dataclasses import replace

    text = "Mira repairs Orion"
    extractor = _extractor(lambda value, _language: (_syntax(value, "Mira", "repairs", "Orion"),))
    def augment(_request, candidate):
        fact = candidate.proposal.facts[0].model_copy(update={"predicate_id": "invented"})
        return replace(candidate, proposal=candidate.proposal.model_copy(update={"facts": (fact,)}))
    recovery = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest="a" * 64,
                                    augment_candidate=augment, qualify=lambda _request, candidate: candidate.proposal)
    with pytest.raises(ValueError, match="changed existing operations"):
        recovery.recover(_request(text))


@pytest.mark.parametrize(("language", "text", "predicate"), [
    ("en", "Lina repaired Orion.", "repaired"),
    ("es", "Lina reparó Orion.", "reparó"),
])
def test_manifest_bound_stanza_packs_produce_literal_candidates(language, text, predicate):
    assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if assets is None:
        pytest.skip("requires pinned offline Stanza assets")
    inventory = LunaStanzaAssetInventory.pinned() if language == "en" else LunaStanzaSpanishAssetInventory.pinned()
    extractor = StanzaSourceProposalExtractor.from_packs({
        language: StanzaSourcePack(manifest=inventory.analyzer_manifest(), asset_root=Path(assets), structure_policy=_POLICY),
    })
    candidate = extractor.extract(text=text, language=language)
    assert not candidate.proposal.abstained
    fact, = candidate.proposal.facts
    assert fact.predicate_id == fact.predicate_anchor_quote == predicate
    assert fact.assertion_quote == text.removesuffix(".")


def test_arbitrary_third_language_pack_with_real_stanza_assets():
    assets = os.environ.get("MEMORII_TEST_STANZA_FR_ASSETS")
    if assets is None:
        pytest.skip("requires separately provisioned French Stanza assets")
    asset_root = Path(assets)
    model_files = sorted((asset_root / "fr").rglob("*.pt"))
    model_files.append(asset_root / "resources.json")
    files = tuple(sorted((file.relative_to(asset_root).as_posix(), sha256(file.read_bytes()).hexdigest())
                         for file in model_files))
    template = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    manifest = AnalyzerAssetManifest(
        analyzer_id="stanza-fr-test", analyzer_kind="stanza", library_version=template.library_version,
        adapter_version=template.adapter_version, supported_languages=("fr",),
        processor_configuration=("tokenize", "mwt", "pos", "lemma", "depparse", "ner"),
        files=files, distribution_wheel_sha256=template.distribution_wheel_sha256,
    )
    extractor = StanzaSourceProposalExtractor.from_packs({
        "fr": StanzaSourcePack(manifest=manifest, asset_root=asset_root, structure_policy=_POLICY),
    })
    result = extractor.extract(text="Lina dirige le projet Seabrook.", language="fr")
    assert len(result.proposal.facts) == 1
    assert result.proposal.facts[0].predicate_id == "dirige"


def test_real_stanza_clause_scope_and_passive_abstention():
    assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if assets is None:
        pytest.skip("requires pinned offline Stanza assets")
    extractor = StanzaSourceProposalExtractor.from_packs({
        "en": StanzaSourcePack(
            manifest=LunaStanzaAssetInventory.pinned().analyzer_manifest(), asset_root=Path(assets), structure_policy=_POLICY,
        ),
    })
    coordinated = extractor.extract(text="Lina repaired Orion, and Nora did not repair Vega.", language="en")
    assert {fact.predicate_id: fact.polarity for fact in coordinated.proposal.facts} == {
        "repaired": "positive", "repair": "negative",
    }
    passive = extractor.extract(text="Orion was repaired by Lina.", language="en")
    assert passive.proposal.abstained
    assert [item.reason for item in passive.diagnostics] == ["passive_voice_unresolved"]
    negative = extractor.extract(text="No volunteers repaired Orion.", language="en")
    assert not negative.proposal.facts or all(fact.polarity == "negative" for fact in negative.proposal.facts)
