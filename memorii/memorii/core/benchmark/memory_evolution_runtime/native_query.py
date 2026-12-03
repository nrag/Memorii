"""Authorize and measure the provider-assisted interpretation of a belief read."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from memorii.core.benchmark.governed_provider_evidence import ObservedQueryInvocation
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.llm_provider.base import LLMProviderError
from memorii.core.llm_provider.models import LLMStructuredRequest, LLMStructuredResponse
from memorii.core.llm_provider.openai_provider import OpenAIStructuredClient
from memorii.core.llm_provider.runner import PromptLLMRunner
from memorii.core.llm_provider.structured_query_dispatch import StructuredQueryDispatchRecorder
from memorii.core.memory_evolution.query_analysis.analyzers import StructuredQueryAnalyzer
from memorii.core.memory_evolution.query_analysis.provider import PromptBackedStructuredQueryAnalysisProvider
from memorii.core.memory_evolution.temporal_contracts import QueryTemporalKind, TemporalAnchorCatalog
from memorii.core.prompts.registry import PromptRegistry

if TYPE_CHECKING:
    from memorii.core.benchmark.memory_evolution_runtime.runtime_session import RuntimeCheckpointReadRequest


class _AuthorizedQueryClient:
    provider_name = "openai"

    def __init__(self, recorder: StructuredQueryDispatchRecorder, authorize: Callable[[], bool]) -> None:
        self._client = OpenAIStructuredClient(dispatches=recorder, store=False)
        self._authorize = authorize

    def complete_structured(self, request: LLMStructuredRequest, *, config: LLMRuntimeConfig) -> LLMStructuredResponse:
        if not self._authorize():
            raise LLMProviderError("structured query egress is unavailable")
        return self._client.complete_structured(request, config=config)


class GovernedBeliefQueryRuntime:
    """Use model interpretation for belief intent and leave protected identity resolution to the host."""

    def __init__(self, config: LLMRuntimeConfig) -> None:
        if config.provider != "openai" or config.model is None or not config.has_live_provider() or config.max_retries != 0:
            raise ValueError("governed queries require a configured OpenAI model and observed SDK attempts")
        self._config = config
        self._model = config.model
        self._registry = PromptRegistry()
        self._recorder = StructuredQueryDispatchRecorder()

    def confirm(
        self, request: RuntimeCheckpointReadRequest, *, authorize: Callable[[RuntimeCheckpointReadRequest, str], bool],
    ) -> tuple[bool, ObservedQueryInvocation | None]:
        index = request.checkpoint_index
        if index is None or not authorize(request, self._model):
            return False, None

        def current() -> bool:
            return authorize(request, self._model)

        provider = PromptBackedStructuredQueryAnalysisProvider(
            runner=PromptLLMRunner(client=_AuthorizedQueryClient(self._recorder, current), config=self._config),
            registry=self._registry,
        )
        analyzer = StructuredQueryAnalyzer(
            provider, analyzer_name="prompt_backed_structured_query_analyzer", analyzer_version=provider.prompt_ref,
        )
        with self._recorder.invocation() as invocation_id:
            analysis = analyzer.analyze(
                query=request.query_or_task, language=request.query_language, reference_time=request.reference_time,
                entity_candidates=[], anchor_catalog=TemporalAnchorCatalog(),
            )
        attempts = self._recorder.attempts(invocation_id)
        if not attempts:
            return False, None
        frame = analysis.temporal_frame
        return (
            current() and analysis.failure_code is None and analysis.abstention_reason is None
            and analysis.predicate_id == "owner" and frame is not None and frame.temporal_kind == QueryTemporalKind.BELIEF
            and frame.evaluation_time == request.reference_time,
            ObservedQueryInvocation(index, invocation_id, attempts),
        )
