"""Phase-local mention/syntax reuse is fenced to exact source and packs."""

from dataclasses import replace
from types import SimpleNamespace

from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.source_selected_capture import (
    capture_selected_source,
    validate_selected_source_capture,
)
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1, observe_source_syntax
from tests.unit.core.semantic_ingestion.test_source_syntax_observation import _case


def _selected():
    source, bundle, selection, pack = _case()
    route = BootstrapDetectedSegmentLanguageRoute.model_construct(
        selected_language="en", route_digest=selection.language_route_digest)
    request = SimpleNamespace(segment=SimpleNamespace(segment_id=selection.segment_id,
        bootstrap_projection=SimpleNamespace(bootstrap_route=route)))
    material = SimpleNamespace(source=source, runtime_authority=SimpleNamespace(proposal_requests=(request,)))
    calls = []
    mentions = SimpleNamespace(selection=SimpleNamespace(selection_digest=selection.capability_digest),
                               is_current=lambda: True)
    def mention_capture(**_kwargs):
        calls.append("pair")
        return selection, bundle, object()
    mentions.capture = mention_capture
    syntax = SimpleNamespace(mentions=mentions, selection=SimpleNamespace(language_packs=(pack,)),
                             is_current=lambda: True)
    def syntax_capture(**kwargs):
        selected, raw, _ = mentions.capture(**kwargs)
        return selected, raw, pack, observe_source_syntax(source=source, selection=selected, bundle=raw, pack=pack)
    syntax.capture = syntax_capture
    return request, material, mentions, syntax, calls


def test_one_phase_capture_supplies_both_observations():
    request, material, mentions, syntax, calls = _selected()
    capture = capture_selected_source(request=request, material=material, mentions=mentions, syntax=syntax)
    assert capture is not None and capture.syntax_pack is not None
    assert calls == ["pair"]
    assert validate_selected_source_capture(capture=capture, request=request, material=material,
                                            mentions=mentions, syntax=syntax)
    assert calls == ["pair"]


def test_phase_capture_rejects_source_segment_selection_and_pack_substitution():
    request, material, mentions, syntax, _ = _selected()
    capture = capture_selected_source(request=request, material=material, mentions=mentions, syntax=syntax)
    assert capture is not None
    wrong_source = SimpleNamespace(source=material.source.model_copy(update={"source_id": "foreign"}),
                                   runtime_authority=material.runtime_authority)
    assert not validate_selected_source_capture(capture=capture, request=request, material=wrong_source,
                                                mentions=mentions, syntax=syntax)
    wrong_request = SimpleNamespace(segment=SimpleNamespace(segment_id="foreign",
        bootstrap_projection=request.segment.bootstrap_projection))
    wrong_material = SimpleNamespace(source=material.source, runtime_authority=SimpleNamespace(proposal_requests=(wrong_request,)))
    assert not validate_selected_source_capture(capture=capture, request=wrong_request, material=wrong_material,
                                                mentions=mentions, syntax=syntax)
    foreign_selection = replace(capture, selection=capture.selection.model_copy(update={"capability_digest": "0" * 64}))
    assert not validate_selected_source_capture(capture=foreign_selection, request=request, material=material,
                                                mentions=mentions, syntax=syntax)
    wrong_pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=(), spacy_phrase_head_upos=(),
        stanza_subtree_relations=(), shared_token_upos=())
    assert not validate_selected_source_capture(capture=replace(capture, syntax_pack=wrong_pack), request=request,
                                                material=material, mentions=mentions, syntax=syntax)
    syntax.mentions = object()
    assert not validate_selected_source_capture(capture=capture, request=request, material=material,
                                                mentions=mentions, syntax=syntax)
