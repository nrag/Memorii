"""Opt-in, single-use semantic review. No projection can feed source qualification."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from time import perf_counter
from typing import TypeVar

from pydantic import ValidationError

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
from memorii.core.semantic_ingestion.relationship_evidence import BindingTrace
from memorii.core.semantic_ingestion.relationship_prompts import (
    Link,
    LinkReply,
    parse_catalogue,
    parse_links,
    relationship_contract,
    render_relationship,
)
from memorii.core.semantic_ingestion.stanza_only_luna_transport import _call_responses, _responses_sdk
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion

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
            renderer = render_relationship if attempt.stage in ("catalogue", "links") else render_review
            rendered = renderer(attempt.stage, observation)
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
        except ValidationError as error:
            attempt.outcome, attempt.reason = "malformed", "schema_or_binding"
            if attempt.stage == "links":
                # Report only a known schema field and row position. Never serialize provider input.
                location = error.errors(include_input=False, include_context=False)[0]["loc"]
                attempt.reason = "invalid_link_schema"
                if (len(location) >= 3 and location[0] == "relationships" and isinstance(location[1], int)
                        and location[2] in Link.model_fields):
                    attempt.reason = f"invalid_link_schema/{location[1] + 1}/{location[2]}"
            return None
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
    suggestions: tuple[MentionSuggestion, ...] = ()
    rejections: dict[str, tuple[str, ...]] = field(default_factory=dict)
    new_links: int = 0
    binding_trace: BindingTrace | None = None


@dataclass(frozen=True, eq=False)
class ContextTrial:
    message: SourceMessage
    reader: EntityBeliefReader
    current: Callable[[], bool]
    registrations: tuple[str, str]
    as_of: datetime | None = None
    sources: tuple[SourceMessage, ...] = ()
    hints: tuple[SchemaHint, ...] = ()
    relation_registrations: tuple[str, str] | None = None
    output: TrialOutput = field(default_factory=TrialOutput, init=False)

    def active(self) -> bool:
        if self.relation_registrations is not None and self.relation_registrations != tuple(
            relationship_contract(stage).registration_digest for stage in ("catalogue", "links")
        ):
            return False
        return self.current() and self.registrations == tuple(
            context_contract(stage).registration_digest for stage in ("normalize", "verify")
        )

    def review(self, raw: ExtractionResult, client: ReviewClient) -> None:
        if self.relation_registrations is not None:
            self._discover(raw, client)
            return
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

    def _discover(self, raw: ExtractionResult, client: ReviewClient) -> None:
        from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue

        out = self.output
        mentions = ReviewAttempt("catalogue")
        links = ReviewAttempt("links", "dependency_unavailable")
        verify = ReviewAttempt("verify", "dependency_unavailable")
        out.attempts.extend((mentions, links, verify))
        diagnostics = raw.source_diagnostics
        if diagnostics.origin != "luna":
            mentions.outcome = "non_luna"
            return
        if (raw.outcome in ("source_only", "unavailable") or not diagnostics.dispatches
                or diagnostics.dispatches[-1].outcome != "accepted"):
            mentions.outcome = "primary_unavailable"
            return
        try:
            request = prepare_catalogue(self.message, raw, out.suggestions, self.hints)
        except ValueError:
            mentions.reason = "invalid_candidates"
            return
        out.rejections["input"] = request.rejections
        catalogue = client.request(mentions, request.observation(), lambda text: request.bind(parse_catalogue(text)))
        if catalogue is None:
            return
        out.rejections["catalogue"] = catalogue.rejections
        out.views.update(typed=catalogue.typed, expanded=catalogue.expanded)
        out.binding_trace = catalogue.trace()
        observation = catalogue.observation()
        slots = observation["mentions"]
        if not isinstance(slots, list):
            raise ValueError("Invalid catalogue observation")
        if len(slots) < 2:
            links.outcome = "no_candidates"
            discovery = catalogue.bind(LinkReply(relationships=[]))
        else:
            links.outcome = "unavailable"
            discovery = client.request(links, observation, lambda text: catalogue.bind(parse_links(text)))
            if discovery is None:
                return
        out.binding_trace = catalogue.trace(discovery.receipts)
        out.rejections["links"] = discovery.rejections
        out.views["combined"] = discovery.combined
        out.new_links = len(discovery.new_links)

        def screen(answer: Verification) -> ExtractionResult:
            result = discovery.screen(answer)
            out.decisions = tuple(ReviewDecision(
                member_id=discovery.new_links[item.index - 1].member_id, verdict=item.verdict,
            ) for item in answer.decisions)
            return result

        if discovery.new_links:
            verify.outcome = "unavailable"
            screened = client.request(verify, discovery.observation(), lambda text: screen(parse_verification(text)))
            if screened is None:
                return
        else:
            verify.outcome = "no_candidates"
            screened = screen(Verification(decisions=[]))
        out.views["screened"] = screened
