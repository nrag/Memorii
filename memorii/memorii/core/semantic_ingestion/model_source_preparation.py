"""Lossless preparation under an explicitly selected sentence model."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Literal

from memorii.core.memory_evolution.bootstrap_profile import VerifiedBootstrapProfile
from memorii.core.semantic_ingestion.contracts import (
    EnvelopeFieldTextArtifactMappingProof,
    GovernanceCarrierArtifact,
    MessageAdmissionCarrierSet,
    PreparedSegment,
    ProjectionTextSpan,
    SegmentGovernanceCarrierSet,
    SegmentLanguageRouteSet,
    SegmentLocalTextSpan,
    SemanticProjectionSegment,
    SourceSemanticContext,
    SourceSemanticTextProjection,
    SourceSpanReference,
    VerbatimTextArtifactMappingProof,
)
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelEmptyLanguageRouteSetV1,
    ModelPartialPreparedSourceV4,
    ModelPreparedSourceV3,
    ModelTextPreparationRequest,
    ModelUnresolvedSourceRange,
)
from memorii.core.semantic_ingestion.model_sentence_profile import ModelSentenceSelection
from memorii.core.semantic_ingestion.model_sentence_segmentation import (
    ModelSegmentedSource,
    ModelSentenceSegmenter,
    SentenceSourceRange,
)
from memorii.core.semantic_ingestion.source_preparation import (
    BootstrapDetectedTextPreparationProducer,
    DetectedSourceInputError,
)


class ModelSentenceSelectionError(ValueError):
    """The selected sentence model cannot safely determine this parent."""

    def __init__(self, status: Literal["uncertain", "too_long"]) -> None:
        self.status = status
        super().__init__(f"source sentence segmentation: {status}")


class ModelTextPreparationProducer(BootstrapDetectedTextPreparationProducer):
    """Apply a verified model policy before source-derived child routing.

    The existing bootstrap profile supplies admission limits and child-route
    authority only. It does not claim that its V1 segmentation policy ran.
    """

    @staticmethod
    def _span(source_id: str, projection_digest: str, parent: object, projection_span: ProjectionTextSpan, local_span: SegmentLocalTextSpan) -> SourceSpanReference:
        if not isinstance(parent, SemanticProjectionSegment):
            raise ValueError("model preparation requires a typed projection parent")
        proof = parent.text_mapping_proof
        if isinstance(proof, VerbatimTextArtifactMappingProof):
            retained = proof.retained_span.artifact
        elif isinstance(proof, EnvelopeFieldTextArtifactMappingProof):
            retained = proof.retained_artifact
        else:
            raise ValueError("unsupported source text mapping proof")
        return SourceSpanReference.create(
            source_id=source_id, projection_digest=projection_digest,
            projection_segment_id=parent.segment_id, retained_text_artifact=retained,
            projection_span=projection_span, segment_local_span=local_span,
            text_mapping_proof=proof, source_reference=parent.source_reference,
        )

    def __init__(
        self, *, profile: VerifiedBootstrapProfile, detector: object, selection: object, lanes: object,
        sentence_selection: ModelSentenceSelection, segmenter: ModelSentenceSegmenter, asset_root: Path,
        enable_partial: bool = False,
    ) -> None:
        super().__init__(profile=profile, detector=detector, selection=selection, lanes=lanes)
        sentence_selection.verify_inputs(base_selection_digest=selection.selection_digest, asset_root=asset_root)
        if segmenter.policy != sentence_selection.policy:
            raise ValueError("sentence segmenter does not match the selected policy")
        if segmenter.policy.max_sentence_characters > profile.artifacts.profile_manifest.preparation_policy.max_segment_characters:
            raise ValueError("sentence policy exceeds admitted child resource limits")
        self._sentence_selection = sentence_selection
        self._segmenter = segmenter
        self._asset_root = asset_root
        self._enable_partial = enable_partial

    @property
    def sentence_selection(self) -> ModelSentenceSelection:
        return self._sentence_selection

    @property
    def sentence_asset_root(self) -> Path:
        return self._asset_root

    @property
    def model_preparation_policy(self):
        return self._segmenter.policy

    def __call__(self, request: ModelTextPreparationRequest) -> ModelPreparedSourceV3 | ModelPartialPreparedSourceV4:
        return self.prepare(request)

    def revalidates_partial_source(self, source: object) -> bool:
        """Recompute selected and unresolved decisions for one exact V4 source.

        This verifies model evidence only. The caller still supplies the
        source-specific admission, writer, and current-configuration checks.
        """
        if not self._enable_partial or type(source) is not ModelPartialPreparedSourceV4:
            return False
        try:
            source = ModelPartialPreparedSourceV4.model_validate(source.model_dump(mode="python"))
            self._sentence_selection.verify_inputs(base_selection_digest=self.selection_digest, asset_root=self._asset_root)
            if (source.preparation_policy != self.model_preparation_policy
                    or source.source_selection_digest != self.selection_digest
                    or source.detector_fingerprint != self.detector_fingerprint):
                return False
            projection = source.semantic_text_projection
            for retained in source.segmentation.parents:
                if self._segmenter.segment(projection=projection, parent_segment_id=retained.parent_segment_id) != retained:
                    return False
                if retained.outcome != "selected":
                    continue
                for selected_range in retained.ranges:
                    text = projection.projection_text[selected_range.scalar_start:selected_range.scalar_end]
                    selected = tuple(proof for proof in source.detected_proofs if (
                        proof.route.parent_projection_segment_id, proof.route.unicode_scalar_start,
                        proof.route.unicode_scalar_end,
                    ) == (retained.parent_segment_id, selected_range.scalar_start, selected_range.scalar_end))
                    unresolved = tuple(item for item in source.unresolved if (
                        item.parent_segment_id, item.source_range.scalar_start, item.source_range.scalar_end,
                    ) == (retained.parent_segment_id, selected_range.scalar_start, selected_range.scalar_end))
                    try:
                        decision = self._source_language_decision(text)
                    except DetectedSourceInputError:
                        if len(unresolved) != 1 or unresolved[0].reason != "language_invalid_input" or selected:
                            return False
                        continue
                    if decision.status == "selected":
                        if (len(selected) != 1 or unresolved or selected[0].route.selected_language != decision.language
                                or selected[0].route.candidates != decision.candidates):
                            return False
                    elif (len(unresolved) != 1 or selected or unresolved[0].reason != "language_" + decision.status
                          or unresolved[0].detector_model_fingerprint != decision.model_fingerprint
                          or unresolved[0].candidates != decision.candidates):
                        return False
            return True
        except (OSError, TypeError, ValueError):
            return False

    def classify_detected_projection(self, *, profile, ingress, projection):
        """Use the selected sentence model, not the V1 punctuation splitter."""
        if profile != self._profile:
            raise ValueError("model preparation profile differs from admission")
        if not profile.enabled:
            return "disabled", "operator_disabled", None
        if not isinstance(projection, SourceSemanticTextProjection):
            return "unsupported_input", "unsupported_grammar", None
        self._sentence_selection.verify_inputs(base_selection_digest=self.selection_digest, asset_root=self._asset_root)
        selected = False
        invalid = False
        unresolved = False
        for parent in projection.segments:
            proof = self._segmenter.segment(projection=projection, parent_segment_id=parent.segment_id)
            if proof.outcome != "selected":
                unresolved = True
                continue
            for selected_range in proof.ranges:
                text = projection.projection_text[selected_range.scalar_start:selected_range.scalar_end]
                try:
                    decision = self._source_language_decision(text)
                except DetectedSourceInputError:
                    invalid = True
                    unresolved = True
                    continue
                selected |= decision.status == "selected"
                unresolved |= decision.status != "selected"
        if unresolved and not self._enable_partial:
            return "abstained", "extractor_abstained", None
        if unresolved and self._enable_partial:
            return "selected_pipeline_pending", None, None
        if selected:
            return "selected_pipeline_pending", None, None
        if invalid:
            return "unsupported_input", "unsupported_grammar", None
        return "abstained", "extractor_abstained", None

    def prepare(self, request: ModelTextPreparationRequest) -> ModelPreparedSourceV3 | ModelPartialPreparedSourceV4:
        """Prepare only an admitted source and retain each real parent binding."""
        if not isinstance(request, ModelTextPreparationRequest):
            raise ValueError("model text preparation requires its versioned request")
        request = ModelTextPreparationRequest.model_validate({
            "schema_id": request.schema_id, "schema_version": request.schema_version,
            "observation": request.observation, "policy": request.policy,
        })
        if request.policy != self._sentence_selection.policy:
            raise ValueError("model text preparation policy is not the selected policy")
        self._sentence_selection.verify_inputs(base_selection_digest=self.selection_digest, asset_root=self._asset_root)
        observation = request.observation
        if not observation.is_step_one_admitted:
            raise ValueError("model text preparation requires complete Step-1 admission")
        evidence = observation.bootstrap_language_evidence
        if evidence is None:
            raise ValueError("model text preparation requires authenticated source evidence")
        projection = observation.semantic_text_projection
        context = observation.semantic_context
        carriers = observation.segment_governance_carriers
        admissions = observation.message_admission_carriers
        artifact = observation.governance_carrier_artifact
        if not (
            isinstance(projection, SourceSemanticTextProjection) and isinstance(context, SourceSemanticContext)
            and isinstance(carriers, SegmentGovernanceCarrierSet) and isinstance(admissions, MessageAdmissionCarrierSet)
            and isinstance(artifact, GovernanceCarrierArtifact)
        ):
            raise ValueError("model preparation requires typed Step-1 source authorities")
        if (
            projection.retained_source_digest != observation.source_digest
            or projection.retained_text_artifact.content_digest != sha256(observation.text.encode("utf-8")).hexdigest()
            or (context.source_id, context.source_digest) != (observation.source_id, observation.source_digest)
            or carriers != projection.segment_governance_carriers
            or admissions != projection.message_admission_carriers
            or artifact.segment_governance != carriers or artifact.message_admissions != admissions
            or artifact.required_outcome_scopes != projection.required_outcome_scopes
            or (evidence.source_id, evidence.source_digest) != (observation.source_id, observation.source_digest)
            or evidence.original_text_digest != projection.retained_text_artifact.content_digest
            or evidence.segment_governance_carriers_digest != carriers.carrier_set_digest
            or evidence.message_admission_carriers_digest != admissions.carrier_set_digest
            or evidence.governance_carrier_artifact_digest != artifact.artifact_digest
        ):
            raise ValueError("model preparation source admission is substituted")

        parent_proofs = tuple(
            self._segmenter.segment(projection=projection, parent_segment_id=parent.segment_id)
            for parent in projection.segments
        )
        segmentation = ModelSegmentedSource.create(projection=projection, parents=parent_proofs)
        segments = []
        unresolved = []
        routes = []
        detector_proofs = []
        sentence_spans = []
        token_spans = []
        admissions_by_binding = {item.segment_governance_binding_digest: item for item in admissions.identities}
        parents = {parent.segment_id: parent for parent in projection.segments}
        for parent_proof in parent_proofs:
            parent = parents[parent_proof.parent_segment_id]
            if parent_proof.outcome != "selected":
                start, end = parent_proof.parent_start, parent_proof.parent_end
                unresolved.append(ModelUnresolvedSourceRange(
                    parent_segment_id=parent.segment_id,
                    source_range=SentenceSourceRange(
                        scalar_start=start, scalar_end=end,
                        byte_start=len(projection.projection_text[:start].encode("utf-8")),
                        byte_end=len(projection.projection_text[:end].encode("utf-8")), text_digest=parent_proof.parent_digest,
                    ), reason="sentence_" + parent_proof.outcome, detector_model_fingerprint=None, candidates=(),
                ))
                continue
            for selected_range in parent_proof.ranges:
                index = len(segments)
                if index + len(unresolved) >= self._profile.artifacts.freeform_admission_policy.max_child_segments:
                    raise ValueError("model preparation exceeds admitted child cap")
                start = selected_range.scalar_start - parent.projection_span.start
                end = selected_range.scalar_end - parent.projection_span.start
                text = projection.projection_text[selected_range.scalar_start:selected_range.scalar_end]
                try:
                    decision = self._source_language_decision(text)
                except DetectedSourceInputError:
                    unresolved.append(ModelUnresolvedSourceRange(
                        parent_segment_id=parent.segment_id, source_range=selected_range,
                        reason="language_invalid_input", detector_model_fingerprint=None, candidates=(),
                    ))
                    continue
                if decision.status != "selected":
                    unresolved.append(ModelUnresolvedSourceRange(
                        parent_segment_id=parent.segment_id, source_range=selected_range,
                        reason="language_" + decision.status, detector_model_fingerprint=decision.model_fingerprint,
                        candidates=decision.candidates,
                    ))
                    continue
                digest = sha256(text.encode("utf-8")).hexdigest()
                segment_id = self._segment_id(observation.source_id, parent.segment_id, start, end)
                owned_projection = ProjectionTextSpan.create(
                    artifact=projection.projection_text_artifact,
                    start=selected_range.scalar_start, end=selected_range.scalar_end, substring_digest=digest,
                )
                owned_local = SegmentLocalTextSpan.create(
                    artifact=parent.segment_text_artifact, start=start, end=end, substring_digest=digest,
                )
                route, proof = self._detected_route_and_proof(
                    observation=observation, projection=projection, parent=parent, start=start, end=end,
                    segment_id=segment_id, child_index=index, child_text=text,
                    raw_prefix=projection.projection_text[:selected_range.scalar_start],
                    evidence=evidence, decision=decision,
                )
                sentence_spans.append(self._span(
                    observation.source_id, projection.projection_digest, parent, owned_projection, owned_local,
                ))
                token_spans.extend(self._token_spans(
                    observation.source_id, projection.projection_digest, parent, text, owned_projection, owned_local,
                ))
                segments.append(PreparedSegment(
                    segment_id=segment_id, parent_projection_segment_id=parent.segment_id,
                    owned_projection_span=owned_projection, context_projection_span=parent.projection_span,
                    owned_segment_span=owned_local, context_segment_span=parent.text_mapping_proof.segment_span,
                    text_mapping_proof=parent.text_mapping_proof, segment_governance=parent.segment_governance,
                    message_admission_identity=admissions_by_binding.get(parent.segment_governance.binding_digest),
                    language_route=route.manifest_route, code_switch_spans=(),
                    boundary_flags=frozenset({"sentence", "model_sentence"}),
                ))
                routes.append(route.manifest_route)
                detector_proofs.append(proof)
        if not segments and not self._enable_partial:
            if parent_proofs and all(item.outcome != "selected" for item in parent_proofs):
                first_outcome = parent_proofs[0].outcome
                if first_outcome in {"uncertain", "too_long"}:
                    raise ModelSentenceSelectionError(first_outcome)
            raise ValueError("model preparation has no selected child")
        values = dict(
            source_id=observation.source_id, semantic_text=projection.projection_text,
            semantic_text_projection=projection, source_digest=observation.source_digest, semantic_context=context,
            segment_language_routes=(SegmentLanguageRouteSet.create(
                source_id=observation.source_id, source_digest=observation.source_digest, routes=tuple(routes),
            ) if routes else ModelEmptyLanguageRouteSetV1.create(
                source_id=observation.source_id, source_digest=observation.source_digest,
            )),
            segment_governance_carriers=carriers, message_admission_carriers=admissions,
            governance_carrier_artifact=artifact, sentence_spans=tuple(sentence_spans), segments=tuple(segments),
            token_spans=tuple(token_spans), detected_proofs=tuple(detector_proofs),
            preparation_policy=request.policy, segmentation=segmentation, diagnostics=(),
        )
        if unresolved:
            if not self._enable_partial:
                raise ValueError("partial model source publication is not enabled")
            return ModelPartialPreparedSourceV4.create(
                **values, unresolved=tuple(unresolved), source_selection_digest=self.selection_digest,
                detector_fingerprint=self.detector_fingerprint, status="partial",
            )
        return ModelPreparedSourceV3.create(**values, status="complete")
