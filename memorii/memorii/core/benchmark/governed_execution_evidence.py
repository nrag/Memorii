"""Observed production activation and writer evidence for a governed replicate."""

from __future__ import annotations

from collections.abc import Sequence
from hashlib import sha256
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.benchmark.directory_checkpoint_transport import build_directory_checkpoint_arbitration_policy
from memorii.core.benchmark.reproducibility import canonical_json_digest
from memorii.core.memory_evolution.bootstrap_profile import verify_bootstrap_profile
from memorii.core.memory_evolution.graph_effect_contracts import IngestionObservationDelta
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding
from memorii.core.memory_evolution.observation_activation_configuration import VerifiedObservationActivationTarget
from memorii.core.memory_evolution.observation_ledger_contracts import ObservationGroupResultLocator
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedProductionHostAuthority,
    verified_production_authority_inputs,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle

if TYPE_CHECKING:
    from memorii.core.benchmark.governed_provider_evidence import GovernedRuntimeReceipts
    from memorii.core.provider.service import ProviderMemoryService
    from memorii.core.semantic_ingestion.contracts import BootstrapGraphTerminalReloadV3

GOVERNED_EXECUTION_EVIDENCE_FILENAME = "governed_execution_evidence.json"
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class _ExecutionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class GovernedExecutionIdentity(_ExecutionEvidence):
    """Stable production coordinates selected by the measured launcher."""

    trust_domain: Literal["production"]
    signed_release_digest: _Digest
    production_bootstrap_anchor_digest: _Digest
    production_external_root_digest: _Digest
    active_lifecycle_digest: _Digest
    bootstrap_profile_digest: _Digest
    bootstrap_component_root_digest: _Digest
    production_ownership_authority_digest: _Digest
    activation_manifest_digest: _Digest
    deployment_configuration_digest: _Digest
    writer_fingerprint: _Digest
    observation_schema_fingerprint: _Digest
    ledger_codec_fingerprint: _Digest
    typed_value_registry_digest: _Digest
    prompt_schema_digest: _Digest
    analyzer_component_digest: _Digest
    stanza_manifest_digest: _Digest
    spacy_manifest_digest: _Digest
    predicate_event_manifest_digest: _Digest
    temporal_resolver_manifest_digest: _Digest
    proposal_capability_fingerprint: _Digest
    predicate_catalog_digest: _Digest
    extraction_provider_binding_digest: _Digest
    extraction_model: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,80}$")
    extraction_model_release_sha256: _Digest
    extraction_egress_policy_digest: _Digest
    trust_policy_digest: _Digest
    temporal_policy_digest: _Digest

    def digest(self) -> str:
        return canonical_json_digest({"governed_execution_identity": self.model_dump(mode="json")})


class GovernedOperationObservation(_ExecutionEvidence):
    """Identities witnessed on a persisted compiled operation, with no source text."""

    operation_id: _Digest
    source_id: str = Field(min_length=1)
    group_request_digest: _Digest
    group_observation_digest: _Digest
    governance_carrier_digest: _Digest
    required_scope_set_digest: _Digest
    predicate_registry_fingerprint: _Digest
    predicate_state_fingerprint: _Digest
    action_policy_fingerprint: _Digest
    trust_policy_digest: _Digest
    temporal_policy_digest: _Digest
    proposal_capability_fingerprint: _Digest
    normalized_proposal_digest: _Digest
    analysis_provenance_digest: _Digest


class GovernedWriterObservation(_ExecutionEvidence):
    scenario_index: int = Field(ge=0)
    execution_identity_digest: _Digest
    writer: SemanticWriterCommitBinding
    verified_terminal_digests: tuple[_Digest, ...] = Field(strict=False)
    operations: tuple[GovernedOperationObservation, ...] = Field(default=(), strict=False)

    @model_validator(mode="after")
    def validate_writer(self) -> GovernedWriterObservation:
        if self.writer.runtime_mode != "verified_semantic" or self.writer.activation_digest is None:
            raise ValueError("governed execution requires an activated verified_semantic writer")
        if tuple(sorted(set(self.verified_terminal_digests))) != self.verified_terminal_digests:
            raise ValueError("observed writer terminal digests must be unique and ordered")
        operation_keys = tuple(row.operation_id for row in self.operations)
        if operation_keys != tuple(sorted(set(operation_keys))):
            raise ValueError("observed compiled operations must be unique and ordered")
        return self


class GovernedExecutionEvidence(_ExecutionEvidence):
    identity: GovernedExecutionIdentity
    writers: tuple[GovernedWriterObservation, ...] = Field(strict=False)

    @model_validator(mode="after")
    def validate_observations(self) -> GovernedExecutionEvidence:
        expected = self.identity.digest()
        if [row.scenario_index for row in self.writers] != list(range(len(self.writers))) or any(
            row.execution_identity_digest != expected
            or row.writer.writer_implementation_fingerprint != self.identity.writer_fingerprint
            or any(
                (operation.trust_policy_digest, operation.temporal_policy_digest, operation.proposal_capability_fingerprint)
                != (self.identity.trust_policy_digest, self.identity.temporal_policy_digest, self.identity.proposal_capability_fingerprint)
                for operation in row.operations
            )
            for row in self.writers
        ):
            raise ValueError("governed writer observations do not match the selected execution identity")
        return self

    def verify_receipts(self, receipts: GovernedRuntimeReceipts, *, scenario_count: int) -> None:
        expected = {(row.scenario_index, row.terminal_digest) for row in receipts.extraction_terminals}
        observed = {
            (row.scenario_index, digest) for row in self.writers for digest in row.verified_terminal_digests
        }
        if len(self.writers) != scenario_count or expected != observed:
            raise ValueError("governed writer observations do not cover all scenarios and terminal receipts")
        writer_digests = {row.scenario_index: row.writer.binding_digest for row in self.writers}
        if any(
            writer_digests[row.scenario_index] != row.writer_commit_binding_digest for row in receipts.extraction_terminals
        ):
            raise ValueError("governed terminal receipt does not match the verified writer binding")
        promoted_sources = {
            (row.scenario_index, row.source_id) for row in receipts.extraction_terminals
            if row.disposition in {"fully_committed", "partially_committed"}
        }
        pending_sources = {(row.scenario_index, row.source_id) for row in receipts.pending_extractions}
        compiled_sources = {
            (writer.scenario_index, row.source_id) for writer in self.writers for row in writer.operations
        }
        if not promoted_sources <= compiled_sources <= promoted_sources | pending_sources:
            raise ValueError("governed writer compiled operations do not match the committed and pending sources")


def governed_execution_identity(
    authority: VerifiedProductionHostAuthority, target: VerifiedObservationActivationTarget,
) -> GovernedExecutionIdentity:
    """Derive stable identity from verified release, activation and installed resources."""
    _, material, _ = verified_production_authority_inputs(authority)
    ownership = material.ownership_intake_authority
    profile = verify_bootstrap_profile(material)
    release = material.release_evidence
    if ownership is None or not ownership.governed_entity_statements or not profile.enabled:
        raise ValueError("governed live execution requires a current production ownership profile")
    extraction_model = ownership.extraction_model
    extraction_model_release_sha256 = ownership.extraction_model_release_sha256
    if extraction_model is None or extraction_model_release_sha256 is None:
        raise ValueError("governed live execution requires a production-authorized extraction model release")
    resources = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()).for_extraction_model(
        extraction_model, release_sha256=extraction_model_release_sha256,
    )
    lanes = CurrentBootstrapV3InstalledLanes(resource_policy=resources)
    arbitration = build_directory_checkpoint_arbitration_policy(
        release.verified_at, governed_entity_statements=True, governed_branch_actions=True,
    )
    if ownership.trust_policy != arbitration.trust_policy:
        raise ValueError("production ownership trust differs from the installed governed policy")
    return GovernedExecutionIdentity(
        trust_domain="production", signed_release_digest=release.signed_release_digest,
        production_bootstrap_anchor_digest=release.bootstrap_anchor_digest,
        production_external_root_digest=release.external_root_digest,
        active_lifecycle_digest=release.active_lifecycle_snapshot_digest,
        bootstrap_profile_digest=profile.artifacts.profile_manifest.profile_digest,
        bootstrap_component_root_digest=profile.artifacts.profile_manifest.component_root_digest,
        production_ownership_authority_digest=ownership.binding_digest(),
        activation_manifest_digest=sha256(target.manifest.raw_bytes).hexdigest(),
        deployment_configuration_digest=target.identity.deployment_configuration_identity_digest,
        writer_fingerprint=target.identity.writer_fingerprint,
        observation_schema_fingerprint=target.identity.observation_schema_fingerprint,
        ledger_codec_fingerprint=target.identity.ledger_codec_fingerprint,
        typed_value_registry_digest=target.manifest.typed_value_registry_digest,
        prompt_schema_digest=resources.prompt_schema_digest, analyzer_component_digest=resources.component_fingerprint_digest,
        stanza_manifest_digest=lanes.stanza_manifest.manifest_digest, spacy_manifest_digest=lanes.spacy_manifest.manifest_digest,
        predicate_event_manifest_digest=lanes.predicate_manifest.manifest_digest,
        temporal_resolver_manifest_digest=lanes.temporal_manifest.manifest_digest,
        proposal_capability_fingerprint=lanes.proposal_capability_fingerprint,
        predicate_catalog_digest=resources.catalog_digest,
        extraction_provider_binding_digest=resources.provider_binding_digest,
        extraction_model=extraction_model,
        extraction_model_release_sha256=extraction_model_release_sha256,
        extraction_egress_policy_digest=resources.egress_policy_digest,
        trust_policy_digest=arbitration.trust_policy.snapshot_digest,
        temporal_policy_digest=arbitration.temporal_policy.snapshot_digest,
    )


def observe_governed_writer(
    *, scenario_index: int, provider: ProviderMemoryService, authority: VerifiedProductionHostAuthority,
    terminals: Sequence[BootstrapGraphTerminalReloadV3],
) -> GovernedWriterObservation:
    """Join terminal controls to the actual current production writer and activation."""
    runtime = provider._composed_semantic_runtime
    profile = provider._bootstrap_profile
    if runtime is None or profile is None or not provider.has_governed_certification_authority(authority):
        raise ValueError("governed writer production authority is unavailable")
    target = runtime.observation_activation_target
    writers = runtime.writer_admission
    store = runtime.atomic_store
    if type(target) is not VerifiedObservationActivationTarget or writers is None or store is None:
        raise ValueError("governed writer production activation is unavailable")
    identity = governed_execution_identity(authority, target)
    normalization = runtime.source_normalization_host_bundle
    resources = normalization.bootstrap_v3_resource_policy if normalization is not None else None
    if resources is None or (
        resources.provider_model, resources.provider_model_release_sha256,
        resources.provider_binding_digest, resources.egress_policy_digest,
        resources.catalog_digest, resources.prompt_schema_digest, resources.component_fingerprint_digest,
    ) != (
        identity.extraction_model, identity.extraction_model_release_sha256,
        identity.extraction_provider_binding_digest, identity.extraction_egress_policy_digest,
        identity.predicate_catalog_digest, identity.prompt_schema_digest, identity.analyzer_component_digest,
    ):
        raise ValueError("governed writer extraction resources do not match the production execution identity")
    binding = writers.commit_binding(writers.current())
    if (
        profile.artifacts.profile_manifest.profile_digest != identity.bootstrap_profile_digest
        or binding.writer_implementation_fingerprint != identity.writer_fingerprint
        or runtime.verify_authorization(profile=profile, use_point="pre_commit", server_time=provider._now_provider()) is None
        or any(terminal.terminal_control.writer_commit_binding_digest != binding.binding_digest for terminal in terminals)
    ):
        raise ValueError("governed writer does not match its production activation or terminal receipts")
    snapshot = provider._memory_plane.read_timed_write_snapshot(now=provider._now_provider)
    activated = store.read_detached_observation_authority(
        write_revision=snapshot.write_revision, records=snapshot.records, snapshot_created_at=snapshot.created_at,
    )
    if activated.observation.activation_digest != binding.activation_digest:
        raise ValueError("governed writer differs from the verified observation ledger activation")
    committed_groups = {
        entry.result_locator.request_ctv_digest: entry.delta
        for entry in activated.observation.entries
        if isinstance(entry.result_locator, ObservationGroupResultLocator)
        and isinstance(entry.delta, IngestionObservationDelta) and entry.delta.terminal_status == "committed"
    }
    operations = []
    for group in activated.group_requests:
        delta = committed_groups.get(group.request_ctv_digest)
        if delta is None:
            continue
        if group.writer_commit_binding != binding:
            raise ValueError("governed operation used a different writer binding")
        for member in group.ordered_operation_inputs:
            if member.reduction.native_terminal.status != "accepted":
                continue
            operation = member.reduction.native_compilation.operation_input
            proposal = operation.normalized_proposal
            provenance = proposal.bootstrap_analysis_provenance
            plan = operation.planning_construction_authority
            policies = plan.arbitration_policy_bundle if plan is not None else None
            if plan is None or policies is None or (
                provenance.stanza_analyzer_manifest_digest, provenance.spacy_analyzer_manifest_digest,
                provenance.predicate_event_manifest_digest, provenance.temporal_resolver_manifest_digest,
            ) != (
                identity.stanza_manifest_digest, identity.spacy_manifest_digest,
                identity.predicate_event_manifest_digest, identity.temporal_resolver_manifest_digest,
            ):
                raise ValueError("governed operation does not match the installed analyzers or policies")
            operations.append(GovernedOperationObservation(
                operation_id=member.operation_id, source_id=proposal.source_id,
                group_request_digest=group.request_ctv_digest, group_observation_digest=delta.delta_digest,
                governance_carrier_digest=plan.segment_governance.carrier_digest,
                required_scope_set_digest=plan.required_scope_set_digest,
                predicate_registry_fingerprint=plan.predicate_registry_fingerprint,
                predicate_state_fingerprint=plan.predicate_state_rule.policy_fingerprint,
                action_policy_fingerprint=plan.action_policy_fingerprint,
                trust_policy_digest=policies.trust_policy.snapshot_digest,
                temporal_policy_digest=policies.temporal_policy.snapshot_digest,
                proposal_capability_fingerprint=provenance.proposal_capability_fingerprint,
                normalized_proposal_digest=proposal.proposal_digest, analysis_provenance_digest=provenance.provenance_digest,
            ))
    writers.require_current(binding)
    if runtime.verify_authorization(profile=profile, use_point="pre_commit", server_time=provider._now_provider()) is None:
        raise ValueError("governed writer authority expired before its evidence was released")
    return GovernedWriterObservation(
        scenario_index=scenario_index, execution_identity_digest=identity.digest(), writer=binding,
        verified_terminal_digests=tuple(sorted({
            terminal.canonical_source_result.canonical_source_result.record_digest for terminal in terminals
        })),
        operations=tuple(sorted(operations, key=lambda row: row.operation_id)),
    )
