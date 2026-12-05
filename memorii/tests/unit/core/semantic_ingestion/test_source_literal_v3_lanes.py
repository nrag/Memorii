"""V3 materialization binds the selected analyzer manifests and source spans."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.source_graph_parser import stanza_document_syntax
from memorii.core.semantic_ingestion.bootstrap_graph_builtin import _terminal_prepared_source
from memorii.core.semantic_ingestion.contracts import (
    LanguageCandidate,
    SegmentLanguageResourceBinding,
    SegmentLanguageRoute,
    SegmentLanguageRouteSet,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
    CurrentBootstrapV3DynamicAuthorityProvider,
    CurrentBootstrapV3QuoteAuthority,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import DetectedLunaStanzaRecovery
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    BootstrapDetectedSegmentProof,
    PreparedSegmentV2,
    PreparedSourceV2,
    validated_v1_graph_view,
)
from memorii.core.semantic_ingestion.detected_stanza_qualification import qualify_detected_stanza_candidates
from memorii.core.semantic_ingestion.linguistic_adapters import AnalyzerAssetManifest, LinguisticAdapterUnavailable
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphProfileSelectionV2,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
from memorii.core.semantic_ingestion.source_literal_v3_lanes import (
    SourceLiteralAnalyzerPack,
    SourceLiteralV3Lanes,
    SourceLiteralV3LaneSet,
    _spacy_syntax,
)
from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def _pack(kind: str, *, object_relation: str) -> SourceLiteralAnalyzerPack:
    manifest = AnalyzerAssetManifest(
        analyzer_id=f"independent-test-{kind}", analyzer_kind=kind, library_version="test", adapter_version="test",
        supported_languages=("en",), processor_configuration=("tokenize", "pos", "lemma", "depparse", "ner"),
        files=(("fixture", ("a" if kind == "stanza" else "b") * 64),), distribution_wheel_sha256="c" * 64,
    )
    return SourceLiteralAnalyzerPack(
        manifest=manifest, asset_root=Path("."),
        structure_policy=LiteralStructurePolicy(
            subject_dependencies=frozenset({"nsubj"}), object_dependencies=frozenset({object_relation}),
            argument_dependencies=frozenset({"compound", "det"}), terminal_punctuation=frozenset({"."}),
        ),
    )


def _stanza_document(text: str = "Lina repaired Orion."):
    values = (((1, "Lina", 0, 4, 2, "nsubj", "PROPN"), (2, "repaired", 5, 13, 0, "root", "VERB"),
               (3, "Orion", 14, 19, 2, "obj", "PROPN"), (4, ".", 19, 20, 2, "punct", "PUNCT"))
              if text.startswith("Lina") else
              ((1, "Nora", 0, 4, 2, "nsubj", "PROPN"), (2, "restored", 5, 13, 0, "root", "VERB"),
               (3, "Vega", 14, 18, 2, "obj", "PROPN"), (4, ".", 18, 19, 2, "punct", "PUNCT")))
    words = [SimpleNamespace(id=i, text=word, start_char=start, end_char=end, head=head,
                             deprel=dep, lemma=word.casefold(), upos=upos, feats=None)
             for i, word, start, end, head, dep, upos in values]
    sentence = SimpleNamespace(tokens=[SimpleNamespace(words=(word,)) for word in words], ents=())
    return SimpleNamespace(sentences=(sentence,))


def _spacy_document():
    values = (("Lina", 0, "nsubj", "PROPN", 1), ("repaired", 5, "ROOT", "VERB", 1),
              ("Orion", 14, "dobj", "PROPN", 1), (".", 19, "punct", "PUNCT", 1))
    tokens = [SimpleNamespace(i=index, text=word, idx=start, dep_=dep, pos_=upos,
                              lemma_=word.casefold(), morph="")
              for index, (word, start, dep, upos, _head) in enumerate(values)]
    for token, (_word, _start, _dep, _upos, head) in zip(tokens, values, strict=True):
        token.head = tokens[head]

    class Sentence:
        start = 0

        def __iter__(self):
            return iter(tokens)

        def __len__(self):
            return len(tokens)

    return SimpleNamespace(sents=(Sentence(),))


def test_spacy_syntax_skips_space_tokens_and_preserves_offsets_and_heads():
    values = ((" ", 0, "dep", "SPACE", 1), ("Amir", 1, "nsubj", "PROPN", 2),
              ("called", 6, "ROOT", "VERB", 2), (" ", 12, "dep", "SPACE", 2),
              ("Vega", 13, "dobj", "PROPN", 2), (".", 17, "punct", "PUNCT", 2))
    tokens = [SimpleNamespace(i=index, text=word, idx=start, dep_=dep, pos_=upos, lemma_=word.casefold(), morph="")
              for index, (word, start, dep, upos, _head) in enumerate(values)]
    for token, (_, _, _, _, head) in zip(tokens, values, strict=True):
        token.head = tokens[head]
    sentence, = _spacy_syntax(SimpleNamespace(sents=(tokens,)))
    assert [(word.id, word.head, word.start, word.end) for word in sentence.tokens] == [
        (1, 2, 1, 5), (2, 0, 6, 12), (3, 2, 13, 17), (4, 2, 17, 18),
    ]
    tokens[1].head = tokens[0]
    with pytest.raises(LinguisticAdapterUnavailable, match="head is not a retained"):
        _spacy_syntax(SimpleNamespace(sents=(tokens,)))


def test_raw_analyzer_captures_source_bound_ner_and_spacy_noun_chunks_without_changing_literal():
    text = "Lina Valdez repaired Orion."
    spans = (("Lina", 0, 4, 2, "compound", "PROPN"), ("Valdez", 5, 11, 3, "nsubj", "PROPN"),
             ("repaired", 12, 20, 0, "root", "VERB"), ("Orion", 21, 26, 3, "obj", "PROPN"),
             (".", 26, 27, 3, "punct", "PUNCT"))
    words = [SimpleNamespace(id=index, text=word, start_char=start, end_char=end, head=head,
                             deprel=dep, lemma=word.casefold(), upos=upos, feats=None)
             for index, (word, start, end, head, dep, upos) in enumerate(spans, 1)]
    stanza_sentence = SimpleNamespace(tokens=[SimpleNamespace(words=(word,)) for word in words],
                                      ents=(SimpleNamespace(start_char=0, end_char=11, type="PERSON"),
                                            SimpleNamespace(start_char=21, end_char=26, type="ORG")))
    stanza_doc = SimpleNamespace(sentences=(stanza_sentence,))
    spacy_tokens = [SimpleNamespace(i=index, text=word, idx=start, dep_=dep, pos_=upos,
                                    lemma_=word.casefold(), morph="")
                    for index, (word, start, _end, _head, dep, upos) in enumerate(spans)]
    for token, (_, _, _, head, _, _) in zip(spacy_tokens, spans, strict=True):
        token.head = spacy_tokens[head - 1] if head else token

    class Sentence:
        ents = (SimpleNamespace(start_char=0, end_char=11, label_="PERSON"),
                SimpleNamespace(start_char=21, end_char=26, label_="ORG"))
        def __iter__(self):
            return iter(spacy_tokens)

    class Document:
        sents = (Sentence(),)
        noun_chunks = (SimpleNamespace(start_char=0, end_char=11, root=spacy_tokens[1]),
                       SimpleNamespace(start_char=21, end_char=26, root=spacy_tokens[3]))
        def __getitem__(self, index):
            return spacy_tokens[index]

    source = build_bootstrap_freeform_prepared_source(source_id="source:ner", source_text=text,
                                                       source_digest=sha256(text.encode()).hexdigest())
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(resource_policy=policy, language="en", stanza_pack=_pack("stanza", object_relation="obj"),
                                spacy_pack=_pack("spacy", object_relation="obj"))
    lanes._pipelines = {"stanza": lambda _text: stanza_doc, "spacy": lambda _text: Document()}
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy, lanes=lanes).materialize(source=source)
    proposal_request, = material.runtime_authority.proposal_requests
    for kind in ("stanza", "spacy"):
        request = material.linguistic_request(proposal_request, kind)
        ordinary = getattr(lanes, kind)(request)
        literal, raw = getattr(lanes, kind + "_with_raw")(request, selection_digest="a" * 64)
        assert literal == ordinary and literal.mentions == ()
        named = [item for item in raw.analysis.mentions if item.kind == "named_entity"]
        assert {(item.source_span.projection_span.start, item.source_span.projection_span.end, item.entity_label)
                for item in named} == {(0, 11, "PERSON"), (21, 26, "ORG")}
        assert all(item.head_token_id in item.token_ids for item in named)
        assert len([item for item in raw.analysis.mentions if item.kind == "noun_phrase"]) == (2 if kind == "spacy" else 0)


def test_selected_real_lane_manifests_flow_through_v3_materialization():
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:literal-lane", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(resource_policy=resource_policy, language="en",
                                stanza_pack=_pack("stanza", object_relation="obj"),
                                spacy_pack=_pack("spacy", object_relation="dobj"))
    lanes._pipelines = {"stanza": lambda _text: _stanza_document(), "spacy": lambda _text: _spacy_document()}
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lanes).materialize(source=source)
    proposal_request, = material.runtime_authority.proposal_requests
    stanza = lanes.stanza(material.linguistic_request(proposal_request, "stanza"))
    spacy = lanes.spacy(material.linguistic_request(proposal_request, "spacy"))
    assert stanza.analyzer_manifest_digest == lanes.stanza_manifest.manifest_digest
    assert spacy.analyzer_manifest_digest == lanes.spacy_manifest.manifest_digest
    assert stanza.analyzer_fingerprint != spacy.analyzer_fingerprint
    assert len(stanza.clauses) == len(spacy.clauses) == 1
    assert stanza.clauses[0].predicate_span == spacy.clauses[0].predicate_span
    assert [(item.grammatical_role, item.source_span) for item in stanza.clauses[0].arguments] == [
        (item.grammatical_role, item.source_span) for item in spacy.clauses[0].arguments
    ]
    wrong = material.linguistic_request(proposal_request, "stanza").model_copy(update={"analyzer_manifest": lanes.spacy_manifest})
    with pytest.raises(ValueError, match="manifest or language"):
        lanes.stanza(wrong)


def test_named_entity_pipeline_requires_declared_and_enabled_ner(monkeypatch):
    from dataclasses import replace

    from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable

    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(source_id="source:ner-check",
        source_text=text, source_digest=sha256(text.encode()).hexdigest())
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(resource_policy=policy, language="en",
        stanza_pack=_pack("stanza", object_relation="obj"), spacy_pack=_pack("spacy", object_relation="dobj"))
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy, lanes=lanes).materialize(source=source)
    proposal, = material.runtime_authority.proposal_requests
    first = material.linguistic_request(proposal, "stanza")
    second = material.linguistic_request(proposal, "spacy")
    checked, loaded = [], []
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_literal_v3_lanes.verify_local_assets",
                        lambda **kwargs: checked.append(kwargs["manifest"].analyzer_kind))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_literal_v3_lanes.is_verified_model_sentence_request",
                        lambda _: True)
    stanza = SimpleNamespace(processors={"ner": object()})
    spacy = SimpleNamespace(pipe_names=("parser", "ner"), disabled=())
    def pipeline(kind, *, presegmented_sentence=False):
        loaded.append((kind, presegmented_sentence))
        return stanza if kind == "stanza" else spacy
    monkeypatch.setattr(lanes, "_pipeline", pipeline)
    lanes.require_named_entity_pipelines(stanza_request=first, spacy_request=second)
    assert checked == ["stanza", "spacy"] and loaded == [("stanza", True), ("spacy", False)]
    spacy.disabled = ("ner",)
    with pytest.raises(LinguisticAdapterUnavailable, match="spaCy"):
        lanes.require_named_entity_pipelines(stanza_request=first, spacy_request=second)
    spacy.disabled = ()
    stanza.processors = {"pos": object()}
    with pytest.raises(LinguisticAdapterUnavailable, match="Stanza"):
        lanes.require_named_entity_pipelines(stanza_request=first, spacy_request=second)
    stanza.processors = {"ner": object()}
    pack = lanes._packs["spacy"]
    lanes._packs["spacy"] = replace(pack, manifest=replace(pack.manifest, processor_configuration=("parser",)))
    with pytest.raises(LinguisticAdapterUnavailable, match="manifest"):
        lanes.require_named_entity_pipelines(stanza_request=first, spacy_request=second)
    wrong = second.model_copy(update={"analyzer_manifest": first.analyzer_manifest})
    with pytest.raises(ValueError, match="manifests"):
        lanes.require_named_entity_pipelines(stanza_request=first, spacy_request=wrong)


def test_child_analyses_preserve_parent_source_coordinates():
    first, second = "Lina repaired Orion.", "Nora restored Vega."
    text = first + " " + second
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:two-children", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(resource_policy=resource_policy, language="en",
                                stanza_pack=_pack("stanza", object_relation="obj"),
                                spacy_pack=_pack("spacy", object_relation="dobj"))
    def stanza_with_name(child):
        document = _stanza_document(child)
        document.sentences[0].ents = (SimpleNamespace(start_char=0, end_char=4, type="PERSON"),)
        return document
    lanes._pipelines = {"stanza": stanza_with_name}
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lanes).materialize(source=source)
    proposal_request, = material.runtime_authority.proposal_requests
    request = material.linguistic_request(proposal_request, "stanza")
    outputs = []
    # Only the already-admitted child coordinates are simulated here; this is
    # not proof of real multi-child admission or replay.
    for start, child in ((0, first), (len(first) + 1, second)):
        route = request.segment.bootstrap_projection.bootstrap_route.model_copy(update={
            "unicode_scalar_start": start, "unicode_scalar_end": start + len(child),
            "raw_segment_digest": sha256(child.encode()).hexdigest(),
        })
        projection = request.segment.bootstrap_projection.model_copy(update={"bootstrap_route": route})
        segment = request.segment.model_copy(update={"bootstrap_projection": projection})
        output, raw = lanes.stanza_with_raw(request.model_copy(update={"segment": segment}), selection_digest="a" * 64)
        clause, = output.clauses
        span = clause.predicate_span.projection_span
        outputs.append((text[span.start:span.end], span.start))
        mention, = raw.analysis.mentions
        assert (mention.source_span.projection_span.start, mention.source_span.projection_span.end) == (start, start + 4)
        assert (mention.source_span.segment_local_span.start, mention.source_span.segment_local_span.end) == (start, start + 4)
    assert outputs == [("repaired", 5), ("restored", len(first) + 1 + 5)]


def test_multiple_analyzer_sentences_are_unavailable_without_aborting_other_notes(caplog):
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:split", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(resource_policy=policy, language="en",
        stanza_pack=_pack("stanza", object_relation="obj"), spacy_pack=_pack("spacy", object_relation="dobj"))
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy, lanes=lanes).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    split_document = SimpleNamespace(sentences=_stanza_document().sentences * 2)
    lanes._pipelines = {"stanza": lambda _text: split_document}
    partial = lanes.stanza(material.linguistic_request(request, "stanza"))
    assert partial is not None and partial.status == "partial" and not partial.clauses
    assert partial.diagnostics == ("multiple_analyzer_trees_unavailable",)
    assert "source_literal_analyzer_sentence_structure_unavailable" in caplog.text
    lanes._pipelines["stanza"] = lambda _text: _stanza_document()
    result = lanes.stanza(material.linguistic_request(request, "stanza"))
    assert result is not None and len(result.clauses) == 1


def test_dynamic_authority_materializes_with_selected_lane_manifests():
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:dynamic-lanes", source_text=text,
        source_digest=sha256(text.encode()).hexdigest(),
    )
    resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(
        resource_policy=resource_policy, language="en",
        stanza_pack=_pack("stanza", object_relation="obj"),
        spacy_pack=_pack("spacy", object_relation="dobj"),
    )
    authority = CurrentBootstrapV3DynamicAuthorityProvider(
        resource_policy=resource_policy, authorization_is_current=lambda: True,
        now=lambda: datetime.now(UTC), source_literal_lanes=lanes,
    )
    material = authority._materializer.materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    assert material.linguistic_request(request, "stanza").analyzer_manifest == lanes.stanza_manifest
    assert material.linguistic_request(request, "spacy").analyzer_manifest == lanes.spacy_manifest


def test_v2_lane_set_selects_only_the_source_detected_enrolled_pair(tmp_path, monkeypatch):
    def asset(name):
        payload = name.encode()
        (tmp_path / name).write_bytes(payload)
        return OpenGraphAsset(relative_path=name, sha256=sha256(payload).hexdigest())

    structure = OpenGraphStructurePolicy(
        subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
        argument_dependencies=("det",), terminal_punctuation=(".",),
    )
    pairs = []
    for language in ("en", "fr"):
        shared = dict(language=language, library_version="1", adapter_version="1", distribution_wheel_sha256="a" * 64)
        pairs.append(OpenGraphLanguagePair(
            language=language,
            stanza=OpenGraphStanzaPack(analyzer_id=f"stanza-{language}",
                processors=("tokenize", "pos", "lemma", "depparse", "ner"), assets=(asset(f"{language}-stanza"),), **shared),
            spacy=OpenGraphSpacyPack(analyzer_id=f"spacy-{language}", processors=("parser",),
                assets=(asset(f"{language}-spacy"),), model_path=".", **shared),
            stanza_structure=structure, spacy_structure=structure,
        ))
    selection = OpenGraphProfileSelectionV2.issue(
        installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, model="configured",
        model_release_sha256="d" * 64, language_model=asset("detector"), language_runtime_version="1",
        minimum_probability_ppm=500_000, minimum_margin_ppm=100_000, language_pairs=tuple(pairs),
    )
    resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lane_set = SourceLiteralV3LaneSet(resource_policy=resource_policy, selection=selection,
        installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, asset_root=tmp_path,
        detector_fingerprint="e" * 64)
    lane = lane_set.for_language("fr")
    resource = SegmentLanguageResourceBinding.create(
        selected_language="fr", proposal_capability_fingerprint=lane.proposal_capability_fingerprint,
        stanza_analyzer_manifest_digest=lane.stanza_manifest.manifest_digest,
        spacy_analyzer_manifest_digest=lane.spacy_manifest.manifest_digest,
        predicate_event_manifest_digest=lane.predicate_manifest.manifest_digest,
        temporal_resolver_manifest_digest=lane.temporal_manifest.manifest_digest,
    )
    candidates = (LanguageCandidate(language="fr", probability_ppm=900_000, model_fingerprint="e" * 64),)
    def generic_route(**coordinates):
        return SegmentLanguageRoute.create(
            **coordinates, declared_language=None, candidates=candidates, code_switch_spans=(),
            selected_language="fr", decision="selected", minimum_probability_ppm=500_000,
            minimum_margin_ppm=100_000, routing_policy_fingerprint=selection.selection_digest,
            router_manifest_fingerprint="e" * 64, resource_binding=resource,
        )
    generic = generic_route(source_id="source", source_digest="1" * 64, segment_id="child",
                            parent_projection_segment_id="parent", segment_text_artifact_id="artifact",
                            segment_text_artifact_digest="3" * 64, segment_text_content_digest="4" * 64)
    route = BootstrapDetectedSegmentLanguageRoute.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_language_route", schema_version=2,
        source_id="source", source_digest="1" * 64, semantic_projection_id="projection",
        semantic_projection_digest="2" * 64, parent_projection_segment_id="parent", segment_id="child",
        segment_text_artifact_id="artifact", segment_text_artifact_digest="3" * 64,
        segment_text_content_digest="4" * 64, prepared_segment_index=0, unicode_scalar_start=0,
        unicode_scalar_end=3, utf8_byte_start=0, utf8_byte_end=3, raw_segment_digest="5" * 64,
        profile_selection_digest=selection.selection_digest, source_admission_evidence_digest="6" * 64,
        detector_fingerprint="e" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=100_000,
        candidates=candidates, selected_language="fr", manifest_route=generic,
    )
    assert lane_set.for_route(route).stanza_manifest == pairs[1].stanza.manifest().contract()
    for substitution in ({"profile_selection_digest": "0" * 64}, {"detector_fingerprint": "0" * 64},
                         {"minimum_margin_ppm": 0}, {"selected_language": "de"}):
        with pytest.raises(ValueError):
            lane_set.for_route(route.model_copy(update=substitution))
    with pytest.raises(ValueError):
        lane_set.for_route(route.model_copy(update={"selected_language": "en"}))
    text = "Lina repaired Orion."
    prepared = build_bootstrap_freeform_prepared_source(
        source_id="source:detected", source_digest=sha256(text.encode()).hexdigest(), source_text=text,
    )
    old = prepared.segment_language_routes.routes[0]
    child_generic = generic_route(source_id=old.source_id, source_digest=old.source_digest, segment_id=old.segment_id,
        parent_projection_segment_id=old.parent_projection_segment_id, segment_text_artifact_id=old.segment_text_artifact_id,
        segment_text_artifact_digest=old.segment_text_artifact_digest, segment_text_content_digest=old.segment_text_content_digest)
    child = BootstrapDetectedSegmentLanguageRoute.create(
        schema_id=route.schema_id, schema_version=2, source_id=old.source_id, source_digest=old.source_digest,
        semantic_projection_id=old.semantic_projection_id, semantic_projection_digest=old.semantic_projection_digest,
        parent_projection_segment_id=old.parent_projection_segment_id, segment_id=old.segment_id,
        segment_text_artifact_id=old.segment_text_artifact_id,
        segment_text_artifact_digest=old.segment_text_artifact_digest,
        segment_text_content_digest=old.segment_text_content_digest, prepared_segment_index=old.prepared_segment_index,
        unicode_scalar_start=old.unicode_scalar_start, unicode_scalar_end=old.unicode_scalar_end,
        utf8_byte_start=old.utf8_byte_start, utf8_byte_end=old.utf8_byte_end, raw_segment_digest=old.raw_segment_digest,
        profile_selection_digest=selection.selection_digest, source_admission_evidence_digest="6" * 64,
        detector_fingerprint="e" * 64, minimum_probability_ppm=500_000, minimum_margin_ppm=100_000,
        candidates=route.candidates, selected_language="fr", manifest_route=child_generic,
    )
    proof = BootstrapDetectedSegmentProof.create(
        schema_id="memorii.semantic_ingestion.bootstrap_detected_segment_proof", schema_version=2,
        route=child, raw_segment_bytes=text.encode(),
    )
    routes = SegmentLanguageRouteSet.create(source_id=prepared.source_id, source_digest=prepared.source_digest,
                                            routes=(child_generic,))
    segment = PreparedSegmentV2.model_validate(prepared.segments[0].model_dump(mode="python") | {"language_route": child_generic})
    body = prepared.model_dump(mode="python", exclude={"preparation_fingerprint"})
    body.update(segments=(segment,), segment_language_routes=routes, segment_proofs=())
    source = PreparedSourceV2(**body, detected_proofs=(proof,), preparation_fingerprint=contract_digest(
        b"memorii.semantic-ingestion.prepared-source.v1", body,
    ))
    view = validated_v1_graph_view(source)
    graph_request = SimpleNamespace(prepared_source=source, operation_fence_binding="bound-fence")
    store = SimpleNamespace(load_bootstrap_graph_prepared_view=lambda **_kwargs: view)
    assert _terminal_prepared_source(request=graph_request, atomic_store=store) == view
    store.load_bootstrap_graph_prepared_view = lambda **_kwargs: view.model_copy(update={"source_id": "substituted"})
    with pytest.raises(ValueError, match="differs from retained"):
        _terminal_prepared_source(request=graph_request, atomic_store=store)
    store.load_bootstrap_graph_prepared_view = lambda **_kwargs: None
    with pytest.raises(ValueError, match="differs from retained"):
        _terminal_prepared_source(request=graph_request, atomic_store=store)
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lane_set).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    assert request.predicate_catalog.vocabulary_namespace == "memorii.source_attributed_open"
    assert request.registered_prompt.prompt_ref == "memorii.open_graph@2"
    from memorii.core.semantic_ingestion.open_graph_proposals import OPEN_GRAPH_ISO_DATE_PROMPT
    from memorii.core.semantic_ingestion.source_literal_date_overlay import (
        SourceLiteralDateSelectionV1,
        source_literal_date_component_fingerprint,
    )

    date_selection = SourceLiteralDateSelectionV1.create(base_selection_digest=selection.selection_digest,
        component_fingerprint=source_literal_date_component_fingerprint())
    date_material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lane_set,
        literal_date_selection=date_selection).materialize(source=source)
    date_request, = date_material.runtime_authority.proposal_requests
    expected_prompt = sha256(OPEN_GRAPH_ISO_DATE_PROMPT.encode("utf-8")).hexdigest()
    assert date_request.registered_prompt.prompt_ref == "memorii.open_graph_iso_date@1"
    assert date_request.registered_prompt.prompt_registration_digest == date_selection.selection_digest
    assert date_request.registered_prompt.prompt_content_digest == expected_prompt
    assert date_request.proposer_manifest.tokenizer_or_template_fingerprint == expected_prompt
    assert date_request.proposer_manifest.runtime_fingerprint == date_selection.component_fingerprint
    assert request.registered_prompt.prompt_ref == "memorii.open_graph@2"
    from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
        LunaOpenGraphTransport,
        LunaProjectAssertionTransport,
    )
    from memorii.core.semantic_ingestion.open_graph_proposals import OpenGraphProposalAdapter
    from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder

    adapter = OpenGraphProposalAdapter(resolve_quote=lambda *_args: None, projection_quote_verifier=object(),
                                       allow_source_bound_iso_dates=True)
    transport = LunaOpenGraphTransport(adapter=adapter, egress_authorized=lambda _: True,
        credential_resolver=lambda: "unused", model="test-model", dispatches=ProjectAssertionDispatchRecorder(),
        literal_date_selection=date_selection)
    calls = []
    monkeypatch.setattr(LunaProjectAssertionTransport, "dispatch_once", lambda self, incoming, **_: (
        calls.append(incoming) or ProjectAssertionDispatchResult("retryable_failure", dispatched=True)))
    assert transport.dispatch_once(date_request, permit=lambda: True).outcome == "retryable_failure"
    assert calls == [date_request]
    changed_prompt = date_request.registered_prompt.model_copy(update={"prompt_content_digest": "0" * 64})
    substituted = date_request.model_copy(update={"registered_prompt": changed_prompt})
    assert transport.dispatch_once(substituted, permit=lambda: True).outcome == "denied"
    assert calls == [date_request]
    from memorii.core.semantic_ingestion.source_literal_date_role import (
        SourceDateRolePackV1,
        SourceLiteralDateSelectionV2,
    )
    from tests.unit.core.semantic_ingestion.test_source_literal_date_role import _case as date_role_case

    example_pack = date_role_case()["pack"]
    french_pack = SourceDateRolePackV1.create(language="fr", stanza=example_pack.stanza, spacy=example_pack.spacy)
    date_v2 = SourceLiteralDateSelectionV2.create(base_selection_digest=selection.selection_digest,
        component_fingerprint=source_literal_date_component_fingerprint(), language_packs=(french_pack,))
    v2_material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lane_set,
        literal_date_selection=date_v2).materialize(source=source)
    v2_request, = v2_material.runtime_authority.proposal_requests
    assert v2_request.registered_prompt.prompt_registration_digest == date_v2.selection_digest
    v2_transport = LunaOpenGraphTransport(adapter=adapter, egress_authorized=lambda _: True,
        credential_resolver=lambda: "unused", model="test-model", dispatches=ProjectAssertionDispatchRecorder(),
        literal_date_selection=date_v2)
    assert v2_transport.dispatch_once(v2_request, permit=lambda: True).outcome == "retryable_failure"
    assert v2_transport.dispatch_once(date_request, permit=lambda: True).outcome == "denied"
    assert calls == [date_request, v2_request]
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import _normalization_builder
    from tests.unit.core.semantic_ingestion.test_current_bootstrap_v3_authority import _authorization

    builder = _normalization_builder(authorization=_authorization(), resource_policy=resource_policy,
        authorization_is_current=lambda: True, source_literal_lanes=lane_set, literal_date_selection=date_v2,
        literal_date_selection_is_current=lambda: True)
    assert builder.date_role_capability is not None
    assert builder.date_role_capability.selection == date_v2
    assert builder.date_role_rederiver is not None and builder.date_role_rederiver.is_current()
    assert builder.date_role_context_provider is not None
    assert builder.literal_date_selection is None and builder.literal_date_rederiver is None
    from memorii.core.semantic_ingestion.source_clause_capability import (
        SourceClauseSelectionV1,
        source_clause_component_fingerprint,
    )
    from memorii.core.semantic_ingestion.source_clause_evidence import SourceClausePackV1
    from tests.unit.core.semantic_ingestion.test_source_clause_evidence import _case as clause_case

    example_clause_pack = clause_case()["pack"]
    french_clause_pack = SourceClausePackV1.create(language="fr", stanza=example_clause_pack.stanza,
                                                    spacy=example_clause_pack.spacy)
    clause_selection = SourceClauseSelectionV1.create(base_selection_digest=selection.selection_digest,
        component_fingerprint=source_clause_component_fingerprint(), language_packs=(french_clause_pack,))
    clause_builder = _normalization_builder(authorization=_authorization(), resource_policy=resource_policy,
        authorization_is_current=lambda: True, source_literal_lanes=lane_set, source_clause_selection=clause_selection,
        source_clause_selection_is_current=lambda: True)
    assert clause_builder.clause_capability is not None and clause_builder.clause_capability.selection == clause_selection
    assert clause_builder.clause_rederiver is not None and clause_builder.clause_rederiver.is_current()
    assert clause_builder.clause_context_provider is not None
    assert material.linguistic_request(request, "stanza").analyzer_manifest == pairs[1].stanza.manifest().contract()
    assert material.predicate_request(request).predicate_event_manifest.language == "fr"
    # A model-selected sentence must retain its proof in every derived lane;
    # a valid source alone cannot opt into an unselected model policy.
    from memorii.core.semantic_ingestion.model_materialization_contracts import (
        ModelAnalysisRouteProjectionV3,
        ModelLinguisticAnalysisRequestV3,
        ModelPredicateEventRequestV3,
        ModelSemanticProposalRequestV3,
        ModelTemporalResolutionRequestV3,
    )
    from memorii.core.semantic_ingestion.model_prepared_source import ModelPreparedSourceV3
    from memorii.core.semantic_ingestion.model_sentence_request import is_verified_model_sentence_request
    from memorii.core.semantic_ingestion.model_sentence_segmentation import ModelSegmentedSource, ModelSentenceSegmenter
    from memorii.core.semantic_ingestion.source_preparation import BootstrapTextPreparationProducer
    from tests.unit.core.semantic_ingestion.test_model_sentence_segmentation import _Model, _policy

    projection = source.semantic_text_projection
    parent, = projection.segments
    sentence_policy = _policy()
    sentence_proof = ModelSentenceSegmenter(policy=sentence_policy, model=_Model([0.001] * len(text))).segment(
        projection=projection, parent_segment_id=parent.segment_id,
    )
    segmentation = ModelSegmentedSource.create(projection=projection, parents=(sentence_proof,))
    owned_segment, = source.segments
    sentence_span = BootstrapTextPreparationProducer._span(
        source.source_id, projection.projection_digest, parent,
        owned_segment.owned_projection_span, owned_segment.owned_segment_span,
    )
    model_source = ModelPreparedSourceV3.create(
        source_id=source.source_id, semantic_text=source.semantic_text,
        semantic_text_projection=projection, source_digest=source.source_digest, semantic_context=source.semantic_context,
        segment_language_routes=source.segment_language_routes, segment_governance_carriers=source.segment_governance_carriers,
        message_admission_carriers=source.message_admission_carriers, governance_carrier_artifact=source.governance_carrier_artifact,
        sentence_spans=(sentence_span,), segments=source.segments, token_spans=source.token_spans,
        detected_proofs=source.detected_proofs, preparation_policy=sentence_policy, segmentation=segmentation,
        status="complete", diagnostics=(),
    )
    with pytest.raises(ValueError, match="sentence policy"):
        CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lane_set).materialize(source=model_source)
    model_material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=resource_policy, lanes=lane_set, model_policy_is_current=lambda value: value == sentence_policy,
    ).materialize(source=model_source)
    model_request, = model_material.runtime_authority.proposal_requests
    assert isinstance(model_request, ModelSemanticProposalRequestV3)
    assert model_request.segment.bootstrap_projection.segmentation_proof == sentence_proof
    assert isinstance(model_material.linguistic_request(model_request, "stanza"), ModelLinguisticAnalysisRequestV3)
    assert isinstance(model_material.predicate_request(model_request), ModelPredicateEventRequestV3)
    assert isinstance(model_material.temporal_request(model_request), ModelTemporalResolutionRequestV3)
    assert not is_verified_model_sentence_request(request)
    assert is_verified_model_sentence_request(model_request)
    assert is_verified_model_sentence_request(model_material.linguistic_request(model_request, "stanza"))
    with pytest.raises(ValueError, match="segmentation proof"):
        ModelAnalysisRouteProjectionV3.create(
            bootstrap_route=child, binding=model_request.segment.bootstrap_projection.binding,
            bootstrap_analysis_provenance=model_request.bootstrap_analysis_provenance,
            segmentation_proof=sentence_proof.model_copy(update={"parent_segment_id": "other"}),
        )
    selected = lane_set.for_route(child)
    pipeline_calls = []

    def track_pipeline(name):
        def run(value):
            pipeline_calls.append(name)
            return _stanza_document(value)
        return run

    selected._pipelines = {"stanza": track_pipeline("ordinary"), "stanza_model_sentence": track_pipeline("model")}
    assert selected.stanza(material.linguistic_request(request, "stanza")) is not None
    assert selected.stanza(model_material.linguistic_request(model_request, "stanza")) is not None
    assert pipeline_calls == ["ordinary", "model"]
    from memorii.core.semantic_ingestion.source_analysis_phase import source_analysis_phase

    pipeline_calls.clear()
    model_lane_request = model_material.linguistic_request(model_request, "stanza")
    ordinary_lane_request = material.linguistic_request(request, "stanza")
    with source_analysis_phase():
        assert selected.stanza_with_raw(model_lane_request, selection_digest="a" * 64)[1] is not None
        assert selected.stanza_with_raw(model_lane_request, selection_digest="b" * 64)[1] is not None
        assert selected.stanza_with_raw(ordinary_lane_request, selection_digest="a" * 64)[1] is not None
    assert pipeline_calls == ["model", "ordinary"]
    selected._pipelines = {"stanza": lambda _text: _stanza_document(), "spacy": lambda _text: _spacy_document()}
    quote_authority = CurrentBootstrapV3QuoteAuthority()
    quote_authority.register(material)
    extractor = StanzaSourceProposalExtractor(
        lambda value, _language: stanza_document_syntax(_stanza_document(value)),
        structure_policies={"fr": structure.policy()},
    )
    candidate = extractor.extract(text=text, language="fr")
    qualified = qualify_detected_stanza_candidates(
        request=request, candidate=candidate, material=material, lanes=lane_set,
        resolve_quote=quote_authority.resolve, projection_quote_verifier=quote_authority, is_current=lambda: True,
    )
    assert qualified is not None and len(qualified.facts) == 1

    class Journal:
        value = None

        def read(self):
            return True, self.value

        def advance(self, *, expected, updated):
            if self.value != expected:
                return False
            self.value = updated
            return True

    attempts = []
    observed_manifests = []

    def dispatch(_request, *, permit):
        assert permit()
        attempts.append(1)
        return ProjectAssertionDispatchResult(outcome="retryable_failure", dispatched=True)

    def recover(_request, manifest):
        observed_manifests.append(manifest)
        return SimpleNamespace(proposal=qualified, artifact_bytes=b"candidate",
                               analyzer_manifest_digest=manifest)

    controller = DetectedLunaStanzaRecovery(
        lanes=lane_set, request_is_authorized=lambda _request: True, dispatch=dispatch, recover=recover,
    )
    result = controller.propose(request=request, journal=Journal())
    assert result is not None and result.origin == "stanza"
    assert len(attempts) == 3 and observed_manifests == [pairs[1].stanza.manifest().contract().manifest_digest]


def test_actual_stanza_and_independent_spacy_produce_matching_bound_clauses():
    stanza_assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    spacy_model = os.environ.get("MEMORII_TEST_SPACY_MODEL")
    if stanza_assets is None or spacy_model is None:
        pytest.skip("requires independently provisioned Stanza and spaCy models")
    spacy_root = Path(spacy_model)
    files = tuple(sorted((path.relative_to(spacy_root).as_posix(), sha256(path.read_bytes()).hexdigest())
                         for path in spacy_root.rglob("*") if path.is_file()))
    stanza_manifest = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    spacy_manifest = AnalyzerAssetManifest(
        analyzer_id="spacy-independent-test", analyzer_kind="spacy", library_version="3.8.14",
        adapter_version="test", supported_languages=("en",),
        processor_configuration=("tokenize", "pos", "lemma", "depparse", "ner"),
        files=files, distribution_wheel_sha256="d" * 64,
    )
    syntax = LiteralStructurePolicy(
        subject_dependencies=frozenset({"nsubj"}), object_dependencies=frozenset({"obj", "dobj"}),
        argument_dependencies=frozenset({"compound", "det"}), terminal_punctuation=frozenset({"."}),
    )
    resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(
        resource_policy=resource_policy, language="en",
        stanza_pack=SourceLiteralAnalyzerPack(stanza_manifest, Path(stanza_assets), syntax),
        spacy_pack=SourceLiteralAnalyzerPack(spacy_manifest, spacy_root, syntax),
    )
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:real-literal-lane", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lanes).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    stanza = lanes.stanza(material.linguistic_request(request, "stanza"))
    spacy = lanes.spacy(material.linguistic_request(request, "spacy"))
    assert len(stanza.clauses) == len(spacy.clauses) == 1
    assert stanza.analyzer_fingerprint != spacy.analyzer_fingerprint
    assert stanza.clauses[0].predicate_span == spacy.clauses[0].predicate_span
    assert {arg.grammatical_role: arg.source_span for arg in stanza.clauses[0].arguments} == {
        arg.grammatical_role: arg.source_span for arg in spacy.clauses[0].arguments
    }
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    candidate = StanzaSourceProposalExtractor(
        lambda value, _language: stanza_document_syntax(lanes._pipeline("stanza")(value)),
        structure_policies={"en": syntax},
    ).extract(text=text, language="en")
    qualified = qualify_detected_stanza_candidates(
        request=request, candidate=candidate, material=material, lanes=lanes,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes, is_current=lambda: True,
    )
    assert qualified is not None and qualified.facts[0].predicate_id == "repaired"
    split_text = "Daniel Wu owns the Juniper Landing project."
    split_source = build_bootstrap_freeform_prepared_source(
        source_id="source:real-stanza-split", source_text=split_text,
        source_digest=sha256(split_text.encode()).hexdigest(),
    )
    split_material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lanes).materialize(
        source=split_source,
    )
    split_request, = split_material.runtime_authority.proposal_requests
    assert lanes.stanza(split_material.linguistic_request(split_request, "stanza")) is None
