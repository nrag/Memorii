"""Scoped reads of committed source claims and unverified entity type proposals."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from memorii.core.memory_evolution.atomic_store import (
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    _bootstrap_graph_v3_group_commit_primary_from_record,
)
from memorii.core.memory_evolution.semantic_state import AcceptedClaimIdentity
from memorii.core.memory_evolution.source_attributed_open_policy import is_source_attributed_open_predicate
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.scoped_context.authority import ResolvedScopedReadGrant
from memorii.core.scoped_context.service import record_is_current, record_is_in_scoped_read_grant
from memorii.core.semantic_ingestion.contracts import BootstrapNativeFactEffectV3, contract_digest


class OpenGraphReadRequest(BaseModel):
    predicate: str | None = Field(default=None, min_length=1)
    entity_id: str | None = Field(default=None, min_length=1)
    projection_ids: tuple[str, ...] | None = Field(default=None, max_length=100)
    limit: int = Field(default=20, ge=1, le=100)
    model_config = ConfigDict(extra="forbid", frozen=True)


class OpenGraphEntity(BaseModel):
    """A source mention and optional offsets in the source's semantic projection."""

    entity_id: str
    mention: str
    proposed_type: str | None
    type_status: Literal["unverified"] = "unverified"
    mention_start: int | None = Field(default=None, ge=0)
    mention_end: int | None = Field(default=None, ge=1)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_mention_offsets(self):
        if (self.mention_start is None) != (self.mention_end is None):
            raise ValueError("mention offsets must both be present or absent")
        if self.mention_start is not None and self.mention_end is not None and (
            self.mention_end <= self.mention_start
            or self.mention_end - self.mention_start != len(self.mention)
        ):
            raise ValueError("mention offsets must cover the exact mention")
        return self


class OpenGraphLiteral(BaseModel):
    """An independently qualified literal with its exact retained source span."""

    kind: Literal["literal"] = "literal"
    literal_type: Literal["date", "local_date"]
    canonical_value: str
    quote: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_quote(self):
        from datetime import date

        try:
            parsed = date.fromisoformat(self.canonical_value)
        except ValueError as error:
            raise ValueError("literal is not an ISO calendar date") from error
        if (parsed.isoformat() != self.canonical_value or self.quote != self.canonical_value
                or self.end - self.start != len(self.quote)):
            raise ValueError("literal must preserve its exact ISO source span")
        return self


class OpenGraphClaim(BaseModel):
    claim_id: str
    projection_id: str
    predicate: str
    subject: OpenGraphEntity
    object: OpenGraphEntity | OpenGraphLiteral
    source_id: str
    source_digest: str
    quote: str
    quote_start: int
    quote_end: int
    model_config = ConfigDict(extra="forbid", frozen=True)


class OpenGraphReadResponse(BaseModel):
    status: Literal["ok", "denied", "unavailable"]
    claims: tuple[OpenGraphClaim, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True)


def read_open_graph_snapshot(
    *, records: tuple[CanonicalMemoryRecord, ...], request: OpenGraphReadRequest,
    grant: ResolvedScopedReadGrant, verifier: SemanticIngestionAtomicStore, now: datetime,
    record_allowed: Callable[[CanonicalMemoryRecord], bool],
    literal_date_evidence_ids: set[str] | None = None,
    source_clause_evidence_ids: set[str] | None = None,
    source_event_fact_evidence_ids: set[str] | None = None,
) -> OpenGraphReadResponse:
    """Release only scoped, verified committed claims from the same snapshot.

    Type labels are copied from the durable normalized proposal. They are
    unverified suggestions, not independently certified entity types.
    """
    if len({item.memory_id for item in records}) != len(records):
        return OpenGraphReadResponse(status="unavailable")
    primaries = []
    for record in records:
        if record.source_kind != "semantic_ingestion_bootstrap_graph_v3_group_commit_primary":
            continue
        try:
            primary, reload = _bootstrap_graph_v3_group_commit_primary_from_record(record)
        except PreplanningStoreError:
            continue
        primaries.append((primary, reload))
    results: list[OpenGraphClaim] = []
    for projection in records:
        if (
            projection.content.get("runtime_context_projection_kind") != "bootstrap_v3_claim_assertion"
            or request.projection_ids is not None and projection.memory_id not in request.projection_ids
            or not record_is_in_scoped_read_grant(projection, grant)
            or not record_is_current(projection, now)
            or not record_allowed(projection)
        ):
            continue
        try:
            identity = AcceptedClaimIdentity.model_validate(projection.content["claim_identity"], strict=False)
            if not is_source_attributed_open_predicate(identity.predicate_state_rule):
                continue
            predicate = identity.assertion_key_at_recording.slot.predicate_id
            if request.predicate is not None and request.predicate != predicate:
                continue
            subject_id = identity.subject_assertion_ref.logical_entity_id_at_assertion
            object_ref = identity.object_assertion_ref
            object_id = object_ref.logical_entity_id_at_assertion if object_ref is not None else None
            if request.entity_id is not None and request.entity_id not in (subject_id, object_id):
                continue
            nominal_required_ids: set[str] = set()
            date_required_ids: set[str] = set()
            clause_required_ids: set[str] = set()
            event_fact_required_ids: set[str] = set()
            verification_options = {"nominal_required_ids": nominal_required_ids}
            if object_ref is None:
                verification_options["literal_date_required_ids"] = date_required_ids
            else:
                verification_options["source_clause_required_ids"] = clause_required_ids
                verification_options["source_event_fact_required_ids"] = event_fact_required_ids
            if verifier._verify_bootstrap_v3_runtime_projection(projection, records=records, require_legacy=False,
                    required_ids=set(), **verification_options) != "verified":
                return OpenGraphReadResponse(status="unavailable")
            by_id = {record.memory_id: record for record in records}
            if any(record_id not in by_id or not record_allowed(by_id[record_id])
                   for record_id in nominal_required_ids | date_required_ids | clause_required_ids | event_fact_required_ids):
                return OpenGraphReadResponse(status="unavailable")
            matches = [(primary, reload) for primary, reload in primaries
                       if primary.transaction_group_id == projection.content.get("transaction_group_id")
                       and primary.operation_fence_binding.source_id == projection.content.get("source_id")
                       and primary.operation_fence_binding.source_digest == projection.content.get("source_digest")]
            if len(matches) != 1:
                return OpenGraphReadResponse(status="unavailable")
            primary, reload = matches[0]
            committed = {row.operation_id for row in reload.persisted_result.core.ordered_operation_results
                         if row.final_status == "accepted"}
            for item in primary.ordered_operation_inputs:
                effect = item.reduction.effect_materialization.accepted_effect
                if item.operation_id not in committed or not isinstance(effect, BootstrapNativeFactEffectV3):
                    continue
                fact = effect.fact
                claim_id = contract_digest(b"memorii.bootstrap-graph.native-fact-claim.v3",
                                           (item.operation_execution_id, fact.fact_digest))
                if claim_id != projection.content.get("claim_assertion_id"):
                    continue
                proposal = item.reduction.native_compilation.operation_input.normalized_proposal
                mentions = {row.mention_digest: row for row in proposal.mentions}
                bindings = {row.mention_digest: row for row in effect.observation_mention_bindings}
                subject = mentions[fact.subject_mention_digest]
                subject_binding = bindings[subject.mention_digest]
                if (
                    subject_binding.mention_span != subject.mention_span
                    or subject_binding.target_candidate.logical_entity_id != subject_id
                    or fact.predicate_id != predicate
                ):
                    return OpenGraphReadResponse(status="unavailable")
                obj = None
                literal = None
                date_span = None
                if fact.object.kind == "entity" and object_id is not None:
                    obj = mentions[fact.object.mention_digest]
                    object_binding = bindings[obj.mention_digest]
                    if (object_binding.mention_span != obj.mention_span
                            or object_binding.target_candidate.logical_entity_id != object_id):
                        return OpenGraphReadResponse(status="unavailable")
                    object_view: OpenGraphEntity | OpenGraphLiteral = OpenGraphEntity(
                        entity_id=object_id, mention=obj.mention_quote, proposed_type=obj.proposed_type,
                        mention_start=obj.mention_span.projection_span.start,
                        mention_end=obj.mention_span.projection_span.end)
                elif fact.object.kind == "literal" and object_id is None:
                    from memorii.core.semantic_ingestion.source_literal_date_overlay import (
                        decode_source_literal_date_publication_record,
                    )
                    from memorii.core.semantic_ingestion.source_literal_date_overlay_v2 import (
                        decode_source_literal_date_publication_record_v2,
                    )
                    from memorii.core.semantic_ingestion.source_nominal_date_publication import (
                        decode_source_nominal_date_publication_record_v1,
                    )

                    dates = []
                    for record_id in date_required_ids:
                        record = by_id[record_id]
                        if record.source_kind == "semantic_ingestion_literal_date_publication":
                            publication = decode_source_literal_date_publication_record(record)
                        elif record.source_kind == "semantic_ingestion_literal_date_publication_v2":
                            publication = decode_source_literal_date_publication_record_v2(record)
                        elif record.source_kind == "semantic_ingestion_nominal_date_publication_v1":
                            publication = decode_source_nominal_date_publication_record_v1(record)
                        else:
                            continue
                        dates.extend(row for row in publication.overlay.records
                                     if (row.proposal_digest, row.fact_digest) == (proposal.proposal_digest, fact.fact_digest))
                    value = identity.assertion_key_at_recording.value
                    if (len(dates) != 1 or value.object_kind != "literal"
                            or value.literal_type != fact.object.value.literal_type.value
                            or value.canonical_literal_value != fact.object.value.canonical_value):
                        return OpenGraphReadResponse(status="unavailable")
                    evidence = dates[0].literal_evidence
                    literal_type = fact.object.value.literal_type.value
                    if literal_type == "date":
                        checked_type: Literal["date", "local_date"] = "date"
                    elif literal_type == "local_date":
                        checked_type = "local_date"
                    else:
                        return OpenGraphReadResponse(status="unavailable")
                    date_span = evidence.span
                    literal = OpenGraphLiteral(literal_type=checked_type,
                        canonical_value=fact.object.value.canonical_value, quote=evidence.quote,
                        start=evidence.span.projection_span.start, end=evidence.span.projection_span.end)
                    object_view = literal
                else:
                    return OpenGraphReadResponse(status="unavailable")
                citation_span = fact.assertion.span
                citation_start = citation_span.projection_span.start
                citation_end = citation_span.projection_span.end
                if len(fact.assertion.quote) != citation_end - citation_start:
                    return OpenGraphReadResponse(status="unavailable")
                for mention in (subject,) if obj is None else (subject, obj):
                    span = mention.mention_span
                    start, end = span.projection_span.start, span.projection_span.end
                    if (
                        span.source_id != citation_span.source_id
                        or span.projection_digest != citation_span.projection_digest
                        or span.projection_segment_id != citation_span.projection_segment_id
                        or span.retained_text_artifact != citation_span.retained_text_artifact
                        or span.text_mapping_proof != citation_span.text_mapping_proof
                        or not citation_start <= start < end <= citation_end
                        or fact.assertion.quote[start - citation_start:end - citation_start] != mention.mention_quote
                    ):
                        return OpenGraphReadResponse(status="unavailable")
                if literal is not None and (
                            date_span is None or date_span.source_id != citation_span.source_id
                            or date_span.projection_digest != citation_span.projection_digest
                            or date_span.projection_segment_id != citation_span.projection_segment_id
                            or date_span.retained_text_artifact != citation_span.retained_text_artifact
                            or date_span.text_mapping_proof != citation_span.text_mapping_proof
                            or not citation_start <= literal.start < literal.end <= citation_end
                            or fact.assertion.quote[literal.start - citation_start:literal.end - citation_start] != literal.quote):
                    return OpenGraphReadResponse(status="unavailable")
                if literal is not None and literal_date_evidence_ids is not None:
                    literal_date_evidence_ids.update(date_required_ids)
                if object_ref is not None and source_clause_evidence_ids is not None:
                    source_clause_evidence_ids.update(clause_required_ids)
                if object_ref is not None and source_event_fact_evidence_ids is not None:
                    source_event_fact_evidence_ids.update(event_fact_required_ids)
                results.append(OpenGraphClaim(
                    claim_id=claim_id, projection_id=projection.memory_id, predicate=predicate,
                    subject=OpenGraphEntity(entity_id=subject_id, mention=subject.mention_quote,
                                            proposed_type=subject.proposed_type,
                                            mention_start=subject.mention_span.projection_span.start,
                                            mention_end=subject.mention_span.projection_span.end),
                    object=object_view,
                    source_id=proposal.source_id, source_digest=proposal.source_digest,
                    quote=fact.assertion.quote, quote_start=fact.assertion.span.projection_span.start,
                    quote_end=fact.assertion.span.projection_span.end,
                ))
                break
            else:
                return OpenGraphReadResponse(status="unavailable")
        except (KeyError, TypeError, ValueError, ValidationError):
            return OpenGraphReadResponse(status="unavailable")
    return OpenGraphReadResponse(status="ok", claims=tuple(sorted(results, key=lambda row: row.claim_id)[:request.limit]))
