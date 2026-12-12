"""Isolated, read-only candidate observations for a direct extraction trial."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_review import ReviewDecision


def _bound(message: SourceMessage, span: SourceSpan) -> bool:
    return span.end <= len(message.text) and message.text[span.start:span.end] == span.quote


def _occurrences(text: str, surface: str) -> list[dict[str, int]]:
    spans = []
    start = 0
    while (index := text.find(surface, start)) >= 0:
        spans.append({"start": index, "end": index + len(surface)})
        start = index + len(surface)
    return spans


class ProvisionalGraph:
    """A branch-local inspection index, never an identity or belief authority."""

    def __init__(self, scope: str, authorized: Callable[[SourceMessage], bool]):
        if not scope:
            raise ValueError("A provisional graph requires a scope")
        self._scope = scope
        self._authorized = authorized
        self._messages: list[SourceMessage] = []
        self._entities: list[dict] = []
        self._claims: list[dict] = []
        self._beliefs: list[dict] = []
        self._source_evidence: list[dict] = []

    def _check(self, message: SourceMessage | None = None) -> None:
        if message is not None and message.scope != self._scope:
            raise PermissionError("Source is outside the provisional scope")
        if any(not self._authorized(item) for item in (*self._messages, *((message,) if message else ()))):
            raise PermissionError("Provisional source authorization expired")

    def fork(self) -> ProvisionalGraph:
        self._check()
        branch = ProvisionalGraph(self._scope, self._authorized)
        branch._messages = list(self._messages)
        branch._entities = deepcopy(self._entities)
        branch._claims = deepcopy(self._claims)
        branch._beliefs = deepcopy(self._beliefs)
        branch._source_evidence = deepcopy(self._source_evidence)
        return branch

    def lookup(self, message: SourceMessage) -> tuple[dict, ...]:
        self._check(message)
        matches = []
        for entity in self._entities:
            spans = _occurrences(message.text, entity["surface"])
            if spans:
                claim_ids = {claim["id"] for claim in self._claims
                             if entity["id"] in (claim["subject"], claim["object"], claim["attribution"])}
                matches.append({"candidate_id": entity["id"], "surface": entity["surface"],
                                "incoming_spans": spans, "citation": entity["citation"],
                                "claims": [claim for claim in self._claims if claim["id"] in claim_ids],
                                "beliefs": [belief for belief in self._beliefs if belief["claim_id"] in claim_ids]})
        return tuple(deepcopy(matches))

    def advance(self, message: SourceMessage, result: ExtractionResult,
                decisions: tuple[ReviewDecision, ...]) -> dict:
        self._check(message)
        if result.source != SourceReference.from_message(message) or result.read_context.scope != self._scope:
            raise ValueError("Result does not belong to the source and scope")
        if any(SourceReference.from_message(item) == result.source for item in self._messages):
            raise ValueError("A delivery may be indexed only once")
        if (len({item.member_id for item in decisions}) != len(decisions)
                or any(item.member_id not in {row.member_id for row in result.relationships} for item in decisions)):
            raise ValueError("Advisory decisions must identify distinct relationship candidates")
        if any(not _bound(message, entity.span) for entity in result.entities):
            raise ValueError("Candidate mention is not bound to its source")
        if any(not _bound(message, row.span) or any(not _bound(message, span) for span in row.qualifiers)
               or row.attribution_span is not None and not _bound(message, row.attribution_span)
               for row in result.relationships):
            raise ValueError("Candidate claim is not bound to its source")
        if any(item.source != result.source or any(not _bound(message, span) for span in item.spans)
               for item in result.source_evidence):
            raise ValueError("Source evidence is not bound to its delivery")
        ids = [item.occurrence_id for item in result.source_evidence]
        existing_ids = {item["occurrence_id"] for item in self._source_evidence}
        if len(set(ids)) != len(ids) or existing_ids.intersection(ids):
            raise ValueError("Source evidence occurrence IDs must be distinct")

        delivery = len(self._messages) + 1
        citation = result.source.model_dump(mode="json")
        entities = []
        refs: dict[EntityReference, list[str]] = {}
        for index, row in enumerate(result.entities, 1):
            candidate_id = f"delivery:{delivery}:entity:{index}"
            entities.append({"id": candidate_id, "surface": row.span.quote,
                             "type_label": row.proposed_type, "span": row.span.model_dump(mode="json"),
                             "citation": citation})
            if row.reference is not None:
                refs.setdefault(row.reference, []).append(candidate_id)

        def endpoint(value: object) -> str | None:
            candidates = refs.get(value, []) if isinstance(value, EntityReference) else []
            return candidates[0] if len(candidates) == 1 else None

        opinions = {decision.member_id: decision.verdict for decision in decisions}
        claims, beliefs = [], []
        for index, row in enumerate(result.relationships, 1):
            claim_id = f"delivery:{delivery}:claim:{index}"
            evidence = [item.model_dump(mode="json") for item in row.evidence
                        if (item.scope, item.source_id, item.revision, item.digest) ==
                        (message.scope, message.source_id, message.revision, message.digest)
                        and item.span is not None and _bound(message, item.span)]
            claims.append({"id": claim_id, "subject": endpoint(row.subject), "object": endpoint(row.object),
                           "object_value": row.object.model_dump(mode="json")
                           if not isinstance(row.object, EntityReference) else None,
                           "predicate": row.predicate, "span": row.span.model_dump(mode="json"),
                           "qualifiers": [span.model_dump(mode="json") for span in row.qualifiers],
                           "attribution": endpoint(row.attributed_to),
                           "attribution_span": row.attribution_span.model_dump(mode="json")
                           if row.attribution_span else None,
                           "citation": citation, "evidence": evidence, "source_evidence_id": row.source_evidence_id})
            beliefs.append({"claim_id": claim_id, "polarity": row.polarity, "modality": row.modality,
                            "basis": row.basis, "interval": row.interval.model_dump(mode="json"),
                            "status": row.assessment.projected_status, "qualification": row.qualification,
                            "decision": opinions.get(row.member_id)})
        source_evidence = [item.model_dump(mode="json") for item in result.source_evidence]
        self._messages.append(message)
        self._entities.extend(entities)
        self._claims.extend(claims)
        self._beliefs.extend(beliefs)
        self._source_evidence.extend(source_evidence)
        return {"delivery": delivery, "entities": len(entities), "claims": len(claims),
                "beliefs": len(beliefs), "evidence_ids": ids}

    def export(self) -> dict:
        self._check()
        return deepcopy({"scope": self._scope, "deliveries": len(self._messages), "entities": self._entities,
                         "claims": self._claims, "beliefs": self._beliefs,
                         "source_evidence": self._source_evidence,
                         "evidence_ids": [item["occurrence_id"] for item in self._source_evidence]})
