"""Installed normalization and exact egress for governed certification."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from time import monotonic

from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    PredicateTemporalRule,
    PredicateTrustRule,
    ProviderSemanticProposal,
    SemanticArbitrationPolicyBundle,
    SemanticPipelinePolicy,
    TemporalPolicySnapshot,
    TrustPolicySnapshot,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
    build_project_assertions_arbitration_policy,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
    CurrentBootstrapV3DynamicAuthorityProvider,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.egress import (
    EgressPolicyProvider,
    ProviderEgressBinding,
    verify_current_egress,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OPENAI_PROJECT_ASSERTIONS_MODEL,
    BootstrapV3OpenAIProjectAssertionsTransport,
    OpenAIResponsesApiClient,
    OpenAIResponsesSdkError,
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import (
    ProjectAssertionDispatch,
    ProjectAssertionDispatchRecorder,
)
from memorii.core.semantic_ingestion.project_assertions import ProjectAssertionProviderProposalAdapter
from memorii.core.semantic_ingestion.source_normalization_host import SourceNormalizationHostBundleBuilder

_CONTROLLED_CREDENTIAL = "memorii-directory-checkpoint-controlled-sdk"


def build_directory_checkpoint_arbitration_policy(
    at: datetime, *, governed_entity_statements: bool = False, governed_branch_actions: bool = False,
) -> SemanticArbitrationPolicyBundle:
    stock = build_project_assertions_arbitration_policy(at=at)
    eligible = frozenset({"enrolled_directory", "authenticated_participant"})
    predicates = {rule.predicate_id for rule in stock.trust_policy.rules}
    if governed_entity_statements:
        predicates.update({"entity_type", "service_owner", "split_from"})
    if governed_branch_actions:
        from memorii.core.memory_evolution.action_policy import BRANCH_STATE_PREDICATE

        predicates.add(BRANCH_STATE_PREDICATE)
    trust = TrustPolicySnapshot.create(
        policy_revision="directory-checkpoint-ownership-trust-v1",
        system_effective_interval=stock.trust_policy.system_effective_interval,
        rules=tuple(PredicateTrustRule(
            predicate_id=predicate,
            eligible_authority_classes=eligible,
            authority_rank_by_class={"enrolled_directory": 20, "authenticated_participant": 10},
        ) for predicate in sorted(predicates)),
    )
    temporal = stock.temporal_policy
    if governed_entity_statements or governed_branch_actions:
        temporal = TemporalPolicySnapshot.create(
            policy_revision="memorii-governed-semantic-inputs-v1",
            system_effective_interval=temporal.system_effective_interval,
            rules=tuple(PredicateTemporalRule(
                predicate_id=predicate, valid_time_requirement="optional", allow_open_end=True,
            ) for predicate in sorted(predicates)),
        )
    return SemanticArbitrationPolicyBundle.create(
        trust_policy=trust, temporal_policy=temporal, arbitration_as_of=at,
    )


@dataclass(frozen=True)
class DirectoryCheckpointPolicyProvider:
    arbitration_bundle: SemanticArbitrationPolicyBundle

    def current_policy(self, *, source_id: str, source_digest: str) -> SemanticPipelinePolicy:
        return SemanticPipelinePolicy(arbitration_bundle=self.arbitration_bundle)


@dataclass(frozen=True)
class DirectoryCheckpointEgressSource:
    """Protected, single whole-source fixture permission selected by the launcher."""

    binding: ProviderEgressBinding
    original_bytes: bytes
    delivery_principal_binding_digest: str

    def __post_init__(self) -> None:
        if (
            self.binding.provider != "openai"
            or self.binding.training_use
            or self.binding.classification != "scenario_test"
            or not self.original_bytes.decode("utf-8")
        ):
            raise ValueError("invalid directory egress source")


class DirectoryCheckpointTransport:
    """Verify live egress for exact fixture bytes and observe only actual SDK dispatches."""

    def __init__(
        self, *, adapter: ProjectAssertionProviderProposalAdapter,
        resource_policy: VerifiedBootstrapV3ResourcePolicy,
        proposal_capability_fingerprint: str,
        egress_policy: EgressPolicyProvider,
        sources: tuple[DirectoryCheckpointEgressSource, ...],
        sdk_factory: OpenAIResponsesSdkFactory | None = None,
        credential_resolver: Callable[[], str | None] | None = None,
        authorization_is_current: Callable[[], bool],
        verify_issued_request: Callable[[BootstrapSemanticProposalRequestV3], object],
        now_provider: Callable[[], datetime],
        telemetry: ProjectAssertionDispatchRecorder | None = None,
    ) -> None:
        self._sources = {(source.binding.source_id, source.binding.source_digest): source for source in sources}
        if (
            len(self._sources) != len(sources)
            or egress_policy is None
            or (sdk_factory is None) == (credential_resolver is None)
            or any(source.binding.model != (resource_policy.provider_model or OPENAI_PROJECT_ASSERTIONS_MODEL) for source in sources)
        ):
            raise ValueError("directory transport requires exact fixture and egress bindings and one transport mode")
        self._adapter = adapter
        self._resource_policy = resource_policy
        self._capability_fingerprint = proposal_capability_fingerprint
        self._egress_policy = egress_policy
        self._sdk_factory = sdk_factory
        self._credential_resolver = credential_resolver if credential_resolver is not None else lambda: _CONTROLLED_CREDENTIAL
        self._authorization_is_current = authorization_is_current
        self._verify_issued_request = verify_issued_request
        self._now = now_provider
        self._telemetry = telemetry if telemetry is not None else ProjectAssertionDispatchRecorder()

    def attempts(self) -> tuple[ProjectAssertionDispatch, ...]:
        return self._telemetry.attempts()

    def _egress_authorized(self, request: BootstrapSemanticProposalRequestV3) -> bool:
        segment = request.segment
        source = self._sources.get((segment.source_id, segment.source_digest))
        governance = segment.segment_governance
        admission = segment.message_admission_identity
        if (
            source is None or admission is None or not self._authorization_is_current()
            or governance.egress_disposition != "allow_verbatim"
            or governance.source_id != source.binding.source_id
            or governance.segment_id != source.binding.segment_id
            or governance.data_classification != source.binding.classification
            or admission.delivery_principal_binding_digest != source.delivery_principal_binding_digest
            or admission.message_bytes_digest != sha256(source.original_bytes).hexdigest()
            or admission.segment_governance_binding_digest != governance.binding_digest
            or segment.segment_text.encode("utf-8") != source.original_bytes
            or request.provider_egress_decision_digest != governance.provider_egress_decision_digest
            or request.proposal_capability_fingerprint != self._capability_fingerprint
            or request.proposer_manifest.runtime_fingerprint != self._resource_policy.component_fingerprint_digest
            or request.proposer_manifest.model_artifact_fingerprint != self._resource_policy.provider_binding_digest
        ):
            return False
        try:
            self._verify_issued_request(request)
        except ValueError:
            return False
        decision = verify_current_egress(self._egress_policy, binding=source.binding, at=self._now())
        return decision is not None and request.provider_egress_decision_digest == decision.decision_digest

    def __call__(self, request: BootstrapSemanticProposalRequestV3) -> tuple[ProviderSemanticProposal, bytes] | None:
        injected = self._sdk_factory

        def authorized_injected_sdk(*, api_key: str, timeout: float, max_retries: int):
            if not self._egress_authorized(request):
                raise OpenAIResponsesSdkError("directory egress changed before SDK construction")
            assert injected is not None
            return injected(api_key=api_key, timeout=timeout, max_retries=max_retries)

        transport = BootstrapV3OpenAIProjectAssertionsTransport(
            adapter=self._adapter, egress_authorized=self._egress_authorized,
            credential_resolver=self._credential_resolver,
            client=OpenAIResponsesApiClient(sdk_factory=None if injected is None else authorized_injected_sdk),
            dispatches=self._telemetry,
            model=self._resource_policy.provider_model,
        )
        return transport(request)


@dataclass(frozen=True)
class DirectoryCheckpointNormalization:
    new_normalization_builder: Callable[[], SourceNormalizationHostBundleBuilder]
    policy_provider: DirectoryCheckpointPolicyProvider
    egress_policy: EgressPolicyProvider
    policy_digest: str
    attempts: Callable[[], tuple[ProjectAssertionDispatch, ...]]


def build_directory_checkpoint_normalization(
    *, resource_policy: VerifiedBootstrapV3ResourcePolicy, egress_policy: EgressPolicyProvider,
    sources: tuple[DirectoryCheckpointEgressSource, ...], sdk_factory: OpenAIResponsesSdkFactory,
    authorization_is_current: Callable[[], bool], now_provider: Callable[[], datetime],
    governed_entity_statements: bool = False, governed_branch_actions: bool = False,
) -> DirectoryCheckpointNormalization:
    """Bind the real V3 lanes and policy to protected, mandatory controlled transport."""
    return _build_governed_normalization(
        resource_policy=resource_policy, egress_policy=egress_policy, sources=sources,
        sdk_factory=sdk_factory, credential_resolver=None, authorization_is_current=authorization_is_current,
        now_provider=now_provider, governed_entity_statements=governed_entity_statements,
        governed_branch_actions=governed_branch_actions,
    )


def build_governed_live_normalization(
    *, resource_policy: VerifiedBootstrapV3ResourcePolicy, extraction_model: str, extraction_model_release_sha256: str,
    egress_policy: EgressPolicyProvider,
    sources: tuple[DirectoryCheckpointEgressSource, ...], credential_resolver: Callable[[], str | None],
    authorization_is_current: Callable[[], bool], now_provider: Callable[[], datetime], policy_at: datetime | None = None,
) -> DirectoryCheckpointNormalization:
    """Use the installed SDK with machine credentials and exact protected egress."""
    return _build_governed_normalization(
        resource_policy=resource_policy.for_extraction_model(extraction_model, release_sha256=extraction_model_release_sha256),
        egress_policy=egress_policy, sources=sources,
        sdk_factory=None, credential_resolver=credential_resolver, authorization_is_current=authorization_is_current,
        now_provider=now_provider, governed_entity_statements=True, governed_branch_actions=True, policy_at=policy_at,
    )


def _build_governed_normalization(
    *, resource_policy: VerifiedBootstrapV3ResourcePolicy, egress_policy: EgressPolicyProvider,
    sources: tuple[DirectoryCheckpointEgressSource, ...], sdk_factory: OpenAIResponsesSdkFactory | None,
    credential_resolver: Callable[[], str | None] | None,
    authorization_is_current: Callable[[], bool], now_provider: Callable[[], datetime],
    governed_entity_statements: bool, governed_branch_actions: bool, policy_at: datetime | None = None,
) -> DirectoryCheckpointNormalization:
    if any(source.binding.model != (resource_policy.provider_model or OPENAI_PROJECT_ASSERTIONS_MODEL) for source in sources):
        raise ValueError("directory source egress model does not match the installed extraction model")
    telemetry = ProjectAssertionDispatchRecorder()
    lanes = CurrentBootstrapV3InstalledLanes(resource_policy=resource_policy)
    policy = build_directory_checkpoint_arbitration_policy(
        now_provider() if policy_at is None else policy_at,
        governed_entity_statements=governed_entity_statements, governed_branch_actions=governed_branch_actions,
    )

    def new_builder() -> SourceNormalizationHostBundleBuilder:
        dynamic = CurrentBootstrapV3DynamicAuthorityProvider(
            resource_policy=resource_policy, authorization_is_current=authorization_is_current,
            now=now_provider, arbitration_policy=policy,
            governed_entity_statements=governed_entity_statements, governed_branch_actions=governed_branch_actions,
        )
        transport = DirectoryCheckpointTransport(
            adapter=ProjectAssertionProviderProposalAdapter(
                semantic_contract_digest=resource_policy.catalog_digest,
                resolve_quote=dynamic.quote_authority.resolve, projection_quote_verifier=dynamic.quote_authority,
            ),
            resource_policy=resource_policy, proposal_capability_fingerprint=lanes.proposal_capability_fingerprint,
            egress_policy=egress_policy, sources=sources, sdk_factory=sdk_factory,
            credential_resolver=credential_resolver,
            authorization_is_current=authorization_is_current, verify_issued_request=dynamic.materialization_for,
            now_provider=now_provider, telemetry=telemetry,
        )

        def produce(request: BootstrapSemanticProposalRequestV3) -> tuple[ProviderSemanticProposal, bytes] | None:
            if not authorization_is_current():
                return None
            proposal = None
            if governed_entity_statements:
                from memorii.core.semantic_ingestion.governed_entity_proposal import propose_governed_entities

                source = dynamic.governed_entity_source_for(request)
                if source is not None:
                    proposal = propose_governed_entities(request, source)
            if proposal is None and governed_branch_actions:
                from memorii.core.memory_evolution.action_policy import propose_named_branch_state

                dynamic.materialization_for(request)
                proposal = propose_named_branch_state(request)
            if proposal is None:
                return transport(request)
            return proposal, proposal.model_dump_json().encode("utf-8")

        return SourceNormalizationHostBundleBuilder(
            authority_provider=dynamic,
            resolve_quote=dynamic.quote_authority.resolve, projection_quote_verifier=dynamic.quote_authority,
            server_time=now_provider, monotonic_tick=lambda: int(monotonic()),
            bootstrap_v3_proposal_transport=produce, bootstrap_v3_stanza=lanes.stanza,
            bootstrap_v3_spacy=lanes.spacy, bootstrap_v3_predicate_event_detection=lanes.predicate,
            bootstrap_v3_temporal_resolution=lanes.temporal, bootstrap_v3_linguistic_request=dynamic.linguistic_request,
            bootstrap_v3_predicate_request=dynamic.predicate_request, bootstrap_v3_temporal_request=dynamic.temporal_request,
            authorization_is_current=authorization_is_current,
            bootstrap_v3_resource_policy=resource_policy,
        )

    return DirectoryCheckpointNormalization(
        new_normalization_builder=new_builder, policy_provider=DirectoryCheckpointPolicyProvider(policy),
        egress_policy=egress_policy, attempts=telemetry.attempts,
        policy_digest=contract_digest(b"memorii.directory-checkpoint.ownership-policy.v1", {
            "trust_policy": policy.trust_policy.snapshot_digest,
            "temporal_policy": policy.temporal_policy.snapshot_digest,
            "owner_comparison": "unicode-nfkc-casefold-whitespace-v1",
        }),
    )
