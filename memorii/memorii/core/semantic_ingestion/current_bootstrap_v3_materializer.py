"""Current-release Bootstrap V3 request and lane authority materialization.

This is the production owner for turning an already verified freeform prepared
source into the V3 request closure.  It deliberately has no fixture imports,
ambient registry lookup, or storage access: live controls are added by the
dynamic authority issuer after this material is constructed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

from memorii.core.memory_evolution.models import ClaimValueType

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
    from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2
from memorii.core.semantic_ingestion.contracts import (
    ActionProposalCatalog,
    ActionProposalRoleContract,
    ActionProposalStateContract,
    AnalyzerManifest,
    BootstrapAnalysisProvenanceV1,
    BootstrapAnalysisRouteBinding,
    BootstrapAnalysisRouteBindingSet,
    BootstrapAnalysisRouteProjection,
    BootstrapFreeformSegmentLanguageRoute,
    BootstrapLinguisticAnalysisRequestV3,
    BootstrapPredicateEventDetectionRequestV3,
    BootstrapSegmentAnalysisInputV3,
    BootstrapSemanticProposalRequestV3,
    BootstrapTemporalResolutionRequestV3,
    BootstrapV3PayloadLimitAuthority,
    BootstrapV3PayloadLimitPolicy,
    PredicateEventManifest,
    PredicatePromptContract,
    PredicateProposalCatalog,
    PreparedSource,
    RegisteredSemanticPromptBinding,
    SegmentLanguageResourceBinding,
    SegmentLanguageRoute,
    SemanticProposerManifest,
    SourceSpanReference,
    TemporalResolverManifest,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import (
    CurrentBootstrapV3InstalledLanes,
)
from memorii.core.semantic_ingestion.default_catalog_corpus import (
    load_default_catalog_acceptance_corpus,
)
from memorii.core.semantic_ingestion.default_catalog_runtime import DEFAULT_CATALOG_LITERAL_TYPES
from memorii.core.semantic_ingestion.detected_materialization_contracts import (
    DetectedAnalysisRouteProjectionV2,
    DetectedLinguisticAnalysisRequestV2,
    DetectedPredicateEventRequestV2,
    DetectedRuntimeAuthorityV2,
    DetectedSegmentAnalysisInputV2,
    DetectedSemanticProposalRequestV2,
    DetectedTemporalResolutionRequestV2,
)
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
    PreparedSourceV2,
)
from memorii.core.semantic_ingestion.learned_relation_registry import (
    LearnedRelationId,
    registered_learned_relation,
)
from memorii.core.semantic_ingestion.model_materialization_contracts import (
    ModelAnalysisRouteProjectionV3,
    ModelLinguisticAnalysisRequestV3,
    ModelPredicateEventRequestV3,
    ModelRuntimeAuthorityV3,
    ModelSegmentAnalysisInputV3,
    ModelSemanticProposalRequestV3,
    ModelTemporalResolutionRequestV3,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.model_sentence_segmentation import SentenceSegmentationPolicy
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3Lanes, SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapV3RuntimeAuthority


class CurrentBootstrapV3MaterializationError(ValueError):
    """The installed release cannot issue a closed V3 request authority."""


@dataclass(frozen=True)
class CurrentBootstrapV3Materialization:
    """One complete ephemeral V3 request/lane closure for a prepared source."""

    runtime_authority: BootstrapV3RuntimeAuthority
    route_bindings: BootstrapAnalysisRouteBindingSet
    stanza_manifest: AnalyzerManifest
    spacy_manifest: AnalyzerManifest
    predicate_manifest: PredicateEventManifest
    temporal_manifest: TemporalResolverManifest
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4
    segment_analyzer_manifests: tuple[tuple[str, AnalyzerManifest, AnalyzerManifest, PredicateEventManifest], ...] = ()

    def linguistic_request(
        self, request: BootstrapSemanticProposalRequestV3, lane: str
    ) -> BootstrapLinguisticAnalysisRequestV3:
        manifest = self.stanza_manifest if lane == "stanza" else self.spacy_manifest if lane == "spacy" else None
        if self.segment_analyzer_manifests and lane in {"stanza", "spacy"}:
            matches = [item for item in self.segment_analyzer_manifests if item[0] == request.segment.segment_id]
            if len(matches) != 1:
                raise CurrentBootstrapV3MaterializationError("Bootstrap V3 segment analyzer binding is unavailable")
            manifest = matches[0][1 if lane == "stanza" else 2]
        if manifest is None:
            raise CurrentBootstrapV3MaterializationError("Bootstrap V3 linguistic lane is invalid")
        request_type = (
            ModelLinguisticAnalysisRequestV3 if isinstance(request, ModelSemanticProposalRequestV3)
            else DetectedLinguisticAnalysisRequestV2 if isinstance(request, DetectedSemanticProposalRequestV2)
            else BootstrapLinguisticAnalysisRequestV3
        )
        return request_type.create(
            schema_version=3,
            segment=request.segment,
            analyzer_manifest=manifest,
            bootstrap_analysis_provenance=request.bootstrap_analysis_provenance,
        )

    def predicate_request(
        self, request: BootstrapSemanticProposalRequestV3
    ) -> BootstrapPredicateEventDetectionRequestV3:
        manifest = self.predicate_manifest
        if self.segment_analyzer_manifests:
            matches = [item for item in self.segment_analyzer_manifests if item[0] == request.segment.segment_id]
            if len(matches) != 1:
                raise CurrentBootstrapV3MaterializationError("Bootstrap V3 segment predicate binding is unavailable")
            manifest = matches[0][3]
        request_type = (
            ModelPredicateEventRequestV3 if isinstance(request, ModelSemanticProposalRequestV3)
            else DetectedPredicateEventRequestV2 if isinstance(request, DetectedSemanticProposalRequestV2)
            else BootstrapPredicateEventDetectionRequestV3
        )
        return request_type.create(
            schema_version=3,
            segment=request.segment,
            predicate_event_manifest=manifest,
            bootstrap_analysis_provenance=request.bootstrap_analysis_provenance,
        )

    def temporal_request(
        self, request: BootstrapSemanticProposalRequestV3
    ) -> BootstrapTemporalResolutionRequestV3:
        request_type = (
            ModelTemporalResolutionRequestV3 if isinstance(request, ModelSemanticProposalRequestV3)
            else DetectedTemporalResolutionRequestV2 if isinstance(request, DetectedSemanticProposalRequestV2)
            else BootstrapTemporalResolutionRequestV3
        )
        return request_type.create(
            schema_version=3,
            segment=request.segment,
            resolver_manifest=self.temporal_manifest,
            reference_evidence=None,
            bootstrap_analysis_provenance=request.bootstrap_analysis_provenance,
        )


class CurrentBootstrapV3RequestMaterializer:
    """Build V3 request material solely from current installed policy bytes."""

    def __init__(
        self, *, resource_policy: VerifiedBootstrapV3ResourcePolicy,
        governed_entity_statements: bool = False, governed_branch_actions: bool = False,
        lanes: SourceLiteralV3Lanes | SourceLiteralV3LaneSet | None = None,
        model_policy_is_current: Callable[[SentenceSegmentationPolicy], bool] | None = None,
        literal_date_selection: SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2 | None = None,
    ) -> None:
        self._policy = resource_policy
        self._model_policy_is_current = model_policy_is_current
        if lanes is not None and lanes.resource_policy_digest != resource_policy.policy_digest:
            raise CurrentBootstrapV3MaterializationError("Bootstrap V3 analysis lanes use another resource policy")
        self._lane_set = lanes if isinstance(lanes, SourceLiteralV3LaneSet) else None
        if literal_date_selection is not None:
            if self._lane_set is None:
                raise CurrentBootstrapV3MaterializationError("source date selection requires the open language profile")
            literal_date_selection.verify_base(self._lane_set.selection.selection_digest)
        if self._lane_set is not None:
            self._lanes = self._lane_set.first_lane
        elif lanes is not None and not isinstance(lanes, SourceLiteralV3LaneSet):
            self._lanes = lanes
        else:
            self._lanes = CurrentBootstrapV3InstalledLanes(resource_policy=resource_policy)
        self._stanza = self._lanes.stanza_manifest
        self._spacy = self._lanes.spacy_manifest
        self._predicate = self._lanes.predicate_manifest
        self._temporal = self._lanes.temporal_manifest
        self._capability = self._lanes.proposal_capability_fingerprint
        self._resource = SegmentLanguageResourceBinding.create(
            selected_language="en",
            proposal_capability_fingerprint=self._capability,
            stanza_analyzer_manifest_digest=self._stanza.manifest_digest,
            spacy_analyzer_manifest_digest=self._spacy.manifest_digest,
            predicate_event_manifest_digest=self._predicate.manifest_digest,
            temporal_resolver_manifest_digest=self._temporal.manifest_digest,
        )
        self._predicate_catalog = PredicateProposalCatalog.create(
            vocabulary_namespace="memorii.project_assertions",
            proposal_capability_fingerprint=self._capability,
            predicates=(
                PredicatePromptContract.create(
                    predicate_id="project_deadline", description="project deadline",
                    subject_value_kind="entity", object_value_kind="literal",
                    object_literal_type=ClaimValueType.DATE, supported_commitments=("asserted",),
                ),
                PredicatePromptContract.create(
                    predicate_id="project_owner", description="project owner",
                    subject_value_kind="entity", object_value_kind="entity",
                    object_literal_type=None, supported_commitments=("asserted",),
                ),
                PredicatePromptContract.create(
                    predicate_id="project_status", description="project status",
                    subject_value_kind="entity", object_value_kind="literal",
                    object_literal_type=ClaimValueType.TEXT, supported_commitments=("asserted",),
                ),
            ),
            catalog_schema_fingerprint="7c2fef7072d3996b93949eab7db1701d5458379a6b65d96f5851415d748fb0e0",
        )
        self._action_catalog = ActionProposalCatalog.create(
            vocabulary_namespace="memorii.project_assertions",
            proposal_capability_fingerprint=self._capability,
            roles=(ActionProposalRoleContract(
                role_id="actor", endpoint_kind="actor", description="action actor",
                grounding_requirement="verbatim_source_mention",
            ),),
            states=(ActionProposalStateContract(
                state_id="declared", description="declared action", allowed_role_ids=("actor",),
                required_state_anchor=True,
            ),),
            catalog_schema_fingerprint="0fb700ec5d56481e582f70d89a66627708cd95ad2393e9df78559e0f1f0b16fe",
        )
        if governed_entity_statements or governed_branch_actions:
            from memorii.core.memory_evolution.action_policy import BRANCH_STATE_PREDICATE, branch_action_catalog

            additional: list[tuple[str, str, ClaimValueType | None]] = []
            if governed_entity_statements:
                additional.extend((
                    ("entity_type", "source-backed project or service definition", ClaimValueType.TEXT),
                    ("service_owner", "service owner", None),
                    ("split_from", "service originated from the parent project", None),
                ))
            if governed_branch_actions:
                additional.append((BRANCH_STATE_PREDICATE, "named task branch state", ClaimValueType.TEXT))
                self._action_catalog = branch_action_catalog(self._capability)
            self._predicate_catalog = PredicateProposalCatalog.create(
                vocabulary_namespace="memorii.governed_semantic_inputs",
                proposal_capability_fingerprint=self._capability,
                predicates=tuple(sorted((
                    *self._predicate_catalog.predicates,
                    *(PredicatePromptContract.create(
                        predicate_id=predicate, description=description, subject_value_kind="entity",
                        object_value_kind="entity" if literal is None else "literal", object_literal_type=literal,
                        supported_commitments=("asserted",),
                    ) for predicate, description, literal in additional),
                ), key=lambda item: item.predicate_id)),
                catalog_schema_fingerprint=self._predicate_catalog.catalog_schema_fingerprint,
            )
        self._prompt = RegisteredSemanticPromptBinding(
            prompt_ref="memorii.project_assertions@1",
            prompt_registration_digest=self._policy.prompt_schema_digest,
            prompt_content_digest=self._policy.prompt_schema_digest,
            output_schema_fingerprint=self._policy.prompt_schema_digest,
            owner_fingerprint=self._policy.component_fingerprint_digest,
            visibility_policy_digest=self._policy.egress_policy_digest,
            redaction_policy_digest=self._policy.egress_policy_digest,
        )
        self._proposer = SemanticProposerManifest.create(
            proposer_id=(
                "memorii-luna-stanza-project-assertions"
                if self._policy.luna_stanza_profile_digest is not None
                else "openai-responses-project-assertions"
            ),
            proposer_kind="remote",
            runtime_fingerprint=self._policy.component_fingerprint_digest,
            model_artifact_fingerprint=self._policy.provider_binding_digest,
            tokenizer_or_template_fingerprint=self._policy.prompt_schema_digest,
            structured_output_capability_fingerprint=self._capability,
        )
        if self._lane_set is not None:
            from memorii.core.memory_evolution.source_attributed_open_policy import (
                source_attributed_open_predicate_template,
            )

            selection = self._lane_set.selection
            self._predicate_catalog = PredicateProposalCatalog.create(
                vocabulary_namespace="memorii.source_attributed_open",
                proposal_capability_fingerprint=self._capability,
                predicates=(PredicatePromptContract.create(
                    predicate_id=source_attributed_open_predicate_template().predicate_id,
                    description="source-attributed open relationship policy",
                    subject_value_kind="entity", object_value_kind="entity", object_literal_type=None,
                    supported_commitments=("asserted",),
                ),),
                catalog_schema_fingerprint=self._predicate_catalog.catalog_schema_fingerprint,
            )
            self._prompt = RegisteredSemanticPromptBinding(
                prompt_ref="memorii.open_graph@2", prompt_registration_digest=selection.selection_digest,
                prompt_content_digest=selection.prompt_digest, output_schema_fingerprint=selection.output_schema_digest,
                owner_fingerprint=selection.component_fingerprint, visibility_policy_digest=self._policy.egress_policy_digest,
                redaction_policy_digest=self._policy.egress_policy_digest,
            )
            self._proposer = SemanticProposerManifest.create(
                proposer_id="memorii-open-luna-graph-v2", proposer_kind="remote",
                runtime_fingerprint=selection.component_fingerprint,
                model_artifact_fingerprint=selection.model_release_sha256,
                tokenizer_or_template_fingerprint=selection.prompt_digest,
                structured_output_capability_fingerprint=self._capability,
            )
            if literal_date_selection is not None:
                from memorii.core.semantic_ingestion.open_graph_proposals import OPEN_GRAPH_ISO_DATE_PROMPT

                prompt_digest = sha256(OPEN_GRAPH_ISO_DATE_PROMPT.encode("utf-8")).hexdigest()
                self._prompt = RegisteredSemanticPromptBinding(
                    prompt_ref="memorii.open_graph_iso_date@1",
                    prompt_registration_digest=literal_date_selection.selection_digest,
                    prompt_content_digest=prompt_digest, output_schema_fingerprint=selection.output_schema_digest,
                    owner_fingerprint=literal_date_selection.component_fingerprint,
                    visibility_policy_digest=self._policy.egress_policy_digest,
                    redaction_policy_digest=self._policy.egress_policy_digest,
                )
                self._proposer = SemanticProposerManifest.create(
                    proposer_id="memorii-open-luna-graph-iso-date-v1", proposer_kind="remote",
                    runtime_fingerprint=literal_date_selection.component_fingerprint,
                    model_artifact_fingerprint=selection.model_release_sha256,
                    tokenizer_or_template_fingerprint=prompt_digest,
                    structured_output_capability_fingerprint=self._capability,
                )

    def materialize(
        self,
        *,
        source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
        default_catalog: bool = False,
        learned_mentors: bool = False,
        learned_relation_id: LearnedRelationId | None = None,
    ) -> CurrentBootstrapV3Materialization:
        if learned_mentors:
            if learned_relation_id is not None:
                raise CurrentBootstrapV3MaterializationError("catalog dispatch is ambiguous")
            learned_relation_id = "mentors"
        if default_catalog and learned_relation_id is not None:
            raise CurrentBootstrapV3MaterializationError("catalog dispatch is ambiguous")
        if self._lane_set is not None and (default_catalog or learned_relation_id is not None):
            raise CurrentBootstrapV3MaterializationError("open extraction cannot use a closed predicate catalog")
        if isinstance(source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
            source = type(source).model_validate(source.model_dump(mode="python"))
            if (self._lane_set is None or self._model_policy_is_current is None
                    or not self._model_policy_is_current(source.preparation_policy)):
                raise CurrentBootstrapV3MaterializationError("model sentence policy is unavailable or no longer current")
        routes = source.segment_language_routes.routes
        segments = {segment.segment_id: segment for segment in source.segments}
        if (
            (source.status != "complete" and not isinstance(source, ModelPartialPreparedSourceV4))
            or not routes
            or len(segments) != len(source.segments)
            or set(segments) != {route.segment_id for route in routes}
            or not all(isinstance(route, SegmentLanguageRoute if self._lane_set is not None
                                  else BootstrapFreeformSegmentLanguageRoute) for route in routes)
            or (self._lane_set is not None and not isinstance(source, (PreparedSourceV2, ModelPreparedSourceV3, ModelPartialPreparedSourceV4)))
        ):
            raise CurrentBootstrapV3MaterializationError("prepared source has no current Bootstrap V3 freeform route closure")
        bindings: list[BootstrapAnalysisRouteBinding] = []
        requests: list[BootstrapSemanticProposalRequestV3] = []
        segment_manifests: list[tuple[str, AnalyzerManifest, AnalyzerManifest, PredicateEventManifest]] = []
        for route in routes:
            segment = segments[route.segment_id]
            if self._lane_set is not None:
                assert isinstance(route, SegmentLanguageRoute) and isinstance(source, (PreparedSourceV2, ModelPreparedSourceV3, ModelPartialPreparedSourceV4))
                proofs = tuple(proof for proof in source.detected_proofs if proof.route.segment_id == route.segment_id)
                if len(proofs) != 1 or proofs[0].route.manifest_route != route:
                    raise CurrentBootstrapV3MaterializationError("detected route proof is unavailable")
                transient_route = proofs[0].route
                selected_lanes = self._lane_set.for_route(transient_route)
                segment_manifests.append((segment.segment_id, selected_lanes.stanza_manifest,
                                          selected_lanes.spacy_manifest, selected_lanes.predicate_manifest))
            else:
                assert isinstance(route, BootstrapFreeformSegmentLanguageRoute)
                transient_route = route
                selected_lanes = self._lanes
            binding = self._binding(source=source, route=transient_route, lanes=selected_lanes)
            if (self._lane_set is not None and
                    (not isinstance(route, SegmentLanguageRoute) or binding.resource_binding != route.resource_binding)):
                raise CurrentBootstrapV3MaterializationError("detected route analyzer resources are substituted")
            provenance = BootstrapAnalysisProvenanceV1.from_binding(binding)
            if isinstance(source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
                sentence_proofs = tuple(
                    item for item in source.segmentation.parents
                    if item.parent_segment_id == segment.parent_projection_segment_id
                )
                if len(sentence_proofs) != 1:
                    raise CurrentBootstrapV3MaterializationError("model sentence proof is unavailable")
                projection = ModelAnalysisRouteProjectionV3.create(
                    bootstrap_route=transient_route, binding=binding,
                    bootstrap_analysis_provenance=provenance, segmentation_proof=sentence_proofs[0],
                )
            else:
                projection_type = DetectedAnalysisRouteProjectionV2 if self._lane_set is not None else BootstrapAnalysisRouteProjection
                projection = projection_type.create(
                    bootstrap_route=transient_route, binding=binding, bootstrap_analysis_provenance=provenance,
                )
            context = SourceSpanReference.create(
                source_id=source.source_id,
                projection_digest=segment.context_projection_span.artifact.artifact_digest,
                projection_segment_id=segment.parent_projection_segment_id,
                retained_text_artifact=source.semantic_text_projection.retained_text_artifact,
                projection_span=segment.context_projection_span,
                segment_local_span=segment.context_segment_span,
                text_mapping_proof=segment.text_mapping_proof,
                source_reference=None,
            )
            analysis_type = (
                ModelSegmentAnalysisInputV3 if isinstance(source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4))
                else DetectedSegmentAnalysisInputV2 if self._lane_set is not None
                else BootstrapSegmentAnalysisInputV3
            )
            analysis = analysis_type.create(
                schema_version=3, source_id=source.source_id, source_digest=source.source_digest,
                preparation_fingerprint=source.preparation_fingerprint, segment_id=segment.segment_id,
                parent_projection_segment_id=segment.parent_projection_segment_id,
                segment_governance=segment.segment_governance,
                message_admission_identity=segment.message_admission_identity,
                governance_carrier_artifact=source.governance_carrier_artifact,
                context_text=context, segment_text=source.semantic_text,
                bootstrap_projection=projection, bootstrap_analysis_provenance=provenance,
            )
            proposal_type = (
                ModelSemanticProposalRequestV3 if isinstance(source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4))
                else DetectedSemanticProposalRequestV2 if self._lane_set is not None
                else BootstrapSemanticProposalRequestV3
            )
            requests.append(proposal_type.create(
                schema_version=3, segment=analysis,
                semantic_context_fingerprint=segment.segment_governance.message_semantic_context_digest,
                provider_egress_decision_digest=segment.segment_governance.provider_egress_decision_digest,
                proposal_capability_fingerprint=self._capability,
                predicate_catalog=(
                    self._learned_predicate_catalog(learned_relation_id)
                    if learned_relation_id is not None
                    else self._default_predicate_catalog()
                    if default_catalog
                    else self._predicate_catalog
                ),
                action_proposal_catalog=self._action_catalog,
                registered_prompt=self._prompt, proposer_manifest=self._proposer,
                bootstrap_analysis_provenance=provenance,
            ))
            bindings.append(binding)
        policy = BootstrapV3PayloadLimitPolicy.create(**{
            field: (1_000_000 if field.endswith("bytes") else max(8, 4 * len(routes))
                    if field == "max_proposal_attempts" and (
                        self._policy.luna_stanza_profile_digest is not None or self._lane_set is not None
                    ) else 8)
            for field in BootstrapV3PayloadLimitPolicy.model_fields
            if field not in {"schema_version", "policy_digest"}
        })
        limits = BootstrapV3PayloadLimitAuthority.create(
            policy=policy, source_id=source.source_id, source_digest=source.source_digest,
            preparation_fingerprint=source.preparation_fingerprint,
        )
        requests_tuple = tuple(sorted(requests, key=lambda value: value.segment.segment_id))
        runtime_body = {"proposal_requests": requests_tuple, "payload_limit_authority": limits}
        runtime_type = (ModelRuntimeAuthorityV3 if isinstance(source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4))
                        else DetectedRuntimeAuthorityV2 if self._lane_set is not None else BootstrapV3RuntimeAuthority)
        runtime_domain = (b"memorii.semantic-ingestion.model-runtime-authority.v3" if isinstance(source, (ModelPreparedSourceV3, ModelPartialPreparedSourceV4))
                          else b"memorii.semantic-ingestion.detected-runtime-authority.v2" if self._lane_set is not None
                          else b"memorii.semantic-ingestion.bootstrap-v3-runtime-authority.v3")
        runtime = runtime_type(
            **runtime_body,
            authority_digest=contract_digest(runtime_domain, runtime_body),
        )
        binding_body = {
            "source_id": source.source_id, "source_digest": source.source_digest,
            "preparation_fingerprint": source.preparation_fingerprint, "bindings": tuple(bindings),
        }
        return CurrentBootstrapV3Materialization(
            runtime_authority=runtime,
            route_bindings=BootstrapAnalysisRouteBindingSet(
                **binding_body,
                binding_set_digest=contract_digest(
                    b"memorii.semantic-ingestion.bootstrap-analysis-route-binding-set.v1", binding_body
                ),
            ),
            stanza_manifest=self._stanza, spacy_manifest=self._spacy,
            predicate_manifest=self._predicate, temporal_manifest=self._temporal,
            source=source,
            segment_analyzer_manifests=tuple(segment_manifests),
        )

    def _default_predicate_catalog(self) -> PredicateProposalCatalog:
        corpus = load_default_catalog_acceptance_corpus()
        predicates = list(self._predicate_catalog.predicates)
        for row in corpus.rows:
            predicates.append(PredicatePromptContract.create(
                predicate_id=row.relation_id,
                description=row.meaning,
                subject_value_kind="entity",
                object_value_kind="literal" if row.object_value_type is not None else "entity",
                object_literal_type=(
                    DEFAULT_CATALOG_LITERAL_TYPES[row.object_value_type]
                    if row.object_value_type is not None else None
                ),
                supported_commitments=("asserted",),
            ))
        return PredicateProposalCatalog.create(
            vocabulary_namespace="memorii.default_catalog",
            proposal_capability_fingerprint=self._capability,
            predicates=tuple(sorted(predicates, key=lambda item: item.predicate_id)),
            catalog_schema_fingerprint="7c2fef7072d3996b93949eab7db1701d5458379a6b65d96f5851415d748fb0e0",
        )

    def _learned_predicate_catalog(self, relation_id: LearnedRelationId) -> PredicateProposalCatalog:
        """Issue the registered relation grammar from a pinned version."""
        relation = registered_learned_relation(relation_id)
        if relation is None:
            raise CurrentBootstrapV3MaterializationError("learned relation is unavailable")
        predicates = tuple(sorted(
            (*self._default_predicate_catalog().predicates, PredicatePromptContract.create(
                predicate_id=relation_id,
                description=relation.definition[0].lower() + relation.definition[1:-1],
                subject_value_kind="entity",
                object_value_kind="entity",
                object_literal_type=None,
                supported_commitments=("asserted",),
            )),
            key=lambda item: item.predicate_id,
        ))
        return PredicateProposalCatalog.create(
            vocabulary_namespace="memorii.learned_ontology.agent_local",
            proposal_capability_fingerprint=self._capability,
            predicates=predicates,
            catalog_schema_fingerprint="7c2fef7072d3996b93949eab7db1701d5458379a6b65d96f5851415d748fb0e0",
        )

    def _binding(
        self, *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
        route: BootstrapFreeformSegmentLanguageRoute | BootstrapDetectedSegmentLanguageRoute,
        lanes: CurrentBootstrapV3InstalledLanes,
    ) -> BootstrapAnalysisRouteBinding:
        selected_language = route.selected_language if isinstance(route, BootstrapDetectedSegmentLanguageRoute) else route.declared_language
        resource = SegmentLanguageResourceBinding.create(
            selected_language=selected_language, proposal_capability_fingerprint=self._capability,
            stanza_analyzer_manifest_digest=lanes.stanza_manifest.manifest_digest,
            spacy_analyzer_manifest_digest=lanes.spacy_manifest.manifest_digest,
            predicate_event_manifest_digest=lanes.predicate_manifest.manifest_digest,
            temporal_resolver_manifest_digest=lanes.temporal_manifest.manifest_digest,
        )
        body = {
            "source_id": source.source_id, "source_digest": source.source_digest,
            "preparation_fingerprint": source.preparation_fingerprint, "segment_id": route.segment_id,
            "parent_projection_segment_id": route.parent_projection_segment_id,
            "bootstrap_route_digest": route.route_digest,
            "segment_text_artifact_id": route.segment_text_artifact_id,
            "segment_text_artifact_digest": route.segment_text_artifact_digest,
            "segment_text_content_digest": route.segment_text_content_digest,
            "selected_language": selected_language, "resource_binding": resource,
            "proposal_capability_fingerprint": self._capability,
            "stanza_analyzer_manifest_digest": lanes.stanza_manifest.manifest_digest,
            "spacy_analyzer_manifest_digest": lanes.spacy_manifest.manifest_digest,
            "predicate_event_manifest_digest": lanes.predicate_manifest.manifest_digest,
            "temporal_resolver_manifest_digest": lanes.temporal_manifest.manifest_digest,
        }
        return BootstrapAnalysisRouteBinding(
            **body,
            binding_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-analysis-route-binding.v1", body),
        )

    def _digest(self, label: str) -> str:
        return contract_digest(
            b"memorii.semantic-ingestion.current-bootstrap-v3-material.v1",
            {"label": label, "resource_policy_digest": self._policy.policy_digest},
        )


__all__ = [
    "CurrentBootstrapV3Materialization", "CurrentBootstrapV3MaterializationError",
    "CurrentBootstrapV3RequestMaterializer",
]
