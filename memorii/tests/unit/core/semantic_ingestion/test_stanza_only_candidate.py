"""Unfamiliar labels remain unverified source-bound candidates."""

import re
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    StanzaOnlyAnalysisV1,
    StanzaOnlyCandidateV1,
    StanzaOnlyNameV1,
    StanzaOnlyTokenV1,
    create_stanza_only_candidate,
    decode_stanza_only_candidate,
    encode_stanza_only_candidate,
    verify_stanza_only_candidate,
)


def _proposal(text, subject, anchor, obj, predicate):
    return ProviderSemanticProposal(
        mentions=(ProviderMention(local_id="s", mention_quote=subject, mention_context_quote=text),
                  ProviderMention(local_id="o", mention_quote=obj, mention_context_quote=text)),
        facts=(ProviderFact(local_id="f", predicate_id=predicate, subject_entity_ref="s",
             object=ProviderEntityObject(entity_ref="o"), assertion_quote=text, predicate_anchor_quote=anchor,
             polarity="positive", commitment="asserted"),), abstained=False,
    )


def _create(text, proposal, *, language="en", origin="luna", analysis=None):
    return create_stanza_only_candidate(source_id="source:one", source_digest=sha256(text.encode()).hexdigest(),
        source_text=text, source_start=0, source_end=len(text), language=language, selection_digest="a" * 64,
        origin=origin, proposal=proposal, stanza_analysis=analysis)


@pytest.mark.parametrize(("text", "subject", "anchor", "obj", "label", "language"), [
    ("Mira curates the meteorite archive", "Mira", "curates", "meteorite archive", "protects historical artifacts", "en"),
    ("Lucía restaura la vasija antigua", "Lucía", "restaura", "vasija antigua", "preserves", "es"),
    ("Camille protège la forêt humide", "Camille", "protège", "forêt humide", "conserves habitat", "fr"),
])
def test_open_labels_and_exact_quotes_are_candidates_not_truth(text, subject, anchor, obj, label, language):
    candidate = _create(text, _proposal(text, subject, anchor, obj, label), language=language)
    assert candidate.proposal.facts[0].predicate_id == label
    assert candidate.semantic_status == "unverified" and candidate.stanza_analysis is None
    assert verify_stanza_only_candidate(candidate=candidate, source_text=text)
    assert decode_stanza_only_candidate(encode_stanza_only_candidate(candidate)) == candidate
    assert not verify_stanza_only_candidate(candidate=candidate, source_text=text + "!")


def test_invalid_quote_is_rejected_without_losing_valid_sibling():
    text = "Mira curates the meteorite archive"
    valid = _proposal(text, "Mira", "curates", "meteorite archive", "cares for")
    invalid = valid.facts[0].model_copy(update={"local_id": "bad", "predicate_anchor_quote": "invented"})
    proposal = ProviderSemanticProposal(mentions=valid.mentions, facts=(*valid.facts, invalid), abstained=False)
    candidate = _create(text, proposal)
    assert tuple(f.local_id for f in candidate.proposal.facts) == ("f",)
    assert candidate.rejected_members == ("bad",)
    assert verify_stanza_only_candidate(candidate=candidate, source_text=text)


def test_ambiguous_quote_and_missing_stanza_evidence_are_not_accepted():
    text = "Mira greets Mira"
    candidate = _create(text, _proposal(text, "Mira", "greets", "Mira", "knows"))
    assert not candidate.proposal.facts and set(candidate.rejected_members) == {"s", "o", "f"}
    with pytest.raises(ValueError, match="require real analyzer"):
        _create("Mira greets Nia", _proposal("Mira greets Nia", "Mira", "greets", "Nia", "knows"), origin="stanza")


def test_missing_quote_cannot_be_replaced_by_recomputed_artifact_digest():
    text = "Mira curates the meteorite archive"
    candidate = _create(text, _proposal(text, "Mira", "curates", "meteorite archive", "cares for"))
    body = candidate.model_dump(mode="python", exclude={"candidate_digest"})
    forged = StanzaOnlyCandidateV1.create(**{**body, "quotes": candidate.quotes[:-1]})
    assert not verify_stanza_only_candidate(candidate=forged, source_text=text)


def test_literal_is_retained_only_with_a_source_exact_value():
    text = "The review is on 2027-01-12"
    mention = ProviderMention(local_id="event", mention_quote="review", mention_context_quote=text)
    def proposal(value):
        return ProviderSemanticProposal(mentions=(mention,), facts=(ProviderFact(local_id="f", predicate_id="date",
            subject_entity_ref="event", object=ProviderLiteralObject(literal_type="date", canonical_value=value),
            assertion_quote=text, predicate_anchor_quote="on", polarity="positive", commitment="asserted"),),
            abstained=False)
    retained = _create(text, proposal("2027-01-12"))
    assert retained.proposal.facts and any(q.field == "f.literal" for q in retained.quotes)
    ungrounded = _create(text, proposal("2027-01-13"))
    assert not ungrounded.proposal.facts and ungrounded.rejected_members == ("f",)


def test_derived_mentions_bind_native_tokens_without_replacing_raw_ner():
    text = "The archive curator is Mira."
    tokens = tuple(StanzaOnlyTokenV1(sentence=0, token_id=index, head=0, relation="test", lemma=match.group(),
        upos="X", features=(), start=match.start(), end=match.end(), quote=match.group())
        for index, match in enumerate(re.finditer(r"\w+|[^\w\s]", text), 1))
    analysis = StanzaOnlyAnalysisV1.create(schema_version=1, language="en",
        source_text_digest=sha256(text.encode()).hexdigest(), analyzer_manifest_digest="b" * 64,
        analyzer_fingerprint="c" * 64, tokens=tokens,
        names=(StanzaOnlyNameV1(start=0, end=11, quote="The archive", raw_label="OTHER",
                                sentence_start=0, sentence_end=len(text)),))
    subject = ProviderMention(local_id="mention:4:11", mention_quote="archive", mention_context_quote=text,
                              proposed_type="unfamiliar kind")
    target = ProviderMention(local_id="mention:23:27", mention_quote="Mira", mention_context_quote=text,
                             proposed_type="person")
    fact = ProviderFact(local_id="f", predicate_id="curated by", subject_entity_ref=subject.local_id,
        object=ProviderEntityObject(entity_ref=target.local_id), assertion_quote=text[:-1],
        predicate_anchor_quote="curator", polarity="positive", commitment="asserted")
    candidate = _create(text, ProviderSemanticProposal(mentions=(subject, target), facts=(fact,), abstained=False),
                        origin="stanza", analysis=analysis)
    assert candidate.proposal.facts == (fact,) and candidate.semantic_status == "unverified"
    assert candidate.stanza_analysis is not None
    assert candidate.stanza_analysis.names[0].raw_label == "OTHER"
    assert verify_stanza_only_candidate(candidate=candidate, source_text=text)
    bad = subject.model_copy(update={"local_id": "mention:5:11", "mention_quote": "rchive"})
    rejected = _create(text, ProviderSemanticProposal(mentions=(bad, target), facts=(fact,), abstained=False),
                       origin="stanza", analysis=analysis)
    assert set(rejected.rejected_members) == {"mention:5:11", "f"}
