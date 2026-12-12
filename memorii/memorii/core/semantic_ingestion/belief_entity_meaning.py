"""Receipt-local, read-only meaning experiment for the direct extractor.

The original extractor remains the only source of qualified results. Local
model output is untrusted and is used only to construct detached review views.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from threading import Lock, get_ident
from time import monotonic
from typing import Literal

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry
from memorii.core.prompts.render import PromptRenderer, redact_variables
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefAssessment,
    EntityBeliefReader,
    EntityProposal,
    EntityReference,
    ExtractionResult,
    MemberDiagnostic,
    PriorAssessment,
    ProviderDispatchBounds,
    ReadContext,
    RelationshipProposal,
    SourceDiagnostics,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor
from memorii.core.semantic_ingestion.belief_entity_meaning_contracts import (
    MeaningAction,
    MeaningAnchor,
    MeaningComparison,
    MeaningComparisons,
    MeaningMention,
    MeaningPair,
    MeaningPairQualifiers,
    MeaningPairRole,
    MeaningRead,
    MeaningSpan,
    MeaningStatement,
    bind_anchor,
    parse_comparisons,
    parse_read,
    validate_read,
)
from memorii.core.semantic_ingestion.belief_entity_reader import source_evidence
from memorii.core.semantic_ingestion.contracts import ProviderEntityObject
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1, verify_stanza_only_candidate


@dataclass(frozen=True)
class MeaningDecision:
    member_id: str | None
    reading_kind: Literal["mention", "statement", "action", "correction", "retraction", "identity"]
    reading_index: int | None
    outcome: Literal["aligned_for_review", "different_specificity", "conflict", "unresolved", "unpaired"]
    reason: str
    original_name: str | None
    suggested_name: str | None


@dataclass(frozen=True)
class MeaningReview:
    names_only: ExtractionResult | None
    blind_only: ExtractionResult | None
    decisions: tuple[MeaningDecision, ...]
    reason: str | None
    blind_available: bool
    comparison_available: bool
    comparison_attempted: bool
    fingerprint: str
    source: SourceReference
    source_class: str | None
    candidate_digest: str | None
    origin: str | None
    diagnostics: tuple[MemberDiagnostic, ...]
    prebinding: Literal["available", "partial", "unavailable", "coverage_limit"]
    reading: MeaningRead | None


@dataclass(frozen=True)
class _Capture:
    unkeyed: frozenset[str]
    message: SourceMessage
    candidate: StanzaOnlyCandidateV1
    diagnostics: tuple[MemberDiagnostic, ...]


@dataclass(frozen=True)
class _PairBinding:
    pair: MeaningPair
    member_id: str
    reading_index: int


def _span(text: str, anchor: MeaningAnchor) -> MeaningSpan:
    start, end = bind_anchor(text, anchor)
    return MeaningSpan(start=start, end=end, quote=anchor.quote)


def _source_span(value: MeaningSpan) -> SourceSpan:
    return SourceSpan(start=value.start, end=value.end, quote=value.quote)


def _empty_qualifiers() -> MeaningPairQualifiers:
    return MeaningPairQualifiers(polarity=None, modality=None, basis=None, attribution=None,
        temporal=(), qualifiers=(), occurrence=None, state=None, producer_state=None)


def _quote_map(candidate: StanzaOnlyCandidateV1) -> dict[tuple[str, str, int], MeaningSpan]:
    result: dict[tuple[str, str, int], MeaningSpan] = {}
    for quote in candidate.quotes:
        key = (quote.member_id, quote.field, quote.ordinal)
        if key in result:
            raise ValueError("duplicate candidate binding")
        result[key] = MeaningSpan(start=quote.start, end=quote.end, quote=quote.quote)
    return result


def _pair_reading(text: str, candidate: StanzaOnlyCandidateV1, diagnostics: tuple[MemberDiagnostic, ...],
                  reading: MeaningRead) -> tuple[tuple[_PairBinding, ...], tuple[MeaningDecision, ...]]:
    """Build only one-to-one exact structural matches; do not infer missing roles."""
    quotes = _quote_map(candidate)
    rejected = {d.member_id for d in diagnostics if d.disposition == "rejected"}
    mention_spans = {item.local_id: quotes[item.local_id, "mention", 0] for item in candidate.proposal.mentions}
    blind_spans = tuple(_span(text, row.anchor) for row in reading.mentions)
    possible: list[tuple[str, int, MeaningPair]] = []
    unmatched: list[MeaningDecision] = []
    withheld: dict[str, str] = {}
    counterparts: dict[int, str] = {}
    for withheld_op in (*candidate.proposal.corrections, *candidate.proposal.retractions,
                        *candidate.proposal.identity_operations):
        unmatched.append(MeaningDecision(member_id=withheld_op.local_id, reading_kind=withheld_op.kind,
            reading_index=None, outcome="unresolved", reason=f"{withheld_op.kind}_withheld",
            original_name=None, suggested_name=None))
    for item in candidate.proposal.mentions:
        if item.local_id in rejected or item.proposed_type is None or len(item.proposed_type) > 160:
            continue
        for index, row in enumerate(reading.mentions):
            if row.name is not None and row.definition is not None and mention_spans[item.local_id] == blind_spans[index]:
                possible.append((item.local_id, index, MeaningPair(ordinal=0, kind="mention", citation=None, cue=None,
                    operands=(blind_spans[index],), literal_kind=None, qualifiers=_empty_qualifiers(), producer_name=item.proposed_type,
                    suggested_name=row.name, definition=row.definition, roles=())))
    for item in candidate.proposal.facts:
        if (item.local_id in rejected
                or len(item.predicate_id) > 160):
            continue
        clause = quotes[item.local_id, f"{item.local_id}.assertion", 0]
        cue = quotes[item.local_id, f"{item.local_id}.predicate", 0]
        subject = mention_spans[item.subject_entity_ref]
        if isinstance(item.object, ProviderEntityObject):
            target = mention_spans[item.object.entity_ref]
            literal_kind = None
        else:
            if item.object.unit is not None or len(item.object.literal_type) > 160:
                continue
            target = quotes[item.local_id, f"{item.local_id}.literal", 0]
            literal_kind = item.object.literal_type
        attribution = mention_spans[item.attributed_to_entity_ref] if item.attributed_to_entity_ref else None
        basis = "attributed" if attribution is not None or item.commitment in {"reported", "quoted"} else "direct"
        temporal = tuple(quotes[item.local_id, f"{item.local_id}.temporal", i]
                         for i in range(len(item.temporal_qualifier_quotes)))
        for index, row in enumerate(reading.statements):
            if row.object_mention is not None and literal_kind is None:
                other = blind_spans[row.object_mention]
            elif row.object_literal is not None and literal_kind == row.object_literal.kind:
                other = _span(text, row.object_literal.anchor)
            else:
                continue
            row_attribution = blind_spans[row.attributed_to] if row.attributed_to is not None else None
            if (subject, target) != (blind_spans[row.subject], other):
                continue
            reason = ("citation_difference" if clause != _span(text, row.assertion)
                      else "scope_or_modifier_mismatch")
            if counterparts.get(index) != "scope_or_modifier_mismatch":
                counterparts[index] = reason
            if withheld.get(item.local_id) != "scope_or_modifier_mismatch":
                withheld[item.local_id] = reason
            if (clause != _span(text, row.assertion) or cue != _span(text, row.cue)
                    or item.subject_entity_ref in rejected
                    or isinstance(item.object, ProviderEntityObject) and item.object.entity_ref in rejected
                    or (item.polarity, item.commitment, basis, attribution) != (
                        row.polarity, row.modality, row.basis, row_attribution)
                    or temporal != tuple(_span(text, anchor) for anchor in row.temporal)
                    or row.qualifiers or row.occurrence is not None or row.state is not None):
                continue
            # Non-asserted speech and attribution cannot be elevated by a local equivalence judgment.
            if row.modality != "asserted" or row.basis != "direct" or attribution is not None:
                continue
            qualifiers = MeaningPairQualifiers(polarity=row.polarity, modality=row.modality, basis=row.basis,
                attribution=attribution, temporal=temporal, qualifiers=(), occurrence=None, state=None,
                producer_state=None)
            possible.append((item.local_id, index, MeaningPair(ordinal=0, kind="statement", citation=clause, cue=cue,
                operands=(subject, target), literal_kind=literal_kind, qualifiers=qualifiers, producer_name=item.predicate_id,
                suggested_name=row.name, definition=row.definition, roles=())))
    # A branch has no lossless counterpart in a free-standing comparison.
    for item in candidate.proposal.action_states:
        if item.execution_branch_anchor_quote is not None:
            withheld[item.local_id] = "branch_withheld"
            continue
        if (item.local_id in rejected
                or len(item.action_anchor_quote) > 160 or len(item.state_id) > 160 or len(item.role_bindings) > 8):
            continue
        assertion = quotes[item.local_id, "assertion", 0]
        occurrence = quotes[item.local_id, "action", 0]
        state = quotes[item.local_id, "state", 0]
        temporal = tuple(quotes[item.local_id, "temporal", i] for i in range(len(item.temporal_qualifier_quotes)))
        for index, row in enumerate(reading.actions):
            if occurrence == _span(text, row.occurrence):
                withheld[item.local_id] = "role_or_state_mismatch"
            if (row.branch is not None or row.state is None or row.qualifiers
                    or assertion != _span(text, row.assertion) or occurrence != _span(text, row.occurrence)
                    or state != _span(text, row.state)
                    or temporal != tuple(_span(text, anchor) for anchor in row.temporal)
                    or len(item.role_bindings) != len(row.roles)):
                continue
            roles: list[MeaningPairRole] = []
            for ordinal, (producer_role, blind_role) in enumerate(zip(item.role_bindings, row.roles, strict=True)):
                participants = tuple(mention_spans[ref] for ref in producer_role.entity_refs)
                grounding = tuple(quotes[item.local_id, f"role.{producer_role.role_id}", i]
                                  for i in range(len(producer_role.grounding_quotes)))
                if (len(producer_role.role_id) > 160 or producer_role.endpoint_kind != blind_role.kind
                        or participants != tuple(blind_spans[i] for i in blind_role.participants)
                        or grounding != tuple(_span(text, anchor) for anchor in blind_role.grounding)):
                    break
                roles.append(MeaningPairRole(ordinal=ordinal, producer_name=producer_role.role_id,
                    suggested_name=blind_role.name, definition=blind_role.definition, kind=blind_role.kind,
                    participants=participants, grounding=grounding))
            else:
                # Distinct role groundings are required; otherwise role correspondence is ambiguous.
                keys = [(role.kind, role.participants, role.grounding) for role in roles]
                if len(keys) != len(set(keys)):
                    continue
                qualifiers = MeaningPairQualifiers(polarity=None, modality=None, basis=None, attribution=None,
                    temporal=temporal, qualifiers=(), occurrence=occurrence, state=state, producer_state=item.state_id)
                possible.append((item.local_id, index, MeaningPair(ordinal=0, kind="action", citation=assertion,
                    cue=occurrence, operands=(), literal_kind=None, qualifiers=qualifiers, producer_name=item.action_anchor_quote,
                    suggested_name=row.name, definition=row.definition, roles=tuple(roles))))
    # A duplicate on either side withholds every affected pairing.
    left = Counter((pair.kind, member) for member, _, pair in possible)
    right = Counter((pair.kind, index) for _, index, pair in possible)
    eligible = [(member, index, pair) for member, index, pair in possible
                if left[pair.kind, member] == 1 and right[pair.kind, index] == 1]
    eligible.sort(key=lambda value: (
        value[2].operands[0].start if value[2].operands else value[2].citation.start if value[2].citation else 0,
        value[2].kind))
    if len(eligible) > 96:
        raise ValueError("comparison pair limit exceeded")
    result = tuple(_PairBinding(pair=pair.model_copy(update={"ordinal": ordinal}), member_id=member,
                                reading_index=index)
                   for ordinal, (member, index, pair) in enumerate(eligible))
    paired = {(item.pair.kind, item.reading_index) for item in result}
    paired_members = {(item.pair.kind, item.member_id) for item in result}
    producers: tuple[tuple[Literal["mention", "statement", "action"], str, str | None], ...] = (
        *(("mention", item.local_id, item.proposed_type) for item in candidate.proposal.mentions),
        *(("statement", item.local_id, item.predicate_id) for item in candidate.proposal.facts),
        *(("action", item.local_id, item.action_anchor_quote) for item in candidate.proposal.action_states),
    )
    for kind, member_id, name in producers:
        if member_id not in rejected and (kind, member_id) not in paired_members:
            ambiguous = left[kind, member_id] > 0
            unmatched.append(MeaningDecision(member_id=member_id, reading_kind=kind, reading_index=None,
                outcome="unresolved" if ambiguous else "unpaired",
                reason="ambiguous_pairing" if ambiguous else withheld.get(member_id, "no_comparable_reading"),
                original_name=name, suggested_name=None))
    producer_spans = tuple(span for key, span in mention_spans.items() if key not in rejected)
    groups: tuple[tuple[Literal["mention", "statement", "action"],
                        tuple[MeaningMention, ...] | tuple[MeaningStatement, ...] | tuple[MeaningAction, ...]], ...] = (
        ("mention", reading.mentions), ("statement", reading.statements), ("action", reading.actions))
    for kind, rows in groups:
        for index, row in enumerate(rows):
            if (kind, index) not in paired:
                ambiguous = right[kind, index] > 0
                reason = "no_comparable_source"
                if kind == "statement":
                    statement = reading.statements[index]
                    if statement.object_mention is None:
                        reason = counterparts.get(index, "no_comparable_literal")
                    elif (blind_spans[statement.subject] not in producer_spans
                          or blind_spans[statement.object_mention] not in producer_spans):
                        reason = "missing_argument"
                    else:
                        reason = counterparts.get(index, "missing_link")
                if kind == "action" and reading.actions[index].branch is not None:
                    reason = "branch_withheld"
                unmatched.append(MeaningDecision(member_id=None, reading_kind=kind, reading_index=index,
                    outcome="unresolved" if ambiguous else "unpaired", reason="ambiguous_pairing" if ambiguous else reason,
                    original_name=None, suggested_name=row.name))
    return result, tuple(unmatched)


def _decision(binding: _PairBinding, response: MeaningComparison) -> MeaningDecision:
    pair = binding.pair
    fields = (response.source_support, response.producer_implies, response.reading_implies)
    expected_roles = {role.ordinal for role in pair.roles}
    received_roles = [role.ordinal for role in response.roles]
    if len(received_roles) != len(set(received_roles)) or set(received_roles) != expected_roles:
        raise ValueError("comparison role coverage mismatch")
    role_values = tuple(value for role in response.roles
                        for value in (role.producer_implies, role.reading_implies, role.distinct))
    expected_reverse = "inapplicable" if pair.kind == "mention" else "no"
    if ("unknown" in fields or "unknown" in role_values or response.reverse_support == "unknown"
            or pair.kind != "mention" and response.reverse_support == "inapplicable"
            or pair.kind == "mention" and response.reverse_support != "inapplicable"):
        outcome, reason = "unresolved", "comparison_uncertain"
    elif response.source_support == "no" or response.reverse_support == "yes" or any(
        role.distinct == "no" for role in response.roles
    ):
        outcome, reason = "conflict", "source_or_direction_conflict"
    elif (response.producer_implies, response.reading_implies) == ("no", "no") or any(
        (role.producer_implies, role.reading_implies) == ("no", "no") for role in response.roles
    ):
        outcome, reason = "conflict", "meaning_conflict"
    elif (response.producer_implies != response.reading_implies or any(
        role.producer_implies != role.reading_implies for role in response.roles
    )):
        outcome, reason = "different_specificity", "one_way_implication"
    elif fields == ("yes", "yes", "yes") and response.reverse_support == expected_reverse and all(
        (role.producer_implies, role.reading_implies, role.distinct) == ("yes", "yes", "yes")
        for role in response.roles
    ):
        outcome, reason = "aligned_for_review", "mutual_contextual_support"
    else:
        outcome, reason = "unresolved", "comparison_incomplete"
    return MeaningDecision(member_id=binding.member_id, reading_kind=pair.kind, reading_index=binding.reading_index,
        outcome=outcome, reason=reason, original_name=pair.producer_name, suggested_name=pair.suggested_name)


def _names_view(original: ExtractionResult, bindings: tuple[_PairBinding, ...],
                decisions: tuple[MeaningDecision, ...], unkeyed: frozenset[str]) -> ExtractionResult:
    entities = list(original.entities)
    relationships = list(original.relationships)
    for binding, decision in zip(bindings, decisions, strict=True):
        if decision.outcome != "aligned_for_review":
            continue
        pair = binding.pair
        if pair.kind == "mention" and binding.member_id in unkeyed:
            matches = [index for index, entity in enumerate(entities) if entity.member_id == binding.member_id]
            if len(matches) != 1:
                continue
            index = matches[0]
            entity = entities[index]
            local = EntityReference(kind="local", entity_id=f"mention:{entity.span.start}:{entity.span.end}")
            if (entity.span == _source_span(pair.operands[0]) and entity.proposed_type == pair.producer_name
                    and entity.reference == local and entity.identity == "unresolved" and entity.disposition == "unresolved"
                    and entity.literal is None and entity.issuer_namespace is None and not entity.identity_evidence):
                entities[index] = entity.model_copy(update={"proposed_type": pair.suggested_name})
        elif pair.kind == "statement" and pair.literal_kind is None:
            matches = [index for index, row in enumerate(relationships) if row.member_id == binding.member_id]
            if len(matches) != 1 or pair.citation is None:
                continue
            index = matches[0]
            row = relationships[index]
            subject = [entity for entity in entities if entity.span == _source_span(pair.operands[0])]
            target = [entity for entity in entities if entity.span == _source_span(pair.operands[1])]
            if (len(subject) != 1 or len(target) != 1 or subject[0].reference is None or target[0].reference is None):
                continue
            if (row.span == _source_span(pair.citation) and row.subject == subject[0].reference
                    and row.object == target[0].reference and row.subject.kind == "local" and row.object.kind == "local"
                    and row.predicate == pair.producer_name and row.qualification == "unverified"
                    and row.disposition == "review" and row.assessment.projected_status != "disputed"
                    and row.conversation_proof is None and row.versioned_slot_proof is None
                    and row.source_evidence_id is None and row.inference is None and not row.compared
                    and row.correction_target is None and row.attachment_target is None
                    and row.polarity == pair.qualifiers.polarity and row.modality == pair.qualifiers.modality
                    and row.basis == pair.qualifiers.basis and row.attributed_to is None
                    and row.qualifiers == tuple(_source_span(span) for span in pair.qualifiers.temporal)
                    and row.interval.precision == "unknown" and len(row.evidence) == 1
                    and row.evidence[0].span == row.span):
                relationships[index] = row.model_copy(update={"predicate": pair.suggested_name})
    return original.model_copy(deep=True, update={"entities": tuple(entities), "relationships": tuple(relationships)})


def _blind_view(original: ExtractionResult, message: SourceMessage, reading: MeaningRead) -> ExtractionResult:
    from memorii.core.semantic_ingestion.belief_entity_contracts import EffectiveInterval

    insufficient = PriorAssessment(status="insufficient")
    entities: list[EntityProposal] = []
    for index, row in enumerate(reading.mentions):
        span = _source_span(_span(message.text, row.anchor))
        member = f"meaning-mention:{index}"
        entities.append(EntityProposal(member_id=member, span=span, proposed_type=row.name,
            reference=EntityReference(kind="local", entity_id=member), identity="unresolved", existence=insufficient,
            type_assessment=insufficient, evidence=(source_evidence(message, member, span),), disposition="unresolved"))
    relationships: list[RelationshipProposal] = []
    for index, row in enumerate(reading.statements):
        if row.object_mention is None:
            continue
        span = _source_span(_span(message.text, row.assertion))
        member = f"meaning-statement:{index}"
        subject = entities[row.subject].reference
        target = entities[row.object_mention].reference
        assert subject is not None and target is not None
        attributed = entities[row.attributed_to] if row.attributed_to is not None else None
        relationships.append(RelationshipProposal(member_id=member, span=span, subject=subject,
            predicate=row.name, object=target,
            qualifiers=tuple(_source_span(_span(message.text, value)) for value in (*row.temporal, *row.qualifiers)),
            interval=EffectiveInterval.unknown(), polarity=row.polarity, modality=row.modality, basis=row.basis,
            qualification="unverified", evidence=(source_evidence(message, member, span).model_copy(
                update={"basis": row.basis, "stance": "contextual"}),),
            assessment=BeliefAssessment(projected_status="insufficient", reason="local_reading_unverified"),
            disposition="review", attributed_to=attributed.reference if attributed else None,
            attribution_span=attributed.span if attributed else None))
    return original.model_copy(deep=True, update={"read_context": ReadContext(scope=message.scope, status="unavailable",
        reason="detached_meaning_review"), "entities": tuple(entities), "relationships": tuple(relationships),
        "source_evidence": (), "unresolved": (), "outcome": "partial", "source_diagnostics": SourceDiagnostics(),
        "provider_dispatch_bounds": ProviderDispatchBounds(lower=0, upper=0)})


class _ReviewDenied(PermissionError):
    def __init__(self, reason: Literal["snapshot_unavailable", "snapshot_expired", "receipt_unavailable",
                                       "authorization_unavailable"]) -> None:
        super().__init__(reason)
        self.reason = reason


class MeaningProbe:
    """One active, explicitly authorized direct-class experiment per instance."""

    REVIEW_BUDGET = timedelta(seconds=120)

    def __init__(self, *, infer: Callable[[RenderedPrompt, float], str],
                 authorized: Callable[[SourceMessage], bool], fingerprint: str) -> None:
        if not fingerprint:
            raise ValueError("meaning probe requires a configuration fingerprint")
        self._infer = infer
        self._authorized = authorized
        self._fingerprint = fingerprint
        self._lock = Lock()
        self._active: SourceMessage | None = None
        self._extractor: BeliefAwareEntityExtractor | None = None
        self._thread: int | None = None
        self._capture_value: _Capture | None = None
        self._capture_invalid = False

    def capture(self, message: SourceMessage, candidate: StanzaOnlyCandidateV1,
                diagnostics: tuple[MemberDiagnostic, ...], unkeyed: frozenset[str]) -> None:
        """Receive a single verified candidate only within the matching call."""
        if self._active is None:
            return
        if self._thread != get_ident() or self._capture_value is not None or self._capture_invalid:
            self._capture_invalid = True
            self._capture_value = None
            return
        # Set invalid before invoking host callbacks, so an exception cannot preserve a partial receipt.
        self._capture_invalid = True
        extractor = self._extractor
        if (extractor is None or message != self._active or self._authorized(message) is not True
                or not extractor.source_processing_is_authorized(message)):
            return
        if ((candidate.source_id, candidate.source_digest, candidate.source_start, candidate.source_end,
             candidate.language, candidate.selection_digest) != (
                message.source_id, message.digest, 0, len(message.text), message.language or "und", extractor._selection)
                or not verify_stanza_only_candidate(candidate=candidate, source_text=message.text)):
            return
        self._capture_value = _Capture(unkeyed=unkeyed, message=message.model_copy(deep=True), candidate=candidate.model_copy(deep=True),
                                       diagnostics=tuple(item.model_copy(deep=True) for item in diagnostics))
        self._capture_invalid = False

    def _guard(self, message: SourceMessage, original: ExtractionResult, graph: EntityBeliefReader,
               deadline: float) -> None:
        if monotonic() >= deadline:
            raise TimeoutError("meaning deadline expired")
        extractor = self._extractor
        captured = self._capture_value
        if (extractor is None or captured is None or self._capture_invalid or captured.message != message
                or sha256(message.text.encode("utf-8")).hexdigest() != message.digest
                or original.source != SourceReference.from_message(message)
                or original.outcome in {"unavailable", "source_only"}
                or original.source_diagnostics.origin != captured.candidate.origin):
            raise _ReviewDenied("receipt_unavailable")
        if self._authorized(message) is not True or not extractor.source_processing_is_authorized(message):
            raise _ReviewDenied("authorization_unavailable")
        snapshot = original.read_context.snapshot
        if snapshot is None:
            graph_not_needed = (original.read_context.reason == "graph_not_needed" and not original.entities
                                and not original.relationships)
            literal_only = (original.read_context.status == "complete" and not original.relationships
                            and all(entity.literal is not None for entity in original.entities))
            if not (graph_not_needed or literal_only):
                raise _ReviewDenied("snapshot_unavailable")
        else:
            if original.read_context.status == "unavailable" or snapshot.scope != message.scope:
                raise _ReviewDenied("snapshot_unavailable")
            if snapshot.expires_at <= extractor._clock():
                raise _ReviewDenied("snapshot_expired")
            try:
                checked = graph.read_propositions(snapshot=snapshot, keys=())
            except (OSError, ValueError) as error:
                raise _ReviewDenied("snapshot_unavailable") from error
            if (checked.scope, checked.token, checked.rows) != (snapshot.scope, snapshot.token, ()):
                raise _ReviewDenied("snapshot_unavailable")
        if self._authorized(message) is not True or not extractor.source_processing_is_authorized(message):
            raise _ReviewDenied("authorization_unavailable")

    @staticmethod
    def _render(ref: str, model: type[MeaningRead] | type[MeaningComparisons],
                variables: dict[str, object]) -> RenderedPrompt:
        contract = PromptRegistry().load(ref, owner=PromptOwner.MEANING_PROBE, output_model=model)
        safe = redact_variables(variables=variables, policy=contract.redaction,
            forbidden_input_fields=set(contract.runtime_registration.visibility_policy.forbidden_input_fields))
        if safe != variables:
            raise ValueError("prompt sanitization changed receipt inputs")
        return PromptRenderer().render(contract=contract, variables=variables)

    def extract(self, extractor: BeliefAwareEntityExtractor, message: SourceMessage,
                graph: EntityBeliefReader) -> tuple[ExtractionResult, MeaningReview]:
        """Run the original extractor once and return a detached, non-authoritative review."""
        source = SourceReference.from_message(message)

        def review(reason: str | None, *, names: ExtractionResult | None = None,
                   blind: ExtractionResult | None = None, decisions: tuple[MeaningDecision, ...] = (),
                   reading: MeaningRead | None = None, compared: bool = False, attempted: bool = False,
                   include_capture: bool = True) -> MeaningReview:
            captured = self._capture_value if include_capture else None
            return MeaningReview(names_only=names, blind_only=blind, decisions=decisions, reason=reason,
                blind_available=reading is not None, comparison_available=compared, comparison_attempted=attempted,
                fingerprint=self._fingerprint,
                source=source, source_class=message.source_class,
                candidate_digest=captured.candidate.candidate_digest if captured else None,
                origin=captured.candidate.origin if captured else None,
                diagnostics=captured.diagnostics if captured else (), prebinding=original.source_diagnostics.prebinding,
                reading=reading)

        def denied(error: OSError | ValueError) -> tuple[ExtractionResult, MeaningReview]:
            self._capture_value = None
            reason = error.reason if isinstance(error, _ReviewDenied) else "authorization_unavailable"
            return original, review(reason)

        if not self._lock.acquire(blocking=False):
            original = extractor.extract(message, graph)
            return original, review("probe_concurrent_use", include_capture=False)
        try:
            self._active = message.model_copy(deep=True)
            self._extractor = extractor
            self._thread = get_ident()
            self._capture_value = None
            self._capture_invalid = False

            original = extractor.extract(message, graph)
            deadline = monotonic() + self.REVIEW_BUDGET.total_seconds()
            if self._capture_value is None or self._capture_invalid:
                return original, review("capture_unavailable")
            if len(message.text) > 4096:
                return original, review("source_limit_exceeded", include_capture=False)
            phase = "blind_render"
            reading: MeaningRead | None = None
            blind: ExtractionResult | None = None
            try:
                self._guard(message, original, graph, deadline)
                rendered = self._render("source_meaning_read:v1", MeaningRead,
                                        {"source_text": message.text, "language": message.language})
                self._guard(message, original, graph, deadline)
                phase = "blind_inference"
                raw = self._infer(rendered, deadline)
                self._guard(message, original, graph, deadline)
                phase = "blind_parse"
                reading = parse_read(raw)
                phase = "blind_binding"
                validate_read(message.text, reading)
                self._guard(message, original, graph, deadline)
                phase = "blind_projection"
                blind = ExtractionResult.model_validate(_blind_view(original, message, reading).model_dump(mode="python"))
                phase = "pairing"
                captured = self._capture_value
                if captured is None:
                    raise PermissionError("capture revoked")
                bindings, unpaired = _pair_reading(message.text, captured.candidate, captured.diagnostics, reading)
            except PermissionError as error:
                return denied(error)
            except TimeoutError:
                try:
                    self._guard(message, original, graph, float("inf"))
                except (OSError, ValueError) as error:
                    return denied(error)
                return original, review("blind_timeout")
            except (OSError, ValueError, KeyError):
                try:
                    self._guard(message, original, graph, float("inf"))
                except (OSError, ValueError) as error:
                    return denied(error)
                if phase == "pairing" and reading is not None and blind is not None:
                    return original, review("pairing_unavailable", blind=blind, reading=reading)
                return original, review(f"{phase}_unavailable")
            assert reading is not None and blind is not None
            try:
                if bindings:
                    pairs = [item.pair.model_dump(mode="json") for item in bindings]
                    rendered = self._render("source_meaning_compare:v1", MeaningComparisons,
                                            {"source_text": message.text, "pairs": pairs})
                    self._guard(message, original, graph, deadline)
                    responses = parse_comparisons(self._infer(rendered, deadline)).comparisons
                    self._guard(message, original, graph, deadline)
                    by_id = {item.ordinal: item for item in responses}
                    if len(by_id) != len(responses) or set(by_id) != set(range(len(bindings))):
                        raise ValueError("comparison batch coverage mismatch")
                    decisions = tuple(_decision(item, by_id[item.pair.ordinal]) for item in bindings)
                else:
                    decisions = ()
                projected = _names_view(original, bindings, decisions, captured.unkeyed)
                names = ExtractionResult.model_validate(projected.model_dump(mode="python"))
                self._guard(message, original, graph, deadline)
                return original, review(None if bindings else "no_eligible_pairs", names=names, blind=blind,
                                        decisions=(*decisions, *unpaired), reading=reading,
                                        compared=bool(bindings), attempted=bool(bindings))
            except PermissionError as error:
                return denied(error)
            except TimeoutError:
                # A comparison timeout does not invalidate a completed, still-authorized blind read.
                try:
                    self._guard(message, original, graph, float("inf"))
                except (OSError, ValueError) as error:
                    return denied(error)
                return original, review("comparison_timeout", blind=blind, decisions=unpaired, reading=reading,
                                        attempted=bool(bindings))
            except (OSError, ValueError, KeyError):
                try:
                    self._guard(message, original, graph, float("inf"))
                except (OSError, ValueError) as error:
                    return denied(error)
                return original, review("comparison_unavailable", blind=blind, decisions=unpaired, reading=reading,
                                        attempted=bool(bindings))
        finally:
            self._active = None
            self._extractor = None
            self._thread = None
            self._capture_value = None
            self._capture_invalid = False
            self._lock.release()
