"""A single governed Responses dispatch for the project-assertion recovery profile."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from typing import Literal, Protocol

from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.open_graph_proposals import (
    OPEN_GRAPH_ISO_DATE_PROMPT,
    OPEN_GRAPH_OUTPUT_SCHEMA,
    OPEN_GRAPH_PROMPT,
    OpenGraphProposalAdapter,
    OpenGraphRejectedMember,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkError,
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import (
    ProjectAssertionDispatchRecorder,
    ProjectAssertionValidation,
)
from memorii.core.semantic_ingestion.project_assertions import (
    PROJECT_ASSERTIONS_OUTPUT_SCHEMA,
    PROJECT_ASSERTIONS_PROMPT,
)
from memorii.domain.enums import ExtractionFailureCode, ProviderAttemptStatus

ProjectAssertionDispatchOutcome = Literal[
    "accepted", "abstained", "retryable_failure", "rejected", "unavailable", "denied", "indeterminate"
]
_MODEL_ID = re.compile(r"[a-zA-Z0-9._:-]{1,80}")


class _ProposalAdapter(Protocol):
    def assess_response(
        self, *, request: BootstrapSemanticProposalRequestV3, response_text: str,
    ) -> tuple[ProviderSemanticProposal | None, ExtractionFailureCode | None]: ...


def luna_request_allows_egress(request: BootstrapSemanticProposalRequestV3) -> bool:
    governance = request.segment.segment_governance
    return (
        governance.egress_disposition == "allow_verbatim"
        and request.provider_egress_decision_digest == governance.provider_egress_decision_digest
    )


def owned_segment_text(request: BootstrapSemanticProposalRequestV3) -> str:
    """Resolve the admitted child in its parent buffer and verify the route digest."""
    segment = request.segment
    route = segment.bootstrap_projection.bootstrap_route
    context = segment.context_text
    start = context.segment_local_span.start + route.unicode_scalar_start - context.projection_span.start
    end = context.segment_local_span.start + route.unicode_scalar_end - context.projection_span.start
    if not 0 <= start < end <= len(segment.segment_text):
        raise ValueError("bootstrap segment is outside the retained parent text")
    text = segment.segment_text[start:end]
    if sha256(text.encode("utf-8")).hexdigest() != route.raw_segment_digest:
        raise ValueError("bootstrap segment text does not match its admitted route")
    return text


class LunaResponsesSdkError(OpenAIResponsesSdkError):
    """Classified SDK failure reported by an injected implementation."""

    def __init__(
        self, *args: object, status_code: int | None = None, connection_error: bool = False
    ) -> None:
        super().__init__(*args)
        self.status_code = status_code
        self.connection_error = connection_error


@dataclass(frozen=True)
class ProjectAssertionDispatchResult:
    """One governed dispatch and its closed recovery decision."""

    outcome: ProjectAssertionDispatchOutcome
    dispatched: bool
    proposal: ProviderSemanticProposal | None = None
    response_bytes: bytes | None = None
    rejected_members: tuple[OpenGraphRejectedMember, ...] = ()
    retryable_validation_rejection: bool = False

    def __post_init__(self) -> None:
        if self.outcome in {"accepted", "abstained"}:
            if (
                not self.dispatched or self.proposal is None or self.response_bytes is None
                or self.proposal.abstained != (self.outcome == "abstained")
            ):
                raise ValueError("Completed project assertion dispatch requires matching proposal evidence")
        elif self.proposal is not None or self.response_bytes is not None:
            raise ValueError("Unsuccessful project assertion dispatch cannot carry a proposal")
        if self.outcome in {"retryable_failure", "indeterminate"} and not self.dispatched:
            raise ValueError("Project assertion failure requires a dispatch")
        if self.rejected_members and (not self.dispatched or self.outcome not in {"accepted", "abstained", "rejected"}):
            raise ValueError("Rejected member diagnostics require an assessed response")
        if self.retryable_validation_rejection and (self.outcome != "rejected" or not self.dispatched):
            raise ValueError("Only a confirmed dispatched validation rejection can be retried")


class LunaProjectAssertionTransport:
    """Run one SDK call with a current dispatch permit and no SDK retries."""

    def __init__(
        self,
        *,
        adapter: _ProposalAdapter,
        egress_authorized: Callable[[BootstrapSemanticProposalRequestV3], bool],
        credential_resolver: Callable[[], str | None],
        model: str,
        dispatches: ProjectAssertionDispatchRecorder,
        sdk_factory: OpenAIResponsesSdkFactory | None = None,
    ) -> None:
        if _MODEL_ID.fullmatch(model) is None:
            raise ValueError("Governed project assertion extraction requires an exact provider model")
        self._adapter = adapter
        self._egress_authorized = egress_authorized
        self._credential_resolver = credential_resolver
        self._model = model
        self._dispatches = dispatches
        self._sdk_factory = sdk_factory
        self._prompt = PROJECT_ASSERTIONS_PROMPT
        self._output_schema = PROJECT_ASSERTIONS_OUTPUT_SCHEMA
        self._schema_name = "memorii_project_assertions"
        self._accepted_validation: Literal["accepted", "not_evaluated"] = "accepted"

    def dispatch_once(
        self, request: BootstrapSemanticProposalRequestV3, *, permit: Callable[[], bool]
    ) -> ProjectAssertionDispatchResult:
        if not luna_request_allows_egress(request) or not self._egress_authorized(request):
            return ProjectAssertionDispatchResult("denied", dispatched=False)
        try:
            source_text = owned_segment_text(request)
        except (AttributeError, TypeError, ValueError):
            return ProjectAssertionDispatchResult("denied", dispatched=False)
        api_key = self._credential_resolver()
        if not api_key:
            return ProjectAssertionDispatchResult("unavailable", dispatched=False)

        factory = self._sdk_factory
        sdk_error: type[Exception] = OpenAIResponsesSdkError
        if factory is None:
            try:
                from openai import OpenAI, OpenAIError
            except ImportError:
                return ProjectAssertionDispatchResult("unavailable", dispatched=False)
            factory = partial(OpenAI, base_url="https://api.openai.com/v1")
            sdk_error = OpenAIError
        try:
            create = factory(api_key=api_key, timeout=10.0, max_retries=0).responses.create
        except sdk_error:
            return ProjectAssertionDispatchResult("unavailable", dispatched=False)

        if not self._egress_authorized(request) or not permit() or not self._egress_authorized(request):
            return ProjectAssertionDispatchResult("denied", dispatched=False)
        ordinal = self._dispatches.begin(request, model=self._model)
        try:
            response = create(
                model=self._model,
                input=[
                    {"role": "system", "content": [{"type": "input_text", "text": self._prompt}]},
                    {"role": "user", "content": [{"type": "input_text", "text": source_text}]},
                ],
                text={"format": {
                    "type": "json_schema", "name": self._schema_name, "strict": True,
                    "schema": self._output_schema,
                }},
                store=False,
                background=False,
            )
        except sdk_error as error:
            current = self._egress_authorized(request)
            self._dispatches.finish(
                ordinal, actual_model=None, outcome="sdk_error", provider_status=ProviderAttemptStatus.PROVIDER_ERROR,
                semantic_validation="not_evaluated" if current else "egress_revoked",
                failure_code=ExtractionFailureCode.PROVIDER_ERROR,
            )
            if not current:
                return ProjectAssertionDispatchResult("denied", dispatched=True)
            return ProjectAssertionDispatchResult(_sdk_failure_outcome(error), dispatched=True)
        return self._assess_response(request, ordinal=ordinal, response=response)

    def _assess_response(
        self, request: BootstrapSemanticProposalRequestV3, *, ordinal: int, response: object,
    ) -> ProjectAssertionDispatchResult:
        current = self._egress_authorized(request)
        model = getattr(response, "model", None)
        actual_model = model if isinstance(model, str) and _MODEL_ID.fullmatch(model) is not None else None
        status = getattr(response, "status", None)
        if not isinstance(status, str) or status not in {"completed", "failed", "cancelled", "incomplete"}:
            current = self._egress_authorized(request)
            self._dispatches.finish(
                ordinal, actual_model=actual_model, outcome="response_received",
                provider_status=ProviderAttemptStatus.PROVIDER_ERROR,
                semantic_validation="not_evaluated" if current else "egress_revoked",
                failure_code=ExtractionFailureCode.PROVIDER_ERROR,
            )
            return ProjectAssertionDispatchResult("indeterminate" if current else "denied", dispatched=True)
        if status in {"failed", "cancelled"}:
            current = self._egress_authorized(request)
            self._dispatches.finish(
                ordinal, actual_model=actual_model, outcome="response_received",
                provider_status=ProviderAttemptStatus.PROVIDER_ERROR,
                semantic_validation="not_evaluated" if current else "egress_revoked",
                failure_code=ExtractionFailureCode.PROVIDER_ERROR,
            )
            return ProjectAssertionDispatchResult("retryable_failure" if current else "denied", dispatched=True)
        proposal: ProviderSemanticProposal | None = None
        response_bytes: bytes | None = None
        failure: ExtractionFailureCode | None = None
        rejected_members: tuple[OpenGraphRejectedMember, ...] = ()
        if current:
            output = _completed_output(response)
            if output is None:
                failure = ExtractionFailureCode.SCHEMA_VALIDATION
            elif actual_model != self._model:
                failure = ExtractionFailureCode.OUTPUT_VALIDATION
            else:
                response_text, response_bytes = output
                proposal, failure, rejected_members = self._assess_proposal(request=request, response_text=response_text)
            current = self._egress_authorized(request)

        provider_status = ProviderAttemptStatus.SUCCEEDED
        validation: ProjectAssertionValidation = "not_evaluated"
        if failure == ExtractionFailureCode.INVALID_JSON:
            provider_status = ProviderAttemptStatus.INVALID_JSON
        elif failure == ExtractionFailureCode.SCHEMA_VALIDATION:
            provider_status = ProviderAttemptStatus.SCHEMA_ERROR
        if not current:
            validation = "egress_revoked"
        elif failure == ExtractionFailureCode.OUTPUT_VALIDATION:
            validation = "invalid_evidence"
        elif failure is None and proposal is not None:
            validation = "abstained" if proposal.abstained else self._accepted_validation
        self._dispatches.finish(
            ordinal, actual_model=actual_model, outcome="response_received",
            provider_status=provider_status, semantic_validation=validation, failure_code=failure,
        )
        if not current:
            return ProjectAssertionDispatchResult("denied", dispatched=True)
        if failure is not None or proposal is None or response_bytes is None:
            return ProjectAssertionDispatchResult(
                "rejected", dispatched=True, rejected_members=rejected_members,
                retryable_validation_rejection=(
                    actual_model == self._model and not _response_refused(response) and failure in {
                        ExtractionFailureCode.INVALID_JSON, ExtractionFailureCode.SCHEMA_VALIDATION,
                        ExtractionFailureCode.OUTPUT_VALIDATION,
                    }
                ),
            )
        return ProjectAssertionDispatchResult(
            "abstained" if proposal.abstained else "accepted", dispatched=True,
            proposal=proposal, response_bytes=response_bytes, rejected_members=rejected_members,
        )

    def _assess_proposal(
        self, *, request: BootstrapSemanticProposalRequestV3, response_text: str,
    ) -> tuple[ProviderSemanticProposal | None, ExtractionFailureCode | None, tuple[OpenGraphRejectedMember, ...]]:
        proposal, failure = self._adapter.assess_response(request=request, response_text=response_text)
        return proposal, failure, ()


class LunaOpenGraphTransport(LunaProjectAssertionTransport):
    """Dispatch an open-vocabulary graph candidate through the same attempt recorder.

    This transport is not selected by an installed capability on its own;
    production activation must bind this prompt and schema to its authority.
    """

    def __init__(
        self,
        *,
        adapter: OpenGraphProposalAdapter,
        egress_authorized: Callable[[BootstrapSemanticProposalRequestV3], bool],
        credential_resolver: Callable[[], str | None],
        model: str,
        dispatches: ProjectAssertionDispatchRecorder,
        sdk_factory: OpenAIResponsesSdkFactory | None = None,
        literal_date_selection: object | None = None,
    ) -> None:
        from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
        from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2

        if (adapter.allow_source_bound_iso_dates != (literal_date_selection is not None)
                or literal_date_selection is not None and not isinstance(literal_date_selection, SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2)):
            raise ValueError("source date prompt requires its selected date capability")
        super().__init__(
            adapter=adapter, egress_authorized=egress_authorized, credential_resolver=credential_resolver,
            model=model, dispatches=dispatches, sdk_factory=sdk_factory,
        )
        self._literal_date_selection = literal_date_selection
        self._prompt = OPEN_GRAPH_ISO_DATE_PROMPT if literal_date_selection is not None else OPEN_GRAPH_PROMPT
        self._output_schema = OPEN_GRAPH_OUTPUT_SCHEMA
        self._schema_name = "memorii_open_graph"
        self._accepted_validation = "not_evaluated"

    def dispatch_once(
        self, request: BootstrapSemanticProposalRequestV3, *, permit: Callable[[], bool]
    ) -> ProjectAssertionDispatchResult:
        selection = self._literal_date_selection
        if selection is not None:
            from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
            from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2

            if not isinstance(selection, SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2):
                return ProjectAssertionDispatchResult("denied", dispatched=False)
            try:
                base_digest = getattr(request.segment.bootstrap_projection.bootstrap_route, "profile_selection_digest", None)
                if not isinstance(base_digest, str):
                    return ProjectAssertionDispatchResult("denied", dispatched=False)
                selection.verify_base(base_digest)
            except (AttributeError, OSError, ValueError):
                return ProjectAssertionDispatchResult("denied", dispatched=False)
            prompt_digest = sha256(OPEN_GRAPH_ISO_DATE_PROMPT.encode("utf-8")).hexdigest()
            prompt, proposer = request.registered_prompt, request.proposer_manifest
            if (prompt.prompt_ref != "memorii.open_graph_iso_date@1"
                    or prompt.prompt_registration_digest != selection.selection_digest
                    or prompt.prompt_content_digest != prompt_digest
                    or prompt.owner_fingerprint != selection.component_fingerprint
                    or proposer.proposer_id != "memorii-open-luna-graph-iso-date-v1"
                    or proposer.runtime_fingerprint != selection.component_fingerprint
                    or proposer.tokenizer_or_template_fingerprint != prompt_digest):
                return ProjectAssertionDispatchResult("denied", dispatched=False)
        elif request.registered_prompt.prompt_ref == "memorii.open_graph_iso_date@1":
            return ProjectAssertionDispatchResult("denied", dispatched=False)
        return super().dispatch_once(request, permit=permit)

    def _assess_proposal(
        self, *, request: BootstrapSemanticProposalRequestV3, response_text: str,
    ) -> tuple[ProviderSemanticProposal | None, ExtractionFailureCode | None, tuple[OpenGraphRejectedMember, ...]]:
        assert isinstance(self._adapter, OpenGraphProposalAdapter)
        assessment = self._adapter.assess_response_detailed(request=request, response_text=response_text)
        return assessment.proposal, assessment.failure, assessment.rejected_members


def _sdk_failure_outcome(error: Exception) -> ProjectAssertionDispatchOutcome:
    if isinstance(error, LunaResponsesSdkError):
        if error.connection_error:
            return "indeterminate"
        return "retryable_failure" if _confirmed_failure_status(error.status_code) else "indeterminate"
    try:
        from openai import APIConnectionError, APIStatusError
    except ImportError:
        return "indeterminate"
    if isinstance(error, APIConnectionError):
        from httpx import ConnectError, ConnectTimeout

        if isinstance(error.__cause__, ConnectError | ConnectTimeout):
            return "retryable_failure"
        return "indeterminate"
    if isinstance(error, APIStatusError):
        return "retryable_failure" if _confirmed_failure_status(error.status_code) else "indeterminate"
    return "indeterminate"


def _confirmed_failure_status(status: int | None) -> bool:
    """Count a completed provider error toward the user's three-call fallback budget."""
    return type(status) is int and 400 <= status <= 599  # noqa: E721 - Exclude bool.


def _response_refused(response: object) -> bool:
    output = getattr(response, "output", ())
    if not isinstance(output, list | tuple):
        return False
    return any(
        getattr(content, "type", None) == "refusal"
        for item in output
        for content in (getattr(item, "content", ()) if isinstance(getattr(item, "content", ()), list | tuple) else ())
    )


def _completed_output(response: object) -> tuple[str, bytes] | None:
    if getattr(response, "status", None) != "completed":
        return None
    output_items = getattr(response, "output", ())
    if not isinstance(output_items, list | tuple):
        return None
    for item in output_items:
        content_items = getattr(item, "content", ())
        if not isinstance(content_items, list | tuple):
            return None
        if any(getattr(content, "type", None) == "refusal" for content in content_items):
            return None
    output = getattr(response, "output_text", None)
    if not isinstance(output, str):
        return None
    try:
        return output, output.encode("utf-8")
    except UnicodeEncodeError:
        return None


__all__ = [
    "LunaProjectAssertionTransport",
    "LunaResponsesSdkError",
    "ProjectAssertionDispatchOutcome",
    "ProjectAssertionDispatchResult",
    "luna_request_allows_egress",
    "owned_segment_text",
]
