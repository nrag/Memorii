"""OpenAI Responses binding for the project-assertions semantic profile."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Protocol

from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder
from memorii.core.semantic_ingestion.project_assertions import (
    PROJECT_ASSERTIONS_OUTPUT_SCHEMA,
    PROJECT_ASSERTIONS_PROMPT,
    ProjectAssertionProviderProposalAdapter,
)
from memorii.domain.enums import ExtractionFailureCode, ProviderAttemptStatus

OPENAI_PROJECT_ASSERTIONS_MODEL = "gpt-4.1-nano"


class OpenAIResponsesClient(Protocol):
    """Narrow provider boundary with no graph or source-store access."""

    def complete(
        self,
        *,
        api_key: str,
        model: str,
        system_prompt: str,
        source_segment: str,
        output_schema: dict[str, object],
        store: bool,
        background: bool,
    ) -> str | None: ...


class _ResponsesEndpoint(Protocol):
    def create(self, **kwargs: Any) -> object: ...


class _ResponsesSdk(Protocol):
    @property
    def responses(self) -> _ResponsesEndpoint: ...


class OpenAIResponsesSdkFactory(Protocol):
    """Construct the SDK used by the fixed Responses request envelope."""

    def __call__(self, *, api_key: str, timeout: float, max_retries: int) -> _ResponsesSdk: ...


class OpenAIResponsesSdkError(RuntimeError):
    """A recoverable SDK failure reported by an injected implementation."""


@dataclass(frozen=True)
class _WireResult:
    ordinal: int | None = None
    model: str | None = None
    output: str | None = None
    sdk_error: bool = False


class OpenAIResponsesApiClient:
    """Direct Responses API client with fixed request limits."""

    def __init__(self, *, sdk_factory: OpenAIResponsesSdkFactory | None = None) -> None:
        self._sdk_factory = sdk_factory

    def complete(
        self,
        *,
        api_key: str,
        model: str,
        system_prompt: str,
        source_segment: str,
        output_schema: dict[str, object],
        store: bool,
        background: bool,
    ) -> str | None:
        return self._complete(
            api_key=api_key, model=model, system_prompt=system_prompt, source_segment=source_segment,
            output_schema=output_schema, store=store, background=background,
        ).output

    def _complete(
        self, *, api_key: str, model: str, system_prompt: str, source_segment: str,
        output_schema: dict[str, object], store: bool, background: bool,
        start: Callable[[], int | None] | None = None,
    ) -> _WireResult:
        factory = self._sdk_factory
        if factory is None:
            try:
                from openai import OpenAI, OpenAIError
            except ImportError:
                return _WireResult()
            factory = OpenAI
            sdk_error = OpenAIError
        else:
            sdk_error = OpenAIResponsesSdkError
        try:
            create = factory(api_key=api_key, timeout=10.0, max_retries=0).responses.create
        except sdk_error:
            return _WireResult()
        ordinal = start() if start is not None else None
        if start is not None and ordinal is None:
            return _WireResult()
        try:
            response = create(
                model=model,
                input=[
                    {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
                    {"role": "user", "content": [{"type": "input_text", "text": source_segment}]},
                ],
                text={"format": {"type": "json_schema", "name": "memorii_project_assertions", "strict": True, "schema": output_schema}},
                store=store, background=background,
            )
        except sdk_error:
            return _WireResult(ordinal=ordinal, sdk_error=True)
        value = getattr(response, "output_text", None)
        actual_model = getattr(response, "model", None)
        if not isinstance(actual_model, str) or re.fullmatch(r"[a-zA-Z0-9._:-]{1,80}", actual_model) is None:
            actual_model = None
        return _WireResult(ordinal=ordinal, model=actual_model, output=value if isinstance(value, str) else None)


class BootstrapV3OpenAIProjectAssertionsTransport:
    """The V3 transport; egress authority is checked before credentials or I/O."""

    def __init__(
        self,
        *,
        adapter: ProjectAssertionProviderProposalAdapter,
        egress_authorized: Callable[[BootstrapSemanticProposalRequestV3], bool],
        credential_resolver: Callable[[], str | None],
        client: OpenAIResponsesClient | None = None,
        dispatches: ProjectAssertionDispatchRecorder | None = None,
        model: str | None = None,
    ) -> None:
        self._adapter = adapter
        self._egress_authorized = egress_authorized
        self._credential_resolver = credential_resolver
        self._client = client or OpenAIResponsesApiClient()
        if model is not None and dispatches is None:
            raise ValueError("governed project assertion extraction requires dispatch evidence")
        if dispatches is not None and not isinstance(self._client, OpenAIResponsesApiClient):
            raise ValueError("project assertion dispatch evidence requires the Responses SDK boundary")
        self._dispatches = dispatches
        self._model = model if model is not None else OPENAI_PROJECT_ASSERTIONS_MODEL
        self._require_actual_model = model is not None

    def __call__(self, request: BootstrapSemanticProposalRequestV3) -> tuple[ProviderSemanticProposal, bytes] | None:
        if request.provider_egress_decision_digest is None or not self._egress_authorized(request):
            return None
        api_key = self._credential_resolver()
        if not api_key:
            return None
        dispatches = self._dispatches
        if dispatches is None:
            complete = self._client.complete
        else:
            assert isinstance(self._client, OpenAIResponsesApiClient)
            complete = partial(
                self._client._complete,
                start=lambda: (
                    dispatches.begin(request, model=self._model)
                    if self._egress_authorized(request) else None
                ),
            )
        result = complete(
            api_key=api_key, model=self._model,
            system_prompt=PROJECT_ASSERTIONS_PROMPT,
            source_segment=request.segment.segment_text,
            output_schema=PROJECT_ASSERTIONS_OUTPUT_SCHEMA,
            store=False, background=False,
        )
        if isinstance(result, _WireResult):
            assert dispatches is not None
            return self._finish_dispatch(request, result, dispatches)
        # Revalidate after remote egress so authority revoked while the request
        # was in flight cannot reach normalization or graph publication.
        if result is None or not self._egress_authorized(request):
            return None
        proposal = self._adapter.from_response(request=request, response_text=result)
        if proposal is None or not self._egress_authorized(request):
            return None
        return proposal, result.encode("utf-8")

    def _finish_dispatch(
        self, request: BootstrapSemanticProposalRequestV3, result: _WireResult,
        dispatches: ProjectAssertionDispatchRecorder,
    ) -> tuple[ProviderSemanticProposal, bytes] | None:
        ordinal = result.ordinal
        if ordinal is None:
            return None
        if result.sdk_error:
            dispatches.finish(
                ordinal, actual_model=None, outcome="sdk_error",
                provider_status=ProviderAttemptStatus.PROVIDER_ERROR, failure_code=ExtractionFailureCode.PROVIDER_ERROR,
            )
            return None
        if result.output is None or (self._require_actual_model and result.model is None):
            dispatches.finish(
                ordinal, actual_model=result.model, outcome="response_received",
                provider_status=(
                    ProviderAttemptStatus.SCHEMA_ERROR if self._require_actual_model else ProviderAttemptStatus.PROVIDER_ERROR
                ),
                semantic_validation="invalid_evidence" if self._require_actual_model else "not_evaluated",
                failure_code=(
                    ExtractionFailureCode.SCHEMA_VALIDATION if self._require_actual_model else ExtractionFailureCode.PROVIDER_ERROR
                ),
            )
            return None
        current = self._egress_authorized(request)
        proposal, failure = None, None
        if current:
            if self._require_actual_model and self._model != result.model:
                failure = ExtractionFailureCode.OUTPUT_VALIDATION
            else:
                proposal, failure = self._adapter.assess_response(request=request, response_text=result.output)
        current = current and self._egress_authorized(request)
        if failure == ExtractionFailureCode.INVALID_JSON:
            status = ProviderAttemptStatus.INVALID_JSON
        elif failure == ExtractionFailureCode.SCHEMA_VALIDATION:
            status = ProviderAttemptStatus.SCHEMA_ERROR
        else:
            status = ProviderAttemptStatus.SUCCEEDED
        dispatches.finish(
            ordinal, actual_model=result.model, outcome="response_received", provider_status=status,
            semantic_validation=(
                "egress_revoked" if not current else "invalid_evidence" if failure == ExtractionFailureCode.OUTPUT_VALIDATION
                else "not_evaluated" if failure is not None or proposal is None
                else "abstained" if proposal.abstained else "accepted"
            ),
            failure_code=failure,
        )
        if not current or proposal is None:
            return None
        return proposal, result.output.encode("utf-8")


__all__ = [
    "BootstrapV3OpenAIProjectAssertionsTransport", "OPENAI_PROJECT_ASSERTIONS_MODEL",
    "OpenAIResponsesApiClient", "OpenAIResponsesClient",
    "OpenAIResponsesSdkError", "OpenAIResponsesSdkFactory",
]
