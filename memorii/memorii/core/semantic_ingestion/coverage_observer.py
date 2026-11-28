"""Provider-neutral execution boundary for ontology coverage observation."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import (
    MemoryPlaneRevisionConflictError,
    RecordAbsentPrecondition,
)
from memorii.core.semantic_ingestion.catalog_authority import CatalogAuthorityCoordinate
from memorii.core.semantic_ingestion.coverage_observation import (
    CoverageObservation,
    CoverageObservationRepository,
    CoverageObservationStatus,
    CoverageSemanticOutcome,
    CoverageSourceSpan,
    DiscoveryProcessingState,
    ObserverBindingIdentity,
    bind_pending_coverage_observation,
    classify_coverage_observation,
    fail_coverage_observation,
    retry_coverage_observation,
    same_coverage_observation_identity,
    start_coverage_observation,
)
from memorii.core.semantic_ingestion.coverage_recurrence import (
    CoverageEvidenceIdentity,
    CoverageGapSignature,
    CoverageRecurrenceGroup,
    CoverageRecurrenceRepository,
    VerifiedCoverageGap,
    VerifiedCoverageGapRepository,
    build_coverage_recurrence_group,
    independent_coverage_gaps,
    recurrence_group_id,
    recurrence_owner_scope_digest,
)
from memorii.core.semantic_ingestion.coverage_validation import (
    LOCAL_DIRECT_OBSERVER_BINDING,
    CoreCoverageGapValidator,
    direct_relation_grounding,
)
from memorii.domain.enums import (
    CommitStatus,
    MemoryDomain,
    MemoryRecordVisibility,
    TemporalValidityStatus,
)


def _digest(domain: bytes, value: object) -> str:
    payload = json.dumps(
        value,
        default=str,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return sha256(domain + b"\0" + payload).hexdigest()


class OntologyObservationRequest(BaseModel):
    observation_id: str = Field(min_length=1)
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_text: str = Field(min_length=1, max_length=1_000_000)
    catalog_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(
        cls, *, observation: CoverageObservation, source_text: str
    ) -> OntologyObservationRequest:
        body = {
            "observation_id": observation.observation_id,
            "observation_digest": observation.observation_digest,
            "source_text": source_text,
            "catalog_digest": observation.catalog_digest,
        }
        return cls(
            **body,
            request_digest=_digest(
                b"memorii.learned-ontology.observation-request.v1", body
            ),
        )

    @model_validator(mode="after")
    def validate_digest(self) -> OntologyObservationRequest:
        body = self.model_dump(mode="json", exclude={"request_digest"})
        if self.request_digest != _digest(
            b"memorii.learned-ontology.observation-request.v1", body
        ):
            raise ValueError("ontology observation request digest mismatch")
        return self


class OntologyObservationResult(BaseModel):
    semantic_outcome: CoverageSemanticOutcome
    source_span: CoverageSourceSpan | None = None
    source_quote: str | None = Field(default=None, max_length=16_384)
    signature: CoverageGapSignature | None = None
    result_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(
        cls,
        *,
        semantic_outcome: CoverageSemanticOutcome,
        source_span: CoverageSourceSpan | None = None,
        source_quote: str | None = None,
        signature: CoverageGapSignature | None = None,
    ) -> OntologyObservationResult:
        body = {
            "semantic_outcome": semantic_outcome,
            "source_span": source_span,
            "source_quote": source_quote,
            "signature": signature,
        }
        draft = cls.model_construct(**body, result_digest="0" * 64)
        return cls(
            **body,
            result_digest=_digest(
                b"memorii.learned-ontology.observation-result.v1",
                draft.model_dump(mode="json", exclude={"result_digest"}),
            ),
        )

    @model_validator(mode="after")
    def validate_result(self) -> OntologyObservationResult:
        is_gap = self.semantic_outcome in {
            CoverageSemanticOutcome.UNSUPPORTED_RELATION,
            CoverageSemanticOutcome.UNSUPPORTED_ENTITY_TYPE,
        }
        if is_gap != (
            self.source_span is not None
            and self.source_quote is not None
            and self.signature is not None
        ):
            raise ValueError("ontology observer gap result shape is invalid")
        if self.signature is not None and (
            self.signature.kind != self.semantic_outcome.value
        ):
            raise ValueError("ontology observer signature kind is mismatched")
        if self.semantic_outcome in {
            CoverageSemanticOutcome.NOT_EVALUATED,
            CoverageSemanticOutcome.INELIGIBLE,
        }:
            raise ValueError("ontology observer returned a non-classification")
        body = self.model_dump(mode="json", exclude={"result_digest"})
        if self.result_digest != _digest(
            b"memorii.learned-ontology.observation-result.v1", body
        ):
            raise ValueError("ontology observation result digest mismatch")
        return self


class OntologyObserverCapability(Protocol):
    @property
    def binding(self) -> ObserverBindingIdentity: ...

    def observe(
        self, request: OntologyObservationRequest
    ) -> object: ...


class OntologyObserverUnavailableError(OSError):
    """The configured observer transport cannot complete this attempt."""


class LocalDirectRelationObserver:
    """The shipped bounded no-key discovery capability."""

    binding = LOCAL_DIRECT_OBSERVER_BINDING

    def observe(self, request: OntologyObservationRequest) -> OntologyObservationResult:
        grounded = direct_relation_grounding(request.source_text)
        if grounded is None:
            return OntologyObservationResult.create(semantic_outcome=CoverageSemanticOutcome.UNCERTAIN)
        span, signature = grounded
        return OntologyObservationResult.create(
            semantic_outcome=CoverageSemanticOutcome.UNSUPPORTED_RELATION,
            source_span=span,
            source_quote=request.source_text[span.start:span.end],
            signature=signature,
        )


class EligibleRecurrenceCandidateAdmitter(Protocol):
    """Host-bound owner for moving an eligible group into inert candidate state."""

    def admit_recurrence_for_observation(
        self, *, group_id: str, principal_id: str, agent_id: str
    ) -> object: ...


class DurableOntologyObservationResult(BaseModel):
    record_id: str = Field(min_length=1)
    observation_id: str = Field(min_length=1)
    running_observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    result: OntologyObservationResult
    record_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(
        cls,
        *,
        observation: CoverageObservation,
        result: OntologyObservationResult,
    ) -> DurableOntologyObservationResult:
        if observation.processing_state != DiscoveryProcessingState.RUNNING:
            raise ValueError("observer result requires a running observation")
        body = {
            "observation_id": observation.observation_id,
            "running_observation_digest": observation.observation_digest,
            "result": result,
        }
        digest = _digest(
            b"memorii.learned-ontology.durable-observation-result.v1",
            {
                **body,
                "result": result.model_dump(mode="json"),
            },
        )
        return cls(
            record_id=f"ontology-observer-result:v1:{digest}",
            record_digest=digest,
            **body,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> DurableOntologyObservationResult:
        expected = _digest(
            b"memorii.learned-ontology.durable-observation-result.v1",
            {
                "observation_id": self.observation_id,
                "running_observation_digest": self.running_observation_digest,
                "result": self.result.model_dump(mode="json"),
            },
        )
        if self.record_digest != expected or self.record_id != (
            f"ontology-observer-result:v1:{expected}"
        ):
            raise ValueError("durable observer result identity mismatch")
        return self


class OntologyObservationResultRepository:
    _KIND = "learned_ontology_observer_result_v1"

    def __init__(self, memory_plane: MemoryPlaneService) -> None:
        self._plane = memory_plane

    def load_for_observation(
        self, observation_id: str
    ) -> DurableOntologyObservationResult | None:
        matches: list[DurableOntologyObservationResult] = []
        for record in self._plane.list_records(source_kind=self._KIND):
            try:
                result = DurableOntologyObservationResult.model_validate(
                    record.content["result"]
                )
            except (KeyError, TypeError, ValueError):
                continue
            if result.observation_id == observation_id:
                matches.append(result)
        if len(matches) > 1:
            raise ValueError("observation has multiple durable observer results")
        return matches[0] if matches else None

    def create(
        self,
        result: DurableOntologyObservationResult,
        *,
        observed_at: datetime,
    ) -> DurableOntologyObservationResult:
        record = CanonicalMemoryRecord(
            memory_id=result.record_id,
            domain=MemoryDomain.EXECUTION,
            text=result.result.semantic_outcome.value,
            content={"kind": self._KIND, "result": result.model_dump(mode="json")},
            status=CommitStatus.COMMITTED,
            validity_status=TemporalValidityStatus.ACTIVE,
            source_kind=self._KIND,
            timestamp=observed_at,
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        )
        try:
            self._plane.conditionally_write_records(
                (record,),
                preconditions=(RecordAbsentPrecondition(memory_id=result.record_id),),
            )
        except MemoryPlaneRevisionConflictError:
            existing = self.load_for_observation(result.observation_id)
            if existing == result:
                return result
            raise
        return result


class CoverageObserverRunResult(BaseModel):
    observation: CoverageObservation
    recurrence_group: CoverageRecurrenceGroup | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)


class CoverageDiscoveryGroup(BaseModel):
    group_id: str
    catalog_scope: CatalogAuthorityCoordinate
    catalog_digest: str
    signature: CoverageGapSignature
    independent_lineage_count: int
    distinct_session_count: int
    proposal_eligible: bool

    model_config = ConfigDict(extra="forbid", frozen=True)


class DiscoveryObservationStatus(BaseModel):
    observation_id: str
    processing_state: DiscoveryProcessingState
    semantic_outcome: CoverageSemanticOutcome
    attempt_count: int
    catalog_scope: CatalogAuthorityCoordinate
    catalog_digest: str
    exclusion_reason: Literal[
        "no_capability", "observer_unavailable", "uncertain", "already_covered", "duplicate_lineage"
    ] | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)


class CoverageDiscoveryStatus(BaseModel):
    status: Literal["ok", "unavailable"]
    observations: tuple[DiscoveryObservationStatus, ...] = ()
    groups: tuple[CoverageDiscoveryGroup, ...] = ()

    model_config = ConfigDict(extra="forbid", frozen=True)


def project_coverage_discovery(
    records: tuple[CanonicalMemoryRecord, ...], *, observations: tuple[CoverageObservation, ...],
    identities: dict[str, CoverageEvidenceIdentity],
) -> CoverageDiscoveryStatus:
    visible = {item.observation_id: item for item in observations if item.observation_id in identities}
    bound_coordinates = {
        (item.source_id, item.source_digest, item.catalog_scope, item.catalog_digest)
        for item in visible.values() if item.observer_binding is not None
    }
    grouped: dict[str, list[VerifiedCoverageGap]] = {}
    grouping_scopes: dict[str, str] = {}
    for record in records:
        gap = VerifiedCoverageGapRepository.from_record(record)
        if gap is None or (observation := visible.get(gap.observation_id)) is None:
            continue
        if (
            observation.processing_state is not DiscoveryProcessingState.CLASSIFIED
            or observation.semantic_outcome.value != gap.signature.kind or observation.source_span is None
        ):
            continue
        if gap != VerifiedCoverageGap.from_observation(observation, signature=gap.signature):
            continue
        scope_digest = recurrence_owner_scope_digest(principal_id=observation.principal_id, agent_id=observation.agent_id)
        group_id = recurrence_group_id(
            catalog_scope=gap.catalog_scope, catalog_digest=gap.catalog_digest,
            source_scope_digest=scope_digest, signature=gap.signature,
        )
        grouped.setdefault(group_id, []).append(gap)
        grouping_scopes[group_id] = scope_digest
    groups: list[CoverageDiscoveryGroup] = []
    duplicates: set[str] = set()
    accepted: set[str] = set()
    for group_id, gaps in sorted(grouped.items()):
        independent = independent_coverage_gaps(tuple(gaps), identities=identities)
        members = {gap.observation_id for gap in independent}
        accepted.update(members)
        duplicates.update(gap.observation_id for gap in gaps if gap.observation_id not in members)
        if independent:
            group = build_coverage_recurrence_group(independent, recurrence_scope_digest=grouping_scopes[group_id])
            groups.append(CoverageDiscoveryGroup.model_validate(group.model_dump(include=set(CoverageDiscoveryGroup.model_fields))))
    statuses: list[DiscoveryObservationStatus] = []
    for observation in sorted(visible.values(), key=lambda item: (item.observed_at, item.observation_id)):
        coord = (observation.source_id, observation.source_digest, observation.catalog_scope, observation.catalog_digest)
        reason = None
        if observation.processing_state is DiscoveryProcessingState.PENDING_NO_CAPABILITY:
            if coord in bound_coordinates:
                continue
            reason = "no_capability"
        elif observation.processing_state is DiscoveryProcessingState.UNAVAILABLE:
            reason = "observer_unavailable"
        elif observation.processing_state is DiscoveryProcessingState.INELIGIBLE:
            reason = "duplicate_lineage" if identities[observation.observation_id].independently_verified_origin else "uncertain"
        elif observation.observation_id in duplicates:
            reason = "duplicate_lineage"
        elif observation.semantic_outcome is CoverageSemanticOutcome.COVERED:
            reason = "already_covered"
        elif observation.processing_state is DiscoveryProcessingState.CLASSIFIED and observation.observation_id not in accepted:
            reason = "uncertain"
        value = CoverageObservationStatus.from_observation(observation).model_dump(exclude={"downstream_failure_signature"})
        statuses.append(DiscoveryObservationStatus.model_validate({**value, "exclusion_reason": reason}))
    return CoverageDiscoveryStatus(status="ok", observations=tuple(statuses), groups=tuple(groups))


class CoverageObserverRunner:
    """Validate one authorized observer result and update inert recurrence state."""

    def __init__(
        self,
        *,
        observation_repository: CoverageObservationRepository,
        gap_repository: VerifiedCoverageGapRepository,
        recurrence_repository: CoverageRecurrenceRepository,
        result_repository: OntologyObservationResultRepository,
        capability: OntologyObserverCapability,
        gap_validator: CoreCoverageGapValidator,
        candidate_admitter: EligibleRecurrenceCandidateAdmitter | None = None,
    ) -> None:
        self._observations = observation_repository
        self._gaps = gap_repository
        self._recurrence = recurrence_repository
        self._results = result_repository
        self._capability = capability
        self._gap_validator = gap_validator
        self._candidate_admitter = candidate_admitter
        self._visible_evidence: Callable[
            [tuple[CoverageObservation, ...]], dict[str, CoverageEvidenceIdentity]
        ] | None = None

    def set_visible_evidence_validator(
        self, validator: Callable[[tuple[CoverageObservation, ...]], dict[str, CoverageEvidenceIdentity]],
    ) -> None:
        self._visible_evidence = validator

    def set_candidate_admitter(
        self, candidate_admitter: EligibleRecurrenceCandidateAdmitter | None,
    ) -> None:
        self._candidate_admitter = candidate_admitter

    @property
    def binding(self) -> ObserverBindingIdentity:
        return self._capability.binding

    def run(
        self, *, observation: CoverageObservation, source_text: str
    ) -> CoverageObserverRunResult:
        if observation.observer_binding != self._capability.binding:
            raise ValueError("ontology observer binding is not authorized")
        persisted = self._observations.load(observation.observation_id)
        if persisted != observation:
            if persisted is not None and same_coverage_observation_identity(observation, persisted):
                return CoverageObserverRunResult(observation=persisted)
            raise ValueError("ontology observation is not the persisted head")
        head = observation
        try:
            if head.processing_state == DiscoveryProcessingState.UNAVAILABLE:
                queued = retry_coverage_observation(head)
                self._observations.replace(queued, previous=head)
                head = queued
            if head.processing_state == DiscoveryProcessingState.QUEUED:
                running = start_coverage_observation(head)
                self._observations.replace(running, previous=head)
                head = running
        except MemoryPlaneRevisionConflictError:
            winner = self._observations.load(head.observation_id)
            if winner is None or winner == head or not same_coverage_observation_identity(head, winner):
                raise
            return CoverageObserverRunResult(observation=winner)
        durable_result = self._results.load_for_observation(head.observation_id)
        if durable_result is None:
            if head.processing_state != DiscoveryProcessingState.RUNNING:
                return CoverageObserverRunResult(observation=head)
            request = OntologyObservationRequest.create(
                observation=head, source_text=source_text
            )
            try:
                raw_result = self._capability.observe(request)
            except OSError as exc:
                unavailable = fail_coverage_observation(
                    head,
                    failure_signature=_digest(
                        b"memorii.learned-ontology.observer-unavailable.v1",
                        type(exc).__name__,
                    ),
                )
                self._observations.replace(unavailable, previous=head)
                return CoverageObserverRunResult(observation=unavailable)
            result = self._validated_result(
                raw_result, observation=head, source_text=source_text
            )
            durable_result = self._results.create(
                DurableOntologyObservationResult.create(
                    observation=head,
                    result=result,
                ),
                observed_at=head.observed_at,
            )
        result = durable_result.result
        if head.processing_state == DiscoveryProcessingState.RUNNING:
            classified = classify_coverage_observation(
                head,
                semantic_outcome=result.semantic_outcome,
                source_span=result.source_span,
            )
            self._observations.replace(classified, previous=head)
            head = classified
        elif head.processing_state != DiscoveryProcessingState.CLASSIFIED:
            return CoverageObserverRunResult(observation=head)
        if result.signature is None:
            return CoverageObserverRunResult(observation=head)
        gap = VerifiedCoverageGap.from_observation(
            head, signature=result.signature
        )
        self._gaps.create(gap)
        grouping_scope = recurrence_owner_scope_digest(
            principal_id=head.principal_id,
            agent_id=head.agent_id,
        )
        gaps = self._gaps.for_group(
            catalog_scope=gap.catalog_scope,
            catalog_digest=gap.catalog_digest,
            recurrence_scope_digest=grouping_scope,
            signature=gap.signature,
        )
        if self._visible_evidence is not None:
            observations = tuple(
                item for entry in gaps if (item := self._observations.load(entry.observation_id)) is not None
                and entry.observation_digest == item.observation_digest
            )
            gaps = independent_coverage_gaps(gaps, identities=self._visible_evidence(observations))
            if not gaps:
                return CoverageObserverRunResult(observation=head)
        group = build_coverage_recurrence_group(
            gaps,
            recurrence_scope_digest=grouping_scope,
        )
        previous = self._recurrence.load(group.group_id)
        if previous != group:
            self._recurrence.write(group, previous=previous)
        if group.proposal_eligible and self._candidate_admitter is not None and head.agent_id is not None:
            self._candidate_admitter.admit_recurrence_for_observation(
                group_id=group.group_id,
                principal_id=head.principal_id,
                agent_id=head.agent_id,
            )
        return CoverageObserverRunResult(
            observation=head,
            recurrence_group=group,
        )

    def recover_interrupted(
        self, *, source_loader: Callable[[CoverageObservation], str | None],
        can_bind_pending: Callable[[CoverageObservation], bool] | None = None,
    ) -> tuple[CoverageObserverRunResult, ...]:
        results: list[CoverageObserverRunResult] = []
        visited: set[str] = set()
        for observation in self._observations.all():
            if observation.processing_state is DiscoveryProcessingState.INELIGIBLE:
                continue
            if observation.observer_binding != self.binding and not (
                observation.processing_state is DiscoveryProcessingState.PENDING_NO_CAPABILITY
                and can_bind_pending is not None and can_bind_pending(observation)
            ):
                continue
            source_text = source_loader(observation)
            if source_text is None:
                continue
            head = observation
            if head.observer_binding is None:
                head = self._observations.create(bind_pending_coverage_observation(head, binding=self.binding))
            if head.observation_id in visited:
                continue
            visited.add(head.observation_id)
            if (
                head.processing_state == DiscoveryProcessingState.RUNNING
                and self._results.load_for_observation(head.observation_id) is None
            ):
                queued = retry_coverage_observation(
                    fail_coverage_observation(
                        head,
                        failure_signature="interrupted_observer_attempt",
                    )
                )
                self._observations.replace(queued, previous=head)
                head = queued
            if head.processing_state in {
                DiscoveryProcessingState.QUEUED,
                DiscoveryProcessingState.RUNNING,
                DiscoveryProcessingState.CLASSIFIED,
                DiscoveryProcessingState.UNAVAILABLE,
            }:
                results.append(self.run(observation=head, source_text=source_text))
        return tuple(results)

    def _validated_result(
        self,
        raw_result: object,
        *,
        observation: CoverageObservation,
        source_text: str,
    ) -> OntologyObservationResult:
        try:
            result = OntologyObservationResult.model_validate(raw_result)
        except (TypeError, ValueError):
            return OntologyObservationResult.create(
                semantic_outcome=CoverageSemanticOutcome.UNCERTAIN
            )
        if observation.observer_binding == LOCAL_DIRECT_OBSERVER_BINDING:
            grounded = direct_relation_grounding(source_text)
            if grounded is None or grounded != (result.source_span, result.signature):
                return OntologyObservationResult.create(semantic_outcome=CoverageSemanticOutcome.UNCERTAIN)
            if self._gap_validator.covers(observation=observation, signature=grounded[1]):
                return OntologyObservationResult.create(semantic_outcome=CoverageSemanticOutcome.COVERED)
        if result.source_span is None:
            return result
        if (
            result.source_span.end > len(source_text)
            or source_text[result.source_span.start : result.source_span.end]
            != result.source_quote
            or result.signature is None
            or not self._gap_validator.validates(
                observation=observation,
                signature=result.signature,
            )
        ):
            return OntologyObservationResult.create(
                semantic_outcome=CoverageSemanticOutcome.UNCERTAIN
            )
        return result


__all__ = [
    "CoverageObserverRunResult",
    "CoverageObserverRunner",
    "DurableOntologyObservationResult",
    "OntologyObservationRequest",
    "OntologyObservationResult",
    "OntologyObserverCapability",
    "OntologyObserverUnavailableError",
    "OntologyObservationResultRepository",
]
