"""Typed source-mention evidence; this alone grants no publication authority."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    _ContentAddressedContract,
    canonical_contract_value,
    contract_digest,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import (
    MentionAnalyzerSelection,
    SourceMentionObservation,
)


def _mention_coordinate(observation: SourceMentionObservation) -> str:
    return contract_digest(b"memorii.semantic-ingestion.source-mention-coordinate.v1", {
        "source_id": observation.source_id, "source_digest": observation.source_digest,
        "preparation_fingerprint": observation.preparation_fingerprint, "segment_id": observation.segment_id,
        "source_span": canonical_contract_value(observation.source_span),
    })


class SourceObservedMentionV1(_ContentAddressedContract):
    """A mention of one source; type suggestions and global identity are unverified."""

    schema_version: Literal[1]
    operation_fence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    mention_coordinate: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection: MentionAnalyzerSelection
    bundle: RawAnalysisBundleV1
    observation: SourceMentionObservation
    record_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-observed-mention.v1"
    _digest_field = "record_digest"

    @classmethod
    def for_observation(
        cls, *, operation_fence_digest: str, selection: MentionAnalyzerSelection,
        bundle: RawAnalysisBundleV1, observation: SourceMentionObservation,
    ) -> SourceObservedMentionV1:
        return super().create(schema_version=1, operation_fence_digest=operation_fence_digest,
                              mention_coordinate=_mention_coordinate(observation), selection=selection,
                              bundle=bundle, observation=observation)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        observed, selected = self.observation, self.selection
        identity = (selected.source_id, selected.source_digest, selected.preparation_fingerprint, selected.segment_id)
        stanza = tuple(item for item in self.bundle.stanza.analysis.mentions
                       if item.mention_digest == observed.stanza_mention_digest)
        spacy = tuple(item for item in self.bundle.spacy.analysis.mentions
                      if item.mention_digest == observed.spacy_mention_digest)
        if (self.mention_coordinate != _mention_coordinate(observed)
                or observed.selection_digest != selected.selection_digest
                or observed.raw_bundle_digest != self.bundle.bundle_digest
                or self.bundle.selection_digest != selected.capability_digest
                or (self.bundle.source_id, self.bundle.source_digest, self.bundle.preparation_fingerprint,
                    self.bundle.segment_id) != identity
                or (observed.source_id, observed.source_digest, observed.preparation_fingerprint,
                    observed.segment_id) != identity
                or (self.bundle.stanza.analysis.analyzer_manifest_digest,
                    self.bundle.stanza.analysis.analyzer_fingerprint)
                != (selected.stanza_manifest_digest, selected.stanza_fingerprint)
                or (self.bundle.spacy.analysis.analyzer_manifest_digest,
                    self.bundle.spacy.analysis.analyzer_fingerprint)
                != (selected.spacy_manifest_digest, selected.spacy_fingerprint)
                or len(stanza) != 1 or len(spacy) != 1
                or any(item.kind != "named_entity" or item.source_span != observed.source_span
                       for item in (*stanza, *spacy))
                or observed.proposed_types != tuple(sorted({item.entity_label for item in (*stanza, *spacy)
                                                           if item.entity_label}))):
            raise ValueError("source mention differs from its source evidence")
        return self


def encode_source_observed_mention(record: SourceObservedMentionV1) -> bytes:
    checked = SourceObservedMentionV1.model_validate(record.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-mention-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_observed_mention(payload: bytes) -> SourceObservedMentionV1:
    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.source-mention-codec.v1"):
        raise ValueError("invalid source mention envelope")
    record = SourceObservedMentionV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_source_observed_mention(record) != payload:
        raise ValueError("noncanonical source mention record")
    return record
