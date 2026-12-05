"""Stanza's single-sentence mode is only used for a proved V3 child."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from memorii.core.memory_evolution.source_graph_parser import stanza_document_syntax
from memorii.core.semantic_ingestion.linguistic_adapters import load_stanza_pipeline
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.model_materialization_contracts import ModelSemanticProposalRequestV3
from memorii.core.semantic_ingestion.model_sentence_request import is_verified_model_sentence_request
from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy
from memorii.core.semantic_ingestion.stanza_source_proposals import StanzaSourceProposalExtractor


def test_subclass_cannot_opt_into_proven_sentence_mode():
    class ForgedRequest(ModelSemanticProposalRequestV3):
        @classmethod
        def model_validate(cls, _value, **_kwargs):
            return cls.model_construct()

    assert not is_verified_model_sentence_request(ForgedRequest.model_construct())
    assert not is_verified_model_sentence_request(SimpleNamespace())


def test_plain_class_call_never_invokes_presegmented_stanza():
    calls = []
    extractor = StanzaSourceProposalExtractor(
        lambda _text, _language: calls.append("ordinary") or (),
        analyze_presegmented=lambda _text, _language: calls.append("presegmented") or (),
        structure_policies={"en": LiteralStructurePolicy(
            subject_dependencies=frozenset({"nsubj"}), object_dependencies=frozenset({"obj"}),
            argument_dependencies=frozenset({"compound"}), terminal_punctuation=frozenset({"."}),
        )},
    )
    extractor.extract(text="Dr. Wu works. Another sentence follows.", language="en")
    assert calls == ["ordinary"]


def test_real_stanza_keeps_proven_single_child_name_together():
    assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if not assets:
        pytest.skip("requires verified offline Stanza assets")
    manifest = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    text = "Daniel Wu owns the Juniper Landing project."
    ordinary = load_stanza_pipeline(manifest=manifest, asset_root=Path(assets), language="en", package="default_fast")
    selected = load_stanza_pipeline(
        manifest=manifest, asset_root=Path(assets), language="en", package="default_fast", presegmented_sentence=True,
    )
    assert len(tuple(stanza_document_syntax(ordinary(text)))) == 2
    sentences = tuple(stanza_document_syntax(selected(text)))
    assert len(sentences) == 1
    assert any(name.start == 0 and name.end == len("Daniel Wu") for name in sentences[0].names)
