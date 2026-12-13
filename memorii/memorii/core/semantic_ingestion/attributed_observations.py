"""Read-only access to what was said, separately from graph assertion authority."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    ExtractionResult,
    ObservedActor,
    SourceEvidence,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.grounded_candidates import AttributedClaim, GroundedCandidates
from memorii.core.semantic_ingestion.semantic_typing import SemanticTyping, project_semantic_types

Confidence = Literal["non_assertion", "tentative", "single_source", "corroborated", "contested"]


@dataclass(frozen=True)
class ObservationAddress:
    source: SourceReference
    occurrence: str


@dataclass(frozen=True)
class ReportedKnowledge:
    observation: SourceEvidence
    confidence: Confidence
    agreement: tuple[ObservationAddress, ...]
    opposition: tuple[ObservationAddress, ...]


def _comparable(row: SourceEvidence) -> tuple | None:
    # Only interpreted, time-bound reports with a literal identifier can be compared.
    # Unresolved names and role-only statements remain individually retrievable.
    statement = row.statement
    if (not statement or statement.unresolved or statement.modality not in ("asserted", "denied")
            or statement.effective_at is None or not row.source.language or not row.origin):
        return None
    content = statement.model_dump(mode="json", exclude={"actor", "polarity", "modality"})
    if not any(r.role.endswith("_key") and content.get(r.role) == r.span.quote for r in row.roles):
        return None
    return (row.source.language, statement.actor.issuer_namespace, row.origin.source_class,
            tuple(content.items()), tuple((r.role, r.span.quote) for r in row.roles))


def _address(row: SourceEvidence) -> ObservationAddress:
    return ObservationAddress(row.source, row.occurrence_id)


def _read(row: SourceEvidence, visible: tuple[SourceEvidence, ...]) -> ReportedKnowledge:
    statement = row.statement or row.business_statement
    if statement is None:
        raise ValueError("Uninterpreted observation in attributed history")
    if statement.modality in ("conditional", "requested", "questioned"):
        return ReportedKnowledge(row, "non_assertion", (), ())
    if statement.modality == "tentative":
        return ReportedKnowledge(row, "tentative", (), ())
    key = _comparable(row)
    support, opposition = [], []
    if key is not None and row.origin is not None:
        for other in visible:
            if (other.origin is None or other.origin.origin_id == row.origin.origin_id
                    or not other.statement or _comparable(other) != key):
                continue
            if other.statement.polarity != statement.polarity:
                opposition.append(_address(other))
            elif other.statement.actor != statement.actor:
                support.append(_address(other))
    status: Confidence = "contested" if opposition else "corroborated" if support else "single_source"
    return ReportedKnowledge(row, status, tuple(support), tuple(opposition))


class AttributedObservations:
    """A single authorized prefix. An observation is never a grant, canonical ID or graph effect."""

    def __init__(self, scope: str, authorized: Callable[[SourceMessage], bool]):
        self._scope = scope
        self._authorized = authorized
        self._candidates = GroundedCandidates(scope, authorized)
        self._rows: tuple[SourceEvidence, ...] = ()

    def fork(self) -> AttributedObservations:
        branch = AttributedObservations(self._scope, self._authorized)
        branch._candidates = self._candidates.fork()
        branch._rows = self._rows
        return branch

    def advance(self, message: SourceMessage, control: ExtractionResult, *, retained: tuple[SourceEvidence, ...],
                supported: frozenset[str] = frozenset(), recovered: bool = False,
                aliases: tuple[EntityProposal, ...] = ()) -> None:
        # Revalidate the retained shape, including exact role spans, before publishing either layer.
        rows = tuple(SourceEvidence.model_validate(e) for e in retained)
        if len({e.occurrence_id for e in rows}) != len(rows):
            raise ValueError("Duplicate retained occurrence")
        for row in rows:
            origin = row.origin
            if (row not in control.source_evidence or not (row.statement or row.business_statement)
                    or not origin or origin != message.origin or origin.occurrence_id != message.source_id
                    or origin.actor_id != message.actor_id or origin.source_class != message.source_class):
                raise ValueError("Attribution needs an exact retained direct observation")
        previous = self._candidates.layers()
        if rows and message.origin and any(
            layer.source.origin and layer.source.origin.occurrence_id == layer.source.source_id
            and layer.source.origin.origin_id == message.origin.origin_id
            and layer.source.source_id != message.source_id for layer in previous
        ):
            raise ValueError("Repeated direct observation origin")
        self._candidates.advance(message, control, supported=supported, recovered=recovered, aliases=aliases)
        self._rows += rows

    def lookup(self, *, actor: ObservedActor | None = None, value: str | None = None,
               address: ObservationAddress | None = None, kind: str | None = None,
               role: str | None = None) -> tuple[ReportedKnowledge, ...]:
        self._candidates.layers()  # Recheck the entire prefix, including support for filtered results.
        if ((actor and actor.scope != self._scope) or (address and address.source.scope != self._scope)):
            raise PermissionError("Observation query outside authorized scope")
        if any(item is not None and not item.strip() for item in (kind, role, value)):
            raise ValueError("Missing observation filter")
        result = []
        for row in self._rows:
            statement = row.statement or row.business_statement
            if not statement or (actor and statement.actor != actor) or (address and _address(row) != address):
                continue
            roles = row.business_statement.roles if row.business_statement else row.roles
            if kind is not None and statement.kind != kind:
                continue
            if (role is not None or value is not None) and not any(
                (role is None or r.role == role) and (value is None or r.span.quote == value) for r in roles
            ):
                continue
            result.append(_read(row, self._rows))
        return tuple(result)

    def semantic_types(self, message: SourceMessage, reference: ExtractionResult, *,
                       excluded: frozenset[str] = frozenset()) -> SemanticTyping:
        self._candidates.lookup(message)
        retained = tuple(row for row in self._rows if row.source == reference.source)
        return project_semantic_types(message, reference, self._candidates.layers(), retained, excluded=excluded)

    def type_terms(self, message: SourceMessage) -> frozenset[str]:
        self._candidates.lookup(message)
        return frozenset(
            term.label for layer in self._candidates.layers()
            if layer.source.language == message.language and layer.source.observed_at < message.observed_at
            and layer.source.origin and layer.source.origin.occurrence_id == layer.source.source_id
            and message.origin and message.origin.origin_id != layer.source.origin.origin_id
            for term in layer.vocabulary if term.kind == "entity"
            and any(m.member_id == term.member_id and m.editable for m in layer.mentions)
        )

    def review(self) -> tuple[tuple[SourceReference, AttributedClaim], ...]:
        return tuple((layer.source, claim) for layer in self._candidates.layers() for claim in layer.claims
                     if claim.proposal.qualification == "unverified" and claim.proposal.disposition == "review")
