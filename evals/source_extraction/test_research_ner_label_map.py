"""Research mapping never makes source NER suggestions into type authority."""
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.stanza_source_proposals import QualifiedStanzaSourceRecoveryCandidate
from research_ner_label_map import ResearchNerLabelMap, apply_research_ner_label_map, research_analyzer_suggestions


@pytest.mark.parametrize(("language", "first_tag", "second_tag", "expected"), [
    ("en", "PER", "PERSON", "person"),
    ("es", "PER", "PERSON", "person"),
    ("fr", "PER", "PERSON", "person"),
    ("en", "LOC", "PERSON", None),
    ("en", "UNMAPPED", "PERSON", None),
])
def test_selected_map_withholds_conflicting_or_missing_types(language, first_tag, second_tag, expected):
    policy = {"schema_version": 1, "language_packs": [
        {"language": name, "stanza": {"analyzer_fingerprint": "a" * 64, "labels": {"PER": "person", "LOC": "place"}},
         "spacy": {"analyzer_fingerprint": "b" * 64, "labels": {"PERSON": "person"}}}
        for name in ("en", "es", "fr")
    ]}
    config = ResearchNerLabelMap.model_validate_json(__import__("json").dumps(policy))
    mention = ProviderMention(local_id="m", mention_quote="Lina", mention_context_quote="Lina arrived.")
    proposal = ProviderSemanticProposal(mentions=(mention,), abstained=False)
    candidate = QualifiedStanzaSourceRecoveryCandidate(proposal=proposal, artifact_bytes=b'{"proposal":{}}',
                                                       analyzer_manifest_digest="c" * 64)
    def raw(fingerprint, digest, label):
        item = SimpleNamespace(mention_digest=digest, entity_label=label)
        return SimpleNamespace(analysis=SimpleNamespace(analyzer_fingerprint=fingerprint, mentions=(item,)))
    bundle = SimpleNamespace(stanza=raw("a" * 64, "s", first_tag), spacy=raw("b" * 64, "p", second_tag))
    rows = (SimpleNamespace(quote="Lina", start=0, end=4, stanza_mention_digest="s", spacy_mention_digest="p"),)
    result = apply_research_ner_label_map(candidate=candidate, observations=rows, bundle=bundle,
                                          language=language, config=config)
    assert result.proposal.mentions[0].proposed_type == expected
    assert candidate.proposal.mentions[0].proposed_type is None
    assert (first_tag, second_tag) == (bundle.stanza.analysis.mentions[0].entity_label,
                                      bundle.spacy.analysis.mentions[0].entity_label)
    suggestions = research_analyzer_suggestions(observations=rows, bundle=bundle, language=language, config=config)
    assert all(row["type_status"] == "unverified" for row in suggestions)
    if first_tag == "LOC":
        assert {(row["analyzer"], row["raw_tag"], row["suggested_type"]) for row in suggestions} == {
            ("stanza", "LOC", "place"), ("spacy", "PERSON", "person")}
    bundle.spacy.analysis.analyzer_fingerprint = "d" * 64
    with pytest.raises(ValueError, match="fingerprints"):
        apply_research_ner_label_map(candidate=candidate, observations=rows, bundle=bundle,
                                    language=language, config=config)
