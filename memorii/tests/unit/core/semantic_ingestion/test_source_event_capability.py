"""Explicit event capability enrollment preserves source and analyzer identity."""

from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_event_capability import (
    EnrolledSourceEventCapability,
    EventLanguagePack,
    SourceEventCapabilitySelection,
    source_event_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def test_enrolled_event_capability_uses_selected_lanes_and_exact_source(monkeypatch):
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, raw_bundle, policy = _fixture(text, words)
    base = SimpleNamespace(selection_digest="a" * 64)
    lane = SimpleNamespace(stanza_manifest=SimpleNamespace(
        manifest_digest=policy.stanza.analyzer_manifest_digest, analyzer_fingerprint=policy.stanza.analyzer_fingerprint),
        spacy_manifest=SimpleNamespace(manifest_digest=policy.spacy.analyzer_manifest_digest,
                                       analyzer_fingerprint=policy.spacy.analyzer_fingerprint))
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection, lanes._lanes = base, {"en": lane}
    monkeypatch.setattr(lanes, "for_route", lambda _: lane)
    for name in ("stanza", "spacy"):
        analysis = getattr(raw_bundle, name).analysis
        monkeypatch.setattr(lanes, f"{name}_with_raw", lambda _request, *, selection_digest, name=name, analysis=analysis:
                            (analysis, RawSourceAnalysisV1.create(lane=name, selection_digest=selection_digest,
                                                                  analysis=analysis)))
    selected = SourceEventCapabilitySelection.create(
        base_selection_digest=base.selection_digest, component_fingerprint=source_event_component_fingerprint(),
        language_packs=(EventLanguagePack(language="en", stanza=policy.stanza, spacy=policy.spacy),),
    )
    current = [True]
    capability = EnrolledSourceEventCapability(lanes=lanes, selection=selected, is_current=lambda: current[0])
    route = BootstrapDetectedSegmentLanguageRoute.model_construct(
        selected_language="en", route_digest=policy.language_route_digest,
    )
    request = SimpleNamespace(segment=SimpleNamespace(
        source_id=source.source_id, source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=policy.segment_id, bootstrap_projection=SimpleNamespace(bootstrap_route=route),
    ))
    material = SimpleNamespace(source=source, runtime_authority=SimpleNamespace(proposal_requests=(request,)),
                               linguistic_request=lambda *_: object())
    result = capability.propose(request=request, material=material)
    assert result is not None
    assert result.candidate.observation.event.quote == "called"
    assert {fact.predicate_id for fact in result.candidate.proposal.facts} == {"actor", "target"}
    assert not result.candidate.proposal.action_states
    current[0] = False
    assert capability.propose(request=request, material=material) is None
    with pytest.raises(ValueError, match="unavailable"):
        EnrolledSourceEventCapability(lanes=lanes, selection=selected, is_current=lambda: False)


def test_selected_event_capability_rejects_altered_component_or_analyzer():
    _source, _bundle, policy = _fixture(
        "Lina called Vega.",
        (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
         ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ())),
    )
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection = SimpleNamespace(selection_digest="a" * 64)
    lanes._lanes = {"en": SimpleNamespace(stanza_manifest=SimpleNamespace(
        manifest_digest="0" * 64, analyzer_fingerprint=policy.stanza.analyzer_fingerprint),
        spacy_manifest=SimpleNamespace(manifest_digest=policy.spacy.analyzer_manifest_digest,
                                       analyzer_fingerprint=policy.spacy.analyzer_fingerprint))}
    pack = EventLanguagePack(language="en", stanza=policy.stanza, spacy=policy.spacy)
    selected = SourceEventCapabilitySelection.create(
        base_selection_digest="a" * 64, component_fingerprint=source_event_component_fingerprint(),
        language_packs=(pack,),
    )
    with pytest.raises(ValueError, match="analyzer identities"):
        selected.verify_inputs(lanes=lanes)
    invalid_code = SourceEventCapabilitySelection.create(
        base_selection_digest="a" * 64, component_fingerprint="0" * 64, language_packs=(pack,),
    )
    with pytest.raises(ValueError, match="base and code"):
        invalid_code.verify_inputs(lanes=lanes)
