"""Opt-in recovery and stage prequalify exact evidence without publication."""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_evidence import BootstrapV3EvidenceProducer
from memorii.core.semantic_ingestion.contracts import (
    LinguisticAnalysis,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.detected_stanza_qualification import assess_detected_stanza_candidates
from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_normalization_stage import qualify_selected_nominal_stage
from tests.unit.core.semantic_ingestion.test_relational_noun_qualification import _case
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup


def _fixture(*, reverse=False, negative=False):
    text = "The curator of Meridian is not Lina" if negative else "The curator of Meridian is Lina"
    if negative:
        words = (("The", "DET", 1, "det", ()), ("curator", "NOUN", 6, "nsubj", ()),
                 ("of", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()),
                 ("is", "AUX", 6, "cop", ()), ("not", "PART", 6, "advmod", ()),
                 ("Lina", "PROPN", -1, "root", ()))
    else:
        words = (("The", "DET", 1, "det", ()), ("curator", "NOUN", 5, "nsubj", ()),
                 ("of", "ADP", 3, "case", ()), ("Meridian", "PROPN", 1, "nmod", ()),
                 ("is", "AUX", 5, "cop", ()), ("Lina", "PROPN", -1, "root", ()))
    fact, proposal, lanes, source = _setup(predicate="curator", text=text, words=words, anchor="curator",
                                           subject="Meridian", obj="Lina", reverse=reverse)
    test_policy, _, _ = _case(text, words, "curator", "Meridian", "Lina")
    raw_values = []
    for lane in lanes:
        literal = lane.lane_payload.analysis
        fields = {name: getattr(literal, name) for name in type(literal).model_fields
                  if name not in {"analysis_digest", "clauses", "status", "diagnostics"}}
        raw = LinguisticAnalysis.create(**fields, clauses=(), status="complete", diagnostics=())
        raw_values.append(RawSourceAnalysisV1.create(lane=lane.lane, selection_digest="f" * 64, analysis=raw))
    bundle = RawAnalysisBundleV1.create(selection_digest="f" * 64, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, stanza=raw_values[0], spacy=raw_values[1])
    a, b = (raw.analysis for raw in raw_values)
    policy = replace(test_policy, stanza=replace(test_policy.stanza, analyzer_manifest_digest=a.analyzer_manifest_digest,
                                                analyzer_fingerprint=a.analyzer_fingerprint),
                     spacy=replace(test_policy.spacy, analyzer_manifest_digest=b.analyzer_manifest_digest,
                                   analyzer_fingerprint=b.analyzer_fingerprint))
    enrollment = object.__new__(EnrolledNominalCapability)
    enrollment.selection = SimpleNamespace(selection_digest="f" * 64,
                                            language_packs=(SimpleNamespace(language="en", relational_noun=object()),))
    enrollment.relational_policy = lambda **kwargs: policy
    context = NominalQualificationContext(enrollment, bundle, "en", "en")
    return text, fact, proposal, lanes, source, context


@pytest.mark.parametrize(("reverse", "negative", "expected"), [(False, False, "qualified"),
                                                                  (True, False, "rejected"),
                                                                  (False, True, "rejected")])
def test_selected_recovery_and_stage_prequalification(monkeypatch, reverse, negative, expected):
    text, fact, proposal, lanes, source, context = _fixture(reverse=reverse, negative=negative)
    source_mentions = (ProviderMention(local_id="a", mention_quote="Meridian", mention_context_quote=text),
                       ProviderMention(local_id="b", mention_quote="Lina", mention_context_quote=text))
    provider = ProviderSemanticProposal(mentions=source_mentions, facts=(ProviderFact(
        local_id="candidate", predicate_id="curator", subject_entity_ref="b" if reverse else "a",
        object=ProviderEntityObject(entity_ref="a" if reverse else "b"), assertion_quote=text,
        predicate_anchor_quote="curator", polarity="positive", commitment="asserted",
    ),), abstained=False)
    monkeypatch.setattr(BootstrapV3EvidenceProducer, "produce", lambda self, **kwargs: lanes)
    monkeypatch.setattr("memorii.core.semantic_ingestion.detected_stanza_qualification.normalize_bootstrap_provider_proposal",
                        lambda **kwargs: proposal)
    request = SimpleNamespace(request_digest="a" * 64, segment=SimpleNamespace(segment_id=proposal.segment_id))
    material = SimpleNamespace(runtime_authority=SimpleNamespace(proposal_requests=(request,), payload_limit_authority=object()),
                               linguistic_request=object(), predicate_request=object(), temporal_request=object(), source=source)
    fake_lanes = SimpleNamespace(stanza=object(), spacy=object(), predicate=object(), temporal=object())
    args = dict(request=request, candidate=SimpleNamespace(proposal=provider), material=material, lanes=fake_lanes,
                resolve_quote=object(), projection_quote_verifier=object(), is_current=lambda: True)
    assert assess_detected_stanza_candidates(**args).status == "unavailable"
    result = assess_detected_stanza_candidates(**args, nominal_context=context)
    assert result.status == expected
    assert bool(result.nominal_records) == (expected == "qualified")
    core = SimpleNamespace(lane_results=lanes, proposal_payload=SimpleNamespace(
        bootstrap_analysis_provenances=(SimpleNamespace(segment_id=proposal.segment_id),), normalized_proposals=(proposal,),
    ))
    records = qualify_selected_nominal_stage(core=core, source=source, contexts={proposal.segment_id: context})
    assert bool(records) == (expected == "qualified")


def test_selected_recovery_with_partial_raw_lane_is_unavailable(monkeypatch):
    _, _, proposal, lanes, source, context = _fixture()
    raw = context.bundle.stanza
    analysis = raw.analysis
    values = {name: getattr(analysis, name) for name in type(analysis).model_fields if name != "analysis_digest"}
    incomplete = LinguisticAnalysis.create(**{**values, "status": "partial", "diagnostics": ("analyzer_failed",)})
    bad_raw = RawSourceAnalysisV1.create(lane="stanza", selection_digest=context.bundle.selection_digest, analysis=incomplete)
    bad_bundle = RawAnalysisBundleV1.create(selection_digest=context.bundle.selection_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, stanza=bad_raw, spacy=context.bundle.spacy)
    bad = replace(context, bundle=bad_bundle)
    assert not bad.is_available(lane_results=lanes, source=source, segment_id=proposal.segment_id)
    foreign_language = replace(context, source_language="es")
    assert not foreign_language.is_available(lane_results=lanes, source=source, segment_id=proposal.segment_id)


@pytest.mark.parametrize(("reverse", "negative", "qualifies"), [(False, False, True), (True, False, False),
                                                                  (False, True, False)])
def test_native_planning_gate_uses_only_selected_verified_nominal_evidence(reverse, negative, qualifies):
    from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template
    from memorii.core.semantic_ingestion.source_normalization_stage import (
        _planning_construction_authority_for_operation,
    )

    _, fact, proposal, lanes, source, context = _fixture(reverse=reverse, negative=negative)
    core = SimpleNamespace(proposal_payload=SimpleNamespace(normalized_proposals=(proposal,)), lane_results=lanes)
    class PastGate(Exception):
        pass
    class Trust:
        def rule_for(self, predicate):
            raise PastGate
    kwargs = dict(core=core, operation_id="1" * 64, operation_execution_id="2" * 64, member=fact,
        segment_id=proposal.segment_id, dependency_group_id="3" * 64, prepared_source=source,
        source_authority_evidence=object(), source_interval_evidence=None, policy_bundle=SimpleNamespace(trust_policy=Trust()),
        planning_policy_authority=SimpleNamespace(predicate_state_rules=(source_attributed_open_predicate_template(),)))
    assert _planning_construction_authority_for_operation(**kwargs) is None
    if qualifies:
        with pytest.raises(PastGate):
            _planning_construction_authority_for_operation(**kwargs, selected_nominal_contexts={proposal.segment_id: context})
    else:
        assert _planning_construction_authority_for_operation(**kwargs,
            selected_nominal_contexts={proposal.segment_id: context}) is None


def test_stage_forwards_only_explicit_selected_publication(monkeypatch):
    from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationResultV3
    from memorii.core.semantic_ingestion.nominal_overlay_atomic import NominalNormalizationPublicationV1
    from memorii.core.semantic_ingestion.source_normalization_stage import BootstrapV3SourceNormalizationStage

    _, _, _, _, _, context = _fixture()
    context.enrollment._lanes = object()
    request, overlay, publication = object(), object(), object()
    expected = BootstrapSourceNormalizationResultV3.model_construct()
    calls = []
    class Publisher:
        def normalize(self, request, **kwargs):
            calls.append((request, kwargs))
            return expected
    monkeypatch.setattr(BootstrapV3SourceNormalizationStage, "build_request", staticmethod(lambda inputs: request))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage.build_selected_nominal_overlay",
                        lambda *args, **kwargs: (request, overlay))
    monkeypatch.setattr(NominalNormalizationPublicationV1, "for_request", classmethod(lambda cls, **kwargs: publication))
    stage = BootstrapV3SourceNormalizationStage(publisher=Publisher())
    assert stage.normalize(object()) is expected
    assert calls[-1] == (request, {})
    assert stage.normalize(object(), nominal_capability=context.enrollment, nominal_contexts={}) is expected
    assert calls[-1] == (request, {"nominal_publication": publication})
    with pytest.raises(ValueError, match="requires selected capability"):
        stage.normalize(object(), nominal_capability=context.enrollment)
