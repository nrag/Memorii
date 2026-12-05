"""Language-neutral source preparation for a captured Hermes user turn."""
from __future__ import annotations

from hashlib import sha256
from typing import Literal, Self

from pydantic import Field

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import _ContentAddressedContract, canonical_contract_value


class StanzaOnlyCapturedSourceV1(_ContentAddressedContract):
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_text_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.stanza-only-captured-source.v1"
    _digest_field = "preparation_fingerprint"

    @classmethod
    def for_source(cls, *, source_id: str, source_digest: str, source_text: str, selection_digest: str) -> Self:
        if not source_text:
            raise ValueError("captured source text is empty")
        return super().create(schema_version=1, source_id=source_id, source_digest=source_digest,
            source_text_digest=sha256(source_text.encode("utf-8")).hexdigest(), selection_digest=selection_digest)


def encode_stanza_only_capture(value: StanzaOnlyCapturedSourceV1) -> bytes:
    checked = StanzaOnlyCapturedSourceV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.stanza-only-capture.v1",
                               "payload": canonical_contract_value(checked)})


def decode_stanza_only_capture(raw: bytes) -> StanzaOnlyCapturedSourceV1:
    value = decode_typed_value(raw)
    if not isinstance(value, dict) or set(value) != {"schema", "payload"} or value["schema"] != "memorii.semantic-ingestion.stanza-only-capture.v1":
        raise ValueError("invalid captured source envelope")
    result = StanzaOnlyCapturedSourceV1.model_validate(value["payload"])
    if encode_stanza_only_capture(result) != raw:
        raise ValueError("noncanonical captured source envelope")
    return result
