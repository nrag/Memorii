"""Compare learned world state and traces with independently authored expectations."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EffectiveInterval,
    EntityReference,
    EvidenceReference,
    PriorProposition,
    ScalarValue,
    SourceMessage,
    SourceRelationship,
    SourceSpan,
)

if TYPE_CHECKING:
    from .catalog import Delivery, RuntimeBundle
    from .replay import ReplayGraph, ReplayRun, ReplayStep

SourceKey = tuple[str, str]
Value = tuple[str, str | bool | int | date]
Signature = tuple[str, str, Value, str]
if TYPE_CHECKING:
    Candidate = tuple[int, ReplayStep, SourceRelationship]


def name_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def literal_key(key: str, text: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])", text) is not None


def source_key(value: SourceMessage | EvidenceReference) -> SourceKey:
    return value.source_id, value.revision


def exact_span(span: SourceSpan, message: SourceMessage) -> bool:
    return message.text[span.start : span.end] == span.quote


def opening_deliveries(bundle: RuntimeBundle) -> tuple[Delivery, ...]:
    opening = bundle.deliveries[: bundle.opening_count]
    if (
        not opening
        or bundle.opening_count >= len(bundle.deliveries)
        or bundle.deliveries[bundle.opening_count].locator != bundle.request.trigger_delivery
    ):
        raise ValueError("Opening replay must end immediately before the authorized incident")
    return opening


def authorized_ledger(
    deliveries: tuple[Delivery, ...], *, scope: str, language: str, cutoff: datetime
) -> dict[SourceKey, SourceMessage]:
    ledger: dict[SourceKey, SourceMessage] = {}
    for row in deliveries:
        message = row.message
        if (
            message.scope != scope
            or message.language != language
            or message.observed_at > cutoff
            or sha256(message.text.encode()).hexdigest() != message.digest
            or source_key(message) in ledger
        ):
            raise ValueError("Opening projection encountered an invalid source envelope")
        ledger[source_key(message)] = message
    originals = {
        (row.source_id, row.origin)
        for row in ledger.values()
        if row.origin is not None and row.source_id == row.origin.occurrence_id
    }
    if any(
        row.origin is not None and (row.origin.occurrence_id, row.origin) not in originals for row in ledger.values()
    ):
        raise ValueError("Opening projection contains a copy whose original is outside the authorized cursor")
    return ledger


def bound_evidence(
    ref: EvidenceReference,
    ledger: dict[SourceKey, SourceMessage],
    *,
    cutoff: datetime | None = None,
) -> SourceMessage | None:
    message = ledger.get(source_key(ref))
    if (
        message is None
        or ref.span is None
        or not exact_span(ref.span, message)
        or (ref.scope, ref.digest, ref.source_class, ref.actor_id, ref.origin)
        != (
            message.scope,
            message.digest,
            message.source_class,
            message.actor_id,
            message.origin,
        )
        or cutoff is not None
        and message.observed_at > cutoff
    ):
        return None
    return message


@dataclass(frozen=True)
class ExpectedCitation:
    message: SourceMessage
    span: SourceSpan
    upstream: SourceMessage | None

    def accepts(self, ref: EvidenceReference) -> bool:
        return (
            source_key(ref) == source_key(self.message)
            and ref.span is not None
            and self.span.start <= ref.span.start < ref.span.end <= self.span.end
            and (self.upstream is None or ref.origin == self.upstream.origin)
        )


@dataclass(frozen=True)
class ClaimInterval:
    precision: Literal["unknown", "timestamp", "calendar_day"]
    start: date | datetime | None = None
    end: date | datetime | None = None

    @classmethod
    def from_interval(cls, value: EffectiveInterval) -> ClaimInterval:
        return cls(value.precision, value.start, value.end)


def expected_citations(
    citations: list[dict], source_rows: dict[str, SourceMessage], language: str
) -> tuple[ExpectedCitation, ...]:
    selected = []
    for citation in citations:
        message = source_rows.get(citation["source"])
        if message is None:
            continue
        upstream = None
        if message.origin is not None and message.origin.occurrence_id != message.source_id:
            upstream = next(
                (row for row in source_rows.values() if row.source_id == message.origin.occurrence_id),
                None,
            )
            if upstream is None or upstream.origin != message.origin:
                raise ValueError("A reference copy lacks independent upstream attestation")
        span_data = citation["span"]
        span = (
            SourceSpan(start=0, end=len(message.text), quote=message.text)
            if span_data == "whole_message"
            else SourceSpan.model_validate(span_data[language])
        )
        if not exact_span(span, message):
            raise ValueError("Reference evidence does not match the pinned source bytes")
        selected.append(ExpectedCitation(message, span, upstream))
    return tuple(selected)


def expected_sources(graph: dict, deliveries: tuple[Delivery, ...], language: str) -> dict[str, SourceMessage]:
    authored = {row.locator: row.message for row in deliveries}
    sources = {}
    for key, selector in graph["sources"].items():
        message = authored.get(selector["delivery"])
        if message is None:
            continue
        if message.digest != selector["sha256"][language]:
            raise ValueError("Reference source selector has a stale digest")
        sources[key] = message
    return sources


def assert_run_history(run: ReplayRun, expected: tuple[Delivery, ...]) -> None:
    if tuple(step.message for step in run.steps) != tuple(row.message for row in expected):
        raise ValueError("Replay history differs from the authorized ordered prefix")


def _entity_kind(value: str | None) -> str | None:
    if value is None:
        return None
    return {"action": "work_occurrence", "event": "work_occurrence"}.get(name_key(value), name_key(value))


def _claim_value(value: dict) -> Value:
    if "entity" in value:
        return "entity", value["entity"]
    kind, item = value["type"], value["value"]
    if kind == "date":
        return "date", date.fromisoformat(item)
    if kind == "text":
        return "text", name_key(item)
    return kind, item


def endpoint_value(endpoint: EntityReference | ScalarValue, aliases: dict[str, str]) -> Value:
    if isinstance(endpoint, EntityReference):
        return "entity", aliases.get(endpoint.entity_id, endpoint.entity_id)
    if isinstance(endpoint.value, date):
        return "date", endpoint.value
    return "text", name_key(endpoint.value)


def signature(subject: str, predicate: str, value: Value, polarity: str) -> Signature:
    # This inverse is declared by the trial pack for the same lead slot.
    if predicate == "has_lead" and value[0] == "entity" and isinstance(value[1], str):
        return value[1], "leads", ("entity", subject), polarity
    return subject, predicate, value, polarity


def _expected_signature(claim: dict) -> Signature:
    return signature(
        claim["subject"],
        claim["predicate"],
        _claim_value(claim["object"]),
        claim["polarity"],
    )


def _proposition_signature(item: PriorProposition, aliases: dict[str, str]) -> Signature:
    return signature(
        aliases.get(item.subject_id, item.subject_id),
        item.predicate,
        endpoint_value(item.object, aliases),
        item.polarity,
    )


def claim_interval(claim: dict, sources: dict[str, SourceMessage]) -> ClaimInterval | None:
    interval = claim["effective_time"]
    if interval["kind"] == "unknown":
        return ClaimInterval("unknown")
    if interval["kind"] == "calendar_day":
        return ClaimInterval.from_interval(EffectiveInterval.calendar_day(date.fromisoformat(interval["day"])))
    start = sources.get(interval["from_source"])
    end_key = interval.get("until_source")
    end = sources.get(end_key) if end_key else None
    if start is None or end_key and end is None:
        return None
    # Equal-time ordered receipts can establish a historical knowledge change.
    return ClaimInterval("timestamp", start.observed_at, end.observed_at if end else None)


def _align_entities(
    expected: list[dict],
    graph: ReplayGraph,
    source_rows: dict[str, SourceMessage],
    language: str,
    ledger: dict[SourceKey, SourceMessage],
) -> tuple[dict[str, str], list[dict]]:
    candidates: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for entity in expected:
        cite = expected_citations(entity["evidence"], source_rows, language)
        key = entity.get("external_key")
        key_cites = expected_citations(key["evidence"], source_rows, language) if key else ()
        for record in graph.entities:
            valid_refs = [record.evidence] if bound_evidence(record.evidence, ledger) else []
            same_name = name_key(record.name) == name_key(entity["name"])
            name_support = any(item.accepts(ref) for item in cite for ref in valid_refs)
            key_support = bool(
                key
                and record.distinguishing_key == key["value"]
                and bound_evidence(record.key_evidence, ledger)
                and any(
                    item.accepts(record.key_evidence) and literal_key(key["value"], item.span.quote)
                    for item in key_cites
                )
            )
            if key_support or same_name and name_support:
                candidates[entity["id"]].append(
                    (
                        record.entity_id,
                        {
                            "name_match": same_name,
                            "type_match": _entity_kind(record.proposed_type) == _entity_kind(entity["kind"]),
                            "identity_evidence_match": name_support,
                            "external_key_match": key_support if key else None,
                        },
                    )
                )
    multiplicity = Counter(actual for options in candidates.values() for actual, _ in options)
    aliases = {}
    rows = []
    for entity in expected:
        expected_id = entity["id"]
        options = candidates[expected_id]
        if len(options) == 1 and multiplicity[options[0][0]] == 1:
            actual, details = options[0]
            aliases[actual] = expected_id
            rows.append({"id": expected_id, "outcome": "aligned", "actual": actual, **details})
        else:
            rows.append(
                {
                    "id": expected_id,
                    "outcome": "ambiguous" if options else "missing",
                    "actual_candidates": [candidate for candidate, _ in options],
                }
            )
    return aliases, rows


def _origin(ref: EvidenceReference) -> tuple[str, ...]:
    if ref.origin is None:
        return ref.scope, ref.source_id, ref.revision
    return ref.scope, ref.origin.origin_id, ref.origin.occurrence_id


def _evidence_score(
    actual: tuple[EvidenceReference, ...],
    expected: tuple[ExpectedCitation, ...],
    ledger: dict[SourceKey, SourceMessage],
    *,
    cutoff: datetime | None = None,
) -> dict:
    valid = [ref for ref in actual if bound_evidence(ref, ledger, cutoff=cutoff)]
    missing = [item for item in expected if item.upstream is None and not any(item.accepts(ref) for ref in valid)]
    unexpected = [ref for ref in valid if not any(item.accepts(ref) for item in expected)]
    expected_origins = {
        (
            item.message.scope,
            item.message.origin.origin_id,
            item.message.origin.occurrence_id,
        )
        if item.message.origin
        else (item.message.scope, item.message.source_id, item.message.revision)
        for item in expected
    }
    support = [_origin(ref) for ref in valid if ref.stance == "supporting"]
    actual_origins = set(support)
    return {
        "matched_citations": sum(any(item.accepts(ref) for ref in valid) for item in expected),
        "missing_sources": [item.message.source_id for item in missing],
        "unexpected_sources": [ref.source_id for ref in unexpected],
        "invalid_citations": [ref.evidence_id for ref in actual if ref not in valid],
        "duplicate_citations": len(actual) - len({(source_key(ref), ref.span, ref.stance) for ref in actual}),
        "independent_support": len(actual_origins),
        "repeated_support_origins": len(support) - len(actual_origins),
        "expected_independent_support": len(expected_origins),
        "independent_support_match": actual_origins == expected_origins,
    }


def _key_aliases(entities: list[dict]) -> dict[str, str]:
    keys = Counter(item["external_key"]["value"] for item in entities if "external_key" in item)
    return {
        item["external_key"]["value"]: item["id"]
        for item in entities
        if "external_key" in item and keys[item["external_key"]["value"]] == 1
    }


def _candidates(steps: tuple[ReplayStep, ...], entities: list[dict]) -> dict[Signature, list[Candidate]]:
    candidates = defaultdict(list)
    keys = _key_aliases(entities)
    names = defaultdict(list)
    for entity in entities:
        names[name_key(entity["name"])].append(entity["id"])
    for cursor, step in enumerate(steps, 1):
        if step.source is None or step.source.message != step.message:
            continue
        current_ids = {}
        typed_literals = {}
        for member in step.source.entities:
            if not exact_span(member.span, step.message):
                continue
            if member.literal is not None:
                typed_literals[member.member_id] = endpoint_value(member.literal, {})
            key = member.distinguishing_key
            same_name = names[name_key(member.span.quote)]
            if key in keys and literal_key(key, step.message.text):
                current_ids[member.member_id] = keys[key]
            elif key is None and len(same_name) == 1:
                current_ids[member.member_id] = same_name[0]
        for relation in step.source.relationships:
            subject = current_ids.get(relation.subject_member_id)
            if subject is None or not exact_span(relation.span, step.message):
                continue
            if isinstance(relation.object, ScalarValue):
                value = endpoint_value(relation.object, {})
            elif relation.object in typed_literals:
                value = typed_literals[relation.object]
            elif relation.object in current_ids:
                value = "entity", current_ids[relation.object]
            else:
                continue
            candidates[signature(subject, relation.predicate, value, relation.polarity)].append(
                (cursor, step, relation)
            )
    return candidates


def _claim_score(
    claim: dict,
    actual: list[PriorProposition],
    candidates: list[Candidate],
    expected: tuple[ExpectedCitation, ...],
    sources: dict[str, SourceMessage],
    ledger: dict[SourceKey, SourceMessage],
    cutoff: datetime,
    effective_at: datetime,
) -> dict:
    expected_interval = claim_interval(claim, sources)
    targets = []
    for item in actual:
        active = item.applicable(cutoff) and _in_effect(item, effective_at)
        matching_view = claim["state"] == "current" and active or claim["state"] == "historical" and not active
        evidence = _evidence_score(item.evidence, expected, ledger, cutoff=cutoff)
        predicates = {
            "view_match": matching_view,
            "modality_match": item.modality == claim["modality"],
            "belief_match": item.status == claim["belief"],
            "effective_time_match": ClaimInterval.from_interval(item.interval) == expected_interval,
            "basis_match": bool(item.evidence)
            and any(
                ref.basis == {"derived": "inferred", "reported": "attributed"}.get(claim["basis"], claim["basis"])
                for ref in item.evidence
            ),
        }
        targets.append(
            {
                "version": item.version_id,
                "lifecycle": item.lifecycle,
                **predicates,
                "evidence": evidence,
                "exact": all(predicates.values())
                and not any(
                    evidence[key]
                    for key in (
                        "missing_sources",
                        "unexpected_sources",
                        "invalid_citations",
                        "duplicate_citations",
                        "repeated_support_origins",
                    )
                )
                and evidence["independent_support_match"],
            }
        )
    proposals = []
    for cursor, step, relation in candidates:
        citation = any(
            source_key(step.message) == source_key(item.message)
            and item.span.start <= relation.span.start < relation.span.end <= item.span.end
            for item in expected
        )
        proposals.append(
            {
                "cursor": cursor,
                "source": step.message.source_id,
                "member": relation.member_id,
                "qualification": relation.qualification,
                "reason": relation.reason,
                "citation_match": citation,
                "modality_match": relation.modality == claim["modality"],
                "basis_match": relation.basis
                == {"derived": "inferred", "reported": "attributed"}.get(claim["basis"], claim["basis"]),
                "effective_time_match": ClaimInterval.from_interval(relation.interval) == expected_interval,
                "assessments": [
                    {
                        "disposition": item.disposition,
                        "belief": item.assessment.projected_status,
                        "independent_support": item.assessment.independent_support,
                        "independent_oppose": item.assessment.independent_oppose,
                        "attachment_target": item.attachment_target.model_dump(mode="json")
                        if item.attachment_target
                        else None,
                        "correction_target": item.correction_target.model_dump(mode="json")
                        if item.correction_target
                        else None,
                    }
                    for item in step.result.relationships
                    if item.member_id == relation.member_id
                ],
            }
        )
    grounded = [row for row in proposals if row["citation_match"] and row["modality_match"] and row["basis_match"]]
    return {
        "id": claim["id"],
        "trial": claim["trial"],
        "view": claim["state"],
        "grounded_candidate": bool(grounded),
        "qualified_candidate": any(
            row["qualification"] == "qualified" and row["effective_time_match"] for row in grounded
        ),
        "admitted_semantic_match": bool(targets),
        "admitted_exact_match": any(row["exact"] for row in targets),
        "unexpected_admission": bool(targets) and claim["trial"] != "eligible",
        "admitted_retained_support": any(
            row["evidence"]["matched_citations"] and not row["evidence"]["invalid_citations"] for row in targets
        ),
        "proposals": proposals,
        "admissions": targets,
    }


def _in_effect(proposition: PriorProposition, effective_at: datetime) -> bool:
    interval = proposition.interval
    if interval.precision != "timestamp":
        return True  # Calendar-day work remains a fact about that occurrence.
    return (
        isinstance(interval.start, datetime)
        and interval.start <= effective_at
        and (interval.end is None or effective_at < interval.end)
    )


def _withheld_violations(
    withheld: list[dict],
    graph: ReplayGraph,
    aliases: dict[str, str],
    key_aliases: dict[str, str],
    cutoff: datetime,
) -> list[dict]:
    hits = []
    for item in withheld:
        if item["kind"] == "external_key":
            for entity in graph.entities:
                if entity.distinguishing_key == item["key"] and (
                    aliases.get(entity.entity_id, key_aliases.get(item["key"], item["entity"])) == item["entity"]
                ):
                    hits.append({"expected": item, "entity": entity.entity_id})
            continue
        pattern = item["match"]
        for proposition in (*graph.propositions, *graph.history):
            subject, predicate, value, polarity = _proposition_signature(proposition, aliases)
            state = "current" if proposition.applicable(cutoff) and _in_effect(proposition, cutoff) else "historical"
            if (
                predicate == pattern["predicate"]
                and polarity == pattern["polarity"]
                and state == pattern["state"]
                and ("subject" not in pattern or subject == pattern["subject"])
                and ("object" not in pattern or value == _claim_value(pattern["object"]))
                and ("belief" not in pattern or proposition.status == pattern["belief"])
            ):
                hits.append({"expected": item, "version": proposition.version_id})
    return hits


def _timing(first: int | None, expected: int) -> str:
    if first is None:
        return "missed"
    if first < expected:
        return "premature"
    return "on_time" if first == expected else "late"


def score_opening(
    expected_graph: dict,
    runtime_bundle: RuntimeBundle,
    run: ReplayRun,
    *,
    checkpoint: dict | None = None,
) -> dict:
    """Score exact evidence at an opening or labeled mainline knowledge cut."""
    opening = opening_deliveries(runtime_bundle)
    trigger = runtime_bundle.deliveries[runtime_bundle.opening_count].message
    cutoff, effective_at = trigger.observed_at, trigger.observed_at
    deliveries = opening
    carryover = False
    if checkpoint is not None:
        positions = {row.locator: index for index, row in enumerate(runtime_bundle.deliveries, 1)}
        cursor = positions[checkpoint["through_delivery"]]
        deliveries = runtime_bundle.deliveries[:cursor]
        cutoff = datetime.fromisoformat(checkpoint["observed_at"])
        effective_at = datetime.fromisoformat(checkpoint["effective_at"])
        carryover = cursor > runtime_bundle.opening_count
    assert_run_history(run, deliveries)
    if (
        run.graph.scope != runtime_bundle.scope
        or run.graph.cursor != len(deliveries)
        or tuple(row.message for row in run.graph.deliveries) != tuple(row.message for row in deliveries)
    ):
        raise ValueError("Replay graph does not match the scored knowledge cut")
    ledger = authorized_ledger(
        deliveries,
        scope=runtime_bundle.scope,
        language=runtime_bundle.language,
        cutoff=cutoff,
    )
    sources = expected_sources(expected_graph, deliveries, runtime_bundle.language)
    if (
        expected_graph["scope"] != runtime_bundle.scope
        or expected_graph["checkpoint"]["through_delivery"] != opening[-1].locator
        or checkpoint is None
        and len(sources) != len(expected_graph["sources"])
        or expected_graph["checkpoint"]["before_delivery"] != runtime_bundle.request.trigger_delivery
    ):
        raise ValueError("Opening expectations belong to a different scope or cursor")
    aliases, identity = _align_entities(expected_graph["entities"], run.graph, sources, runtime_bundle.language, ledger)
    actual = defaultdict(list)
    for proposition in (*run.graph.propositions, *run.graph.history):
        actual[_proposition_signature(proposition, aliases)].append(proposition)
    candidates = _candidates(run.steps, expected_graph["entities"])
    selected = set(checkpoint["claim_ids"]) if checkpoint else None
    admission_cursors = defaultdict(list)
    for cursor, step in enumerate(run.steps, 1):
        for item in step.admitted:
            admission_cursors[_proposition_signature(item.proposition, aliases)].append(cursor)
    cursors = {source_key(item.message): index for index, item in enumerate(deliveries, 1)}
    claims = []
    for claim in expected_graph["claims"]:
        if selected is not None and claim["id"] not in selected:
            continue
        key = _expected_signature(claim)
        cites = expected_citations(claim["evidence"], sources, runtime_bundle.language)
        row = _claim_score(
            claim,
            actual[key],
            candidates[key],
            cites,
            sources,
            ledger,
            cutoff,
            effective_at,
        )
        if claim["trial"] in {"eligible", "qualification_only"} and cites:
            first_expected = min(cursors[source_key(item.message)] for item in cites)
            first_proposal = min(
                (
                    item["cursor"]
                    for item in row["proposals"]
                    if item["qualification"] == "qualified" and item["modality_match"] and item["basis_match"]
                ),
                default=None,
            )
            first_admission = min(admission_cursors[key], default=None)
            row["timing"] = {
                "first_labeled_source_cursor": first_expected,
                "first_qualified_cursor": first_proposal,
                "first_admitted_cursor": first_admission,
                "qualification": _timing(first_proposal, first_expected),
                "admission": _timing(first_admission, first_expected)
                if claim["trial"] == "eligible"
                else "requires_review",
            }
        claims.append(row)
    known_signatures = {_expected_signature(claim) for claim in expected_graph["claims"]}
    tracked_entities = set(aliases.values())
    tracked_predicates = {item[1] for item in known_signatures}
    extras = [
        row.version_id
        for target, rows in actual.items()
        for row in rows
        if checkpoint is None
        and target not in known_signatures
        and target[1] in tracked_predicates
        and row.applicable(cutoff)
        and _in_effect(row, effective_at)
        and (target[0] in tracked_entities or target[2][0] == "entity" and target[2][1] in tracked_entities)
    ]
    invalid = [
        ref.evidence_id
        for refs in (
            [(entity.evidence, entity.key_evidence) for entity in run.graph.entities]
            + [row.evidence for rows in actual.values() for row in rows]
        )
        for ref in refs
        if bound_evidence(ref, ledger) is None
    ]
    violations = (
        _withheld_violations(
            expected_graph["withheld"],
            run.graph,
            aliases,
            _key_aliases(expected_graph["entities"]),
            effective_at,
        )
        if checkpoint is None
        else []
    )
    return {
        "knowledge_cursor": len(deliveries),
        "knowledge_cutoff": cutoff.isoformat(),
        "effective_at": effective_at.isoformat(),
        "reference": "opening_carryover" if carryover else "opening_slice",
        "opening_negatives_and_extras_graded": checkpoint is None,
        "identity": identity,
        "claims": claims,
        "tracked_unexpected_versions": extras,
        "withheld_violations": violations,
        "invalid_evidence": invalid,
        "timing_reference": "first visible labeled source for eligible or qualification-only trial claims",
        "summary": {
            "entities": dict(Counter(row["outcome"] for row in identity)),
            "claims": {
                trial: {
                    "expected": sum(row["trial"] == trial for row in claims),
                    **{
                        key: sum(bool(row[key]) for row in claims if row["trial"] == trial)
                        for key in (
                            "grounded_candidate",
                            "qualified_candidate",
                            "admitted_semantic_match",
                            "admitted_exact_match",
                            "unexpected_admission",
                        )
                    },
                }
                for trial in ("eligible", "qualification_only", "gap", "context_only")
            },
        },
    }


def score_checkpoint(
    expected_graph: dict,
    runtime_bundle: RuntimeBundle,
    run: ReplayRun,
    checkpoint: dict,
) -> dict:
    return score_opening(expected_graph, runtime_bundle, run, checkpoint=checkpoint)
