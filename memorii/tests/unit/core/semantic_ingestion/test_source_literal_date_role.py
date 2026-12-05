"""Language-pack temporal roles require two complete source-bound parses."""
from __future__ import annotations

import pytest
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    LinguisticAnalysis,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_literal_clause_analysis import build_source_literal_clauses
from memorii.core.semantic_ingestion.source_literal_date_role import (
    SourceDateRoleLanePolicyV1,
    SourceDateRolePackV1,
    SourceLiteralDateSelectionV2,
    decode_source_literal_date_role,
    encode_source_literal_date_role,
    qualify_source_literal_date_role,
    verify_source_literal_date_role,
)
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _POLICY, _analysis
from tests.unit.core.semantic_ingestion.test_source_literal_date_evidence import _literal_case


def _case(*, first_date_role="obl:unmarked", second_date_role="npadvmod", polarity="positive", commitment="asserted",
          conditional=False, negative_marker=False):
    fact, proposal, literal, old_lanes, source = _literal_case(polarity=polarity, commitment=commitment,
                                                               conditional=conditional, negative_marker=negative_marker)
    text = source.semantic_text
    first_words = (("Lina", "PROPN", 1, "nsubj", ()), ("scheduled", "VERB", -1, "root", ()),
        ("2027", "NUM", 1, first_date_role, ()), ("-", "SYM", 4, "case", ()),
        ("12", "NUM", 2, "nmod", ()), ("-", "SYM", 6, "case", ()),
        ("04", "NUM", 4, "nmod", ()), (".", "PUNCT", 1, "punct", ()))
    second_words = (("Lina", "PROPN", 1, "nsubj", ()), ("scheduled", "VERB", -1, "root", ()),
        ("2027", "NUM", 1, second_date_role, ()), ("-", "SYM", 2, "punct", ()),
        ("12", "NUM", 2, "prep", ()), ("-", "PUNCT", 6, "punct", ()),
        ("04", "NUM", 4, "prep", ()), (".", "PUNCT", 1, "punct", ()))
    if conditional:
        prefix = (("If", "SCONJ", 2, "mark", ()),)
        def shifted(words):
            return prefix + tuple((surface, upos, head + 1 if head >= 0 else -1, relation, features)
                                  for surface, upos, head, relation, features in words)
        first_words, second_words = shifted(first_words), shifted(second_words)
    if negative_marker:
        def negative(words):
            shifted = tuple((surface, upos, head + 1 if head >= 1 else head, relation, features)
                            for surface, upos, head, relation, features in words)
            return shifted[:1] + (("never", "ADV", 2, "advmod", ()),) + shifted[1:]
        first_words, second_words = negative(first_words), negative(second_words)
    first, context = _analysis(text, first_words)
    second, _ = _analysis(text, second_words)
    values = {name: getattr(second, name) for name in type(second).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**values,
        "analyzer_manifest_digest": old_lanes[1].lane_payload.analysis.analyzer_manifest_digest,
        "analyzer_fingerprint": old_lanes[1].lane_payload.analysis.analyzer_fingerprint})
    selected = MentionAnalyzerSelection.create(capability_digest="f" * 64, source_id=proposal.source_id,
        source_digest=proposal.source_digest, preparation_fingerprint=proposal.preparation_fingerprint,
        segment_id=proposal.segment_id, language_route_digest=proposal.bootstrap_analysis_provenance.bootstrap_route_digest,
        stanza_manifest_digest=first.analyzer_manifest_digest, stanza_fingerprint=first.analyzer_fingerprint,
        spacy_manifest_digest=second.analyzer_manifest_digest, spacy_fingerprint=second.analyzer_fingerprint)
    raw = tuple(RawSourceAnalysisV1.create(lane=name, selection_digest=selected.capability_digest, analysis=analysis)
                for name, analysis in (("stanza", first), ("spacy", second)))
    bundle = RawAnalysisBundleV1.create(selection_digest=selected.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, stanza=raw[0], spacy=raw[1])
    lanes = []
    for index, (analysis, payload_type) in enumerate(((first, BootstrapStanzaLanePayloadV3),
                                                       (second, BootstrapSpacyLanePayloadV3))):
        literal_analysis = build_source_literal_clauses(analysis=analysis, context=context, source_text=text, policy=_POLICY)
        payload = payload_type.create(analyzer_fingerprint=analysis.analyzer_fingerprint, analysis=literal_analysis)
        old = old_lanes[index]
        values = {name: getattr(old, name) for name in type(old).model_fields
                  if name not in {"schema_version", "result_digest", "lane_payload", "payload_digest"}}
        lanes.append(BootstrapAnalysisLaneResultV3.create(**values, lane_payload=payload, payload_digest=payload.payload_digest))
    shared = dict(subject_dependencies=("nsubj",), forbidden_lemmas=("if", "never", "no", "not"),
        forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")), terminal_punctuation=(".",))
    pack = SourceDateRolePackV1.create(language="en", stanza=SourceDateRoleLanePolicyV1(
        date_dependencies=("obl:unmarked",), subtree_dependencies=("case", "nmod"),
        allowed_dependencies=("advmod", "case", "mark", "nmod", "nsubj", "obl:unmarked", "punct", "root"), **shared),
        spacy=SourceDateRoleLanePolicyV1(date_dependencies=("npadvmod",), subtree_dependencies=("prep", "punct"),
        allowed_dependencies=("advmod", "mark", "npadvmod", "nsubj", "prep", "punct", "root"), **shared))
    return dict(fact=fact, proposal=proposal, literal_evidence=literal, lane_results=tuple(lanes),
                source=source, selection=selected, bundle=bundle, pack=pack)


def test_pack_agrees_on_exact_date_span_despite_different_parser_dependencies():
    arguments = _case()
    result = qualify_source_literal_date_role(**arguments)
    assert result is not None and result.literal_evidence.quote == "2027-12-04"
    assert result.pack_digest == arguments["pack"].pack_digest
    assert decode_source_literal_date_role(encode_source_literal_date_role(result)) == result
    assert verify_source_literal_date_role(evidence=result, **{key: value for key, value in arguments.items()
                                                                if key != "literal_evidence"})
    assert not verify_source_literal_date_role(evidence=result, **{**{key: value for key, value in arguments.items()
        if key != "literal_evidence"}, "lane_results": arguments["lane_results"][:1]})


def test_pack_withholds_wrong_role_missing_analyzer_and_nonasserted_facts():
    assert qualify_source_literal_date_role(**_case(first_date_role="nsubj")) is None
    arguments = _case()
    assert qualify_source_literal_date_role(**{**arguments, "lane_results": arguments["lane_results"][:1]}) is None
    assert qualify_source_literal_date_role(**_case(polarity="negative")) is None
    assert qualify_source_literal_date_role(**_case(commitment="hypothetical")) is None
    assert qualify_source_literal_date_role(**_case(conditional=True)) is None
    assert qualify_source_literal_date_role(**_case(negative_marker=True)) is None


def test_pack_rejects_incomplete_raw_analysis_and_changed_source():
    arguments = _case()
    broken = arguments["bundle"].model_copy(update={"stanza": arguments["bundle"].stanza.model_copy(update={
        "analysis": arguments["bundle"].stanza.analysis.model_copy(update={"status": "partial"})})})
    assert qualify_source_literal_date_role(**{**arguments, "bundle": broken}) is None
    changed = arguments["source"].model_copy(update={"semantic_text": arguments["source"].semantic_text.replace("Lina", "Mina")})
    assert qualify_source_literal_date_role(**{**arguments, "source": changed}) is None


def test_selected_date_recovery_qualifies_raw_roles_even_when_literal_lanes_are_partial(monkeypatch):
    from types import SimpleNamespace

    from memorii.core.semantic_ingestion import detected_stanza_qualification as subject
    from memorii.core.semantic_ingestion.contracts import (
        ProviderFact,
        ProviderLiteralObject,
        ProviderMention,
        ProviderSemanticProposal,
    )
    from memorii.core.semantic_ingestion.source_literal_date_role_capability import SourceDateRoleContextV2

    case = _case()
    normalized, source, lanes = case["proposal"], case["source"], case["lane_results"]
    assert any(row.lane_payload.analysis.status == "partial" for row in lanes)
    request = SimpleNamespace(request_digest="a" * 64, segment=SimpleNamespace(segment_id=normalized.segment_id))
    material = SimpleNamespace(source=source,
        runtime_authority=SimpleNamespace(proposal_requests=(request,), payload_limit_authority=object()),
        linguistic_request=object(), predicate_request=object(), temporal_request=object())
    proposal = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="person", mention_quote="Lina", mention_context_quote=source.semantic_text),
        ProviderMention(local_id="date", mention_quote="2027-12-04", mention_context_quote=source.semantic_text),
    ), facts=(ProviderFact(local_id="f", predicate_id="scheduled", subject_entity_ref="person",
        object=ProviderLiteralObject(literal_type="date", canonical_value="2027-12-04"),
        assertion_quote=source.semantic_text, predicate_anchor_quote="scheduled", polarity="positive",
        commitment="asserted"),), abstained=False)
    monkeypatch.setattr(subject, "BootstrapV3EvidenceProducer", lambda **_: SimpleNamespace(produce=lambda **_: lanes))
    monkeypatch.setattr(subject, "normalize_bootstrap_provider_proposal", lambda **_: normalized)
    arguments = dict(request=request, candidate=SimpleNamespace(proposal=proposal), material=material,
        lanes=SimpleNamespace(stanza=object(), spacy=object(), predicate=object(), temporal=object()),
        resolve_quote=object(), projection_quote_verifier=object(), is_current=lambda: True,
        allow_source_bound_iso_dates=True)
    assert subject.assess_detected_stanza_candidates(**arguments).status == "unavailable"
    context = SourceDateRoleContextV2(selection=case["selection"], bundle=case["bundle"], pack=case["pack"])
    qualified = subject.assess_detected_stanza_candidates(**arguments, date_role_context=context)
    assert qualified.status == "qualified" and qualified.proposal == proposal
    broken = SourceDateRoleContextV2(selection=case["selection"],
        bundle=case["bundle"].model_copy(update={"stanza": case["bundle"].stanza.model_copy(update={
            "analysis": case["bundle"].stanza.analysis.model_copy(update={"status": "partial"})})}), pack=case["pack"])
    assert subject.assess_detected_stanza_candidates(**arguments, date_role_context=broken).status == "rejected"


def test_v2_selection_is_explicit_and_pack_scope_cannot_admit_questions_or_missing_negation():
    from memorii.core.semantic_ingestion.source_literal_date_overlay import source_literal_date_component_fingerprint

    pack = _case()["pack"]
    selection = SourceLiteralDateSelectionV2.create(base_selection_digest="a" * 64,
        component_fingerprint=source_literal_date_component_fingerprint(), language_packs=(pack,))
    selection.verify_base("a" * 64)
    with pytest.raises(ValueError):
        selection.verify_base("b" * 64)
    values = pack.stanza.model_dump(mode="python")
    with pytest.raises(ValueError, match="questions or quotes"):
        SourceDateRoleLanePolicyV1(**{**values, "terminal_punctuation": ("?",)})
    with pytest.raises(ValueError, match="conditional and negative"):
        SourceDateRoleLanePolicyV1(**{**values, "forbidden_features": (("Mood", "Cnd"),)})
