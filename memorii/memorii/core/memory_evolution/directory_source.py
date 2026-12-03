"""Authenticated, host-only inputs to governed ownership-source admission."""

from __future__ import annotations

from base64 import b64decode, b64encode
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from re import fullmatch
from typing import TYPE_CHECKING, Annotated, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    DeliveryIdentity,
    OperationFenceBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import RecordDigestPrecondition
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.contracts import TrustPolicySnapshot
    from memorii.core.semantic_ingestion.egress import EgressPolicyProvider

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Coordinate = Annotated[str, Field(min_length=1, max_length=512, pattern=r"^[^\x00-\x1f\x7f]+$")]
OwnershipSourceKind = Literal["directory_tool_completion", "participant_assertion", "anonymous_report"]
DIRECTORY_INVOCATION_RECORD_KIND = "semantic_ingestion_directory_invocation_binding"
OWNERSHIP_SOURCE_FIELD = "authenticated_ownership_source_ctv"
OWNERSHIP_REPORT_FIELD = "retained_ownership_report_ctv"
_BINDING_DOMAIN = b"memorii.semantic-ingestion.ownership-source.v1\0"


class OwnershipSourceDenied(ValueError):
    """An unauthenticated or unauthorized ownership-source delivery."""


class OwnershipSubjectV1(BaseModel):
    """The canonical external identity, independent of spelling and delivery."""

    connector_namespace: _Coordinate
    tenant_partition_id: _Coordinate
    fact_scope: _Coordinate
    kind: Literal["project", "service"]
    external_id: _Coordinate

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @property
    def task_id(self) -> str | None:
        prefix = "task:"
        return self.fact_scope[len(prefix):] if self.fact_scope.startswith(prefix) else None

    def binding_digest(self) -> str:
        return sha256(
            b"memorii.semantic-ingestion.scoped-external-ownership-subject.v1\0"
            + encode_typed_value(self.model_dump(mode="python"))
        ).hexdigest()


class OwnershipSubjectMentionV1(BaseModel):
    """A half-open subject-role span measured in Unicode scalar values."""

    subject: OwnershipSubjectV1
    role: Literal["ownership_subject"] = "ownership_subject"
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=1024)

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_span(self) -> OwnershipSubjectMentionV1:
        if self.end - self.start != len(self.quote):
            raise ValueError("ownership subject span has invalid bounds")
        self.quote.encode("utf-8", errors="strict")
        return self

    def matches(self, text: str) -> bool:
        return self.end <= len(text) and text[self.start:self.end] == self.quote


class _OwnershipSourceV1(BaseModel):
    schema_version: Literal[1] = 1
    enrollment_id: _Coordinate
    delivery_identity: DeliveryIdentity
    retained_message_reference: _Coordinate
    source_time: AwareDatetime
    content_digest: _Digest
    required_scope_set_digest: _Digest
    subject: OwnershipSubjectMentionV1
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    def signed_bytes(self) -> bytes:
        body = _ownership_source_wire(self)
        del body["signature"]
        return _BINDING_DOMAIN + encode_typed_value(body)

    def receipt_digest(self) -> str:
        return sha256(self.signed_bytes() + bytes.fromhex(self.signature)).hexdigest()


class DirectoryToolCompletionV1(_OwnershipSourceV1):
    """An enrolled tool completed this invocation with the bound source bytes."""

    kind: Literal["directory_tool_completion"] = "directory_tool_completion"
    invocation_reference: _Coordinate

    @model_validator(mode="after")
    def validate_project(self) -> DirectoryToolCompletionV1:
        if self.subject.subject.kind != "project":
            raise ValueError("directory result must bind a project subject")
        return self


class HostObservedSourceV1(_OwnershipSourceV1):
    """The enrolled host observed a direct assertion or an unverified report."""

    kind: Literal["participant_assertion", "anonymous_report"]
    split_from_project: OwnershipSubjectMentionV1 | None = None

    @model_validator(mode="after")
    def validate_split_from_project(self) -> HostObservedSourceV1:
        parent = self.split_from_project
        if parent is not None:
            service, project = self.subject.subject, parent.subject
            if (
                self.kind != "participant_assertion"
                or (service.kind, project.kind) != ("service", "project")
                or service.external_id == project.external_id
                or (service.connector_namespace, service.tenant_partition_id, service.fact_scope)
                != (project.connector_namespace, project.tenant_partition_id, project.fact_scope)
                or parent.start < self.subject.end
            ):
                raise ValueError("split source requires two distinct subjects in the same scope")
        return self


OwnershipSourceProof = DirectoryToolCompletionV1 | HostObservedSourceV1


@dataclass(frozen=True)
class OwnershipSourceEnrollment:
    """A current grant returned by the installed host's enrollment resolver."""

    enrollment_id: str
    connector_namespace: str
    fact_scope: str
    delivery_principal_binding_digest: str
    required_scope_set_digest: str
    allowed_kinds: frozenset[OwnershipSourceKind]
    public_key: Ed25519PublicKey
    valid_from: datetime
    expires_at: datetime
    # A host may map a verbatim task reference to the canonical task in fact_scope.
    observed_task_reference: str | None = None


class OwnershipSourceVerifier:
    """Verify exact bytes and the installed host's current source-scope grant."""

    def __init__(
        self,
        resolve: Callable[[str, AuthenticatedIngressContext, datetime], OwnershipSourceEnrollment | None],
    ) -> None:
        self._resolve = resolve

    def verify(
        self, *,
        proof: OwnershipSourceProof,
        original_bytes: bytes,
        ingress: AuthenticatedIngressContext,
        server_time: datetime,
    ) -> str:
        if not isinstance(proof, (DirectoryToolCompletionV1, HostObservedSourceV1)) or not isinstance(
            original_bytes, bytes
        ):
            raise OwnershipSourceDenied("ownership source authority is unavailable")
        try:
            text = original_bytes.decode("utf-8", errors="strict")
            # Revalidate constructed/copy-updated models at the trust boundary.
            proof = type(proof).model_validate(proof.model_dump(mode="python"))
        except ValueError:
            raise OwnershipSourceDenied("ownership source proof is invalid") from None
        principal = ingress.delivery_principal_binding
        scopes = ingress.required_outcome_scopes
        subject = proof.subject.subject
        if (
            server_time.utcoffset() is None
            or proof.delivery_identity.delivery_principal_binding_digest != principal.binding_digest
            or subject.tenant_partition_id != principal.tenant_partition_id
            or not scopes.scopes
            or proof.required_scope_set_digest != scopes.required_scope_set_digest
            or subject.fact_scope not in ingress.current_authorized_scopes.scopes
            or (subject.task_id is not None and (not subject.task_id or subject.fact_scope not in scopes.scopes))
            or not set(scopes.scopes).issubset(ingress.current_authorized_scopes.scopes)
            or sha256(original_bytes).hexdigest() != proof.content_digest
            or not proof.subject.matches(text)
        ):
            raise OwnershipSourceDenied("ownership source authority is unavailable")
        enrollment = self._resolve(proof.enrollment_id, ingress, server_time)
        if (
            enrollment is None
            or enrollment.enrollment_id != proof.enrollment_id
            or enrollment.connector_namespace != subject.connector_namespace
            or enrollment.fact_scope != subject.fact_scope
            or enrollment.delivery_principal_binding_digest != principal.binding_digest
            or enrollment.required_scope_set_digest != scopes.required_scope_set_digest
            or proof.kind not in enrollment.allowed_kinds
            or enrollment.valid_from.utcoffset() is None
            or enrollment.expires_at.utcoffset() is None
            or not enrollment.valid_from <= server_time < enrollment.expires_at
        ):
            raise OwnershipSourceDenied("ownership source authority is unavailable")
        try:
            enrollment.public_key.verify(bytes.fromhex(proof.signature), proof.signed_bytes())
        except InvalidSignature:
            raise OwnershipSourceDenied("ownership source proof is invalid") from None
        if proof.kind == "participant_assertion" and subject.kind == "project":
            incident = _incident_ownership_assertion_spans(text, proof.subject)
            task_reference = enrollment.observed_task_reference or subject.task_id
            if incident is not None and (subject.task_id is None or incident[0] != task_reference):
                raise OwnershipSourceDenied("incident ownership source is outside its authenticated task")
        if isinstance(proof, HostObservedSourceV1) and proof.split_from_project is not None:
            from memorii.core.memory_evolution.governed_entity_statements import governed_entity_statements

            if not any(row.predicate_id == "split_from" for row in governed_entity_statements(VerifiedOwnershipSource(proof, text))):
                raise OwnershipSourceDenied("split source does not contain the authenticated project statement")
        return text


@dataclass(frozen=True)
class VerifiedOwnershipSource:
    """One rechecked host intake plus its exact, unmodified source text."""

    proof: OwnershipSourceProof
    text: str


@dataclass(frozen=True)
class HostOwnershipIntakeAuthority:
    """Ownership ports authenticated as part of production host material."""

    source_verifier: OwnershipSourceVerifier
    egress_policy: EgressPolicyProvider
    trust_policy: TrustPolicySnapshot
    enrollment_authority_digest: str
    egress_authority_digest: str
    report_policy_digest: str
    governed_entity_statements: bool = False
    extraction_model: str | None = None
    extraction_model_release_sha256: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.source_verifier, OwnershipSourceVerifier):
            raise TypeError("ownership intake requires a source verifier")
        if any(fullmatch(r"[0-9a-f]{64}", value) is None for value in (
            self.enrollment_authority_digest, self.egress_authority_digest, self.report_policy_digest,
        )):
            raise ValueError("ownership intake authority digest is invalid")
        if (self.extraction_model is None) != (self.extraction_model_release_sha256 is None):
            raise ValueError("ownership intake requires an extraction model and its release fingerprint together")
        if self.extraction_model is not None and (
            not isinstance(self.extraction_model, str)
            or fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}", self.extraction_model) is None
            or not isinstance(self.extraction_model_release_sha256, str)
            or fullmatch(r"[0-9a-f]{64}", self.extraction_model_release_sha256) is None
        ):
            raise ValueError("ownership intake extraction model release identity is invalid")

    def binding_digest(self) -> str:
        return sha256(b"memorii.semantic-ingestion.host-ownership-authority.v1\0" + encode_typed_value({
            "enrollment_authority_digest": self.enrollment_authority_digest,
            "egress_authority_digest": self.egress_authority_digest,
            "trust_policy_digest": self.trust_policy.snapshot_digest,
            "report_policy_digest": self.report_policy_digest,
            **({"governed_entity_statements": True} if self.governed_entity_statements else {}),
            **({
                "extraction_model": self.extraction_model,
                "extraction_model_release_sha256": self.extraction_model_release_sha256,
            } if self.extraction_model is not None else {}),
        })).hexdigest()


@dataclass(frozen=True)
class OwnershipAssertionSpans:
    """Exact lexical anchors for a proposal, before semantic validation."""

    predicate: tuple[int, int]
    owner: tuple[int, int]


def ownership_source_authority_class(proof: OwnershipSourceProof) -> str | None:
    if isinstance(proof, DirectoryToolCompletionV1):
        return "enrolled_directory"
    if proof.kind == "participant_assertion":
        return "authenticated_participant"
    return None


def is_ownership_person_name(value: str) -> bool:
    words = value.split(" ")
    return 1 <= len(words) <= 4 and all(
        all(part.isalpha() for part in word.replace("-", "'").split("'"))
        for word in words
    )


def _incident_ownership_assertion_spans(
    text: str, subject: OwnershipSubjectMentionV1,
) -> tuple[str, OwnershipAssertionSpans] | None:
    introduction = f"{subject.quote} is a project. "
    prefix = "For incident task "
    sentence_start = len(introduction) if text.startswith(introduction) else 0
    task_start = sentence_start + len(prefix)
    separator = " owner is "
    suffix = " temporarily; this assignment is task-local."
    owner_start = subject.end + len(separator)
    owner_end = len(text) - len(suffix)
    if (
        not text.startswith(prefix, sentence_start)
        or text[subject.start - 2:subject.start] != ", "
        or text[subject.end:owner_start] != separator
        or not text.endswith(suffix)
        or not is_ownership_person_name(text[owner_start:owner_end])
    ):
        return None
    task_reference = text[task_start:subject.start - 2]
    if fullmatch(r"[^\s,]+", task_reference) is None:
        return None
    return task_reference, OwnershipAssertionSpans((subject.end + 1, subject.end + 6), (owner_start, owner_end))


def ownership_assertion_spans(source: VerifiedOwnershipSource) -> OwnershipAssertionSpans | None:
    """Select the approved direct lexical grammar by the authenticated input kind."""
    proof, text = source.proof, source.text
    subject = proof.subject
    if not subject.matches(text):
        return None
    if proof.kind == "directory_tool_completion":
        prefix = "org_directory result: "
        separator = " owner = "
        owner_start, owner_end = subject.end + len(separator), len(text) - 1
        if (
            subject.start == len(prefix)
            and text.startswith(prefix)
            and text[subject.end:owner_start] == separator
            and text.endswith(".")
            and is_ownership_person_name(text[owner_start:owner_end])
        ):
            return OwnershipAssertionSpans((subject.end + 1, subject.end + 6), (owner_start, owner_end))
    elif proof.kind == "participant_assertion" and subject.subject.kind == "project":
        incident = _incident_ownership_assertion_spans(text, subject)
        if incident is not None:
            return incident[1] if subject.subject.task_id is not None else None
        separator = " owns the "
        owner_end = subject.start - len(separator)
        if (
            owner_end > 0
            and text[owner_end:subject.start] == separator
            and text[subject.end:] == " project for now."
            and is_ownership_person_name(text[:owner_end])
        ):
            return OwnershipAssertionSpans((owner_end + 1, owner_end + 5), (0, owner_end))
    return None


class OwnershipAliasEvidenceV1(BaseModel):
    """An authenticated snapshot join to an existing subject and lineage."""

    subject: OwnershipSubjectV1
    logical_entity_id: _Coordinate
    alias_revision: RecordDigestPrecondition
    target_revision: RecordDigestPrecondition
    lineage_head: RecordDigestPrecondition

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def ownership_report_preconditions(
    source: CanonicalMemoryRecord,
) -> tuple[RecordDigestPrecondition, ...]:
    from memorii.core.memory_evolution.directory_report import read_ownership_report

    report = read_ownership_report(source)
    if report is None:
        return ()
    return (report.alias.alias_revision, report.alias.target_revision, report.alias.lineage_head)


def _ownership_source_wire(proof: _OwnershipSourceV1) -> dict[str, object]:
    body = proof.model_dump(mode="python")
    if isinstance(proof, HostObservedSourceV1) and proof.split_from_project is None:
        # Version one receipts without a related project keep their existing bytes.
        del body["split_from_project"]
    return body


def pack_ownership_source(proof: OwnershipSourceProof) -> str:
    """Encode exact verified evidence for the protected raw-admission envelope."""
    return b64encode(encode_typed_value(_ownership_source_wire(proof))).decode("ascii")


def read_ownership_source(source: CanonicalMemoryRecord) -> OwnershipSourceProof | None:
    admission = source.content.get("source_admission")
    if not isinstance(admission, dict) or OWNERSHIP_SOURCE_FIELD not in admission:
        return None
    encoded = admission[OWNERSHIP_SOURCE_FIELD]
    if not isinstance(encoded, str):
        raise ValueError("invalid retained ownership source")
    raw = b64decode(encoded, validate=True)
    value = decode_typed_value(raw)
    if not isinstance(value, dict):
        raise ValueError("invalid retained ownership source")
    proof = (
        DirectoryToolCompletionV1.model_validate(value)
        if value.get("kind") == "directory_tool_completion"
        else HostObservedSourceV1.model_validate(value)
    )
    if pack_ownership_source(proof) != encoded or (
        sha256(source.text.encode("utf-8")).hexdigest() != proof.content_digest
        or not proof.subject.matches(source.text)
    ):
        raise ValueError("retained ownership source is substituted")
    return proof


def has_ownership_report(source: CanonicalMemoryRecord) -> bool:
    """Explicitly source-only input remains nonpromoting even if no report parses."""
    proof = read_ownership_source(source)
    return proof is not None and proof.kind == "anonymous_report"


class DirectoryInvocationBindingV1(BaseModel):
    """Independent invocation-coordinate member of the Step-1 atomic write."""

    schema_version: Literal[1] = 1
    enrollment_id: _Coordinate
    invocation_reference: _Coordinate
    subject: OwnershipSubjectV1
    fence: OperationFenceBinding
    required_scope_set_digest: _Digest
    content_digest: _Digest
    receipt_digest: _Digest
    retained_message_reference: _Coordinate
    source_time: AwareDatetime

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @classmethod
    def from_source(
        cls, source: CanonicalMemoryRecord, fence: OperationFenceBinding,
    ) -> DirectoryInvocationBindingV1 | None:
        proof = read_ownership_source(source)
        if not isinstance(proof, DirectoryToolCompletionV1):
            return None
        if source.memory_id != fence.source_id or proof.delivery_identity != fence.delivery_identity:
            raise ValueError("directory invocation admission fence is substituted")
        return cls(
            enrollment_id=proof.enrollment_id,
            invocation_reference=proof.invocation_reference,
            subject=proof.subject.subject,
            fence=fence,
            required_scope_set_digest=proof.required_scope_set_digest,
            content_digest=proof.content_digest,
            receipt_digest=proof.receipt_digest(),
            retained_message_reference=proof.retained_message_reference,
            source_time=proof.source_time,
        )

    def record(self, *, timestamp: datetime) -> CanonicalMemoryRecord:
        coordinate = sha256(
            b"memorii.semantic-ingestion.directory-invocation-coordinate.v1\0"
            + encode_typed_value({
                "enrollment": self.enrollment_id,
                "tenant": self.subject.tenant_partition_id,
                "invocation": self.invocation_reference,
            })
        ).hexdigest()
        return CanonicalMemoryRecord(
            memory_id=f"semantic_ingestion:directory-invocation:{coordinate}",
            domain=MemoryDomain.EXECUTION,
            text="",
            content={
                "semantic_ingestion_kind": "directory_invocation_binding",
                "binding": self.model_dump(mode="json"),
            },
            status=CommitStatus.COMMITTED,
            source_kind=DIRECTORY_INVOCATION_RECORD_KIND,
            timestamp=timestamp,
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        )
