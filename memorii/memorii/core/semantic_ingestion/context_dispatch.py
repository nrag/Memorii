"""Opt-in, single-use semantic review. No projection can feed source qualification."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from time import perf_counter
from typing import TypeVar

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityBeliefReader,
    ExtractionResult,
    ResolvedStage,
    SourceMessage,
)
from memorii.core.semantic_ingestion.belief_entity_discovery import _usage
from memorii.core.semantic_ingestion.context_prompts import (
    SchemaHint,
    Verification,
    context_contract,
    parse_normalization,
    parse_verification,
    render_review,
)
from memorii.core.semantic_ingestion.context_review import ReviewDecision, prepare_review
from memorii.core.semantic_ingestion.luna_project_assertion_transport import _completed_output, _sdk_failure_outcome
from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesSdkFactory
from memorii.core.semantic_ingestion.stanza_only_luna_transport import _call_responses, _responses_sdk

_T = TypeVar("_T")


@dataclass
class ReviewAttempt:
    stage: str
    outcome: str = "unavailable"
    dispatched: bool = False
    input_tokens: int | None = None
    output_tokens: int | None = None
    elapsed_seconds: float = 0.0
    reason: str | None = None


@dataclass(frozen=True)
class ReviewClient:
    model: str
    credentials: Callable[[], str | None]
    permitted: Callable[[], bool]
    sdk: OpenAIResponsesSdkFactory | None = None

    def request(self, attempt: ReviewAttempt, observation: dict[str, object], bind: Callable[[str], _T]) -> _T | None:
        started = perf_counter()
        try:
            return self._send(attempt, observation, bind)
        finally:
            attempt.elapsed_seconds = perf_counter() - started

    def _send(self, attempt: ReviewAttempt, observation: dict[str, object], bind: Callable[[str], _T]) -> _T | None:
        if not self.permitted():
            attempt.outcome = "denied"
            return None
        key = self.credentials()
        if not key:
            attempt.reason = "credentials"
            return None
        try:
            rendered = render_review(attempt.stage, observation)
            factory, sdk_error = _responses_sdk(self.sdk)
        except (ImportError, OSError, TypeError, ValueError, KeyError):
            attempt.reason = "render_or_sdk"
            return None
        try:
            create = factory(api_key=key, timeout=30.0, max_retries=0).responses.create
            if not self.permitted():
                attempt.outcome = "denied"
                return None
            attempt.dispatched = True
            response = _call_responses(create, model=self.model, rendered=rendered, examples=(), max_output_tokens=3072)
        except sdk_error as error:
            attempt.reason = _sdk_failure_outcome(error)
            return None
        usage = getattr(response, "usage", None)
        attempt.input_tokens = _usage(getattr(usage, "input_tokens", None))
        attempt.output_tokens = _usage(getattr(usage, "output_tokens", None))
        if not self.permitted():
            attempt.outcome = "denied"
            return None
        status = getattr(response, "status", None)
        if status == "incomplete":
            attempt.outcome = "incomplete"
            reason = getattr(getattr(response, "incomplete_details", None), "reason", None)
            attempt.reason = reason if reason in ("max_output_tokens", "content_filter") else "other"
            return None
        if status != "completed":
            attempt.reason = "provider_failure"
            return None
        output = _completed_output(response)
        if output is None or getattr(response, "model", None) != self.model:
            attempt.outcome, attempt.reason = "malformed", "envelope_or_model"
            return None
        try:
            value = bind(output[0])
        except (ValueError, TypeError):
            attempt.outcome, attempt.reason = "malformed", "schema_or_binding"
            return None
        attempt.outcome = "completed"
        return value


@dataclass
class TrialOutput:
    resolved: ResolvedStage | None = None
    attempts: list[ReviewAttempt] = field(default_factory=list)
    views: dict[str, ExtractionResult] = field(default_factory=dict)
    decisions: tuple[ReviewDecision, ...] = ()
    started: bool = False


@dataclass(frozen=True, eq=False)
class ContextTrial:
    message: SourceMessage
    reader: EntityBeliefReader
    current: Callable[[], bool]
    registrations: tuple[str, str]
    as_of: datetime | None = None
    sources: tuple[SourceMessage, ...] = ()
    hints: tuple[SchemaHint, ...] = ()
    output: TrialOutput = field(default_factory=TrialOutput, init=False)

    def active(self) -> bool:
        return self.current() and self.registrations == tuple(
            context_contract(stage).registration_digest for stage in ("normalize", "verify")
        )

    def review(self, raw: ExtractionResult, client: ReviewClient) -> None:
        out = self.output
        normal, verify = ReviewAttempt("normalize"), ReviewAttempt("verify", "dependency_unavailable")
        out.attempts.extend((normal, verify))
        if raw.source_diagnostics.origin != "luna":
            normal.outcome = "non_luna"
            return
        try:
            batch = prepare_review(self.message, raw, self.hints)
        except ValueError:
            normal.reason = "invalid_candidates"
            return
        if batch.empty:
            normal.outcome = "no_candidates"
            edited = batch.unchanged()
        else:
            edited = client.request(normal, batch.observation(), lambda text: batch.normalize(parse_normalization(text)))
            if edited is None:
                return
        out.views.update(typed=edited.typed, normalized=edited.normalized)
        if batch.relationships:
            verify.outcome = "unavailable"
            verified = client.request(verify, edited.observation(), lambda text: edited.verify(parse_verification(text)))
            if verified is None:
                return
        else:
            verify.outcome = "no_candidates"
            verified = edited.verify(Verification(decisions=[]))
        out.views["supported"] = verified.supported
        out.decisions = verified.decisions
