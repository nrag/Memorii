"""Eval-only Luna transport that separates mention discovery from assertions."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    ProjectAssertionDispatchOutcome,
    _completed_output,
    _sdk_failure_outcome,
)
from memorii.core.semantic_ingestion.open_graph_proposals import OpenGraphRejectedMember
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkError,
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import (
    _Identifier,
    _Quote,
    _Relation,
    _StrictActionRole,
    _StrictCorrection,
    _StrictRetraction,
    fewshot_graph_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    _unique,
    create_stanza_only_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1


class _StrictResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Mention(_StrictResponse):
    id: int = Field(ge=1)
    type: _Quote
    quote: _Quote
    occurrence: int = Field(ge=1)

    def production_entity(self) -> dict[str, object]:
        return {**self.model_dump(), "state": "none", "state_anchor": None, "state_evidence": None}


class _MentionResponse(_StrictResponse):
    entities: list[_Mention] = Field(max_length=64)


class _ActionState(_StrictResponse):
    id: _Identifier
    logical_action_id: _Identifier
    action_mention_id: int = Field(ge=1)
    assertion_quote: _Quote
    state_label: _Identifier
    state_anchor_quote: _Quote
    roles: list[_StrictActionRole] = Field(max_length=16)
    temporal_quotes: list[_Quote] = Field(max_length=16)


class _AssertionResponse(_StrictResponse):
    relationships: list[_Relation] = Field(max_length=64)
    action_states: list[_ActionState] = Field(max_length=64)
    corrections: list[_StrictCorrection] = Field(max_length=64)
    retractions: list[_StrictRetraction] = Field(max_length=64)


class _MentionDemonstration(_StrictResponse):
    source: _Quote
    answer: _MentionResponse


class _AssertionDemonstration(_StrictResponse):
    source: _Quote
    language: Literal["en", "es"]
    catalogue: _MentionResponse
    answer: _AssertionResponse


StageVariant = Literal["reference", "candidate"]
STAGE_VARIANTS: tuple[StageVariant, ...] = ("reference", "candidate")
_PROMPT_ASSETS = Path(__file__).with_name("luna_workflow_prompts")
_ISOLATION_PROMPT_ASSETS = Path(__file__).with_name("luna_isolation_prompts")


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class VerifiedMention(_Mention):
    start: int = Field(ge=0)
    end: int = Field(ge=1)


def _assertion_input(source: str, mentions: tuple[VerifiedMention, ...]) -> str:
    return _json({"source_text": source, "mentions": [item.model_dump() for item in mentions]})


def _assess_mentions(response_text: str, source: str):
    rows = _MentionResponse.model_validate_json(response_text).entities
    proposal, rejected = fewshot_graph_candidate(_json({
        "entities": [row.production_entity() for row in rows], "relationships": [],
        "action_states": [], "corrections": [], "retractions": [],
    }), source=source)
    verified = []
    by_id = {f"entity:{row.id}": row for row in rows}
    for mention in proposal.mentions:
        context = _unique(source, mention.mention_context_quote, 0, len(source))
        start, end = _unique(source, mention.mention_quote, *context)
        row = by_id[mention.local_id]
        verified.append(VerifiedMention(**row.model_dump(), start=start, end=end))
    return proposal, tuple(verified), rejected, by_id


def _assess_assertions(
    response_text: str, source: str, mentions: tuple[VerifiedMention, ...], mention_rows: dict[str, _Mention],
):
    graph = _AssertionResponse.model_validate_json(response_text)
    catalog = {mention.id: mention for mention in mentions}
    states, rejected = [], []
    for state in graph.action_states:
        anchor = catalog.get(state.action_mention_id)
        try:
            assertion = _unique(source, state.assertion_quote, 0, len(source))
            if (anchor is None or _unique(source, anchor.quote, *assertion) != (anchor.start, anchor.end)
                    or any(not role.mention_ids or len(role.mention_ids) != len(role.grounding_quotes)
                           for role in state.roles)):
                raise ValueError("state does not ground its action occurrence and roles")
        except ValueError:
            rejected.append(OpenGraphRejectedMember("action_state", state.id, "invalid_source_evidence"))
            continue
        states.append({
            **state.model_dump(exclude={"action_mention_id"}), "action_anchor_quote": anchor.quote,
        })
    proposal, adapter_rejections = fewshot_graph_candidate(_json({
        **graph.model_dump(),
        "entities": [mention_rows[f"entity:{item.id}"].production_entity() for item in mentions],
        "action_states": states,
    }), source=source)
    return proposal, (*rejected, *adapter_rejections)


@dataclass(frozen=True)
class _StagePrompt:
    schema_name: str
    system: str
    schema: dict[str, object]
    examples: tuple[dict[str, str], ...]

    def fingerprints(self) -> dict[str, str]:
        return {
            "schema_name": self.schema_name,
            "system_prompt_sha256": sha256(self.system.encode("utf-8")).hexdigest(),
            "output_schema_sha256": sha256(_json(self.schema).encode("utf-8")).hexdigest(),
            "demonstration_messages_sha256": sha256(_json(self.examples).encode("utf-8")).hexdigest(),
        }


def _mention_stage_prompt(assets: Path = _PROMPT_ASSETS) -> _StagePrompt:
    demonstrations = TypeAdapter(list[_MentionDemonstration]).validate_json(
        (assets / "mentions.json").read_bytes(),
    )
    messages = []
    for demo in demonstrations:
        answer = demo.answer.model_dump_json()
        _, _, rejected, _ = _assess_mentions(answer, demo.source)
        if rejected:
            raise ValueError(f"Luna mention demonstration has unbound mentions: {rejected}")
        messages.extend(({"role": "user", "content": demo.source}, {"role": "assistant", "content": answer}))
    return _StagePrompt(
        "memorii_luna_mentions", (assets / "mentions.txt").read_text(encoding="utf-8"),
        _MentionResponse.model_json_schema(), tuple(messages),
    )


def _assertion_stage_prompt(assets: Path = _PROMPT_ASSETS) -> _StagePrompt:
    demonstrations = TypeAdapter(list[_AssertionDemonstration]).validate_json(
        (assets / "assertions.json").read_bytes(),
    )
    messages = []
    for demo in demonstrations:
        source = demo.source
        _, catalogue, mention_rejections, mention_rows = _assess_mentions(demo.catalogue.model_dump_json(), source)
        if mention_rejections:
            raise ValueError(f"Luna assertion demonstration has unbound mentions: {mention_rejections}")
        answer = demo.answer.model_dump_json()
        proposal, assertion_rejections = _assess_assertions(answer, source, catalogue, mention_rows)
        source_digest = sha256(source.encode("utf-8")).hexdigest()
        candidate = create_stanza_only_candidate(
            source_id="luna-assertion-demonstration", source_digest=source_digest, source_text=source,
            source_start=0, source_end=len(source), language=demo.language, selection_digest=source_digest,
            origin="luna", proposal=proposal,
        )
        if assertion_rejections or candidate.rejected_members:
            raise ValueError(f"Luna assertion demonstration has unbound members: "
                             f"{assertion_rejections or candidate.rejected_members}")
        messages.extend((
            {"role": "user", "content": _assertion_input(source, catalogue)},
            {"role": "assistant", "content": answer},
        ))
    return _StagePrompt(
        "memorii_luna_assertions", (assets / "assertions.txt").read_text(encoding="utf-8"),
        _AssertionResponse.model_json_schema(), tuple(messages),
    )


_StageOutcome = ProjectAssertionDispatchOutcome | Literal["skipped"]
_TraceOutcome = TypeVar("_TraceOutcome", bound=_StageOutcome, covariant=True)


@dataclass(frozen=True)
class StageTrace(Generic[_TraceOutcome]):
    stage: Literal["graph", "mentions", "assertions"]
    outcome: _TraceOutcome
    provider_attempts: int
    elapsed_ms: float


@dataclass(frozen=True)
class StagedLunaResult:
    outcome: ProjectAssertionDispatchOutcome
    proposal: ProviderSemanticProposal | None
    mention_response_bytes: bytes | None
    rejected_members: tuple[OpenGraphRejectedMember, ...]
    stages: tuple[StageTrace[_StageOutcome], StageTrace[_StageOutcome]]


@dataclass(frozen=True)
class _StageResponse:
    outcome: ProjectAssertionDispatchOutcome
    attempts: int
    output: tuple[str, bytes] | None = None


@dataclass(frozen=True)
class MentionStageResult:
    trace: StageTrace[ProjectAssertionDispatchOutcome]
    proposal: ProviderSemanticProposal | None
    mentions: tuple[VerifiedMention, ...]
    rejected_members: tuple[OpenGraphRejectedMember, ...]
    response_bytes: bytes | None
    _mention_rows: dict[str, _Mention]


@dataclass(frozen=True)
class AssertionInput:
    source: str
    mentions: tuple[VerifiedMention, ...]
    proposal: ProviderSemanticProposal
    payload: str
    _mention_rows: dict[str, _Mention]


def rebind_assertion_input(source: str, mentions: tuple[VerifiedMention, ...]) -> AssertionInput:
    """Re-run the stage parser and verify the persisted coordinates before serialization."""
    response = _json({
        "entities": [item.model_dump(exclude={"start", "end"}) for item in mentions],
    })
    proposal, rebound, rejected, rows = _assess_mentions(response, source)
    if not rebound or rejected or rebound != mentions:
        raise ValueError("verified mentions do not bind to their source and recorded occurrences")
    return AssertionInput(source, rebound, proposal, _assertion_input(source, rebound), rows)


@dataclass(frozen=True)
class AssertionStageResult:
    trace: StageTrace[ProjectAssertionDispatchOutcome]
    proposal: ProviderSemanticProposal
    rejected_members: tuple[OpenGraphRejectedMember, ...]


class _StageTransport:
    """Share the authorization and provider settings across all stage requests."""

    def __init__(
        self, *, model: str, is_authorized: Callable[[StanzaOnlyRequestV1], bool],
        credential_resolver: Callable[[], str | None], sdk_factory: OpenAIResponsesSdkFactory | None = None,
    ) -> None:
        if re.fullmatch(r"[a-zA-Z0-9._:-]{1,80}", model) is None:
            raise ValueError("Luna extraction requires an explicit provider model")
        self._model = model
        self._authorized = is_authorized
        self._credentials = credential_resolver
        self._factory = sdk_factory

    def _extract_mentions(
        self, request: StanzaOnlyRequestV1, source_text: str, prompt: _StagePrompt, permit: Callable[[], bool],
    ) -> MentionStageResult:
        start = perf_counter()
        response = self._dispatch(request, source_text, prompt, source_text, permit)
        outcome, proposal, verified, rejected, mention_rows = response.outcome, None, (), (), {}
        raw_mentions = None
        if response.output is not None:
            output_text, raw_mentions = response.output
            try:
                proposal, verified, rejected, mention_rows = _assess_mentions(output_text, source_text)
            except ValueError:
                outcome = "rejected"
                raw_mentions = None
            else:
                if not verified:
                    outcome = "rejected" if rejected else "abstained"
                    if rejected:
                        proposal = None
        mentions = StageTrace("mentions", outcome, response.attempts, (perf_counter() - start) * 1_000)
        return MentionStageResult(mentions, proposal, verified, rejected, raw_mentions, mention_rows)

    def _extract_assertions(
        self, request: StanzaOnlyRequestV1, assertion_input: AssertionInput, prompt: _StagePrompt,
        permit: Callable[[], bool],
    ) -> AssertionStageResult:
        start = perf_counter()
        response = self._dispatch(
            request, assertion_input.source, prompt, assertion_input.payload, permit,
        )
        outcome, proposal, rejected = response.outcome, assertion_input.proposal, ()
        if response.output is not None:
            try:
                proposal, rejected = _assess_assertions(
                    response.output[0], assertion_input.source, assertion_input.mentions, assertion_input._mention_rows,
                )
            except ValueError:
                outcome = "rejected"
        assertions = StageTrace("assertions", outcome, response.attempts, (perf_counter() - start) * 1_000)
        return AssertionStageResult(assertions, proposal, rejected)

    def _dispatch(
        self, request: StanzaOnlyRequestV1, source: str, prompt: _StagePrompt, user: str, permit: Callable[[], bool],
    ) -> _StageResponse:
        if request.source_text_digest != sha256(source.encode("utf-8")).hexdigest() or not self._authorized(request):
            return _StageResponse("denied", 0)
        api_key = self._credentials()
        if not api_key:
            return _StageResponse("unavailable", 0)
        factory, sdk_error = self._factory, OpenAIResponsesSdkError
        if factory is None:
            try:
                from openai import OpenAI, OpenAIError
            except ImportError:
                return _StageResponse("unavailable", 0)
            factory, sdk_error = partial(OpenAI, base_url="https://api.openai.com/v1"), OpenAIError
        try:
            create = factory(api_key=api_key, timeout=10.0, max_retries=0).responses.create
        except sdk_error:
            return _StageResponse("unavailable", 0)
        if not self._authorized(request) or not permit() or not self._authorized(request):
            return _StageResponse("denied", 0)
        try:
            result = create(
                model=self._model,
                input=[{"role": "system", "content": prompt.system}, *prompt.examples,
                       {"role": "user", "content": [{"type": "input_text", "text": user}]}],
                text={"format": {"type": "json_schema", "name": prompt.schema_name, "strict": True,
                                 "schema": prompt.schema}},
                store=False, background=False, service_tier="default",
                reasoning={"effort": "none"}, max_output_tokens=1000,
            )
        except sdk_error as error:
            return _StageResponse(_sdk_failure_outcome(error) if self._authorized(request) else "denied", 1)
        if not self._authorized(request):
            return _StageResponse("denied", 1)
        status = getattr(result, "status", None)
        if status in ("failed", "cancelled"):
            return _StageResponse("retryable_failure", 1)
        if status != "completed":
            return _StageResponse("indeterminate", 1)
        output = _completed_output(result)
        if output is None or getattr(result, "model", None) != self._model:
            return _StageResponse("rejected", 1)
        return _StageResponse("accepted", 1, output)


class StagedLunaTransport(_StageTransport):
    """Run two individually authorized Responses calls, without SDK retries."""

    def __init__(
        self, *, model: str, is_authorized: Callable[[StanzaOnlyRequestV1], bool],
        credential_resolver: Callable[[], str | None], sdk_factory: OpenAIResponsesSdkFactory | None = None,
    ) -> None:
        super().__init__(model=model, is_authorized=is_authorized, credential_resolver=credential_resolver,
                         sdk_factory=sdk_factory)
        self._mention_prompt = _mention_stage_prompt()
        self._assertion_prompt = _assertion_stage_prompt()

    def prompt_fingerprints(self) -> dict[str, dict[str, str]]:
        return {"mentions": self._mention_prompt.fingerprints(), "assertions": self._assertion_prompt.fingerprints()}

    def __call__(self, request: StanzaOnlyRequestV1, *, source_text: str, permit: Callable[[], bool]) -> StagedLunaResult:
        mentions = self._extract_mentions(request, source_text, self._mention_prompt, permit)
        if not mentions.mentions or mentions.proposal is None:
            return StagedLunaResult(mentions.trace.outcome, mentions.proposal, mentions.response_bytes,
                                    mentions.rejected_members, (mentions.trace, StageTrace("assertions", "skipped", 0, 0.0)))
        assertion_input = AssertionInput(source_text, mentions.mentions, mentions.proposal,
                                        _assertion_input(source_text, mentions.mentions), mentions._mention_rows)
        assertions = self._extract_assertions(request, assertion_input, self._assertion_prompt, permit)
        return StagedLunaResult(assertions.trace.outcome, assertions.proposal, mentions.response_bytes,
                                (*mentions.rejected_members, *assertions.rejected_members), (mentions.trace, assertions.trace))


class LunaMentionTransport(_StageTransport):
    def __init__(
        self, *, variant: StageVariant, model: str, is_authorized: Callable[[StanzaOnlyRequestV1], bool],
        credential_resolver: Callable[[], str | None], sdk_factory: OpenAIResponsesSdkFactory | None = None,
    ) -> None:
        super().__init__(model=model, is_authorized=is_authorized, credential_resolver=credential_resolver,
                         sdk_factory=sdk_factory)
        self._prompt = _mention_stage_prompt(_ISOLATION_PROMPT_ASSETS if variant == "candidate" else _PROMPT_ASSETS)

    def prompt_fingerprints(self) -> dict[str, dict[str, str]]:
        return {"mentions": self._prompt.fingerprints()}

    def __call__(self, request: StanzaOnlyRequestV1, *, source_text: str,
                 permit: Callable[[], bool]) -> MentionStageResult:
        return self._extract_mentions(request, source_text, self._prompt, permit)


class LunaAssertionTransport(_StageTransport):
    def __init__(
        self, *, variant: StageVariant, model: str, is_authorized: Callable[[StanzaOnlyRequestV1], bool],
        credential_resolver: Callable[[], str | None], sdk_factory: OpenAIResponsesSdkFactory | None = None,
    ) -> None:
        super().__init__(model=model, is_authorized=is_authorized, credential_resolver=credential_resolver,
                         sdk_factory=sdk_factory)
        self._prompt = _assertion_stage_prompt(_ISOLATION_PROMPT_ASSETS if variant == "candidate" else _PROMPT_ASSETS)

    def prompt_fingerprints(self) -> dict[str, dict[str, str]]:
        return {"assertions": self._prompt.fingerprints()}

    def __call__(self, request: StanzaOnlyRequestV1, *, assertion_input: AssertionInput,
                 permit: Callable[[], bool]) -> AssertionStageResult:
        return self._extract_assertions(request, assertion_input, self._prompt, permit)
