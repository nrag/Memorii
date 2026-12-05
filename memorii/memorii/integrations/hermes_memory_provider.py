"""Optional NousResearch Hermes external-memory provider bridge.

This module is loaded by Hermes through its entry-point discovery mechanism.
It deliberately imports the Hermes ABC here, rather than from Memorii's normal
package roots, so installing or importing Memorii does not require Hermes.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from agent.memory_provider import MemoryProvider  # pyright: ignore[reportMissingImports]

from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedHostIngress
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.catalog_inspection import (
    CatalogBrowseResponse,
    CatalogRelationInspectionResponse,
    StructuredRecallDiagnosisResponse,
)
from memorii.core.semantic_ingestion.structured_fact_read import (
    StructuredFactReadRequest,
    StructuredFactReadResponse,
)
from memorii.core.storage_administration.service import StorageAdministrationError
from memorii.integrations.catalog_read_binding import (
    CATALOG_METADATA_TOOL_NAMES,
    CATALOG_READ_TOOL_NAMES,
    CatalogReadBinding,
    CatalogReadOptIn,
    catalog_read_tool_schemas,
    dispatch_catalog_read,
    stock_hermes_catalog_read_enabled,
)
from memorii.integrations.hermes_local_authority import LocalLevel2AuthorityError
from memorii.integrations.hermes_provider import HermesMemoryProvider, build_started_hermes_memory_provider
from memorii.integrations.hermes_runtime_binding import (
    HermesAuthenticatedForwardingReceipt,
    HermesAuthenticatedOriginReceipt,
    HermesOriginReceipt,
    HermesProviderRuntimeBinding,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.learned_entity_subtype import LearnedEntitySubtypeAuthoringRequest
    from memorii.core.semantic_ingestion.learned_relation import (
        LearnedRelationAuthoringRequest,
        OntologyCandidateReceipt,
        OntologyCandidateReview,
    )

_SERVICE_FACTORY_ENTRY_POINT_GROUP = "memorii.hermes.provider_service"
_FIRST_PARTY_FACTORY_VALUE = "memorii.integrations.hermes_factory:build_local_level2_runtime_binding"
_ReadResult = TypeVar("_ReadResult")


@dataclass(frozen=True)
class HermesProviderServiceContext:
    """Deployment-owned inputs for constructing one configured provider service."""

    storage_root: Path
    hermes_home: Path
    session_id: str
    user_id: str | None
    agent_identity: object | None
    platform: object | None
    agent_context: object | None
    agent_workspace: object | None
    parent_session_id: object | None
    catalog_read_opt_in: CatalogReadOptIn | Callable[[], CatalogReadOptIn | None] | None = None
    catalog_read_session: Callable[[], str] | None = None
    stock_catalog_read: bool = False


@dataclass(frozen=True)
class HermesIngressRequest:
    """Host evidence supplied to the deployment-owned ingress issuer."""

    hook: str
    session_id: str
    user_id: str | None
    agent_identity: object | None
    turn_author: dict[str, Any] | None
    received_at: datetime
    upstream_origin_receipt: HermesOriginReceipt | None = None


class MemoriiHermesMemoryProvider(MemoryProvider):
    """Adapt Hermes lifecycle hooks to the canonical Memorii provider."""

    def __init__(self) -> None:
        self._provider: HermesMemoryProvider | None = None
        self._session_id = ""
        self._default_user_id: str | None = None
        self._turn_user_id: ContextVar[str | None] = ContextVar("memorii_hermes_turn_user_id", default=None)
        self._agent_identity: object | None = None
        self._issue_ingress: Callable[[HermesIngressRequest], AuthenticatedHostIngress] | None = None
        self._completed_turn_runtime: object | None = None
        self._protected_release: Callable[[], AbstractContextManager[None]] | None = None
        self._protected_catalog_release: Callable[[], AbstractContextManager[None]] | None = None
        self._protected_stock_read_release: Callable[[], AbstractContextManager[None]] | None = None
        self._close_storage: Callable[[], None] | None = None
        self._catalog_read: CatalogReadBinding | None = None
        self._stock_catalog_read = False
        self._absent_author_id = "memorii.hermes.author.absent.v1"
        self._revoke_structured_submission_grant: Callable[[str], None] | None = None
        self._activate_learned_candidate: Callable[[str], object] | None = None
        self._approve_learned_candidate: Callable[[str], OntologyCandidateReceipt] | None = None
        self._review_learned_candidate: Callable[[str], OntologyCandidateReview] | None = None
        self._reject_learned_candidate: Callable[[str], Literal["rejected"]] | None = None
        self._prepare_learned_rebase: Callable[[], OntologyCandidateReceipt] | None = None
        self._author_learned_relation: Callable[[LearnedRelationAuthoringRequest], OntologyCandidateReceipt] | None = None
        self._author_learned_entity_subtype: Callable[[LearnedEntitySubtypeAuthoringRequest], OntologyCandidateReceipt] | None = None
        self._retry_learned_catalog_refresh: Callable[[], bool] | None = None
        self._select_prior_learned_version: Callable[[str], object] | None = None
        self._learned_ontology_runtime: object | None = None
        self._learned_ontology_status: Callable[[], object] | None = None
        self._origin_receipts: dict[
            tuple[str, int], HermesAuthenticatedOriginReceipt
        ] = {}
        self._pending_forwarding_receipts: dict[
            tuple[str, str], HermesAuthenticatedForwardingReceipt
        ] = {}
        self._issue_origin_receipt: Callable[
            [str, int, str, str], HermesAuthenticatedOriginReceipt
        ] | None = None
        self._issue_forwarding_receipt: Callable[
            [HermesAuthenticatedOriginReceipt, str, str],
            HermesAuthenticatedForwardingReceipt,
        ] | None = None

    @property
    def name(self) -> str:
        return "memorii"

    def is_available(self) -> bool:
        """Hermes discovery loads only the configured deployment factory."""

        return _service_factory_status()[0] is not None

    def unavailable_reason(self) -> str:
        """Explain unavailable external configuration without touching storage."""

        return _service_factory_status()[1] or ""

    def initialize(self, session_id: str, **kwargs: Any) -> None:
        storage_root = _resolve_storage_root(hermes_home=kwargs.get("hermes_home"))
        resolved_session_id = _require_nonempty_text(session_id, "session_id")
        user_id = _optional_text(kwargs.get("user_id")) or _optional_text(kwargs.get("user_id_alt"))
        factory, reason = _service_factory_status()
        if factory is None:
            raise RuntimeError(f"Memorii Hermes provider is unavailable: {reason}")
        stock_read = (
            kwargs.get("catalog_read_opt_in") is None
            and stock_hermes_catalog_read_enabled()
            and all(
                kwargs.get(key) is None or _optional_text(kwargs[key]) is not None
                for key in ("user_id", "user_id_alt")
            )
        )
        binding = factory(
            HermesProviderServiceContext(
                storage_root=storage_root,
                hermes_home=_path_from_value(kwargs.get("hermes_home"), "hermes_home"),
                session_id=resolved_session_id,
                user_id=user_id,
                agent_identity=kwargs.get("agent_identity"),
                platform=kwargs.get("platform"),
                agent_context=kwargs.get("agent_context"),
                agent_workspace=kwargs.get("agent_workspace"),
                # This is an execution-boundary marker, not user text.  Keep
                # opaque host values intact so the factory can fail closed.
                parent_session_id=kwargs.get("parent_session_id"),
                catalog_read_opt_in=kwargs.get("catalog_read_opt_in"),
                catalog_read_session=lambda: self._session_id if self._default_user_id == user_id else "",
                stock_catalog_read=stock_read,
            )
        )
        if type(binding) is not HermesProviderRuntimeBinding:
            raise TypeError("Memorii Hermes service factory must return HermesProviderRuntimeBinding")
        if not isinstance(binding.service, ProviderMemoryService) or not callable(binding.issue_ingress):
            raise TypeError("Memorii Hermes runtime binding is invalid")
        try:
            if binding.verify_source_only_startup is None:
                provider = build_started_hermes_memory_provider(service=binding.service)
            else:
                binding.verify_source_only_startup()
                provider = HermesMemoryProvider(service=binding.service)
        except (OSError, RuntimeError, TypeError, ValueError):
            if binding.close_storage is not None:
                try:
                    close = getattr(binding.completed_turn_runtime, "close", None)
                    if callable(close):
                        close()
                finally:
                    binding.close_storage()
            raise
        self._provider = provider
        self._session_id = resolved_session_id
        self._default_user_id = user_id
        self._turn_user_id.set(user_id)
        self._agent_identity = kwargs.get("agent_identity")
        self._issue_ingress = binding.issue_ingress
        self._completed_turn_runtime = binding.completed_turn_runtime
        self._protected_release = binding.protected_release
        self._protected_catalog_release = binding.protected_catalog_release
        self._protected_stock_read_release = binding.protected_stock_read_release
        self._close_storage = binding.close_storage
        self._catalog_read = binding.catalog_read
        self._stock_catalog_read = stock_read
        self._absent_author_id = binding.absent_author_id
        self._revoke_structured_submission_grant = binding.revoke_structured_submission_grant
        self._activate_learned_candidate = binding.activate_learned_candidate
        self._approve_learned_candidate = binding.approve_learned_candidate
        self._review_learned_candidate = binding.review_learned_candidate
        self._reject_learned_candidate = binding.reject_learned_candidate
        self._prepare_learned_rebase = binding.prepare_learned_rebase
        self._author_learned_relation = binding.author_learned_relation
        self._author_learned_entity_subtype = binding.author_learned_entity_subtype
        self._retry_learned_catalog_refresh = binding.retry_learned_catalog_refresh
        self._select_prior_learned_version = binding.select_prior_learned_version
        self._learned_ontology_runtime = binding.learned_ontology_runtime
        self._learned_ontology_status = binding.learned_ontology_status
        self._issue_origin_receipt = binding.issue_origin_receipt
        self._issue_forwarding_receipt = binding.issue_forwarding_receipt

    def get_tool_schemas(self) -> list[dict[str, object]]:
        runtime = self._completed_turn_runtime
        schemas = getattr(runtime, "get_tool_schemas", None) if runtime is not None else None
        if not callable(schemas):
            return self.get_read_tool_schemas()
        value = schemas()
        if not isinstance(value, list) or not all(type(item) is dict for item in value):
            raise TypeError("Memorii completed-turn runtime returned invalid tool schemas")
        return [*value, *self.get_read_tool_schemas()]

    def handle_tool_call(self, tool_name: str, arguments: dict[str, object]) -> object:
        if tool_name in CATALOG_READ_TOOL_NAMES:
            result = self.handle_read_tool_call(tool_name, arguments)
            if self._stock_catalog_read or self._catalog_read is None or not self._catalog_read.configured:
                return json.dumps(result)
            return result
        runtime = self._completed_turn_runtime
        handler = getattr(runtime, "handle_tool_call", None) if runtime is not None else None
        if callable(handler):
            return self._release_read(
                lambda: handler(tool_name=tool_name, arguments=arguments),
                {"status": "unavailable"},
                read_only=tool_name in {"memorii_read_fact", "memorii_read_preference"},
            )
        raise ValueError(f"Memorii does not provide Hermes tool {tool_name!r}")

    def activate_learned_candidate(self, proposal_id: str) -> object:
        """Select an evaluated candidate through the signed-in local owner binding."""
        action = self._activate_learned_candidate
        if action is None:
            raise RuntimeError("learned ontology activation is unavailable")
        return action(proposal_id)

    def approve_learned_candidate(self, proposal_id: str) -> OntologyCandidateReceipt:
        """Record the signed-in owner's candidate decision."""
        action = self._approve_learned_candidate
        if action is None:
            raise RuntimeError("learned ontology approval is unavailable")
        return action(proposal_id)

    def review_learned_candidate(self, proposal_id: str) -> OntologyCandidateReview:
        action = self._review_learned_candidate
        if action is None:
            raise RuntimeError("learned ontology review is unavailable")
        result = self._release_read(lambda: action(proposal_id), None)
        if result is None:
            raise RuntimeError("learned ontology review is unavailable")
        return result

    def reject_learned_candidate(self, proposal_id: str) -> Literal["rejected"]:
        action = self._reject_learned_candidate
        if action is None:
            raise RuntimeError("learned ontology rejection is unavailable")
        return action(proposal_id)

    def author_learned_relation(self, request: LearnedRelationAuthoringRequest) -> OntologyCandidateReceipt:
        action = self._author_learned_relation
        if action is None:
            raise RuntimeError("learned relation authoring is unavailable")
        return action(request)

    def author_learned_entity_subtype(
        self, request: LearnedEntitySubtypeAuthoringRequest,
    ) -> OntologyCandidateReceipt:
        action = self._author_learned_entity_subtype
        if action is None:
            raise RuntimeError("learned entity subtype authoring is unavailable")
        return action(request)

    def prepare_learned_rebase(self) -> OntologyCandidateReceipt:
        action = self._prepare_learned_rebase
        if action is None:
            raise RuntimeError("learned ontology rebase is unavailable")
        return action()

    def retry_learned_catalog_refresh(self) -> bool:
        action = self._retry_learned_catalog_refresh
        if action is None:
            raise RuntimeError("learned ontology refresh is unavailable")
        return action()

    def select_prior_learned_version(self, target_version_digest: str) -> object:
        """Roll back through the factory-bound owner and refresh reader authority."""
        action = self._select_prior_learned_version
        if action is None:
            raise RuntimeError("learned ontology rollback is unavailable")
        return action(target_version_digest)

    def lookup_learned_ontology_status(self) -> object:
        """Return bounded learner control status from the installed root."""
        action = self._learned_ontology_status
        unavailable = {"status": "unavailable"}
        return unavailable if action is None else self._release_read(action, unavailable)

    def lookup_structured_fact_status(self, operation_id: str, *, session_id: str = "") -> object:
        runtime = self._completed_turn_runtime
        lookup = getattr(runtime, "lookup_structured_fact_status", None) if runtime is not None else None
        if not callable(lookup):
            return {"status": "unavailable"}
        return self._release_read(lambda: lookup(
            operation_id=operation_id,
            session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id,
            now=datetime.now(UTC),
        ), {"status": "unavailable"})

    def get_read_tool_schemas(self) -> list[dict[str, object]]:
        return catalog_read_tool_schemas() if (self._catalog_read is not None and self._catalog_read.configured) or (self._catalog_read is None and stock_hermes_catalog_read_enabled()) else []

    def handle_read_tool_call(self, tool_name: str, arguments: object) -> dict[str, object]:
        binding = self._catalog_read
        if binding is None:
            return {"status": "unavailable"}
        return self._release_read(
            lambda: dispatch_catalog_read(binding, tool_name, arguments), {"status": "unavailable"},
            catalog_metadata=tool_name in CATALOG_METADATA_TOOL_NAMES,
        )

    def browse_catalog(self, request: object) -> CatalogBrowseResponse:
        binding = self._catalog_read
        unavailable = CatalogBrowseResponse.model_validate({"status": "unavailable"})
        return unavailable if binding is None else self._release_read(
            lambda: binding.browse_catalog(request), unavailable, catalog_metadata=True,
        )

    def inspect_catalog_relation(self, request: object) -> CatalogRelationInspectionResponse:
        binding = self._catalog_read
        unavailable = CatalogRelationInspectionResponse.model_validate({"status": "unavailable"})
        return unavailable if binding is None else self._release_read(
            lambda: binding.inspect_catalog_relation(request), unavailable, catalog_metadata=True,
        )

    def diagnose_structured_recall(self, request: object) -> StructuredRecallDiagnosisResponse:
        binding = self._catalog_read
        unavailable = StructuredRecallDiagnosisResponse.model_validate({"status": "unavailable"})
        return unavailable if binding is None else self._release_read(lambda: binding.diagnose_structured_recall(request), unavailable)

    def lookup_partial_semantic_ingestion_outcome(self, request: object, *, session_id: str = ""):
        """Read a partial source outcome through the current Hermes session."""
        from memorii.core.memory_evolution.admission import SemanticIngestionPartialOutcomeLookupResponse

        runtime = self._completed_turn_runtime
        reader = getattr(runtime, "lookup_partial_semantic_ingestion_outcome", None) if runtime is not None else None
        unavailable = SemanticIngestionPartialOutcomeLookupResponse()
        if not callable(reader):
            return unavailable
        result = self._release_read(lambda: reader(
            request=request, session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id, now=datetime.now(UTC),
        ), unavailable)
        return result if isinstance(result, SemanticIngestionPartialOutcomeLookupResponse) else unavailable

    def read_open_graph(self, request: object, *, session_id: str = ""):
        """Read source-attributed open claims through the current Hermes session."""
        from memorii.core.provider.open_graph_read import OpenGraphReadResponse

        runtime = self._completed_turn_runtime
        reader = getattr(runtime, "read_open_graph", None) if runtime is not None else None
        unavailable = OpenGraphReadResponse(status="unavailable")
        if not callable(reader):
            return unavailable
        result = self._release_read(lambda: reader(
            request=request, session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id, now=datetime.now(UTC),
        ), unavailable)
        return result if isinstance(result, OpenGraphReadResponse) else unavailable

    def read_source_event_states(self, request: object, *, session_id: str = ""):
        """Read source-attributed event states through the current session."""
        from memorii.core.semantic_ingestion.source_event_state_read import SourceEventStateReadResult

        runtime = self._completed_turn_runtime
        reader = getattr(runtime, "read_source_event_states", None) if runtime is not None else None
        unavailable = SourceEventStateReadResult(status="unavailable")
        if not callable(reader):
            return unavailable
        result = self._release_read(lambda: reader(
            request=request, session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id, now=datetime.now(UTC),
        ), unavailable)
        return result if isinstance(result, SourceEventStateReadResult) else unavailable

    def read_source_mentions(self, request: object, *, session_id: str = ""):
        """Read source-attributed mentions through the current session."""
        from memorii.core.semantic_ingestion.source_mention_read import SourceMentionReadResult

        runtime = self._completed_turn_runtime
        reader = getattr(runtime, "read_source_mentions", None) if runtime is not None else None
        unavailable = SourceMentionReadResult(status="unavailable")
        if not callable(reader):
            return unavailable
        result = self._release_read(lambda: reader(
            request=request, session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id, now=datetime.now(UTC),
        ), unavailable)
        return result if isinstance(result, SourceMentionReadResult) else unavailable

    def read_source_syntax(self, request: object, *, session_id: str = ""):
        """Read source syntax through the current session."""
        from memorii.core.semantic_ingestion.source_syntax_read import SourceSyntaxReadResult

        runtime = self._completed_turn_runtime
        reader = getattr(runtime, "read_source_syntax", None) if runtime is not None else None
        unavailable = SourceSyntaxReadResult(status="unavailable")
        if not callable(reader):
            return unavailable
        result = self._release_read(lambda: reader(
            request=request, session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id, now=datetime.now(UTC),
        ), unavailable)
        return result if isinstance(result, SourceSyntaxReadResult) else unavailable

    def read_structured_facts(
        self, request: StructuredFactReadRequest, *, session_id: str = "",
    ) -> StructuredFactReadResponse:
        runtime = self._completed_turn_runtime
        reader = getattr(runtime, "read_structured_facts", None) if runtime is not None else None
        if not callable(reader):
            return StructuredFactReadResponse(status="unavailable")
        result = self._release_read(lambda: reader(
            request=request,
            session_id=self._effective_session_id(session_id),
            authenticated_author_id=self._absent_author_id,
            now=datetime.now(UTC),
        ), StructuredFactReadResponse(status="unavailable"))
        return result if isinstance(result, StructuredFactReadResponse) else StructuredFactReadResponse(
            status="unavailable"
        )

    def revoke_structured_grant(self, grant_kind: str) -> None:
        """Run the factory-authorized local operator revocation action."""
        action = self._revoke_structured_submission_grant
        if not callable(action):
            raise RuntimeError("Memorii structured grant revocation is unavailable")
        action(grant_kind)

    def prefetch(self, query: str, *, session_id: str = "") -> str:
        user_id = self._current_user_id()
        runtime = self._completed_turn_runtime
        prefetch = getattr(runtime, "prefetch", None) if runtime is not None else None
        if runtime is not None:
            self._wait_for_completed_runtime()
            if not callable(prefetch):
                raise TypeError("Memorii completed-turn runtime is invalid")
            result = self._release_read(lambda: prefetch(
                query=query,
                session_id=self._effective_session_id(session_id),
                authenticated_author_id=self._absent_author_id,
                now=datetime.now(UTC),
            ), "")
            if not isinstance(result, str):
                raise TypeError("Memorii completed-turn runtime returned an invalid prefetch result")
            return result
        return self._release_read(lambda: self._require_provider().prefetch(
            query,
            session_id=self._effective_session_id(session_id),
            user_id=user_id,
        ), "")

    def _release_read(
        self, read: Callable[[], _ReadResult], unavailable: _ReadResult, *,
        catalog_metadata: bool = False, read_only: bool = True,
    ) -> _ReadResult:
        release = self._protected_catalog_release if catalog_metadata and self._protected_catalog_release else self._protected_release
        if release is None and read_only:
            release = self._protected_stock_read_release
        if release is None:
            return read()
        try:
            with release():
                return read()
        except (LocalLevel2AuthorityError, OSError, StorageAdministrationError):
            return unavailable

    def on_turn_start(
        self,
        turn_number: int,
        message: str,
        **kwargs: Any,
    ) -> None:
        self._require_provider()
        observed = _optional_text(kwargs.get("author_id"))
        if self._completed_turn_runtime is not None and observed is not None and observed != self._default_user_id:
            raise ValueError("Hermes local Level 2 author identity changed")
        self._turn_user_id.set(observed or self._default_user_id)
        session_id = self._effective_session_id("")
        source_digest = hashlib.sha256(message.encode("utf-8")).hexdigest()
        receipt: HermesOriginReceipt | None = self._pending_forwarding_receipts.pop(
            (session_id, source_digest), None
        )
        unverified_parent = receipt is None and bool(
            kwargs.get("parent_session_id") or kwargs.get("parent_turn_number") is not None
        )
        if receipt is None and not unverified_parent and self._issue_origin_receipt is not None:
            receipt = self._issue_origin_receipt(
                session_id,
                turn_number,
                self._absent_author_id,
                source_digest,
            )
        if isinstance(receipt, HermesAuthenticatedForwardingReceipt):
            self._origin_receipts[(session_id, turn_number)] = receipt.origin_receipt
        elif receipt is not None:
            self._origin_receipts[(session_id, turn_number)] = receipt
        runtime = self._completed_turn_runtime
        if runtime is not None:
            capture = getattr(runtime, "capture_user_turn", None)
            if not callable(capture):
                raise TypeError("Memorii completed-turn runtime is invalid")
            capture(
                session_id=self._effective_session_id(""),
                turn_ordinal=turn_number,
                message=message,
                authenticated_author_id=self._absent_author_id,
                received_at=datetime.now(UTC),
                origin_receipt=receipt,
                **({"unverified_parent": True} if unverified_parent else {}),
            )

    def sync_turn(
        self,
        user_content: str,
        assistant_content: str,
        *,
        session_id: str = "",
        messages: list[dict[str, object]] | None = None,
        turn_author: dict[str, Any] | None = None,
        parent_session_id: str = "",
        parent_turn_number: int | None = None,
    ) -> None:
        effective_session_id = self._effective_session_id(session_id)
        effective_user_id = (
            _optional_text(turn_author.get("id")) if turn_author is not None else None
        ) or self._current_user_id()
        runtime = self._completed_turn_runtime
        if runtime is not None:
            if effective_user_id is not None and effective_user_id != self._default_user_id:
                raise ValueError("Hermes local Level 2 author identity changed")
            complete = getattr(runtime, "complete_captured_turn", None)
            sync = getattr(runtime, "sync_completed_turn", None)
            if not callable(complete) or not callable(sync):
                raise TypeError("Memorii completed-turn runtime is invalid")
            arguments = dict(
                user_content=user_content,
                assistant_content=assistant_content,
                messages=messages,
                session_id=effective_session_id,
                authenticated_author_id=self._absent_author_id,
                received_at=datetime.now(UTC),
            )
            if not complete(**arguments):
                source_digest = hashlib.sha256(user_content.encode("utf-8")).hexdigest()
                key = (effective_session_id, source_digest)
                receipt = self._pending_forwarding_receipts.get(key)
                if receipt is not None:
                    sync(**arguments, origin_receipt=receipt)
                    self._pending_forwarding_receipts.pop(key, None)
                else:
                    unverified_parent = bool(parent_session_id or parent_turn_number is not None)
                    sync(**arguments, **({"unverified_parent": True} if unverified_parent else {}))
            return
        self._require_provider().sync_turn(
            user_content,
            assistant_content,
            operation_id=_operation_id(
                "sync_turn",
                effective_session_id,
                messages if messages is not None else [user_content, assistant_content],
            ),
            session_id=effective_session_id,
            user_id=effective_user_id,
            authenticated_host_ingress=self._require_ingress(
                hook="sync_turn",
                session_id=effective_session_id,
                user_id=self._absent_author_id,
                turn_author=turn_author,
                upstream_origin_receipt=self._latest_origin_receipt(
                    session_id=effective_session_id,
                    source_content=user_content,
                ),
            ),
        )

    def on_session_end(self, messages: list[dict[str, object]] | list[str]) -> None:
        if self._completed_turn_runtime is not None:
            self._require_provider()
            self._wait_for_completed_runtime()
            return
        self._require_provider().on_session_end(
            messages,
            operation_id=_operation_id("session_end", self._session_id, messages),
            session_id=self._session_id,
            user_id=self._current_user_id(),
            authenticated_host_ingress=self._require_ingress(hook="session_end"),
        )

    def on_pre_compress(self, messages: list[dict[str, object]] | list[str]) -> str:
        if self._completed_turn_runtime is not None:
            self._require_provider()
            self._wait_for_completed_runtime()
            return ""
        self._require_provider().on_pre_compress(
            messages,
            operation_id=_operation_id("pre_compress", self._session_id, messages),
            session_id=self._session_id,
            user_id=self._current_user_id(),
            authenticated_host_ingress=self._require_ingress(hook="pre_compress"),
        )
        return ""

    def on_memory_write(
        self,
        action: str,
        target: str,
        content: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        if self._completed_turn_runtime is not None:
            self._require_provider()
            self._wait_for_completed_runtime()
            return
        self._require_provider().on_memory_write(
            action,
            target,
            content,
            operation_id=_operation_id("memory_write", self._session_id, [action, target, content, metadata]),
            session_id=self._session_id,
            user_id=self._current_user_id(),
            authenticated_host_ingress=self._require_ingress(hook="memory_write"),
        )

    def on_delegation(
        self,
        task: str,
        result: str,
        *,
        child_session_id: str = "",
        **kwargs: Any,
    ) -> None:
        if self._completed_turn_runtime is not None:
            self._require_provider()
            self._wait_for_completed_runtime()
            issuer = self._issue_forwarding_receipt
            if issuer is None:
                return
            parent_receipts = tuple(
                receipt
                for (session_id, _), receipt in self._origin_receipts.items()
                if session_id == self._session_id
            )
            # Hermes reports only the completed delegation result.  Without a
            # dispatch-time parent envelope, more than one observed turn is
            # ambiguous and must not be correlated to whichever finished last.
            if len(parent_receipts) != 1:
                return
            child = self._effective_session_id(child_session_id)
            digest = hashlib.sha256(result.encode("utf-8")).hexdigest()
            self._pending_forwarding_receipts[(child, digest)] = issuer(
                parent_receipts[0],
                child,
                digest,
            )
            return
        effective_session_id = self._effective_session_id(child_session_id)
        del kwargs
        self._require_provider().on_delegation(
            task,
            result,
            operation_id=_operation_id("delegation", effective_session_id, [task, result]),
            session_id=effective_session_id,
            user_id=self._absent_author_id,
            authenticated_host_ingress=self._require_ingress(
                hook="delegation",
                session_id=effective_session_id,
                user_id=self._absent_author_id,
            ),
        )

    def on_session_switch(
        self,
        new_session_id: str,
        *,
        parent_session_id: str = "",
        reset: bool = False,
        rewound: bool = False,
        **kwargs: Any,
    ) -> None:
        del reset, rewound
        self._require_provider()
        switched_user_id = _optional_text(kwargs.get("user_id")) or _optional_text(kwargs.get("user_id_alt"))
        if self._completed_turn_runtime is not None and (
            parent_session_id or (switched_user_id is not None and switched_user_id != self._default_user_id)
        ):
            raise ValueError("Hermes local Level 2 execution context changed")
        self._session_id = _require_nonempty_text(new_session_id, "new_session_id")
        self._default_user_id = switched_user_id or self._default_user_id
        self._turn_user_id.set(self._default_user_id)

    def shutdown(self) -> None:
        try:
            runtime = self._completed_turn_runtime
            close = getattr(runtime, "close", None) if runtime is not None else None
            if runtime is not None and not callable(close):
                raise TypeError("Memorii completed-turn runtime is invalid")
            if close is not None:
                close()
        finally:
            if self._close_storage is not None:
                self._close_storage()
            self._close_storage = None
            self._protected_release = None
            self._protected_catalog_release = None
            self._protected_stock_read_release = None
            self._provider = None
            self._session_id = ""
            self._default_user_id = None
            self._turn_user_id.set(None)
            self._agent_identity = None
            self._issue_ingress = None
            self._completed_turn_runtime = None
            self._catalog_read = None
            self._absent_author_id = "memorii.hermes.author.absent.v1"
            self._revoke_structured_submission_grant = None
            self._activate_learned_candidate = None
            self._approve_learned_candidate = None
            self._review_learned_candidate = None
            self._reject_learned_candidate = None
            self._prepare_learned_rebase = None
            self._author_learned_relation = None
            self._author_learned_entity_subtype = None
            self._retry_learned_catalog_refresh = None
            self._select_prior_learned_version = None
            self._learned_ontology_runtime = None
            self._learned_ontology_status = None
            self._origin_receipts.clear()
            self._pending_forwarding_receipts.clear()
            self._issue_origin_receipt = None
            self._issue_forwarding_receipt = None

    def _wait_for_completed_runtime(self) -> None:
        runtime = self._completed_turn_runtime
        if runtime is None:
            return
        wait_for_idle = getattr(runtime, "wait_for_idle", None)
        if not callable(wait_for_idle):
            raise TypeError("Memorii completed-turn runtime is invalid")
        wait_for_idle()

    def _require_provider(self) -> HermesMemoryProvider:
        if self._provider is None:
            raise RuntimeError("Memorii Hermes provider has not been initialized")
        return self._provider

    def _effective_session_id(self, supplied_session_id: str) -> str:
        return _optional_text(supplied_session_id) or self._session_id

    def _current_user_id(self) -> str | None:
        return self._turn_user_id.get() or self._default_user_id

    def _require_ingress(
        self,
        *,
        hook: str,
        session_id: str | None = None,
        user_id: str | None = None,
        turn_author: dict[str, Any] | None = None,
        upstream_origin_receipt: HermesOriginReceipt | None = None,
    ) -> AuthenticatedHostIngress:
        issuer = self._issue_ingress
        if issuer is None:
            raise RuntimeError("Memorii Hermes ingress issuer has not been initialized")
        ingress = issuer(
            HermesIngressRequest(
                hook=hook,
                session_id=session_id or self._session_id,
                user_id=user_id or self._current_user_id(),
                agent_identity=self._agent_identity,
                turn_author=turn_author,
                received_at=datetime.now(UTC),
                upstream_origin_receipt=upstream_origin_receipt,
            )
        )
        if not isinstance(ingress, AuthenticatedHostIngress):
            raise TypeError("Memorii Hermes ingress issuer must return AuthenticatedHostIngress")
        return ingress

    def _latest_origin_receipt(
        self, *, session_id: str, source_content: str
    ) -> HermesAuthenticatedOriginReceipt | None:
        digest = hashlib.sha256(source_content.encode("utf-8")).hexdigest()
        matches = tuple(
            receipt
            for (receipt_session, _), receipt in self._origin_receipts.items()
            if receipt_session == session_id and receipt.source_content_digest == digest
        )
        return max(matches, key=lambda receipt: receipt.turn_ordinal) if matches else None


def _resolve_storage_root(*, hermes_home: object) -> Path:
    root = _path_from_value(hermes_home, "hermes_home") / "memorii"
    if root.exists() and not root.is_dir():
        raise ValueError(f"Memorii storage root is not a directory: {root}")
    return root


def _path_from_value(value: object, field_name: str) -> Path:
    if not isinstance(value, (str, Path)):
        raise ValueError(f"{field_name} must be a nonempty filesystem path")
    text = str(value).strip()
    if not text:
        raise ValueError(f"{field_name} must be a nonempty filesystem path")
    return Path(text).expanduser()


def _require_nonempty_text(value: object, field_name: str) -> str:
    text = _optional_text(value)
    if text is None:
        raise ValueError(f"{field_name} must be nonempty")
    return text


def _optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _operation_id(hook: str, session_id: str, evidence: object) -> str:
    """Hash canonical completed-hook evidence for durable replay identity.

    When Hermes supplies ``messages`` it differentiates equal turn text at
    different transcript positions.  The documented fallback hashes the turn
    payload itself, so a retry remains idempotent but indistinguishable
    consecutive turns without a transcript cannot be separated.
    """

    payload = json.dumps(
        {"evidence": evidence, "hook": hook, "session_id": session_id},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return f"hermes:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def _service_factory_status() -> tuple[Any | None, str | None]:
    try:
        entry_points = tuple(importlib.metadata.entry_points(group=_SERVICE_FACTORY_ENTRY_POINT_GROUP))
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return None, f"cannot discover {_SERVICE_FACTORY_ENTRY_POINT_GROUP}: {exc}"
    if not entry_points:
        return None, f"no {_SERVICE_FACTORY_ENTRY_POINT_GROUP} factory is installed"
    if len(entry_points) != 1:
        return None, f"multiple {_SERVICE_FACTORY_ENTRY_POINT_GROUP} factories are installed"
    if entry_points[0].value != _FIRST_PARTY_FACTORY_VALUE:
        return None, f"configured {_SERVICE_FACTORY_ENTRY_POINT_GROUP} factory is not the Memorii first-party factory"
    try:
        factory = entry_points[0].load()
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return None, f"configured {_SERVICE_FACTORY_ENTRY_POINT_GROUP} factory cannot load: {exc}"
    if not callable(factory):
        return None, f"configured {_SERVICE_FACTORY_ENTRY_POINT_GROUP} value is not callable"
    return factory, None
