"""Source-only parsing and retention of explicitly unverified ownership reports."""

from __future__ import annotations

from base64 import b64decode, b64encode
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from memorii.core.memory_evolution.directory_source import (
    OWNERSHIP_REPORT_FIELD,
    HostObservedSourceV1,
    OwnershipAliasEvidenceV1,
    VerifiedOwnershipSource,
    is_ownership_person_name,
    read_ownership_source,
)
from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import RetainedSourceTextArtifact, RetainedSourceTextSpan

_PREFIX = "In standup, someone said "
_SPEAKER = "someone"
_PREDICATE = " owns the "
_SUFFIX = ", but the report was not verified."
_GRAMMAR_DIGEST = sha256(encode_typed_value((_PREFIX, _SPEAKER, _PREDICATE, _SUFFIX, 1, 4))).hexdigest()
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RetainedOwnershipReportV1(BaseModel):
    """A report, scoped to an already committed subject, with no claim authority."""

    schema_version: Literal[1] = 1
    policy_name: Literal["memorii.directory_ownership"] = "memorii.directory_ownership"
    policy_version: Literal[1] = 1
    policy_digest: _Digest
    grammar_digest: _Digest
    source_receipt_digest: _Digest
    observed_at: AwareDatetime
    speaker: Literal["unknown"] = "unknown"
    verification: Literal["unverified"] = "unverified"
    alias: OwnershipAliasEvidenceV1
    speaker_span: RetainedSourceTextSpan
    owner_span: RetainedSourceTextSpan
    predicate_span: RetainedSourceTextSpan
    project_span: RetainedSourceTextSpan
    proposition_span: RetainedSourceTextSpan
    verification_span: RetainedSourceTextSpan

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def classify_ownership_report(
    source: VerifiedOwnershipSource,
    *,
    retained: RetainedSourceTextArtifact,
    alias: OwnershipAliasEvidenceV1,
    policy_digest: str,
) -> RetainedOwnershipReportV1 | None:
    """Match one complete report and preserve exact, half-open source spans."""
    proof, text = source.proof, source.text
    if (
        proof.kind != "anonymous_report"
        or proof.subject.subject != alias.subject
        or proof.subject.subject.kind != "project"
        or proof.content_digest != retained.content_digest
        or sha256(text.encode("utf-8")).hexdigest() != retained.content_digest
        or retained.unicode_scalar_length != len(text)
        or not text.startswith(_PREFIX)
        or not text.endswith(_SUFFIX)
    ):
        return None
    proposition_start = len(_PREFIX)
    proposition_end = len(text) - len(_SUFFIX)
    owner, separator, project = text[proposition_start:proposition_end].partition(_PREDICATE)
    owner_end = proposition_start + len(owner)
    project_start = owner_end + len(_PREDICATE)
    if (
        not separator
        or not is_ownership_person_name(owner)
        or project != proof.subject.quote
        or (project_start, proposition_end) != (proof.subject.start, proof.subject.end)
    ):
        return None

    def span(start: int, end: int) -> RetainedSourceTextSpan:
        return RetainedSourceTextSpan.create(
            artifact=retained, start=start, end=end,
            substring_digest=sha256(text[start:end].encode("utf-8")).hexdigest(),
        )

    speaker_start = _PREFIX.index(_SPEAKER)
    return RetainedOwnershipReportV1(
        policy_digest=policy_digest,
        grammar_digest=_GRAMMAR_DIGEST,
        source_receipt_digest=proof.receipt_digest(),
        observed_at=proof.source_time,
        alias=alias,
        speaker_span=span(speaker_start, speaker_start + len(_SPEAKER)),
        owner_span=span(proposition_start, owner_end),
        predicate_span=span(owner_end + 1, owner_end + 5),
        project_span=span(project_start, proposition_end),
        proposition_span=span(proposition_start, proposition_end),
        verification_span=span(proposition_end + len(", but "), len(text) - 1),
    )


def pack_ownership_report(report: RetainedOwnershipReportV1) -> str:
    return b64encode(encode_typed_value(report.model_dump(mode="python"))).decode("ascii")


def read_ownership_report(source: CanonicalMemoryRecord) -> RetainedOwnershipReportV1 | None:
    admission = source.content.get("source_admission")
    if not isinstance(admission, dict) or OWNERSHIP_REPORT_FIELD not in admission:
        return None
    encoded = admission[OWNERSHIP_REPORT_FIELD]
    if not isinstance(encoded, str):
        raise ValueError("invalid retained ownership report")
    report = RetainedOwnershipReportV1.model_validate(
        decode_typed_value(b64decode(encoded, validate=True))
    )
    proof = read_ownership_source(source)
    if not isinstance(proof, HostObservedSourceV1):
        raise ValueError("retained report missing observed-source proof")
    expected = classify_ownership_report(
        VerifiedOwnershipSource(proof, source.text),
        retained=report.proposition_span.artifact,
        alias=report.alias,
        policy_digest=report.policy_digest,
    )
    if report != expected or encoded != pack_ownership_report(report):
        raise ValueError("retained ownership report is substituted")
    return report
