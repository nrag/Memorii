"""Selected event facts retain independent source and parser evidence."""
from types import SimpleNamespace

from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
from memorii.core.semantic_ingestion.source_event_observation import (
    SourceEventSelection,
    qualifies_source_event_relation,
)
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup


def test_event_fact_context_checks_parser_preimage_and_direction(monkeypatch):
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, _, old_selection = _fixture(text, words)
    fact, proposal, parser_lanes, normalized_source = _setup(
        predicate="actor", text=text, words=words, anchor="called", subject="called", obj="Lina")
    assert source == normalized_source
    capability = object.__new__(EnrolledSourceEventCapability)
    capability._selection = SimpleNamespace(selection_digest="f" * 64)
    capability._lanes = object()
    monkeypatch.setattr(EnrolledSourceEventCapability, "is_current", lambda _: True)
    raws = []
    policies = []
    for lane, old_policy in zip(parser_lanes, (old_selection.stanza, old_selection.spacy), strict=True):
        analysis = lane.lane_payload.analysis
        values = analysis.model_dump(mode="python", exclude={"analysis_digest", "clauses", "status", "diagnostics"})
        raw_analysis = LinguisticAnalysis.create(**values, clauses=(), status="complete", diagnostics=())
        raws.append(RawSourceAnalysisV1.create(lane=lane.lane, selection_digest="f" * 64, analysis=raw_analysis))
        policies.append(old_policy.model_copy(update={"analyzer_manifest_digest": analysis.analyzer_manifest_digest,
                                                       "analyzer_fingerprint": analysis.analyzer_fingerprint}))
    selection = SourceEventSelection.create(
        **old_selection.model_dump(mode="python", exclude={"schema_version", "selection_digest", "stanza", "spacy"}),
        stanza=policies[0], spacy=policies[1])
    bundle = RawAnalysisBundleV1.create(selection_digest="f" * 64, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, stanza=raws[0], spacy=raws[1])
    context = SourceEventFactContextV1(capability=capability, selection=selection, bundle=bundle)
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_event_fact_context.verify_source_event_fact_record",
        lambda *, fact, proposal, source, rederived_bundle, **_kwargs: qualifies_source_event_relation(
            fact=fact, proposal=proposal, source=source, bundle=rederived_bundle, selection=selection))
    lanes = (*parser_lanes, SimpleNamespace(segment_id=proposal.segment_id, lane="predicate_event_detection"),
             SimpleNamespace(segment_id=proposal.segment_id, lane="temporal_resolution"))
    assert context.qualify(fact=fact, proposal=proposal, lane_results=lanes, source=source) is not None
    reverse, reversed_proposal, _, _ = _setup(predicate="actor", text=text, words=words, anchor="called",
                                               subject="called", obj="Lina", reverse=True)
    assert context.qualify(fact=reverse, proposal=reversed_proposal, lane_results=lanes, source=source) is None
    assert context.qualify(fact=fact, proposal=proposal, lane_results=lanes[:-1], source=source) is None
    assert context.qualify(fact=fact, proposal=proposal, lane_results=(*lanes, lanes[0]), source=source) is None


def test_selected_stage_carries_only_requalified_event_operations(monkeypatch):
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_event_fact_publication import SourceEventFactOverlayV1
    from memorii.core.semantic_ingestion.source_event_normalization_overlay import SourceEventNormalizationOverlayV1
    from memorii.core.semantic_ingestion.source_normalization_stage import (
        BootstrapV3SourceNormalizationStage,
        build_selected_source_event_fact_overlay,
    )
    from tests.unit.core.semantic_ingestion.test_source_clause_evidence import _case

    values = _case()
    capability = object.__new__(EnrolledSourceEventCapability)
    capability._selection = SimpleNamespace(selection_digest="f" * 64)
    monkeypatch.setattr(EnrolledSourceEventCapability, "is_current", lambda _: True)
    selection = SimpleNamespace(segment_id=values["proposal"].segment_id)
    context = SourceEventFactContextV1(capability=capability, selection=selection, bundle=values["bundle"])
    record = SimpleNamespace(proposal_digest=values["proposal"].proposal_digest,
                             fact_digest=values["fact"].fact_digest)
    monkeypatch.setattr(SourceEventFactContextV1, "qualify", lambda *args, **kwargs: record)
    core = SimpleNamespace(proposal_payload=SimpleNamespace(normalized_proposals=(values["proposal"],)),
                           lane_results=values["lane_results"])
    request = SimpleNamespace(normalization_request_core=core)
    source = values["source"]
    inputs = SimpleNamespace(prepared_source=source, operation_fence_binding=SimpleNamespace(binding_digest="a" * 64),
        source_authority_evidence=object(), source_interval_evidence=None, policy_bundle=object(),
        planning_policy_authority=object())
    operation = SimpleNamespace(operation_member=values["fact"], normalized_proposal=values["proposal"],
                                planning_construction_authority=object())
    captured = []
    monkeypatch.setattr(BootstrapV3SourceNormalizationStage, "build_request", staticmethod(lambda _: request))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage._native_reduction_inputs",
                        lambda **kwargs: captured.append(kwargs) or (operation,))
    monkeypatch.setattr(NominalPlanningContextV1, "create", lambda **kwargs: kwargs)
    monkeypatch.setattr(SourceEventNormalizationOverlayV1, "create", lambda **kwargs: SimpleNamespace(**kwargs))
    monkeypatch.setattr(SourceEventFactOverlayV1, "create", lambda **kwargs: SimpleNamespace(**kwargs))
    result, overlay = build_selected_source_event_fact_overlay(inputs, capability=capability,
                                                                contexts={selection.segment_id: context})
    assert result is request and overlay.evidence.records == (record,)
    assert captured[0]["selected_event_fact_records"][(record.proposal_digest, record.fact_digest)] == record
    assert overlay.selected_operation_inputs == (operation,)
    assert build_selected_source_event_fact_overlay(inputs, capability=capability, contexts={}) == (request, None)
