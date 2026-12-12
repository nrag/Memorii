"""Context prompt visibility and strict output transport checks."""

import json

import pytest
from memorii.core.semantic_ingestion.context_prompts import (
    SchemaHint,
    parse_normalization,
    parse_verification,
    render_phrases,
    render_review,
)
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion
from pydantic import ValidationError


def test_phrases_use_quote_only_and_render_hints() -> None:
    rendered = render_phrases(
        "Lina curates Orion.",
        (MentionSuggestion(1001, "Lina", 1),),
        (SchemaHint(name="Lina", type_label="person", predicates=("curates",)),),
    )
    data = json.loads(rendered.user)
    assert data["suggestions"] == [{"quote": "Lina", "occurrence": 1}]
    assert data["context"][0]["predicates"] == ["curates"]
    assert "1001" not in rendered.user


def test_review_render_and_sanitization() -> None:
    observation = {"source_text": "Lina curates Orion.", "relationships": [{
        "index": 1, "subject": "Lina", "subject_occurrence": 1, "object": "Orion",
        "object_occurrence": 1, "predicate": "curates", "polarity": "positive",
        "modality": "asserted", "basis": "direct", "attribution": None,
        "interval": {"precision": "unknown", "start": None, "end": None},
        "evidence": "Lina curates Orion",
    }]}
    assert json.loads(render_review("verify", observation).user) == observation
    normalized = {**observation, "entities": [{"index": 1, "quote": "Lina", "occurrence": 1,
                                               "type_label": None}], "context": []}
    assert json.loads(render_review("normalize", normalized).user) == normalized
    with pytest.raises(ValueError):
        render_review("verify", {**observation, "api_key": "secret"})


def test_strict_response_codecs() -> None:
    assert parse_normalization('{"entities":[],"relationships":[]}').entities == []
    assert parse_verification('{"decisions":[]}').decisions == []
    for payload in (
        '{"entities":[],"entities":[],"relationships":[]}',
        '{"entities":[{"index":1,"index":2,"label":null}],"relationships":[]}',
        '{"entities":[{"index":NaN,"label":null}],"relationships":[]}',
        '{"entities":[{"index":"1","label":null}],"relationships":[]}',
    ):
        with pytest.raises((ValueError, ValidationError)):
            parse_normalization(payload)
