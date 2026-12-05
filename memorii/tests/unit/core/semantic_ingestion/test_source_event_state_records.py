"""Source event states are retained observations, not execution statuses."""

from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.contracts import (
    LanguageCandidate,
    LinguisticAnalysis,
    SegmentLanguageRouteSet,
    contract_digest,
)
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    BootstrapDetectedSegmentProof,
    PreparedSegmentV2,
    PreparedSourceV2,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_event_capability import (
    EventLanguagePack,
    SelectedSourceEventProposal,
    SourceEventCapabilitySelection,
    source_event_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_event_observation import EventStatePattern, SourceEventSelection
from memorii.core.semantic_ingestion.source_event_proposals import build_source_event_proposal
from memorii.core.semantic_ingestion.source_event_state_records import (
    build_source_observed_event_state,
    decode_source_observed_event_state,
    encode_source_observed_event_state,
    verify_source_observed_event_state,
)
from memorii.core.semantic_ingestion.source_event_state_rederivation import selected_proposal_supports_event_state
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from tests.unit.core.semantic_ingestion.test_bootstrap_detected_route import _generic_route
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup


def test_state_record_retains_exact_observation_and_marker_without_execution_state():
    text = "Lina finished Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("finished", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    marker = EventStatePattern(state="finished", marker_lemmas=("finished",), marker_pos=("VERB",),
                               on_event_head=True)
    source, bundle, selection = _fixture(text, words, state_patterns=(marker,))
    record = build_source_observed_event_state(source=source, bundle=bundle, selection=selection,
                                                operation_fence_digest="e" * 64)
    assert record is not None
    assert record.state.state == "finished" and record.state.marker.quote == "finished"
    assert record.observation.assertion.quote == text[:-1]
    assert record.operation_fence_digest == "e" * 64
    assert not hasattr(record, "execution_action_id") and not hasattr(record, "execution_status")
    encoded = encode_source_observed_event_state(record)
    assert decode_source_observed_event_state(encoded) == record
    with pytest.raises(ValueError):
        decode_source_observed_event_state(encoded + b" ")
    with pytest.raises(ValueError):
        encode_source_observed_event_state(record.model_copy(update={"operation_fence_digest": "d" * 64}))
    with pytest.raises(ValueError):
        encode_source_observed_event_state(record.model_copy(update={"event_coordinate": "d" * 64}))


def test_tense_alone_does_not_create_a_state_record():
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()),
             ("called", "VERB", -1, "root", (("Tense", "Past"),)),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    assert build_source_observed_event_state(source=source, bundle=bundle, selection=selection,
                                              operation_fence_digest="e" * 64) is None


def test_state_does_not_bypass_primary_or_three_failure_fallback():
    text = "Lina finished Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("finished", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    marker = EventStatePattern(state="finished", marker_lemmas=("finished",), marker_pos=("VERB",),
                               on_event_head=True)
    source, bundle, selection = _fixture(text, words, state_patterns=(marker,))
    candidate = build_source_event_proposal(source=source, bundle=bundle, selection=selection)
    assert candidate is not None
    selected = SelectedSourceEventProposal(selection=selection, bundle=bundle, candidate=candidate)
    fact, proposal, _, _ = _setup(predicate="finished", text=text, words=words, anchor="finished",
                                   subject="Lina", obj="Orion")
    assert selected_proposal_supports_event_state(proposals=(proposal,), candidate=selected)
    unavailable = proposal.model_copy(update={"status": "abstained", "operation_members": ()})
    assert not selected_proposal_supports_event_state(proposals=(unavailable,), candidate=selected)
    no_fact = proposal.model_copy(update={"operation_members": ()})
    assert not selected_proposal_supports_event_state(proposals=(no_fact,), candidate=selected)
    negative = fact.model_copy(update={"polarity": "negative"})
    denied = proposal.model_copy(update={"operation_members": (negative,)})
    assert not selected_proposal_supports_event_state(proposals=(denied,), candidate=selected)


def test_state_verification_rederives_source_and_enforces_fence(monkeypatch):
    text = "Lina finished Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("finished", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    marker = EventStatePattern(state="finished", marker_lemmas=("finished",), marker_pos=("VERB",),
                               on_event_head=True)
    legacy, old_bundle, old_selection = _fixture(text, words, state_patterns=(marker,))
    old = legacy.segment_language_routes.routes[0]
    generic = _generic_route(old, selection="a" * 64, detector="c" * 64, language="en")
    route = BootstrapDetectedSegmentLanguageRoute.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_language_route", schema_version=2,
        source_id=old.source_id, source_digest=old.source_digest, semantic_projection_id=old.semantic_projection_id,
        semantic_projection_digest=old.semantic_projection_digest, parent_projection_segment_id=old.parent_projection_segment_id,
        segment_id=old.segment_id, segment_text_artifact_id=old.segment_text_artifact_id,
        segment_text_artifact_digest=old.segment_text_artifact_digest,
        segment_text_content_digest=old.segment_text_content_digest, prepared_segment_index=0,
        unicode_scalar_start=old.unicode_scalar_start, unicode_scalar_end=old.unicode_scalar_end,
        utf8_byte_start=old.utf8_byte_start, utf8_byte_end=old.utf8_byte_end, raw_segment_digest=old.raw_segment_digest,
        profile_selection_digest="a" * 64, source_admission_evidence_digest="b" * 64,
        detector_fingerprint="c" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=150_000,
        candidates=(LanguageCandidate(language="en", probability_ppm=900_000, model_fingerprint="c" * 64),),
        selected_language="en", manifest_route=generic,
    )
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=route, raw_segment_bytes=text.encode(),
    )
    segment = PreparedSegmentV2.model_validate({**legacy.segments[0].model_dump(mode="python"), "language_route": generic})
    body = legacy.model_dump(mode="python", exclude={"preparation_fingerprint"})
    body.update(segments=(segment,), segment_language_routes=SegmentLanguageRouteSet.create(
        source_id=legacy.source_id, source_digest=legacy.source_digest, routes=(generic,)), segment_proofs=())
    source = PreparedSourceV2(**body, detected_proofs=(proof,),
        preparation_fingerprint=contract_digest(b"memorii.semantic-ingestion.prepared-source.v1", body))
    pack = EventLanguagePack(language="en", stanza=old_selection.stanza, spacy=old_selection.spacy)
    capability = SourceEventCapabilitySelection.create(base_selection_digest="a" * 64,
        component_fingerprint=source_event_component_fingerprint(), language_packs=(pack,))
    captures = []
    for name in ("stanza", "spacy"):
        old_analysis = getattr(old_bundle, name).analysis
        values = old_analysis.model_dump(mode="python", exclude={"analysis_digest"})
        analysis = LinguisticAnalysis.create(**{**values, "preparation_fingerprint": source.preparation_fingerprint,
                                                "segment_language_route_digest": route.route_digest})
        captures.append(RawSourceAnalysisV1.create(lane=name, selection_digest=capability.selection_digest,
                                                    analysis=analysis))
    bundle = RawAnalysisBundleV1.create(selection_digest=capability.selection_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, stanza=captures[0], spacy=captures[1])
    selection = SourceEventSelection.create(capability_digest=capability.selection_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, language_route_digest=route.route_digest, stanza=pack.stanza, spacy=pack.spacy)
    record = build_source_observed_event_state(source=source, bundle=bundle, selection=selection,
                                                operation_fence_digest="e" * 64)
    assert record is not None
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection = SimpleNamespace(selection_digest="a" * 64)
    lane = SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest=pack.stanza.analyzer_manifest_digest,
        analyzer_fingerprint=pack.stanza.analyzer_fingerprint),
        spacy_manifest=SimpleNamespace(manifest_digest=pack.spacy.analyzer_manifest_digest,
                                      analyzer_fingerprint=pack.spacy.analyzer_fingerprint))
    lanes._lanes = {"en": lane}
    monkeypatch.setattr(lanes, "for_route", lambda _route: lane)
    args = dict(record=record, source=source, expected_operation_fence_digest="e" * 64,
                capability=capability, lanes=lanes, rederived_bundle=bundle, is_current=lambda: True)
    assert verify_source_observed_event_state(**args)
    assert not verify_source_observed_event_state(**{**args, "expected_operation_fence_digest": "d" * 64})
    assert not verify_source_observed_event_state(**{**args, "rederived_bundle": old_bundle})
    assert not verify_source_observed_event_state(**{**args, "is_current": lambda: False})
    foreign = source.model_copy(update={"semantic_text": text.replace("Lina", "Mina")})
    assert not verify_source_observed_event_state(**{**args, "source": foreign})
