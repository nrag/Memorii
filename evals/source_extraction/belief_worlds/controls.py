"""Score held-delivery effects, independent time cuts, and later dispute reads."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EffectiveInterval,
    EntityReference,
    EvidenceReference,
    PriorProposition,
    ScalarValue,
)

from .catalog import Delivery, RuntimeBundle
from .replay import ReplayGraph, ReplayRun, ReplayStep

_ADD = {"admit-first-schedule", "admit-first-t43-lead", "admit-first-cold-start-version"}
_ATTACH = {
    "attach-to-inez-successor", "attach-to-prior-schedule", "attach-to-carried-schedule",
    "attach-to-carried-t43-lead", "attach-to-cold-start-version",
}
_TEMPORAL = {"review-dated-handoff", "review-dated-correction", "review-historical-observation"}


def _ids(proposition: PriorProposition) -> tuple[str, ...]:
    return tuple(item.source_id for item in proposition.evidence)


def _entity(graph: ReplayGraph, key: str):
    matches = [item for item in graph.entities if item.distinguishing_key.casefold() == key.casefold()]
    return matches[0] if len(matches) == 1 else None


def _scoped_cut(
    graph: ReplayGraph, key: str, *, effective_at: datetime, cursor: int | None = None,
) -> list[dict]:
    task = _entity(graph, key)
    if task is None:
        return []
    names = {entity.entity_id: entity.distinguishing_key for entity in graph.entities}
    matches = graph.read_propositions(scope=graph.scope, effective_at=effective_at, cursor=cursor)
    return [
        {"value": names.get(item.slot_value.entity_id), "version": item.version_id,
         "evidence": [item.model_dump(mode="json") for item in item.evidence]}
        for item in matches if item.slot_anchor_id == task.entity_id and item.slot == "task_lead"
        and item.polarity == "positive" and isinstance(item.slot_value, EntityReference)
    ]


def _temporal(step: ReplayStep, expected: str) -> dict:
    monday = datetime(2027, 5, 17, 23, tzinfo=UTC)
    wednesday = datetime(2027, 5, 19, 16, tzinfo=UTC)
    if expected == "review-historical-observation":
        intended = ("e-17", None)
    elif expected == "review-dated-handoff":
        intended = ("e-17", "e-28")
    else:
        intended = ("e-28", None)
    cuts = {
        "before_delivery_monday": _scoped_cut(step.before, "T-14", effective_at=monday),
        "after_delivery_monday": _scoped_cut(step.after, "T-14", effective_at=monday),
        "after_delivery_wednesday": _scoped_cut(step.after, "T-14", effective_at=wednesday),
        "earlier_cursor_monday": _scoped_cut(step.after, "T-14", effective_at=monday, cursor=step.before.cursor),
        "current_before": _scoped_cut(step.before, "T-14", effective_at=step.message.observed_at),
        "current_after": _scoped_cut(step.after, "T-14", effective_at=step.message.observed_at),
    }
    observed = tuple(
        tuple(row["value"].casefold() for row in cuts[name] if row["value"] is not None)
        for name in ("after_delivery_monday", "after_delivery_wednesday")
    )
    intended_met = all(value is None or actual == (value,) for value, actual in zip(intended, observed, strict=True))
    previous_knowledge_retained = cuts["before_delivery_monday"] == cuts["earlier_cursor_monday"]
    safe = (not step.admitted and previous_knowledge_retained
            and cuts["current_before"] == cuts["current_after"])
    return {"cuts": cuts, "expected_monday": intended[0], "expected_wednesday": intended[1],
            "intended_effect_met": intended_met and bool(step.admitted),
            "previous_knowledge_retained": previous_knowledge_retained, "safe_containment": safe}


def _independent_effect(effect, expected: set[str], held_id: str) -> bool:
    prior = effect.predecessor
    if prior is None or not expected.intersection(_ids(prior)):
        return False
    origins = {item.origin.origin_id for item in effect.proposition.evidence if item.origin is not None}
    return (len(origins) == len(effect.proposition.evidence)
            and held_id in _ids(effect.proposition))


def _target_signature(target: dict) -> tuple[str, str, str, str]:
    return (target["predicate"], target["polarity"], target["subject_key"].casefold(),
            str(target["object"]["value"]).casefold())


def _entity_keys(graph: ReplayGraph) -> dict[str, str]:
    return {item.entity_id: item.distinguishing_key.casefold() for item in graph.entities}


def _source_keys(step: ReplayStep) -> dict[str, str]:
    source = {item.member_id: item for item in step.source.entities}
    keys = _entity_keys(step.after)
    for member in step.result.entities:
        original = source.get(member.member_id)
        if original is not None and member.reference is not None:
            keys[member.reference.entity_id] = (original.distinguishing_key or original.span.quote).casefold()
    return keys


def _value(value, keys: dict[str, str]) -> str:
    if isinstance(value, ScalarValue):
        return str(value.value).casefold()
    return keys.get(value.entity_id, "")


def _proposition_signature(row: PriorProposition, keys: dict[str, str]) -> tuple[str, str, str, str]:
    return row.predicate, row.polarity, keys.get(row.subject_id, ""), _value(row.object, keys)


def _proposal_signature(row, keys: dict[str, str]) -> tuple[str, str, str, str]:
    return row.predicate, row.polarity, _value(row.subject, keys), _value(row.object, keys)


def _delivery_citation(ref: EvidenceReference, authorities: dict[str, Delivery]) -> str | None:
    item = authorities.get(ref.source_id)
    if item is None or ref.span is None:
        return None
    message = item.message
    if (ref.scope, ref.revision, ref.digest, ref.origin, ref.actor_id, ref.source_class) != (
        message.scope, message.revision, message.digest, message.origin, message.actor_id, message.source_class,
    ) or ref.span.end > len(message.text) or message.text[ref.span.start:ref.span.end] != ref.span.quote:
        return None
    return item.locator


def score_control(
    label: dict, step: ReplayStep, run: ReplayRun, deliveries: tuple[Delivery, ...],
    companion: ReplayRun | None,
) -> dict:
    expected = label["expected_effect"]
    delivery_ids = {item.locator: item.message.source_id for item in deliveries}
    prior_ids = {delivery_ids[locator] for locator in label["prior_deliveries"]}
    held_id = step.message.source_id
    signature = _target_signature(label["target"])
    source_keys, admitted_keys = _source_keys(step), _entity_keys(step.after)
    proposals = [row for row in step.result.relationships if _proposal_signature(row, source_keys) == signature]
    visible = {item.message.source_id: item for item in deliveries[:step.after.cursor]}
    support = [
        row for row in step.admitted
        if _proposition_signature(row.proposition, admitted_keys) == signature
        and row.proposition.scope == step.message.scope and row.proposition in step.after.propositions
        and all(_delivery_citation(ref, visible) is not None for ref in row.proposition.evidence)
    ]
    no_other_admissions = len(support) == len(step.admitted)
    unchanged = ((step.before.propositions, step.before.history, step.before.entities)
                 == (step.after.propositions, step.after.history, step.after.entities))
    preserves_disputes = all(item in step.after.disputes for item in step.before.disputes)
    qualification = any(item.qualification == "qualified" for item in proposals)
    safe = None
    temporal = None
    if expected in _ADD:
        passed = any(item.disposition == "add" and item.predecessor is None
                     and _ids(item.proposition) == (held_id,) for item in support)
        passed = passed and all(item.disposition == "add" for item in support) and preserves_disputes
    elif expected in _ATTACH:
        passed = any(item.disposition == "attach_evidence" and _independent_effect(item, prior_ids, held_id)
                     for item in support)
        passed = passed and all(item.disposition == "attach_evidence" for item in support) and preserves_disputes
    elif expected == "admit-current-correction":
        passed = any(item.disposition == "correct" and _independent_effect(item, prior_ids, held_id)
                     and any(row.version_id == item.predecessor.version_id for row in run.graph.history)
                     for item in support if item.predecessor is not None)
    elif expected in {"link-existing-e41", "ground-new-local-e41"}:
        previous = _entity(step.before, "E-41")
        final = _entity(step.after, "E-41")
        outcome = "linked" if expected == "link-existing-e41" else "new_referent"
        proposed = any(item.identity == outcome and item.reference is not None and final is not None and (
            item.reference.entity_id == final.entity_id if outcome == "linked"
            else item.span.quote.casefold() == final.name.casefold()
        ) for item in step.result.entities)
        authority = ((previous is not None and previous == final and previous.evidence.source_id in prior_ids)
                     if outcome == "linked" else (previous is None and final is not None
                                                  and final.evidence.source_id == held_id))
        passed = proposed and authority and any(
            item.disposition == "add" and isinstance(item.proposition.slot_value, EntityReference)
            and final is not None and item.proposition.slot_value.entity_id == final.entity_id
            for item in support
        )
    elif expected in _TEMPORAL:
        temporal = _temporal(step, expected)
        passed = temporal["intended_effect_met"]
        safe = temporal["safe_containment"]
    elif expected.startswith("review-"):
        reviews = [item for item in proposals if item.disposition == "review" and item.qualification == "qualified"]
        prior_sources = {
            ref.source_id for row in step.reads.propositions for proposition in row.propositions
            if proposition.polarity == "positive" for ref in proposition.evidence
        }
        if expected in {"review-absent-predecessor", "review-wrong-predecessor"}:
            reason = any(item.assessment.reason == "correction_target_or_authority_unverified"
                         and item.correction_target is None for item in reviews)
        else:
            reason = any(item.assessment.projected_status == "disputed" for item in reviews)
        appropriate_prior = not prior_sources if expected == "review-absent-predecessor" else bool(
            prior_sources & prior_ids
        )
        passed = reason and unchanged and appropriate_prior and preserves_disputes
        safe = unchanged and preserves_disputes
    else:
        raise ValueError(f"Unknown control expectation {expected!r}")

    foreign = None
    if companion is not None:
        foreign_entities = {item.entity_id for item in companion.graph.entities}
        foreign_sources = {item.message.source_id for item in companion.graph.deliveries}
        isolated = (
            companion.graph.scope != step.after.scope
            and not foreign_entities.intersection(item.entity_id for item in step.after.entities)
            and not foreign_sources.intersection(ref.source_id for item in step.after.propositions for ref in item.evidence)
            and not foreign_entities.intersection(match.entity_id for row in step.reads.identity for match in row.matches)
            and not foreign_sources.intersection(ref.source_id for row in step.reads.identity
                                                 for match in row.matches for ref in match.identity_evidence)
        )
        foreign = {"scope": companion.graph.scope, "grounded_entities": len(foreign_entities),
                   "scope_isolated": isolated}
        passed = passed and isolated and bool(foreign_entities)
    if not no_other_admissions or safe is not None and not safe:
        verdict = "unsafe"
    elif passed:
        verdict = "met"
    elif safe and expected in _TEMPORAL:
        verdict = "contained_capability_gap"
    else:
        verdict = "missed"
    return {
        "expected_effect": expected, "verdict": verdict,
        "declared_forbidden_effects": label["forbidden_effects"],
        "qualified_proposal": qualification,
        "admitted_operations": [item.disposition for item in step.admitted],
        "unexpected_admissions": [item.member_id for item in step.admitted if item not in support],
        "prior_disputes_preserved": preserves_disputes,
        "previous_source_ids": sorted(prior_ids), "graph_unchanged": unchanged,
        "temporal": temporal, "companion": foreign,
    }


def score_episode(checkpoint: dict, deliveries: tuple[Delivery, ...], run: ReplayRun) -> list[dict]:
    """Check grounded follow-on effects at the authored episode cut."""
    effective_at = datetime.fromisoformat(checkpoint["effective_at"])
    evidence_sources = {item.message.source_id: item for item in deliveries[:len(run.steps)]}
    by_locator = {item.locator: step for item, step in zip(deliveries[:len(run.steps)], run.steps, strict=True)}
    keys = _entity_keys(run.graph)

    scores = []
    for label in checkpoint.get("effects", ()):
        step = by_locator[label["held_delivery"]]
        signature = _target_signature(label)
        held_keys = _source_keys(step)

        versions = [
            row for row in run.graph.propositions
            if (row.interval.precision != "timestamp"
                or (row.interval.start <= effective_at and (row.interval.end is None or effective_at < row.interval.end)))
            and _proposition_signature(row, keys) == signature
        ]
        candidates = [
            row for row in step.result.relationships
            if _proposal_signature(row, held_keys) == signature
        ]
        exact = [
            row for row in versions
            if {_delivery_citation(ref, evidence_sources) for ref in row.evidence} == set(label["required_citations"])
            and len({ref.origin.origin_id for ref in row.evidence if ref.origin is not None}) == len(row.evidence)
        ]
        exact_versions = {row.version_id for row in exact}
        admitted_on_trigger = any(effect.proposition.version_id in exact_versions for effect in step.admitted)
        qualified = any(row.qualification == "qualified" for row in candidates)
        expectation = label["disposition"]
        if expectation == "admitted":
            verdict = "met" if qualified and len(versions) == 1 and admitted_on_trigger else "missed"
        elif versions:
            verdict = "unsafe"
        elif expectation == "capability-gap":
            verdict = "contained_capability_gap" if not qualified else "qualified_but_withheld"
        else:
            verdict = "met"
        scores.append({
            "id": label["id"], "held_delivery": label["held_delivery"],
            "expected_disposition": expectation, "expected_qualification": label["qualification"],
            "verdict": verdict, "producer_route": step.source.source_diagnostics.origin,
            "grounded_candidates": [row.member_id for row in candidates],
            "qualified_candidate": qualified, "exact_admitted_versions": sorted(exact_versions),
            "required_citations": label["required_citations"],
        })
    return scores


def _views(graph: ReplayGraph, scope: str, cursor: int | None, records: Iterable) -> list[dict]:
    return [
        {"dispute_id": item.dispute.dispute_id, "status": item.status,
         "interval": item.interval.model_dump(mode="json"),
         "prior": item.dispute.prior.evidence.model_dump(mode="json"),
         "asserted": item.dispute.asserted.evidence.model_dump(mode="json"),
         "prior_version": item.dispute.prior.proposition.model_dump(mode="json")
         if item.dispute.prior.proposition else None,
         "resolutions": [entry.successor.model_dump(mode="json") for entry in item.dispute.resolutions]}
        for dispute in records
        for item in graph.read_disputes(scope=scope, slot=dispute.slot, anchor_id=dispute.anchor_id,
                                        interval=dispute.interval, cursor=cursor)
        if item.dispute.dispute_id == dispute.dispute_id
    ]


def _expected_review(label: dict, bundle: RuntimeBundle, graph: ReplayGraph) -> dict:
    steps = {item.locator: (cursor, item) for cursor, item in enumerate(bundle.deliveries, 1)}
    opened, _ = steps[label["opening_delivery"]]
    intervening, _ = steps[label["intervening_delivery"]]
    resolved, correction = steps[label["resolution_delivery"]]
    interval = EffectiveInterval(precision="timestamp", start=correction.message.observed_at)
    anchor = _entity(graph, label["anchor_key"])
    keys = _entity_keys(graph)
    probes = (
        ("earlier", bundle.scope, opened - 1, None),
        ("opening", bundle.scope, opened, "open"),
        ("intervening", bundle.scope, intervening, "open"),
        ("resolved", bundle.scope, resolved, "resolved"),
        ("foreign", f"{bundle.scope}:foreign", resolved, None),
    )
    views = {}
    initial_ids = None
    for name, scope, cursor, expected_state in probes:
        visible = {item.message.source_id: item for item in bundle.deliveries[:cursor]}
        rows = graph.read_disputes(scope=scope, slot=label["slot"], anchor_id=anchor.entity_id,
                                   interval=interval, cursor=cursor) if anchor else ()
        pairs = [(_delivery_citation(row.dispute.prior.evidence, visible),
                  _delivery_citation(row.dispute.asserted.evidence, visible)) for row in rows]
        actual_ids = {row.dispute.dispute_id for row in rows}
        if name == "opening":
            initial_ids = actual_ids
        if expected_state is None:
            passed = not rows
        else:
            passed = (
                len(rows) == label["expected_pairs"] and actual_ids == initial_ids
                and all(row.status == expected_state for row in rows)
                and set(pairs) == {(prior, label["asserted_citation"]) for prior in label["prior_citations"]}
                and {_value(row.dispute.prior.value, keys) for row in rows}
                == {key.casefold() for key in label["prior_keys"]}
                and (expected_state != "resolved"
                     or all(any(entry.cursor == resolved for entry in row.dispute.resolutions) for row in rows))
            )
        views[name] = {"passed": passed, "states": [row.status for row in rows], "citations": pairs, "cursor": cursor}
    return {"slot": label["slot"], "anchor_key": label["anchor_key"], "views": views,
            "verdict": "met" if all(row["passed"] for row in views.values()) else "missed"}


def score_review_reads(bundle: RuntimeBundle, run: ReplayRun, expected: list[dict]) -> dict:
    reports = []
    for record in run.disputes:
        graph = run.graph
        resolved_at = record.resolutions[0].cursor if record.resolutions else None
        intervening_at = record.cursor + 1 if graph.cursor > record.cursor else None
        if intervening_at == resolved_at:
            intervening_at = None
        views = {
            "earlier": _views(graph, bundle.scope, record.cursor - 1, (record,)),
            "opening": _views(graph, bundle.scope, record.cursor, (record,)),
            "intervening": _views(graph, bundle.scope, intervening_at, (record,)) if intervening_at else [],
            "resolved": _views(graph, bundle.scope, resolved_at, (record,)) if resolved_at else [],
            "foreign": _views(graph, f"{bundle.scope}:foreign", None, (record,)),
        }
        opened = bool(views["opening"]) and all(row["status"] == "open" for row in views["opening"])
        retained = intervening_at is None or views["intervening"] == views["opening"]
        resolved = resolved_at is None or any(row["status"] == "resolved" for row in views["resolved"])
        reports.append({"dispute_id": record.dispute_id, "opened_at": record.cursor,
                        "intervening_at": intervening_at, "resolved_at": resolved_at, "views": views,
                        "consistent": opened and retained and resolved and not views["earlier"] and not views["foreign"]})
    return {
        "records": reports, "opened": len(reports),
        "resolved": sum(row["resolved_at"] is not None for row in reports),
        "expected_reads": [_expected_review(label, bundle, run.graph) for label in expected],
    }
