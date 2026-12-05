"""Raw analyzer sidecar is separate from the existing literal lane payload."""
import pytest
from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1, capture_source_analysis
from memorii.core.semantic_ingestion.source_literal_clause_analysis import build_source_literal_clauses
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _POLICY, _analysis


def test_raw_capture_preserves_existing_literal_bytes_and_source_status():
    text = "Lina repaired Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    first, context = _analysis(text, words)
    values = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**values, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    captures = tuple(capture_source_analysis(lane=lane, selection_digest="f" * 64, analysis=analysis,
                                             context=context, source_text=text, policy=_POLICY)
                     for lane, analysis in (("stanza", first), ("spacy", second)))
    assert captures[0].raw.analysis == first
    assert captures[0].literal_analysis == build_source_literal_clauses(
        analysis=first, context=context, source_text=text, policy=_POLICY,
    )
    bundle = RawAnalysisBundleV1.create(selection_digest="f" * 64, source_id=first.source_id,
        source_digest=first.source_digest, preparation_fingerprint=first.preparation_fingerprint,
        segment_id=first.segment_id, stanza=captures[0].raw, spacy=captures[1].raw)
    assert RawAnalysisBundleV1.model_validate_json(bundle.model_dump_json()) == bundle
    body = bundle.model_dump(mode="python")
    body["selection_digest"] = "e" * 64
    with pytest.raises(ValueError):
        RawAnalysisBundleV1.model_validate(body)
    with pytest.raises(ValueError):
        RawAnalysisBundleV1.create(selection_digest="e" * 64, source_id=first.source_id,
            source_digest=first.source_digest, preparation_fingerprint=first.preparation_fingerprint,
            segment_id=first.segment_id, stanza=captures[0].raw, spacy=captures[1].raw)


def test_raw_capture_preserves_partial_status():
    text = "Lina repaired Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    analysis, context = _analysis(text, words)
    values = {name: getattr(analysis, name) for name in type(analysis).model_fields if name != "analysis_digest"}
    incomplete = LinguisticAnalysis.create(**{**values, "status": "partial", "diagnostics": ("parser_incomplete",)})
    result = capture_source_analysis(lane="stanza", selection_digest="f" * 64, analysis=incomplete,
                                     context=context, source_text=text, policy=_POLICY)
    assert result.raw.analysis.status == "partial"
    assert result.raw.analysis.diagnostics == ("parser_incomplete",)
    assert result.literal_analysis.status == "partial"


def test_selected_lane_exposes_raw_without_changing_literal_output():
    from hashlib import sha256

    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
    from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3Lanes
    from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
        build_bootstrap_freeform_prepared_source,
    )
    from tests.unit.core.semantic_ingestion.test_source_literal_v3_lanes import _pack, _spacy_document, _stanza_document

    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:raw-hook", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(resource_policy=policy, language="en",
                                 stanza_pack=_pack("stanza", object_relation="obj"),
                                 spacy_pack=_pack("spacy", object_relation="dobj"))
    lanes._pipelines = {"stanza": lambda _: _stanza_document(), "spacy": lambda _: _spacy_document()}
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy, lanes=lanes).materialize(source=source)
    proposal_request, = material.runtime_authority.proposal_requests
    for name in ("stanza", "spacy"):
        request = material.linguistic_request(proposal_request, name)
        original = getattr(lanes, name)(request)
        literal, raw = getattr(lanes, f"{name}_with_raw")(request, selection_digest="f" * 64)
        assert literal == original
        assert raw is not None and raw.lane == name and raw.analysis.status == "complete"
        assert raw.analysis.tokens == literal.tokens
        assert raw.analysis.dependencies == literal.dependencies
        assert raw.analysis.clauses == () and len(literal.clauses) == 1
