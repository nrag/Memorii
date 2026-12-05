"""Current-release Bootstrap V3 host material for a local Level 2 installation.

This module deliberately constructs one Bootstrap V3 release family.  The
``local_level2`` value is an installation authorization mode; it is never a
second semantic profile, a test authority, or a production certificate.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.bootstrap_profile import (
    BOOTSTRAP_COORDINATE,
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
    CurrentBootstrapReleaseAssertion,
    HostBootstrapMaterialPresentation,
    HostVerifiedBootstrapMaterial,
    HostVerifiedBootstrapReleaseEvidence,
    VerifiedBootstrapProfile,
    verify_bootstrap_profile,
)
from memorii.core.memory_evolution.capability_monitoring import (
    CAPABILITY_MONITOR_SEQUENTIAL_IMPLEMENTATION_FINGERPRINT,
    CapabilityAuthorizationCheckpoint,
    CapabilityEvidenceWindow,
    CapabilityMonitor,
    CapabilityMonitoringPolicy,
    SequentialTestManifest,
)
from memorii.core.memory_evolution.conflict_attention import (
    ActiveSemanticConflictResolverAuthority,
    SemanticConflictAuthorityResolution,
    SemanticConflictAuthorityResolutionRequest,
    SemanticConflictResolverAuthority,
)
from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
from memorii.core.memory_evolution.observation_activation_configuration import (
    LocalLevel2ObservationActivationTargetConfiguration,
    VerifiedLocalLevel2ObservationActivationTarget,
    local_level2_package_root_digest,
    resolve_verified_observation_activation_target,
)
from memorii.core.memory_evolution.projection_history import (
    SemanticConflictResolverAuthorityRepository,
)
from memorii.core.memory_evolution.typed_value_declarations import (
    ProtectedDeclarationParseLimits,
)
from memorii.core.memory_evolution.typed_value_decoder_sources import (
    ProtectedDecoderSourceManifestLimits,
)
from memorii.core.memory_evolution.typed_value_publication import (
    DecoderSourceSnapshotPin,
    ProtectedTypedValuePublicationLimits,
    ProtectedTypedValuePublicationPins,
    parse_typed_value_publication_manifest,
)
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    ProtectedTypedValueRegistryConfiguration,
    ProtectedTypedValueRegistryPublicationConfiguration,
    verify_configured_typed_value_registry_history,
)
from memorii.core.memory_evolution.typed_value_registry_history import ProtectedTypedValueRegistryHistory
from memorii.core.memory_evolution.writer_admission import (
    SemanticConflictAuthorityAdministrationGrant,
    SemanticWriterAdmissionStore,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import RecoverableBootstrapV3ProposalProducer
from memorii.core.semantic_ingestion.capability import (
    AuthorizedSemanticIngestionRuntime,
    BuiltInLocalHostSemanticIngestionCapability,
    SemanticDeploymentAuthorizationUse,
    SemanticIngestionRuntimeAuthorization,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    PredicateTemporalRule,
    PredicateTrustRule,
    SemanticArbitrationPolicyBundle,
    SemanticPipelinePolicy,
    TemporalPolicySnapshot,
    TimeInterval,
    TrustPolicySnapshot,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_authority_evaluation import current_authority_evaluation
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import (
    CurrentBootstrapV3InstalledLanes,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaProjectAssertionTransport,
    ProjectAssertionDispatchResult,
    luna_request_allows_egress,
)
from memorii.core.semantic_ingestion.luna_semantic_gate import qualify_luna_dispatch
from memorii.core.semantic_ingestion.luna_stanza_profile import (
    LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX,
    VerifiedLunaStanzaProfile,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaStanzaProjectAssertionRecovery
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    BootstrapV3OpenAIProjectAssertionsTransport,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder
from memorii.core.semantic_ingestion.project_assertions import (
    ProjectAssertionProviderProposalAdapter,
)
from memorii.core.semantic_ingestion.project_assertions_profile import (
    ProjectAssertionsProfileBundle,
    load_project_assertions_bundle,
)
from memorii.core.semantic_ingestion.source_normalization_host import (
    SourceNormalizationHostBundleBuilder,
)
from memorii.core.semantic_ingestion.stanza_project_assertions import StanzaProjectAssertionRecovery

if TYPE_CHECKING:
    from memorii.core.harness_state.native_memory_authority import NativeMemoryDeployment
    from memorii.core.semantic_ingestion.catalog_authority import PairedEvaluationAuthority
    from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
    from memorii.core.semantic_ingestion.learned_relation import PairedEvaluationCatalogBundle
    from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4
    from memorii.core.semantic_ingestion.model_sentence_segmentation import SentenceSegmentationPolicy
    from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
    from memorii.core.semantic_ingestion.source_clause_capability import SourceClauseSelectionV1
    from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
    from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
    from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3Lanes, SourceLiteralV3LaneSet
    from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability
    from memorii.core.semantic_ingestion.source_nominal_date_capability import SourceNominalDateSelectionV1
    from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority


_DIGEST = r"^[0-9a-f]{64}$"
logger = logging.getLogger(__name__)
_PREDICATES = ("project_deadline", "project_owner", "project_status")
_LOCAL_LEVEL2_REGISTRY_HISTORY_CACHE: dict[
    tuple[str, str, str, str], ProtectedTypedValueRegistryHistory
] = {}


class CurrentBootstrapV3AuthorityError(ValueError):
    """Installed material or its local authorization failed closed validation."""


class LocalLevel2BootstrapV3Authorization(BaseModel):
    """Closed, installation-bound authorization for the one Bootstrap V3 release."""

    schema_id: Literal["memorii.semantic_ingestion.local_level2_bootstrap_v3_authorization"]
    schema_version: Literal[1]
    authority_kind: Literal["local_level2_operator"]
    execution_class: Literal["local_level2"]
    installation_id: str = Field(min_length=1)
    hermes_home_digest: str = Field(pattern=_DIGEST)
    bootstrap_profile_verification_digest: str = Field(pattern=_DIGEST)
    bootstrap_manifest_digest: str = Field(pattern=_DIGEST)
    component_root_digest: str = Field(pattern=_DIGEST)
    project_assertions_catalog_digest: str = Field(pattern=_DIGEST)
    project_assertions_prompt_digest: str = Field(pattern=_DIGEST)
    project_assertions_output_schema_digest: str = Field(pattern=_DIGEST)
    project_assertions_provider_binding_digest: str = Field(pattern=_DIGEST)
    project_assertions_egress_policy_digest: str = Field(pattern=_DIGEST)
    issued_at: datetime
    expires_at: datetime
    authorization_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _validate_digest_and_expiry(self) -> LocalLevel2BootstrapV3Authorization:
        if self.issued_at.tzinfo is None or self.expires_at.tzinfo is None or self.expires_at <= self.issued_at:
            raise ValueError("local Bootstrap V3 authorization lifetime is invalid")
        body = self.model_dump(mode="python", exclude={"authorization_digest"})
        if self.authorization_digest != contract_digest(
            b"memorii.semantic-ingestion.local-level2-bootstrap-v3-authorization.v1", body
        ):
            raise ValueError("local Bootstrap V3 authorization digest mismatch")
        return self

    @classmethod
    def create(cls, **body: object) -> LocalLevel2BootstrapV3Authorization:
        return cls.model_validate({
            **body,
            "authorization_digest": contract_digest(
                b"memorii.semantic-ingestion.local-level2-bootstrap-v3-authorization.v1", body
            ),
        })


class NativeLocalBootstrapV3Authorization(BaseModel):
    """A local no-egress activation derived from a verified native owner grant."""

    schema_id: Literal["memorii.semantic_ingestion.native_local_bootstrap_v3_authorization"] = (
        "memorii.semantic_ingestion.native_local_bootstrap_v3_authorization"
    )
    schema_version: Literal[1] = 1
    installation_id: str = Field(min_length=1)
    deployment_digest: str = Field(pattern=_DIGEST)
    package_digest: str = Field(pattern=_DIGEST)
    bootstrap_profile_verification_digest: str = Field(pattern=_DIGEST)
    bootstrap_manifest_digest: str = Field(pattern=_DIGEST)
    component_root_digest: str = Field(pattern=_DIGEST)
    resource_policy_digest: str = Field(pattern=_DIGEST)
    issued_at: datetime
    expires_at: datetime

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_lifetime(self) -> NativeLocalBootstrapV3Authorization:
        if self.issued_at.utcoffset() is None or self.expires_at.utcoffset() is None or self.issued_at >= self.expires_at:
            raise ValueError("native Bootstrap V3 authorization lifetime is invalid")
        return self

    @property
    def authorization_digest(self) -> str:
        return contract_digest(
            b"memorii.semantic-ingestion.native-local-bootstrap-v3-authorization.v1",
            self.model_dump(mode="python"),
        )


_LocalBootstrapAuthorization = LocalLevel2BootstrapV3Authorization | NativeLocalBootstrapV3Authorization


@dataclass(frozen=True)
class VerifiedBootstrapV3ResourcePolicy:
    """Verified package resources used by the fixed project-assertion adapter."""

    catalog_digest: str
    prompt_schema_digest: str
    provider_binding_digest: str
    egress_policy_digest: str
    component_fingerprint_digest: str
    policy_digest: str
    provider_model: str | None = None
    provider_model_release_sha256: str | None = None
    luna_stanza_profile_digest: str | None = None

    @classmethod
    def from_bundle(cls, bundle: ProjectAssertionsProfileBundle) -> VerifiedBootstrapV3ResourcePolicy:
        digests = dict(bundle.profile_digests)
        required = {
            "semantic_contract_digest",
            "prompt_schema_digest",
            "profile_manifest_digest",
            "egress_policy_digest",
            "component_fingerprint_digest",
        }
        if set(digests) != {
            "profile_manifest_digest", "semantic_contract_digest", "component_fingerprint_digest",
            "prompt_schema_digest", "predicate_catalog_digest", "egress_policy_digest",
        } or any(not isinstance(digests[key], str) for key in required):
            raise CurrentBootstrapV3AuthorityError("installed Bootstrap V3 resource policy is invalid")
        body = {
            "catalog_digest": digests["predicate_catalog_digest"],
            "prompt_schema_digest": digests["prompt_schema_digest"],
            "provider_binding_digest": digests["profile_manifest_digest"],
            "egress_policy_digest": digests["egress_policy_digest"],
            "component_fingerprint_digest": digests["component_fingerprint_digest"],
        }
        return cls(
            **body,
            policy_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-v3-resource-policy.v1", body),
        )

    def for_extraction_model(self, model: str, *, release_sha256: str) -> VerifiedBootstrapV3ResourcePolicy:
        """Bind the publisher-attested provider release to the installed profile."""
        if (
            not isinstance(model, str) or re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}", model) is None
            or not isinstance(release_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", release_sha256) is None
        ):
            raise CurrentBootstrapV3AuthorityError("governed Bootstrap V3 extraction model release identity is invalid")
        if (self.provider_model, self.provider_model_release_sha256) == (model, release_sha256):
            return self
        if self.provider_model is not None:
            raise CurrentBootstrapV3AuthorityError("governed Bootstrap V3 extraction model release is already bound")
        provider_binding_digest = contract_digest(
            b"memorii.semantic-ingestion.governed-bootstrap-v3-model.v1",
            {
                "installed_provider_binding_digest": self.provider_binding_digest,
                "model": model,
                "model_release_sha256": release_sha256,
            },
        )
        policy_digest = contract_digest(b"memorii.semantic-ingestion.bootstrap-v3-resource-policy.v1", {
            "catalog_digest": self.catalog_digest,
            "prompt_schema_digest": self.prompt_schema_digest,
            "provider_binding_digest": provider_binding_digest,
            "egress_policy_digest": self.egress_policy_digest,
            "component_fingerprint_digest": self.component_fingerprint_digest,
        })
        return replace(
            self, provider_binding_digest=provider_binding_digest, policy_digest=policy_digest,
            provider_model=model, provider_model_release_sha256=release_sha256,
        )

    def for_luna_stanza_recovery(self, profile: VerifiedLunaStanzaProfile) -> VerifiedBootstrapV3ResourcePolicy:
        model_policy = self.for_extraction_model(profile.model, release_sha256=profile.model_release_sha256)
        binding = {
            "model_policy_digest": model_policy.policy_digest,
            "recovery_profile_digest": profile.profile_digest,
        }
        return replace(
            model_policy,
            provider_binding_digest=contract_digest(
                b"memorii.semantic-ingestion.bootstrap-v3-luna-stanza-provider.v1", binding,
            ),
            policy_digest=contract_digest(
                b"memorii.semantic-ingestion.bootstrap-v3-luna-stanza-policy.v1", binding,
            ),
            luna_stanza_profile_digest=profile.profile_digest,
        )


class LocalLevel2BootstrapV3DeploymentVerifier:
    """Host-owned verifier for exact local authorization bytes and revalidation."""

    def __init__(
        self, *, authorization: _LocalBootstrapAuthorization, profile: VerifiedBootstrapProfile,
        native_authority_is_current: Callable[[], bool] | None = None,
    ) -> None:
        self._authorization = authorization
        self._profile = profile
        self._native_authority_is_current = native_authority_is_current

    def verify(
        self,
        *,
        authorization_bytes: bytes,
        use: SemanticDeploymentAuthorizationUse,
        server_time: datetime,
    ) -> SemanticIngestionRuntimeAuthorization | None:
        if (
            not _is_live(self._authorization, server_time)
            or authorization_bytes != _authorization_bytes(self._authorization)
            or not _native_authority_current(self._authorization, self._native_authority_is_current)
        ):
            return None
        if (
            use.profile_manifest_digest != self._profile.artifacts.profile_manifest.profile_digest
            or use.verified_bootstrap_release_digest != self._profile.verification_digest
        ):
            return None
        body = {
            "authorization_digest": sha256(authorization_bytes).hexdigest(),
            "target_profile_manifest_digest": use.profile_manifest_digest,
            "verified_bootstrap_release_digest": use.verified_bootstrap_release_digest,
            "deployment_artifact_digest": self._authorization.bootstrap_manifest_digest,
            "authority_snapshot_digest": self._authorization.authorization_digest,
            "active_epoch": 1,
            "expires_at": self._authorization.expires_at,
            "signer_id": _local_operator_signer(self._authorization),
        }
        return SemanticIngestionRuntimeAuthorization(
            **body,
            decision_digest=contract_digest(b"memorii.semantic-ingestion.verified-deployment-authorization.v1", body),
        )


@dataclass(frozen=True)
class LocalLevel2MonitoredCapabilityActivation:
    """Initialize the local V3 capability from verified installation evidence.

    This is a Level 2 installation attestation, not a traffic canary or a
    production certification.  The monitor remains the only writer of the
    persisted capability status.
    """

    authorization: _LocalBootstrapAuthorization
    resource_policy: VerifiedBootstrapV3ResourcePolicy
    source_literal_lanes: SourceLiteralV3LaneSet | None = None
    selection_is_current: Callable[[], bool] | None = None

    def __post_init__(self) -> None:
        if (self.source_literal_lanes is None) != (self.selection_is_current is None):
            raise ValueError("detected capability monitoring requires its current selection")

    def initialize_capability_status(
        self, *, writers: SemanticWriterAdmissionStore, now_provider: Callable[[], datetime]
    ) -> None:
        now = now_provider()
        if not _is_live(self.authorization, now):
            raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 authorization is unavailable")
        if self.source_literal_lanes is not None:
            if (self.selection_is_current is None or not self.selection_is_current()
                    or self.source_literal_lanes.resource_policy_digest != self.resource_policy.policy_digest):
                raise CurrentBootstrapV3AuthorityError("detected capability selection is unavailable")
            capability_fingerprint = self.source_literal_lanes.proposal_capability_fingerprint
            artifact_fingerprint = self.source_literal_lanes.selection.component_fingerprint
        else:
            capability_fingerprint = CurrentBootstrapV3InstalledLanes(
                resource_policy=self.resource_policy
            ).proposal_capability_fingerprint
            artifact_fingerprint = self.resource_policy.component_fingerprint_digest
        implementation = CAPABILITY_MONITOR_SEQUENTIAL_IMPLEMENTATION_FINGERPRINT
        policy = CapabilityMonitoringPolicy.create(
            capability_fingerprint=capability_fingerprint,
            monitoring_policy_revision="bootstrap-v3-local-level2-installation-v1",
            maximum_independent_label_age=timedelta(days=1),
            maximum_canary_success_age=timedelta(days=1),
            minimum_labeled_clusters_per_window=1,
            label_window=timedelta(days=1),
            paused_traffic_grace_period=timedelta(hours=1),
            label_pipeline_outage_grace_period=timedelta(hours=1),
            stale_evidence_action="evidence_only",
            metric_gates=(),
            family_wise_alpha_budget="0.1",
            sequential_test_manifest=SequentialTestManifest.create(
                method="time_uniform_confidence_sequence",
                bounded_value_lower="0",
                bounded_value_upper="1",
                spending_rule_id="inverse_quadratic_union_bound_v1",
                implementation_fingerprint=implementation,
            ),
            breach_action="evidence_only",
            activation_mode="verified_installation",
        )
        evidence = CapabilityEvidenceWindow.create(
            capability_fingerprint=capability_fingerprint,
            monitoring_policy_digest=policy.policy_digest,
            sequential_implementation_fingerprint=implementation,
            observations=(),
            latest_independent_label_at=None,
            latest_canary_success_at=None,
            traffic_state="active",
            # This is installation evidence.  Its identity must survive a
            # service reopen while the sidecar authorization remains current;
            # startup time is not a new traffic-state transition.
            traffic_state_changed_at=self.authorization.issued_at,
            label_pipeline_state="healthy",
            label_pipeline_state_changed_at=self.authorization.issued_at,
        )
        checkpoint_body = {
            "capability_fingerprint": capability_fingerprint,
            "monitoring_policy_digest": policy.policy_digest,
            "deployment_authorization_digest": self.authorization.authorization_digest,
            "deployment_artifact_raw_digest": self.authorization.bootstrap_manifest_digest,
            "target_artifact_digest": artifact_fingerprint,
            "approval_release_digest": self.authorization.bootstrap_profile_verification_digest,
            "expires_at": self.authorization.expires_at,
            "signer_subject_id": _local_operator_signer(self.authorization),
            "signing_key_reference": _local_operator_key_reference(self.authorization),
            "authority_snapshot_digest": self.authorization.authorization_digest,
            "active_epoch": 1,
        }
        checkpoint = CapabilityAuthorizationCheckpoint(
            **checkpoint_body,
            checkpoint_digest=contract_digest(
                b"memorii.semantic-ingestion.capability-authorization-checkpoint.v1",
                checkpoint_body,
            ),
        )
        CapabilityMonitor(
            writers=writers,
            now=now_provider,
            policies=(policy,),
            authorization_checkpoints=(checkpoint,),
        ).initialize_active_from_verified_evidence(
            evidence=evidence
        )


class LocalLevel2CurrentBootstrapReleaseVerifier:
    """Revalidates the exact local authorization at each existing V3 write phase."""

    def __init__(
        self, *, authorization: _LocalBootstrapAuthorization,
        now_provider: Callable[[], datetime] = lambda: datetime.now(UTC),
        native_authority_is_current: Callable[[], bool] | None = None,
        registered_native_source: tuple[str, str] | None = None,
        source_literal_lanes: SourceLiteralV3LaneSet | None = None,
        source_selection_is_current: Callable[[], bool] | None = None,
        model_policy_is_current: Callable[[SentenceSegmentationPolicy], bool] | None = None,
        partial_source_is_authorized: Callable[[ModelPartialPreparedSourceV4], bool] | None = None,
    ) -> None:
        self._authorization = authorization
        self._now = now_provider
        self._native_authority_is_current = native_authority_is_current
        self._registered_native_source = registered_native_source
        if (source_literal_lanes is None) != (source_selection_is_current is None):
            raise ValueError("detected source authority requires the verified lanes and current selection")
        self._source_literal_lanes = source_literal_lanes
        self._source_selection_is_current = source_selection_is_current
        self._model_policy_is_current = model_policy_is_current
        self._partial_source_is_authorized = partial_source_is_authorized

    def authorizes_model_segmentation_policy(self, policy: SentenceSegmentationPolicy) -> bool:
        """Recheck the selected model policy and its live asset binding."""
        return (
            self._model_policy_is_current is not None
            and self._source_literal_lanes is not None and self._source_selection_is_current is not None
            and _is_live(self._authorization, self._now()) and self._source_selection_is_current()
            and self._model_policy_is_current(policy)
        )

    def authorizes_model_partial_source(self, source: object) -> bool:
        """Accept opt-in partial evidence only through a selected host verifier."""
        from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4

        if (type(source) is not ModelPartialPreparedSourceV4 or self._partial_source_is_authorized is None
                or self._source_literal_lanes is None):
            return False
        try:
            source = ModelPartialPreparedSourceV4.model_validate(source.model_dump(mode="python"))
            return (
                self.authorizes_model_segmentation_policy(source.preparation_policy)
                and source.source_selection_digest == self._source_literal_lanes.selection.selection_digest
                and source.detector_fingerprint == self._source_literal_lanes.detector_fingerprint
                and all(self.authorizes_detected_route(proof.route) for proof in source.detected_proofs)
                and self._partial_source_is_authorized(source)
            )
        except (TypeError, ValueError):
            return False

    def authorizes_detected_route(self, route: BootstrapDetectedSegmentLanguageRoute) -> bool:
        """Recheck the exact installed selector before publishing a detected route."""
        if (
            self._source_literal_lanes is None or self._source_selection_is_current is None
            or not _is_live(self._authorization, self._now()) or not self._source_selection_is_current()
        ):
            return False
        try:
            self._source_literal_lanes.for_route(route)
        except ValueError:
            return False
        return True

    def authorizes_detected_preparation(self, producer: object) -> bool:
        """Require the preparation model and selector bound to this live verifier."""
        from memorii.core.semantic_ingestion.model_source_preparation import ModelTextPreparationProducer
        from memorii.core.semantic_ingestion.source_preparation import BootstrapDetectedTextPreparationProducer

        return (
            isinstance(producer, BootstrapDetectedTextPreparationProducer)
            and (not isinstance(producer, ModelTextPreparationProducer)
                 or self.authorizes_model_segmentation_policy(producer.model_preparation_policy))
            and self._source_literal_lanes is not None and self._source_selection_is_current is not None
            and _is_live(self._authorization, self._now()) and self._source_selection_is_current()
            and producer.selection_digest == self._source_literal_lanes.selection.selection_digest
            and producer.detector_fingerprint == self._source_literal_lanes.detector_fingerprint
        )

    @property
    def authorizes_native_preparation(self) -> bool:
        return isinstance(self._authorization, NativeLocalBootstrapV3Authorization)

    def permits_registered_native_lease_recovery(self, source_id: str, source_digest: str) -> bool:
        return self.authorizes_native_preparation and self._registered_native_source == (source_id, source_digest)

    def require_retained_native_release(
        self, *, current: HostVerifiedBootstrapReleaseEvidence, retained: HostVerifiedBootstrapReleaseEvidence,
    ) -> None:
        """Accept the same native release witness already captured for this operation."""
        now = self._now()
        authorization = self._authorization
        if (
            not self.authorizes_native_preparation
            or not _is_live(authorization, now)
            or not _native_authority_current(authorization, self._native_authority_is_current)
            or current.trust_domain != "local_level2"
            or current.signed_release_digest != authorization.bootstrap_profile_verification_digest
            or not authorization.issued_at <= retained.verified_at <= now
            or retained.model_dump(exclude={"verified_at", "evidence_digest"})
            != current.model_dump(exclude={"verified_at", "evidence_digest"})
        ):
            raise CurrentBootstrapV3AuthorityError("retained native preparation names another live release")

    @property
    def has_detected_release_authority(self) -> bool:
        return self._source_literal_lanes is not None and self._source_selection_is_current is not None

    def require_retained_detected_release(
        self, *, current: HostVerifiedBootstrapReleaseEvidence, retained: HostVerifiedBootstrapReleaseEvidence,
    ) -> None:
        """Reuse the source-pinned witness only for the same live detected release."""
        now = self._now()
        authorization = self._authorization
        if (
            not self.has_detected_release_authority
            or not _is_live(authorization, now)
            or not _native_authority_current(authorization, self._native_authority_is_current)
            or self._source_selection_is_current is None or not self._source_selection_is_current()
            or current.trust_domain != "local_level2"
            or current.signed_release_digest != authorization.bootstrap_profile_verification_digest
            or not authorization.issued_at <= retained.verified_at <= now
            or retained.model_dump(exclude={"verified_at", "evidence_digest"})
            != current.model_dump(exclude={"verified_at", "evidence_digest"})
        ):
            raise CurrentBootstrapV3AuthorityError("retained detected preparation names another live release")

    def assert_current(self, *, authorization: object, release_evidence: object, assertion_phase: str) -> CurrentBootstrapReleaseAssertion:
        del authorization
        if assertion_phase not in {"prepared_publication", "pre_handoff_retry", "writer_handoff"}:
            raise CurrentBootstrapV3AuthorityError("Bootstrap V3 release assertion phase is invalid")
        if (
            not isinstance(release_evidence, HostVerifiedBootstrapReleaseEvidence)
            or not _is_live(self._authorization, self._now())
            or not _native_authority_current(self._authorization, self._native_authority_is_current)
            or (self._source_literal_lanes is not None and (
                self._source_selection_is_current is None or not self._source_selection_is_current()
            ))
        ):
            raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 authorization is unavailable")
        body = {
            "coordinate": release_evidence.coordinate.model_dump(mode="python"),
            "signed_release_digest": release_evidence.signed_release_digest,
            "bootstrap_anchor_digest": release_evidence.bootstrap_anchor_digest,
            "active_lifecycle_snapshot_digest": release_evidence.active_lifecycle_snapshot_digest,
            "assertion_phase": assertion_phase,
            "assertion_nonce": contract_digest(
                b"memorii.semantic-ingestion.local-level2-bootstrap-v3-release-use.v1",
                {"authorization": self._authorization.authorization_digest, "phase": assertion_phase},
            ),
        }
        return CurrentBootstrapReleaseAssertion(
            **body,
            assertion_digest=contract_digest(b"memorii.semantic_ingestion.current_bootstrap_release_assertion.v1", body),
        )


@dataclass(frozen=True)
class BootstrapV3HostInputEnvelope:
    """Opaque current-release material supplied by a host composition root.

    Dynamic ingress, source-normalization, graph, writer, and read capability
    issuance remains outside this immutable installed-material boundary.
    """

    bootstrap_profile: VerifiedBootstrapProfile
    resource_policy: VerifiedBootstrapV3ResourcePolicy
    authorization_bytes: bytes
    deployment_authorization_verifier: LocalLevel2BootstrapV3DeploymentVerifier
    current_release_verifier: LocalLevel2CurrentBootstrapReleaseVerifier
    execution_class: Literal["local_level2"]
    envelope_digest: str


@dataclass(frozen=True)
class LocalLevel2BootstrapV3HostCapability:
    """The one installed host capability for a locally authorized Bootstrap V3 run.

    The capability owns no new profile selection.  It presents the already
    verified current Bootstrap release and delegates all store composition to
    the canonical Bootstrap runtime builder.
    """

    envelope: BootstrapV3HostInputEnvelope
    material: HostVerifiedBootstrapMaterial
    authentication_proof: bytes
    runtime_capability: BuiltInLocalHostSemanticIngestionCapability
    execution_class: Literal["local_level2"] = "local_level2"

    def load_bootstrap_material_presentation(self) -> HostBootstrapMaterialPresentation:
        return HostBootstrapMaterialPresentation(
            material=self.material, authentication_proof=self.authentication_proof
        )

    def build_semantic_ingestion_runtime(
        self, *, memory_plane: object, now_provider: Callable[[], datetime],
        bootstrap_profile: VerifiedBootstrapProfile,
    ) -> AuthorizedSemanticIngestionRuntime | None:
        return self.runtime_capability.build_semantic_ingestion_runtime(
            memory_plane=memory_plane,
            now_provider=now_provider,
            bootstrap_profile=bootstrap_profile,
            verified_material=self.material,
        )


class LocalLevel2BootstrapV3MaterialVerifier:
    """Accept only the exact material presentation minted with one sidecar."""

    def __init__(self, *, capability: LocalLevel2BootstrapV3HostCapability) -> None:
        self._capability = capability

    def verify(
        self, *, presentation: HostBootstrapMaterialPresentation,
        required_trust_domain: Literal["production", "local_level2", "scenario_test"],
        server_time: datetime,
    ) -> HostVerifiedBootstrapMaterial | None:
        envelope = self._capability.envelope
        if (
            required_trust_domain != "local_level2"
            or presentation.material != self._capability.material
            or presentation.authentication_proof != self._capability.authentication_proof
            or not _is_live_authorization_bytes(envelope.authorization_bytes, server_time)
        ):
            return None
        return self._capability.material


def _local_level2_observation_activation_configuration(
    *, authorization: _LocalBootstrapAuthorization,
    resource_policy: VerifiedBootstrapV3ResourcePolicy,
) -> tuple[ProtectedTypedValueRegistryConfiguration, LocalLevel2ObservationActivationTargetConfiguration]:
    """Bind the installed registry publication to the exact local Bootstrap release.

    The signed-wheel target remains the production arm.  This local arm uses
    the installation sidecar and package bytes that the Level 2 operator has
    already authorized, then rechecks both on every writer admission.
    """
    import memorii

    # ``memorii.__file__`` names the installed package itself.  The previous
    # parent directory is the editable-project root during development and can
    # contain a virtual environment, test artifacts, and unrelated files.  It
    # is not the installed package whose bytes this local authority binds.
    package_root = Path(memorii.__file__).resolve().parent
    # Decoder manifests are rooted at the import root and retain paths such as
    # ``memorii/core/...``.  Keep that verification root separate from the
    # package-byte root bound by local activation.
    import_root = package_root.parent
    source_root = package_root / "core" / "memory_evolution" / "observation_registry_sources"
    try:
        role_sources = tuple(
            path.read_bytes()
            for path in sorted(
                (
                    path for path in source_root.rglob("*.json")
                    if path.name not in {"decoder-source-manifest.json", "publication-manifest.json"}
                ),
                key=lambda path: path.relative_to(source_root).as_posix().encode("utf-8"),
            )
        )
        decoder_manifest = (source_root / "decoder-source-manifest.json").read_bytes()
        publication_manifest = (source_root / "publication-manifest.json").read_bytes()
    except OSError as exc:
        raise CurrentBootstrapV3AuthorityError("installed observation registry is unavailable") from exc
    limits = ProtectedTypedValuePublicationLimits(
        ProtectedDeclarationParseLimits(2_000_000, 300_000, 64),
        ProtectedDecoderSourceManifestLimits(8_000_000, 300_000, 64, 10_000, 2_000_000),
        2_000_000,
    )
    try:
        manifest = parse_typed_value_publication_manifest(
            publication_manifest, maximum_bytes=limits.maximum_publication_manifest_bytes
        )
    except ValueError as exc:
        raise CurrentBootstrapV3AuthorityError("installed observation registry manifest is invalid") from exc
    # The generated publication is the immutable local verification vector.
    # It is a package resource, so this runtime has no dependency on work-plan
    # evidence or test fixtures.
    pins = ProtectedTypedValuePublicationPins(
        publication_digest=manifest.publication_digest,
        registry_digest=manifest.registry_digest,
        decoder_source_snapshots=tuple(
            DecoderSourceSnapshotPin(row.decoder_id, row.source_snapshot_digest)
            for row in manifest.decoder_source_snapshots
        ),
        independent_vector_manifest_digest=sha256(publication_manifest).hexdigest(),
    )
    registry_configuration = ProtectedTypedValueRegistryConfiguration((
        ProtectedTypedValueRegistryPublicationConfiguration(
            raw_role_sources=role_sources,
            raw_decoder_source_manifest=decoder_manifest,
            raw_publication_manifest=publication_manifest,
            raw_independent_vector_manifest=publication_manifest,
            source_package_root=import_root,
            limits=limits,
            pins=pins,
        ),
    ))
    package_digest = local_level2_package_root_digest(package_root)
    if isinstance(authorization, NativeLocalBootstrapV3Authorization) and package_digest != authorization.package_digest:
        raise CurrentBootstrapV3AuthorityError("native Bootstrap V3 package changed before activation")
    target_configuration = LocalLevel2ObservationActivationTargetConfiguration(
        sidecar_authorization_digest=authorization.authorization_digest,
        bootstrap_profile_verification_digest=authorization.bootstrap_profile_verification_digest,
        component_root_digest=authorization.component_root_digest,
        resource_policy_digest=resource_policy.policy_digest,
        package_root=package_root,
        package_root_digest=package_digest,
        typed_value_publication_digest=manifest.publication_digest,
        typed_value_registry_digest=manifest.registry_digest,
        decoder_source_manifest_digest=manifest.decoder_source_manifest_digest,
        expires_at=authorization.expires_at,
        now_provider=lambda: datetime.now(UTC),
    )
    return registry_configuration, target_configuration


def _verified_local_level2_registry_history(
    *,
    registry_configuration: ProtectedTypedValueRegistryConfiguration,
    target_configuration: LocalLevel2ObservationActivationTargetConfiguration,
) -> ProtectedTypedValueRegistryHistory:
    """Reuse one fully verified immutable local registry generation per process."""
    key = (
        target_configuration.package_root_digest,
        target_configuration.typed_value_publication_digest,
        target_configuration.typed_value_registry_digest,
        target_configuration.decoder_source_manifest_digest,
    )
    history = _LOCAL_LEVEL2_REGISTRY_HISTORY_CACHE.get(key)
    if history is not None:
        return history
    history = verify_configured_typed_value_registry_history(registry_configuration)
    target = resolve_verified_observation_activation_target(target_configuration, history)
    if target.publication.publication_manifest.publication_digest != key[1]:
        raise CurrentBootstrapV3AuthorityError("local observation registry cache is substituted")
    _LOCAL_LEVEL2_REGISTRY_HISTORY_CACHE[key] = history
    return history


class _LocalLevel2ConflictAuthorityResolver:
    """Install the local resolver's first authority before ledger activation.

    The local host has no automatic conflict decision path.  Its resolver
    therefore retains the verified authority needed for ordinary uncontested
    commits and fails closed if a contested projection requires a decision.
    """

    def __init__(self, *, authorization: _LocalBootstrapAuthorization) -> None:
        self._authorization = authorization
        native = isinstance(authorization, NativeLocalBootstrapV3Authorization)
        authority_id = "local-level2-" + sha256(
            ("memorii.local-level2.conflict-authority.v1:\0" + authorization.authorization_digest).encode()
        ).hexdigest()
        policy_fingerprint = sha256(
            ("memorii.local-level2.conflict-renderer.v1:\0" + authorization.authorization_digest).encode()
        ).hexdigest()
        owner_digest = sha256(
            ("memorii.local-level2.conflict-owner.v1:\0" + authorization.authorization_digest).encode()
        ).hexdigest()
        authority_body = {
            "authority_record_id": authority_id,
            "tenant_partition_id": authorization.installation_id if native else f"local:{authorization.installation_id}",
            "renderer_schema": "memorii-native-local-v1" if native else "memorii-hermes-local-level2-v1",
            "renderer_policy_fingerprint": policy_fingerprint,
            "owner_capability_digest": owner_digest,
            "status": "active",
            "authority_revision": 1,
            "valid_from": authorization.issued_at,
            "valid_until": authorization.expires_at,
            "predecessor_authority_record_digest": None,
        }
        self.authority = SemanticConflictResolverAuthority(
            **authority_body,
            authority_record_digest=sha256(
                b"memorii.semantic-conflict-resolver-authority.v1\0"
                + encode_typed_value(authority_body)
            ).hexdigest(),
        )
        pointer_body = {
            "tenant_partition_id": self.authority.tenant_partition_id,
            "renderer_schema": self.authority.renderer_schema,
            "authority_record_id": self.authority.authority_record_id,
            "authority_record_digest": self.authority.authority_record_digest,
            "pointer_revision": 1,
            "predecessor_pointer_digest": None,
        }
        self.pointer = ActiveSemanticConflictResolverAuthority(
            **pointer_body,
            pointer_digest=sha256(
                b"memorii.semantic-conflict-resolver-pointer.v1\0"
                + encode_typed_value(pointer_body)
            ).hexdigest(),
        )

    def install(
        self, memory_plane: object, admissions: SemanticWriterAdmissionStore,
        grant: SemanticConflictAuthorityAdministrationGrant,
    ) -> None:
        if not isinstance(memory_plane, MemoryPlaneService):
            raise CurrentBootstrapV3AuthorityError("local semantic conflict memory plane is unavailable")
        SemanticConflictResolverAuthorityRepository(
            memory_plane,
            admissions,
            administration_capability=grant,
            now_provider=lambda: self._authorization.issued_at,
        ).install(authority=self.authority, pointer=self.pointer, capability=grant)

    def resolve_semantic_conflicts(
        self, requests: tuple[SemanticConflictAuthorityResolutionRequest, ...]
    ) -> tuple[SemanticConflictAuthorityResolution, ...]:
        if requests:
            raise ValueError("local Level 2 conflict resolution is unavailable")
        return ()


class CurrentReleaseBootstrapV3HostMaterialBuilder:
    """Verify installed current-release bytes and build the complete static host material."""

    @classmethod
    def build(
        cls, *, authorization: _LocalBootstrapAuthorization, now: datetime,
        native_authority_is_current: Callable[[], bool] | None = None,
        _registered_native_source: tuple[str, str] | None = None,
    ) -> BootstrapV3HostInputEnvelope:
        if not _is_live(authorization, now) or not _native_authority_current(authorization, native_authority_is_current):
            raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 authorization is unavailable")
        release = BootstrapProfileReleaseBuilder.build(enabled=True)
        verified_release = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
        evidence = _release_evidence(profile=verified_release)
        material = HostVerifiedBootstrapMaterial(
            artifact_payloads=release.payloads, release_evidence=evidence,
            authenticated_ingress_resolver=object(), profile_enabled=True, trust_domain="local_level2",
        )
        profile = verify_bootstrap_profile(material)
        policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
        _verify_authorization(authorization=authorization, profile=profile, policy=policy)
        authorization_bytes = _authorization_bytes(authorization)
        body = {
            "bootstrap_profile_verification_digest": profile.verification_digest,
            "resource_policy_digest": policy.policy_digest,
            "authorization_digest": authorization.authorization_digest,
            "execution_class": "local_level2",
        }
        return BootstrapV3HostInputEnvelope(
            bootstrap_profile=profile,
            resource_policy=policy,
            authorization_bytes=authorization_bytes,
            deployment_authorization_verifier=LocalLevel2BootstrapV3DeploymentVerifier(
                authorization=authorization, profile=profile, native_authority_is_current=native_authority_is_current,
            ),
            current_release_verifier=LocalLevel2CurrentBootstrapReleaseVerifier(
                authorization=authorization, native_authority_is_current=native_authority_is_current,
                registered_native_source=_registered_native_source,
            ),
            execution_class="local_level2",
            envelope_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-v3-host-input-envelope.v1", body),
        )

    @classmethod
    def build_capability(
        cls,
        *,
        authorization: _LocalBootstrapAuthorization,
        now: datetime,
        authenticated_ingress_resolver: object,
        structured_submission_authority_resolver: object | None = None,
        authorization_is_current: Callable[[], bool] | None = None,
        normalization_authorization_is_current: Callable[[], bool] | None = None,
        paired_evaluation: tuple[PairedEvaluationAuthority, PairedEvaluationCatalogBundle] | None = None,
        native_writer_custody: LiveRecoveryAuthority | None = None,
        luna_stanza_profile: VerifiedLunaStanzaProfile | None = None,
        source_literal_lanes: SourceLiteralV3LaneSet | None = None,
        source_selection_is_current: Callable[[], bool] | None = None,
        detected_preparation_factory: Callable[[VerifiedBootstrapProfile], object] | None = None,
        model_policy_is_current: Callable[[SentenceSegmentationPolicy], bool] | None = None,
        partial_source_is_authorized: Callable[[ModelPartialPreparedSourceV4], bool] | None = None,
        nominal_capability: EnrolledNominalCapability | None = None,
        nominal_selection_is_current: Callable[[], bool] | None = None,
        event_state_capability: EnrolledSourceEventCapability | None = None,
        event_state_selection_is_current: Callable[[], bool] | None = None,
        enable_experimental_event_facts: bool = False,
        experimental_mention_capability: EnrolledSourceMentionCapability | None = None,
        experimental_syntax_capability: EnrolledSourceSyntaxCapability | None = None,
        literal_date_selection: SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2 | None = None,
        literal_date_selection_is_current: Callable[[], bool] | None = None,
        source_clause_selection: SourceClauseSelectionV1 | None = None,
        source_clause_selection_is_current: Callable[[], bool] | None = None,
        nominal_date_selection: SourceNominalDateSelectionV1 | None = None,
        nominal_date_selection_is_current: Callable[[], bool] | None = None,
    ) -> tuple[LocalLevel2BootstrapV3HostCapability, LocalLevel2BootstrapV3MaterialVerifier]:
        """Build the sole local host presentation after sidecar verification.

        The resolver is supplied by the Hermes factory, where authenticated
        callback evidence is available.  It is retained verbatim in the host
        material and is never rebuilt from a public provider event.
        Bootstrap checks run under storage locks. A separate normalization
        check can consult delegation state before remote proposal work.
        """
        if (literal_date_selection is None) != (literal_date_selection_is_current is None):
            raise CurrentBootstrapV3AuthorityError("date capability requires its selected current-check")
        if literal_date_selection is not None:
            from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
            from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2

            if (not isinstance(literal_date_selection, SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2) or source_literal_lanes is None
                    or literal_date_selection_is_current is None or not literal_date_selection_is_current()):
                raise CurrentBootstrapV3AuthorityError("date capability is not bound to selected source analyzers")
            literal_date_selection.verify_base(source_literal_lanes.selection.selection_digest)
        if (source_clause_selection is None) != (source_clause_selection_is_current is None):
            raise CurrentBootstrapV3AuthorityError("source clause capability requires its selected current-check")
        if source_clause_selection is not None:
            from memorii.core.semantic_ingestion.source_clause_capability import SourceClauseSelectionV1

            if (not isinstance(source_clause_selection, SourceClauseSelectionV1) or source_literal_lanes is None
                    or source_clause_selection_is_current is None or not source_clause_selection_is_current()):
                raise CurrentBootstrapV3AuthorityError("source clause capability is not bound to selected analyzers")
            source_clause_selection.verify_base(source_literal_lanes.selection.selection_digest)
        if (nominal_date_selection is None) != (nominal_date_selection_is_current is None):
            raise CurrentBootstrapV3AuthorityError("nominal date capability requires its selected current-check")
        if nominal_date_selection is not None:
            from memorii.core.semantic_ingestion.source_nominal_date_capability import SourceNominalDateSelectionV1

            if (not isinstance(nominal_date_selection, SourceNominalDateSelectionV1) or source_literal_lanes is None
                    or literal_date_selection is None or nominal_date_selection_is_current is None
                    or not nominal_date_selection_is_current()):
                raise CurrentBootstrapV3AuthorityError("nominal date requires selected analyzers and ISO date capability")
            nominal_date_selection.verify_base(source_literal_lanes.selection.selection_digest)
        if (nominal_capability is None) != (nominal_selection_is_current is None):
            raise CurrentBootstrapV3AuthorityError("nominal capability requires its selected current-check")
        if (event_state_capability is None) != (event_state_selection_is_current is None):
            raise CurrentBootstrapV3AuthorityError("event state capability requires its selected current-check")
        if enable_experimental_event_facts and event_state_capability is None:
            raise CurrentBootstrapV3AuthorityError("event facts require a selected event capability")
        if experimental_mention_capability is not None:
            from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability

            if (not isinstance(experimental_mention_capability, EnrolledSourceMentionCapability)
                    or source_literal_lanes is None or experimental_mention_capability.base_lanes is not source_literal_lanes
                    or not experimental_mention_capability.is_current()):
                raise CurrentBootstrapV3AuthorityError("mention capability is not bound to selected source analyzers")
        if experimental_syntax_capability is not None:
            from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability

            if (not isinstance(experimental_syntax_capability, EnrolledSourceSyntaxCapability)
                    or experimental_mention_capability is None
                    or experimental_syntax_capability.mentions is not experimental_mention_capability
                    or not experimental_syntax_capability.is_current()):
                raise CurrentBootstrapV3AuthorityError("syntax capability is not bound to selected source analyzers")
        if event_state_capability is not None:
            from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability

            if (not isinstance(event_state_capability, EnrolledSourceEventCapability)
                    or source_literal_lanes is None or event_state_capability.base_lanes is not source_literal_lanes
                    or event_state_selection_is_current is None or not event_state_selection_is_current()):
                raise CurrentBootstrapV3AuthorityError("event state capability is not bound to selected source analyzers")
        if nominal_capability is not None:
            from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability

            if not isinstance(nominal_capability, EnrolledNominalCapability):
                raise CurrentBootstrapV3AuthorityError("nominal capability requires verified host enrollment")
        if nominal_capability is not None and (
            source_literal_lanes is None or nominal_capability.base_lanes is not source_literal_lanes
            or nominal_selection_is_current is None or not nominal_selection_is_current()
        ):
            raise CurrentBootstrapV3AuthorityError("nominal capability is not bound to selected source analyzers")
        if luna_stanza_profile is not None and (
            type(luna_stanza_profile) is not VerifiedLunaStanzaProfile
            or type(authorization) is not LocalLevel2BootstrapV3Authorization
            or authorization.installation_id != luna_stanza_profile.installation_id
            or authorization_is_current is None
            or paired_evaluation is not None
            or native_writer_custody is not None
        ):
            raise CurrentBootstrapV3AuthorityError("Luna/Stanza requires a current ordinary local owner profile")
        if native_writer_custody is not None:
            from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority

            if (
                type(native_writer_custody) is not LiveRecoveryAuthority
                or type(authorization) is not NativeLocalBootstrapV3Authorization
                or not native_writer_custody.has_native_processing_writer
                or (not native_writer_custody.has_recovered_semantics and native_writer_custody._primary_native_source.get() is None)
                or native_writer_custody._proof.control.mode != "active"
                or not native_writer_custody._holds_current_lease()
                or authorization.installation_id != native_writer_custody._proof.publication.installation_id
                or authorization_is_current is None or structured_submission_authority_resolver is None
                or paired_evaluation is not None
            ):
                raise CurrentBootstrapV3AuthorityError("native writer requires the sealed local submission lane")
        envelope = cls.build(
            authorization=authorization, now=now, native_authority_is_current=authorization_is_current,
            _registered_native_source=(
                native_writer_custody._primary_native_source.get() if native_writer_custody is not None else None
            ),
        )
        if any(value is not None for value in (source_literal_lanes, source_selection_is_current, detected_preparation_factory,
                                               model_policy_is_current, partial_source_is_authorized)):
            if (
                source_literal_lanes is None or source_selection_is_current is None or detected_preparation_factory is None
                or source_literal_lanes.resource_policy_digest != envelope.resource_policy.policy_digest
                or not source_selection_is_current() or luna_stanza_profile is not None
                or native_writer_custody is not None or paired_evaluation is not None
                or not isinstance(authorization, LocalLevel2BootstrapV3Authorization)
            ):
                raise CurrentBootstrapV3AuthorityError("detected source capability is not fully enrolled")
            release_verifier = LocalLevel2CurrentBootstrapReleaseVerifier(
                authorization=authorization, native_authority_is_current=authorization_is_current,
                source_literal_lanes=source_literal_lanes, source_selection_is_current=source_selection_is_current,
                model_policy_is_current=model_policy_is_current,
                partial_source_is_authorized=partial_source_is_authorized,
            )
        else:
            release_verifier = envelope.current_release_verifier
        release = BootstrapProfileReleaseBuilder.build(enabled=True)
        profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
        material = HostVerifiedBootstrapMaterial(
            artifact_payloads=release.payloads,
            release_evidence=_release_evidence(profile=profile),
            authenticated_ingress_resolver=authenticated_ingress_resolver,
            profile_enabled=True,
            trust_domain="local_level2",
            structured_submission_authority_resolver=structured_submission_authority_resolver,
            structured_submission_authority_resolver_binding_digest=(
                getattr(structured_submission_authority_resolver, "resolver_binding_digest", None)
                if structured_submission_authority_resolver is not None
                else None
            ),
        )
        presentation = HostBootstrapMaterialPresentation(
            material=material,
            authentication_proof=envelope.authorization_bytes,
        )
        active_resource_policy = (
            envelope.resource_policy.for_luna_stanza_recovery(luna_stanza_profile)
            if luna_stanza_profile is not None else envelope.resource_policy
        )
        normalization_builder = _normalization_builder(
            authorization=authorization,
            resource_policy=active_resource_policy,
            authorization_is_current=normalization_authorization_is_current or authorization_is_current,
            paired_evaluation=paired_evaluation,
            luna_stanza_profile=luna_stanza_profile,
            source_literal_lanes=source_literal_lanes,
            model_policy_is_current=model_policy_is_current,
            nominal_capability=nominal_capability,
            nominal_selection_is_current=nominal_selection_is_current,
            event_state_capability=event_state_capability,
            event_state_selection_is_current=event_state_selection_is_current,
            enable_experimental_event_facts=enable_experimental_event_facts,
            experimental_mention_capability=experimental_mention_capability,
            experimental_syntax_capability=experimental_syntax_capability,
            literal_date_selection=literal_date_selection,
            literal_date_selection_is_current=literal_date_selection_is_current,
            source_clause_selection=source_clause_selection,
            source_clause_selection_is_current=source_clause_selection_is_current,
            nominal_date_selection=nominal_date_selection,
            nominal_date_selection_is_current=nominal_date_selection_is_current,
        )
        registry_configuration, observation_activation_target_configuration = (
            _local_level2_observation_activation_configuration(
                authorization=authorization, resource_policy=envelope.resource_policy
            )
        )
        verified_registry_history = _verified_local_level2_registry_history(
            registry_configuration=registry_configuration,
            target_configuration=observation_activation_target_configuration,
        )
        conflict_resolver = _LocalLevel2ConflictAuthorityResolver(
            authorization=authorization
        )
        runtime = BuiltInLocalHostSemanticIngestionCapability(
            bootstrap_material_presentation=presentation,
            authorization_bytes=envelope.authorization_bytes,
            authorization_verifier=envelope.deployment_authorization_verifier,
            policy_provider=_FixedBootstrapV3PolicyProvider(at=now),
            current_bootstrap_release_verifier=release_verifier,
            detected_preparation_factory=detected_preparation_factory,
            source_normalization_host_bundle_builder=normalization_builder,
            typed_value_registry_configuration=registry_configuration,
            verified_typed_value_registry_history=verified_registry_history,
            observation_activation_target_configuration=observation_activation_target_configuration,
            bootstrap_recovery_operation_lease_duration=timedelta(minutes=30),
            # A recovered native producer submits deterministic typed claims.
            # Its live custody already selects the successor and retained
            # authority. It must not initialize model monitoring or install a
            # new conflict issuer on that activated image.
            capability_status_activation=(
                LocalLevel2MonitoredCapabilityActivation(
                    authorization=authorization, resource_policy=active_resource_policy,
                    source_literal_lanes=source_literal_lanes, selection_is_current=source_selection_is_current,
                )
                if native_writer_custody is None else None
            ),
            semantic_conflict_authority_resolver=conflict_resolver,
            conflict_authority_bootstrap_factory=(
                (lambda memory_plane, admissions: lambda grant: conflict_resolver.install(
                    memory_plane, admissions, grant
                )) if native_writer_custody is None else None
            ),
        )
        capability = LocalLevel2BootstrapV3HostCapability(
            envelope=envelope,
            material=material,
            authentication_proof=envelope.authorization_bytes,
            runtime_capability=runtime,
        )
        return capability, LocalLevel2BootstrapV3MaterialVerifier(capability=capability)


def _configured_project_assertions_api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY")


def local_ordinary_extraction_is_configured() -> bool:
    """Report the availability of this installation's ordinary proposal transport."""
    return bool(_configured_project_assertions_api_key())


def _open_graph_proposer_matches_selection(request, selection, literal_date_selection) -> bool:
    fingerprint = (selection.component_fingerprint if literal_date_selection is None
                   else literal_date_selection.component_fingerprint)
    return (request.proposer_manifest.runtime_fingerprint == fingerprint
            and request.proposer_manifest.model_artifact_fingerprint == selection.model_release_sha256)


def _selected_authority_is_current(
    *, base_current: Callable[[], bool], checks: tuple[Callable[[], bool], ...],
) -> bool:
    with current_authority_evaluation() as evaluation:
        if not base_current() or any(not check() for check in checks):
            return False
        # Each selected authority may have its own revocation source. Recheck it
        # before the final, fresh host and delegated-authority checks.
        return (all(check() for check in checks)
                and evaluation.recheck() and base_current())


def _normalization_builder(
    *, authorization: _LocalBootstrapAuthorization,
    resource_policy: VerifiedBootstrapV3ResourcePolicy,
    authorization_is_current: Callable[[], bool] | None = None,
    paired_evaluation: tuple[PairedEvaluationAuthority, PairedEvaluationCatalogBundle] | None = None,
    luna_stanza_profile: VerifiedLunaStanzaProfile | None = None,
    source_literal_lanes: SourceLiteralV3Lanes | SourceLiteralV3LaneSet | None = None,
    model_policy_is_current: Callable[[SentenceSegmentationPolicy], bool] | None = None,
    nominal_capability: EnrolledNominalCapability | None = None,
    nominal_selection_is_current: Callable[[], bool] | None = None,
    event_state_capability: EnrolledSourceEventCapability | None = None,
    event_state_selection_is_current: Callable[[], bool] | None = None,
    enable_experimental_event_facts: bool = False,
    experimental_mention_capability: EnrolledSourceMentionCapability | None = None,
    experimental_syntax_capability: EnrolledSourceSyntaxCapability | None = None,
    literal_date_selection: SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2 | None = None,
    literal_date_selection_is_current: Callable[[], bool] | None = None,
    source_clause_selection: SourceClauseSelectionV1 | None = None,
    source_clause_selection_is_current: Callable[[], bool] | None = None,
    nominal_date_selection: SourceNominalDateSelectionV1 | None = None,
    nominal_date_selection_is_current: Callable[[], bool] | None = None,
) -> SourceNormalizationHostBundleBuilder:
    """Compose current installed lanes and the only remote proposal boundary."""
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
        CurrentBootstrapV3DynamicAuthorityProvider,
    )

    base_current = authorization_is_current or (
        lambda: _is_live(authorization, datetime.now(UTC))
    )
    def is_current() -> bool:
        checks = tuple(check for check in (
            nominal_selection_is_current, event_state_selection_is_current,
            experimental_mention_capability.is_current if experimental_mention_capability is not None else None,
            experimental_syntax_capability.is_current if experimental_syntax_capability is not None else None,
            literal_date_selection_is_current, source_clause_selection_is_current,
            nominal_date_selection_is_current,
        ) if check is not None)
        return _selected_authority_is_current(base_current=base_current, checks=checks)
    dynamic = CurrentBootstrapV3DynamicAuthorityProvider(
        resource_policy=resource_policy,
        authorization_is_current=is_current,
        now=lambda: datetime.now(UTC),
        paired_evaluation=paired_evaluation,
        source_literal_lanes=source_literal_lanes,
        model_policy_is_current=model_policy_is_current,
        literal_date_selection=literal_date_selection,
    )
    lanes = source_literal_lanes or CurrentBootstrapV3InstalledLanes(resource_policy=resource_policy)
    recovery_producer = None
    nominal_context_provider = None
    nominal_rederiver = None
    event_state_context_provider = None
    event_state_rederiver = None
    event_state_rederiver_v2 = None
    mention_rederiver = None
    mention_material_provider = None
    syntax_rederiver = None
    literal_date_rederiver = None
    literal_date_v1_selection = None
    date_role_capability = None
    date_role_rederiver = None
    date_role_context_provider = None
    clause_capability = None
    clause_rederiver = None
    clause_context_provider = None
    event_fact_rederiver = None
    event_fact_context_provider = None
    nominal_date_capability = None
    nominal_date_rederiver = None
    nominal_date_context_provider = None
    open_recovery_profile_digest = None
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

    open_lanes = source_literal_lanes if isinstance(source_literal_lanes, SourceLiteralV3LaneSet) else None
    if experimental_mention_capability is not None and (
            open_lanes is None or experimental_mention_capability.base_lanes is not open_lanes):
        raise CurrentBootstrapV3AuthorityError("mention capability requires its selected open-profile analyzers")
    if experimental_syntax_capability is not None and (
            experimental_mention_capability is None or experimental_syntax_capability.mentions is not experimental_mention_capability):
        raise CurrentBootstrapV3AuthorityError("syntax capability requires its selected mention capability")
    if open_lanes is not None:
        from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import detected_recovery_profile_digest

        selected_profile_digest = detected_recovery_profile_digest(
            base=open_lanes.selection.selection_digest,
            mention=experimental_mention_capability.selection.selection_digest if experimental_mention_capability else None,
            nominal=nominal_capability.selection.selection_digest if nominal_capability else None,
            syntax=experimental_syntax_capability.selection.selection_digest if experimental_syntax_capability else None,
            literal_date=literal_date_selection.selection_digest if literal_date_selection else None,
            source_clause=source_clause_selection.selection_digest if source_clause_selection else None,
            event_fact=event_state_capability.selection.selection_digest if enable_experimental_event_facts and event_state_capability else None,
            nominal_date=nominal_date_selection.selection_digest if nominal_date_selection else None,
        )
        if isinstance(authorization, NativeLocalBootstrapV3Authorization) or luna_stanza_profile is not None:
            raise CurrentBootstrapV3AuthorityError("open graph requires its own ordinary local selection")
        from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import (
            DetectedLunaStanzaRecovery,
            classify_open_luna_dispatch,
        )
        from memorii.core.semantic_ingestion.detected_mention_qualification import (
            assess_primary_mentions,
            attach_stanza_mentions,
            select_stanza_mentions,
        )
        from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
        from memorii.core.semantic_ingestion.detected_stanza_qualification import (
            DetectedQualificationResult,
            assess_detected_stanza_candidates,
            qualify_detected_stanza_candidates,
        )
        from memorii.core.semantic_ingestion.detected_syntax_qualification import (
            assess_primary_syntax,
            select_stanza_syntax,
        )
        from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable
        from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
            LunaOpenGraphTransport,
            owned_segment_text,
        )
        from memorii.core.semantic_ingestion.open_graph_proposals import OpenGraphProposalAdapter
        from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2
        from memorii.core.semantic_ingestion.source_literal_date_role_capability import (
            EnrolledSourceLiteralDateRoleCapability,
        )
        from memorii.core.semantic_ingestion.source_selected_capture import capture_selected_source
        from memorii.core.semantic_ingestion.stanza_source_proposals import (
            StanzaSourcePack,
            StanzaSourceProposalExtractor,
            StanzaSourceRecovery,
            UnverifiedStanzaSourceProposal,
        )

        selection = open_lanes.selection
        if source_clause_selection is not None:
            from memorii.core.semantic_ingestion.source_clause_capability import EnrolledSourceClauseCapability

            clause_capability = EnrolledSourceClauseCapability(lanes=open_lanes, selection=source_clause_selection,
                                                                is_current=is_current)
        if isinstance(literal_date_selection, SourceLiteralDateSelectionV2):
            date_role_capability = EnrolledSourceLiteralDateRoleCapability(
                lanes=open_lanes, selection=literal_date_selection, is_current=is_current)
        extractor = StanzaSourceProposalExtractor.from_packs({
            pair.language: StanzaSourcePack(manifest=pair.stanza.manifest(), asset_root=open_lanes.asset_root,
                                           structure_policy=pair.stanza_structure.policy())
            for pair in selection.language_pairs
        }, relational_noun_patterns=(nominal_capability.stanza_candidate_patterns() if nominal_capability else None),
           nominal_candidate_providers=(nominal_capability.stanza_nominal_providers() if nominal_capability else None),
           allow_source_bound_iso_dates=literal_date_selection is not None,
           source_date_role_packs=({pack.language: pack for pack in literal_date_selection.language_packs}
                                   if isinstance(literal_date_selection, SourceLiteralDateSelectionV2) else None),
           source_clause_packs=({pack.language: pack for pack in source_clause_selection.language_packs}
                                if source_clause_selection is not None else None))

        def nominal_context_from_material(request, material):
            if nominal_capability is None:
                return None
            from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext

            route = request.segment.bootstrap_projection.bootstrap_route
            if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
                return None
            captured = nominal_capability.capture_pair(
                stanza_request=material.linguistic_request(request, "stanza"),
                spacy_request=material.linguistic_request(request, "spacy"),
            )
            if captured is None:
                return None
            _, _, bundle = captured
            return NominalQualificationContext(nominal_capability, bundle, route.selected_language,
                                               nominal_capability.label_language(route.selected_language))

        def selected_nominal_context(request: BootstrapSemanticProposalRequestV3):
            return nominal_context_from_material(request, dynamic.materialization_for(request))

        if nominal_capability is not None:
            from memorii.core.semantic_ingestion.contracts import PreparedSource
            from memorii.core.semantic_ingestion.model_prepared_source import (
                ModelPartialPreparedSourceV4,
                ModelPreparedSourceV3,
            )
            from memorii.core.semantic_ingestion.nominal_overlay_rederivation import InstalledNominalOverlayRederiver
            from memorii.core.semantic_ingestion.nominal_planning_authentication import (
                authenticate_nominal_planning_context,
            )

            def contexts_for_source(source):
                material = dynamic.rematerialize_retained_open_source(source)
                result = {}
                for proposal_request in material.runtime_authority.proposal_requests:
                    context = nominal_context_from_material(proposal_request, material)
                    if context is None or proposal_request.segment.segment_id in result:
                        raise ValueError("selected nominal source context is unavailable")
                    result[proposal_request.segment.segment_id] = context
                return result

            def authenticate_nominal(source, request, planning, retained_source):
                return authenticate_nominal_planning_context(
                    source=source, request=request, planning=planning, retained_source=retained_source,
                    base_selection=selection, resource_policy=resource_policy,
                )

            def rematerialize_nominal(source: object):
                if not isinstance(source, PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4):
                    raise ValueError("nominal source has an unsupported type")
                return dynamic.rematerialize_retained_open_source(source)

            nominal_context_provider = contexts_for_source
            nominal_rederiver = InstalledNominalOverlayRederiver(
                capability=nominal_capability, authenticate=authenticate_nominal,
                materialize=rematerialize_nominal, is_current=is_current,
            )
        if event_state_capability is not None:
            from memorii.core.semantic_ingestion.source_event_state_authentication import (
                authenticate_event_state_source,
            )
            from memorii.core.semantic_ingestion.source_event_state_rederivation import InstalledEventStateRederiver

            def event_contexts_for_source(source):
                material = dynamic.rematerialize_retained_open_source(source)
                result = []
                for proposal_request in material.runtime_authority.proposal_requests:
                    candidate = event_state_capability.propose(request=proposal_request, material=material)
                    if candidate is not None and candidate.candidate.observation.state is not None:
                        result.append(candidate)
                return tuple(result)

            def authenticate_event(source, request, retained_source):
                return authenticate_event_state_source(source=source, request=request, retained_source=retained_source,
                                                       base_selection=selection)

            event_state_context_provider = event_contexts_for_source
            event_state_rederiver = InstalledEventStateRederiver(
                capability=event_state_capability, authenticate=authenticate_event,
                materialize=dynamic.rematerialize_retained_open_source, is_current=is_current,
            )
            if experimental_mention_capability is not None:
                from memorii.core.semantic_ingestion.source_event_state_rederivation_v2 import (
                    InstalledEventStateRederiverV2,
                )

                event_state_rederiver_v2 = InstalledEventStateRederiverV2(
                    capability=event_state_capability, authenticate=authenticate_event,
                    materialize=dynamic.rematerialize_retained_open_source, is_current=is_current,
                    expected_profile_digest=selected_profile_digest,
                )
        if experimental_mention_capability is not None:
            from memorii.core.semantic_ingestion.source_event_state_authentication import (
                authenticate_event_state_source,
            )
            from memorii.core.semantic_ingestion.source_mention_rederivation import InstalledSourceMentionRederiver

            def authenticate_mention(source, request, retained_source):
                return authenticate_event_state_source(source=source, request=request, retained_source=retained_source,
                                                       base_selection=selection)

            mention_material_provider = dynamic.rematerialize_retained_open_source
            mention_rederiver = InstalledSourceMentionRederiver(capability=experimental_mention_capability,
                authenticate=authenticate_mention, materialize=mention_material_provider, is_current=is_current,
                expected_profile_digest=selected_profile_digest)
            if experimental_syntax_capability is not None:
                from memorii.core.semantic_ingestion.source_syntax_rederivation import InstalledSourceSyntaxRederiver

                syntax_rederiver = InstalledSourceSyntaxRederiver(capability=experimental_syntax_capability,
                    authenticate=authenticate_mention, materialize=mention_material_provider, is_current=is_current,
                expected_profile_digest=selected_profile_digest)
        if literal_date_selection is not None:
            from memorii.core.semantic_ingestion.nominal_planning_authentication import (
                authenticate_nominal_planning_context,
            )
            from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
            from memorii.core.semantic_ingestion.source_literal_date_rederivation import (
                InstalledSourceLiteralDateRederiver,
            )

            def authenticate_date(source, request, planning, retained_source):
                return authenticate_nominal_planning_context(
                    source=source, request=request, planning=planning, retained_source=retained_source,
                    base_selection=selection, resource_policy=resource_policy,
                )

            if isinstance(literal_date_selection, SourceLiteralDateSelectionV1):
                literal_date_v1_selection = literal_date_selection
                literal_date_rederiver = InstalledSourceLiteralDateRederiver(
                    lanes=open_lanes, selection=literal_date_selection, authenticate=authenticate_date,
                    materialize=dynamic.rematerialize_retained_open_source, is_current=is_current,
                )
            else:
                assert date_role_capability is not None
                from memorii.core.semantic_ingestion.source_literal_date_role_rederivation import (
                    InstalledSourceLiteralDateRoleRederiverV2,
                )

                date_role_rederiver = InstalledSourceLiteralDateRoleRederiverV2(
                    capability=date_role_capability, authenticate=authenticate_date,
                    materialize=dynamic.rematerialize_retained_open_source)

                def date_contexts_for_source(source):
                    material = dynamic.rematerialize_retained_open_source(source)
                    contexts = {}
                    for proposal_request in material.runtime_authority.proposal_requests:
                        context = date_role_capability.capture(request=proposal_request, material=material)
                        if context is not None:
                            contexts[proposal_request.segment.segment_id] = context
                    return contexts

                date_role_context_provider = date_contexts_for_source
        if clause_capability is not None:
            from memorii.core.semantic_ingestion.nominal_planning_authentication import (
                authenticate_nominal_planning_context,
            )
            from memorii.core.semantic_ingestion.source_clause_rederivation import InstalledSourceClauseRederiverV1

            def authenticate_clause(source, request, planning, retained_source):
                return authenticate_nominal_planning_context(source=source, request=request, planning=planning,
                    retained_source=retained_source, base_selection=selection, resource_policy=resource_policy)

            clause_rederiver = InstalledSourceClauseRederiverV1(capability=clause_capability,
                authenticate=authenticate_clause, materialize=dynamic.rematerialize_retained_open_source)

            def clause_contexts_for_source(source):
                material = dynamic.rematerialize_retained_open_source(source)
                contexts = {}
                for proposal_request in material.runtime_authority.proposal_requests:
                    context = clause_capability.capture(request=proposal_request, material=material)
                    if context is not None:
                        contexts[proposal_request.segment.segment_id] = context
                return contexts

            clause_context_provider = clause_contexts_for_source
        if enable_experimental_event_facts:
            from memorii.core.semantic_ingestion.nominal_planning_authentication import (
                authenticate_nominal_planning_context,
            )
            from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
            from memorii.core.semantic_ingestion.source_event_fact_rederivation import (
                InstalledSourceEventFactRederiverV1,
            )

            if event_state_capability is None or not event_state_capability.is_current():
                raise CurrentBootstrapV3AuthorityError("event facts require a current event capability")

            def event_fact_context_for_request(request, material):
                captured = event_state_capability.capture(request=request, material=material)
                if captured is None:
                    return None
                selected, bundle = captured
                return SourceEventFactContextV1(capability=event_state_capability, selection=selected, bundle=bundle)

            def event_fact_contexts_for_source(source):
                material = dynamic.rematerialize_retained_open_source(source)
                contexts = {}
                for proposal_request in material.runtime_authority.proposal_requests:
                    context = event_fact_context_for_request(proposal_request, material)
                    if context is not None:
                        contexts[proposal_request.segment.segment_id] = context
                return contexts

            def authenticate_event_fact(source, request, planning, retained_source):
                return authenticate_nominal_planning_context(source=source, request=request, planning=planning,
                    retained_source=retained_source, base_selection=selection, resource_policy=resource_policy)

            event_fact_context_provider = event_fact_contexts_for_source
            event_fact_rederiver = InstalledSourceEventFactRederiverV1(capability=event_state_capability,
                authenticate=authenticate_event_fact, materialize=dynamic.rematerialize_retained_open_source)
        if nominal_date_selection is not None:
            from memorii.core.semantic_ingestion.nominal_planning_authentication import (
                authenticate_nominal_planning_context,
            )
            from memorii.core.semantic_ingestion.source_nominal_date_capability import (
                EnrolledSourceNominalDateCapability,
            )
            from memorii.core.semantic_ingestion.source_nominal_date_rederivation import (
                InstalledSourceNominalDateRederiverV1,
            )

            if nominal_date_selection_is_current is None:
                raise CurrentBootstrapV3AuthorityError("nominal date selection is unavailable")
            nominal_date_capability = EnrolledSourceNominalDateCapability(lanes=open_lanes,
                selection=nominal_date_selection, is_current=nominal_date_selection_is_current)

            def nominal_date_contexts_for_source(source):
                material = dynamic.rematerialize_retained_open_source(source)
                contexts = {}
                for proposal_request in material.runtime_authority.proposal_requests:
                    context = nominal_date_capability.capture(request=proposal_request, material=material)
                    if context is not None:
                        contexts[proposal_request.segment.segment_id] = context
                return contexts

            def authenticate_nominal_date(source, request, planning, retained_source):
                return authenticate_nominal_planning_context(source=source, request=request, planning=planning,
                    retained_source=retained_source, base_selection=selection, resource_policy=resource_policy)

            nominal_date_context_provider = nominal_date_contexts_for_source
            nominal_date_rederiver = InstalledSourceNominalDateRederiverV1(capability=nominal_date_capability,
                authenticate=authenticate_nominal_date, materialize=dynamic.rematerialize_retained_open_source)
        adapter = OpenGraphProposalAdapter(
            resolve_quote=dynamic.quote_authority.resolve, projection_quote_verifier=dynamic.quote_authority,
            allow_source_bound_iso_dates=literal_date_selection is not None,
        )
        classification = "local_level2_open_graph:v2:" + selection.selection_digest

        def open_authorized(request: BootstrapSemanticProposalRequestV3) -> bool:
            try:
                open_lanes.for_route(request.segment.bootstrap_projection.bootstrap_route)
                dynamic.materialization_for(request)
            except ValueError:
                return False
            return (
                is_current() and luna_request_allows_egress(request)
                and request.segment.segment_governance.data_classification == classification
                and request.proposal_capability_fingerprint == open_lanes.proposal_capability_fingerprint
                and _open_graph_proposer_matches_selection(request, selection, literal_date_selection)
            )

        def dispatch_open(request: BootstrapSemanticProposalRequestV3, *, permit: Callable[[], bool]) -> ProjectAssertionDispatchResult:
            result = LunaOpenGraphTransport(
                adapter=adapter, egress_authorized=open_authorized,
                credential_resolver=_configured_project_assertions_api_key,
                model=selection.model, dispatches=ProjectAssertionDispatchRecorder(),
                literal_date_selection=literal_date_selection,
            ).dispatch_once(request, permit=permit)
            if result.outcome == "accepted" and result.proposal is not None:
                has_date_candidate = any(fact.object.kind == "literal" for fact in result.proposal.facts)
                route = request.segment.bootstrap_projection.bootstrap_route
                if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
                    return ProjectAssertionDispatchResult("denied", dispatched=True)
                try:
                    nominal_context = selected_nominal_context(request)
                    date_context = (date_role_capability.capture(request=request, material=dynamic.materialization_for(request))
                                    if date_role_capability is not None and has_date_candidate else None)
                    clause_context = (clause_capability.capture(request=request, material=dynamic.materialization_for(request))
                                      if clause_capability is not None and result.proposal.facts else None)
                    event_fact_context = (event_fact_context_for_request(request, dynamic.materialization_for(request))
                                          if enable_experimental_event_facts and result.proposal.facts else None)
                    nominal_date_context = (nominal_date_capability.capture(request=request, material=dynamic.materialization_for(request))
                                            if nominal_date_capability is not None and has_date_candidate else None)
                except (OSError, ValueError, LinguisticAdapterUnavailable):
                    return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                if (nominal_capability is not None and nominal_context is None
                        or date_role_capability is not None and has_date_candidate and date_context is None):
                    return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                mention_only = (experimental_mention_capability is not None and bool(result.proposal.mentions)
                    and not (result.proposal.facts or result.proposal.corrections or result.proposal.retractions
                             or result.proposal.action_states or result.proposal.identity_operations))
                assessment = (DetectedQualificationResult("rejected") if mention_only else
                    assess_detected_stanza_candidates(
                        request=request,
                        candidate=UnverifiedStanzaSourceProposal(
                            language=route.selected_language, source_text=owned_segment_text(request),
                            proposal=result.proposal, syntax=(), diagnostics=(),
                        ),
                        material=dynamic.materialization_for(request), lanes=open_lanes,
                        resolve_quote=dynamic.quote_authority.resolve, projection_quote_verifier=dynamic.quote_authority,
                        is_current=is_current, nominal_context=nominal_context,
                        allow_source_bound_iso_dates=literal_date_selection is not None,
                        date_role_context=date_context,
                        clause_context=clause_context,
                        event_fact_context=event_fact_context,
                        nominal_date_context=nominal_date_context,
                    ))
                if not open_authorized(request):
                    return ProjectAssertionDispatchResult("denied", dispatched=True)
                if assessment.status == "rejected" and experimental_mention_capability is not None:
                    try:
                        material = dynamic.materialization_for(request)
                        captured = capture_selected_source(request=request, material=material,
                            mentions=experimental_mention_capability, syntax=experimental_syntax_capability)
                        if captured is None:
                            return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                        mentions = assess_primary_mentions(request=request, material=material, candidate=result.proposal,
                            selection=captured.selection, bundle=captured.bundle, resolve_quote=dynamic.quote_authority.resolve,
                            projection_quote_verifier=dynamic.quote_authority)
                        syntax = None
                        if captured.syntax_pack is not None:
                            syntax = assess_primary_syntax(request=request, material=material, candidate=result.proposal,
                                selection=captured.selection, bundle=captured.bundle, pack=captured.syntax_pack,
                                resolve_quote=dynamic.quote_authority.resolve,
                                projection_quote_verifier=dynamic.quote_authority)
                    except (OSError, ValueError, LinguisticAdapterUnavailable):
                        logger.warning("selected_source_mention_qualification_unavailable", exc_info=True)
                        return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                    if not open_authorized(request):
                        return ProjectAssertionDispatchResult("denied", dispatched=True)
                    if mentions.status == "unavailable" or syntax is not None and syntax.status == "unavailable":
                        return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                    chosen = {item.local_id for outcome in (mentions, syntax) if outcome is not None
                              and outcome.proposal is not None for item in outcome.proposal.mentions}
                    if chosen:
                        from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal

                        selected_proposal = ProviderSemanticProposal(
                            mentions=tuple(item for item in result.proposal.mentions if item.local_id in chosen),
                            abstained=False)
                        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=selected_proposal,
                            response_bytes=result.response_bytes, rejected_members=result.rejected_members)
                return classify_open_luna_dispatch(result, qualification=assessment.status)
            return classify_open_luna_dispatch(result)

        def recover_open(request: BootstrapSemanticProposalRequestV3, manifest: str):
            def qualify(current, candidate):
                has_date_candidate = any(fact.object.kind == "literal" for fact in candidate.proposal.facts)
                try:
                    nominal_context = selected_nominal_context(current)
                    date_context = (date_role_capability.capture(request=current, material=dynamic.materialization_for(current))
                                    if date_role_capability is not None and has_date_candidate else None)
                    clause_context = (clause_capability.capture(request=current, material=dynamic.materialization_for(current))
                                      if clause_capability is not None and candidate.proposal.facts else None)
                    event_fact_context = (event_fact_context_for_request(current, dynamic.materialization_for(current))
                                          if enable_experimental_event_facts and candidate.proposal.facts else None)
                    nominal_date_context = (nominal_date_capability.capture(request=current, material=dynamic.materialization_for(current))
                                            if nominal_date_capability is not None and has_date_candidate else None)
                except (OSError, ValueError, LinguisticAdapterUnavailable):
                    return None
                if (nominal_capability is not None and nominal_context is None
                        or date_role_capability is not None and has_date_candidate and date_context is None):
                    return None
                return qualify_detected_stanza_candidates(
                    request=current, candidate=candidate, material=dynamic.materialization_for(current),
                    lanes=open_lanes, resolve_quote=dynamic.quote_authority.resolve,
                    projection_quote_verifier=dynamic.quote_authority, is_current=is_current,
                    nominal_context=nominal_context,
                    allow_source_bound_iso_dates=literal_date_selection is not None,
                    date_role_context=date_context,
                    clause_context=clause_context,
                    event_fact_context=event_fact_context,
                    nominal_date_context=nominal_date_context,
                )
            def refine(current, candidate):
                from memorii.core.semantic_ingestion.source_name_refinement import refine_source_names

                route = current.segment.bootstrap_projection.bootstrap_route
                if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
                    raise ValueError("source name refinement requires a detected route")
                pair = next((item for item in selection.language_pairs if item.language == route.selected_language), None)
                if pair is None:
                    raise ValueError("source name refinement has no selected language pack")
                if "ner" not in pair.stanza.processors or "ner" not in pair.spacy.processors:
                    return candidate
                context = selected_nominal_context(current)
                if context is None:
                    raise ValueError("selected nominal context is unavailable")
                return refine_source_names(request=current, candidate=candidate,
                    material=dynamic.materialization_for(current), context=context)
            def augment_event(current, candidate):
                from memorii.core.semantic_ingestion.source_event_proposals import augment_with_source_event_candidate

                assert event_state_capability is not None
                material = dynamic.materialization_for(current)
                selected = event_state_capability.propose(request=current, material=material)
                if selected is None:
                    return candidate
                return augment_with_source_event_candidate(request=current, source=material.source,
                                                           candidate=candidate, selected=selected)

            def augment_selected(current, candidate):
                from memorii.core.semantic_ingestion.source_nominal_date_observation import (
                    augment_with_source_nominal_dates,
                )

                if enable_experimental_event_facts:
                    candidate = augment_event(current, candidate)
                if nominal_date_capability is not None:
                    material = dynamic.materialization_for(current)
                    context = nominal_date_capability.capture(request=current, material=material)
                    if context is not None:
                        candidate = augment_with_source_nominal_dates(request=current, source=material.source,
                                                                      candidate=candidate, context=context)
                return candidate

            candidate = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest=manifest,
                qualify=qualify, refine_candidate=refine if nominal_capability is not None else None,
                augment_candidate=augment_selected if enable_experimental_event_facts or nominal_date_capability is not None else None).recover(request)
            if experimental_mention_capability is None:
                return candidate
            try:
                material = dynamic.materialization_for(request)
                captured = capture_selected_source(request=request, material=material,
                    mentions=experimental_mention_capability, syntax=experimental_syntax_capability)
                if captured is None:
                    return None
                mention_selection, bundle = captured.selection, captured.bundle
                from memorii.core.semantic_ingestion.source_mention_capability import SourceMentionCapabilitySelectionV2

                selected_types = experimental_mention_capability.selection
                additional = select_stanza_mentions(request=request, material=material, selection=mention_selection,
                    bundle=bundle, analyzer_manifest_digest=manifest,
                    type_selection=selected_types if isinstance(selected_types, SourceMentionCapabilitySelectionV2) else None)
                if candidate is None:
                    candidate = additional
                elif additional is not None:
                    candidate = attach_stanza_mentions(request=request, material=material, candidate=candidate,
                        additional=additional, resolve_quote=dynamic.quote_authority.resolve,
                        projection_quote_verifier=dynamic.quote_authority)
                if captured.syntax_pack is not None:
                    extra_syntax = select_stanza_syntax(request=request, material=material, selection=captured.selection,
                        bundle=captured.bundle, pack=captured.syntax_pack, analyzer_manifest_digest=manifest)
                    if candidate is None:
                        candidate = extra_syntax
                    elif extra_syntax is not None:
                        candidate = attach_stanza_mentions(request=request, material=material, candidate=candidate,
                            additional=extra_syntax, resolve_quote=dynamic.quote_authority.resolve,
                            projection_quote_verifier=dynamic.quote_authority)
                return candidate
            except (OSError, ValueError, LinguisticAdapterUnavailable):
                logger.warning("selected_source_mention_recovery_unavailable", exc_info=True)
                return None

        transport = _no_ordinary_proposal
        detected_recovery = DetectedLunaStanzaRecovery(
            lanes=open_lanes, request_is_authorized=open_authorized, dispatch=dispatch_open, recover=recover_open,
            enable_mention_only=experimental_mention_capability is not None,
            mention_selection_digest=(None if experimental_mention_capability is None
                                      else experimental_mention_capability.selection.selection_digest),
            nominal_selection_digest=nominal_capability.selection.selection_digest if nominal_capability else None,
            syntax_selection_digest=experimental_syntax_capability.selection.selection_digest if experimental_syntax_capability else None,
            literal_date_selection_digest=literal_date_selection.selection_digest if literal_date_selection else None,
            source_clause_selection_digest=source_clause_selection.selection_digest if source_clause_selection else None,
            event_fact_selection_digest=event_state_capability.selection.selection_digest if enable_experimental_event_facts and event_state_capability else None,
            nominal_date_selection_digest=nominal_date_selection.selection_digest if nominal_date_selection else None,
        )
        open_recovery_profile_digest = detected_recovery.profile_digest
        recovery_producer = RecoverableBootstrapV3ProposalProducer(
            recovery=detected_recovery,
            resolve_quote=dynamic.quote_authority.resolve, projection_quote_verifier=dynamic.quote_authority,
            enable_mention_only=experimental_mention_capability is not None,
        )
    elif isinstance(authorization, NativeLocalBootstrapV3Authorization):
        # The canonical typed submission supplies its own direct producer. This
        # closed fallback makes it impossible for this profile to call a model.
        transport = _no_ordinary_proposal
    else:
        adapter = ProjectAssertionProviderProposalAdapter(
            semantic_contract_digest=resource_policy.catalog_digest,
            resolve_quote=dynamic.quote_authority.resolve,
            projection_quote_verifier=dynamic.quote_authority,
        )
        def proposal_authorized(request: BootstrapSemanticProposalRequestV3) -> bool:
            return (
                is_current()
                and request.proposal_capability_fingerprint == lanes.proposal_capability_fingerprint
                and request.proposer_manifest.runtime_fingerprint == resource_policy.component_fingerprint_digest
            )

        if luna_stanza_profile is None:
            transport = BootstrapV3OpenAIProjectAssertionsTransport(
                adapter=adapter,
                egress_authorized=lambda request: (
                    proposal_authorized(request)
                    and not request.segment.segment_governance.data_classification.startswith(
                        LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX
                    )
                ),
                credential_resolver=_configured_project_assertions_api_key,
            )
        else:
            profile = luna_stanza_profile
            transport = _no_ordinary_proposal

            def recovery_authorized(request: BootstrapSemanticProposalRequestV3) -> bool:
                if (
                    not proposal_authorized(request)
                    or not luna_request_allows_egress(request)
                    or request.segment.segment_governance.data_classification != profile.egress_classification
                    or request.proposer_manifest.model_artifact_fingerprint != resource_policy.provider_binding_digest
                ):
                    return False
                try:
                    dynamic.materialization_for(request)
                except ValueError:
                    return False
                return True

            def dispatch_luna(
                request: BootstrapSemanticProposalRequestV3, *, permit: Callable[[], bool],
            ) -> ProjectAssertionDispatchResult:
                result = LunaProjectAssertionTransport(
                    adapter=adapter, egress_authorized=recovery_authorized,
                    credential_resolver=_configured_project_assertions_api_key,
                    model=profile.model, dispatches=ProjectAssertionDispatchRecorder(),
                ).dispatch_once(request, permit=permit)
                return qualify_luna_dispatch(
                    request=request, result=result, stanza=stanza,
                    analyzer_manifest_digest=profile.stanza_manifest_digest,
                    is_authorized=recovery_authorized, resolve_quote=dynamic.quote_authority.resolve,
                )

            stanza = StanzaProjectAssertionRecovery.from_manifest(
                adapter=adapter, manifest=profile.stanza_manifest, asset_root=profile.asset_root,
                spanish_manifest=profile.spanish_stanza_manifest,
            )
            recovery_producer = RecoverableBootstrapV3ProposalProducer(
                recovery=LunaStanzaProjectAssertionRecovery(
                    profile_digest=profile.profile_digest,
                    analyzer_manifest_digest=profile.stanza_manifest_digest,
                    request_is_authorized=recovery_authorized,
                    dispatch=dispatch_luna,
                    recover=stanza.recover,
                ),
                resolve_quote=dynamic.quote_authority.resolve,
                projection_quote_verifier=dynamic.quote_authority,
            )
    return SourceNormalizationHostBundleBuilder(
        authority_provider=dynamic,
        resolve_quote=dynamic.quote_authority.resolve,
        projection_quote_verifier=dynamic.quote_authority,
        server_time=lambda: datetime.now(UTC),
        # Recovery contracts express their ten-tick lifetime in coarse
        # monotonic ticks.  Nanoseconds would expire a claim between adjacent
        # in-process stages before the proposal transport is reached.
        monotonic_tick=lambda: int(time.monotonic()),
        bootstrap_v3_proposal_transport=transport,
        bootstrap_v3_recovery_producer=recovery_producer,
        luna_stanza_profile_digest=(open_recovery_profile_digest if open_lanes is not None
                                    else resource_policy.luna_stanza_profile_digest),
        bootstrap_v3_stanza=lanes.stanza,
        bootstrap_v3_spacy=lanes.spacy,
        bootstrap_v3_predicate_event_detection=lanes.predicate,
        bootstrap_v3_temporal_resolution=lanes.temporal,
        bootstrap_v3_linguistic_request=dynamic.linguistic_request,
        bootstrap_v3_predicate_request=dynamic.predicate_request,
        bootstrap_v3_temporal_request=dynamic.temporal_request,
        authorization_is_current=is_current,
        nominal_capability=nominal_capability,
        nominal_overlay_rederiver=nominal_rederiver,
        nominal_context_provider=nominal_context_provider,
        event_state_capability=event_state_capability,
        event_state_rederiver=event_state_rederiver,
        event_state_rederiver_v2=event_state_rederiver_v2,
        event_state_context_provider=event_state_context_provider,
        mention_capability=experimental_mention_capability,
        mention_rederiver=mention_rederiver,
        mention_material_provider=mention_material_provider,
        syntax_capability=experimental_syntax_capability,
        syntax_rederiver=syntax_rederiver,
        literal_date_lanes=open_lanes if literal_date_rederiver is not None else None,
        literal_date_selection=literal_date_v1_selection,
        literal_date_rederiver=literal_date_rederiver,
        date_role_capability=date_role_capability,
        date_role_rederiver=date_role_rederiver,
        date_role_context_provider=date_role_context_provider,
        clause_capability=clause_capability,
        clause_rederiver=clause_rederiver,
        clause_context_provider=clause_context_provider,
        event_fact_capability=event_state_capability if enable_experimental_event_facts else None,
        event_fact_rederiver=event_fact_rederiver,
        event_fact_context_provider=event_fact_context_provider,
        nominal_date_capability=nominal_date_capability,
        nominal_date_rederiver=nominal_date_rederiver,
        nominal_date_context_provider=nominal_date_context_provider,
    )


def _no_ordinary_proposal(_request: object) -> None:
    return None


def native_bootstrap_package_digest() -> str:
    """Measure the package bytes that the native owner authorizes for use."""
    import memorii

    return local_level2_package_root_digest(Path(memorii.__file__).resolve().parent)


def native_local_bootstrap_authorization(
    deployment: NativeMemoryDeployment,
) -> NativeLocalBootstrapV3Authorization:
    """Translate already verified owner deployment into installed local material."""
    if deployment.package_digest != native_bootstrap_package_digest():
        raise CurrentBootstrapV3AuthorityError("native Bootstrap V3 package is substituted")
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    if deployment.catalog_digest != policy.catalog_digest:
        raise CurrentBootstrapV3AuthorityError("native Bootstrap V3 catalog is substituted")
    return NativeLocalBootstrapV3Authorization(
        installation_id=deployment.installation_id,
        deployment_digest=contract_digest(
            b"memorii.semantic-ingestion.native-memory-deployment.v1", deployment.model_dump(mode="python"),
        ),
        package_digest=deployment.package_digest,
        bootstrap_profile_verification_digest=profile.verification_digest,
        bootstrap_manifest_digest=profile.artifacts.profile_manifest.profile_digest,
        component_root_digest=profile.artifacts.profile_manifest.component_root_digest,
        resource_policy_digest=policy.policy_digest,
        issued_at=deployment.issued_at,
        expires_at=deployment.expires_at,
    )


def verify_native_historical_observation_configuration(
    deployment: NativeMemoryDeployment,
) -> tuple[ProtectedTypedValueRegistryHistory, VerifiedLocalLevel2ObservationActivationTarget]:
    """Reconstruct installed decoder evidence for an authenticated historical deployment."""
    return resolve_historical_local_observation_configuration(native_local_bootstrap_authorization(deployment))


def resolve_historical_local_observation_configuration(
    authorization: LocalLevel2BootstrapV3Authorization | NativeLocalBootstrapV3Authorization,
) -> tuple[ProtectedTypedValueRegistryHistory, VerifiedLocalLevel2ObservationActivationTarget]:
    """Resolve decoder material for historical replay without authorizing a live writer."""
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    registry_configuration, target_configuration = _local_level2_observation_activation_configuration(
        authorization=authorization, resource_policy=policy,
    )
    # Historical time only resolves old decoder evidence. This path does
    # not build authenticated ingress or any live writer capability.
    historical = replace(target_configuration, now_provider=lambda: authorization.issued_at)
    history = verify_configured_typed_value_registry_history(registry_configuration)
    target = resolve_verified_observation_activation_target(historical, history)
    if not isinstance(target, VerifiedLocalLevel2ObservationActivationTarget):
        raise CurrentBootstrapV3AuthorityError("historical local observation target is invalid")
    return history, target


def local_level2_bootstrap_authorization_from_sidecar(
    sidecar: Mapping[str, object], *, now: datetime
) -> LocalLevel2BootstrapV3Authorization:
    """Translate the already validated CLI sidecar into the V3 runtime wire."""
    raw = sidecar.get("authorization")
    if not isinstance(raw, Mapping):
        raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 sidecar is invalid")
    installation_id = sidecar.get("installation_id")
    home_digest = sidecar.get("hermes_home_digest")
    if not isinstance(installation_id, str) or not isinstance(home_digest, str):
        raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 sidecar is invalid")
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    values = {
        "schema_id": "memorii.semantic_ingestion.local_level2_bootstrap_v3_authorization",
        "schema_version": 1,
        "authority_kind": "local_level2_operator",
        "execution_class": "local_level2",
        "installation_id": installation_id,
        "hermes_home_digest": home_digest,
        "bootstrap_profile_verification_digest": profile.verification_digest,
        "bootstrap_manifest_digest": profile.artifacts.profile_manifest.profile_digest,
        "component_root_digest": profile.artifacts.profile_manifest.component_root_digest,
        "project_assertions_catalog_digest": policy.catalog_digest,
        "project_assertions_prompt_digest": policy.prompt_schema_digest,
        "project_assertions_output_schema_digest": policy.prompt_schema_digest,
        "project_assertions_provider_binding_digest": policy.provider_binding_digest,
        "project_assertions_egress_policy_digest": policy.egress_policy_digest,
        "issued_at": _sidecar_time(raw.get("issued_at")),
        "expires_at": _sidecar_time(raw.get("expires_at")),
    }
    try:
        authorization = LocalLevel2BootstrapV3Authorization.create(**values)
    except (TypeError, ValueError) as error:
        raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 sidecar is invalid") from error
    if not _is_live(authorization, now):
        raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 authorization is unavailable")
    return authorization


class _FixedBootstrapV3PolicyProvider:
    """Installed fixed trial policy, re-issued at each canonical policy read."""

    def __init__(self, *, at: datetime) -> None:
        self._policy = SemanticPipelinePolicy(
            arbitration_bundle=build_project_assertions_arbitration_policy(at=at)
        )

    def current_policy(self, *, source_id: str, source_digest: str) -> SemanticPipelinePolicy | None:
        if not source_id or len(source_digest) != 64:
            return None
        return self._policy


def build_project_assertions_arbitration_policy(*, at: datetime) -> SemanticArbitrationPolicyBundle:
    """Return the fixed three-predicate policy for this current-release trial."""
    if at.tzinfo is None:
        raise CurrentBootstrapV3AuthorityError("Bootstrap V3 policy clock must be timezone-aware")
    interval = TimeInterval(start=datetime(2020, 1, 1, tzinfo=UTC), end=None)
    trust = TrustPolicySnapshot.create(
        policy_revision="bootstrap-v3-project-assertions-trust-v1", system_effective_interval=interval,
        rules=tuple(PredicateTrustRule(
            predicate_id=predicate, eligible_authority_classes=frozenset({"official"}),
            authority_rank_by_class={"official": 10},
        ) for predicate in _PREDICATES),
    )
    temporal = TemporalPolicySnapshot.create(
        policy_revision="bootstrap-v3-project-assertions-temporal-v1", system_effective_interval=interval,
        rules=tuple(PredicateTemporalRule(
            predicate_id=predicate, valid_time_requirement="optional", allow_open_end=True,
        ) for predicate in _PREDICATES),
    )
    return SemanticArbitrationPolicyBundle.create(
        trust_policy=trust, temporal_policy=temporal, arbitration_as_of=at,
    )


def _release_evidence(*, profile: VerifiedBootstrapProfile) -> HostVerifiedBootstrapReleaseEvidence:
    body = {
        "coordinate": BOOTSTRAP_COORDINATE,
        "signed_release_digest": profile.verification_digest,
        "bootstrap_anchor_digest": sha256(b"memorii.bootstrap-v3.local-level2.anchor.v1").hexdigest(),
        "external_root_digest": sha256(b"memorii.bootstrap-v3.local-level2.root.v1").hexdigest(),
        "active_lifecycle_snapshot_digest": sha256(b"memorii.bootstrap-v3.local-level2.lifecycle.v1").hexdigest(),
        "lifecycle_state": "active", "trust_domain": "local_level2", "verified_at": datetime.now(UTC),
    }
    return HostVerifiedBootstrapReleaseEvidence(
        **body,
        evidence_digest=contract_digest(b"memorii.semantic_ingestion.host_verified_bootstrap_release_evidence.v1", body),
    )


def _verify_authorization(*, authorization: _LocalBootstrapAuthorization, profile: VerifiedBootstrapProfile, policy: VerifiedBootstrapV3ResourcePolicy) -> None:
    if (
        authorization.bootstrap_profile_verification_digest != profile.verification_digest
        or authorization.bootstrap_manifest_digest != profile.artifacts.profile_manifest.profile_digest
        or authorization.component_root_digest != profile.artifacts.profile_manifest.component_root_digest
    ):
        raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 authorization is substituted")
    if isinstance(authorization, NativeLocalBootstrapV3Authorization):
        if authorization.resource_policy_digest != policy.policy_digest:
            raise CurrentBootstrapV3AuthorityError("native Bootstrap V3 policy is substituted")
    elif (
        authorization.project_assertions_catalog_digest != policy.catalog_digest
        or authorization.project_assertions_prompt_digest != policy.prompt_schema_digest
        or authorization.project_assertions_output_schema_digest != policy.prompt_schema_digest
        or authorization.project_assertions_provider_binding_digest != policy.provider_binding_digest
        or authorization.project_assertions_egress_policy_digest != policy.egress_policy_digest
    ):
        raise CurrentBootstrapV3AuthorityError("local Bootstrap V3 authorization is substituted")


def _authorization_bytes(authorization: _LocalBootstrapAuthorization) -> bytes:
    return authorization.model_dump_json().encode("utf-8")


def _is_live(authorization: _LocalBootstrapAuthorization, now: datetime) -> bool:
    return now.tzinfo is not None and authorization.issued_at <= now < authorization.expires_at


def _is_live_authorization_bytes(value: bytes, now: datetime) -> bool:
    try:
        authorization = LocalLevel2BootstrapV3Authorization.model_validate_json(value)
    except ValueError:
        try:
            return _is_live(NativeLocalBootstrapV3Authorization.model_validate_json(value), now)
        except ValueError:
            return False
    return _is_live(authorization, now)


def _native_authority_current(
    authorization: _LocalBootstrapAuthorization, check: Callable[[], bool] | None,
) -> bool:
    if check is not None:
        return check()
    return isinstance(authorization, LocalLevel2BootstrapV3Authorization)


def _local_operator_signer(authorization: _LocalBootstrapAuthorization) -> str:
    if isinstance(authorization, NativeLocalBootstrapV3Authorization):
        return "native_local_operator"
    return "local_level2_operator"


def _local_operator_key_reference(authorization: _LocalBootstrapAuthorization) -> str:
    if isinstance(authorization, NativeLocalBootstrapV3Authorization):
        return "native-deployment:" + authorization.deployment_digest
    return "hermes-sidecar:" + authorization.hermes_home_digest


def _sidecar_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("sidecar timestamp is invalid")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("sidecar timestamp is invalid")
    return parsed


__all__ = [
    "BootstrapV3HostInputEnvelope", "CurrentBootstrapV3AuthorityError",
    "CurrentReleaseBootstrapV3HostMaterialBuilder", "LocalLevel2BootstrapV3Authorization",
    "LocalLevel2BootstrapV3DeploymentVerifier", "LocalLevel2CurrentBootstrapReleaseVerifier",
    "LocalLevel2BootstrapV3HostCapability", "LocalLevel2BootstrapV3MaterialVerifier",
    "LocalLevel2MonitoredCapabilityActivation",
    "VerifiedBootstrapV3ResourcePolicy", "build_project_assertions_arbitration_policy",
    "native_bootstrap_package_digest", "native_local_bootstrap_authorization",
]
