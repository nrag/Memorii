"""Project explanatory beliefs and compile read-only proposal dispositions."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefAssessment,
    BeliefPolicy,
    BeliefStatus,
    EffectiveInterval,
    Endpoint,
    EntityReference,
    EvidenceReference,
    EvidenceRule,
    ExtractionResult,
    InferenceCitation,
    Modality,
    Outcome,
    Polarity,
    PriorProposition,
    PropositionVersion,
    RelationshipProposal,
    ResolvedRelationship,
    ResolvedStage,
    ScalarValue,
    SourceMessage,
    SourceReference,
    UnresolvedItem,
)
from memorii.core.semantic_ingestion.belief_entity_reader import source_evidence
from memorii.core.semantic_ingestion.belief_entity_versioned_slot import applicable_overlapping_versions

_FACTUAL_MODALITIES = frozenset({"asserted", "reported", "quoted"})
_PREMISE_PREDICATES = ("action_state", "performed_by", "work_target")
_Stance = Literal["supporting", "opposing"]


def _eligible(evidence: EvidenceReference, rule: EvidenceRule | None, modality: Modality) -> bool:
    if (rule is None or evidence.scope != rule.scope or modality not in _FACTUAL_MODALITIES
            or evidence.origin is None or evidence.basis == "inferred" or evidence.stance == "contextual"
            or not rule.allows_record(evidence)):
        return False
    if evidence.basis == "attributed":
        return evidence.origin.actor_id is not None and evidence.origin.source_class in rule.source_classes
    return evidence.source_class in rule.source_classes


def _source_eligible(item: ResolvedRelationship, evidence: EvidenceReference, rule: EvidenceRule | None) -> bool:
    if item.source.qualification != "qualified" or not _eligible(evidence, rule, item.source.modality):
        return False
    if evidence.basis == "attributed":
        return (evidence.origin is not None and item.attributed_to is not None
                and item.attributed_to.kind == "canonical" and item.attributed_to.entity_id == evidence.origin.actor_id)
    return True


def _evidence_order(values: Iterable[EvidenceReference]) -> tuple[EvidenceReference, ...]:
    return tuple(sorted(set(values), key=lambda item: (item.evidence_id, item.source_id, item.revision, item.model_dump_json())))


def _origins(values: Iterable[EvidenceReference]) -> int:
    return len({entry.origin.origin_id for entry in values if entry.origin is not None})


def _same_version(item: EvidenceReference, message: SourceMessage) -> bool:
    return (item.source_id, item.revision) == (message.source_id, message.revision) and (
        item.digest is None or item.digest == message.digest
    )


def _status(supporting: tuple[EvidenceReference, ...], opposing: tuple[EvidenceReference, ...]) -> BeliefStatus:
    if supporting and opposing:
        return "disputed"
    return "supported" if supporting else "insufficient"


def _result_value(item: ResolvedRelationship) -> Endpoint:
    return item.subject if item.source.slot is not None and item.source.slot_anchor == "object" else item.object


def _result_anchor(item: ResolvedRelationship) -> Endpoint:
    return item.object if item.source.slot is not None and item.source.slot_anchor == "object" else item.subject


def _stance(observed: Polarity, prior: Polarity, *, same_value: bool, slot: bool) -> _Stance | None:
    if same_value:
        return "supporting" if observed == prior else "opposing"
    if slot and observed == prior == "positive":
        return "opposing"
    return None


@dataclass
class _Comparison:
    supporting: list[EvidenceReference]
    opposing: list[EvidenceReference]
    contextual: list[EvidenceReference]
    matching: list[PriorProposition]
    competitors: list[PriorProposition]

    def add(self, evidence: EvidenceReference, stance: _Stance | None) -> None:
        if stance == "supporting":
            self.supporting.append(evidence)
        elif stance == "opposing":
            self.opposing.append(evidence)
        else:
            self.contextual.append(evidence)


def _matched_value(item: ResolvedRelationship, prior: PriorProposition) -> bool:
    if item.source.slot is not None:
        return prior.slot_value == _result_value(item)
    return (prior.subject_id, prior.predicate, prior.object) == (item.subject.entity_id, item.source.predicate, item.object)


def _comparison(item: ResolvedRelationship, siblings: tuple[ResolvedRelationship, ...], message: SourceMessage,
                rule: EvidenceRule | None) -> _Comparison:
    found = _Comparison([], [], [], [], [])
    for prior in item.prior:
        same_value = _matched_value(item, prior)
        applicable = (prior.modality in _FACTUAL_MODALITIES and prior.applicable(message.observed_at)
                      and item.source.interval.overlaps(prior.interval))
        stance = _stance(item.source.polarity, prior.polarity, same_value=same_value, slot=item.source.slot is not None)
        if applicable and stance is not None:
            if same_value and prior.polarity == item.source.polarity:
                found.matching.append(prior)
            else:
                found.competitors.append(prior)
        for evidence in prior.evidence:
            signed = stance if applicable and _eligible(evidence, rule, prior.modality) else None
            if evidence.stance == "opposing":
                if same_value and signed is not None:
                    signed = "opposing" if signed == "supporting" else "supporting"
                else:
                    signed = None
            found.add(evidence, signed)
    for sibling in siblings:
        if sibling.source.member_id == item.source.member_id or _result_anchor(item) != _result_anchor(sibling):
            continue
        if item.source.slot != sibling.source.slot or (item.source.slot is None and item.source.predicate != sibling.source.predicate):
            continue
        if not item.source.interval.overlaps(sibling.source.interval) or not sibling.endpoints_qualified:
            continue
        evidence = source_evidence(message, sibling.source.member_id, sibling.source.span, relationship=sibling.source)
        stance = _stance(item.source.polarity, sibling.source.polarity, same_value=_result_value(item) == _result_value(sibling),
                        slot=item.source.slot is not None)
        if sibling.comparison_status == "complete" and _source_eligible(sibling, evidence, rule):
            found.add(evidence, stance)
        elif stance is not None:
            found.add(evidence, None)
    return found


def _unique_prior_status(comparison: _Comparison) -> BeliefStatus | None:
    statuses: set[BeliefStatus] = {item.status for item in (comparison.matching or comparison.competitors)}
    return next(iter(statuses)) if len(statuses) == 1 else None


def _version(item: PriorProposition) -> PropositionVersion:
    return PropositionVersion(proposition_id=item.proposition_id, version_id=item.version_id)


def _correction_target(item: ResolvedRelationship, message: SourceMessage, rule: EvidenceRule | None,
                       comparison: _Comparison) -> PropositionVersion | None:
    if (rule is None or message.actor_id not in rule.correction_actors or item.corrects is None
            or item.source.basis != "direct" or item.source.modality != "asserted"
            or item.source.polarity != "positive" or item.corrects == _result_value(item)):
        return None
    if item.source.versioned_slot_proof is not None:
        overlapping = applicable_overlapping_versions(item.prior, message.observed_at, item.source.interval)
        if len(overlapping) != 1 or not overlapping[0].interval.includes_timestamp(message.observed_at):
            return None
    targets = tuple(prior for prior in comparison.competitors if prior.status == "supported"
        and prior.polarity == "positive" and (prior.slot_value if item.source.slot else prior.object) == item.corrects
        and any(_eligible(evidence, rule, prior.modality) and evidence.stance == "supporting"
                for evidence in prior.evidence))
    return _version(targets[0]) if len(targets) == 1 else None


def _assess_relationship(item: ResolvedRelationship, siblings: tuple[ResolvedRelationship, ...],
                         message: SourceMessage, policy: BeliefPolicy) -> tuple[RelationshipProposal, str | None]:
    source = item.source
    evidence = source_evidence(message, source.member_id, source.span, relationship=source)
    rule = policy.for_key(message.scope, source.slot or source.predicate)
    found = _comparison(item, siblings, message, rule)
    prior = _unique_prior_status(found)
    new_eligible = _source_eligible(item, evidence, rule)
    comparable = item.endpoints_qualified and item.comparison_status == "complete"
    replay = any(_same_version(reference, message) for prior in item.prior if _matched_value(item, prior)
                 and prior.polarity == source.polarity for reference in prior.evidence)
    found.add(evidence, "supporting" if new_eligible else None)
    reason = None
    if source.qualification != "qualified":
        reason = source.reason
    elif not item.endpoints_qualified:
        reason = "relationship_endpoint_unresolved"
    elif item.comparison_status != "complete":
        reason = item.comparison_reason or "proposition_read_incomplete"
    elif not new_eligible:
        reason = "ineligible_source_evidence"
    if not comparable or source.qualification != "qualified":
        found.contextual.extend((*found.supporting, *found.opposing))
        found.supporting.clear()
        found.opposing.clear()
    supporting, opposing, contextual = map(_evidence_order, (found.supporting, found.opposing, found.contextual))
    belief = _status(supporting, opposing)
    assessment = BeliefAssessment(prior_status=prior, projected_status=belief, supporting=supporting, opposing=opposing,
        contextual=contextual, independent_support=_origins(supporting), independent_oppose=_origins(opposing), reason=reason)
    target = None
    attachment = None
    disposition = "review"
    if comparable and new_eligible and not replay:
        if source.correction:
            target = _correction_target(item, message, rule, found)
            if target is not None:
                disposition = "correct"
            else:
                reason = "correction_target_or_authority_unverified"
        elif belief == "supported":
            overlapping = applicable_overlapping_versions(item.prior, message.observed_at, source.interval) if (
                source.versioned_slot_proof is not None
            ) else ()
            eligible_matches = tuple(prior for prior in found.matching if any(
                _eligible(reference, rule, prior.modality) and reference.stance == "supporting"
                for reference in prior.evidence
            ))
            if overlapping and (len(overlapping) != 1 or overlapping[0] not in eligible_matches
                                or not overlapping[0].interval.includes_timestamp(message.observed_at)):
                reason = "versioned_slot_predecessor_conflict"
            elif len(eligible_matches) > 1:
                reason = "equivalent_proposition_ambiguous"
            elif eligible_matches:
                attachment = _version(eligible_matches[0])
                disposition = "attach_evidence"
            elif found.matching:
                reason = "equivalent_proposition_ineligible"
            else:
                disposition = "add"
    if replay:
        assessment = assessment.model_copy(update={"reason": "source_version_already_applied"})
    elif reason != assessment.reason:
        assessment = assessment.model_copy(update={"reason": reason})
    proposal = RelationshipProposal(member_id=source.member_id, span=source.span, subject=item.subject,
        predicate=source.predicate, object=item.object, qualifiers=source.qualifiers, interval=source.interval,
        polarity=source.polarity, modality=source.modality, basis=source.basis, qualification=source.qualification,
        evidence=(evidence,), assessment=assessment, disposition=disposition, compared=tuple(_version(prior) for prior in item.prior),
        attachment_target=attachment, correction_target=target, attributed_to=item.attributed_to,
        attribution_span=item.attribution_span, conversation_proof=source.conversation_proof,
        versioned_slot_proof=source.versioned_slot_proof, source_evidence_id=source.source_evidence_id)
    return proposal, reason


@dataclass(frozen=True)
class _Premise:
    member_id: str
    predicate: str
    value: Endpoint
    interval: EffectiveInterval
    evidence: tuple[EvidenceReference, ...]


def _premise_value(predicate: str, value: Endpoint) -> bool:
    if predicate == "action_state":
        return isinstance(value, ScalarValue) and value.kind == "label" and value.value == "completed"
    return isinstance(value, EntityReference)


def _graph_premises(resolved: ResolvedStage, policy: BeliefPolicy) -> dict[str, list[_Premise]]:
    message = resolved.source.message
    result: dict[str, list[_Premise]] = defaultdict(list)
    for row in resolved.inference_premises:
        if row.status != "complete" or row.key.predicate not in _PREMISE_PREDICATES:
            continue
        for prior in row.propositions:
            if (prior.scope != message.scope or prior.subject_id != row.key.anchor_id or prior.predicate != row.key.predicate
                    or prior.status != "supported" or prior.polarity != "positive" or not prior.applicable(message.observed_at)
                    or not _premise_value(prior.predicate, prior.object)):
                continue
            rule = policy.for_key(message.scope, prior.predicate)
            if any(evidence.stance == "opposing" and _eligible(evidence, rule, prior.modality) for evidence in prior.evidence):
                continue
            references = _evidence_order(evidence for evidence in prior.evidence if evidence.span is not None
                                         and evidence.stance == "supporting" and _eligible(evidence, rule, prior.modality))
            if references:
                result[prior.subject_id].append(_Premise(prior.proposition_id, prior.predicate, prior.object,
                                                         prior.interval, references))
    return result


def _premise_time(choices: tuple[_Premise, ...]) -> bool:
    intervals = tuple(item.interval for item in choices)
    return all(left.overlaps(right) for pos, left in enumerate(intervals) for right in intervals[pos + 1:])


def _infer(resolved: ResolvedStage, proposals: tuple[RelationshipProposal, ...], policy: BeliefPolicy) -> tuple[
    tuple[RelationshipProposal, ...], tuple[UnresolvedItem, ...],
]:
    source = resolved.source.message
    current = {item.member_id: item for item in proposals}
    candidates: dict[str, list[ResolvedRelationship]] = defaultdict(list)
    for item in resolved.relationships:
        if item.source.predicate in _PREMISE_PREDICATES and item.source.qualification == "qualified":
            candidates[item.subject.entity_id].append(item)
    graph = _graph_premises(resolved, policy)
    inferred = []
    unresolved = []
    for anchor, seen in sorted(candidates.items()):
        earliest = min(seen, key=lambda item: (item.source.span.start, item.source.span.end, item.source.member_id))
        available: dict[str, list[_Premise]] = defaultdict(list)
        observed = {item.source.predicate for item in seen}
        for item in seen:
            proposal = current[item.source.member_id]
            if (proposal.assessment.projected_status == "supported" and proposal.polarity == "positive"
                    and _premise_value(proposal.predicate, proposal.object) and item.endpoints_qualified
                    and item.comparison_status == "complete" and proposal.basis != "inferred"):
                refs = tuple(evidence for evidence in proposal.assessment.supporting if evidence.span is not None)
                if refs and any(_same_version(evidence, source) for evidence in refs):
                    available[proposal.predicate].append(_Premise(proposal.member_id, proposal.predicate,
                                                                  proposal.object, proposal.interval, refs))
        for premise in graph.get(anchor, ()):
            if premise.predicate not in observed:
                available[premise.predicate].append(premise)
        choices = tuple(tuple(dict.fromkeys(available[predicate])) for predicate in _PREMISE_PREDICATES)
        if any(len(items) != 1 for items in choices):
            unresolved.append(UnresolvedItem(member_id=earliest.source.member_id, span=earliest.source.span,
                                             reason="inference_premise_not_uniquely_supported"))
            continue
        state, performer, target = (items[0] for items in choices)
        if not _premise_time((state, performer, target)):
            unresolved.append(UnresolvedItem(member_id=earliest.source.member_id, span=earliest.source.span,
                                             reason="inference_premise_time_mismatch"))
            continue
        if not isinstance(performer.value, EntityReference) or not isinstance(target.value, EntityReference):
            continue
        refs = _evidence_order((*state.evidence, *performer.evidence, *target.evidence))
        inferred.append(RelationshipProposal(member_id=f"{earliest.source.member_id}:work_history", span=earliest.source.span,
            subject=performer.value, predicate="has_worked_on", object=target.value, qualifiers=earliest.source.qualifiers,
            interval=state.interval, polarity="positive", modality="asserted", basis="inferred", qualification="qualified",
            evidence=refs, assessment=BeliefAssessment(projected_status="insufficient", contextual=refs,
                                                       reason="inference_requires_review"), disposition="review",
            inference=InferenceCitation(premise_ids=(state.member_id, performer.member_id, target.member_id), evidence=refs)))
    return tuple(inferred), tuple(unresolved)


def assess_resolved(resolved: ResolvedStage, policy: BeliefPolicy) -> ExtractionResult:
    """Assess trusted stage bindings and compile the read-only response."""
    stage = resolved.source
    proposals = []
    unresolved = [*stage.unresolved, *resolved.unresolved]
    for item in resolved.relationships:
        proposal, reason = _assess_relationship(item, resolved.relationships, stage.message, policy)
        proposals.append(proposal)
        if reason is not None and not any(entry.member_id == item.source.member_id and entry.reason == reason
                                          for entry in unresolved):
            unresolved.append(UnresolvedItem(member_id=item.source.member_id, span=item.source.span, reason=reason))
    inferred, withheld = _infer(resolved, tuple(proposals), policy)
    proposals.extend(inferred)
    unresolved.extend(withheld)

    def order(item: RelationshipProposal | UnresolvedItem) -> tuple[int, int, str]:
        return (item.span.start if item.span else -1, item.span.end if item.span else -1, item.member_id or "")

    outcome: Outcome = stage.outcome
    if outcome not in {"unavailable", "source_only"} and unresolved:
        outcome = "partial"
    return ExtractionResult(source=SourceReference.from_message(stage.message), read_context=resolved.read_context,
        extractor_policy=policy.policy_id, entities=resolved.entities, relationships=tuple(sorted(proposals, key=order)),
        source_evidence=stage.source_evidence,
        unresolved=tuple(sorted(unresolved, key=order)), outcome=outcome, source_diagnostics=stage.source_diagnostics,
        provider_dispatch_bounds=stage.provider_dispatch_bounds)
