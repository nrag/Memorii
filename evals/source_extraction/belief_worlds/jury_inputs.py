"""Project saved world results to scoped, candidate-only jury cases."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TypeVar

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    EvidenceReference,
    PriorProposition,
    PropositionVersion,
    RelationshipProposal,
    ScalarValue,
    SourceEntity,
    SourceMessage,
    SourceReference,
    SourceRelationship,
    SourceSpan,
)
from pydantic import BaseModel, TypeAdapter

from .catalog import Delivery, RuntimeBundle, load_runtime
from .decision import Citation, DecisionAnswer, EvidenceEntity, EvidenceFact
from .scoring import bound_evidence, exact_span, opening_deliveries, source_key

DIMENSIONS = (
    "material_coverage",
    "identity_resolution",
    "relationship_semantics",
    "temporal_commitments",
    "citation_faithfulness",
    "contradiction_uncertainty",
    "incremental_updates",
    "incident_decision",
)
_DECISION = TypeAdapter(DecisionAnswer)
_OUTCOMES = {"unavailable", "source_only", "partial", "complete"}
_Model = TypeVar("_Model", bound=BaseModel)


@dataclass(frozen=True)
class JudgeCase:
    id: str
    dimension: str
    language: str
    evidence: tuple[dict, ...]
    candidate: object
    test_id: str | None = None


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _typed(model: type[_Model], value: object) -> _Model:
    return model.model_validate_json(_json(value))


def _array(value: object) -> list:
    if not isinstance(value, list):
        raise TypeError("Expected an array in the saved world candidate")
    return value


def _rows(model: type[_Model], value: object) -> list[_Model]:
    return [_typed(model, row) for row in _array(value)]


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("Expected text in the saved world candidate")
    return value


def _receipt_digest(rows: tuple[Delivery, ...]) -> str:
    return sha256(
        b"".join(item.message.model_dump_json().encode() + b"\n" for item in rows)
    ).hexdigest()


class _Projection:
    def __init__(self, bundle: RuntimeBundle) -> None:
        self.bundle = bundle
        self.indices = {
            source_key(row.message): index
            for index, row in enumerate(bundle.deliveries, 1)
        }
        self.messages = {
            source_key(row.message): row.message for row in bundle.deliveries
        }
        self.origins = {
            row.message.source_id: f"S{index}"
            for index, row in enumerate(bundle.deliveries, 1)
        }
        self.entities: dict[str, str] = {}
        self.versions: dict[str, str] = {}

    def evidence(self, cutoff: int) -> tuple[dict, ...]:
        return tuple(
            {
                "id": f"S{cursor}",
                "text": message.text,
                "observed_at": message.observed_at.isoformat(),
                "actor": message.actor_id,
                "source_class": message.source_class,
                "origin": self.origins[message.origin.occurrence_id]
                if message.origin
                else None,
                "can_correct": message.actor_id in self.bundle.correction_actors,
            }
            for cursor, row in enumerate(self.bundle.deliveries[:cutoff], 1)
            for message in (row.message,)
        )

    def span(self, item: SourceSpan, message: SourceMessage) -> dict:
        if not exact_span(item, message):
            return {"invalid_citation": True}
        return {
            "source": f"S{self.indices[source_key(message)]}",
            "start": item.start,
            "quote": item.quote,
        }

    def cite(self, item: EvidenceReference, cutoff: int) -> dict:
        key = source_key(item)
        if (
            self.indices.get(key, cutoff + 1) > cutoff
            or (message := bound_evidence(item, self.messages)) is None
        ):
            return {"invalid_citation": True}
        if item.span is None:
            return {"invalid_citation": True}
        return {
            **self.span(item.span, message),
            "basis": item.basis,
            "stance": item.stance,
        }

    def decision_cite(
        self, item: Citation, cutoff: int, *, trigger: bool = False
    ) -> dict:
        key = (item.source_id, item.revision)
        message = self.messages.get(key)
        index = self.indices.get(key, cutoff + 1)
        if message is None or index > cutoff or (trigger and index != cutoff):
            return {"invalid_citation": True}
        if (
            item.digest,
            item.scope,
            item.language,
            item.observed_at,
            item.actor_id,
            item.source_class,
            item.origin,
        ) != (
            message.digest,
            message.scope,
            message.language,
            message.observed_at,
            message.actor_id,
            message.source_class,
            message.origin,
        ) or not (
            0 <= item.start < item.end <= len(message.text)
            and message.text[item.start : item.end] == item.quote
        ):
            return {"invalid_citation": True}
        return {"source": f"S{index}", "start": item.start, "quote": item.quote}

    def entity(self, entity_id: str) -> str:
        return self.entities.setdefault(entity_id, f"E{len(self.entities) + 1}")

    def version(self, version: str) -> str:
        return self.versions.setdefault(version, f"V{len(self.versions) + 1}")

    def endpoint(self, item: EntityReference | ScalarValue | str | None):
        if isinstance(item, EntityReference):
            return {"entity": self.entity(item.entity_id), "kind": item.kind}
        return item.model_dump(mode="json") if isinstance(item, ScalarValue) else item

    def target(self, item: PropositionVersion | None) -> str | None:
        return self.version(item.version_id) if item else None

    def mentions(self, step: dict, message: SourceMessage, index: int) -> list[dict]:
        resolved = {
            item.member_id: item
            for item in _rows(EntityProposal, step["entity_proposals"])
        }
        mentions = []
        for item in _rows(SourceEntity, step["source_entities"]):
            row = {
                "member": item.member_id,
                "span": self.span(item.span, message),
                "type": item.proposed_type,
                "key": item.distinguishing_key,
                "literal": self.endpoint(item.literal),
            }
            bound = resolved.pop(item.member_id, None)
            if bound is not None:
                row.update(self.identity(bound, index))
            mentions.append(row)
        for item in resolved.values():
            mentions.append(
                {
                    "member": item.member_id,
                    "span": self.span(item.span, message),
                    "type": item.proposed_type,
                    "literal": self.endpoint(item.literal),
                    **self.identity(item, index),
                }
            )
        return mentions

    def identity(self, item: EntityProposal, index: int) -> dict:
        return {
            "reference": self.endpoint(item.reference),
            "identity": item.identity,
            "identity_evidence": [
                self.cite(ref, index) for ref in item.identity_evidence
            ],
        }

    def relationships(self, step: dict, msg: SourceMessage, index: int) -> list[dict]:
        proposals = {
            item.member_id: item
            for item in _rows(RelationshipProposal, step["relationship_proposals"])
        }
        relations = []
        for item in _rows(SourceRelationship, step["source_relationships"]):
            row = {
                "member": item.member_id,
                "subject": item.subject_member_id,
                "predicate": item.predicate,
                "object": self.endpoint(item.object),
                "span": self.span(item.span, msg),
                "qualifiers": [self.span(span, msg) for span in item.qualifiers],
                "interval": item.interval.model_dump(mode="json"),
                "polarity": item.polarity,
                "modality": item.modality,
                "basis": item.basis,
                "qualification": item.qualification,
                "corrects": item.corrects_member_id,
                "withdrawal": item.withdrawal,
                "attributed_to": item.attributed_to_member_id,
            }
            resolved = proposals.pop(item.member_id, None)
            if resolved is not None:
                row.update(self.assessment(resolved, index))
            relations.append(row)
        for item in proposals.values():
            relations.append(
                {
                    "member": item.member_id,
                    "predicate": item.predicate,
                    "span": self.span(item.span, msg),
                    "qualifiers": [self.span(span, msg) for span in item.qualifiers],
                    "interval": item.interval.model_dump(mode="json"),
                    "polarity": item.polarity,
                    "modality": item.modality,
                    "basis": item.basis,
                    "qualification": item.qualification,
                    **self.assessment(item, index),
                }
            )
        return relations

    def assessment(self, item: RelationshipProposal, index: int) -> dict:
        assessment = item.assessment
        row = {
            "resolved_endpoints": [
                self.endpoint(item.subject),
                self.endpoint(item.object),
            ],
            "disposition": item.disposition,
            "projected_status": assessment.projected_status,
            "prior_status": assessment.prior_status,
            "support": [self.cite(ref, index) for ref in assessment.supporting],
            "opposition": [self.cite(ref, index) for ref in assessment.opposing],
            "context": [self.cite(ref, index) for ref in assessment.contextual],
            "independent_support": assessment.independent_support,
            "independent_oppose": assessment.independent_oppose,
            "evidence": [self.cite(ref, index) for ref in item.evidence],
            "attachment_target": self.target(item.attachment_target),
            "correction_target": self.target(item.correction_target),
        }
        if item.inference:
            row["inference"] = {
                "rule": item.inference.rule,
                "evidence": [self.cite(ref, index) for ref in item.inference.evidence],
            }
        return row

    def proposition(self, item: PriorProposition, cutoff: int) -> dict:
        if item.scope != self.bundle.scope:
            return {"invalid_proposition": True}
        return {
            "version": self.version(item.version_id),
            "subject": self.entity(item.subject_id),
            "predicate": item.predicate,
            "object": self.endpoint(item.object),
            "polarity": item.polarity,
            "modality": item.modality,
            "interval": item.interval.model_dump(mode="json"),
            "belief": item.status,
            "lifecycle": item.lifecycle,
            "slot": item.slot,
            "evidence": [self.cite(ref, cutoff) for ref in item.evidence],
        }

    def admitted(self, step: dict, cutoff: int) -> list[dict]:
        effects = []
        for row in _array(step["admitted"]):
            disposition = row["disposition"]
            if disposition not in {"add", "attach_evidence", "correct"}:
                raise ValueError("Invalid saved graph effect")
            item = _typed(PriorProposition, row["proposition"])
            prior = row["predecessor"]
            effects.append(
                {
                    "action": disposition,
                    "claim": self.proposition(item, cutoff),
                    "replaces": self.proposition(
                        _typed(PriorProposition, prior), cutoff - 1
                    )
                    if prior
                    else None,
                }
            )
        return effects

    def dispute_records(self, reviews: dict) -> list[dict]:
        records = []
        for item in _array(reviews["records"]):
            opened = item["opened_at"]
            resolved = item["resolved_at"]
            maximum = len(self.bundle.deliveries)
            if (
                type(opened) is not int
                or not 1 <= opened <= maximum
                or (
                    resolved is not None
                    and (type(resolved) is not int or not opened <= resolved <= maximum)
                )
            ):
                raise ValueError("Invalid saved dispute cut")
            views = {}
            for label, cutoff in (("opening", opened), ("resolved", resolved)):
                if cutoff is None:
                    continue
                views[label] = [
                    {
                        "state": _text(row["status"]),
                        "prior": self.cite(
                            _typed(EvidenceReference, row["prior"]), cutoff
                        ),
                        "asserted": self.cite(
                            _typed(EvidenceReference, row["asserted"]), cutoff
                        ),
                    }
                    for row in _array(item["views"][label])
                ]
            records.append(
                {
                    "opened_at": f"S{opened}",
                    "resolved_at": f"S{resolved}" if resolved else None,
                    "views": views,
                }
            )
        return records

    def decision(self, raw: object, opening: int) -> dict:
        answer = _DECISION.validate_json(_json(raw), strict=True)

        def entity(value: EvidenceEntity | None):
            if value is None:
                return None
            return {
                "handle": value.handle,
                "name": value.name,
                "kind": value.kind,
                "key": value.key,
                "citations": [
                    self.decision_cite(item, opening)
                    for item in (*value.citations, *value.key_citations)
                ],
            }

        def fact(value: EvidenceFact) -> dict:
            if value.evidence_kind != "admitted":
                return {"invalid_proposition": True}
            return {
                "subject": value.subject,
                "predicate": value.predicate,
                "object": {"kind": value.value.kind, "value": value.value.value},
                "polarity": value.polarity,
                "modality": value.modality,
                "basis": value.basis,
                "belief": value.belief,
                "view": value.view,
                "interval": {
                    "kind": value.interval.precision,
                    "start": value.interval.start,
                    "end": value.interval.end,
                },
                "citations": [
                    self.decision_cite(item, opening) for item in value.citations
                ],
            }

        findings = []
        for item in answer.findings:
            clause = item.incoming
            findings.append(
                {
                    "disposition": item.disposition,
                    "incoming": {
                        "subject": clause.subject,
                        "subject_key": clause.subject_key,
                        "predicate": clause.predicate,
                        "object": clause.target,
                        "object_key": clause.target_key,
                        "polarity": clause.polarity,
                        "modality": clause.modality,
                        "basis": clause.basis,
                        "citation": self.decision_cite(
                            clause.citation, opening + 1, trigger=True
                        ),
                    },
                    "subject": entity(item.established_subject),
                    "target": entity(item.established_target),
                    "premises": [fact(value) for value in item.premises],
                    "independent_origins": item.independent_origins,
                }
            )
        result = {
            "recommendation": answer.recommendation,
            "findings": findings,
            "held_actions": answer.held_actions,
            "limits": answer.limits,
            "next_checks": [fact(value) for value in answer.next_checks],
            "background": [fact(value) for value in answer.background],
            "cited_entities": [entity(value) for value in answer.cited_entities],
        }
        return json.loads(
            json.dumps(
                result, ensure_ascii=False, default=lambda value: value.isoformat()
            )
        )


def _trace(bundle: RuntimeBundle, projection: _Projection, value: dict) -> list[dict]:
    trace = _array(value["trace"])
    if len(trace) != len(bundle.deliveries) or value["input_sha256"] != _receipt_digest(
        bundle.deliveries
    ):
        raise ValueError("Saved mainline does not match the authorized world history")
    output = []
    for index, (delivery, step) in enumerate(
        zip(bundle.deliveries, trace, strict=True), 1
    ):
        message = delivery.message
        if (
            step["delivery"] != delivery.locator
            or type(step["cursor"]) is not int
            or step["cursor"] != index
            or _typed(SourceReference, step["source"])
            != SourceReference.from_message(message)
        ):
            raise ValueError(
                f"Saved delivery {index} does not match the authorized source receipt"
            )
        outcome = step["outcome"]
        if outcome not in _OUTCOMES:
            raise ValueError(f"Saved delivery {index} has an invalid outcome")
        output.append(
            {
                "source": f"S{index}",
                "outcome": outcome,
                "mentions": projection.mentions(step, message, index),
                "relations": projection.relationships(step, message, index),
                "admitted": projection.admitted(step, index),
            }
        )
    return output


def _case_rows(bundle: RuntimeBundle, row: dict) -> tuple[JudgeCase, ...]:
    opening = len(opening_deliveries(bundle))
    total = len(bundle.deliveries)
    if row["scope"] != bundle.scope or row["opening_prefix_sha256"] != _receipt_digest(
        bundle.deliveries[:opening]
    ):
        raise ValueError("Saved opening does not match the authorized scope or cutoff")
    projection = _Projection(bundle)
    main = row["mainline"]
    trace = _trace(bundle, projection, main)
    opening_packets = projection.evidence(opening)
    full_evidence = projection.evidence(total)
    decisions = row["decision"]["arms"]["replay"]["answer"]
    source_and_mentions = [
        {key: step[key] for key in ("source", "outcome", "mentions")}
        for step in trace[:opening]
    ]
    opening_trace = [
        {key: step[key] for key in ("source", "outcome", "mentions", "relations")}
        for step in trace[:opening]
    ]
    results = {
        "material_coverage": (opening_packets, {"opening": opening_trace}),
        "identity_resolution": (opening_packets, {"opening": source_and_mentions}),
        "relationship_semantics": (opening_packets, {"opening": opening_trace}),
        "temporal_commitments": (opening_packets, {"opening": opening_trace}),
        "citation_faithfulness": (opening_packets, {"opening": opening_trace}),
        "contradiction_uncertainty": (
            full_evidence,
            {
                "assessment": "endpoint_review_after_mainline",
                "opening": opening_trace,
                "incident": trace[opening:],
                "disputes": projection.dispute_records(main["review_reads"]),
            },
        ),
        "incremental_updates": (
            full_evidence,
            {
                "assessment": "endpoint_review_after_mainline",
                "opening_admissions": [
                    step["admitted"] for step in trace[:opening] if step["admitted"]
                ],
                "incident": trace[opening:],
                "current": [
                    projection.proposition(item, total)
                    for item in _rows(PriorProposition, main["current_propositions"])
                ],
                "retired": [
                    projection.proposition(item, total)
                    for item in _rows(PriorProposition, main["retired_propositions"])
                ],
            },
        ),
        "incident_decision": (
            projection.evidence(opening + 1),
            {
                "question": bundle.request.question,
                "trigger": f"S{opening + 1}",
                "answer": projection.decision(decisions, opening),
            },
        ),
    }
    return tuple(
        JudgeCase(
            f"{bundle.world}/{bundle.language}/{dimension}",
            dimension,
            bundle.language,
            *results[dimension],
            test_id=f"{bundle.world}/{bundle.language}",
        )
        for dimension in DIMENSIONS
    )


def world_cases(report: dict, bundle_root: Path) -> tuple[JudgeCase, ...]:
    """Verify the saved candidate and build all dimension packets before transport."""
    try:
        if (
            type(report["report_version"]) is not int
            or report["report_version"] != 1
            or report["mode"] != "all"
            or report["split"] != "development"
        ):
            raise ValueError("Use a saved development world report from the all mode")
        digest = sha256((bundle_root / "manifest.json").read_bytes()).hexdigest()
        if digest != report["identity"]["runtime_catalog_sha256"]:
            raise ValueError("The report's public catalog digest does not match")
        seen: set[tuple[str, str]] = set()
        cases = []
        for row in _array(report["realizations"]):
            key = _text(row["world"]), _text(row["language"])
            if key in seen:
                raise ValueError("Saved world report contains a duplicate realization")
            bundle = load_runtime(bundle_root, *key)
            cases.extend(_case_rows(bundle, row))
            seen.add(key)
        if not cases:
            raise ValueError("Saved world report contains no realizations")
        return tuple(cases)
    except (KeyError, TypeError) as exc:
        raise ValueError("Malformed saved world candidate report") from exc
