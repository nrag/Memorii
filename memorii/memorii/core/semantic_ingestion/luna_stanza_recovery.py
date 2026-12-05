"""Coordinate an explicitly authorized remote-to-local project assertion recovery."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import Generic, Literal, Protocol, TypeVar

from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    DispatchCompletion,
    LunaPrimaryDispatchEvidence,
    LunaRecoveryDispatchProgress,
    LunaStanzaOrigin,
    parse_luna_dispatch_progress,
)


class LunaDispatchJournal(Protocol):
    def read(self) -> tuple[bool, object]: ...

    def advance(self, *, expected: object, updated: object) -> bool: ...


class StanzaRecoveryCandidate(Protocol):
    @property
    def proposal(self) -> ProviderSemanticProposal: ...

    @property
    def artifact_bytes(self) -> bytes: ...

    @property
    def analyzer_manifest_digest(self) -> str: ...


class LunaRecoveryRequest(Protocol):
    @property
    def request_digest(self) -> str: ...


_Request = TypeVar("_Request", bound=LunaRecoveryRequest)
_DispatchRequest = TypeVar("_DispatchRequest", bound=LunaRecoveryRequest, contravariant=True)


class LunaSingleDispatch(Protocol[_DispatchRequest]):
    def __call__(
        self, request: _DispatchRequest, *, permit: Callable[[], bool],
    ) -> ProjectAssertionDispatchResult: ...


@dataclass(frozen=True)
class LunaStanzaRecoveryResult:
    origin: LunaStanzaOrigin
    proposal: ProviderSemanticProposal
    artifact_digest: str
    dispatch_progress: LunaRecoveryDispatchProgress
    analyzer_manifest_digest: str | None = None
    artifact_bytes: bytes | None = None

    def __post_init__(self) -> None:
        if len(self.artifact_digest) != 64 or not self.dispatch_progress.dispatches:
            raise ValueError("Recovery result requires a proposal artifact and dispatch evidence")
        if self.origin == "stanza":
            if (
                self.proposal.abstained or not self.analyzer_manifest_digest or not self.artifact_bytes
                or not self.dispatch_progress.recovery_permitted
            ):
                raise ValueError("Stanza result requires an analyzer manifest and exhausted Luna dispatches")
        elif self.origin == "luna" and (
            self.analyzer_manifest_digest is not None
            or self.dispatch_progress.dispatches[-1] not in {"accepted", "abstained"}
        ):
            raise ValueError("Luna result requires a completed primary dispatch")
        elif self.origin == "source_only" and (
            not self.proposal.abstained or self.analyzer_manifest_digest is not None
            or self.artifact_digest != self.dispatch_progress.source_only_artifact_digest()
        ):
            raise ValueError("Source-only result requires a closed local decision")

    @classmethod
    def source_only(cls, progress: LunaRecoveryDispatchProgress) -> LunaStanzaRecoveryResult:
        return cls("source_only", ProviderSemanticProposal(abstained=True), progress.source_only_artifact_digest(), progress)


class LunaStanzaProjectAssertionRecovery(Generic[_Request]):
    """Own three durable wire permits; produce candidates, never a graph write."""

    def __init__(
        self,
        *,
        profile_digest: str,
        analyzer_manifest_digest: str,
        request_is_authorized: Callable[[_Request], bool],
        dispatch: LunaSingleDispatch[_Request],
        recover: Callable[[_Request], StanzaRecoveryCandidate | None],
        progress_type: type[LunaRecoveryDispatchProgress] = LunaRecoveryDispatchProgress,
    ) -> None:
        self._profile_digest = profile_digest
        self._analyzer_manifest_digest = analyzer_manifest_digest
        self._request_is_authorized = request_is_authorized
        self._dispatch = dispatch
        self._recover = recover
        self._progress_type = progress_type

    def propose(
        self, *, request: _Request, journal: LunaDispatchJournal,
        allow_dispatch: bool = True,
    ) -> LunaStanzaRecoveryResult | None:
        if not self._request_is_authorized(request):
            return None
        readable, stored = journal.read()
        if not readable:
            return None
        try:
            expected = self._progress_type(
                profile_digest=self._profile_digest, request_digest=request.request_digest,
            )
            progress = expected if stored is None else parse_luna_dispatch_progress(stored)
        except (TypeError, ValueError):
            return None
        if type(progress) is not self._progress_type or (progress.profile_digest, progress.request_digest) != (expected.profile_digest, expected.request_digest):
            return None
        if not allow_dispatch and not progress.resumable_without_egress:
            return None
        if progress.dispatches[-1:] in {("rejected",), ("reserved",), ("qualification_unavailable",)}:
            return LunaStanzaRecoveryResult.source_only(progress)
        while not progress.recovery_permitted and progress.primary_evidence is None:
            reserved = progress.reserve()
            if reserved is None or not self._request_is_authorized(request):
                return None
            permit_used = False

            def permit(expected: object = stored, next_state: LunaRecoveryDispatchProgress = reserved) -> bool:
                nonlocal permit_used
                if permit_used or not self._request_is_authorized(request):
                    return False
                permit_used = journal.advance(expected=expected, updated=next_state.model_dump(mode="json"))
                return permit_used

            result = self._dispatch(request, permit=permit)
            if result.outcome == "indeterminate" and permit_used and self._request_is_authorized(request):
                return LunaStanzaRecoveryResult.source_only(reserved)
            if not permit_used or not result.dispatched or result.outcome in {"indeterminate", "denied"}:
                return None
            primary_evidence = None
            completion: DispatchCompletion | Literal["qualification_unavailable"]
            if result.outcome == "retryable_failure":
                completion = "retryable_failure"
            elif result.outcome == "unavailable":
                completion = "qualification_unavailable"
            elif result.outcome in {"accepted", "abstained"}:
                if result.proposal is None or result.response_bytes is None:
                    return None
                completion = "accepted" if result.outcome == "accepted" else "abstained"
                primary_evidence = LunaPrimaryDispatchEvidence(
                    proposal=result.proposal, artifact_digest=sha256(result.response_bytes).hexdigest(),
                )
            else:
                completion = "rejected"
            progress = reserved.complete(completion, primary_evidence=primary_evidence)
            if progress is None:
                return None
            stored = progress.model_dump(mode="json")
            if not journal.advance(expected=reserved.model_dump(mode="json"), updated=stored):
                return None
            if completion in {"rejected", "qualification_unavailable"}:
                return LunaStanzaRecoveryResult.source_only(progress) if self._request_is_authorized(request) else None

        if not self._request_is_authorized(request):
            return None
        if progress.primary_evidence is not None:
            evidence = progress.primary_evidence
            return LunaStanzaRecoveryResult("luna", evidence.proposal, evidence.artifact_digest, progress)
        backup = self._recover(request)
        if not self._request_is_authorized(request):
            return None
        if backup is None:
            return LunaStanzaRecoveryResult.source_only(progress)
        if backup.proposal.abstained or backup.analyzer_manifest_digest != self._analyzer_manifest_digest:
            return None
        return LunaStanzaRecoveryResult(
            "stanza", backup.proposal, sha256(backup.artifact_bytes).hexdigest(), progress,
            backup.analyzer_manifest_digest, backup.artifact_bytes,
        )
