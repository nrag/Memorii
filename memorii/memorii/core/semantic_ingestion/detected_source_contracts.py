"""Versioned source-derived language evidence; historical V1 contracts remain unchanged."""

from __future__ import annotations

from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    decode_typed_value,
    encode_typed_value,
    encode_typed_value_with_spans,
)
from memorii.core.semantic_ingestion.canonical_evidence_arena import (
    CANONICAL_CODEC_REVISION,
    CANONICAL_PROFILE_REVISION,
    CanonicalCodecResult,
    CanonicalEvidenceArena,
    CanonicalMemberEvidence,
    CanonicalMemberIndex,
)
from memorii.core.semantic_ingestion.contracts import (
    LanguageCandidate,
    PreparedSegment,
    PreparedSource,
    SegmentLanguageRoute,
    canonical_contract_value,
    contract_digest,
    restore_closed_wire_enums,
)


class BootstrapDetectedSegmentLanguageRoute(BaseModel):
    """V2 source-derived language evidence bound to one exact child segment."""

    schema_id: Literal["memorii.semantic_ingestion.bootstrap_detected_segment_language_route"]
    schema_version: Literal[2]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_projection_id: str = Field(min_length=1)
    semantic_projection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    parent_projection_segment_id: str = Field(min_length=1)
    segment_id: str = Field(min_length=1)
    segment_text_artifact_id: str = Field(min_length=1)
    segment_text_artifact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_text_content_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    prepared_segment_index: int = Field(ge=0)
    unicode_scalar_start: int = Field(ge=0)
    unicode_scalar_end: int = Field(ge=1)
    utf8_byte_start: int = Field(ge=0)
    utf8_byte_end: int = Field(ge=1)
    raw_segment_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    profile_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_admission_evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    detector_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    minimum_probability_ppm: int = Field(ge=0, le=1_000_000)
    minimum_margin_ppm: int = Field(ge=0, le=1_000_000)
    candidates: tuple[LanguageCandidate, ...] = Field(min_length=1)
    selected_language: str = Field(min_length=1)
    manifest_route: SegmentLanguageRoute
    route_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    route_evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_route(self) -> BootstrapDetectedSegmentLanguageRoute:
        ordered = tuple(sorted(self.candidates, key=lambda item: (-item.probability_ppm, item.language)))
        top = self.candidates[0]
        runner_up = self.candidates[1].probability_ppm if len(self.candidates) > 1 else 0
        if (self.unicode_scalar_end <= self.unicode_scalar_start or self.utf8_byte_end <= self.utf8_byte_start
                or self.candidates != ordered or len({item.language for item in self.candidates}) != len(self.candidates)
                or any(item.model_fingerprint != self.detector_fingerprint for item in self.candidates)
                or top.language != self.selected_language or top.probability_ppm < self.minimum_probability_ppm
                or top.probability_ppm - runner_up < self.minimum_margin_ppm):
            raise ValueError("detected segment route has invalid source coordinates or decision")
        generic = self.manifest_route
        if (generic.route_digest != self.route_digest or generic.source_id != self.source_id
                or generic.source_digest != self.source_digest or generic.segment_id != self.segment_id
                or generic.parent_projection_segment_id != self.parent_projection_segment_id
                or generic.segment_text_artifact_id != self.segment_text_artifact_id
                or generic.segment_text_artifact_digest != self.segment_text_artifact_digest
                or generic.segment_text_content_digest != self.segment_text_content_digest
                or generic.declared_language is not None or generic.selected_language != self.selected_language
                or generic.candidates != self.candidates or generic.router_manifest_fingerprint != self.detector_fingerprint
                or generic.routing_policy_fingerprint != self.profile_selection_digest
                or generic.minimum_probability_ppm != self.minimum_probability_ppm
                or generic.minimum_margin_ppm != self.minimum_margin_ppm):
            raise ValueError("detected language evidence does not bind its exact generic route")
        if self.route_evidence_digest != contract_digest(
            b"bootstrap_detected_segment_language_route.v2", self.model_dump(mode="python", exclude={"route_evidence_digest"}),
        ):
            raise ValueError("detected segment language route digest mismatch")
        return self

    @classmethod
    def create(cls, **values: object) -> BootstrapDetectedSegmentLanguageRoute:
        body = dict(values)
        candidates = body.get("candidates")
        if isinstance(candidates, tuple):
            body["candidates"] = tuple(
                candidate.model_dump(mode="python") if isinstance(candidate, LanguageCandidate) else candidate
                for candidate in candidates
            )
        generic = body.get("manifest_route")
        if isinstance(generic, SegmentLanguageRoute):
            body["manifest_route"] = generic.model_dump(mode="python")
            body["route_digest"] = generic.route_digest
        return cls(**{**values, "route_digest": body["route_digest"]}, route_evidence_digest=contract_digest(
            b"bootstrap_detected_segment_language_route.v2", body,
        ))


class BootstrapDetectedSegmentProof(BaseModel):
    """Retain detector evidence alongside the exact source bytes it classified."""

    schema_id: Literal["memorii.semantic_ingestion.bootstrap_detected_segment_proof"]
    schema_version: Literal[2]
    route: BootstrapDetectedSegmentLanguageRoute
    raw_segment_bytes: bytes = Field(min_length=1)
    proof_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @property
    def segment_id(self) -> str:
        return self.route.segment_id

    @model_validator(mode="after")
    def validate_proof(self) -> BootstrapDetectedSegmentProof:
        try:
            text = self.raw_segment_bytes.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("detected segment proof has invalid UTF-8") from error
        if (sha256(self.raw_segment_bytes).hexdigest() != self.route.raw_segment_digest
                or len(self.raw_segment_bytes) != self.route.utf8_byte_end - self.route.utf8_byte_start
                or len(text) != self.route.unicode_scalar_end - self.route.unicode_scalar_start):
            raise ValueError("detected segment proof does not bind exact source bytes")
        if self.proof_digest != contract_digest(
            b"bootstrap_detected_segment_proof.v2", self.model_dump(mode="python", exclude={"proof_digest"}),
        ):
            raise ValueError("detected segment proof digest mismatch")
        return self

    @classmethod
    def create(cls, **values: object) -> BootstrapDetectedSegmentProof:
        body = dict(values)
        if isinstance(body.get("route"), BootstrapDetectedSegmentLanguageRoute):
            body["route"] = body["route"].model_dump(mode="python")
        return cls(**values, proof_digest=contract_digest(b"bootstrap_detected_segment_proof.v2", body))



class PreparedSegmentV2(PreparedSegment):
    language_route: SegmentLanguageRoute

    @model_validator(mode="after")
    def validate_segment(self) -> PreparedSegmentV2:
        PreparedSegment.validate_segment(self)
        return self


class PreparedSourceV2(PreparedSource):
    """A V1-compatible source plus separately retained detector proofs."""

    segments: tuple[PreparedSegmentV2, ...]
    detected_proofs: tuple[BootstrapDetectedSegmentProof, ...] = Field(exclude=True)

    @model_validator(mode="after")
    def validate_prepared_source(self) -> PreparedSourceV2:
        PreparedSource.validate_prepared_source(self)
        if self.segment_proofs or len(self.detected_proofs) != len(self.segments):
            raise ValueError("detected source requires one detached proof per segment")
        for index, (segment, generic, proof) in enumerate(zip(
            self.segments, self.segment_language_routes.routes, self.detected_proofs, strict=True,
        )):
            route = proof.route
            start, end = segment.owned_projection_span.start, segment.owned_projection_span.end
            text = self.semantic_text[start:end]
            prefix = self.semantic_text[:start]
            raw = text.encode("utf-8")
            if (route.manifest_route != generic or segment.language_route != generic
                    or route.prepared_segment_index != index or route.segment_id != segment.segment_id
                    or route.semantic_projection_id != self.semantic_text_projection.projection_text_artifact.artifact_id
                    or route.semantic_projection_digest != self.semantic_text_projection.projection_digest
                    or route.unicode_scalar_start != start or route.unicode_scalar_end != end
                    or route.utf8_byte_start != len(prefix.encode("utf-8"))
                    or route.utf8_byte_end != len((prefix + text).encode("utf-8"))
                    or route.raw_segment_digest != sha256(raw).hexdigest()
                    or segment.owned_projection_span.substring_digest != sha256(raw).hexdigest()
                    or segment.owned_segment_span.substring_digest != sha256(raw).hexdigest()
                    or proof.raw_segment_bytes != raw):
                raise ValueError("detached detector proof does not bind the exact prepared child")
        return self


def validate_detected_source_admission(source: PreparedSourceV2, *, evidence_digest: str) -> None:
    """Join the revalidated source and all detector proofs to retained admission."""
    if any(proof.route.source_admission_evidence_digest != evidence_digest for proof in source.detected_proofs):
        raise ValueError("detector proof does not bind retained source admission evidence")


def validated_v1_graph_view(source: PreparedSourceV2) -> PreparedSource:
    """Project a fully revalidated source to the unchanged V1 graph carrier.

    The storage owner must first revalidate the detached admission-proof join.
    """
    source = PreparedSourceV2.model_validate({
        **source.model_dump(mode="python"),
        "detected_proofs": tuple(proof.model_dump(mode="python") for proof in source.detected_proofs),
    })
    view = PreparedSource.model_validate(source.model_dump(mode="python"))
    if view.preparation_fingerprint != source.preparation_fingerprint:
        raise ValueError("detected source V1 view changed preparation identity")
    return view


def encode_prepared_source_v2(source: PreparedSourceV2) -> bytes:
    """Encode the explicit V2 arm without changing the historical V1 codec."""
    value = PreparedSourceV2.model_validate({
        **source.model_dump(mode="python"),
        "detected_proofs": tuple(proof.model_dump(mode="python") for proof in source.detected_proofs),
    })
    return encode_typed_value({"kind": "detected_prepared_source", "version": 2,
                               "payload": value.model_dump(mode="python"),
                               "proofs": tuple(proof.model_dump(mode="python") for proof in value.detected_proofs)})


def encode_prepared_source_v2_result(
    source: PreparedSourceV2, *, canonical_staging: CanonicalEvidenceArena | None = None,
) -> CanonicalCodecResult[PreparedSourceV2]:
    payload = canonical_contract_value(source.model_dump(mode="python"))
    proofs = tuple(canonical_contract_value(proof) for proof in source.detected_proofs)
    validated = PreparedSourceV2.model_validate(restore_closed_wire_enums({**payload, "detected_proofs": proofs}))
    wire, spans = encode_typed_value_with_spans({"kind": "detected_prepared_source", "version": 2,
                                                 "payload": payload, "proofs": proofs})
    domain = b"memorii.semantic-ingestion.detected-prepared-source.v2"
    provenance = ("transport", "domain", "content_digest")
    result = CanonicalCodecResult(
        contract=validated, canonical_contract_bytes=wire,
        canonical_member_index=CanonicalMemberIndex(contract_type=f"{type(source).__module__}.{type(source).__qualname__}",
                                                   member_paths=len(spans), canonical_digest=sha256(wire).hexdigest()),
        validation_provenance=provenance,
        member_evidence=tuple(CanonicalMemberEvidence(
            path=span.path, begin=span.begin, end=span.end, member_digest=sha256(wire[span.begin:span.end]).hexdigest(),
            member_type=span.value_type, domain=domain, profile_revision=CANONICAL_PROFILE_REVISION,
            codec_revision=CANONICAL_CODEC_REVISION, schema="detected_prepared_source.v2", provenance=provenance,
        ) for span in spans), domain=domain,
    )
    if canonical_staging is not None:
        canonical_staging.admit_success(
            canonical_contract_bytes=wire, concrete_contract_type=PreparedSourceV2,
            profile_revision=CANONICAL_PROFILE_REVISION, codec_revision=CANONICAL_CODEC_REVISION,
            domain=domain, result=result,
        )
    return result


def decode_prepared_source_v2(
    wire: bytes, *, max_nodes: int | None = None, max_depth: int | None = None,
) -> PreparedSourceV2:
    value = decode_typed_value(wire, max_nodes=max_nodes, max_depth=max_depth)
    if (not isinstance(value, dict) or set(value) != {"kind", "version", "payload", "proofs"}
            or value["kind"] != "detected_prepared_source" or value["version"] != 2):
        raise ValueError("detected prepared source envelope is invalid")
    if not isinstance(value["payload"], dict):
        raise ValueError("detected prepared source payload is invalid")
    source = PreparedSourceV2.model_validate(restore_closed_wire_enums({**value["payload"], "detected_proofs": value["proofs"]}))
    if encode_prepared_source_v2(source) != wire:
        raise ValueError("detected prepared source envelope is not canonical")
    return source
