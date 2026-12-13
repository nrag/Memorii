from __future__ import annotations

import json

import pytest
from memorii.core.semantic_ingestion.relationship_prompts import (
    parse_catalogue,
    parse_links,
    relationship_contract,
    render_relationship,
)
from pydantic import ValidationError


def test_catalogue_render_and_strict_decode() -> None:
    observation = {"source_text": "Ana mira el faro.", "mentions": [], "suggestions": [], "context": []}
    rendered = render_relationship("catalogue", observation)
    assert json.loads(rendered.user) == observation
    assert relationship_contract("catalogue").model_defaults.max_tokens == 3072
    assert parse_catalogue('{"mentions":[{"quote":"Ana","occurrence":1,"label":null}]}').mentions[0].quote == "Ana"
    with pytest.raises(ValidationError):
        parse_catalogue('{"mentions":[{"quote":"Ana","occurrence":1}]}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        parse_catalogue('{"mentions":[],"mentions":[]}')
    with pytest.raises(ValueError, match="sanitization"):
        render_relationship("catalogue", {**observation, "api_key": "secret"})
    with pytest.raises(ValueError):
        render_relationship("catalogue", {**observation, "mentions": [{"quote": "Ana"}]})


def test_links_render_and_strict_decode() -> None:
    observation = {"source_text": "Ana mira el faro.", "mentions": [], "context": []}
    assert json.loads(render_relationship("links", observation).user) == observation
    link = {"subject": 1, "object": 2, "predicate": "mira", "evidence": "Ana mira el faro.",
            "occurrence": 1, "polarity": "positive", "modality": "asserted", "attribution": None}
    assert parse_links(json.dumps({"relationships": [link]})).relationships[0].object == 2
    for invalid in ({**link, "attribution": 65}, {**link, "subject": 0}, {**link, "modality": "guessed"}):
        with pytest.raises(ValidationError):
            parse_links(json.dumps({"relationships": [invalid]}))
    with pytest.raises(ValidationError):
        parse_links(json.dumps({"relationships": [link] * 49}))
    with pytest.raises(ValueError, match="unsupported"):
        relationship_contract("other")
