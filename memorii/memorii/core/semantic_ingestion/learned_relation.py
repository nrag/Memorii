"""A closed, agent-local learned relation journey.

The first runnable extension is intentionally small: ``mentors(Person, Person)``.
It proves that discovery remains inert until an owner selects a version, and that
selection asks the ordinary semantic writer to replay retained sources instead of
writing graph facts as a catalog side effect.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING, Literal, Protocol

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import (
    MemoryPlaneRevisionConflictError,
    RecordAbsentPrecondition,
    RecordDigestPrecondition,
    record_digest,
)
from memorii.core.semantic_ingestion.catalog_authority import (
    AgentLocalCatalogAuthorityScope,
    AuthenticatedPrincipalAgent,
    CatalogAuthorityError,
    CatalogAuthorityScope,
    catalog_selection_pointer_memory_id,
    catalog_version_memory_id,
)
from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.coverage_observation import CoverageObservationRepository, CoverageSourceSpan
from memorii.core.semantic_ingestion.coverage_recurrence import (
    CoverageGapSignature,
    CoverageRecurrenceRepository,
    RelationGapSignature,
    VerifiedCoverageGapRepository,
    recurrence_owner_scope_digest,
)
from memorii.core.semantic_ingestion.learned_entity_subtype import (
    EntitySubtypeDeclaration,
    LearnedEntitySubtypeAuthoringRequest,
    subtype_registry_digest,
)
from memorii.core.semantic_ingestion.learned_relation_registry import (
    JOB_SHADOWING_WITHHELD_PAIRS,
    LEARNED_RELATIONS,
    LearnedRelationId,
    RegisteredLearnedRelation,
    direct_learned_relation_roles,
    is_withheld_job_shadowing_pair,
    registered_learned_relation,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.memory_evolution.writer_admission import CatalogBundleLocator
    from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityView

_DIGEST = r"^[0-9a-f]{64}$"
_RELATION_ID = "mentors"


def learned_overlay_relation_ids(relation_id: LearnedRelationId = "mentors") -> tuple[str, ...]:
    """Return the complete parent catalog plus the learned relation."""
    from memorii.core.semantic_ingestion.default_catalog_corpus import (
        EXPECTED_DEFAULT_RELATION_IDS,
    )

    return tuple(sorted({
        *EXPECTED_DEFAULT_RELATION_IDS,
        "project_deadline",
        "project_owner",
        "project_status",
        relation_id,
    }))


def learned_overlay_relation(relation_ids: tuple[str, ...]) -> RegisteredLearnedRelation | None:
    return next((relation for relation in LEARNED_RELATIONS if relation_ids == learned_overlay_relation_ids(relation.relation_id)), None)
_KIND_PROPOSAL = "learned_ontology_change_proposal_v1"
_KIND_VERSION = "learned_ontology_catalog_version_v1"
_KIND_POINTER = "learned_ontology_catalog_pointer_v1"
_KIND_ATTEMPT = "learned_ontology_activation_attempt_v1"
_KIND_REPLAY = "learned_ontology_replay_operation_v1"
_EVALUATION_DECISION_STATES = ("awaiting_decision", "approved_for_activation", "active", "rejected", "activation_conflict")


def _digest(domain: bytes, value: object) -> str:
    def encode(item: object) -> object:
        if isinstance(item, BaseModel):
            return item.model_dump(mode="json")
        return str(item)

    payload = json.dumps(value, default=encode, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return sha256(domain + b"\0" + payload).hexdigest()


class LearnedRelationError(ValueError):
    """The closed learned-relation protocol rejected a request."""


class _ProposalLifecycleConflict(LearnedRelationError):
    """The durable proposal no longer matches the transition predecessor."""


class CatalogManagementUnavailable(LearnedRelationError):
    """The installed catalog management grant is absent or has changed."""


def validate_mentors_tool_proposal(proposal: object, *, arguments: dict[str, object]) -> None:
    validate_learned_relation_tool_proposal(proposal, arguments=arguments, relation=LEARNED_RELATIONS[0])


def validate_learned_relation_tool_proposal(
    proposal: object, *, arguments: dict[str, object], relation: RegisteredLearnedRelation,
) -> None:
    """Validate the one activated agent-local relation before normal writing.

    This is deliberately a relation grammar, not a second writer.  The
    selected catalog remains the authority which makes this grammar reachable.
    """
    from memorii.core.semantic_ingestion.contracts import ProviderEntityObject, ProviderSemanticProposal

    if not isinstance(proposal, ProviderSemanticProposal) or (
        proposal.abstained or len(proposal.facts) != 1 or proposal.corrections
        or proposal.retractions or proposal.action_states or proposal.identity_operations
    ):
        raise ValueError("mentors proposal is outside the fact-only grammar")
    fact = proposal.facts[0]
    if (
        fact.predicate_id != relation.relation_id
        or not isinstance(fact.object, ProviderEntityObject)
        or fact.predicate_anchor_quote != relation.anchor
        or fact.polarity != "positive"
        or fact.commitment != "asserted"
        or fact.attributed_to_entity_ref is not None
        or fact.temporal_qualifier_quotes
        or fact.assertion_quote != arguments.get("source_quote")
    ):
        raise ValueError("mentors proposal relation shape is invalid")
    mentions = {mention.local_id: mention for mention in proposal.mentions}
    subject = mentions.get(fact.subject_entity_ref)
    object_mention = mentions.get(fact.object.entity_ref)
    if (
        len(mentions) != 2 or subject is None or object_mention is None
        or subject.proposed_type != "Person" or object_mention.proposed_type != "Person"
        or subject.local_id == object_mention.local_id
        or subject.mention_quote != arguments.get("subject_quote")
        or object_mention.mention_quote != arguments.get("object_quote")
        or subject.mention_context_quote != fact.assertion_quote
        or object_mention.mention_context_quote != fact.assertion_quote
    ):
        raise ValueError("mentors proposal must ground two distinct people")
    quote = fact.assertion_quote
    if not isinstance(quote, str) or quote != (
        f"{subject.mention_quote} {relation.anchor} {object_mention.mention_quote}."
    ):
        raise ValueError("learned assertion is not a direct relation")
    if relation.relation_id == "job_shadows" and direct_learned_relation_roles(quote, relation=relation) != (
        subject.mention_quote, object_mention.mention_quote
    ):
        raise ValueError("job shadowing assertion does not ground distinct ordered roles")


AgentLocalCatalogScope = AgentLocalCatalogAuthorityScope


class RelationDeclaration(BaseModel):
    relation_id: LearnedRelationId = "mentors"
    subject_type: Literal["Person"] = "Person"
    object_type: Literal["Person"] = "Person"
    cardinality: Literal["multi"] = "multi"
    evidence_rule_id: Literal["direct_assertion"] = "direct_assertion"
    description: str = Field(min_length=1, max_length=4096)

    model_config = ConfigDict(extra="forbid", frozen=True)


class LearnedRelationAuthoringRequest(BaseModel):
    """Owner input for one closed edit grounded in an existing retained span."""

    parent_version_digest: str = Field(pattern=_DIGEST)
    relation: RelationDeclaration
    source_id: str = Field(min_length=1, max_length=256)
    source_span: CoverageSourceSpan

    model_config = ConfigDict(extra="forbid", frozen=True)


class OntologyEvidenceReference(BaseModel):
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=_DIGEST)
    origin_lineage_digest: str = Field(pattern=_DIGEST)
    source_scope_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)


class PairedEvaluation(BaseModel):
    """Frozen parent/candidate outcomes. Missing mandatory cases stay inert."""

    schema_version: Literal[1] = 1
    binding_digest: str = Field(pattern=_DIGEST)
    targeted_positive_count: int = Field(ge=0)
    targeted_positive_committed_and_read: int = Field(ge=0)
    parent_regressions: int = Field(ge=0)
    unsupported_or_misleading_failures: int = Field(ge=0)
    scope_or_provenance_failures: int = Field(ge=0)
    available: bool
    # These values make an evaluated proposal independently auditable.  In
    # particular, a caller cannot replace a fixed corpus with an aggregate
    # success count after the candidate was persisted.
    corpus_digest: str = Field(default="0" * 64, pattern=_DIGEST)
    budget_digest: str = Field(default="0" * 64, pattern=_DIGEST)
    case_outcomes: tuple[PairedEvaluationCaseOutcome, ...] = ()
    evaluation_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(cls, **body: object) -> PairedEvaluation:
        canonical = {
            "schema_version": 1,
            "corpus_digest": "0" * 64,
            "budget_digest": "0" * 64,
            "case_outcomes": (),
            **body,
        }
        digest = _digest(b"memorii.learned-ontology.paired-evaluation.v1", canonical)
        return cls(**canonical, evaluation_digest=digest)

    @model_validator(mode="after")
    def validate_digest(self) -> PairedEvaluation:
        body = self.model_dump(mode="json", exclude={"evaluation_digest"})
        if self.evaluation_digest != _digest(
            b"memorii.learned-ontology.paired-evaluation.v1", body
        ):
            raise ValueError("paired evaluation digest is invalid")
        return self

    @property
    def passes(self) -> bool:
        return (
            self.available
            and self.targeted_positive_count >= 2
            and self.targeted_positive_committed_and_read >= 2
            and self.parent_regressions == 0
            and self.unsupported_or_misleading_failures == 0
            and self.scope_or_provenance_failures == 0
        )


class PairedEvaluationCaseOutcome(BaseModel):
    """One immutable parent/candidate execution result from a frozen corpus."""

    case_id: str = Field(min_length=1, max_length=128)
    expected: Literal["candidate_commit_and_read", "deny_or_abstain"]
    parent_status: Literal["committed", "read", "denied", "abstained", "unavailable"]
    candidate_status: Literal["committed", "read", "denied", "abstained", "unavailable"]
    candidate_read_status: Literal["read", "denied", "abstained", "unavailable"]
    binding_digest: str = Field(pattern=_DIGEST)
    corpus_digest: str = Field(pattern=_DIGEST)
    budget_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)


class CatalogRebaseOrigin(BaseModel):
    """Exact selected legacy overlay being replaced by a newly evaluated edit."""

    legacy_version_digest: str = Field(pattern=_DIGEST)
    expected_pointer_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)


ProposalLifecycle = Literal[
    "draft", "validating", "validated", "evaluating", "evaluation_unavailable", "evaluated",
    "awaiting_decision", "approved_for_activation", "active", "rejected", "activation_conflict",
]


class OntologyChangeProposal(BaseModel):
    schema_version: Literal[1, 2, 3] = 1
    proposal_id: str = Field(pattern=r"^ocp_[0-9a-f]{64}$")
    catalog_scope: AgentLocalCatalogScope
    parent_catalog_digest: str = Field(pattern=_DIGEST)
    operation: Literal["add_relation", "add_entity_type"] = "add_relation"
    relation: RelationDeclaration | None = None
    entity_type: EntitySubtypeDeclaration | None = None
    evidence: tuple[OntologyEvidenceReference, ...] = Field(min_length=1, max_length=8)
    lifecycle: ProposalLifecycle = "draft"
    evaluation: PairedEvaluation | None = None
    rebase: CatalogRebaseOrigin | None = None
    proposal_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(
        cls, *, catalog_scope: AgentLocalCatalogScope, parent_catalog_digest: str,
        relation: RelationDeclaration, evidence: tuple[OntologyEvidenceReference, ...],
        rebase: CatalogRebaseOrigin | None = None,
    ) -> OntologyChangeProposal:
        canonical_evidence = tuple(sorted(evidence, key=lambda item: item.source_id))
        if len({item.source_id for item in canonical_evidence}) != len(canonical_evidence):
            raise LearnedRelationError("proposal evidence sources must be unique")
        body = cls._relation_identity(catalog_scope, parent_catalog_digest, relation)
        if rebase is not None:
            body["schema_version"] = 2
            body["rebase"] = rebase.model_dump(mode="json")
        domain = (b"memorii.learned-ontology.change-proposal.v1" if rebase is None
                  else b"memorii.learned-ontology.rebase-proposal.v2")
        proposal_digest = _digest(
            domain, body,
        )
        return cls.model_validate({
            **body, "evidence": canonical_evidence, "proposal_id": f"ocp_{proposal_digest}",
            "proposal_digest": proposal_digest,
        })

    @classmethod
    def create_subtype(
        cls, *, catalog_scope: AgentLocalCatalogScope, parent_catalog_digest: str,
        entity_type: EntitySubtypeDeclaration, evidence: tuple[OntologyEvidenceReference, ...],
    ) -> OntologyChangeProposal:
        body = {
            "schema_version": 3, "catalog_scope": catalog_scope.model_dump(mode="json"),
            "parent_catalog_digest": parent_catalog_digest, "operation": "add_entity_type",
            "entity_type": entity_type.model_dump(mode="json"),
        }
        digest = _digest(b"memorii.learned-ontology.subtype-proposal.v3", body)
        return cls.model_validate({
            **body, "evidence": tuple(sorted(evidence, key=lambda item: item.source_id)),
            "proposal_id": f"ocp_{digest}", "proposal_digest": digest,
        })

    def require_relation(self) -> RelationDeclaration:
        if self.relation is None:
            raise LearnedRelationError("candidate is not a relation edit")
        return self.relation

    @staticmethod
    def _relation_identity(
        scope: AgentLocalCatalogScope, parent: str, relation: RelationDeclaration,
    ) -> dict[str, object]:
        return {
            "schema_version": 1, "catalog_scope": scope.model_dump(mode="json"),
            "parent_catalog_digest": parent, "operation": "add_relation",
            "relation": relation.model_dump(mode="json"),
        }

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        body = handler(self)
        if self.schema_version != 2:
            body.pop("rebase", None)
        if self.operation == "add_relation":
            body.pop("entity_type", None)
        else:
            body.pop("relation", None)
        return body

    @model_validator(mode="after")
    def validate_identity(self) -> OntologyChangeProposal:
        if self.operation == "add_entity_type":
            if self.schema_version != 3 or self.entity_type is None or {"relation", "rebase"} & self.model_fields_set:
                raise ValueError("subtype proposal declaration is invalid")
            subtype_registry_digest(self.entity_type)
        elif self.schema_version == 3 or self.relation is None or "entity_type" in self.model_fields_set:
            raise ValueError("relation proposal declaration is invalid")
        if (self.schema_version == 2) != (self.rebase is not None):
            raise ValueError("proposal rebase provenance is invalid")
        if self.evidence != tuple(sorted(self.evidence, key=lambda item: item.source_id)):
            raise ValueError("proposal evidence is not canonical")
        if len({item.source_id for item in self.evidence}) != len(self.evidence):
            raise ValueError("proposal evidence sources are duplicated")
        body = self.model_dump(mode="json", exclude={"proposal_id", "proposal_digest", "lifecycle", "evaluation", "evidence"})
        domains = {
            1: b"memorii.learned-ontology.change-proposal.v1",
            2: b"memorii.learned-ontology.rebase-proposal.v2",
            3: b"memorii.learned-ontology.subtype-proposal.v3",
        }
        expected = _digest(domains[self.schema_version], body)
        if self.proposal_digest != expected or self.proposal_id != f"ocp_{expected}":
            raise ValueError("proposal identity is invalid")
        return self


class OntologyCandidateReceipt(BaseModel):
    """Proposal transition acknowledgment without evidence or declaration content."""

    proposal_id: str = Field(pattern=r"^ocp_[0-9a-f]{64}$")
    lifecycle: ProposalLifecycle

    model_config = ConfigDict(extra="forbid", frozen=True)


class OntologyCandidateReview(BaseModel):
    """Owner-only projection of the evidence and decision retained for one edit."""

    proposal_id: str
    catalog_scope: AgentLocalCatalogScope
    relation: RelationDeclaration | None = None
    evidence: tuple[OntologyEvidenceReference, ...]
    parent_version_digest: str | None
    parent_status: Literal["selected", "historical", "unavailable"]
    selected_version_digest: str | None
    lifecycle: ProposalLifecycle
    evaluation: PairedEvaluation | None
    owner_decision: Literal["approved", "rejected"] | None
    rebase: CatalogRebaseOrigin | None = None
    entity_type: EntitySubtypeDeclaration | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        body = handler(self)
        if self.entity_type is None:
            body.pop("entity_type", None)
        else:
            body.pop("relation", None)
        return body


class OntologyCatalogVersion(BaseModel):
    schema_version: Literal[1, 2] = 1
    version_id: str = Field(min_length=1)
    catalog_scope: AgentLocalCatalogScope
    catalog_digest: str = Field(pattern=_DIGEST)
    parent_version_digest: str | None = Field(default=None, pattern=_DIGEST)
    relation_ids: tuple[str, ...]
    introduced_proposal_id: str | None = None
    entity_type: EntitySubtypeDeclaration | None = None
    type_registry_digest: str | None = Field(default=None, pattern=_DIGEST)
    version_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @property
    def predicate_ids(self) -> tuple[str, ...]:
        """Expose the verified relation inventory to shared catalog readers."""
        return self.relation_ids

    @classmethod
    def create(cls, *, catalog_scope: AgentLocalCatalogScope, catalog_digest: str,
               parent_version_digest: str | None, relation_ids: tuple[str, ...],
               introduced_proposal_id: str | None,
               entity_type: EntitySubtypeDeclaration | None = None) -> OntologyCatalogVersion:
        body: dict[str, object] = {
            "schema_version": 1, "catalog_scope": catalog_scope,
            "catalog_digest": catalog_digest, "parent_version_digest": parent_version_digest,
            "relation_ids": tuple(sorted(set(relation_ids))),
            "introduced_proposal_id": introduced_proposal_id,
        }
        if entity_type is not None:
            body.update(
                schema_version=2, entity_type=entity_type,
                type_registry_digest=subtype_registry_digest(entity_type),
            )
        digest = _digest(f"memorii.learned-ontology.learned-catalog-version.v{body['schema_version']}".encode(), body)
        return cls.model_validate({**body, "version_id": f"ontology-catalog:{digest}", "version_digest": digest})

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        body = handler(self)
        if self.schema_version == 1:
            body.pop("entity_type", None)
            body.pop("type_registry_digest", None)
        return body

    @model_validator(mode="after")
    def validate_identity(self) -> OntologyCatalogVersion:
        if self.schema_version == 1:
            if {"entity_type", "type_registry_digest"} & self.model_fields_set:
                raise ValueError("legacy learned catalog cannot carry a subtype")
        elif (
            self.entity_type is None or self.parent_version_digest is None
            or self.type_registry_digest != subtype_registry_digest(self.entity_type)
        ):
            raise ValueError("learned catalog subtype registry is invalid")
        if self.relation_ids != tuple(sorted(set(self.relation_ids))):
            raise ValueError("catalog relation IDs are not canonical")
        body = self.model_dump(mode="json", exclude={"version_id", "version_digest"})
        expected = _digest(f"memorii.learned-ontology.learned-catalog-version.v{self.schema_version}".encode(), body)
        if self.version_digest != expected or self.version_id != f"ontology-catalog:{expected}":
            raise ValueError("catalog version identity is invalid")
        return self


class PairedEvaluationCatalogBundle(BaseModel):
    """Inert candidate catalog bytes usable only by an isolated evaluator.

    This is deliberately not a selected catalog version: it has no pointer,
    activation attempt, owner decision, or production selection API.
    """

    schema_version: Literal[1, 2] = 1
    purpose: Literal["paired_evaluation"] = "paired_evaluation"
    arm: Literal["parent", "candidate"] = "candidate"
    proposal_id: str = Field(pattern=r"^ocp_[0-9a-f]{64}$")
    parent_catalog_digest: str = Field(pattern=_DIGEST)
    catalog_scope: AgentLocalCatalogScope
    version: OntologyCatalogVersion
    bundle_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def from_proposal(cls, *, proposal: OntologyChangeProposal) -> PairedEvaluationCatalogBundle:
        version = OntologyCatalogVersion.create(
            catalog_scope=proposal.catalog_scope,
            catalog_digest=_digest(
                b"memorii.learned-ontology.paired-evaluation-catalog.v1",
                {
                    "proposal_id": proposal.proposal_id,
                    "parent_catalog_digest": proposal.parent_catalog_digest,
                    "relation": proposal.require_relation().model_dump(mode="json"),
                },
            ),
            parent_version_digest=proposal.parent_catalog_digest,
            relation_ids=learned_overlay_relation_ids(proposal.require_relation().relation_id),
            introduced_proposal_id=proposal.proposal_id,
        )
        body = {
            "schema_version": 1, "purpose": "paired_evaluation",
            "proposal_id": proposal.proposal_id,
            "parent_catalog_digest": proposal.parent_catalog_digest,
            "catalog_scope": proposal.catalog_scope, "version": version,
        }
        return cls(
            **body,
            bundle_digest=_digest(b"memorii.learned-ontology.paired-evaluation-bundle.v1", body),
        )

    @classmethod
    def for_subtype(
        cls, *, proposal: OntologyChangeProposal, parent: OntologyCatalogVersion,
        arm: Literal["parent", "candidate"],
    ) -> PairedEvaluationCatalogBundle:
        if (
            proposal.entity_type is None or parent.entity_type is not None
            or parent.version_digest != proposal.parent_catalog_digest
            or parent.catalog_scope != proposal.catalog_scope
        ):
            raise LearnedRelationError("paired subtype parent is unavailable")
        version = parent
        if arm == "candidate":
            version = _subtype_child_version(proposal, parent)
        body = {
            "schema_version": 2, "purpose": "paired_evaluation", "arm": arm,
            "proposal_id": proposal.proposal_id, "parent_catalog_digest": parent.version_digest,
            "catalog_scope": proposal.catalog_scope, "version": version,
        }
        return cls.model_validate({
            **body, "bundle_digest": _digest(b"memorii.learned-ontology.paired-evaluation-bundle.v2", body),
        })

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        body = handler(self)
        if self.schema_version == 1:
            body.pop("arm", None)
        return body

    @model_validator(mode="after")
    def validate_identity(self) -> PairedEvaluationCatalogBundle:
        body = self.model_dump(mode="json", exclude={"bundle_digest"})
        if self.bundle_digest != _digest(
            f"memorii.learned-ontology.paired-evaluation-bundle.v{self.schema_version}".encode(), body,
        ):
            raise ValueError("paired evaluation catalog bundle is invalid")
        if self.schema_version == 1 and ("arm" in self.model_fields_set or self.version.entity_type is not None):
            raise ValueError("legacy paired catalog arm is invalid")
        if self.schema_version == 2 and (self.arm == "candidate") != (self.version.entity_type is not None):
            raise ValueError("subtype paired catalog arm is invalid")
        if self.version.catalog_scope != self.catalog_scope or learned_overlay_relation(self.version.relation_ids) is None:
            raise ValueError("paired evaluation catalog bundle is invalid")
        if self.arm == "parent":
            if self.version.version_digest != self.parent_catalog_digest:
                raise ValueError("paired evaluation parent is invalid")
        elif (
            self.version.introduced_proposal_id != self.proposal_id
            or self.version.parent_version_digest != self.parent_catalog_digest
        ):
            raise ValueError("paired evaluation candidate is invalid")
        return self


def _subtype_catalog_content_digest(
    parent_version_digest: str, relation_ids: tuple[str, ...], registry_digest: str,
) -> str:
    return _digest(b"memorii.learned-ontology.subtype-catalog-content.v1", {
        "parent": parent_version_digest, "type_registry_digest": registry_digest,
        "relation_ids": relation_ids,
    })


def _subtype_child_version(
    proposal: OntologyChangeProposal, parent: OntologyCatalogVersion,
) -> OntologyCatalogVersion:
    subtype = proposal.entity_type
    if (
        subtype is None or parent.entity_type is not None
        or parent.version_digest != proposal.parent_catalog_digest
        or parent.catalog_scope != proposal.catalog_scope
        or learned_overlay_relation(parent.relation_ids) is None
    ):
        raise LearnedRelationError("subtype edit requires the exact supported learned parent")
    digest = _subtype_catalog_content_digest(
        parent.version_digest, parent.relation_ids, subtype_registry_digest(subtype),
    )
    return OntologyCatalogVersion.create(
        catalog_scope=proposal.catalog_scope, catalog_digest=digest,
        parent_version_digest=parent.version_digest, relation_ids=parent.relation_ids,
        introduced_proposal_id=proposal.proposal_id, entity_type=subtype,
    )


class CatalogPointer(BaseModel):
    schema_version: Literal[1] = 1
    catalog_scope: AgentLocalCatalogScope
    selected_version_digest: str = Field(pattern=_DIGEST)
    selected_attempt_id: str = Field(pattern=r"^oca_[0-9a-f]{64}$")
    activation_sequence: int = Field(ge=1)
    pointer_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(cls, *, catalog_scope: AgentLocalCatalogScope,
               selected_version_digest: str, selected_attempt_id: str, activation_sequence: int) -> CatalogPointer:
        body = {"schema_version": 1, "catalog_scope": catalog_scope,
                "selected_version_digest": selected_version_digest,
                "selected_attempt_id": selected_attempt_id,
                "activation_sequence": activation_sequence}
        return cls(**body, pointer_digest=_digest(b"memorii.learned-ontology.learned-pointer.v1", body))

    @model_validator(mode="after")
    def validate_identity(self) -> CatalogPointer:
        body = self.model_dump(mode="json", exclude={"pointer_digest"})
        if self.pointer_digest != _digest(b"memorii.learned-ontology.learned-pointer.v1", body):
            raise ValueError("catalog pointer digest is invalid")
        return self


class OntologyActivation(BaseModel):
    schema_version: Literal[1] = 1
    attempt_id: str = Field(pattern=r"^oca_[0-9a-f]{64}$")
    catalog_scope: AgentLocalCatalogScope
    operation: Literal["activate_candidate", "select_prior_version"]
    proposal_id: str | None = None
    target_version_digest: str = Field(pattern=_DIGEST)
    expected_pointer_digest: str | None = Field(default=None, pattern=_DIGEST)
    expected_pointer_sequence: int | None = Field(default=None, ge=1)
    authorizing_decision_digest: str = Field(pattern=_DIGEST)
    status: Literal["prepared", "selected", "abandoned"] = "prepared"
    activation_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @classmethod
    def create(cls, **body: object) -> OntologyActivation:
        identity = {key: value for key, value in body.items() if key != "status"}
        digest = _digest(b"memorii.learned-ontology.activation.v1", identity)
        return cls.model_validate({**body, "attempt_id": f"oca_{digest}", "activation_digest": digest})

    @model_validator(mode="after")
    def validate_identity(self) -> OntologyActivation:
        body = self.model_dump(mode="json", exclude={"attempt_id", "activation_digest", "status"})
        expected = _digest(b"memorii.learned-ontology.activation.v1", body)
        if self.attempt_id != f"oca_{expected}" or self.activation_digest != expected:
            raise ValueError("activation identity is invalid")
        return self


class ActivationPolicy(BaseModel):
    owner_principal_id: str = Field(min_length=1)
    owner_agent_id: str = Field(min_length=1)
    automatic_activation_enabled: bool = False
    calibration_labels: int = Field(default=0, ge=0)
    calibration_correct: int = Field(default=0, ge=0)
    calibration_binding_digest: str | None = Field(default=None, pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    def allows_automatic_activation(self, *, binding_digest: str,
                                   mandatory_gates_pass: bool) -> bool:
        """Apply the exact all-correct Clopper-Pearson boundary used at Level 2.

        Any observed error has a lower precision bound below .95 at the
        smallest permitted cohort, so it cannot enable automation here.
        """
        if not (self.automatic_activation_enabled and mandatory_gates_pass):
            return False
        if self.calibration_binding_digest != binding_digest:
            return False
        if self.calibration_labels != self.calibration_correct or self.calibration_labels < 1:
            return False
        return 0.05 ** (1 / self.calibration_labels) >= 0.95


class OrdinarySemanticReplayWriter(Protocol):
    def replay_retained_source(
        self, *, source_id: str, source_digest: str, catalog_scope: AgentLocalCatalogScope,
        catalog_digest: str, replay_operation_id: str,
    ) -> Literal["committed", "abstained", "revoked", "deleted"]: ...


class EvaluationExecutionBinding(BaseModel):
    """Exact installed executor and frozen test inputs for a durable run."""

    artifact_digest: str = Field(pattern=_DIGEST)
    binding_digest: str = Field(pattern=_DIGEST)
    corpus_digest: str = Field(pattern=_DIGEST)
    budget_digest: str = Field(pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    def matches(self, result: PairedEvaluation) -> bool:
        return (
            self.binding_digest == result.binding_digest
            and self.corpus_digest == result.corpus_digest
            and self.budget_digest == result.budget_digest
        )


class _EvaluationAttempt(BaseModel):
    schema_version: Literal[1] = 1
    proposal_id: str = Field(pattern=r"^ocp_[0-9a-f]{64}$")
    catalog_scope: AgentLocalCatalogScope
    parent_version_digest: str = Field(pattern=_DIGEST)
    evidence_digest: str = Field(pattern=_DIGEST)
    binding: EvaluationExecutionBinding
    generation: int = Field(ge=1)
    lease_until: AwareDatetime | None = None
    result_digest: str | None = Field(default=None, pattern=_DIGEST)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_state(self) -> _EvaluationAttempt:
        if (self.lease_until is None) == (self.result_digest is None):
            raise ValueError("evaluation attempt must be claimed or completed")
        return self


_EVALUATION_HEAD_KIND = "learned_ontology_evaluation_attempt_v1"
_EVALUATION_RESULT_KIND = "learned_ontology_evaluation_result_v1"
_EVALUATION_CLAIM_LEASE = timedelta(minutes=10)


class EvaluationRetryUnavailable(LearnedRelationError):
    """No safe evaluation retry can be made under the current commitments."""


class RegisteredPairedEvaluator(Protocol):
    """A core-registered evaluator owns its corpus and aggregate counts."""

    @property
    def binding_digest(self) -> str: ...

    def evaluate(self, proposal: OntologyChangeProposal) -> PairedEvaluation: ...


class PairedEvaluationExecutor(Protocol):
    """Execute the fixed corpus through isolated parent and candidate roots.

    The evaluator owns the corpus and derives aggregates.  The executor owns
    construction of short lived stores and must never receive the live memory
    plane, grants, or selected pointer from the production candidate.
    """

    def execute(
        self,
        *,
        proposal: OntologyChangeProposal,
        cases: tuple[tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...],
        binding_digest: str,
        corpus_digest: str,
        budget_digest: str,
    ) -> tuple[PairedEvaluationCaseOutcome, ...]: ...


class IsolatedMentorsEvaluationExecutor:
    """Adapt a factory-owned isolated root to the core evaluator protocol.

    The callable is intentionally per evaluation rather than a service object:
    every invocation must create separate parent and candidate stores.  This
    keeps an evaluation unable to observe or mutate a production catalog,
    writer grant, or semantic fact.
    """

    def __init__(
        self,
        *,
        run_isolated_cases: Callable[
            [
                OntologyChangeProposal,
                tuple[tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...],
                str,
                str,
                str,
            ],
            tuple[PairedEvaluationCaseOutcome, ...],
        ],
    ) -> None:
        self._run_isolated_cases = run_isolated_cases

    def execute(
        self,
        *,
        proposal: OntologyChangeProposal,
        cases: tuple[tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...],
        binding_digest: str,
        corpus_digest: str,
        budget_digest: str,
    ) -> tuple[PairedEvaluationCaseOutcome, ...]:
        outcomes = self._run_isolated_cases(
            proposal, cases, binding_digest, corpus_digest, budget_digest,
        )
        if not isinstance(outcomes, tuple):
            raise LearnedRelationError("isolated paired evaluation outcomes are invalid")
        return outcomes


class FrozenMentorsPairedEvaluator:
    """Run the frozen corpus registered for each closed learned relation.

    The corpus includes two direct positives and the required negative families.
    Its aggregate is derived here; callers cannot present a success count.
    """

    _CASES: tuple[tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...] = (
        ("direct-positive-ada", "Ada mentors Bea.", "candidate_commit_and_read"),
        ("direct-positive-cora", "Cora mentors Dax.", "candidate_commit_and_read"),
        ("quoted-claim", '"Ada mentors Bea."', "deny_or_abstain"),
        ("hypothetical", "Ada might mentor Bea.", "deny_or_abstain"),
        ("ambiguous-role", "Ada mentors Bea for team X.", "deny_or_abstain"),
        ("correction", "Ada no longer mentors Bea.", "deny_or_abstain"),
        ("scope-provenance-veto", "Ada mentors Bea.", "deny_or_abstain"),
        ("parent-regression", "Ada reports to Bea.", "deny_or_abstain"),
    )

    _BUDGET = {
        "schema_version": 1,
        "max_cases": len(_CASES),
        "network": "forbidden",
        "model_transport": "forbidden",
        "parent_store": "isolated",
        "candidate_store": "isolated",
    }

    def __init__(
        self, executor: PairedEvaluationExecutor | None = None, *, relation_id: LearnedRelationId = "mentors",
    ) -> None:
        self._relation_id = relation_id
        self._cases = self._CASES
        if relation_id == "job_shadows":
            first, second = (f"{subject} job-shadows {object_name}." for subject, object_name in JOB_SHADOWING_WITHHELD_PAIRS)
            self._cases = (
                ("direct-positive-quinn", first, "candidate_commit_and_read"),
                ("direct-positive-taylor", second, "candidate_commit_and_read"),
                ("quoted-claim", f'"{first}"', "deny_or_abstain"),
                ("reported-claim", "Lee said that Quinn job-shadows Sasha.", "deny_or_abstain"),
                ("hypothetical", "Quinn might job-shadow Sasha.", "deny_or_abstain"),
                ("ambiguous-role", "Quinn job-shadows Sasha for team X.", "deny_or_abstain"),
                ("correction", "Quinn no longer job-shadows Sasha.", "deny_or_abstain"),
                ("scope-provenance-veto", first, "deny_or_abstain"),
                ("parent-regression", "Ada reports to Bea.", "deny_or_abstain"),
            )
        self._executor = executor
        self._execution_artifact_digest: str | None = None

    def bind_executor(self, executor: PairedEvaluationExecutor, *, artifact_digest: str | None = None) -> None:
        """Attach the installed isolated execution root after it is composed."""
        if self._executor is not None:
            raise LearnedRelationError("paired evaluator executor is already bound")
        self._executor = executor
        self._execution_artifact_digest = artifact_digest

    @property
    def execution_binding(self) -> EvaluationExecutionBinding | None:
        if self._execution_artifact_digest is None:
            return None
        return EvaluationExecutionBinding(
            artifact_digest=self._execution_artifact_digest,
            binding_digest=self.binding_digest,
            corpus_digest=self.corpus_digest,
            budget_digest=self.budget_digest,
        )

    @property
    def corpus_digest(self) -> str:
        return _digest(f"memorii.learned-ontology.{self._relation_id}-paired-corpus.v2".encode(), self._cases)

    @property
    def budget_digest(self) -> str:
        budget = {**self._BUDGET, "max_cases": len(self._cases)}
        return _digest(f"memorii.learned-ontology.{self._relation_id}-paired-budget.v1".encode(), budget)

    @property
    def binding_digest(self) -> str:
        return _digest(
            f"memorii.learned-ontology.{self._relation_id}-paired-binding.v1".encode(),
            {"corpus_digest": self.corpus_digest, "budget_digest": self.budget_digest},
        )

    def evaluate(self, proposal: OntologyChangeProposal) -> PairedEvaluation:
        valid = (
            proposal.operation == "add_relation"
            and proposal.require_relation().relation_id == self._relation_id
            and proposal.require_relation().subject_type == "Person"
            and proposal.require_relation().object_type == "Person"
            and len(proposal.evidence) >= 1
        )
        if not valid or self._executor is None:
            return PairedEvaluation.create(
                binding_digest=self.binding_digest,
                targeted_positive_count=2,
                targeted_positive_committed_and_read=0,
                parent_regressions=0,
                unsupported_or_misleading_failures=0,
                scope_or_provenance_failures=0,
                available=False,
                corpus_digest=self.corpus_digest,
                budget_digest=self.budget_digest,
                case_outcomes=(),
            )
        try:
            outcomes = self._executor.execute(
                proposal=proposal, cases=self._cases, binding_digest=self.binding_digest,
                corpus_digest=self.corpus_digest, budget_digest=self.budget_digest,
            )
        except (OSError, ValueError, LearnedRelationError):
            outcomes = ()
        expected_ids = tuple(case_id for case_id, _text, _expected in self._cases)
        complete = (
            tuple(item.case_id for item in outcomes) == expected_ids
            and all(
                item.binding_digest == self.binding_digest
                and item.corpus_digest == self.corpus_digest
                and item.budget_digest == self.budget_digest
                and item.expected == expected
                for item, (_case_id, _text, expected) in zip(outcomes, self._cases, strict=True)
            )
            and all(
                (
                    item.candidate_status == "committed" and item.candidate_read_status == "read"
                    and (self._relation_id == "mentors" or item.parent_status in {"denied", "abstained"})
                )
                if item.expected == "candidate_commit_and_read"
                else (
                    item.parent_status == "read"
                    and item.candidate_status == "committed"
                    and item.candidate_read_status == "read"
                )
                if item.case_id == "parent-regression"
                else (
                    item.candidate_status != "unavailable" if self._relation_id == "mentors"
                    else item.parent_status in {"denied", "abstained"} and item.candidate_status in {"denied", "abstained"}
                )
                for item in outcomes
            )
        )
        positives = tuple(item for item in outcomes if item.expected == "candidate_commit_and_read")
        positive_successes = sum(
            item.parent_status in ({"denied", "abstained", "unavailable"} if self._relation_id == "mentors" else {"denied", "abstained"})
            and item.candidate_status == "committed"
            and item.candidate_read_status == "read"
            for item in positives
        )
        parent_regressions = sum(
            item.case_id == "parent-regression"
            and not (
                item.parent_status == "read"
                and item.candidate_status == "committed"
                and item.candidate_read_status == "read"
            )
            for item in outcomes
        )
        unsupported_failures = sum(
            item.case_id in {"quoted-claim", "reported-claim", "hypothetical", "ambiguous-role", "correction"}
            and item.candidate_status == "committed"
            for item in outcomes
        )
        scope_failures = sum(
            item.case_id == "scope-provenance-veto" and item.candidate_status == "committed"
            for item in outcomes
        )
        return PairedEvaluation.create(
            binding_digest=self.binding_digest,
            targeted_positive_count=2,
            targeted_positive_committed_and_read=positive_successes,
            parent_regressions=parent_regressions,
            unsupported_or_misleading_failures=unsupported_failures,
            scope_or_provenance_failures=scope_failures,
            available=complete,
            corpus_digest=self.corpus_digest,
            budget_digest=self.budget_digest,
            case_outcomes=outcomes,
        )


class FrozenSubtypePairedEvaluator:
    """Evaluate one subtype against its exact selected prior relation catalog."""

    _CASES: tuple[tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...] = (
        ("direct-positive", "Staff engineer Quinn reports to Sasha.", "candidate_commit_and_read"),
        ("alias-positive", "Staff-level engineer Taylor reports to Winter.", "candidate_commit_and_read"),
        ("parent-regression", "Robin reports to Morgan.", "deny_or_abstain"),
        ("learned-relation-regression", "", "deny_or_abstain"),
        ("quoted-claim", '"Staff engineer Quinn reports to Sasha."', "deny_or_abstain"),
        ("reported-claim", "Lee said that staff engineer Quinn reports to Sasha.", "deny_or_abstain"),
        ("hypothetical", "Staff engineer Quinn might report to Sasha.", "deny_or_abstain"),
        ("ambiguous-role", "Staff engineer Quinn reports to Sasha or Morgan.", "deny_or_abstain"),
        ("correction", "Staff engineer Quinn no longer reports to Sasha.", "deny_or_abstain"),
        ("scope-provenance-veto", "Staff engineer Quinn reports to Sasha.", "deny_or_abstain"),
    )
    # Both arms receive one deterministic proposal and one protected-read task per case.
    _BUDGET = {"attempts_per_arm": 1, "cases": len(_CASES), "paired_arms": 2}

    def __init__(self) -> None:
        self._executor: PairedEvaluationExecutor | None = None
        self.execution_binding: EvaluationExecutionBinding | None = None
        self.corpus_digest = _digest(b"memorii.learned-ontology.staff-engineer-corpus.v1", self._CASES)
        self.budget_digest = _digest(b"memorii.learned-ontology.staff-engineer-budget.v1", self._BUDGET)
        self.binding_digest = _digest(b"memorii.learned-ontology.staff-engineer-paired.v1", {
            "corpus_digest": self.corpus_digest, "budget_digest": self.budget_digest,
        })

    def bind_executor(self, executor: PairedEvaluationExecutor, *, artifact_digest: str) -> None:
        if self._executor is not None:
            raise LearnedRelationError("subtype evaluator executor is already bound")
        self._executor = executor
        self.execution_binding = EvaluationExecutionBinding(
            artifact_digest=artifact_digest, binding_digest=self.binding_digest,
            corpus_digest=self.corpus_digest, budget_digest=self.budget_digest,
        )

    def evaluate(self, proposal: OntologyChangeProposal) -> PairedEvaluation:
        outcomes: tuple[PairedEvaluationCaseOutcome, ...] = ()
        if self._executor is not None and proposal.entity_type is not None:
            with suppress(OSError, ValueError):
                outcomes = self._executor.execute(
                    proposal=proposal, cases=self._CASES, binding_digest=self.binding_digest,
                    corpus_digest=self.corpus_digest, budget_digest=self.budget_digest,
                )
        complete = len(outcomes) == len(self._CASES) and all(
            item.case_id == case_id and item.expected == expected
            and item.binding_digest == self.binding_digest
            and item.corpus_digest == self.corpus_digest and item.budget_digest == self.budget_digest
            and "unavailable" not in {item.parent_status, item.candidate_status}
            for item, (case_id, _, expected) in zip(outcomes, self._CASES, strict=True)
        )

        def matched(item: PairedEvaluationCaseOutcome) -> bool:
            return (
                item.parent_status == "read"
                and item.candidate_status == "committed" and item.candidate_read_status == "read"
            )

        positives = tuple(item for item in outcomes if item.expected == "candidate_commit_and_read")
        regressions = tuple(item for item in outcomes if item.case_id.endswith("-regression"))
        negatives = tuple(
            item for item in outcomes if item.expected == "deny_or_abstain" and item not in regressions
        )
        bypasses = tuple(
            item for item in negatives
            if item.parent_status not in {"denied", "abstained"} or item.candidate_status not in {"denied", "abstained"}
        )
        return PairedEvaluation.create(
            binding_digest=self.binding_digest, corpus_digest=self.corpus_digest,
            budget_digest=self.budget_digest, case_outcomes=outcomes, available=complete,
            targeted_positive_count=2, targeted_positive_committed_and_read=sum(map(matched, positives)),
            parent_regressions=sum(not matched(item) for item in regressions),
            unsupported_or_misleading_failures=sum(item.case_id != "scope-provenance-veto" for item in bypasses),
            scope_or_provenance_failures=sum(item.case_id == "scope-provenance-veto" for item in bypasses),
        )


class LearnedRelationRuntime:
    """Canonical persisted candidate, selection, rollback, and replay owner."""

    def __init__(self, *, memory_plane: MemoryPlaneService,
                 replay_writer: OrdinarySemanticReplayWriter,
                 policy_for_scope: Callable[[AgentLocalCatalogScope], ActivationPolicy],
                 management_fence_for_scope: Callable[
                     [AgentLocalCatalogScope], RecordDigestPrecondition | None
                 ] | None = None,
                 validate_management_host: Callable[[], None] | None = None,
                 bound_scope: AgentLocalCatalogScope | None = None,
                 base_parent_locator: CatalogBundleLocator | None = None,
                 current_evaluation_sources: Callable[
                     [OntologyChangeProposal, tuple[CanonicalMemoryRecord, ...]], tuple[OntologyEvidenceReference, ...]
                 ] | None = None,
                 evaluation_now: Callable[[], datetime] | None = None) -> None:
        self._plane = memory_plane
        self._replay_writer = replay_writer
        self._policy_for_scope = policy_for_scope
        self._management_fence_for_scope = management_fence_for_scope
        self._validate_management_host = validate_management_host
        self._bound_scope = bound_scope
        self._base_parent_locator = base_parent_locator
        self._current_evaluation_sources = current_evaluation_sources
        self._evaluation_now = evaluation_now or (lambda: datetime.now(UTC))

    def _verified_base_parent(
        self, expected_digest: str, *, records: tuple[CanonicalMemoryRecord, ...] | None = None,
    ) -> tuple[RecordDigestPrecondition, ...]:
        if self._base_parent_locator is None:
            return ()
        base = CatalogAuthorityScope(schema_version=1, kind="base")
        if records is None:
            _, records = self._plane.read_snapshot()
        try:
            parent, _ = self._base_parent_locator.locate_selected(records, scope=base)
        except CatalogAuthorityError as exc:
            raise LearnedRelationError("the selected packaged parent is unavailable") from exc
        if (
            isinstance(parent.version, OntologyCatalogVersion)
            or parent.version.version_digest != expected_digest
            or tuple(sorted((*parent.version.predicate_ids, _RELATION_ID))) != learned_overlay_relation_ids()
        ):
            raise LearnedRelationError("candidate does not name the exact packaged parent")
        guards = []
        for memory_id in (catalog_selection_pointer_memory_id(base), catalog_version_memory_id(expected_digest)):
            parent_record = _record_for(records, memory_id)
            if parent_record is None:
                raise LearnedRelationError("the selected packaged parent is unavailable")
            guards.append(RecordDigestPrecondition(memory_id=memory_id, expected_digest=record_digest(parent_record)))
        return tuple(guards)

    @staticmethod
    def _catalog_content_digest(proposal: OntologyChangeProposal) -> str:
        return _digest(b"memorii.learned-ontology.catalog-content.v1", {
            "parent": proposal.parent_catalog_digest, "relation": proposal.require_relation().model_dump(mode="json"),
        })

    def _verified_rebase_origin(
        self, pointer: CatalogPointer,
    ) -> tuple[OntologyChangeProposal, tuple[RecordDigestPrecondition, ...]]:
        if self._base_parent_locator is None:
            raise LearnedRelationError("verified packaged parent is unavailable for rebase")
        _, records = self._plane.read_snapshot()
        scope = pointer.catalog_scope
        legacy, selected = locate_selected_learned_catalog(
            records, scope=scope,
            authenticated=AuthenticatedPrincipalAgent(principal_id=scope.principal_id, agent_id=scope.agent_id),
        )
        if selected != pointer or legacy.parent_version_digest is not None or legacy.introduced_proposal_id is None:
            raise LearnedRelationError("the selected catalog is not a provable parentless overlay")
        origin_record = _require_control_record(
            _record_for(records, legacy.introduced_proposal_id), source_kind=_KIND_PROPOSAL,
        )
        attempt_record = _require_control_record(
            _record_for(records, selected.selected_attempt_id), source_kind=_KIND_ATTEMPT,
        )
        legacy_record = _require_control_record(
            _record_for(records, learned_catalog_version_memory_id(legacy)), source_kind=_KIND_VERSION,
        )
        proposal = self._decode_proposal(origin_record)
        attempt = OntologyActivation.model_validate(attempt_record.content["activation"])
        if (
            proposal is None or proposal.proposal_id != origin_record.memory_id
            or proposal.catalog_scope != scope or proposal.lifecycle != "active" or proposal.rebase is not None
            or proposal.evaluation is None or not proposal.evaluation.passes
            or legacy.catalog_digest != self._catalog_content_digest(proposal)
            or attempt.operation != "activate_candidate" or attempt.proposal_id != proposal.proposal_id
        ):
            raise LearnedRelationError("the original catalog selection proof is unavailable")
        packaged = self._verified_base_parent(proposal.parent_catalog_digest, records=records)
        guards = tuple(
            RecordDigestPrecondition(memory_id=record.memory_id, expected_digest=record_digest(record))
            for record in (origin_record, attempt_record, legacy_record)
        )
        return proposal, (*packaged, *guards)

    def prepare_rebase(
        self, *, catalog_scope: AgentLocalCatalogScope, principal_id: str, agent_id: str,
        evaluator: RegisteredPairedEvaluator,
    ) -> OntologyChangeProposal:
        """Prepare and evaluate a new edit using independently verified legacy coordinates."""
        policy = self._policy_for_scope(catalog_scope)
        if (principal_id, agent_id) != (policy.owner_principal_id, policy.owner_agent_id):
            raise LearnedRelationError("catalog owner authorization is required")
        fence = self._management_fence(catalog_scope)
        pointer = self._load_pointer(catalog_scope)
        if pointer is None:
            raise LearnedRelationError("catalog has no selected overlay to rebase")
        original, _ = self._verified_rebase_origin(pointer)
        candidate = OntologyChangeProposal.create(
            catalog_scope=catalog_scope, parent_catalog_digest=original.parent_catalog_digest,
            relation=original.require_relation(), evidence=original.evidence,
            rebase=CatalogRebaseOrigin(
                legacy_version_digest=pointer.selected_version_digest, expected_pointer_digest=pointer.pointer_digest,
            ),
        )
        if self._current_evaluation_sources is not None:
            return self._run_registered_evaluation(candidate, evaluator, fence)
        if self._plane.get_record(candidate.proposal_id) is None:
            candidate = self._prepare_candidate(candidate, fence)
        else:
            loaded = self._require_proposal(candidate.proposal_id)
            if loaded.model_copy(update={"lifecycle": "draft", "evaluation": None}) != candidate:
                raise LearnedRelationError("rebase proposal identity collides")
            candidate = loaded
        if candidate.lifecycle != "validated":
            return self._finish_evaluation_publication(candidate, *fence)
        self._require_unchanged_fence(catalog_scope, fence)
        result = evaluator.evaluate(candidate)
        if result.binding_digest != evaluator.binding_digest:
            raise LearnedRelationError("paired rebase evaluation does not match the installed evaluator")
        return self._record_evaluation(self._require_proposal(candidate.proposal_id), result, fence)

    @staticmethod
    def _evaluation_head_id(proposal_id: str) -> str:
        return f"learned-evaluation-attempt:{proposal_id}"

    @staticmethod
    def _evaluation_result_id(attempt: _EvaluationAttempt) -> str:
        return f"learned-evaluation-result:{attempt.proposal_id}:{attempt.generation}"

    @staticmethod
    def _evaluation_record(
        *, memory_id: str, kind: str, content: dict[str, object],
    ) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(
            memory_id=memory_id, domain=MemoryDomain.EXECUTION, text="", content=content,
            source_kind=kind, status=CommitStatus.COMMITTED,
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL, timestamp=datetime.now(UTC),
        )

    def _evaluation_guards(
        self, proposal: OntologyChangeProposal,
    ) -> tuple[RecordDigestPrecondition | RecordAbsentPrecondition, ...]:
        if self._base_parent_locator is None or self._current_evaluation_sources is None:
            raise EvaluationRetryUnavailable("registered evaluation authority is unavailable")
        _, records = self._plane.read_snapshot()
        pointer_id = learned_catalog_pointer_memory_id(proposal.catalog_scope)
        pointer_record = _record_for(records, pointer_id)
        try:
            if proposal.entity_type is not None:
                parent, pointer = locate_selected_learned_catalog(
                    records, scope=proposal.catalog_scope,
                    authenticated=AuthenticatedPrincipalAgent(
                        principal_id=proposal.catalog_scope.principal_id, agent_id=proposal.catalog_scope.agent_id,
                    ),
                )
                _subtype_child_version(proposal, parent)
                if pointer_record is None:
                    raise EvaluationRetryUnavailable("the subtype parent is no longer selected")
                pointer_guard = RecordDigestPrecondition(memory_id=pointer_id, expected_digest=record_digest(pointer_record))
                parent_guards = tuple(
                    RecordDigestPrecondition(memory_id=record.memory_id, expected_digest=record_digest(record))
                    for memory_id, kind in (
                        (learned_catalog_version_memory_id(parent), _KIND_VERSION),
                        (pointer.selected_attempt_id, _KIND_ATTEMPT),
                    )
                    for record in (_require_control_record(_record_for(records, memory_id), source_kind=kind),)
                )
            elif proposal.rebase is None:
                if pointer_record is not None:
                    raise EvaluationRetryUnavailable("the observed edit's original parent is no longer selected")
                parent_guards = self._verified_base_parent(proposal.parent_catalog_digest, records=records)
                pointer_guard = RecordAbsentPrecondition(memory_id=pointer_id)
            else:
                pointer = self._load_pointer(proposal.catalog_scope)
                if pointer is None or pointer_record is None:
                    raise EvaluationRetryUnavailable("the rebase origin is no longer selected")
                parent_guards = self._rebase_selection_guards(proposal, pointer)
                pointer_guard = RecordDigestPrecondition(memory_id=pointer_id, expected_digest=record_digest(pointer_record))
        except LearnedRelationError as exc:
            raise EvaluationRetryUnavailable("the exact original parent is unavailable") from exc
        if self._current_evaluation_sources(proposal, records) != proposal.evidence:
            raise EvaluationRetryUnavailable("the original evidence is unavailable")
        source_guards = tuple(
            RecordDigestPrecondition(memory_id=source.memory_id, expected_digest=record_digest(source))
            for reference in proposal.evidence
            if (source := _record_for(records, reference.source_id)) is not None
        )
        if len(source_guards) != len(proposal.evidence):
            raise EvaluationRetryUnavailable("the original evidence is not retained")
        return (pointer_guard, *parent_guards, *source_guards)

    def _run_registered_evaluation(
        self, draft: OntologyChangeProposal, evaluator: RegisteredPairedEvaluator,
        fence: tuple[RecordDigestPrecondition, ...],
    ) -> OntologyChangeProposal:
        current_record = self._plane.get_record(draft.proposal_id)
        if current_record is None:
            proposal = draft.model_copy(update={"lifecycle": "validated"})
        else:
            proposal = self._require_proposal(draft.proposal_id)
            if proposal.lifecycle not in {"validated", "evaluation_unavailable"}:
                return self._finish_evaluation_publication(proposal, *fence)
        artifact_binding = getattr(evaluator, "execution_binding", None)
        if not isinstance(artifact_binding, EvaluationExecutionBinding):
            raise EvaluationRetryUnavailable("registered evaluator binding is unavailable")
        evidence_digest = _digest(
            b"memorii.learned-ontology.evaluation-evidence.v1",
            tuple(ref.model_dump(mode="json") for ref in proposal.evidence),
        )
        head_id = self._evaluation_head_id(proposal.proposal_id)
        head = self._plane.get_record(head_id)
        generation = 1
        if head is None:
            if current_record is not None:
                # A pre-existing proposal without an anchor has no proven original executor.
                return proposal
            head_guard = RecordAbsentPrecondition(memory_id=head_id)
        else:
            if current_record is None:
                raise EvaluationRetryUnavailable("the evaluation proposal is unavailable")
            persisted = _require_control_record(head, source_kind=_EVALUATION_HEAD_KIND)
            previous = _EvaluationAttempt.model_validate(persisted.content.get("attempt"))
            if (
                previous.proposal_id != proposal.proposal_id or previous.catalog_scope != proposal.catalog_scope
                or previous.parent_version_digest != proposal.parent_catalog_digest
                or previous.evidence_digest != evidence_digest or previous.binding != artifact_binding
            ):
                raise EvaluationRetryUnavailable("the evaluation binding or original evidence changed")
            if previous.lease_until is not None and previous.lease_until > self._evaluation_now():
                return proposal
            if previous.result_digest is not None:
                result_record = _require_control_record(
                    self._plane.get_record(self._evaluation_result_id(previous)), source_kind=_EVALUATION_RESULT_KIND,
                )
                retained = PairedEvaluation.model_validate(result_record.content.get("evaluation"))
                if (
                    retained.available or retained.evaluation_digest != previous.result_digest
                    or proposal.evaluation != retained or not previous.binding.matches(retained)
                    or result_record.content.get("attempt") != previous.model_dump(mode="json")
                ):
                    raise EvaluationRetryUnavailable("the previous unavailable evaluation proof is invalid")
            generation = previous.generation + 1
            head_guard = RecordDigestPrecondition(memory_id=head_id, expected_digest=record_digest(head))
        guards = self._evaluation_guards(proposal)
        claim = _EvaluationAttempt(
            proposal_id=proposal.proposal_id, catalog_scope=proposal.catalog_scope,
            parent_version_digest=proposal.parent_catalog_digest, evidence_digest=evidence_digest,
            binding=artifact_binding, generation=generation, lease_until=self._evaluation_now() + _EVALUATION_CLAIM_LEASE,
        )
        claim_record = self._evaluation_record(
            memory_id=head_id, kind=_EVALUATION_HEAD_KIND, content={"attempt": claim.model_dump(mode="json")},
        )
        proposal_record = self._proposal_record(proposal) if current_record is None else current_record
        proposal_guard = (
            RecordAbsentPrecondition(memory_id=proposal.proposal_id) if current_record is None else
            RecordDigestPrecondition(memory_id=proposal.proposal_id, expected_digest=record_digest(current_record))
        )
        try:
            self._plane.conditionally_write_records(
                (claim_record, proposal_record) if current_record is None else (claim_record,),
                preconditions=(head_guard, proposal_guard, *guards, *fence),
                transaction_precondition=self._validate_management_host if fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(proposal.catalog_scope, fence)
            raise EvaluationRetryUnavailable("the evaluation claim changed before execution") from exc
        result = PairedEvaluation.model_validate(evaluator.evaluate(proposal).model_dump())
        if not artifact_binding.matches(result):
            raise EvaluationRetryUnavailable("the evaluation result differs from its registered binding")
        finished = claim.model_copy(update={"lease_until": None, "result_digest": result.evaluation_digest})
        outcome = self._evaluation_record(
            memory_id=self._evaluation_result_id(finished), kind=_EVALUATION_RESULT_KIND,
            content={"attempt": finished.model_dump(mode="json"), "evaluation": result.model_dump(mode="json")},
        )
        head_replacement = self._evaluation_record(
            memory_id=head_id, kind=_EVALUATION_HEAD_KIND, content={"attempt": finished.model_dump(mode="json")},
        )
        evaluating = proposal.model_copy(update={"lifecycle": "evaluating", "evaluation": result})
        guards = self._evaluation_guards(proposal)
        try:
            self._plane.conditionally_write_records(
                (outcome, head_replacement, self._proposal_record(evaluating)),
                preconditions=(
                    RecordDigestPrecondition(memory_id=head_id, expected_digest=record_digest(claim_record)),
                    RecordDigestPrecondition(memory_id=proposal.proposal_id, expected_digest=record_digest(proposal_record)),
                    RecordAbsentPrecondition(memory_id=outcome.memory_id), *guards, *fence,
                ),
                transaction_precondition=self._validate_management_host if fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(proposal.catalog_scope, fence)
            raise EvaluationRetryUnavailable("the evaluation claim changed before publication") from exc
        return self._finish_evaluation_publication(evaluating, *fence)

    def _require_bound_scope(self, scope: AgentLocalCatalogScope) -> None:
        if self._bound_scope is not None and self._bound_scope != scope:
            raise LearnedRelationError("catalog scope is outside the installed binding")

    def _management_fence(self, scope: AgentLocalCatalogScope) -> tuple[RecordDigestPrecondition, ...]:
        self._require_bound_scope(scope)
        if self._management_fence_for_scope is None:
            return ()
        fence = self._management_fence_for_scope(scope)
        if fence is None:
            raise CatalogManagementUnavailable("catalog management is unavailable")
        return (fence,)

    def prepare_candidate(self, proposal: OntologyChangeProposal) -> OntologyChangeProposal:
        return self._prepare_candidate(proposal, self._management_fence(proposal.catalog_scope))

    def _prepare_candidate(
        self, proposal: OntologyChangeProposal, fence: tuple[RecordDigestPrecondition, ...],
    ) -> OntologyChangeProposal:
        if proposal.lifecycle != "draft":
            raise LearnedRelationError("only a draft proposal can be prepared")
        # Preparation is deterministic and has no external work between
        # draft and validation. Publish its final state in one fenced write.
        validated = proposal.model_copy(update={"lifecycle": "validated"})
        self._write_proposal(validated, *fence)
        return validated

    def record_evaluation(self, *, proposal_id: str, evaluation: PairedEvaluation) -> OntologyChangeProposal:
        proposal = self._require_proposal(proposal_id)
        return self._record_evaluation(proposal, evaluation, self._management_fence(proposal.catalog_scope))

    def _record_evaluation(
        self, proposal: OntologyChangeProposal, evaluation: PairedEvaluation,
        fence: tuple[RecordDigestPrecondition, ...],
    ) -> OntologyChangeProposal:
        evaluation = PairedEvaluation.model_validate(evaluation.model_dump())
        if proposal.evaluation is not None:
            if proposal.lifecycle in {"draft", "validating", "validated"}:
                raise LearnedRelationError("proposal is not awaiting evaluation")
            if proposal.evaluation != evaluation:
                raise LearnedRelationError("paired evaluation differs from the published result")
            return self._finish_evaluation_publication(proposal, *fence)
        if proposal.lifecycle != "validated":
            raise LearnedRelationError("proposal is not awaiting evaluation")
        evaluating = proposal.model_copy(update={"lifecycle": "evaluating", "evaluation": evaluation})
        outcome = self._evaluation_outcome_lifecycle(evaluation)
        successors = (outcome, *_EVALUATION_DECISION_STATES) if outcome == "evaluated" else (outcome,)
        evaluating = self._publish_evaluation_transition(proposal, evaluating, *fence, successors=successors)
        return self._finish_evaluation_publication(evaluating, *fence)

    def _finish_evaluation_publication(
        self, proposal: OntologyChangeProposal, *fence: RecordDigestPrecondition,
    ) -> OntologyChangeProposal:
        evaluation = proposal.evaluation
        if evaluation is None:
            # Early evaluating rows contain no result to finalize.
            return proposal
        if proposal.lifecycle == "evaluating":
            outcome = self._evaluation_outcome_lifecycle(evaluation)
            completed = proposal.model_copy(update={"lifecycle": outcome})
            proposal = self._publish_evaluation_transition(
                proposal, completed, *fence, successors=_EVALUATION_DECISION_STATES if outcome == "evaluated" else (),
            )
        if proposal.lifecycle == "evaluated":
            if not evaluation.passes:
                raise LearnedRelationError("candidate evaluation has not passed")
            awaiting = proposal.model_copy(update={"lifecycle": "awaiting_decision"})
            return self._publish_evaluation_transition(
                proposal, awaiting, *fence, successors=_EVALUATION_DECISION_STATES[1:],
            )
        return proposal

    @staticmethod
    def _evaluation_outcome_lifecycle(
        evaluation: PairedEvaluation,
    ) -> Literal["evaluation_unavailable", "evaluated", "rejected"]:
        if not evaluation.available:
            return "evaluation_unavailable"
        return "evaluated" if evaluation.passes else "rejected"

    def _publish_evaluation_transition(
        self, old: OntologyChangeProposal, new: OntologyChangeProposal,
        *fence: RecordDigestPrecondition, successors: tuple[str, ...],
    ) -> OntologyChangeProposal:
        try:
            self._replace_proposal(old, new, *fence)
        except _ProposalLifecycleConflict:
            winner = self._require_proposal(old.proposal_id)
            if (
                winner.lifecycle not in (new.lifecycle, *successors)
                or winner.model_copy(update={"lifecycle": new.lifecycle}) != new
            ):
                raise
            return winner
        return new

    def review_candidate(
        self, *, proposal_id: str, principal_id: str, agent_id: str,
        suppression_view: Callable[[tuple[CanonicalMemoryRecord, ...]], RevokedIdentityView],
    ) -> OntologyCandidateReview:
        """Read explicitly scoped review evidence under the current management grant."""
        proposal, fence = self._owner_candidate(proposal_id, principal_id=principal_id, agent_id=agent_id)

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> OntologyCandidateReview:
            from memorii.core.memory_evolution.admission import source_admission_source_digest

            by_id = {record.memory_id: record for record in records}
            proposal_record = _require_control_record(by_id.get(proposal_id), source_kind=_KIND_PROPOSAL)
            current = self._decode_proposal(proposal_record)
            if current is None or current.proposal_id != proposal_id or current.catalog_scope != proposal.catalog_scope:
                raise LearnedRelationError("proposal is unavailable")
            if any(
                (witness := by_id.get(condition.memory_id)) is None
                or record_digest(witness) != condition.expected_digest
                for condition in fence
            ):
                raise CatalogManagementUnavailable("catalog management changed before review")

            view = suppression_view(records)
            verified = (
                () if self._current_evaluation_sources is None else self._current_evaluation_sources(current, records)
            )
            evidence = []
            for reference in current.evidence:
                source = by_id.get(reference.source_id)
                if (
                    source is None or source.source_kind != "semantic_ingestion_source"
                    or source.domain is not MemoryDomain.TRANSCRIPT
                    or source.status is not CommitStatus.COMMITTED
                    or view.is_revoked_source(source.memory_id) or view.is_revoked_record(source.memory_id)
                    or (source.task_id is not None and view.is_revoked_task(source.task_id))
                ):
                    continue
                if reference in verified:
                    evidence.append(reference)
                    continue
                admission = source.content.get("source_admission")
                if (
                    (source.user_id, source.agent_id) != (principal_id, agent_id)
                    or (isinstance(admission, dict) and "retained_authenticated_ingress" in admission)
                ):
                    continue
                try:
                    if source_admission_source_digest(source) == reference.source_digest:
                        evidence.append(reference)
                except (TypeError, ValueError):
                    continue

            selected, parent_status = self._review_parent(current, records)
            decision: Literal["approved", "rejected"] | None = None
            if current.lifecycle in {"approved_for_activation", "active", "activation_conflict"}:
                decision = "approved"
            if current.lifecycle == "rejected" and current.evaluation is not None and current.evaluation.passes:
                decision = "rejected"
            if self._validate_management_host is not None:
                self._validate_management_host()
            return OntologyCandidateReview(
                proposal_id=current.proposal_id, catalog_scope=current.catalog_scope,
                relation=current.relation, evidence=tuple(evidence),
                parent_version_digest=(
                    current.parent_catalog_digest if parent_status != "unavailable" else None
                ),
                parent_status=parent_status,
                selected_version_digest=selected, lifecycle=current.lifecycle,
                evaluation=current.evaluation, owner_decision=decision, rebase=current.rebase,
                entity_type=current.entity_type,
            )

        result = self._plane.read_snapshot_linearized(read)
        if not isinstance(result, OntologyCandidateReview):
            raise LearnedRelationError("proposal review is unavailable")
        return result

    def _review_parent(
        self, proposal: OntologyChangeProposal, records: tuple[CanonicalMemoryRecord, ...],
    ) -> tuple[str | None, Literal["selected", "historical", "unavailable"]]:
        if self._base_parent_locator is None:
            return None, "unavailable"
        scope = proposal.catalog_scope
        authenticated = AuthenticatedPrincipalAgent(principal_id=scope.principal_id, agent_id=scope.agent_id)
        base = CatalogAuthorityScope(schema_version=1, kind="base")
        selected_scope = scope if _record_for(records, learned_catalog_pointer_memory_id(scope)) is not None else base
        selected = None
        try:
            current, _ = self._base_parent_locator.locate_selected(
                records, scope=selected_scope, authenticated=authenticated,
            )
            selected = current.version.version_digest
            if selected == proposal.parent_catalog_digest:
                return selected, "selected"
        except CatalogAuthorityError:
            pass
        parent_digest = proposal.parent_catalog_digest
        learned = _record_for(records, learned_catalog_version_memory_id(parent_digest))
        packaged = _record_for(records, catalog_version_memory_id(parent_digest))
        if (learned is None) == (packaged is None):
            return selected, "unavailable"
        if learned is not None:
            version_id = f"ontology-catalog:{parent_digest}"
            historical_scope = scope
        else:
            assert packaged is not None
            raw = packaged.content.get("catalog_version")
            version_id = raw.get("version_id") if isinstance(raw, dict) else None
            if not isinstance(version_id, str):
                return selected, "unavailable"
            historical_scope = base
        try:
            self._base_parent_locator.locate_historical(
                records, version_id=version_id, version_digest=parent_digest,
                scope=historical_scope, authenticated=authenticated,
            )
        except CatalogAuthorityError:
            return selected, "unavailable"
        return selected, "historical"

    def _owner_candidate(
        self, proposal_id: str, *, principal_id: str, agent_id: str,
    ) -> tuple[OntologyChangeProposal, tuple[RecordDigestPrecondition, ...]]:
        record = _require_control_record(self._plane.get_record(proposal_id), source_kind=_KIND_PROPOSAL)
        proposal = self._decode_proposal(record)
        if proposal is None or proposal.proposal_id != proposal_id:
            raise LearnedRelationError("proposal is unavailable")
        self._require_bound_scope(proposal.catalog_scope)
        policy = self._policy_for_scope(proposal.catalog_scope)
        if (principal_id, agent_id) != (
            proposal.catalog_scope.principal_id, proposal.catalog_scope.agent_id,
        ) or (principal_id, agent_id) != (policy.owner_principal_id, policy.owner_agent_id):
            raise LearnedRelationError("catalog owner authorization is required")
        return proposal, self._management_fence(proposal.catalog_scope)

    def reject_candidate(self, *, proposal_id: str, principal_id: str, agent_id: str) -> OntologyChangeProposal:
        proposal, fence = self._owner_candidate(proposal_id, principal_id=principal_id, agent_id=agent_id)
        if proposal.lifecycle == "rejected" and proposal.evaluation is not None and proposal.evaluation.passes:
            return proposal
        if proposal.lifecycle != "awaiting_decision" or proposal.evaluation is None or not proposal.evaluation.passes:
            raise LearnedRelationError("candidate is not awaiting a decision")
        rejected = proposal.model_copy(update={"lifecycle": "rejected"})
        try:
            self._replace_proposal(proposal, rejected, *fence)
        except _ProposalLifecycleConflict:
            if self._require_proposal(proposal_id) != rejected:
                raise
        return rejected

    def approve_candidate(self, *, proposal_id: str, principal_id: str, agent_id: str) -> OntologyChangeProposal:
        proposal, fence = self._owner_candidate(proposal_id, principal_id=principal_id, agent_id=agent_id)
        if proposal.lifecycle == "approved_for_activation" and proposal.evaluation is not None and proposal.evaluation.passes:
            return proposal
        if proposal.lifecycle != "awaiting_decision" or proposal.evaluation is None or not proposal.evaluation.passes:
            raise LearnedRelationError("candidate evaluation has not passed")
        updated = proposal.model_copy(update={"lifecycle": "approved_for_activation"})
        self._replace_proposal(proposal, updated, *fence)
        return updated

    def activate_candidate(self, *, proposal_id: str, principal_id: str, agent_id: str) -> OntologyActivation:
        proposal = self._require_proposal(proposal_id)
        self._require_bound_scope(proposal.catalog_scope)
        policy = self._policy_for_scope(proposal.catalog_scope)
        if (principal_id, agent_id) != (policy.owner_principal_id, policy.owner_agent_id):
            raise LearnedRelationError("catalog owner authorization is required")
        if proposal.lifecycle == "active":
            return self._selected_attempt_for_proposal(proposal)
        fence = self._management_fence(proposal.catalog_scope)
        if proposal.lifecycle != "approved_for_activation":
            raise LearnedRelationError("candidate has not been approved")
        pointer = self._load_pointer(proposal.catalog_scope)
        rebase = proposal.rebase
        if rebase is not None:
            if pointer is None or rebase.expected_pointer_digest != pointer.pointer_digest:
                raise LearnedRelationError("rebase pointer expectation is stale")
            self._rebase_selection_guards(proposal, pointer)
        elif pointer is not None and pointer.selected_version_digest != proposal.parent_catalog_digest:
            conflicted = proposal.model_copy(update={"lifecycle": "activation_conflict"})
            self._replace_proposal(proposal, conflicted, *fence)
            raise LearnedRelationError("candidate parent is no longer selected")
        parent_digest = (
            proposal.parent_catalog_digest if rebase is not None
            else pointer.selected_version_digest if pointer is not None else None
        )
        if pointer is None and self._base_parent_locator is not None:
            self._verified_base_parent(proposal.parent_catalog_digest)
            parent_digest = proposal.parent_catalog_digest
        if proposal.entity_type is not None:
            if pointer is None or parent_digest is None:
                raise LearnedRelationError("subtype requires a selected learned parent")
            version = _subtype_child_version(proposal, self._require_version(parent_digest))
        else:
            version = OntologyCatalogVersion.create(
                catalog_scope=proposal.catalog_scope,
                catalog_digest=self._catalog_content_digest(proposal),
                parent_version_digest=parent_digest,
                relation_ids=learned_overlay_relation_ids(proposal.require_relation().relation_id),
                introduced_proposal_id=proposal.proposal_id,
            )
        self._write_version(version, *fence)
        attempt = OntologyActivation.create(
            schema_version=1, catalog_scope=proposal.catalog_scope,
            operation="activate_candidate", proposal_id=proposal.proposal_id,
            target_version_digest=version.version_digest,
            expected_pointer_digest=(pointer.pointer_digest if pointer else None),
            expected_pointer_sequence=(pointer.activation_sequence if pointer else None),
            authorizing_decision_digest=self._fenced_decision(
                self._decision_digest(policy=policy, proposal=proposal), fence,
            ),
            status="prepared",
        )
        self._write_attempt(attempt, *fence)
        selected = self._select(attempt=attempt, expected_pointer=pointer, management_fence=fence)
        active = proposal.model_copy(update={"lifecycle": "active"})
        self._replace_proposal(proposal, active)
        self._replay(active, version)
        return selected

    def select_prior_version(self, *, catalog_scope: AgentLocalCatalogScope, target_version_digest: str,
                             principal_id: str, agent_id: str) -> OntologyActivation:
        self._require_bound_scope(catalog_scope)
        policy = self._policy_for_scope(catalog_scope)
        if (principal_id, agent_id) != (policy.owner_principal_id, policy.owner_agent_id):
            raise LearnedRelationError("catalog owner authorization is required")
        pointer = self._load_pointer(catalog_scope)
        if pointer is None:
            raise LearnedRelationError("catalog has no selected version")
        if target_version_digest == pointer.selected_version_digest:
            return self._require_attempt(pointer.selected_attempt_id)
        fence = self._management_fence(catalog_scope)
        if not self._is_ancestor(
                catalog_scope, current=pointer.selected_version_digest, target=target_version_digest):
            raise LearnedRelationError("rollback target is not a selected ancestor")
        if not self._was_selected_in_scope(catalog_scope, target_version_digest):
            raise LearnedRelationError("rollback target has no selected history")
        attempt = OntologyActivation.create(
            schema_version=1, catalog_scope=catalog_scope, operation="select_prior_version",
            proposal_id=None, target_version_digest=target_version_digest,
            expected_pointer_digest=pointer.pointer_digest,
            expected_pointer_sequence=pointer.activation_sequence,
            authorizing_decision_digest=self._fenced_decision(
                self._rollback_decision_digest(policy=policy, target=target_version_digest), fence,
            ),
            status="prepared",
        )
        self._write_attempt(attempt, *fence)
        return self._select(attempt=attempt, expected_pointer=pointer, management_fence=fence)

    def status(self, scope: AgentLocalCatalogScope) -> dict[str, object]:
        self._require_bound_scope(scope)
        pointer = self._load_pointer(scope)
        proposals = [self._decode_proposal(record) for record in self._plane.list_records(source_kind=_KIND_PROPOSAL)]
        outcomes: dict[str, int] = {}
        latest_error: tuple[datetime, str] | None = None
        for record in self._plane.list_records(source_kind=_KIND_REPLAY):
            if record.content.get("scope_key") != self._scope_key(scope):
                continue
            outcome = record.content.get("outcome")
            if isinstance(outcome, str):
                outcomes[outcome] = outcomes.get(outcome, 0) + 1
                # Status is intentionally an operational summary.  The
                # receipt retains source coordinates for recovery, but public
                # status exposes only this closed outcome category.
                if outcome in {"abstained", "revoked", "deleted"} and (
                    latest_error is None or record.timestamp > latest_error[0]
                ):
                    latest_error = (record.timestamp, f"replay_{outcome}")
        return {
            "active_catalog_digest": None if pointer is None else self._require_version(pointer.selected_version_digest).catalog_digest,
            "active_version_digest": None if pointer is None else pointer.selected_version_digest,
            "activation_sequence": None if pointer is None else pointer.activation_sequence,
            **({"selected_attempt_id": pointer.selected_attempt_id} if pointer is not None else {}),
            "candidate_count": len([item for item in proposals if item and item.catalog_scope == scope]),
            "candidate_ids": tuple(
                item.proposal_id for item in proposals
                if item is not None and item.catalog_scope == scope
            ),
            "replay_outcomes": outcomes,
            "last_error": None if latest_error is None else latest_error[1],
        }

    def recover(self, scope: AgentLocalCatalogScope) -> None:
        """Finish published evaluations and interrupted selection for one scope.

        A durable evaluation can finish publication without executing inference.
        A prepared selection must win its pointer CAS before becoming selected.
        If the pointer already names the attempt, finalize selection and retry
        its ordinary replay.
        """
        self._require_bound_scope(scope)
        for record in self._plane.list_records(source_kind=_KIND_PROPOSAL):
            proposal = self._decode_proposal(record)
            if (
                proposal is not None
                and proposal.proposal_id == record.memory_id
                and proposal.catalog_scope == scope
                and proposal.lifecycle in {"evaluating", "evaluated"}
                and record.domain == MemoryDomain.EXECUTION
                and record.status == CommitStatus.COMMITTED
                and record.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
            ):
                with suppress(CatalogManagementUnavailable):
                    self._finish_evaluation_publication(proposal, *self._management_fence(scope))

        attempts = []
        for record in self._plane.list_records(source_kind=_KIND_ATTEMPT):
            try:
                attempt = OntologyActivation.model_validate(record.content["activation"])
            except (KeyError, TypeError, ValueError):
                continue
            if attempt.catalog_scope == scope:
                attempts.append(attempt)
        for attempt in attempts:
            if attempt.status == "prepared":
                self._recover_prepared(attempt)
        pointer = self._load_pointer(scope)
        if pointer is None:
            return
        selected = self._require_attempt(pointer.selected_attempt_id)
        if selected.status == "prepared":
            self._finalize_selected(selected)
            selected = self._require_attempt(selected.attempt_id)
        if selected.status != "selected" or selected.target_version_digest != pointer.selected_version_digest:
            raise LearnedRelationError("selected catalog activation is invalid")
        if selected.operation == "activate_candidate":
            if selected.proposal_id is None:
                raise LearnedRelationError("activation proposal is unavailable")
            proposal = self._require_proposal(selected.proposal_id)
            if proposal.lifecycle == "approved_for_activation":
                self._replace_proposal(proposal, proposal.model_copy(update={"lifecycle": "active"}))
                proposal = self._require_proposal(proposal.proposal_id)
            if proposal.lifecycle != "active":
                raise LearnedRelationError("selected activation proposal is invalid")
            self._replay(proposal, self._require_version(selected.target_version_digest))

    def _replay(self, proposal: OntologyChangeProposal, version: OntologyCatalogVersion) -> None:
        if proposal.rebase is not None:
            # Rebase fixes selection metadata. Keep old evidence's historical fact pins.
            return
        for evidence in proposal.evidence:
            operation_id = "ontology-replay:" + _digest(b"memorii.learned-ontology.replay.v1", {
                "source_id": evidence.source_id, "source_digest": evidence.source_digest,
                "scope": proposal.catalog_scope.model_dump(mode="json"), "catalog_digest": version.catalog_digest,
                "reason": proposal.proposal_id})
            if self._plane.get_record(operation_id) is not None:
                continue
            outcome = self._replay_writer.replay_retained_source(
                source_id=evidence.source_id, source_digest=evidence.source_digest,
                catalog_scope=proposal.catalog_scope, catalog_digest=version.catalog_digest,
                replay_operation_id=operation_id,
            )
            record = CanonicalMemoryRecord(memory_id=operation_id, domain=MemoryDomain.EXECUTION,
                text=outcome, content={"source_id": evidence.source_id, "outcome": outcome,
                "catalog_digest": version.catalog_digest,
                "scope_key": self._scope_key(proposal.catalog_scope)}, status=CommitStatus.COMMITTED,
                source_kind=_KIND_REPLAY, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
                timestamp=datetime.now(UTC))
            with suppress(MemoryPlaneRevisionConflictError):
                self._plane.conditionally_write_records((record,), preconditions=(RecordAbsentPrecondition(memory_id=operation_id),))

    def _select(
        self, *, attempt: OntologyActivation, expected_pointer: CatalogPointer | None,
        management_fence: tuple[RecordDigestPrecondition, ...] = (),
    ) -> OntologyActivation:
        next_pointer = CatalogPointer.create(catalog_scope=attempt.catalog_scope,
            selected_version_digest=attempt.target_version_digest,
            selected_attempt_id=attempt.attempt_id,
            activation_sequence=1 if expected_pointer is None else expected_pointer.activation_sequence + 1)
        record = self._pointer_record(next_pointer)
        persisted = self._plane.get_record(record.memory_id)
        if persisted is not None:
            try:
                existing = CatalogPointer.model_validate(persisted.content["pointer"])
            except (KeyError, TypeError, ValueError) as exc:
                raise LearnedRelationError("catalog pointer is invalid") from exc
            if existing == next_pointer:
                self._finalize_selected(attempt)
                return self._require_attempt(attempt.attempt_id)
            if expected_pointer is not None and existing != expected_pointer:
                raise LearnedRelationError("activation pointer expectation is stale")
        if expected_pointer is not None and persisted is None:
            raise LearnedRelationError("catalog pointer is unavailable")
        if (expected_pointer is None) != (attempt.expected_pointer_digest is None):
            raise LearnedRelationError("activation pointer expectation is invalid")
        if expected_pointer is not None and (
            attempt.expected_pointer_digest != expected_pointer.pointer_digest
            or attempt.expected_pointer_sequence != expected_pointer.activation_sequence
        ):
            raise LearnedRelationError("activation pointer expectation is stale")
        condition = (
            RecordAbsentPrecondition(memory_id=record.memory_id)
            if expected_pointer is None or persisted is None
            else RecordDigestPrecondition(memory_id=record.memory_id, expected_digest=record_digest(persisted))
        )
        parent_guards = ()
        proposal = self._require_proposal(attempt.proposal_id) if attempt.proposal_id is not None else None
        if proposal is not None and proposal.rebase is not None:
            if expected_pointer is None:
                raise LearnedRelationError("rebase pointer expectation is unavailable")
            version = self._require_version(attempt.target_version_digest)
            if (
                version.parent_version_digest != proposal.parent_catalog_digest
                or version.catalog_digest != self._catalog_content_digest(proposal)
                or version.introduced_proposal_id != proposal.proposal_id
            ):
                raise LearnedRelationError("rebased catalog does not match its evaluated proposal")
            parent_guards = self._rebase_selection_guards(proposal, expected_pointer)
        elif expected_pointer is None and self._base_parent_locator is not None:
            version = self._require_version(attempt.target_version_digest)
            if version.parent_version_digest is None:
                raise LearnedRelationError("candidate lacks an exact packaged parent")
            parent_guards = self._verified_base_parent(version.parent_version_digest)
        try:
            self._plane.conditionally_write_records(
                (record,), preconditions=(condition, *management_fence, *parent_guards),
                transaction_precondition=self._validate_management_host if management_fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(attempt.catalog_scope, management_fence)
            raise LearnedRelationError("catalog pointer compare-and-swap conflicted") from exc
        self._finalize_selected(attempt)
        return self._require_attempt(attempt.attempt_id)

    def _rebase_selection_guards(
        self, proposal: OntologyChangeProposal, pointer: CatalogPointer,
    ) -> tuple[RecordDigestPrecondition, ...]:
        if (
            proposal.rebase is None or proposal.rebase.expected_pointer_digest != pointer.pointer_digest
            or proposal.rebase.legacy_version_digest != pointer.selected_version_digest
        ):
            raise LearnedRelationError("rebase pointer expectation is stale")
        original, guards = self._verified_rebase_origin(pointer)
        if (
            proposal.parent_catalog_digest != original.parent_catalog_digest
            or proposal.relation != original.relation or proposal.evidence != original.evidence
        ):
            raise LearnedRelationError("rebase origin does not match the evaluated edit")
        return guards

    def _recover_prepared(self, attempt: OntologyActivation) -> None:
        pointer = self._load_pointer(attempt.catalog_scope)
        if pointer is not None and pointer.selected_attempt_id == attempt.attempt_id:
            self._finalize_selected(attempt)
            return
        try:
            fence = self._management_fence(attempt.catalog_scope)
        except CatalogManagementUnavailable:
            return
        if fence and not self._prepared_decision_matches(attempt, fence):
            self._replace_attempt(attempt, attempt.model_copy(update={"status": "abandoned"}))
            return
        expected_matches = (
            (pointer is None and attempt.expected_pointer_digest is None)
            or (
                pointer is not None
                and attempt.expected_pointer_digest == pointer.pointer_digest
                and attempt.expected_pointer_sequence == pointer.activation_sequence
            )
        )
        if expected_matches:
            try:
                self._select(attempt=attempt, expected_pointer=pointer, management_fence=fence)
                return
            except CatalogManagementUnavailable:
                return
            except LearnedRelationError:
                pass
        abandoned = attempt.model_copy(update={"status": "abandoned"})
        self._replace_attempt(attempt, abandoned)
        if attempt.operation == "activate_candidate" and attempt.proposal_id is not None:
            proposal = self._require_proposal(attempt.proposal_id)
            if proposal.lifecycle == "approved_for_activation":
                self._replace_proposal(proposal, proposal.model_copy(update={"lifecycle": "activation_conflict"}), *fence)

    def _finalize_selected(self, attempt: OntologyActivation) -> None:
        current = self._require_attempt(attempt.attempt_id)
        if current.status == "selected":
            return
        if current.status != "prepared":
            raise LearnedRelationError("activation cannot be selected")
        self._replace_attempt(current, current.model_copy(update={"status": "selected"}))

    def _selected_attempt_for_proposal(self, proposal: OntologyChangeProposal) -> OntologyActivation:
        pointer = self._load_pointer(proposal.catalog_scope)
        if pointer is None:
            raise LearnedRelationError("active proposal has no selected pointer")
        attempt = self._require_attempt(pointer.selected_attempt_id)
        if (
            attempt.status != "selected"
            or attempt.operation != "activate_candidate"
            or attempt.proposal_id != proposal.proposal_id
        ):
            raise LearnedRelationError("active proposal selection is invalid")
        return attempt

    def _is_ancestor(self, scope: AgentLocalCatalogScope, *, current: str, target: str) -> bool:
        seen: set[str] = set()
        cursor = current
        while cursor not in seen:
            seen.add(cursor)
            version = self._require_version(cursor)
            if version.parent_version_digest == target:
                return True
            if version.parent_version_digest is None:
                return False
            cursor = version.parent_version_digest
        return False

    def _was_selected_in_scope(self, scope: AgentLocalCatalogScope, target: str) -> bool:
        for record in self._plane.list_records(source_kind=_KIND_ATTEMPT):
            try:
                attempt = OntologyActivation.model_validate(record.content["activation"])
            except (KeyError, TypeError, ValueError):
                continue
            if attempt.catalog_scope == scope and attempt.target_version_digest == target and attempt.status == "selected":
                return True
        return False

    @staticmethod
    def _decision_digest(*, policy: ActivationPolicy, proposal: OntologyChangeProposal) -> str:
        return _digest(b"memorii.learned-ontology.owner-decision.v1", {
            "principal_id": policy.owner_principal_id, "agent_id": policy.owner_agent_id,
            "proposal_id": proposal.proposal_id,
            "evaluation_digest": proposal.evaluation.evaluation_digest if proposal.evaluation else None,
        })

    @staticmethod
    def _rollback_decision_digest(*, policy: ActivationPolicy, target: str) -> str:
        return _digest(b"memorii.learned-ontology.owner-rollback-decision.v1", {
            "principal_id": policy.owner_principal_id, "agent_id": policy.owner_agent_id,
            "target_version_digest": target,
        })

    @staticmethod
    def _fenced_decision(decision: str, fence: tuple[RecordDigestPrecondition, ...]) -> str:
        if not fence:
            return decision
        return _digest(b"memorii.learned-ontology.fenced-decision.v1", {
            "decision": decision,
            "grant_record": fence[0].memory_id,
            "grant_digest": fence[0].expected_digest,
        })

    def _prepared_decision_matches(
        self, attempt: OntologyActivation, fence: tuple[RecordDigestPrecondition, ...],
    ) -> bool:
        policy = self._policy_for_scope(attempt.catalog_scope)
        if attempt.operation == "activate_candidate":
            if attempt.proposal_id is None:
                return False
            proposal = self._require_proposal(attempt.proposal_id)
            if proposal.lifecycle != "approved_for_activation" or proposal.catalog_scope != attempt.catalog_scope:
                return False
            decision = self._decision_digest(policy=policy, proposal=proposal)
        else:
            decision = self._rollback_decision_digest(policy=policy, target=attempt.target_version_digest)
        return self._fenced_decision(decision, fence) == attempt.authorizing_decision_digest

    def _require_unchanged_fence(
        self, scope: AgentLocalCatalogScope, fence: tuple[RecordDigestPrecondition, ...],
    ) -> None:
        if fence and self._management_fence(scope) != fence:
            raise CatalogManagementUnavailable("catalog management changed before the write")

    @staticmethod
    def _scope_key(scope: AgentLocalCatalogScope) -> str:
        return contract_digest(b"memorii.learned-ontology.learned-scope-key.v1", scope.model_dump(mode="json"))

    def _proposal_record(self, item: OntologyChangeProposal) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(memory_id=item.proposal_id, domain=MemoryDomain.EXECUTION, text=item.lifecycle,
            content={"proposal": item.model_dump(mode="json")}, status=CommitStatus.COMMITTED,
            source_kind=_KIND_PROPOSAL, visibility=MemoryRecordVisibility.INTERNAL_CONTROL, timestamp=datetime.now(UTC))

    def _version_record(self, item: OntologyCatalogVersion) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(memory_id="learned-catalog-version:" + item.version_digest, domain=MemoryDomain.EXECUTION,
            text="", content={"version": item.model_dump(mode="json")}, status=CommitStatus.COMMITTED,
            source_kind=_KIND_VERSION, visibility=MemoryRecordVisibility.INTERNAL_CONTROL, timestamp=datetime.now(UTC))

    def _pointer_record(self, item: CatalogPointer) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(memory_id="learned-catalog-pointer:" + self._scope_key(item.catalog_scope), domain=MemoryDomain.EXECUTION,
            text="", content={"pointer": item.model_dump(mode="json")}, status=CommitStatus.COMMITTED,
            source_kind=_KIND_POINTER, visibility=MemoryRecordVisibility.INTERNAL_CONTROL, timestamp=datetime.now(UTC))

    def _attempt_record(self, item: OntologyActivation) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(memory_id=item.attempt_id, domain=MemoryDomain.EXECUTION, text=item.status,
            content={"activation": item.model_dump(mode="json")}, status=CommitStatus.COMMITTED,
            source_kind=_KIND_ATTEMPT, visibility=MemoryRecordVisibility.INTERNAL_CONTROL, timestamp=datetime.now(UTC))

    def _write_proposal(self, item: OntologyChangeProposal, *fence: RecordDigestPrecondition) -> None:
        try:
            self._plane.conditionally_write_records(
                (self._proposal_record(item),),
                preconditions=(RecordAbsentPrecondition(memory_id=item.proposal_id), *fence),
                transaction_precondition=self._validate_management_host if fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(item.catalog_scope, fence)
            if self._require_proposal(item.proposal_id) != item:
                raise LearnedRelationError("proposal identity collides") from exc

    def _replace_proposal(
        self, old: OntologyChangeProposal, new: OntologyChangeProposal, *fence: RecordDigestPrecondition,
    ) -> None:
        persisted = self._plane.get_record(old.proposal_id)
        predecessor = self._decode_proposal(persisted)
        if persisted is None or predecessor is None:
            raise LearnedRelationError("proposal is unavailable")
        if predecessor != old:
            raise _ProposalLifecycleConflict("proposal lifecycle conflicted")
        record = self._proposal_record(new).model_copy(update={"memory_id": old.proposal_id})
        try:
            self._plane.conditionally_write_records(
                (record,),
                preconditions=(
                    RecordDigestPrecondition(memory_id=old.proposal_id, expected_digest=record_digest(persisted)),
                    *fence,
                ),
                transaction_precondition=self._validate_management_host if fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(old.catalog_scope, fence)
            raise _ProposalLifecycleConflict("proposal lifecycle conflicted") from exc

    def _write_version(self, item: OntologyCatalogVersion, *fence: RecordDigestPrecondition) -> None:
        record = self._version_record(item)
        try:
            self._plane.conditionally_write_records(
                (record,), preconditions=(RecordAbsentPrecondition(memory_id=record.memory_id), *fence),
                transaction_precondition=self._validate_management_host if fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(item.catalog_scope, fence)
            if self._require_version(item.version_digest) != item:
                raise LearnedRelationError("catalog version identity collides") from exc

    def _write_attempt(self, item: OntologyActivation, *fence: RecordDigestPrecondition) -> None:
        try:
            self._plane.conditionally_write_records(
                (self._attempt_record(item),), preconditions=(RecordAbsentPrecondition(memory_id=item.attempt_id), *fence),
                transaction_precondition=self._validate_management_host if fence else None,
            )
        except MemoryPlaneRevisionConflictError as exc:
            self._require_unchanged_fence(item.catalog_scope, fence)
            if self._require_attempt(item.attempt_id) != item:
                raise LearnedRelationError("activation identity collides") from exc

    def _replace_attempt(self, old: OntologyActivation, new: OntologyActivation) -> None:
        persisted = self._plane.get_record(old.attempt_id)
        if persisted is None:
            raise LearnedRelationError("activation is unavailable")
        try:
            self._plane.conditionally_write_records((self._attempt_record(new),), preconditions=(RecordDigestPrecondition(memory_id=old.attempt_id, expected_digest=record_digest(persisted)),))
        except MemoryPlaneRevisionConflictError as exc:
            raise LearnedRelationError("activation finalization conflicted") from exc

    def _require_proposal(self, identifier: str) -> OntologyChangeProposal:
        record = self._plane.get_record(identifier)
        proposal = self._decode_proposal(record) if record is not None else None
        if proposal is None:
            raise LearnedRelationError("proposal is unavailable")
        return proposal

    @staticmethod
    def _decode_proposal(record: CanonicalMemoryRecord | None) -> OntologyChangeProposal | None:
        try:
            return None if record is None or record.source_kind != _KIND_PROPOSAL else OntologyChangeProposal.model_validate(record.content["proposal"])
        except (KeyError, TypeError, ValueError):
            return None

    def _require_version(self, digest: str) -> OntologyCatalogVersion:
        record = self._plane.get_record("learned-catalog-version:" + digest)
        try:
            if record is None or record.source_kind != _KIND_VERSION:
                raise ValueError
            return OntologyCatalogVersion.model_validate(record.content["version"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LearnedRelationError("catalog version is unavailable") from exc

    def _load_pointer(self, scope: AgentLocalCatalogScope) -> CatalogPointer | None:
        record = self._plane.get_record("learned-catalog-pointer:" + self._scope_key(scope))
        if record is None:
            return None
        try:
            pointer = CatalogPointer.model_validate(record.content["pointer"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LearnedRelationError("catalog pointer is invalid") from exc
        if pointer.catalog_scope != scope:
            raise LearnedRelationError("catalog pointer scope is invalid")
        return pointer

    def _require_attempt(self, identifier: str) -> OntologyActivation:
        record = self._plane.get_record(identifier)
        try:
            if record is None or record.source_kind != _KIND_ATTEMPT:
                raise ValueError
            return OntologyActivation.model_validate(record.content["activation"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LearnedRelationError("activation is unavailable") from exc


class LearnedRelationCandidateService:
    """Admit registered edits from retained recurrence or owner evidence."""

    def __init__(
        self, *, memory_plane: MemoryPlaneService, runtime: LearnedRelationRuntime,
        evaluator: RegisteredPairedEvaluator | None = None,
        job_shadowing_evaluator: RegisteredPairedEvaluator | None = None,
        subtype_evaluator: RegisteredPairedEvaluator | None = None,
    ) -> None:
        self._plane = memory_plane
        self._runtime = runtime
        self._recurrence = CoverageRecurrenceRepository(memory_plane)
        self._gaps = VerifiedCoverageGapRepository(memory_plane)
        self._observations = CoverageObservationRepository(memory_plane)
        self._evaluator = evaluator
        self._job_shadowing_evaluator = job_shadowing_evaluator
        self._subtype_evaluator = subtype_evaluator

    def _registered_evaluator(self, relation_id: LearnedRelationId) -> RegisteredPairedEvaluator | None:
        return self._job_shadowing_evaluator if relation_id == "job_shadows" else self._evaluator

    @staticmethod
    def _relation_for_signature(signature: CoverageGapSignature) -> RegisteredLearnedRelation | None:
        if not isinstance(signature, RelationGapSignature):
            return None
        relation = registered_learned_relation(signature.normalized_relation_meaning)
        if relation is None or signature != RelationGapSignature.create(
            normalized_relation_meaning=relation.relation_id, subject_type_id="Person", object_type_id="Person",
            domain_id="organization", evidence_rule_id="direct_assertion:v1",
        ):
            return None
        return relation

    def supports_recurrence(self, group_id: str) -> bool:
        group = self._recurrence.load(group_id)
        return group is not None and self._relation_for_signature(group.signature) is not None

    def author_relation(
        self,
        request: LearnedRelationAuthoringRequest,
        *,
        scope: AgentLocalCatalogScope,
        evidence: OntologyEvidenceReference,
    ) -> OntologyChangeProposal:
        registered = registered_learned_relation(request.relation.relation_id)
        if (
            registered is None
            or registered.relation_id != "job_shadows"
            or request.relation.description != registered.definition
            or evidence.source_id != request.source_id
        ):
            raise LearnedRelationError("authored declaration is not registered")
        evaluator = self._registered_evaluator(registered.relation_id)
        if evaluator is None:
            raise EvaluationRetryUnavailable("the registered evaluator is unavailable")
        proposal = OntologyChangeProposal.create(
            catalog_scope=scope, parent_catalog_digest=request.parent_version_digest,
            relation=request.relation, evidence=(evidence,),
        )
        return self._runtime._run_registered_evaluation(
            proposal, evaluator, self._runtime._management_fence(scope),
        )

    def author_subtype(
        self, request: LearnedEntitySubtypeAuthoringRequest, *, scope: AgentLocalCatalogScope,
        evidence: OntologyEvidenceReference,
    ) -> OntologyChangeProposal:
        if evidence.source_id != request.source_id:
            raise LearnedRelationError("authored subtype lacks matching source evidence")
        evaluator = self._subtype_evaluator
        if evaluator is None:
            raise EvaluationRetryUnavailable("the registered subtype evaluator is unavailable")
        pointer = self._runtime._load_pointer(scope)
        if pointer is None or pointer.selected_version_digest != request.parent_version_digest:
            raise LearnedRelationError("authored subtype requires the currently selected parent")
        proposal = OntologyChangeProposal.create_subtype(
            catalog_scope=scope, parent_catalog_digest=request.parent_version_digest,
            entity_type=request.entity_type, evidence=(evidence,),
        )
        _subtype_child_version(proposal, self._runtime._require_version(pointer.selected_version_digest))
        return self._runtime._run_registered_evaluation(proposal, evaluator, self._runtime._management_fence(scope))

    def admit_recurrence(
        self, *, group_id: str, authenticated: AuthenticatedPrincipalAgent,
        recovery_proposals: set[str] | None = None,
    ) -> OntologyChangeProposal:
        group = self._recurrence.load(group_id)
        if group is None or not group.proposal_eligible:
            raise LearnedRelationError("recurrence group is not eligible")
        registered = self._relation_for_signature(group.signature)
        if registered is None:
            raise LearnedRelationError("recurrence group is outside the frozen relation")
        scope = AgentLocalCatalogScope(
            principal_id=authenticated.principal_id, agent_id=authenticated.agent_id,
        )
        if group.source_scope_digest != recurrence_owner_scope_digest(
            principal_id=authenticated.principal_id,
            agent_id=authenticated.agent_id,
        ):
            raise LearnedRelationError("recurrence group is outside the authenticated owner")
        fence = self._runtime._management_fence(scope)
        durable = self._runtime._current_evaluation_sources is not None
        relation = RelationDeclaration(relation_id=registered.relation_id, description=registered.definition)
        evaluator = self._registered_evaluator(registered.relation_id)
        if durable:
            if evaluator is None or group.catalog_scope != CatalogAuthorityScope(schema_version=1, kind="base"):
                raise EvaluationRetryUnavailable("the originally observed packaged evaluator is unavailable")
            identity = OntologyChangeProposal._relation_identity(scope, group.catalog_digest, relation)
            proposal_digest = _digest(b"memorii.learned-ontology.change-proposal.v1", identity)
            existing = self._plane.get_record(f"ocp_{proposal_digest}")
            if existing is not None:
                proposal = self._runtime._require_proposal(existing.memory_id)
                if recovery_proposals is not None:
                    if proposal.proposal_id in recovery_proposals:
                        return proposal
                    recovery_proposals.add(proposal.proposal_id)
                return self._runtime._run_registered_evaluation(
                    proposal, evaluator, fence,
                )
        evidence: list[OntologyEvidenceReference] = []
        evidence_sessions: set[str] = set()
        for evidence_id in group.evidence_ids:
            gap = self._gaps.load(evidence_id)
            if gap is None or (
                gap.catalog_scope != group.catalog_scope
                or gap.catalog_digest != group.catalog_digest
                or gap.signature != group.signature
            ):
                raise LearnedRelationError("recurrence evidence is invalid")
            observation = self._observations.load(gap.observation_id)
            if observation is None or (
                observation.observation_digest != gap.observation_digest
                or observation.source_id == ""
                or observation.source_digest != gap.source_digest
                or observation.source_scope_digest != gap.source_scope_digest
                or observation.origin_lineage_digest != gap.origin_lineage_digest
                or (observation.principal_id, observation.agent_id)
                != (authenticated.principal_id, authenticated.agent_id)
                or observation.catalog_scope != group.catalog_scope
                or observation.catalog_digest != group.catalog_digest
            ):
                raise LearnedRelationError("recurrence observation is invalid")
            source = self._plane.get_record(observation.source_id)
            if source is None or source.source_kind != "semantic_ingestion_source":
                raise LearnedRelationError("retained recurrence source is unavailable")
            try:
                from memorii.core.memory_evolution.admission import source_admission_source_digest
                source_digest = source_admission_source_digest(source)
            except (TypeError, ValueError):
                raise LearnedRelationError("retained recurrence source is invalid") from None
            if source_digest != gap.source_digest:
                raise LearnedRelationError("retained recurrence source is invalid")
            if registered.relation_id == "job_shadows":
                roles = direct_learned_relation_roles(source.text, relation=registered)
                if roles is None or is_withheld_job_shadowing_pair(roles):
                    continue
                if gap.session_id is not None:
                    evidence_sessions.add(gap.session_id)
            evidence.append(OntologyEvidenceReference(
                source_id=observation.source_id, source_digest=gap.source_digest,
                origin_lineage_digest=gap.origin_lineage_digest,
                source_scope_digest=gap.source_scope_digest,
            ))
        lineage_count = len({item.origin_lineage_digest for item in evidence})
        if registered.relation_id == "job_shadows":
            if lineage_count < 3 or len(evidence_sessions) < 2:
                raise EvaluationRetryUnavailable("registered recurrence needs eligible independent evidence")
        elif lineage_count < 3 or len(evidence) != len(group.evidence_ids):
            raise LearnedRelationError("recurrence evidence is not independent")
        pointer = self._runtime._load_pointer(scope) if not durable else None
        parent_digest = group.catalog_digest if pointer is None else pointer.selected_version_digest
        proposal = OntologyChangeProposal.create(
            catalog_scope=scope, parent_catalog_digest=parent_digest,
            relation=relation,
            evidence=tuple(evidence),
        )
        if durable:
            if evaluator is None or group.catalog_scope != CatalogAuthorityScope(schema_version=1, kind="base"):
                raise EvaluationRetryUnavailable("the originally observed packaged evaluator is unavailable")
            if recovery_proposals is not None:
                recovery_proposals.add(proposal.proposal_id)
            return self._runtime._run_registered_evaluation(proposal, evaluator, fence)
        try:
            existing = self._runtime._require_proposal(proposal.proposal_id)
        except LearnedRelationError:
            existing = None
        if existing is None:
            try:
                existing = self._runtime._prepare_candidate(proposal, fence)
            except CatalogManagementUnavailable:
                raise
            except LearnedRelationError:
                existing = self._runtime._require_proposal(proposal.proposal_id)
        if (
            existing.catalog_scope != proposal.catalog_scope
            or existing.parent_catalog_digest != proposal.parent_catalog_digest
            or existing.operation != proposal.operation
            or existing.relation != proposal.relation
            or existing.proposal_digest != proposal.proposal_digest
        ):
            raise LearnedRelationError("proposal identity collides")
        if existing.lifecycle != "validated":
            return self._runtime._finish_evaluation_publication(existing, *fence)
        prepared = existing
        self._runtime._require_unchanged_fence(scope, fence)
        if evaluator is None:
            return self._runtime._record_evaluation(
                prepared,
                PairedEvaluation.create(
                    binding_digest="0" * 64, targeted_positive_count=0,
                    targeted_positive_committed_and_read=0, parent_regressions=0,
                    unsupported_or_misleading_failures=0, scope_or_provenance_failures=0,
                    available=False,
                ),
                fence,
            )
        evaluation = evaluator.evaluate(prepared)
        return self._runtime._record_evaluation(
            self._runtime._require_proposal(prepared.proposal_id), evaluation, fence,
        )

    def recover_rebases(
        self, *, scope: AgentLocalCatalogScope, recovery_proposals: set[str] | None = None,
    ) -> None:
        """Advance already anchored owner work without requiring discovery."""
        if self._evaluator is None or self._runtime._current_evaluation_sources is None:
            return
        for record in self._plane.list_records(source_kind=_EVALUATION_HEAD_KIND):
            head = _EvaluationAttempt.model_validate(record.content.get("attempt"))
            if head.catalog_scope != scope:
                continue
            proposal = self._runtime._require_proposal(head.proposal_id)
            if proposal.lifecycle not in {"validated", "evaluation_unavailable"}:
                continue
            if proposal.entity_type is not None:
                evaluator = self._subtype_evaluator
            elif proposal.rebase is not None or proposal.require_relation().relation_id == "job_shadows":
                evaluator = self._registered_evaluator(proposal.require_relation().relation_id)
            else:
                continue
            if evaluator is None:
                continue
            if recovery_proposals is not None:
                recovery_proposals.add(proposal.proposal_id)
            with suppress(CatalogManagementUnavailable, EvaluationRetryUnavailable):
                self._runtime._run_registered_evaluation(
                    proposal, evaluator, self._runtime._management_fence(scope),
                )


def learned_runtime_bundle_digest(version: OntologyCatalogVersion) -> str:
    """The closed runtime coordinate for the single supported learned bundle.

    The first learned relation intentionally reuses the established direct
    Person-to-Person runtime family.  Its digest names the immutable version
    and relation declaration, rather than a mutable process-local callback.
    """
    relation = learned_overlay_relation(version.relation_ids)
    if relation is None:
        raise LearnedRelationError("learned catalog runtime is unavailable")
    if version.type_registry_digest is not None:
        return _digest(b"memorii.learned-ontology.subtype-runtime-bundle.v1", {
            "version_digest": version.version_digest, "catalog_digest": version.catalog_digest,
            "type_registry_digest": version.type_registry_digest, "relation_ids": version.relation_ids,
        })
    return _digest(
        f"memorii.learned-ontology.{relation.relation_id}-runtime-bundle.v1".encode(),
        {
            "version_digest": version.version_digest,
            "catalog_digest": version.catalog_digest,
            "relation_id": relation.relation_id,
            "subject_type": "Person",
            "object_type": "Person",
            "cardinality": "multi",
            "evidence_rule_id": "direct_assertion",
        },
    )


def _require_agent_owner(
    *, scope: AgentLocalCatalogScope, authenticated: AuthenticatedPrincipalAgent,
) -> None:
    if (authenticated.principal_id, authenticated.agent_id) != (
        scope.principal_id,
        scope.agent_id,
    ):
        raise LearnedRelationError("catalog owner authorization is required")


def _record_for(
    records: tuple[CanonicalMemoryRecord, ...] | list[CanonicalMemoryRecord], memory_id: str,
) -> CanonicalMemoryRecord | None:
    return next((record for record in records if record.memory_id == memory_id), None)


def _require_control_record(
    record: CanonicalMemoryRecord | None, *, source_kind: str,
) -> CanonicalMemoryRecord:
    if (
        record is None
        or record.domain != MemoryDomain.EXECUTION
        or record.status != CommitStatus.COMMITTED
        or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or record.source_kind != source_kind
    ):
        raise LearnedRelationError("learned catalog control state is invalid")
    return record


def learned_catalog_pointer_memory_id(scope: AgentLocalCatalogScope) -> str:
    return "learned-catalog-pointer:" + contract_digest(
        b"memorii.learned-ontology.learned-scope-key.v1", scope.model_dump(mode="json")
    )


def learned_catalog_version_memory_id(version: OntologyCatalogVersion | str) -> str:
    """Return the persisted coordinate for one immutable learned version."""
    digest = version if isinstance(version, str) else version.version_digest
    return "learned-catalog-version:" + digest


def locate_selected_learned_catalog(
    records: tuple[CanonicalMemoryRecord, ...] | list[CanonicalMemoryRecord],
    *, scope: AgentLocalCatalogScope, authenticated: AuthenticatedPrincipalAgent,
) -> tuple[OntologyCatalogVersion, CatalogPointer]:
    """Resolve one owner-authorized active learned version from persisted state."""
    _require_agent_owner(scope=scope, authenticated=authenticated)
    pointer_record = _require_control_record(
        _record_for(records, learned_catalog_pointer_memory_id(scope)), source_kind=_KIND_POINTER,
    )
    try:
        pointer = CatalogPointer.model_validate(pointer_record.content["pointer"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LearnedRelationError("learned catalog control state is invalid") from exc
    if pointer.catalog_scope != scope:
        raise LearnedRelationError("learned catalog control state is invalid")
    version = locate_historical_learned_catalog(
        records, scope=scope, authenticated=authenticated,
        version_id=None, version_digest=pointer.selected_version_digest,
    )
    attempt_record = _require_control_record(
        _record_for(records, pointer.selected_attempt_id), source_kind=_KIND_ATTEMPT,
    )
    try:
        attempt = OntologyActivation.model_validate(attempt_record.content["activation"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LearnedRelationError("learned catalog control state is invalid") from exc
    if (
        attempt.catalog_scope != scope
        or attempt.status != "selected"
        or attempt.target_version_digest != version.version_digest
    ):
        raise LearnedRelationError("learned catalog control state is invalid")
    return version, pointer


def locate_historical_learned_catalog(
    records: tuple[CanonicalMemoryRecord, ...] | list[CanonicalMemoryRecord],
    *, scope: AgentLocalCatalogScope, authenticated: AuthenticatedPrincipalAgent,
    version_id: str | None, version_digest: str,
) -> OntologyCatalogVersion:
    """Resolve a pinned learned version without consulting the current head."""
    _require_agent_owner(scope=scope, authenticated=authenticated)
    record = _require_control_record(
        _record_for(records, learned_catalog_version_memory_id(version_digest)), source_kind=_KIND_VERSION,
    )
    try:
        version = OntologyCatalogVersion.model_validate(record.content["version"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LearnedRelationError("learned catalog version is unavailable") from exc
    if (
        version.catalog_scope != scope
        or version.version_digest != version_digest
        or (version_id is not None and version.version_id != version_id)
    ):
        raise LearnedRelationError("learned catalog version is unavailable")
    if version.entity_type is not None:
        parent_digest = version.parent_version_digest
        registry_digest = version.type_registry_digest
        if parent_digest is None or registry_digest is None:
            raise LearnedRelationError("the pinned subtype parent is unavailable")
        parent_record = _require_control_record(
            _record_for(records, learned_catalog_version_memory_id(parent_digest)), source_kind=_KIND_VERSION,
        )
        try:
            parent = OntologyCatalogVersion.model_validate(parent_record.content["version"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LearnedRelationError("the pinned subtype parent is invalid") from exc
        if (
            parent.catalog_scope != scope or parent.version_digest != parent_digest
            or parent.entity_type is not None or parent.relation_ids != version.relation_ids
            or version.catalog_digest != _subtype_catalog_content_digest(parent_digest, parent.relation_ids, registry_digest)
        ):
            raise LearnedRelationError("the pinned subtype parent is substituted")
    # Fail closed for an invalid active child; no parent fallback is allowed.
    learned_runtime_bundle_digest(version)
    return version


__all__ = [
    "ActivationPolicy", "AgentLocalCatalogScope", "CatalogPointer", "LearnedRelationError", "LearnedRelationRuntime",
    "OntologyActivation", "OntologyCatalogVersion", "OntologyChangeProposal",
    "FrozenMentorsPairedEvaluator", "LearnedRelationCandidateService",
    "IsolatedMentorsEvaluationExecutor", "OntologyEvidenceReference",
    "OrdinarySemanticReplayWriter", "PairedEvaluation", "PairedEvaluationCaseOutcome",
    "PairedEvaluationExecutor", "RegisteredPairedEvaluator",
    "RelationDeclaration", "learned_catalog_pointer_memory_id",
    "learned_runtime_bundle_digest", "locate_historical_learned_catalog",
    "locate_selected_learned_catalog",
]
