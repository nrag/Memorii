"""Exact ISO dates require retained source and independent relation evidence."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.models import ClaimValueType
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalEvidenceItemV3,
    BootstrapProposalFactV3,
    BootstrapProposalLiteralObjectV3,
    BootstrapProposalTypedLiteralV3,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.source_literal_date_evidence import (
    decode_source_literal_date_evidence,
    encode_source_literal_date_evidence,
    qualify_source_literal_date,
    select_source_literal_date,
    verify_source_literal_date,
)
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup


def _literal_case(*, literal_type=ClaimValueType.DATE, value="2027-12-04", reverse=False,
                  polarity="positive", commitment="asserted", conditional=False, negative_marker=False):
    text = ("If " if conditional else "") + ("Lina never" if negative_marker else "Lina") + " scheduled 2027-12-04."
    words = ((("Lina", "PROPN", 2, "nsubj", ()), ("never", "ADV", 2, "advmod", ()),
              ("scheduled", "VERB", -1, "root", ()), ("2027-12-04", "NUM", 2, "obj", ()),
              (".", "PUNCT", 2, "punct", ())) if negative_marker else
             (("If", "SCONJ", 2, "mark", ()), ("Lina", "PROPN", 2, "nsubj", ()),
              ("scheduled", "VERB", -1, "root", ()), ("2027-12-04", "NUM", 2, "obj", ()),
              (".", "PUNCT", 2, "punct", ())) if conditional else
             (("Lina", "PROPN", 1, "nsubj", ()), ("scheduled", "VERB", -1, "root", ()),
              ("2027-12-04", "NUM", 1, "obj", ()), (".", "PUNCT", 1, "punct", ())))
    old, proposal, lanes, source = _setup(text=text, words=words, predicate="scheduled", anchor="scheduled",
                                          subject="Lina", obj="2027-12-04", reverse=reverse)
    date_mention = next(item for item in proposal.mentions if item.mention_quote == "2027-12-04")
    evidence = BootstrapProposalEvidenceItemV3.create(span=date_mention.mention_span, quote=date_mention.mention_quote)
    literal = BootstrapProposalTypedLiteralV3.create(literal_type=literal_type, canonical_value=value, unit=None)
    object_value = BootstrapProposalLiteralObjectV3.create(value=literal)
    fields = {name: getattr(old, name) for name in type(old).model_fields if name not in {"schema_version", "kind", "fact_digest"}}
    fact = BootstrapProposalFactV3.create(**{**fields, "object": object_value,
                                              "polarity": polarity, "commitment": commitment})
    fields = {name: getattr(proposal, name) for name in type(proposal).model_fields if name not in {"schema_version", "proposal_digest"}}
    proposal = BootstrapNormalizedProposalV3.create(**{**fields, "operation_members": (fact,)})
    return fact, proposal, evidence, lanes, source


def test_iso_date_requires_and_replays_two_bound_source_lanes():
    fact, proposal, evidence, lanes, source = _literal_case()
    result = qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=evidence,
                                         lane_results=lanes, source=source)
    assert result is not None
    assert select_source_literal_date(fact=fact, proposal=proposal, lane_results=lanes, source=source) == result
    assert verify_source_literal_date(evidence=result, fact=fact, proposal=proposal, lane_results=lanes, source=source)
    assert decode_source_literal_date_evidence(encode_source_literal_date_evidence(result)) == result
    assert not verify_source_literal_date(evidence=result, fact=fact, proposal=proposal, lane_results=lanes[:1], source=source)
    assert not verify_source_literal_date(evidence=result, fact=fact, proposal=proposal, lane_results=lanes,
                                          source=source.model_copy(update={"semantic_text": source.semantic_text.replace("Lina", "Mina")}))


@pytest.mark.parametrize(("literal_type", "value"), [
    (ClaimValueType.TEXT, "2027-12-04"), (ClaimValueType.DATE, "2027-12-05"),
    (ClaimValueType.DATE, "2027-02-30"), (ClaimValueType.DATE, "20271204"),
    (ClaimValueType.DATE, "next Friday"),
])
def test_date_evidence_does_not_guess_or_coerce(literal_type, value):
    fact, proposal, evidence, lanes, source = _literal_case(literal_type=literal_type, value=value)
    assert qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=evidence,
                                       lane_results=lanes, source=source) is None


def test_date_evidence_rejects_reversed_source_roles():
    fact, proposal, evidence, lanes, source = _literal_case(reverse=True)
    assert qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=evidence,
                                       lane_results=lanes, source=source) is None


@pytest.mark.parametrize(("polarity", "commitment"), [("negative", "asserted"), ("positive", "reported"),
                                                       ("positive", "hypothetical")])
def test_date_evidence_rejects_nonasserted_scope(polarity, commitment):
    fact, proposal, evidence, lanes, source = _literal_case(polarity=polarity, commitment=commitment)
    assert qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=evidence,
                                       lane_results=lanes, source=source) is None


def test_date_evidence_rejects_substituted_quote():
    fact, proposal, evidence, lanes, source = _literal_case()
    forged = evidence.model_copy(update={"quote": "2027-12-05"})
    assert qualify_source_literal_date(fact=fact, proposal=proposal, literal_evidence=forged,
                                       lane_results=lanes, source=source) is None


def test_date_candidate_qualification_is_opt_in_and_keeps_the_date_source_mention(monkeypatch):
    from memorii.core.semantic_ingestion import detected_stanza_qualification as subject

    fact, normalized, _, lanes, source = _literal_case()
    request = SimpleNamespace(request_digest="a" * 64, segment=SimpleNamespace(segment_id=normalized.segment_id))
    material = SimpleNamespace(source=source,
        runtime_authority=SimpleNamespace(proposal_requests=(request,), payload_limit_authority=object()),
        linguistic_request=object(), predicate_request=object(), temporal_request=object())
    provider = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="person", mention_quote="Lina", mention_context_quote=source.semantic_text),
        ProviderMention(local_id="date", mention_quote="2027-12-04", mention_context_quote=source.semantic_text),
    ), facts=(ProviderFact(local_id="f", predicate_id="scheduled", subject_entity_ref="person",
        object=ProviderLiteralObject(literal_type="date", canonical_value="2027-12-04"),
        assertion_quote=source.semantic_text, predicate_anchor_quote="scheduled", polarity="positive",
        commitment="asserted"),), abstained=False)
    candidate = SimpleNamespace(proposal=provider)
    monkeypatch.setattr(subject, "BootstrapV3EvidenceProducer", lambda **_: SimpleNamespace(produce=lambda **_: lanes))
    monkeypatch.setattr(subject, "normalize_bootstrap_provider_proposal", lambda **_: normalized)
    arguments = dict(request=request, candidate=candidate, material=material,
        lanes=SimpleNamespace(stanza=object(), spacy=object(), predicate=object(), temporal=object()),
        resolve_quote=object(), projection_quote_verifier=object(), is_current=lambda: True)
    assert subject.assess_detected_stanza_candidates(**arguments).status == "rejected"
    result = subject.assess_detected_stanza_candidates(**arguments, allow_source_bound_iso_dates=True)
    assert result.status == "qualified" and result.proposal is not None
    assert result.proposal.facts[0].object.kind == "literal"
    assert {item.local_id for item in result.proposal.mentions} == {"person", "date"}


def test_date_selection_rejects_a_changed_component_or_base(monkeypatch):
    from memorii.core.semantic_ingestion import source_literal_date_overlay as subject

    selection = subject.SourceLiteralDateSelectionV1.create(base_selection_digest="a" * 64,
        component_fingerprint=subject.source_literal_date_component_fingerprint())
    selection.verify_base("a" * 64)
    with pytest.raises(ValueError, match="installed base or code"):
        selection.verify_base("b" * 64)
    monkeypatch.setattr(subject, "source_literal_date_component_fingerprint", lambda: "c" * 64)
    with pytest.raises(ValueError, match="installed base or code"):
        selection.verify_base("a" * 64)
