"""Opt-in, single-use semantic review. No projection can feed source qualification."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from time import perf_counter
from typing import TYPE_CHECKING, TypeVar

from pydantic import ValidationError
from yaml import YAMLError

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    DispatchDiagnostic,
    EntityBeliefReader,
    ExtractionResult,
    ResolvedStage,
    SourceMessage,
)
from memorii.core.semantic_ingestion.belief_entity_discovery import EXPERIMENT_STAGES, DiscoveryTrace, _usage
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
    DIAGNOSTIC_STAGES,
    SITUATION_STAGES,
    TYPE_REVIEW_STAGES,
    Link,
    LinkReply,
    parse_catalogue,
    parse_links,
    relationship_contract,
    render_relationship,
)
from memorii.core.semantic_ingestion.stanza_only_luna_transport import _call_responses, _responses_sdk
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.relationship_candidates import Catalogue, Discovery
    from memorii.core.semantic_ingestion.relationship_prompts import Frame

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
    require_incomplete_model: bool = False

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
            relationship_stage = attempt.stage in (
                "catalogue", "links", "guided", "refine", *EXPERIMENT_STAGES, *TYPE_REVIEW_STAGES,
                *SITUATION_STAGES, *DIAGNOSTIC_STAGES, "syntax", "populate",
                "participant_discovery", "contextual_typing",
            )
            renderer = render_relationship if relationship_stage else render_review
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
            if not self.permitted():
                attempt.outcome = "denied"
                return None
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
            if self.require_incomplete_model and attempt.stage == "verify" and getattr(response, "model", None) != self.model:
                attempt.outcome, attempt.reason = "malformed", "envelope_or_model"
                return None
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
            if attempt.stage in ("links", "guided"):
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
    sentences: tuple[SyntaxSentence, ...] = ()
    variants: dict[str, TrialOutput] = field(default_factory=dict)
    pairs: tuple[tuple[int, int], ...] = ()
    frames: tuple[Frame, ...] = ()
    frame_indices: tuple[int, ...] = ()
    reused_control: bool = False
    revoked: bool = False
    primary_attempts: tuple[DispatchDiagnostic, ...] = ()
    trace: DiscoveryTrace | None = field(default=None, repr=False)

    def revoke(self) -> None:
        self.revoked = True
        if self.trace is not None:
            self.trace.revoke()
            self.trace = None
        self.resolved = None
        self.suggestions = ()
        self.sentences = ()
        self.views.clear()
        self.binding_trace = None
        self.new_links = 0
        self.rejections.clear()
        self.decisions = ()
        self.pairs = ()
        self.frames = ()
        self.frame_indices = ()
        self.reused_control = False
        for attempt in self.attempts:
            attempt.reason = None
        for variant in self.variants.values():
            variant.revoke()

    def discover_links(self, catalogue: Catalogue, client: ReviewClient) -> Discovery | None:
        links = self.attempts[-2]
        self.binding_trace = catalogue.trace()
        if len(catalogue.slots) < 2:
            links.outcome = "no_candidates"
            discovery = catalogue.bind(LinkReply(relationships=[]))
        else:
            links.outcome = "unavailable"
            observation = catalogue.observation()
            if links.stage == "guided":
                observation["pairs"] = [{"left": left, "right": right} for left, right in self.pairs]
            discovery = client.request(links, observation, lambda text: catalogue.bind(parse_links(text)))
            if discovery is None:
                return None
        self.screen_discovery(discovery, client)
        return discovery

    def screen_discovery(self, discovery: Discovery, client: ReviewClient) -> None:
        self.binding_trace = discovery.catalogue.trace(discovery.receipts)
        self.rejections["links"] = discovery.rejections
        self.views["combined"] = discovery.combined
        self.verify_changes(client, self.attempts[-1], tuple(row.member_id for row in discovery.new_links),
                            discovery.observation, discovery.screen)

    def verify_changes(self, client: ReviewClient, attempt: ReviewAttempt, members: tuple[str, ...],
                       observation: Callable[[], dict[str, object]],
                       screen: Callable[[Verification], ExtractionResult]) -> None:
        self.new_links = len(members)
        if not members:
            attempt.outcome = "no_candidates"
            self.views["screened"] = screen(Verification(decisions=[]))
            return

        def bind(text: str) -> ExtractionResult:
            answer = parse_verification(text)
            result = screen(answer)
            self.decisions = tuple(ReviewDecision(member_id=members[item.index - 1], verdict=item.verdict)
                                   for item in answer.decisions)
            return result

        attempt.outcome = "unavailable"
        screened = client.request(attempt, observation(), bind)
        if screened is not None:
            self.views["screened"] = screened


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
    guidance_registrations: tuple[str, str] | None = None
    experiment_registrations: tuple[str, str, str] | None = None
    grounded_registration: str | None = None
    output: TrialOutput = field(default_factory=TrialOutput, init=False)

    def __post_init__(self) -> None:
        if self.grounded_registration is not None:
            if self.relation_registrations is None or self.guidance_registrations is not None or self.experiment_registrations is not None:
                raise ValueError("Grounded review requires only the control catalogue")
            for name, stages in (("recovery", ("verify", "verify")), ("pairs", ("guided", "verify"))):
                self.output.variants[name] = TrialOutput(attempts=[
                    ReviewAttempt(stage, "dependency_unavailable") for stage in stages
                ])
        if self.experiment_registrations is not None:
            if self.relation_registrations is None or self.guidance_registrations is not None:
                raise ValueError("Experiments require the control catalogue and exclude guidance")
            for name, stages in (("recovery", ("verify", "verify")), ("typing", ("types",)),
                                 ("propositions", ("frames", "project", "verify"))):
                self.output.variants[name] = TrialOutput(attempts=[
                    ReviewAttempt(stage, "dependency_unavailable") for stage in stages
                ])
        if self.guidance_registrations is not None:
            if self.relation_registrations is None:
                raise ValueError("Guidance requires the control catalogue")
            for name, stage in (("retained", "links"), ("guided", "guided"), ("refined", "refine")):
                self.output.variants[name] = TrialOutput(attempts=[
                    ReviewAttempt(stage, "dependency_unavailable"), ReviewAttempt("verify", "dependency_unavailable"),
                ])

    def revoke(self) -> None:
        self.output.revoke()
        # The grant is frozen. Revocation may only discard its prior material.
        object.__setattr__(self, "hints", ())

    def active(self, primary_registration: str | None = None) -> bool:
        if self.output.revoked or not self.current():
            return False
        try:
            if ((self.guidance_registrations is not None or self.experiment_registrations is not None or self.grounded_registration is not None)
                    and primary_registration is not None
                    and primary_registration != context_contract("phrases").registration_digest):
                return False
            if self.grounded_registration is not None and self.grounded_registration != relationship_contract("guided").registration_digest:
                return False
            if self.experiment_registrations is not None and self.experiment_registrations != tuple(
                relationship_contract(stage).registration_digest for stage in EXPERIMENT_STAGES
            ):
                return False
            if self.guidance_registrations is not None and self.guidance_registrations != tuple(
                relationship_contract(stage).registration_digest for stage in ("guided", "refine")
            ):
                return False
            if self.relation_registrations is not None and self.relation_registrations != tuple(
                relationship_contract(stage).registration_digest for stage in ("catalogue", "links")
            ):
                return False
            return self.registrations == tuple(
                context_contract(stage).registration_digest for stage in ("normalize", "verify")
            )
        except (OSError, ValueError, KeyError, YAMLError):
            return False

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
        if self.experiment_registrations is not None or self.grounded_registration is not None:
            out.variants["recovery"].views["mentions"] = raw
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
        if self.experiment_registrations is not None or self.grounded_registration is not None:
            client = replace(client, require_incomplete_model=True)
        discovery = out.discover_links(catalogue, client)
        if self.experiment_registrations is not None and not out.revoked:
            from memorii.core.semantic_ingestion.experiment_review import review_experiments

            review_experiments(catalogue, discovery, out, client)
        if self.grounded_registration is not None and not out.revoked:
            from memorii.core.semantic_ingestion.pair_review import review_pairs

            review_pairs(catalogue, discovery, out, client)
        if self.guidance_registrations is not None and not out.revoked:
            from memorii.core.semantic_ingestion.guidance_review import review_variants

            review_variants(catalogue, out, client)
