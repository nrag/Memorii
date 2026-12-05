"""Source-grounded, open-vocabulary graph proposals from a structured response.

This adapter constructs candidates only.  Catalog, semantic qualification,
authorization and the writer still decide whether anything can be saved.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderActionRoleBinding,
    ProviderActionState,
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderRetraction,
    ProviderSemanticProposal,
    SourceSpanReference,
)
from memorii.core.semantic_ingestion.proposal_adapter import (
    ProjectionQuoteVerificationAuthority,
    SpanResolver,
)
from memorii.domain.enums import ExtractionFailureCode

OPEN_GRAPH_PROMPT = (
    "Extract the entities, events, values and relationships that the source actually states. "
    "The source can be in any language. Choose descriptive type and relationship labels "
    "freely; do not assume a fixed vocabulary. Use a mention for each source-grounded "
    "participant or value, including times, and use mention IDs as relationship endpoints. "
    "For every mention, assertion, relationship anchor and time qualifier, quote the "
    "original source exactly. Preserve relationship direction, negation, uncertainty, "
    "quotation, conditionality and who made the statement. Never invent an unnamed "
    "participant, resolve an unspecified date, or treat a reported or hypothetical "
    "statement as an asserted fact. Labels may describe the source and need not be "
    "verbatim quotes. Keep semantic events as mentions and relationships; use action "
    "states only for explicitly assigned or tracked actions. Include corrections "
    "and retractions only when the source itself supports them. Represent time "
    "expressions as source-quoted mentions; do not guess normalized values. Leave "
    "unsupported typed literals empty. Return only the required structured response; "
    "abstain if there is nothing source-grounded to propose."
)

# The selected date capability changes only the treatment of source-exact ISO
# calendar dates. The historical prompt above remains byte-for-byte stable.
OPEN_GRAPH_ISO_DATE_PROMPT = OPEN_GRAPH_PROMPT.replace(
    "Represent time expressions as source-quoted mentions; do not guess normalized values. Leave "
    "unsupported typed literals empty.",
    "Represent an exact ISO calendar date as a date or local_date literal only when its canonical value "
    "is exactly the quoted source text, and use its literal ID as the relationship object. "
    "Represent other time expressions as source-quoted mentions; do not guess normalized values. "
    "Leave unsupported typed literals empty.",
)

_QUOTE = {"type": "string", "minLength": 1, "maxLength": 1024}
_ID = {"type": "string", "minLength": 1, "maxLength": 128}
_NULLABLE_ID = {"anyOf": [_ID, {"type": "null"}]}
_TEMPORAL_QUOTES = {"type": "array", "maxItems": 16, "items": _QUOTE}
_RELATIONSHIP_SCHEMA: dict[str, object] = {
    "type": "object", "additionalProperties": False,
    "required": [
        "id", "label", "subject_id", "object_id", "assertion_quote", "anchor_quote",
        "polarity", "commitment", "attributed_to_id", "temporal_quotes",
    ],
    "properties": {
        "id": _ID, "label": _ID, "subject_id": _ID, "object_id": _ID,
        "assertion_quote": _QUOTE, "anchor_quote": _QUOTE,
        "polarity": {"type": "string", "enum": ["positive", "negative"]},
        "commitment": {"type": "string", "enum": [
            "asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical",
        ]},
        "attributed_to_id": _NULLABLE_ID, "temporal_quotes": _TEMPORAL_QUOTES,
    },
}
_ACTION_ROLE_SCHEMA: dict[str, object] = {
    "type": "object", "additionalProperties": False,
    "required": ["label", "endpoint_kind", "mention_ids", "grounding_quotes"],
    "properties": {
        "label": _ID, "endpoint_kind": {"type": "string", "enum": ["actor", "object"]},
        "mention_ids": {"type": "array", "maxItems": 16, "items": _ID},
        "grounding_quotes": {"type": "array", "maxItems": 16, "items": _QUOTE},
    },
}
OPEN_GRAPH_OUTPUT_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["abstained", "mentions", "relationships", "literals", "action_states", "corrections", "retractions"],
    "properties": {
        "abstained": {"type": "boolean"},
        "mentions": {
            "type": "array", "maxItems": 64,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "quote", "context_quote", "type_label"],
                "properties": {
                    "id": _ID, "quote": _QUOTE, "context_quote": _QUOTE,
                    "type_label": {"anyOf": [_ID, {"type": "null"}]},
                },
            },
        },
        "relationships": {
            "type": "array", "maxItems": 64, "items": _RELATIONSHIP_SCHEMA,
        },
        "literals": {
            "type": "array", "maxItems": 64,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "type_label", "canonical_value", "quote", "context_quote"],
                "properties": {"id": _ID, "type_label": _ID, "canonical_value": _QUOTE,
                               "quote": _QUOTE, "context_quote": _QUOTE},
            },
        },
        "action_states": {
            "type": "array", "maxItems": 64,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "logical_action_id", "action_anchor_quote", "assertion_quote", "state_label",
                             "state_anchor_quote", "roles", "temporal_quotes"],
                "properties": {
                    "id": _ID, "logical_action_id": _ID, "action_anchor_quote": _QUOTE,
                    "assertion_quote": _QUOTE, "state_label": _ID, "state_anchor_quote": _QUOTE,
                    "roles": {"type": "array", "maxItems": 16, "items": _ACTION_ROLE_SCHEMA},
                    "temporal_quotes": _TEMPORAL_QUOTES,
                },
            },
        },
        "corrections": {
            "type": "array", "maxItems": 64,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "assertion_quote", "anchor_quote", "corrected", "replacement"],
                "properties": {"id": _ID, "assertion_quote": _QUOTE, "anchor_quote": _QUOTE,
                               "corrected": _RELATIONSHIP_SCHEMA, "replacement": _RELATIONSHIP_SCHEMA},
            },
        },
        "retractions": {
            "type": "array", "maxItems": 64,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "assertion_quote", "anchor_quote", "retracted"],
                "properties": {"id": _ID, "assertion_quote": _QUOTE, "anchor_quote": _QUOTE,
                               "retracted": _RELATIONSHIP_SCHEMA},
            },
        },
    },
}


class OpenGraphMention(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    quote: str = Field(min_length=1, max_length=1024)
    context_quote: str = Field(min_length=1, max_length=1024)
    type_label: str | None = Field(min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class OpenGraphRelationship(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=128)
    subject_id: str = Field(min_length=1, max_length=128)
    object_id: str = Field(min_length=1, max_length=128)
    assertion_quote: str = Field(min_length=1, max_length=1024)
    anchor_quote: str = Field(min_length=1, max_length=1024)
    polarity: Literal["positive", "negative"]
    commitment: Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"]
    attributed_to_id: str | None = Field(min_length=1, max_length=128)
    temporal_quotes: list[str] = Field(max_length=16)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _nonempty_evidence(self) -> Self:
        if any(not quote or len(quote) > 1024 for quote in self.temporal_quotes):
            raise ValueError("temporal quotes must be nonempty and bounded")
        return self


class OpenGraphLiteral(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    type_label: str = Field(min_length=1, max_length=128)
    canonical_value: str = Field(min_length=1, max_length=1024)
    quote: str = Field(min_length=1, max_length=1024)
    context_quote: str = Field(min_length=1, max_length=1024)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class OpenGraphActionRole(BaseModel):
    label: str = Field(min_length=1, max_length=128)
    endpoint_kind: Literal["actor", "object"]
    mention_ids: list[str] = Field(max_length=16)
    grounding_quotes: list[str] = Field(max_length=16)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _paired_grounding(self) -> Self:
        if not self.mention_ids or len(self.mention_ids) != len(self.grounding_quotes):
            raise ValueError("action roles need paired participants and grounding")
        if any(not value or len(value) > 1024 for value in self.grounding_quotes):
            raise ValueError("action grounding must be nonempty and bounded")
        return self


class OpenGraphActionState(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    logical_action_id: str = Field(min_length=1, max_length=128)
    action_anchor_quote: str = Field(min_length=1, max_length=1024)
    assertion_quote: str = Field(min_length=1, max_length=1024)
    state_label: str = Field(min_length=1, max_length=128)
    state_anchor_quote: str = Field(min_length=1, max_length=1024)
    roles: list[OpenGraphActionRole] = Field(max_length=16)
    temporal_quotes: list[str] = Field(max_length=16)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _valid_temporal_quotes(self) -> Self:
        if any(not quote or len(quote) > 1024 for quote in self.temporal_quotes):
            raise ValueError("temporal quotes must be nonempty and bounded")
        return self


class OpenGraphCorrection(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    assertion_quote: str = Field(min_length=1, max_length=1024)
    anchor_quote: str = Field(min_length=1, max_length=1024)
    corrected: OpenGraphRelationship
    replacement: OpenGraphRelationship
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class OpenGraphRetraction(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    assertion_quote: str = Field(min_length=1, max_length=1024)
    anchor_quote: str = Field(min_length=1, max_length=1024)
    retracted: OpenGraphRelationship
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class OpenGraphResponse(BaseModel):
    abstained: bool
    mentions: list[OpenGraphMention] = Field(max_length=64)
    relationships: list[OpenGraphRelationship] = Field(max_length=64)
    literals: list[OpenGraphLiteral] = Field(default_factory=list, max_length=64)
    action_states: list[OpenGraphActionState] = Field(default_factory=list, max_length=64)
    corrections: list[OpenGraphCorrection] = Field(default_factory=list, max_length=64)
    retractions: list[OpenGraphRetraction] = Field(default_factory=list, max_length=64)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _valid_references(self) -> Self:
        if self.abstained != (not self.mentions and not self.relationships and not self.literals
                              and not self.action_states and not self.corrections and not self.retractions):
            raise ValueError("abstention must match the source-grounded candidate inventory")
        ids = [item.id for item in (*self.mentions, *self.relationships, *self.literals,
                                    *self.action_states, *self.corrections, *self.retractions)]
        ids.extend(item.id for correction in self.corrections for item in (correction.corrected, correction.replacement))
        ids.extend(retraction.retracted.id for retraction in self.retractions)
        if len(set(ids)) != len(ids):
            raise ValueError("candidate ids must be unique")
        mentions = {item.id for item in (*self.mentions, *self.literals)}
        relationships = [*self.relationships, *(item for correction in self.corrections
                                               for item in (correction.corrected, correction.replacement)),
                         *(item.retracted for item in self.retractions)]
        for item in relationships:
            referenced = {item.subject_id, item.object_id}
            if item.attributed_to_id is not None:
                referenced.add(item.attributed_to_id)
            if not referenced <= mentions:
                raise ValueError("relationship references an unknown mention")
        for action in self.action_states:
            if any(identifier not in mentions for role in action.roles for identifier in role.mention_ids):
                raise ValueError("action references an unknown mention")
        return self


@dataclass(frozen=True)
class OpenGraphRejectedMember:
    """Candidate member rejected for source evidence; this is not a semantic verdict."""

    kind: Literal["mention", "literal", "relationship", "action_state", "correction", "retraction"]
    local_id: str
    reason: Literal["invalid_source_evidence", "unusable_mention", "unbound_literal_provenance"]


@dataclass(frozen=True)
class OpenGraphAssessment:
    """Candidate response plus non-durable, source-validation diagnostics."""

    proposal: ProviderSemanticProposal | None
    failure: ExtractionFailureCode | None
    rejected_members: tuple[OpenGraphRejectedMember, ...] = ()


class OpenGraphProposalAdapter:
    """Validate exact evidence and build generic provider candidates, without writes."""

    def __init__(
        self, *, resolve_quote: SpanResolver, projection_quote_verifier: ProjectionQuoteVerificationAuthority,
        allow_source_bound_iso_dates: bool = False,
    ) -> None:
        self._resolve_quote = resolve_quote
        self._projection_quote_verifier = projection_quote_verifier
        self._allow_source_bound_iso_dates = allow_source_bound_iso_dates

    @property
    def allow_source_bound_iso_dates(self) -> bool:
        return self._allow_source_bound_iso_dates

    def assess_response(
        self, *, request: BootstrapSemanticProposalRequestV3, response_text: str,
    ) -> tuple[ProviderSemanticProposal | None, ExtractionFailureCode | None]:
        """Compatibility form; partial results require the detailed API."""
        result = self.assess_response_detailed(request=request, response_text=response_text)
        if result.rejected_members and result.failure is None:
            return None, ExtractionFailureCode.OUTPUT_VALIDATION
        return result.proposal, result.failure

    def assess_response_detailed(
        self, *, request: BootstrapSemanticProposalRequestV3, response_text: str,
    ) -> OpenGraphAssessment:
        try:
            raw = json.loads(response_text)
        except json.JSONDecodeError:
            return OpenGraphAssessment(ProviderSemanticProposal(abstained=True), ExtractionFailureCode.INVALID_JSON)
        try:
            parsed = OpenGraphResponse.model_validate(raw)
        except ValidationError:
            return OpenGraphAssessment(ProviderSemanticProposal(abstained=True), ExtractionFailureCode.SCHEMA_VALIDATION)
        if parsed.abstained:
            return OpenGraphAssessment(ProviderSemanticProposal(abstained=True), None)
        context = request.segment.context_text
        route = request.segment.bootstrap_projection.bootstrap_route
        rejected: list[OpenGraphRejectedMember] = []
        mention_spans: dict[str, SourceSpanReference] = {}
        for item in parsed.mentions:
            try:
                mention_context = self._resolve(item.context_quote, context)
                mention_spans[item.id] = self._resolve(item.quote, mention_context)
            except ValueError:
                rejected.append(OpenGraphRejectedMember("mention", item.id, "invalid_source_evidence"))
        literals_by_id: dict[str, OpenGraphLiteral] = {}
        for item in parsed.literals:
            try:
                literal_context = self._resolve(item.context_quote, context)
                literal_span = self._resolve(item.quote, literal_context)
            except ValueError:
                rejected.append(OpenGraphRejectedMember("literal", item.id, "invalid_source_evidence"))
                continue
            try:
                parsed_date = date.fromisoformat(item.canonical_value)
            except ValueError:
                parsed_date = None
            if (self._allow_source_bound_iso_dates and item.type_label in {"date", "local_date"}
                    and parsed_date is not None and parsed_date.isoformat() == item.canonical_value == item.quote):
                literals_by_id[item.id] = item
                mention_spans[item.id] = literal_span
                continue
            # ProviderLiteralObject has no quote-span field; a canonical value
            # cannot carry a proven source binding through normalization yet.
            rejected.append(OpenGraphRejectedMember("literal", item.id, "unbound_literal_provenance"))
        mentions_by_id = {item.id: item for item in parsed.mentions}
        quoted_by_id = {**mentions_by_id, **literals_by_id}
        def owned_assertion(assertion_quote: str, anchor_quote: str) -> SourceSpanReference:
            assertion = self._resolve(assertion_quote, context)
            if not (
                route.unicode_scalar_start <= assertion.projection_span.start
                and assertion.projection_span.end <= route.unicode_scalar_end
            ):
                raise ValueError("assertion falls outside the owned source segment")
            self._resolve(anchor_quote, assertion)
            return assertion

        def relationship_error(item: OpenGraphRelationship) -> Literal["invalid_source_evidence", "unusable_mention"] | None:
            identifiers = (item.subject_id, item.object_id, item.attributed_to_id)
            if (item.subject_id not in mentions_by_id
                    or item.attributed_to_id is not None and item.attributed_to_id not in mentions_by_id
                    or any(identifier is not None and identifier not in mention_spans for identifier in identifiers)):
                return "unusable_mention"
            try:
                assertion = owned_assertion(item.assertion_quote, item.anchor_quote)
                for identifier in identifiers:
                    if identifier is None:
                        continue
                    mention = quoted_by_id[identifier]
                    if self._resolve(mention.quote, assertion) != mention_spans[identifier]:
                        raise ValueError("relationship participant is not the grounded mention")
                for temporal_quote in item.temporal_quotes:
                    self._resolve(temporal_quote, assertion)
            except ValueError:
                return "invalid_source_evidence"
            return None

        def candidate_fact(item: OpenGraphRelationship) -> ProviderFact:
            literal = literals_by_id.get(item.object_id)
            return ProviderFact(
                local_id=item.id, predicate_id=item.label, subject_entity_ref=item.subject_id,
                object=(ProviderEntityObject(entity_ref=item.object_id) if literal is None else ProviderLiteralObject(
                    literal_type=literal.type_label, canonical_value=literal.canonical_value)), assertion_quote=item.assertion_quote,
                predicate_anchor_quote=item.anchor_quote, polarity=item.polarity, commitment=item.commitment,
                attributed_to_entity_ref=item.attributed_to_id, temporal_qualifier_quotes=tuple(item.temporal_quotes),
            )

        facts: list[ProviderFact] = []
        for item in parsed.relationships:
            reason = relationship_error(item)
            if reason is not None:
                rejected.append(OpenGraphRejectedMember("relationship", item.id, reason))
            else:
                facts.append(candidate_fact(item))

        actions: list[ProviderActionState] = []
        for item in parsed.action_states:
            if any(identifier not in mentions_by_id or identifier not in mention_spans
                   for role in item.roles for identifier in role.mention_ids):
                rejected.append(OpenGraphRejectedMember("action_state", item.id, "unusable_mention"))
                continue
            try:
                assertion = owned_assertion(item.assertion_quote, item.action_anchor_quote)
                self._resolve(item.state_anchor_quote, assertion)
                for role in item.roles:
                    for identifier, quote in zip(role.mention_ids, role.grounding_quotes, strict=True):
                        grounding = self._resolve(quote, assertion)
                        if self._resolve(mentions_by_id[identifier].quote, grounding) != mention_spans[identifier]:
                            raise ValueError("action participant is not the grounded mention")
                for temporal_quote in item.temporal_quotes:
                    self._resolve(temporal_quote, assertion)
            except ValueError:
                rejected.append(OpenGraphRejectedMember("action_state", item.id, "invalid_source_evidence"))
                continue
            actions.append(ProviderActionState(
                local_id=item.id, logical_action_local_id=item.logical_action_id,
                action_anchor_quote=item.action_anchor_quote, assertion_quote=item.assertion_quote,
                state_id=item.state_label, state_anchor_quote=item.state_anchor_quote,
                role_bindings=tuple(ProviderActionRoleBinding(
                    role_id=role.label, endpoint_kind=role.endpoint_kind, entity_refs=tuple(role.mention_ids),
                    grounding_quotes=tuple(role.grounding_quotes),
                ) for role in item.roles),
                temporal_qualifier_quotes=tuple(item.temporal_quotes),
            ))

        corrections: list[ProviderCorrection] = []
        for item in parsed.corrections:
            if item.corrected.object_id in literals_by_id or item.replacement.object_id in literals_by_id:
                rejected.append(OpenGraphRejectedMember("correction", item.id, "unbound_literal_provenance"))
                continue
            reasons = (relationship_error(item.corrected), relationship_error(item.replacement))
            if any(reason is not None for reason in reasons):
                reason = "unusable_mention" if "unusable_mention" in reasons else "invalid_source_evidence"
                rejected.append(OpenGraphRejectedMember("correction", item.id, reason))
                continue
            try:
                assertion = owned_assertion(item.assertion_quote, item.anchor_quote)
                self._resolve(item.corrected.assertion_quote, assertion)
                self._resolve(item.replacement.assertion_quote, assertion)
            except ValueError:
                rejected.append(OpenGraphRejectedMember("correction", item.id, "invalid_source_evidence"))
                continue
            corrections.append(ProviderCorrection(
                local_id=item.id, assertion_quote=item.assertion_quote, correction_anchor_quote=item.anchor_quote,
                corrected_fact=candidate_fact(item.corrected), replacement_fact=candidate_fact(item.replacement),
            ))

        retractions: list[ProviderRetraction] = []
        for item in parsed.retractions:
            if item.retracted.object_id in literals_by_id:
                rejected.append(OpenGraphRejectedMember("retraction", item.id, "unbound_literal_provenance"))
                continue
            reason = relationship_error(item.retracted)
            if reason is not None:
                rejected.append(OpenGraphRejectedMember("retraction", item.id, reason))
                continue
            try:
                assertion = owned_assertion(item.assertion_quote, item.anchor_quote)
                self._resolve(item.retracted.assertion_quote, assertion)
            except ValueError:
                rejected.append(OpenGraphRejectedMember("retraction", item.id, "invalid_source_evidence"))
                continue
            retractions.append(ProviderRetraction(
                local_id=item.id, assertion_quote=item.assertion_quote, retraction_anchor_quote=item.anchor_quote,
                retracted_fact=candidate_fact(item.retracted),
            ))
        mentions = tuple(ProviderMention(
            local_id=item.id, mention_quote=item.quote, mention_context_quote=item.context_quote,
            proposed_type=item.type_label,
        ) for item in parsed.mentions if item.id in mention_spans) + tuple(ProviderMention(
            local_id=item.id, mention_quote=item.quote, mention_context_quote=item.context_quote, proposed_type=None,
        ) for item in literals_by_id.values() if any(relationship.object_id == item.id
            and any(fact.local_id == relationship.id for fact in facts) for relationship in parsed.relationships))
        if not mentions and not facts and not actions and not corrections and not retractions:
            return OpenGraphAssessment(
                ProviderSemanticProposal(abstained=True), ExtractionFailureCode.OUTPUT_VALIDATION, tuple(rejected),
            )
        return OpenGraphAssessment(
            ProviderSemanticProposal(
                mentions=mentions, facts=tuple(facts), action_states=tuple(actions),
                corrections=tuple(corrections), retractions=tuple(retractions), abstained=False,
            ), None, tuple(rejected),
        )

    def _resolve(self, quote: str, context: SourceSpanReference) -> SourceSpanReference:
        value = self._resolve_quote(quote, context, True)
        self._projection_quote_verifier.verify_quote(projection_digest=context.projection_digest, quote=quote, span=value)
        if (
            value.source_id != context.source_id
            or value.projection_digest != context.projection_digest
            or value.projection_segment_id != context.projection_segment_id
            or value.retained_text_artifact != context.retained_text_artifact
            or not context.projection_span.start <= value.projection_span.start < value.projection_span.end <= context.projection_span.end
        ):
            raise ValueError("quote does not belong to its source context")
        return value
