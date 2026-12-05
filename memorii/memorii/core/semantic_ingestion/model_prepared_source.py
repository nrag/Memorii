"""Explicit V3 prepared-source contract for model-selected segmentation.

This distinct wire arm retains the actual model policy and never constructs a
historical V1 ``PreparedSource``. Publication and replay owners must enroll
and verify its policy, model assets, admission and detector proofs separately.
"""

from __future__ import annotations

from hashlib import sha256
from itertools import groupby
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    decode_typed_value,
    encode_typed_value,
    encode_typed_value_with_spans,
)
from memorii.core.memory_evolution.models import SourceObservation
from memorii.core.semantic_ingestion.canonical_evidence_arena import (
    CANONICAL_CODEC_REVISION,
    CANONICAL_PROFILE_REVISION,
    CanonicalCodecResult,
    CanonicalEvidenceArena,
    CanonicalMemberEvidence,
    CanonicalMemberIndex,
)
from memorii.core.semantic_ingestion.contracts import (
    GovernanceCarrierArtifact,
    LanguageCandidate,
    MessageAdmissionCarrierSet,
    PreparedSegment,
    SegmentGovernanceCarrierSet,
    SegmentLanguageRoute,
    SegmentLanguageRouteSet,
    SourceSemanticContext,
    SourceSemanticTextProjection,
    SourceSpanReference,
    _contained_text_span,
    _validate_route_span,
    canonical_contract_value,
    contract_digest,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentProof
from memorii.core.semantic_ingestion.model_sentence_segmentation import (
    ModelSegmentedSource,
    SentenceSegmentationPolicy,
    SentenceSourceRange,
)

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_DOMAIN = b"memorii.semantic-ingestion.model-prepared-source.v3"
_PARTIAL_DOMAIN = b"memorii.semantic-ingestion.model-partial-prepared-source.v4"
_EMPTY_ROUTES_DOMAIN = b"memorii.semantic-ingestion.empty-model-language-routes.v1"


class ModelEmptyLanguageRouteSetV1(BaseModel):
    """Explicitly record that no source child had a selected language route."""

    schema_id: Literal["memorii.semantic_ingestion.empty_model_language_routes"]
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: _Digest
    routes: tuple[()] = ()
    route_set_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _identity(self) -> Self:
        if self.route_set_digest != contract_digest(_EMPTY_ROUTES_DOMAIN, self.model_dump(mode="python", exclude={"route_set_digest"})):
            raise ValueError("empty language route set digest mismatch")
        return self

    @classmethod
    def create(cls, *, source_id: str, source_digest: str) -> Self:
        body = {"schema_id": "memorii.semantic_ingestion.empty_model_language_routes", "schema_version": 1,
                "source_id": source_id, "source_digest": source_digest, "routes": ()}
        return cls(**body, route_set_digest=contract_digest(_EMPTY_ROUTES_DOMAIN, body))


class ModelUnresolvedSourceRange(BaseModel):
    """A source-aligned child or whole parent that could not be promoted."""

    parent_segment_id: str = Field(min_length=1)
    source_range: SentenceSourceRange
    reason: Literal["sentence_uncertain", "sentence_too_long", "language_uncertain",
                    "language_unsupported", "language_empty", "language_invalid_input"]
    detector_model_fingerprint: _Digest | None
    candidates: tuple[LanguageCandidate, ...]
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _evidence(self) -> Self:
        if self.reason.startswith("sentence_") or self.reason == "language_invalid_input":
            if self.detector_model_fingerprint is not None or self.candidates:
                raise ValueError("unresolved range has unexpected detector evidence")
        elif self.detector_model_fingerprint is None or any(
            candidate.model_fingerprint != self.detector_model_fingerprint for candidate in self.candidates
        ):
            raise ValueError("unresolved language decision requires its detector identity")
        if self.candidates != tuple(sorted(self.candidates, key=lambda item: (-item.probability_ppm, item.language))):
            raise ValueError("unresolved language candidates must be ordered")
        return self


class ModelTextPreparationRequest(BaseModel):
    """A model-backed request with its own explicit preparation policy."""

    schema_id: Literal["memorii.semantic_ingestion.model_text_preparation_request"]
    schema_version: Literal[1]
    observation: SourceObservation
    policy: SentenceSegmentationPolicy
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _governed_request(self) -> Self:
        SentenceSegmentationPolicy.model_validate(self.policy.model_dump(mode="python"))
        if not self.observation.is_governed_admission:
            raise ValueError("model text preparation requires a governed admitted observation")
        return self

    @classmethod
    def create(cls, *, observation: SourceObservation, policy: SentenceSegmentationPolicy) -> Self:
        return cls(
            schema_id="memorii.semantic_ingestion.model_text_preparation_request", schema_version=1,
            observation=observation, policy=policy,
        )


class ModelPreparedSourceV3(BaseModel):
    """Lossless source, model boundaries and independent child-language routes."""

    schema_id: Literal["memorii.semantic_ingestion.model_prepared_source"]
    schema_version: Literal[3]
    source_id: str = Field(min_length=1)
    semantic_text: str
    semantic_text_projection: SourceSemanticTextProjection
    source_digest: _Digest
    semantic_context: SourceSemanticContext
    segment_language_routes: SegmentLanguageRouteSet
    segment_governance_carriers: SegmentGovernanceCarrierSet
    message_admission_carriers: MessageAdmissionCarrierSet
    governance_carrier_artifact: GovernanceCarrierArtifact
    sentence_spans: tuple[SourceSpanReference, ...]
    segments: tuple[PreparedSegment, ...]
    token_spans: tuple[SourceSpanReference, ...]
    detected_proofs: tuple[BootstrapDetectedSegmentProof, ...]
    preparation_policy: SentenceSegmentationPolicy
    segmentation: ModelSegmentedSource
    preparation_fingerprint: _Digest
    status: Literal["complete"]
    diagnostics: tuple[str, ...]
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validate_source(self) -> Self:
        projection = self.semantic_text_projection
        partial = isinstance(self, ModelPartialPreparedSourceV4)
        if (
            self.semantic_text != projection.projection_text
            or self.source_digest != projection.retained_source_digest
            or (self.semantic_context.source_id, self.semantic_context.source_digest) != (self.source_id, self.source_digest)
            or (self.segment_language_routes.source_id, self.segment_language_routes.source_digest)
            != (self.source_id, self.source_digest)
            or self.segment_governance_carriers != projection.segment_governance_carriers
            or self.message_admission_carriers != projection.message_admission_carriers
            or self.governance_carrier_artifact.segment_governance != self.segment_governance_carriers
            or self.governance_carrier_artifact.message_admissions != self.message_admission_carriers
            or self.governance_carrier_artifact.required_outcome_scopes != projection.required_outcome_scopes
        ):
            raise ValueError("model-prepared source does not preserve its admitted projection")
        self.segmentation.verify_projection(projection)
        if any(parent.policy != self.preparation_policy or (not partial and parent.outcome != "selected")
               for parent in self.segmentation.parents):
            raise ValueError("model-prepared source requires selected boundaries under its exact policy")
        expected_ranges = tuple(
            (parent.parent_segment_id, item.scalar_start, item.scalar_end, item.text_digest)
            for parent in self.segmentation.parents for item in parent.ranges
        )
        actual_ranges = tuple(
            (segment.parent_projection_segment_id, segment.owned_projection_span.start,
             segment.owned_projection_span.end, segment.owned_projection_span.substring_digest)
            for segment in self.segments
        )
        if partial:
            unresolved = self.unresolved
            if not unresolved:
                raise ValueError("partial source must identify unresolved ranges")
            remaining = []
            for item in unresolved:
                selected = item.source_range
                start, end = selected.scalar_start, selected.scalar_end
                if (selected.byte_start, selected.byte_end, selected.text_digest) != (
                    len(self.semantic_text[:start].encode("utf-8")), len(self.semantic_text[:end].encode("utf-8")),
                    sha256(self.semantic_text[start:end].encode("utf-8")).hexdigest(),
                ):
                    raise ValueError("unresolved range differs from source text")
                remaining.append((item.parent_segment_id, start, end, selected.text_digest))
            expected_ranges += tuple(
                (parent.parent_segment_id, parent.parent_start, parent.parent_end, parent.parent_digest)
                for parent in self.segmentation.parents if parent.outcome != "selected"
            )
            for item in unresolved:
                parent = next((p for p in self.segmentation.parents if p.parent_segment_id == item.parent_segment_id), None)
                if parent is None or (item.reason.startswith("sentence_") and (
                    item.reason != "sentence_" + parent.outcome or
                    (item.source_range.scalar_start, item.source_range.scalar_end) != (parent.parent_start, parent.parent_end)
                )) or (item.reason.startswith("language_") and parent.outcome != "selected"):
                    raise ValueError("unresolved range disagrees with its parent outcome")
                if (item.detector_model_fingerprint is not None
                        and item.detector_model_fingerprint != self.detector_fingerprint):
                    raise ValueError("unresolved language decision uses another detector")
            matches = sorted((*actual_ranges, *remaining)) == sorted(expected_ranges)
        else:
            matches = actual_ranges == expected_ranges
        if not matches or len(self.sentence_spans) != len(self.segments):
            raise ValueError("model-prepared children must equal the selected sentence ranges")
        ids = tuple(segment.segment_id for segment in self.segments)
        if ((not ids and not partial) or len(set(ids)) != len(ids)
                or ids != tuple(route.segment_id for route in self.segment_language_routes.routes)):
            raise ValueError("model-prepared children and language routes must be an ordered bijection")
        if partial and (bool(ids) == isinstance(self.segment_language_routes, ModelEmptyLanguageRouteSetV1)):
            raise ValueError("empty route authority must exactly match zero accepted children")
        if partial and any((proof.route.profile_selection_digest, proof.route.detector_fingerprint)
                           != (self.source_selection_digest, self.detector_fingerprint) for proof in self.detected_proofs):
            raise ValueError("partial source selector does not bind its accepted routes")
        if len(self.detected_proofs) != len(ids):
            raise ValueError("model-prepared children require one detector proof each")
        parent_by_id = {parent.segment_id: parent for parent in projection.segments}
        actual_parents = tuple(parent for parent, _ in groupby(self.segments, key=lambda item: item.parent_projection_segment_id))
        expected_parents = tuple(parent for parent in parent_by_id if any(
            segment.parent_projection_segment_id == parent for segment in self.segments
        )) if partial else tuple(parent_by_id)
        if actual_parents != expected_parents:
            raise ValueError("model-prepared children must retain source parent order")
        admissions = {item.segment_governance_binding_digest: item for item in self.message_admission_carriers.identities}
        for index, (segment, route, proof, sentence_span) in enumerate(zip(
            self.segments, self.segment_language_routes.routes, self.detected_proofs, self.sentence_spans, strict=True,
        )):
            parent = parent_by_id[segment.parent_projection_segment_id]
            evidence = proof.route
            start, end = segment.owned_projection_span.start, segment.owned_projection_span.end
            raw = self.semantic_text[start:end]
            raw_digest = sha256(raw.encode("utf-8")).hexdigest()
            if (
                not isinstance(route, SegmentLanguageRoute) or segment.language_route != route
                or evidence.manifest_route != route or evidence.prepared_segment_index != index
                or (evidence.source_id, evidence.source_digest) != (self.source_id, self.source_digest)
                or (evidence.semantic_projection_id, evidence.semantic_projection_digest)
                != (projection.projection_text_artifact.artifact_id, projection.projection_digest)
                or (evidence.unicode_scalar_start, evidence.unicode_scalar_end) != (start, end)
                or evidence.utf8_byte_start != len(self.semantic_text[:start].encode("utf-8"))
                or evidence.utf8_byte_end != len(self.semantic_text[:end].encode("utf-8"))
                or evidence.raw_segment_digest != raw_digest or proof.raw_segment_bytes != raw.encode("utf-8")
                or segment.text_mapping_proof != parent.text_mapping_proof
                or not _contained_text_span(parent.projection_span, segment.context_projection_span)
                or not _contained_text_span(parent.text_mapping_proof.segment_span, segment.context_segment_span)
                or segment.context_projection_span.start - parent.projection_span.start
                != segment.context_segment_span.start - parent.text_mapping_proof.segment_span.start
                or segment.context_projection_span.end - parent.projection_span.start
                != segment.context_segment_span.end - parent.text_mapping_proof.segment_span.start
                or segment.owned_projection_span.artifact != projection.projection_text_artifact
                or segment.owned_projection_span.substring_digest != raw_digest
                or segment.owned_segment_span.substring_digest != raw_digest
                or raw != parent.semantic_text[segment.owned_segment_span.start:segment.owned_segment_span.end]
                or segment.segment_governance != parent.segment_governance
                or (segment.message_admission_identity is not None
                    and admissions.get(segment.segment_governance.binding_digest) != segment.message_admission_identity)
                or sentence_span.projection_span != segment.owned_projection_span
                or sentence_span.segment_local_span != segment.owned_segment_span
            ):
                raise ValueError("model-prepared child evidence is substituted")
        for span in (*self.sentence_spans, *self.token_spans):
            matching_segments = tuple(
                segment for segment in self.segments
                if segment.parent_projection_segment_id == span.projection_segment_id
                and segment.owned_projection_span.start <= span.projection_span.start
                and span.projection_span.end <= segment.owned_projection_span.end
                and segment.owned_segment_span.start <= span.segment_local_span.start
                and span.segment_local_span.end <= segment.owned_segment_span.end
            )
            if len(matching_segments) != 1:
                raise ValueError("model-prepared annotation must belong to one exact source child")
            _validate_route_span(span, matching_segments[0].language_route, self.source_id)
        body = self.model_dump(mode="python", exclude={"preparation_fingerprint"})
        if self.preparation_fingerprint != contract_digest(_PARTIAL_DOMAIN if partial else _DOMAIN, body):
            raise ValueError("model-prepared source fingerprint mismatch")
        return self

    @classmethod
    def create(cls, **values: object) -> Self:
        body = {
            "schema_id": "memorii.semantic_ingestion.model_prepared_source", "schema_version": 3,
            **values,
        }
        body = canonical_contract_value(body)
        return cls.model_validate({**body, "preparation_fingerprint": contract_digest(_DOMAIN, body)})


class ModelPartialPreparedSourceV4(BaseModel):
    """A versioned partial source with explicit unresolved source coverage."""

    schema_id: Literal["memorii.semantic_ingestion.model_partial_prepared_source"]
    schema_version: Literal[4]
    source_id: str = Field(min_length=1)
    semantic_text: str
    semantic_text_projection: SourceSemanticTextProjection
    source_digest: _Digest
    semantic_context: SourceSemanticContext
    segment_language_routes: SegmentLanguageRouteSet | ModelEmptyLanguageRouteSetV1
    segment_governance_carriers: SegmentGovernanceCarrierSet
    message_admission_carriers: MessageAdmissionCarrierSet
    governance_carrier_artifact: GovernanceCarrierArtifact
    sentence_spans: tuple[SourceSpanReference, ...]
    segments: tuple[PreparedSegment, ...]
    token_spans: tuple[SourceSpanReference, ...]
    detected_proofs: tuple[BootstrapDetectedSegmentProof, ...]
    preparation_policy: SentenceSegmentationPolicy
    segmentation: ModelSegmentedSource
    unresolved: tuple[ModelUnresolvedSourceRange, ...]
    source_selection_digest: _Digest
    detector_fingerprint: _Digest
    preparation_fingerprint: _Digest
    status: Literal["partial"]
    diagnostics: tuple[str, ...]
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validate_partial_source(self) -> Self:
        ModelPreparedSourceV3._validate_source(self)
        return self

    @classmethod
    def create(cls, **values: object) -> Self:
        body = canonical_contract_value({
            "schema_id": "memorii.semantic_ingestion.model_partial_prepared_source", "schema_version": 4, **values,
        })
        return cls.model_validate({**body, "preparation_fingerprint": contract_digest(_PARTIAL_DOMAIN, body)})


def encode_model_partial_prepared_source_v4(source: ModelPartialPreparedSourceV4) -> bytes:
    payload = canonical_contract_value(source.model_dump(mode="python"))
    ModelPartialPreparedSourceV4.model_validate(restore_closed_wire_enums(payload))
    return encode_typed_value({"kind": "model_partial_prepared_source", "version": 4, "payload": payload})


def decode_model_partial_prepared_source_v4(
    wire: bytes, *, max_nodes: int | None = None, max_depth: int | None = None,
) -> ModelPartialPreparedSourceV4:
    value = decode_typed_value(wire, max_nodes=max_nodes, max_depth=max_depth)
    if (not isinstance(value, dict) or set(value) != {"kind", "version", "payload"}
            or value["kind"] != "model_partial_prepared_source" or value["version"] != 4
            or not isinstance(value["payload"], dict)):
        raise ValueError("partial model-prepared source envelope is invalid")
    source = ModelPartialPreparedSourceV4.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_model_partial_prepared_source_v4(source) != wire:
        raise ValueError("partial model-prepared source envelope is not canonical")
    return source


def encode_model_partial_prepared_source_v4_result(
    source: ModelPartialPreparedSourceV4, *, canonical_staging: CanonicalEvidenceArena | None = None,
) -> CanonicalCodecResult[ModelPartialPreparedSourceV4]:
    payload = canonical_contract_value(source.model_dump(mode="python"))
    validated = ModelPartialPreparedSourceV4.model_validate(restore_closed_wire_enums(payload))
    wire, spans = encode_typed_value_with_spans({"kind": "model_partial_prepared_source", "version": 4, "payload": payload})
    provenance = ("transport", "domain", "content_digest")
    result = CanonicalCodecResult(
        contract=validated, canonical_contract_bytes=wire,
        canonical_member_index=CanonicalMemberIndex(contract_type=f"{type(source).__module__}.{type(source).__qualname__}",
                                                   member_paths=len(spans), canonical_digest=sha256(wire).hexdigest()),
        validation_provenance=provenance,
        member_evidence=tuple(CanonicalMemberEvidence(
            path=span.path, begin=span.begin, end=span.end, member_digest=sha256(wire[span.begin:span.end]).hexdigest(),
            member_type=span.value_type, domain=_PARTIAL_DOMAIN, profile_revision=CANONICAL_PROFILE_REVISION,
            codec_revision=CANONICAL_CODEC_REVISION, schema="model_partial_prepared_source.v4", provenance=provenance,
        ) for span in spans), domain=_PARTIAL_DOMAIN,
    )
    if canonical_staging is not None:
        canonical_staging.admit_success(
            canonical_contract_bytes=wire, concrete_contract_type=ModelPartialPreparedSourceV4,
            profile_revision=CANONICAL_PROFILE_REVISION, codec_revision=CANONICAL_CODEC_REVISION,
            domain=_PARTIAL_DOMAIN, result=result,
        )
    return result


def encode_model_prepared_source_v3(source: ModelPreparedSourceV3) -> bytes:
    """Encode the V3 arm independently of the historical source codecs."""
    payload = canonical_contract_value(source.model_dump(mode="python"))
    value = ModelPreparedSourceV3.model_validate(restore_closed_wire_enums(payload))
    return encode_typed_value({"kind": "model_prepared_source", "version": 3,
                               "payload": canonical_contract_value(value.model_dump(mode="python"))})


def decode_model_prepared_source_v3(
    wire: bytes, *, max_nodes: int | None = None, max_depth: int | None = None,
) -> ModelPreparedSourceV3:
    value = decode_typed_value(wire, max_nodes=max_nodes, max_depth=max_depth)
    if (not isinstance(value, dict) or set(value) != {"kind", "version", "payload"}
            or value["kind"] != "model_prepared_source" or value["version"] != 3
            or not isinstance(value["payload"], dict)):
        raise ValueError("model-prepared source envelope is invalid")
    source = ModelPreparedSourceV3.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_model_prepared_source_v3(source) != wire:
        raise ValueError("model-prepared source envelope is not canonical")
    return source


def encode_model_prepared_source_v3_result(
    source: ModelPreparedSourceV3, *, canonical_staging: CanonicalEvidenceArena | None = None,
) -> CanonicalCodecResult[ModelPreparedSourceV3]:
    payload = canonical_contract_value(source.model_dump(mode="python"))
    validated = ModelPreparedSourceV3.model_validate(restore_closed_wire_enums(payload))
    wire, spans = encode_typed_value_with_spans({"kind": "model_prepared_source", "version": 3, "payload": payload})
    provenance = ("transport", "domain", "content_digest")
    result = CanonicalCodecResult(
        contract=validated, canonical_contract_bytes=wire,
        canonical_member_index=CanonicalMemberIndex(contract_type=f"{type(source).__module__}.{type(source).__qualname__}",
                                                   member_paths=len(spans), canonical_digest=sha256(wire).hexdigest()),
        validation_provenance=provenance,
        member_evidence=tuple(CanonicalMemberEvidence(
            path=span.path, begin=span.begin, end=span.end, member_digest=sha256(wire[span.begin:span.end]).hexdigest(),
            member_type=span.value_type, domain=_DOMAIN, profile_revision=CANONICAL_PROFILE_REVISION,
            codec_revision=CANONICAL_CODEC_REVISION, schema="model_prepared_source.v3", provenance=provenance,
        ) for span in spans), domain=_DOMAIN,
    )
    if canonical_staging is not None:
        canonical_staging.admit_success(
            canonical_contract_bytes=wire, concrete_contract_type=ModelPreparedSourceV3,
            profile_revision=CANONICAL_PROFILE_REVISION, codec_revision=CANONICAL_CODEC_REVISION,
            domain=_DOMAIN, result=result,
        )
    return result
