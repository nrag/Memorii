"""Journal-bound source event states, including mention-only outcomes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord, CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_observation import SourceEventObservation
from memorii.core.semantic_ingestion.source_event_state_overlay import SourceEventStateOverlayV1
from memorii.core.semantic_ingestion.source_event_state_records import SourceObservedEventStateV1


def event_mention_matches_selected_proposal(*, observation: SourceEventObservation,
    bundle: RawAnalysisBundleV1, proposal: BootstrapNormalizedProposalV3) -> bool:
    """Compare a selected mention with the independently captured event coordinates.

    This is a source-span comparison, not authorization to publish a state. A
    persisted event additionally needs a valid selected-outcome journal.
    """
    if proposal.segment_id != observation.segment_id:
        return False
    event = observation.event
    expected_digest = sha256(event.quote.encode("utf-8")).hexdigest()
    by_lane = tuple(tuple(token.source_span for token in lane.analysis.tokens
                          if event.start <= token.source_span.projection_span.start
                          and token.source_span.projection_span.end <= event.end)
                    for lane in (bundle.stanza, bundle.spacy))
    if any(not references for references in by_lane):
        return False
    references = tuple(reference for lane in by_lane for reference in lane)
    for mention in proposal.mentions:
        span = mention.mention_span
        if (mention.mention_quote != event.quote or span.source_reference != event.quote
                or span.source_id != observation.source_id
                or (span.projection_span.start, span.projection_span.end, span.projection_span.substring_digest)
                != (event.start, event.end, expected_digest)):
            continue
        if all((ref.source_id, ref.projection_digest, ref.projection_segment_id, ref.retained_text_artifact,
                ref.text_mapping_proof, ref.projection_span.artifact, ref.segment_local_span.artifact)
               == (span.source_id, span.projection_digest, span.projection_segment_id, span.retained_text_artifact,
                   span.text_mapping_proof, span.projection_span.artifact, span.segment_local_span.artifact)
               and ref.segment_local_span.start - ref.projection_span.start
               == span.segment_local_span.start - span.projection_span.start
               and ref.segment_local_span.end - ref.projection_span.end
               == span.segment_local_span.end - span.projection_span.end
               for ref in references):
            return True
    return False


def selected_event_mention(*, record: SourceObservedEventStateV1, proposal: BootstrapNormalizedProposalV3,
                           progress: LunaRecoveryDispatchProgressV3) -> bool:
    """Bind an exact selected event mention to independently captured source tokens."""
    if (progress.proposal is None or progress.proposal.origin not in {"luna", "stanza"}
            or (progress.proposal.outcome == "mentions" and (proposal.status != "abstained" or proposal.operation_members))
            or (progress.proposal.outcome == "operations" and proposal.status != "complete")):
        return False
    return event_mention_matches_selected_proposal(observation=record.observation, bundle=record.bundle,
                                                   proposal=proposal)


def selected_event_fact(*, record: SourceObservedEventStateV1, proposal, progress: LunaRecoveryDispatchProgressV3) -> bool:
    """Retain the existing fact-backed event path in a mixed V3 source."""
    if (progress.proposal is None or progress.proposal.origin not in {"luna", "stanza"}
            or progress.proposal.outcome != "operations" or proposal.status != "complete"
            or proposal.segment_id != record.observation.segment_id):
        return False
    observation = record.observation
    for fact in proposal.operation_members:
        if (not isinstance(fact, BootstrapProposalFactV3) or fact.polarity != "positive"
                or fact.commitment != "asserted" or fact.attributed_to_mention_digest is not None
                or fact.temporal_qualifiers):
            continue
        anchor = fact.predicate_anchor.span.projection_span
        assertion = fact.assertion.span.projection_span
        if ((anchor.start, anchor.end, fact.predicate_anchor.quote)
                == (observation.event.start, observation.event.end, observation.event.quote)
                and assertion.start <= observation.assertion.start < observation.assertion.end <= assertion.end):
            return True
    return False


class SourceEventStateOverlayV2(_ContentAddressedContract):
    """Keep V1 analyzer evidence and the exact selected V3 outcome journal."""

    schema_version: Literal[2]
    evidence: SourceEventStateOverlayV1
    journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-state-overlay.v2"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=2, **values)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        payload = self.evidence.core.proposal_payload
        if validate_luna_recovery_publication(self.journal.model_dump(mode="json"), payload) != self.journal:
            raise ValueError("event state lacks its selected dispatch journal")
        progress = self.journal.segments if isinstance(self.journal, LunaRecoveryDispatchBatchV3) else (self.journal,)
        if len(progress) != len(payload.normalized_proposals):
            raise ValueError("event state lacks per-segment selected outcomes")
        by_segment = {proposal.segment_id: (proposal, selected) for proposal, selected in
                      zip(payload.normalized_proposals, progress, strict=True)}
        if len(by_segment) != len(payload.normalized_proposals):
            raise ValueError("event state proposal segments repeat")
        for record in self.evidence.states:
            pair = by_segment.get(record.observation.segment_id)
            if pair is None or not (selected_event_mention(record=record, proposal=pair[0], progress=pair[1])
                                    or selected_event_fact(record=record, proposal=pair[0], progress=pair[1])):
                raise ValueError("source event was not selected as an exact event mention")
        return self


class SourceEventStatePublicationV2(_ContentAddressedContract):
    schema_version: Literal[2]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceEventStateOverlayV2
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-state-publication.v2"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                    overlay: SourceEventStateOverlayV2) -> Self:
        return super().create(schema_version=2, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            atomic_request_digest=request.request_digest, operation_fence_binding=request.operation_fence_binding,
            publication_generation=request.expected_operation_generation + 1, request=request, overlay=overlay)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        request = self.request
        if (self.recovery_key_digest != request.bootstrap_recovery_key.recovery_key_digest
                or self.atomic_request_digest != request.request_digest
                or self.operation_fence_binding != request.operation_fence_binding
                or self.publication_generation != request.expected_operation_generation + 1
                or self.overlay.evidence.core != request.normalization_request_core):
            raise ValueError("source event V2 publication differs from its request")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self.request != request:
            raise ValueError("source event V2 publication request is substituted")


def encode_event_state_publication_v2(value: SourceEventStatePublicationV2) -> bytes:
    checked = SourceEventStatePublicationV2.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_event_state_publication", "version": 2,
                               "payload": canonical_contract_value(checked)})


def decode_event_state_publication_v2(raw: bytes) -> SourceEventStatePublicationV2:
    envelope = decode_typed_value(raw)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_event_state_publication" or envelope["version"] != 2):
        raise ValueError("invalid event state V2 publication envelope")
    result = SourceEventStatePublicationV2.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_event_state_publication_v2(result) != raw:
        raise ValueError("noncanonical event state V2 publication")
    return result


def event_state_publication_record_v2(publication: SourceEventStatePublicationV2, *, timestamp: datetime) -> CanonicalMemoryRecord:
    checked = SourceEventStatePublicationV2.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(memory_id="semantic_ingestion:event-state-publication-v2:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_event_state_publication_v2(checked).hex(),
        "publication_digest": checked.publication_digest}, status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_event_state_publication_v2", timestamp=timestamp,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def decode_event_state_publication_record_v2(record: CanonicalMemoryRecord) -> SourceEventStatePublicationV2:
    if (record.source_kind != "semantic_ingestion_event_state_publication_v2" or record.domain is not MemoryDomain.EXECUTION
            or record.status is not CommitStatus.COMMITTED or record.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}):
        raise ValueError("invalid event state V2 publication record")
    result = decode_event_state_publication_v2(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != "semantic_ingestion:event-state-publication-v2:" + result.recovery_key_digest
            or record.content["publication_digest"] != result.publication_digest):
        raise ValueError("event state V2 record identity differs")
    return result


def verify_event_state_publication_v2(*, publication: SourceEventStatePublicationV2,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, retained_source: object,
    retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceEventStateOverlayV2],
) -> SourceEventStateOverlayV2:
    checked = SourceEventStatePublicationV2.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    key = request.bootstrap_recovery_key
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (key.source_id, key.source_digest, key.preparation_fingerprint):
        raise ValueError("event state V2 differs from the retained source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, SourceEventStateOverlayV2) or rebuilt != checked.overlay:
        raise ValueError("event state V2 does not match independently reconstructed evidence")
    return rebuilt
