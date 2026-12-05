"""Framework-neutral replay of retained evidence after ontology activation."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256

from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    encode_typed_value,
)
from memorii.core.provider.ingestion import (
    CapturedCatalogPinReference,
    StructuredFactSubmissionRequest,
)
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.catalog_authority import (
    StructuredSubmissionAuthorityRequest,
)
from memorii.core.semantic_ingestion.contracts import (
    PreparedSource,
    ProviderSemanticProposal,
    VerbatimTextArtifactMappingProof,
)
from memorii.core.semantic_ingestion.learned_entity_subtype import direct_subtype_reporting_assertion
from memorii.core.semantic_ingestion.learned_relation import AgentLocalCatalogScope
from memorii.core.semantic_ingestion.learned_relation_registry import (
    LearnedRelationId,
    direct_learned_relation_roles,
    registered_learned_relation,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3


def mentors_replay_arguments(prepared: PreparedSource) -> dict[str, object]:
    return learned_replay_arguments(prepared, relation_id="mentors")


def learned_replay_arguments(
    prepared: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, *,
    relation_id: LearnedRelationId, entity_subtype: bool = False,
) -> dict[str, object]:
    """Materialize the verified catalog's direct relation from retained evidence."""
    relation = registered_learned_relation(relation_id)
    if relation is None:
        raise ValueError("learned replay relation is unavailable")
    matches = []
    for span in prepared.sentence_spans:
        quote = prepared.semantic_text[
            span.projection_span.start : span.projection_span.end
        ]
        if entity_subtype:
            assertion = direct_subtype_reporting_assertion(quote)
            roles = (assertion.subject, assertion.object) if assertion is not None and assertion.has_subtype_title else None
        elif relation_id == "mentors":
            prefix, separator, suffix = quote[:-1].partition(" mentors ")
            roles = (
                (prefix, suffix)
                if quote.endswith(".") and separator and prefix and suffix and separator not in suffix
                else None
            )
        else:
            roles = direct_learned_relation_roles(quote, relation=relation)
        if roles is not None:
            subject, object_quote = roles
            matches.append((quote, subject, object_quote, span))
    if len(matches) != 1:
        raise ValueError("retained replay is not a unique learned assertion")
    quote, subject, object_quote, span = matches[0]
    proof = span.text_mapping_proof
    if not isinstance(proof, VerbatimTextArtifactMappingProof):
        raise ValueError("retained replay mapping is unavailable")
    source_start = proof.retained_span.start + (
        span.projection_span.start - proof.projection_span.start
    )
    if entity_subtype:
        return subtype_reporting_tool_arguments(quote, source_start=source_start)
    return direct_relation_tool_arguments(
        quote, subject, object_quote, relation_id=relation_id, anchor=relation.anchor, source_start=source_start,
    )


def subtype_reporting_tool_arguments(quote: str, *, source_start: int = 0) -> dict[str, object]:
    """Apply the inherited Person proposal binding to a grounded reporting line."""
    assertion = direct_subtype_reporting_assertion(quote)
    if assertion is None:
        raise ValueError("reporting subtype assertion is unavailable")
    return direct_relation_tool_arguments(
        quote, assertion.subject, assertion.object,
        relation_id="reports_to", anchor="reports to", source_start=source_start,
    )


def direct_relation_tool_arguments(
    quote: str, subject: str, object_quote: str, *, relation_id: str, anchor: str, source_start: int,
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "source_quote": quote,
        "source_quote_start": source_start,
        "subject_quote": subject,
        "predicate_anchor_quote": anchor,
        "object_quote": object_quote,
        "proposal": {
            "abstained": False,
            "mentions": [
                {
                    "local_id": "subject",
                    "mention_quote": subject,
                    "mention_context_quote": quote,
                    "proposed_type": "Person",
                },
                {
                    "local_id": "object",
                    "mention_quote": object_quote,
                    "mention_context_quote": quote,
                    "proposed_type": "Person",
                },
            ],
            "facts": [
                {
                    "kind": "fact",
                    "local_id": relation_id,
                    "predicate_id": relation_id,
                    "subject_entity_ref": "subject",
                    "object": {"kind": "entity", "entity_ref": "object"},
                    "assertion_quote": quote,
                    "predicate_anchor_quote": anchor,
                    "polarity": "positive",
                    "commitment": "asserted",
                    "attributed_to_entity_ref": None,
                    "temporal_qualifier_quotes": [],
                }
            ],
            "corrections": [],
            "retractions": [],
            "action_states": [],
            "identity_operations": [],
        },
    }


def _json_arrays_to_tuples(value: object) -> object:
    if type(value) is list:
        return tuple(_json_arrays_to_tuples(item) for item in value)
    if type(value) is dict:
        return {key: _json_arrays_to_tuples(item) for key, item in value.items()}
    return value


class LearnedRetainedSourceReplayService:
    """Submit learned replay through public provider contracts.

    Host integrations supply only current authority and ingress issuance. The
    provider owns retained source loading, catalog pinning, typed request
    construction, and the ordinary semantic terminal.
    """

    def __init__(
        self,
        *,
        service: ProviderMemoryService,
        authority_request: Callable[[], StructuredSubmissionAuthorityRequest],
        issue_ingress: Callable[[str, str, datetime], AuthenticatedHostIngress],
    ) -> None:
        self._service = service
        self._authority_request = authority_request
        self._issue_ingress = issue_ingress

    def replay_retained_source(
        self,
        *,
        source_id: str,
        source_digest: str,
        catalog_scope: AgentLocalCatalogScope,
        catalog_digest: str,
        replay_operation_id: str,
        entity_subtype: bool = False,
    ) -> str:
        if not replay_operation_id.startswith("ontology-replay:"):
            return "revoked"
        session_id = self._service.retained_source_session_id(
            source_id=source_id,
            source_digest=source_digest,
        )
        if session_id is None:
            return "deleted"
        try:
            authority_request = self._authority_request()
            ingress = self._issue_ingress(
                session_id,
                catalog_scope.principal_id,
                datetime.now(UTC),
            )
            prepared = self._service.load_retained_prepared_source(
                source_id=source_id, source_digest=source_digest, authenticated_host_ingress=ingress,
            )
            if prepared is None:
                return "deleted"
            pin = self._service.pin_retained_source_catalog(
                source_id=source_id,
                source_digest=source_digest,
                authority_request=authority_request,
                authenticated_host_ingress=ingress,
            )
            if (
                pin is None
                or pin.catalog_scope != catalog_scope
                or pin.catalog_digest != catalog_digest
            ):
                return "revoked"
            dispatch = self._service.resolve_captured_turn_catalog_dispatch(pin=pin)
            if dispatch not in {"learned_overlay", "job_shadows_overlay"}:
                return "revoked"
            arguments = learned_replay_arguments(
                prepared, relation_id="job_shadows" if dispatch == "job_shadows_overlay" else "mentors",
                entity_subtype=entity_subtype,
            )
            proposal = ProviderSemanticProposal.model_validate(
                _json_arrays_to_tuples(arguments["proposal"])
            )
            source_quote = arguments["source_quote"]
            source_start = arguments["source_quote_start"]
            if not isinstance(source_quote, str) or not isinstance(source_start, int):
                return "deleted"
            spans = tuple(
                span
                for span in prepared.sentence_spans
                if isinstance(span.text_mapping_proof, VerbatimTextArtifactMappingProof)
                if prepared.semantic_text[
                    span.projection_span.start : span.projection_span.end
                ]
                == source_quote
                and span.text_mapping_proof.retained_span.start
                + (
                    span.projection_span.start
                    - span.text_mapping_proof.projection_span.start
                )
                == source_start
            )
            if len(spans) != 1:
                return "deleted"
            raw = encode_typed_value(arguments)
            request = StructuredFactSubmissionRequest(
                source_id=source_id,
                source_digest=source_digest,
                authority_request=authority_request,
                captured_pin=CapturedCatalogPinReference(
                    capture_id=pin.capture_id,
                    pin_memory_id=pin.memory_id,
                    pin_digest=pin.pin_digest,
                    catalog_scope=pin.catalog_scope,
                    catalog_digest=pin.catalog_digest,
                    selected_version_id=pin.selected_version_id,
                    selected_version_digest=pin.selected_version_digest,
                    runtime_bundle_digest=pin.runtime_bundle_digest,
                ),
                exact_source_spans=spans,
                raw_proposal_artifact=raw,
                raw_proposal_artifact_digest=sha256(raw).hexdigest(),
                protocol_version="memorii.authenticated-source.learned-replay.v1",
                parser_version="memorii.retained-sentence-parser.v1",
                proposal=proposal,
                proposal_bytes=encode_typed_value(
                    proposal.model_dump(mode="python")
                ),
            )
            response = self._service.submit_structured_fact(
                request,
                authenticated_host_ingress=ingress,
            )
        except (AttributeError, OSError, TypeError, ValueError):
            return "deleted"
        if response.status == "committed":
            return "committed"
        if response.status in {"abstained", "rejected"}:
            return "abstained"
        if response.status in {"denied", "authorization_revoked_before_commit"}:
            return "revoked"
        return "deleted"


__all__ = ["LearnedRetainedSourceReplayService", "learned_replay_arguments", "mentors_replay_arguments"]
