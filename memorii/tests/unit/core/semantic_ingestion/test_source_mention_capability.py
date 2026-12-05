"""Standalone mention capture remains bound to the selected runtime."""

from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_mention_capability import (
    EnrolledSourceMentionCapability,
    SourceMentionCapabilitySelection,
    source_mention_component_fingerprint,
)
from tests.unit.core.semantic_ingestion.test_source_mention_observation import _named_fixture


def test_capture_uses_selected_lanes_and_rechecks_current_authority(monkeypatch):
    source, raw_bundle, mention_selection = _named_fixture()
    base = SimpleNamespace(selection_digest="a" * 64)
    lane = SimpleNamespace(
        stanza_manifest=SimpleNamespace(manifest_digest=mention_selection.stanza_manifest_digest,
                                        analyzer_fingerprint=mention_selection.stanza_fingerprint),
        spacy_manifest=SimpleNamespace(manifest_digest=mention_selection.spacy_manifest_digest,
                                       analyzer_fingerprint=mention_selection.spacy_fingerprint),
    )
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection, lanes._lanes = base, {"en": lane}
    monkeypatch.setattr(lanes, "for_route", lambda _: lane)
    checks = []
    monkeypatch.setattr(lanes, "require_named_entity_pipelines", lambda **kwargs: checks.append(kwargs))
    for name in ("stanza", "spacy"):
        analysis = getattr(raw_bundle, name).analysis
        monkeypatch.setattr(lanes, f"{name}_with_raw", lambda _request, *, selection_digest, name=name, analysis=analysis:
                            (analysis, RawSourceAnalysisV1.create(lane=name, selection_digest=selection_digest,
                                                                  analysis=analysis)))
    selection = SourceMentionCapabilitySelection.create(
        base_selection_digest=base.selection_digest, component_fingerprint=source_mention_component_fingerprint(),
    )
    current = [True]
    capability = EnrolledSourceMentionCapability(lanes=lanes, selection=selection, is_current=lambda: current[0])
    assert capability.base_lanes is lanes and capability.selection == selection and capability.is_current()
    route = BootstrapDetectedSegmentLanguageRoute.model_construct(
        selected_language="en", route_digest=mention_selection.language_route_digest,
    )
    request = SimpleNamespace(segment=SimpleNamespace(
        source_id=source.source_id, source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=mention_selection.segment_id, bootstrap_projection=SimpleNamespace(bootstrap_route=route),
    ))
    material = SimpleNamespace(source=source, runtime_authority=SimpleNamespace(proposal_requests=(request,)),
                               linguistic_request=lambda *_: object())
    captured = capability.capture(request=request, material=material)
    assert captured is not None
    assert len(checks) == 1
    selected, bundle, result = captured
    assert selected.capability_digest == selection.selection_digest == bundle.selection_digest
    assert [item.quote for item in result.observations] == ["Lina", "Vega"]

    def unavailable(**_):
        raise LinguisticAdapterUnavailable("NER is disabled")

    monkeypatch.setattr(lanes, "require_named_entity_pipelines", unavailable)
    with pytest.raises(LinguisticAdapterUnavailable, match="NER is disabled"):
        capability.capture(request=request, material=material)
    current[0] = False
    assert not capability.is_current()
    assert capability.capture(request=request, material=material) is None
    with pytest.raises(ValueError, match="unavailable"):
        EnrolledSourceMentionCapability(lanes=lanes, selection=selection, is_current=lambda: False)


def test_capability_rejects_different_base_or_component():
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection = SimpleNamespace(selection_digest="a" * 64)
    for base, component in (("b" * 64, source_mention_component_fingerprint()), ("a" * 64, "0" * 64)):
        selection = SourceMentionCapabilitySelection.create(base_selection_digest=base, component_fingerprint=component)
        with pytest.raises(ValueError, match="base and code"):
            selection.verify_inputs(lanes=lanes)
