"""Explicit trusted-host composition for source-normalization execution.

The bundle deliberately accepts every authority-bearing dependency from its
host.  It performs construction only: it neither discovers authorities nor
falls back to ambient providers or installed analyzer resources.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.semantic_ingestion.bootstrap_v3_evidence import (
    BootstrapV3EvidenceProducer,
    BootstrapV3LinguisticLane,
    BootstrapV3PredicateLane,
    BootstrapV3TemporalLane,
    ConfiguredBootstrapV3EvidenceProducer,
)
from memorii.core.semantic_ingestion.bootstrap_v3_interpreter import BootstrapV3GraphFreeInterpreter
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import (
    BootstrapV3ProposalTransport,
    RecoverableBootstrapV3ProposalProducer,
    SealedBootstrapV3ProposalProducer,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapLinguisticAnalysisRequestV3,
    BootstrapPredicateEventDetectionRequestV3,
    BootstrapSemanticProposalRequestV3,
    BootstrapTemporalResolutionRequestV3,
)
from memorii.core.semantic_ingestion.proposal_adapter import (
    ProjectionQuoteVerificationAuthority,
    SpanResolver,
)
from memorii.core.semantic_ingestion.source_normalization_execution import (
    BootstrapV3EvidenceProducerProtocol,
    BootstrapV3ProposalProducer,
    InjectedSourceNormalizationTrustedTime,
    SourceNormalizationAuthorityProvider,
    SourceNormalizationExecutionOwner,
    SourceNormalizationExecutionOwnerProtocol,
)
from memorii.core.semantic_ingestion.source_normalization_repository import (
    AtomicStoreBootstrapRecoveryClaimRepository,
    AtomicStoreSourceNormalizationRepository,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.contracts import PreparedSource
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )
    from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
    from memorii.core.semantic_ingestion.nominal_overlay_rederivation import InstalledNominalOverlayRederiver
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.source_clause_capability import (
        EnrolledSourceClauseCapability,
        SourceClauseContextV1,
    )
    from memorii.core.semantic_ingestion.source_clause_rederivation import InstalledSourceClauseRederiverV1
    from memorii.core.semantic_ingestion.source_event_capability import (
        EnrolledSourceEventCapability,
        SelectedSourceEventProposal,
    )
    from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
    from memorii.core.semantic_ingestion.source_event_fact_rederivation import InstalledSourceEventFactRederiverV1
    from memorii.core.semantic_ingestion.source_event_state_rederivation import InstalledEventStateRederiver
    from memorii.core.semantic_ingestion.source_event_state_rederivation_v2 import InstalledEventStateRederiverV2
    from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
    from memorii.core.semantic_ingestion.source_literal_date_rederivation import InstalledSourceLiteralDateRederiver
    from memorii.core.semantic_ingestion.source_literal_date_role_capability import (
        EnrolledSourceLiteralDateRoleCapability,
        SourceDateRoleContextV2,
    )
    from memorii.core.semantic_ingestion.source_literal_date_role_rederivation import (
        InstalledSourceLiteralDateRoleRederiverV2,
    )
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
    from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability
    from memorii.core.semantic_ingestion.source_mention_rederivation import InstalledSourceMentionRederiver
    from memorii.core.semantic_ingestion.source_nominal_date_capability import (
        EnrolledSourceNominalDateCapability,
        SourceNominalDateContextV1,
    )
    from memorii.core.semantic_ingestion.source_nominal_date_rederivation import InstalledSourceNominalDateRederiverV1
    from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability
    from memorii.core.semantic_ingestion.source_syntax_rederivation import InstalledSourceSyntaxRederiver


@dataclass(frozen=True)
class SourceNormalizationHostBundle:
    """The one complete runtime dependency installed by a trusted host."""

    authority_provider: SourceNormalizationAuthorityProvider
    execution_owner: SourceNormalizationExecutionOwnerProtocol
    recovery_repository: AtomicStoreBootstrapRecoveryClaimRepository
    trusted_time: InjectedSourceNormalizationTrustedTime
    resolve_quote: SpanResolver | None = None
    projection_quote_verifier: ProjectionQuoteVerificationAuthority | None = None
    bootstrap_v3_resource_policy: VerifiedBootstrapV3ResourcePolicy | None = None
    luna_stanza_profile_digest: str | None = None


@dataclass(frozen=True)
class SourceNormalizationHostBundleBuilder:
    """Host-owned ingredients for one concrete normalization execution bundle."""

    authority_provider: SourceNormalizationAuthorityProvider
    resolve_quote: SpanResolver
    projection_quote_verifier: ProjectionQuoteVerificationAuthority
    server_time: Callable[[], datetime]
    monotonic_tick: Callable[[], int]
    bootstrap_v3_proposal_producer: BootstrapV3ProposalProducer | None = None
    bootstrap_v3_recovery_producer: RecoverableBootstrapV3ProposalProducer | None = None
    luna_stanza_profile_digest: str | None = None
    bootstrap_v3_evidence_producer: BootstrapV3EvidenceProducerProtocol | None = None
    bootstrap_v3_interpreter: BootstrapV3GraphFreeInterpreter | None = None
    bootstrap_v3_proposal_transport: BootstrapV3ProposalTransport | None = None
    bootstrap_v3_stanza: BootstrapV3LinguisticLane | None = None
    bootstrap_v3_spacy: BootstrapV3LinguisticLane | None = None
    bootstrap_v3_predicate_event_detection: BootstrapV3PredicateLane | None = None
    bootstrap_v3_temporal_resolution: BootstrapV3TemporalLane | None = None
    bootstrap_v3_linguistic_request: Callable[[BootstrapSemanticProposalRequestV3, str], BootstrapLinguisticAnalysisRequestV3] | None = None
    bootstrap_v3_predicate_request: Callable[[BootstrapSemanticProposalRequestV3], BootstrapPredicateEventDetectionRequestV3] | None = None
    bootstrap_v3_temporal_request: Callable[[BootstrapSemanticProposalRequestV3], BootstrapTemporalResolutionRequestV3] | None = None
    authorization_is_current: Callable[[], bool] | None = None
    bootstrap_v3_resource_policy: VerifiedBootstrapV3ResourcePolicy | None = None
    nominal_capability: EnrolledNominalCapability | None = None
    nominal_overlay_rederiver: InstalledNominalOverlayRederiver | None = None
    nominal_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                       Mapping[str, NominalQualificationContext]] | None = None
    event_state_capability: EnrolledSourceEventCapability | None = None
    event_state_rederiver: InstalledEventStateRederiver | None = None
    event_state_rederiver_v2: InstalledEventStateRederiverV2 | None = None
    event_state_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                           tuple[SelectedSourceEventProposal, ...]] | None = None
    mention_capability: EnrolledSourceMentionCapability | None = None
    mention_rederiver: InstalledSourceMentionRederiver | None = None
    mention_material_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                       CurrentBootstrapV3Materialization] | None = None
    syntax_capability: EnrolledSourceSyntaxCapability | None = None
    syntax_rederiver: InstalledSourceSyntaxRederiver | None = None
    literal_date_lanes: SourceLiteralV3LaneSet | None = None
    literal_date_selection: SourceLiteralDateSelectionV1 | None = None
    literal_date_rederiver: InstalledSourceLiteralDateRederiver | None = None
    date_role_capability: EnrolledSourceLiteralDateRoleCapability | None = None
    date_role_rederiver: InstalledSourceLiteralDateRoleRederiverV2 | None = None
    date_role_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                         Mapping[str, SourceDateRoleContextV2]] | None = None
    clause_capability: EnrolledSourceClauseCapability | None = None
    clause_rederiver: InstalledSourceClauseRederiverV1 | None = None
    clause_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                      Mapping[str, SourceClauseContextV1]] | None = None
    event_fact_capability: EnrolledSourceEventCapability | None = None
    event_fact_rederiver: InstalledSourceEventFactRederiverV1 | None = None
    event_fact_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                          Mapping[str, SourceEventFactContextV1]] | None = None
    nominal_date_capability: EnrolledSourceNominalDateCapability | None = None
    nominal_date_rederiver: InstalledSourceNominalDateRederiverV1 | None = None
    nominal_date_context_provider: Callable[[PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4],
                                            Mapping[str, SourceNominalDateContextV1]] | None = None

    def build(self, *, atomic_store: SemanticIngestionAtomicStore) -> SourceNormalizationHostBundle:
        """Build the only concrete path from host authority to atomic reload."""
        if any(value is not None for value in (self.nominal_capability, self.nominal_overlay_rederiver,
                                                self.nominal_context_provider)):
            if (self.nominal_capability is None or self.nominal_overlay_rederiver is None
                    or self.nominal_context_provider is None):
                raise ValueError("selected nominal host composition is incomplete")
            atomic_store.bind_nominal_overlay_rederiver(self.nominal_overlay_rederiver)
        if any(value is not None for value in (self.event_state_capability, self.event_state_rederiver,
                                                self.event_state_context_provider)):
            if (self.event_state_capability is None or self.event_state_rederiver is None
                    or self.event_state_context_provider is None):
                raise ValueError("selected event state host composition is incomplete")
            atomic_store.bind_event_state_rederiver(self.event_state_rederiver)
        if self.event_state_rederiver_v2 is not None:
            if self.event_state_capability is None or self.mention_capability is None:
                raise ValueError("event V2 requires selected event and mention capabilities")
            atomic_store.bind_event_state_rederiver_v2(self.event_state_rederiver_v2)
        if any(value is not None for value in (self.mention_capability, self.mention_rederiver,
                                                self.mention_material_provider)):
            if (self.mention_capability is None or self.mention_rederiver is None
                    or self.mention_material_provider is None):
                raise ValueError("selected mention host composition is incomplete")
            atomic_store.bind_mention_rederiver(self.mention_rederiver)
        if (self.syntax_capability is None) != (self.syntax_rederiver is None):
            raise ValueError("selected source syntax host composition is incomplete")
        if self.syntax_rederiver is not None:
            if self.mention_capability is None or self.syntax_capability is None or self.syntax_capability.mentions is not self.mention_capability:
                raise ValueError("selected syntax requires its source-mention capability")
            atomic_store.bind_syntax_rederiver(self.syntax_rederiver)
        if any(value is not None for value in (self.literal_date_lanes, self.literal_date_selection,
                                                self.literal_date_rederiver)):
            if self.literal_date_lanes is None or self.literal_date_selection is None or self.literal_date_rederiver is None:
                raise ValueError("selected source date host composition is incomplete")
            self.literal_date_selection.verify_base(self.literal_date_lanes.selection.selection_digest)
            atomic_store.bind_literal_date_rederiver(self.literal_date_rederiver)
        if any(value is not None for value in (self.date_role_capability, self.date_role_rederiver,
                                                self.date_role_context_provider)):
            if (self.date_role_capability is None or self.date_role_rederiver is None
                    or self.date_role_context_provider is None or self.literal_date_selection is not None):
                raise ValueError("selected source date role host composition is incomplete or conflicts")
            if not self.date_role_capability.is_current() or not self.date_role_rederiver.is_current():
                raise ValueError("selected source date role capability is unavailable")
            atomic_store.bind_literal_date_rederiver(self.date_role_rederiver)
        if any(value is not None for value in (self.clause_capability, self.clause_rederiver, self.clause_context_provider)):
            if self.clause_capability is None or self.clause_rederiver is None or self.clause_context_provider is None:
                raise ValueError("selected source clause host composition is incomplete")
            if not self.clause_capability.is_current() or not self.clause_rederiver.is_current():
                raise ValueError("selected source clause capability is unavailable")
            atomic_store.bind_source_clause_rederiver(self.clause_rederiver)
        if any(value is not None for value in (self.event_fact_capability, self.event_fact_rederiver,
                                                self.event_fact_context_provider)):
            if self.event_fact_capability is None or self.event_fact_rederiver is None or self.event_fact_context_provider is None:
                raise ValueError("selected source event graph host composition is incomplete")
            if not self.event_fact_capability.is_current() or not self.event_fact_rederiver.is_current():
                raise ValueError("selected source event graph capability is unavailable")
            atomic_store.bind_source_event_fact_rederiver(self.event_fact_rederiver)
        if any(value is not None for value in (self.nominal_date_capability, self.nominal_date_rederiver,
                                                self.nominal_date_context_provider)):
            if self.nominal_date_capability is None or self.nominal_date_rederiver is None or self.nominal_date_context_provider is None:
                raise ValueError("selected source nominal date host composition is incomplete")
            if not self.nominal_date_capability.is_current() or not self.nominal_date_rederiver.is_current():
                raise ValueError("selected source nominal date capability is unavailable")
            atomic_store.bind_source_nominal_date_rederiver(self.nominal_date_rederiver)
        if self.luna_stanza_profile_digest is not None:
            if self.authorization_is_current is None or self.bootstrap_v3_recovery_producer is None:
                raise ValueError("Luna recovery requires current host authorization and its sealed producer")
            atomic_store.bind_luna_recovery_authority(
                profile_digest=self.luna_stanza_profile_digest, is_current=self.authorization_is_current,
            )
        # Authority issuers that derive publication coordinates must read the
        # exact live lease from the atomic owner; a fixture-shaped lease cannot
        # authorize a real generation CAS.
        bind_publication_lease = getattr(
            self.authority_provider, "bind_publication_lease_lookup", None
        )
        if bind_publication_lease is not None:
            bind_publication_lease(atomic_store.current_source_normalization_lease)
        bind_runtime_store = getattr(self.authority_provider, "bind_runtime_store", None)
        if bind_runtime_store is not None:
            bind_runtime_store(atomic_store)
        repository = AtomicStoreSourceNormalizationRepository(atomic_store=atomic_store)
        recovery_repository = AtomicStoreBootstrapRecoveryClaimRepository(atomic_store=atomic_store)
        trusted_time = InjectedSourceNormalizationTrustedTime(
            server_time=self.server_time, monotonic_tick=self.monotonic_tick
        )
        v3_proposal, v3_evidence, v3_interpreter = self._bootstrap_v3_components()
        return SourceNormalizationHostBundle(
            authority_provider=self.authority_provider,
            recovery_repository=recovery_repository,
            trusted_time=trusted_time,
            resolve_quote=self.resolve_quote,
            projection_quote_verifier=self.projection_quote_verifier,
            bootstrap_v3_resource_policy=self.bootstrap_v3_resource_policy,
            luna_stanza_profile_digest=self.luna_stanza_profile_digest,
            execution_owner=SourceNormalizationExecutionOwner(
                trusted_time=trusted_time,
                recovery_repository=recovery_repository,
                publisher=repository,
                bootstrap_v3_proposal_producer=v3_proposal,
                bootstrap_v3_recovery_producer=self.bootstrap_v3_recovery_producer,
                bootstrap_v3_evidence_producer=v3_evidence,
                bootstrap_v3_interpreter=v3_interpreter,
                authorization_is_current=self.authorization_is_current,
                nominal_capability=self.nominal_capability,
                nominal_context_provider=self.nominal_context_provider,
                event_state_capability=self.event_state_capability,
                event_state_context_provider=self.event_state_context_provider,
                mention_capability=self.mention_capability,
                mention_material_provider=self.mention_material_provider,
                syntax_capability=self.syntax_capability,
                literal_date_lanes=self.literal_date_lanes,
                literal_date_selection=self.literal_date_selection,
                date_role_capability=self.date_role_capability,
                date_role_context_provider=self.date_role_context_provider,
                clause_capability=self.clause_capability,
                clause_context_provider=self.clause_context_provider,
                event_fact_capability=self.event_fact_capability,
                event_fact_context_provider=self.event_fact_context_provider,
                nominal_date_capability=self.nominal_date_capability,
                nominal_date_context_provider=self.nominal_date_context_provider,
            ),
        )


    def _bootstrap_v3_components(
        self,
    ) -> tuple[BootstrapV3ProposalProducer | None, BootstrapV3EvidenceProducerProtocol | None, BootstrapV3GraphFreeInterpreter | None]:
        """Compose all V3 leaves together or leave the V3 branch fail-closed."""
        explicit = (
            self.bootstrap_v3_proposal_producer,
            self.bootstrap_v3_evidence_producer,
            self.bootstrap_v3_interpreter,
        )
        if any(value is not None for value in explicit):
            if not all(value is not None for value in explicit):
                raise ValueError("bootstrap V3 host components must be complete")
            return explicit  # type: ignore[return-value]
        leaves = (
            self.bootstrap_v3_proposal_transport, self.bootstrap_v3_stanza, self.bootstrap_v3_spacy,
            self.bootstrap_v3_predicate_event_detection, self.bootstrap_v3_temporal_resolution,
            self.bootstrap_v3_linguistic_request, self.bootstrap_v3_predicate_request,
            self.bootstrap_v3_temporal_request,
        )
        if not any(value is not None for value in leaves):
            return None, None, None
        if not all(value is not None for value in leaves):
            raise ValueError("bootstrap V3 host leaves must be complete")
        return (
            SealedBootstrapV3ProposalProducer(
                transport=self.bootstrap_v3_proposal_transport,
                resolve_quote=self.resolve_quote,
                projection_quote_verifier=self.projection_quote_verifier,
            ),
            ConfiguredBootstrapV3EvidenceProducer(
                producer=BootstrapV3EvidenceProducer(
                    stanza=self.bootstrap_v3_stanza, spacy=self.bootstrap_v3_spacy,
                    predicate_event_detection=self.bootstrap_v3_predicate_event_detection,
                    temporal_resolution=self.bootstrap_v3_temporal_resolution,
                ),
                linguistic_request=self.bootstrap_v3_linguistic_request,
                predicate_request=self.bootstrap_v3_predicate_request,
                temporal_request=self.bootstrap_v3_temporal_request,
            ),
            BootstrapV3GraphFreeInterpreter(),
        )


__all__ = ["SourceNormalizationHostBundle", "SourceNormalizationHostBundleBuilder"]
