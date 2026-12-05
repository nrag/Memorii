"""Captured Stanza-only sources do not invent a source language."""
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.stanza_only_capture import (
    StanzaOnlyCapturedSourceV1,
    decode_stanza_only_capture,
    encode_stanza_only_capture,
)


def test_capture_binds_source_and_selection_without_a_language():
    value = StanzaOnlyCapturedSourceV1.for_source(source_id="source", source_digest="a" * 64,
        source_text="Lina curates Orion.", selection_digest="b" * 64)
    assert value.source_text_digest == sha256(b"Lina curates Orion.").hexdigest()
    assert decode_stanza_only_capture(encode_stanza_only_capture(value)) == value
    assert "language" not in type(value).model_fields
    with pytest.raises(ValueError):
        StanzaOnlyCapturedSourceV1.model_validate(value.model_dump() | {"source_text_digest": "c" * 64})
