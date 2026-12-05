"""Rederivation compares analyzer results with retained payload bodies."""

from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion import (
    source_literal_date_rederivation,
    source_literal_date_role_rederivation,
    source_normalization_stage,
)
from memorii.core.semantic_ingestion.source_literal_analyzer_replay import retained_literal_analyzer_analyses
from tests.unit.core.semantic_ingestion.test_source_literal_date_role import _case


@pytest.mark.parametrize("version", (1, 2))
def test_date_rederiver_joins_analysis_bodies_and_rejects_changed_lane(monkeypatch, version):
    case = _case()
    rows = case["lane_results"]
    expected = retained_literal_analyzer_analyses(rows)
    segment_id = case["proposal"].segment_id
    assert expected[(segment_id, "stanza")] == rows[0].lane_payload.analysis
    assert expected[(segment_id, "spacy")] == rows[1].lane_payload.analysis
    source = case["source"]
    request = SimpleNamespace(normalization_request_core=SimpleNamespace(lane_results=rows))
    selected = SimpleNamespace(verify_base=lambda _digest: None)
    current = {"stanza": expected[(segment_id, "stanza")], "spacy": expected[(segment_id, "spacy")]}
    lanes = SimpleNamespace(selection=SimpleNamespace(selection_digest="a" * 64),
                            stanza=lambda _: current["stanza"], spacy=lambda _: current["spacy"])
    segment = SimpleNamespace(segment=SimpleNamespace(segment_id=segment_id))
    material = SimpleNamespace(source=source, runtime_authority=SimpleNamespace(proposal_requests=(segment,)),
                               linguistic_request=lambda _segment, name: name)
    overlay = SimpleNamespace(selection=selected, planning_context=object(),
                              records=(SimpleNamespace(segment_id=segment_id),))

    if version == 1:
        module = source_literal_date_rederivation
        rederiver = object.__new__(module.InstalledSourceLiteralDateRederiver)
        rederiver._lanes, rederiver._selection, rederiver._is_current = lanes, selected, lambda: True
        monkeypatch.setattr(source_normalization_stage, "build_selected_literal_date_overlay", lambda *_a, **_k: (request, overlay))
    else:
        module = source_literal_date_role_rederivation
        rederiver = object.__new__(module.InstalledSourceLiteralDateRoleRederiverV2)
        rederiver._capability = SimpleNamespace(selection=selected, lanes=lanes, is_current=lambda: True,
                                               capture=lambda **_: object())
        monkeypatch.setattr(source_normalization_stage, "build_selected_literal_date_role_overlay", lambda *_a, **_k: (request, overlay))
    rederiver._authenticate = lambda *_a: True
    rederiver._materialize = lambda _source: material
    monkeypatch.setattr(module, "reconstruct_nominal_normalization_inputs", lambda **_: object())
    assert rederiver(source=source, request=request, proposed_overlay=overlay, retained_source=object()) is overlay
    current["spacy"] = current["spacy"].model_copy(update={"diagnostics": ("changed",)})
    with pytest.raises(ValueError, match="analyzers differ"):
        rederiver(source=source, request=request, proposed_overlay=overlay, retained_source=object())


def test_retained_analyzer_replay_rejects_duplicate_lane():
    lanes = _case()["lane_results"]
    with pytest.raises(ValueError, match="repeated"):
        retained_literal_analyzer_analyses((*lanes, lanes[0]))
