"""Explicit enrollment preserves the original literal lane results."""
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis
from memorii.core.semantic_ingestion.nominal_enrollment import enroll_nominal_capability
from memorii.core.semantic_ingestion.nominal_role_profile import NominalCapabilitySelectionV1, NominalLanguagePackV1
from memorii.core.semantic_ingestion.nominal_role_replay import directory_fingerprint
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphAsset, OpenGraphProfileSelectionV2
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _analysis


def test_explicit_enrollment_captures_matching_source_pair(tmp_path, monkeypatch):
    def asset(name):
        path = tmp_path / name
        path.write_text(name)
        return OpenGraphAsset(relative_path=name, sha256=sha256(name.encode()).hexdigest())

    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64,
                                                        language_pairs=(SimpleNamespace(language="en"),))
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("offline model")
    selection = NominalCapabilitySelectionV1.create(
        base_profile=base, wordnet=asset("wordnet"), multilingual=asset("omw"), nomlex=asset("nomlex"),
        role_model_relative_path="model", role_model_fingerprint=directory_fingerprint(model),
        language_packs=(NominalLanguagePackV1(language="en", index_kind="wordnet_direct"),),
    )
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection = base
    lanes._asset_root = tmp_path
    enrolled = enroll_nominal_capability(lanes=lanes, selection=selection)
    assert enrolled.stanza_candidate_patterns() == {}
    text = "Lina repaired Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    first, _ = _analysis(text, words)
    values = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**values, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    raw_first = RawSourceAnalysisV1.create(lane="stanza", selection_digest=selection.selection_digest, analysis=first)
    raw_second = RawSourceAnalysisV1.create(lane="spacy", selection_digest=selection.selection_digest, analysis=second)
    monkeypatch.setattr(lanes, "stanza_with_raw", lambda request, **kwargs: (first, raw_first))
    monkeypatch.setattr(lanes, "spacy_with_raw", lambda request, **kwargs: (second, raw_second))
    segment = SimpleNamespace(source_id=first.source_id, source_digest=first.source_digest,
                              preparation_fingerprint=first.preparation_fingerprint, segment_id=first.segment_id)
    request = SimpleNamespace(segment=segment)
    literal_first, literal_second, bundle = enrolled.capture_pair(stanza_request=request, spacy_request=request)
    assert (literal_first, literal_second) == (first, second)
    assert (bundle.stanza, bundle.spacy) == (raw_first, raw_second)
    assert bundle.selection_digest == selection.selection_digest
    foreign = SimpleNamespace(segment=SimpleNamespace(**{**vars(segment), "segment_id": "foreign"}))
    with pytest.raises(ValueError, match="same source segment"):
        enrolled.capture_pair(stanza_request=request, spacy_request=foreign)
    with pytest.raises(ValueError, match="not selected"):
        enrolled.replayer(source_language="fr", label_language="en")


def test_host_builder_rejects_unpaired_or_unverified_nominal_enrollment():
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
        CurrentBootstrapV3AuthorityError,
        CurrentReleaseBootstrapV3HostMaterialBuilder,
    )
    from tests.unit.core.semantic_ingestion.test_current_bootstrap_v3_authority import _NOW, _authorization

    base = dict(authorization=_authorization(), now=_NOW, authenticated_ingress_resolver=object())
    with pytest.raises(CurrentBootstrapV3AuthorityError, match="current-check"):
        CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(**base, nominal_capability=object())
    with pytest.raises(CurrentBootstrapV3AuthorityError, match="current-check"):
        CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(**base, nominal_selection_is_current=lambda: True)
    with pytest.raises(CurrentBootstrapV3AuthorityError, match="verified host enrollment"):
        CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(
            **base, nominal_capability=object(), nominal_selection_is_current=lambda: True,
        )
