"""Bounded wire-dispatch progress for one admitted Luna recovery request."""

from __future__ import annotations

import json
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalAttemptV3,
    BootstrapProposalRunPayloadV3,
    ProviderSemanticProposal,
    contract_digest,
)

RECOVERY_DISPATCH_LIMIT = 3
RECOVERY_DISPATCH_PROGRESS_FIELD = "luna_recovery_dispatch_progress"
DispatchCompletion = Literal["retryable_failure", "accepted", "abstained", "rejected"]
DispatchState = Literal["reserved", "retryable_failure", "accepted", "abstained", "rejected"]
LunaStanzaOrigin = Literal["luna", "stanza", "source_only"]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class LunaStanzaProposalProvenance(BaseModel):
    """Local checkpoint of the selected candidate and its exact retained payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    origin: LunaStanzaOrigin
    remote_transport_digest: _Digest
    analyzer_manifest_digest: _Digest | None = None
    artifact_digest: _Digest
    payload_digest: _Digest

    @model_validator(mode="after")
    def validate_analyzer(self) -> Self:
        if (self.origin == "stanza") != (self.analyzer_manifest_digest is not None):
            raise ValueError("Stanza alone must identify the local analyzer")
        return self


class LunaMentionProposalProvenanceV3(LunaStanzaProposalProvenance):
    """Explicitly distinguish an operation-free selected mention outcome."""

    outcome: Literal["operations", "mentions"]

    @model_validator(mode="after")
    def validate_mention_origin(self) -> Self:
        if self.outcome == "mentions" and self.origin not in {"luna", "stanza"}:
            raise ValueError("source-only outcomes cannot select mentions")
        return self


class LunaPrimaryDispatchEvidence(BaseModel):
    """Validated primary output retained for a retry of normalization."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal: ProviderSemanticProposal
    artifact_digest: _Digest


class LunaRecoveryDispatchProgress(BaseModel):
    """One immutable sequence of permits and confirmed results under a recovery claim."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    profile_digest: _Digest
    request_digest: _Digest
    dispatches: tuple[DispatchState, ...] = Field(default=(), max_length=RECOVERY_DISPATCH_LIMIT)
    primary_evidence: LunaPrimaryDispatchEvidence | None = None
    proposal: LunaStanzaProposalProvenance | None = None

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if any(outcome != "retryable_failure" for outcome in self.dispatches[:-1]):
            raise ValueError("Luna dispatch history continues beyond a terminal or unknown outcome")
        last = self.dispatches[-1] if self.dispatches else None
        if (last in {"accepted", "abstained"}) != (self.primary_evidence is not None):
            raise ValueError("A completed primary dispatch must retain its validated response")
        if self.primary_evidence is not None and self.primary_evidence.proposal.abstained != (last == "abstained"):
            raise ValueError("Primary dispatch evidence contradicts its outcome")
        if self.proposal is not None:
            can_seal = {
                "luna": last in {"accepted", "abstained"},
                "stanza": self.recovery_permitted,
                "source_only": last in {"rejected", "reserved", "qualification_unavailable"} or self.recovery_permitted,
            }[self.proposal.origin]
            if not can_seal:
                raise ValueError("Luna/Stanza proposal provenance requires a matching completed dispatch sequence")
        return self

    @property
    def recovery_permitted(self) -> bool:
        return self.dispatches == ("retryable_failure",) * RECOVERY_DISPATCH_LIMIT

    @property
    def resumable_without_egress(self) -> bool:
        return (
            self.recovery_permitted or self.primary_evidence is not None
            or self.dispatches[-1:] in {("rejected",), ("reserved",), ("qualification_unavailable",)}
        )

    def reserve(self) -> LunaRecoveryDispatchProgress | None:
        if (
            self.proposal is not None
            or len(self.dispatches) == RECOVERY_DISPATCH_LIMIT
            or self.dispatches and self.dispatches[-1] != "retryable_failure"
        ):
            return None
        return type(self)(
            profile_digest=self.profile_digest,
            request_digest=self.request_digest,
            dispatches=(*self.dispatches, "reserved"),
        )

    def complete(
        self, outcome: DispatchCompletion | Literal["qualification_unavailable"], *,
        primary_evidence: LunaPrimaryDispatchEvidence | None = None,
    ) -> LunaRecoveryDispatchProgress | None:
        if not self.dispatches or self.dispatches[-1] != "reserved":
            return None
        return type(self).model_validate({
            "profile_digest": self.profile_digest,
            "request_digest": self.request_digest,
            "dispatches": (*self.dispatches[:-1], outcome),
            "primary_evidence": primary_evidence,
        })

    def follows(self, previous: LunaRecoveryDispatchProgress) -> bool:
        if self.proposal is not None:
            return previous.proposal is None and self.model_copy(update={"proposal": None}) == previous
        if self == previous.reserve():
            return True
        if not self.dispatches:
            return False
        outcome = self.dispatches[-1]
        return outcome != "reserved" and self == previous.complete(outcome, primary_evidence=self.primary_evidence)

    def unsuccessful_dispatch_digest(self, ordinal: int) -> str:
        return contract_digest(
            b"memorii.semantic-ingestion.bootstrap-luna-unsuccessful-dispatch.v3",
            {
                "profile_digest": self.profile_digest, "request_digest": self.request_digest,
                "ordinal": ordinal, "outcome": self.dispatches[ordinal],
            },
        )

    def local_input_digest(self, origin: LunaStanzaOrigin, analyzer_manifest_digest: str | None) -> str:
        return contract_digest(
            b"memorii.semantic-ingestion.bootstrap-luna-local-input.v3",
            {
                "profile_digest": self.profile_digest, "request_digest": self.request_digest,
                "analyzer_manifest_digest": analyzer_manifest_digest, "origin": origin,
            },
        )

    def source_only_artifact_digest(self) -> str:
        return contract_digest(
            b"memorii.semantic-ingestion.bootstrap-luna-source-only.v3",
            {"profile_digest": self.profile_digest, "request_digest": self.request_digest, "dispatches": self.dispatches},
        )

    def _evidence_only(self, normalized: BootstrapNormalizedProposalV3) -> bool:
        assert self.proposal is not None
        return self.proposal.origin == "source_only" or self.dispatches[-1] == "abstained"

    def validates_payload(self, payload: BootstrapProposalRunPayloadV3) -> bool:
        proposal = self.proposal
        if proposal is None or payload.payload_digest != proposal.payload_digest:
            return False
        local = proposal.origin != "luna"
        if (
            len(payload.transport_requests) != (2 if local else 1)
            or len(payload.proposal_attempts) != len(self.dispatches) + int(local)
            or len(payload.normalized_proposals) != 1
            or len(payload.bootstrap_analysis_provenances) != 1
        ):
            return False
        remote = payload.transport_requests[0]
        selected = payload.transport_requests[-1]
        final = payload.proposal_attempts[-1]
        normalized, = payload.normalized_proposals
        evidence_only = self._evidence_only(normalized)
        if (
            remote.request_digest != proposal.remote_transport_digest
            or final.transport_status != "succeeded"
            or final.transport_request_digest != selected.request_digest
            or final.provider_response_digest != proposal.artifact_digest
            or (self.primary_evidence is not None and self.primary_evidence.artifact_digest != proposal.artifact_digest)
            or normalized.originating_attempt_digest != final.attempt_digest
            or normalized.status != ("abstained" if evidence_only else "complete")
            or (proposal.origin == "source_only" and proposal.artifact_digest != self.source_only_artifact_digest())
        ):
            return False
        if local and (
            selected.request_bytes_digest != self.local_input_digest(proposal.origin, proposal.analyzer_manifest_digest)
            or selected.model_dump(exclude={"request_digest", "request_bytes_digest"})
            != remote.model_dump(exclude={"request_digest", "request_bytes_digest"})
        ):
            return False
        return all(
            failed.transport_status == (
                "failed" if self.dispatches[failed.attempt_ordinal] == "retryable_failure" else "rejected"
            )
            and failed.transport_request_digest == remote.request_digest
            and failed.provider_response_digest == self.unsuccessful_dispatch_digest(failed.attempt_ordinal)
            for failed in payload.proposal_attempts[:-1]
        )


class LunaRecoveryDispatchProgressV2(LunaRecoveryDispatchProgress):
    """Open-profile journal with a distinct terminal local-qualification outcome."""

    kind: Literal["open_qualification_v2"] = "open_qualification_v2"
    dispatches: tuple[Literal["reserved", "retryable_failure", "accepted", "abstained", "rejected", "qualification_unavailable"], ...] = Field(
        default=(), max_length=RECOVERY_DISPATCH_LIMIT,
    )


class LunaRecoveryDispatchProgressV3(LunaRecoveryDispatchProgress):
    """Opt-in mention-aware journal; historical V1/V2 bytes stay unchanged."""

    kind: Literal["mention_qualification_v3"] = "mention_qualification_v3"
    dispatches: tuple[Literal["reserved", "retryable_failure", "accepted", "abstained", "rejected", "qualification_unavailable"], ...] = Field(
        default=(), max_length=RECOVERY_DISPATCH_LIMIT,
    )
    proposal: LunaMentionProposalProvenanceV3 | None = None

    def _evidence_only(self, normalized: BootstrapNormalizedProposalV3) -> bool:
        return bool(self.proposal is not None and self.proposal.outcome == "mentions") or super()._evidence_only(normalized)

    def validates_payload(self, payload: BootstrapProposalRunPayloadV3) -> bool:
        if not super().validates_payload(payload):
            return False
        assert self.proposal is not None
        normalized, = payload.normalized_proposals
        if self.proposal.outcome != "mentions":
            return True
        if normalized.operation_members or not normalized.mentions or normalized.status != "abstained":
            return False
        if self.proposal.origin == "luna":
            if self.dispatches[-1] != "accepted" or self.primary_evidence is None:
                return False
            primary = self.primary_evidence.proposal
            if (primary.abstained or primary.facts or primary.corrections or primary.retractions
                    or primary.action_states or primary.identity_operations):
                return False
            proposed = {(item.mention_quote, item.mention_context_quote, item.proposed_type)
                        for item in primary.mentions}
            selected = {(item.mention_quote, item.mention_context_quote, item.proposed_type)
                        for item in normalized.mentions}
            if not selected or not selected.issubset(proposed):
                return False
        return True


def parse_luna_dispatch_progress(stored: object) -> LunaRecoveryDispatchProgress:
    kind = stored.get("kind") if isinstance(stored, dict) else None
    model = (LunaRecoveryDispatchProgressV3 if kind == "mention_qualification_v3"
             else LunaRecoveryDispatchProgressV2 if kind == "open_qualification_v2"
             else LunaRecoveryDispatchProgress)
    return model.model_validate_json(json.dumps(stored))


class LunaRecoveryDispatchBatch(BaseModel):
    """Independent request budgets for every ordered segment in one source."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["segment_batch"] = "segment_batch"
    request_digests: tuple[_Digest, ...] = Field(min_length=2, max_length=128)
    segments: tuple[LunaRecoveryDispatchProgress, ...] = ()

    @model_validator(mode="after")
    def validate_segments(self) -> Self:
        if len(set(self.request_digests)) != len(self.request_digests):
            raise ValueError("segment request digests must be unique")
        segment_digests = tuple(value.request_digest for value in self.segments)
        if segment_digests != self.request_digests[:len(segment_digests)]:
            raise ValueError("segment dispatches must follow source order")
        if len({value.profile_digest for value in self.segments}) > 1:
            raise ValueError("segment dispatches must bind one profile")
        return self

    @property
    def resumable_without_egress(self) -> bool:
        return len(self.segments) == len(self.request_digests) and all(
            segment.resumable_without_egress for segment in self.segments
        )

    @property
    def profile_digest(self) -> str | None:
        return self.segments[0].profile_digest if self.segments else None


class LunaRecoveryDispatchBatchV2(LunaRecoveryDispatchBatch):
    kind: Literal["segment_batch_v2"] = "segment_batch_v2"
    segments: tuple[LunaRecoveryDispatchProgressV2, ...] = ()


class LunaRecoveryDispatchBatchV3(LunaRecoveryDispatchBatch):
    kind: Literal["segment_batch_v3"] = "segment_batch_v3"
    segments: tuple[LunaRecoveryDispatchProgressV3, ...] = ()


def parse_luna_dispatch_batch(stored: object) -> LunaRecoveryDispatchBatch:
    kind = stored.get("kind") if isinstance(stored, dict) else None
    model = (LunaRecoveryDispatchBatchV3 if kind == "segment_batch_v3"
             else LunaRecoveryDispatchBatchV2 if kind == "segment_batch_v2"
             else LunaRecoveryDispatchBatch)
    return model.model_validate_json(json.dumps(stored))


def _proposal_run(
    *, template: BootstrapProposalRunPayloadV3, provenance: object,
    transports: tuple, attempts: tuple, normalized: BootstrapNormalizedProposalV3,
) -> BootstrapProposalRunPayloadV3:
    return BootstrapProposalRunPayloadV3.create(
        source_id=template.source_id, source_digest=template.source_digest,
        preparation_fingerprint=template.preparation_fingerprint,
        bootstrap_analysis_provenances=(provenance,), transport_requests=transports,
        proposal_attempts=attempts, normalized_proposals=(normalized,),
        payload_limit_policy_digest=template.payload_limit_policy_digest,
        payload_limit_authority_digest=template.payload_limit_authority_digest,
        attempt_closure_digest=contract_digest(
            b"memorii.semantic-ingestion.bootstrap-proposal-attempt-closure.v3",
            {"transport_request_digests": tuple(item.request_digest for item in transports),
             "attempt_digests": tuple(item.attempt_digest for item in attempts),
             "normalized_proposal_digests": (normalized.proposal_digest,)},
        ),
    )


def _validate_batch_payload(batch: LunaRecoveryDispatchBatch, payload: BootstrapProposalRunPayloadV3) -> bool:
    if len(batch.segments) != len(batch.request_digests) or len(payload.normalized_proposals) != len(batch.segments):
        return False
    if tuple(item.bootstrap_analysis_provenance for item in payload.normalized_proposals) != payload.bootstrap_analysis_provenances:
        return False
    consumed = []
    for progress, normalized in zip(batch.segments, payload.normalized_proposals, strict=True):
        if progress.proposal is None:
            return False
        provenance = normalized.bootstrap_analysis_provenance
        transports = tuple(
            item for item in payload.transport_requests if item.provenance_keys == (provenance.provenance_digest,)
        )
        if not transports or transports[0].request_digest != progress.proposal.remote_transport_digest:
            return False
        transport_digests = {item.request_digest for item in transports}
        attempts = tuple(item for item in payload.proposal_attempts if item.transport_request_digest in transport_digests)
        consumed.extend(item.attempt_digest for item in attempts)
        if not attempts or normalized.originating_attempt_digest != attempts[-1].attempt_digest:
            return False
        local_attempts = tuple(BootstrapProposalAttemptV3.create(
            attempt_ordinal=index, transport_request_digest=item.transport_request_digest,
            provider_response_digest=item.provider_response_digest, transport_status=item.transport_status,
        ) for index, item in enumerate(attempts))
        local = BootstrapNormalizedProposalV3.create(**{
            **normalized.model_dump(mode="python", exclude={"schema_version", "proposal_digest", "originating_attempt_digest"}),
            "originating_attempt_digest": local_attempts[-1].attempt_digest,
        })
        if not progress.validates_payload(_proposal_run(
            template=payload, provenance=provenance, transports=transports, attempts=local_attempts, normalized=local,
        )):
            return False
    return tuple(consumed) == tuple(item.attempt_digest for item in payload.proposal_attempts)


def validate_luna_recovery_publication(
    stored: object, payload: BootstrapProposalRunPayloadV3,
) -> LunaRecoveryDispatchProgress | LunaRecoveryDispatchBatch | None:
    """Join the exact wire journal to the sealed proposal before exposing a found row."""
    if stored is None:
        return None
    progress = (parse_luna_dispatch_batch(stored) if isinstance(stored, dict) and stored.get("kind") in {"segment_batch", "segment_batch_v2", "segment_batch_v3"}
                else parse_luna_dispatch_progress(stored))
    valid = _validate_batch_payload(progress, payload) if isinstance(progress, LunaRecoveryDispatchBatch) else progress.validates_payload(payload)
    if progress.model_dump(mode="json") != stored or not valid:
        raise ValueError("Luna/Stanza provenance does not match the retained proposal")
    return progress


def is_luna_recovery_dispatch_transition(before: object, after: object) -> bool:
    """Validate the only permitted per-write transition of the durable field."""
    try:
        if isinstance(after, dict) and after.get("kind") in {"segment_batch", "segment_batch_v2", "segment_batch_v3"}:
            updated_batch = parse_luna_dispatch_batch(after)
            if updated_batch.model_dump(mode="json") != after or not updated_batch.segments:
                return False
            if before is None:
                return len(updated_batch.segments) == 1 and is_luna_recovery_dispatch_transition(
                    None, updated_batch.segments[0].model_dump(mode="json"),
                )
            previous_batch = parse_luna_dispatch_batch(before)
            if previous_batch.model_dump(mode="json") != before or previous_batch.request_digests != updated_batch.request_digests:
                return False
            old, new = previous_batch.segments, updated_batch.segments
            if len(new) == len(old) + 1 and new[:-1] == old:
                return all(segment.proposal is not None for segment in old) and is_luna_recovery_dispatch_transition(
                    None, new[-1].model_dump(mode="json"),
                )
            if len(new) != len(old):
                return False
            changes = [index for index, (left, right) in enumerate(zip(old, new, strict=True)) if left != right]
            return len(changes) == 1 and is_luna_recovery_dispatch_transition(
                old[changes[0]].model_dump(mode="json"), new[changes[0]].model_dump(mode="json"),
            )
        updated = parse_luna_dispatch_progress(after)
        previous = (
            type(updated)(profile_digest=updated.profile_digest, request_digest=updated.request_digest)
            if before is None else parse_luna_dispatch_progress(before)
        )
        return updated.model_dump(mode="json") == after and updated.follows(previous)
    except (TypeError, ValueError):
        return False
