"""Qualify candidate semantics independently against their bound clauses."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ActionRule,
    AttestedRecordRule,
    BeliefPolicy,
    EffectiveInterval,
    EvidenceReference,
    FactRule,
    MemberDiagnostic,
    QualificationPack,
    ScalarValue,
    SlotAnchor,
    SourceEntity,
    SourceMessage,
    SourceRelationship,
    SourceSpan,
    UnresolvedItem,
)
from memorii.core.semantic_ingestion.contracts import ProviderActionState, ProviderEntityObject, ProviderFact
from memorii.core.semantic_ingestion.source_literal_date_evidence import is_exact_iso_date
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1, verify_stanza_only_candidate


def slot_orientations(pack: QualificationPack) -> dict[tuple[str, str], SlotAnchor]:
    """Keep only predicate/slot orientations agreed by all declaring rules."""
    declarations: dict[tuple[str, str], set[SlotAnchor]] = defaultdict(set)
    for rule in pack.facts:
        if rule.slot is not None:
            declarations[(rule.slot, rule.predicate)].add(rule.slot_anchor)
    for form in pack.versioned_slots:
        declarations[(form.slot, form.predicate)].add("subject")
    return {key: next(iter(anchors)) for key, anchors in declarations.items() if len(anchors) == 1}


def _span_key(span: SourceSpan) -> tuple[int, int]:
    return span.start, span.end


def _capture(match: re.Match[str], group: str | None, clause: SourceSpan) -> SourceSpan | None:
    if group is None:
        return None
    start, end = match.span(group)
    if start < 0 or end <= start:
        return None
    return SourceSpan(start=clause.start + start, end=clause.start + end, quote=match[group])


def _calendar(value: SourceSpan | None) -> ScalarValue | None:
    if value is None or not is_exact_iso_date(value.quote):
        return None
    return ScalarValue(kind="date", value=date.fromisoformat(value.quote))


def _fact_object(fact: ProviderFact) -> str | ScalarValue:
    if isinstance(fact.object, ProviderEntityObject):
        return fact.object.entity_ref
    return ScalarValue(kind="label", value=fact.object.canonical_value)


def qualify_attested_records(
    message: SourceMessage, pack: QualificationPack, policy: BeliefPolicy,
) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
    """Derive typed edges from an authorized record, independently of provider proposals."""
    matches: dict[str, list[tuple[AttestedRecordRule, SourceSpan, SourceSpan]]] = defaultdict(list)
    for rule in pack.records:
        if message.language != rule.language or message.source_class != rule.source_class:
            continue
        authority = policy.for_key(message.scope, rule.predicate)
        if authority is None or not authority.record_actors or not authority.allows_record(EvidenceReference(
            evidence_id="record:" + message.source_id, scope=message.scope, source_id=message.source_id,
            revision=message.revision, digest=message.digest, source_class=message.source_class,
            actor_id=message.actor_id, origin=message.origin,
        )):
            continue
        match = re.fullmatch(rule.pattern, message.text)
        if match is None:
            continue
        clause = SourceSpan(start=0, end=len(message.text), quote=message.text)
        subject = _capture(match, rule.subject_group, clause)
        object_ = _capture(match, rule.object_group, clause)
        if subject is not None and object_ is not None and subject.quote != object_.quote:
            matches[rule.predicate].append((rule, subject, object_))
    entities: dict[str, SourceEntity] = {}
    relationships = []
    for predicate, choices in matches.items():
        if len(choices) != 1:
            continue
        rule, subject, object_ = choices[0]
        endpoints = []
        for span, proposed_type in ((subject, rule.subject_type), (object_, rule.object_type)):
            member_id = f"attested:{span.start}:{span.end}:{proposed_type}"
            entities[member_id] = SourceEntity(
                member_id=member_id, span=span, proposed_type=proposed_type, distinguishing_key=span.quote,
            )
            endpoints.append(member_id)
        relationships.append(SourceRelationship(
            member_id=f"attested:{predicate}", span=SourceSpan(start=0, end=len(message.text), quote=message.text),
            subject_member_id=endpoints[0], predicate=predicate, object=endpoints[1],
            qualification="qualified", reason="matched_attested_record",
        ))
    return tuple(entities.values()), tuple(relationships)


class _Qualification:
    def __init__(self, message: SourceMessage, candidate: StanzaOnlyCandidateV1, pack: QualificationPack) -> None:
        self.message = message
        self.pack = pack
        self.spans = {(span.member_id, span.field, span.ordinal): SourceSpan(
            start=span.start, end=span.end, quote=span.quote) for span in candidate.quotes}
        self.entities = {item.local_id: SourceEntity(member_id=item.local_id,
            span=self.spans[item.local_id, "mention", 0], proposed_type=item.proposed_type)
            for item in candidate.proposal.mentions}
        self.keys: dict[str, set[str]] = defaultdict(set)
        self.date_members: dict[str, ScalarValue] = {}

    def _add_key(self, member_id: str, match: re.Match[str], group: str | None, clause: SourceSpan) -> None:
        key = _capture(match, group, clause)
        if key is not None:
            self.keys[member_id].add(key.quote)

    def _date(self, value: SourceSpan | None, member_id: str | None = None) -> ScalarValue | None:
        literal = _calendar(value)
        if literal is None or value is None:
            return None
        matches = tuple(item.member_id for item in self.entities.values() if item.span == value)
        if member_id is not None:
            if member_id not in matches:
                return None
            self.date_members[member_id] = literal
        elif not matches:
            return None
        else:
            self.date_members.update((item, literal) for item in matches)
        return literal

    def _object_span(self, fact: ProviderFact, parent_id: str) -> SourceSpan:
        if isinstance(fact.object, ProviderEntityObject):
            return self.entities[fact.object.entity_ref].span
        return self.spans[parent_id, f"{fact.local_id}.literal", 0]

    def _fact_role_error(self, fact: ProviderFact, parent_id: str, clause: SourceSpan,
                         rule: FactRule, match: re.Match[str]) -> str | None:
        if (self.entities[fact.subject_entity_ref].span != _capture(match, rule.subject_group, clause)
                or self._object_span(fact, parent_id) != _capture(match, rule.object_group, clause)):
            return "contradicted_role_direction"
        if fact.polarity != rule.polarity:
            return "contradicted_polarity"
        if fact.commitment != rule.modality:
            return "contradicted_modality"
        attributed = self.entities[fact.attributed_to_entity_ref].span if fact.attributed_to_entity_ref else None
        if attributed != _capture(match, rule.attribution_group, clause):
            return "contradicted_attribution"
        if rule.anchor_group is not None and self.spans[parent_id, f"{fact.local_id}.predicate", 0] != _capture(
            match, rule.anchor_group, clause,
        ):
            return "contradicted_predicate_anchor"
        return None

    def fact(self, fact: ProviderFact, *, parent_id: str | None = None, old: ProviderFact | None = None,
             withdrawal: bool = False) -> SourceRelationship:
        member_id = parent_id or fact.local_id
        clause = self.spans[member_id, "assertion" if parent_id else f"{fact.local_id}.assertion", 0]
        qualifiers = tuple(self.spans[member_id, f"{fact.local_id}.temporal", index]
                           for index in range(len(fact.temporal_qualifier_quotes)))
        basis = "attributed" if fact.attributed_to_entity_ref or fact.commitment in {"reported", "quoted"} else "direct"
        base = SourceRelationship(member_id=member_id, span=clause, subject_member_id=fact.subject_entity_ref,
            predicate=fact.predicate_id, object=_fact_object(fact), qualifiers=qualifiers, polarity=fact.polarity,
            modality=fact.commitment, basis=basis, qualification="unverified", reason="unsupported_source_form",
            correction=old is not None, withdrawal=withdrawal, attributed_to_member_id=fact.attributed_to_entity_ref)
        if withdrawal:
            return base.model_copy(update={"reason": "withdrawal_requires_review"})
        matching = tuple((rule, match) for rule in self.pack.facts
                         if rule.language == self.message.language and rule.predicate == fact.predicate_id
                         and rule.correction == (old is not None)
                         and (match := re.fullmatch(rule.pattern, clause.quote)) is not None)
        if not matching:
            return base
        assessed = tuple((rule, match, self._fact_role_error(fact, member_id, clause, rule, match))
                         for rule, match in matching)
        eligible = tuple((rule, match) for rule, match, error in assessed if error is None)
        if not eligible:
            reasons = {error for _, _, error in assessed}
            reason = next(iter(reasons)) if len(reasons) == 1 else "contradicted_source_roles"
            return base.model_copy(update={"qualification": "rejected", "reason": reason})
        if len(eligible) != 1:
            return base.model_copy(update={"reason": "ambiguous_qualification_rule"})
        rule, match = eligible[0]
        return self._qualified_fact(base, fact, old, clause, rule, match)

    def _qualified_fact(self, base: SourceRelationship, fact: ProviderFact, old: ProviderFact | None,
                        clause: SourceSpan, rule: FactRule, match: re.Match[str]) -> SourceRelationship:
        object_id = fact.object.entity_ref if isinstance(fact.object, ProviderEntityObject) else None
        replacement_target = None
        if old is not None:
            if rule.slot_anchor == "subject":
                old_anchor = self.entities[old.subject_entity_ref].span
                new_anchor = self.entities[fact.subject_entity_ref].span
                old_value = self._object_span(old, base.member_id)
                replacement_target = old.object.entity_ref if isinstance(old.object, ProviderEntityObject) else None
            else:
                old_anchor = self._object_span(old, base.member_id)
                new_anchor = self._object_span(fact, base.member_id)
                old_value = self.entities[old.subject_entity_ref].span
                replacement_target = old.subject_entity_ref
            if (old.predicate_id != fact.predicate_id or old.polarity != rule.polarity
                    or old_anchor != new_anchor or old_value != _capture(match, rule.replaced_group, clause)
                    or replacement_target is None):
                return base.model_copy(update={"qualification": "rejected", "reason": "contradicted_correction_target"})
        date_span = _capture(match, rule.date_group, clause)
        interval = EffectiveInterval.unknown()
        typed_object = base.object
        if rule.time_rule == "current" or rule.time_rule == "date_value" and rule.slot and rule.date_value_is_current:
            interval = EffectiveInterval.current(self.message.observed_at)
        if rule.time_rule in {"date_value", "date_effective"}:
            if rule.time_rule == "date_value" and date_span != self._object_span(fact, base.member_id):
                return base.model_copy(update={"reason": "unbound_calendar_role"})
            if base.qualifiers and (len(base.qualifiers) != 1 or date_span not in base.qualifiers):
                return base.model_copy(update={"reason": "competing_temporal_qualifiers"})
            calendar = self._date(date_span, object_id if rule.time_rule == "date_value" else None)
            if calendar is None:
                return base.model_copy(update={"reason": "unbound_calendar_role"})
            if rule.time_rule == "date_value":
                typed_object = calendar
            elif isinstance(calendar.value, date) and calendar.value < date.max:
                interval = EffectiveInterval.calendar_day(calendar.value)
            else:
                return base.model_copy(update={"reason": "unsupported_calendar_interval"})
        elif base.qualifiers:
            return base.model_copy(update={"reason": "unqualified_temporal_role"})
        self._add_key(fact.subject_entity_ref, match, rule.subject_key_group, clause)
        if object_id is not None:
            self._add_key(object_id, match, rule.object_key_group, clause)
        if replacement_target is not None:
            self._add_key(replacement_target, match, rule.replaced_key_group, clause)
        if fact.attributed_to_entity_ref is not None:
            self._add_key(fact.attributed_to_entity_ref, match, rule.attribution_key_group, clause)
        return base.model_copy(update={"object": typed_object, "interval": interval, "slot": rule.slot,
            "slot_anchor": rule.slot_anchor, "corrects_member_id": replacement_target,
            "qualifiers": (date_span,) if date_span is not None else base.qualifiers,
            "qualification": "qualified", "reason": "matched_source_rule"})

    def _role_member(self, action: ProviderActionState, rule: ActionRule, role: str) -> str | None:
        kind = "actor" if role == rule.performer_role else "object"
        matches = tuple(binding for binding in action.role_bindings if binding.role_id == role)
        if len(matches) != 1 or matches[0].endpoint_kind != kind or len(matches[0].entity_refs) != 1:
            return None
        return matches[0].entity_refs[0]

    def action(self, action: ProviderActionState) -> tuple[SourceRelationship, ...]:
        clause = self.spans[action.local_id, "assertion", 0]
        anchor = self.spans[action.local_id, "action", 0]
        occurrence = f"occurrence:{anchor.start}:{anchor.end}"
        anchors = tuple(item.member_id for item in self.entities.values() if item.span == anchor)
        if len(anchors) == 1:
            entity_id = anchors[0]
        else:
            entity_id = occurrence
            self.entities[entity_id] = SourceEntity(member_id=entity_id, span=anchor, proposed_type="action")
        qualifiers = tuple(self.spans[action.local_id, "temporal", index]
                           for index in range(len(action.temporal_qualifier_quotes)))
        base = SourceRelationship(member_id=action.local_id, span=clause, subject_member_id=entity_id,
            predicate="action_state", object=ScalarValue(kind="label", value=action.state_id),
            qualifiers=qualifiers, qualification="unverified", reason="unsupported_action_form", occurrence=occurrence)
        applicable = tuple((rule, match) for rule in self.pack.actions
                           if rule.language == self.message.language
                           and (match := re.fullmatch(rule.pattern, clause.quote)) is not None
                           and _capture(match, rule.action_group, clause) == anchor)
        if not applicable:
            return (base,)
        choices = []
        for rule, match in applicable:
            action_state_span = self.spans[action.local_id, "state", 0]
            if rule.state != action.state_id or (rule.state_group is not None
                    and _capture(match, rule.state_group, clause) != action_state_span):
                continue
            performer = self._role_member(action, rule, rule.performer_role)
            target = self._role_member(action, rule, rule.target_role)
            if performer is not None and target is not None and (
                self.entities[performer].span == _capture(match, rule.performer_group, clause)
                and self.entities[target].span == _capture(match, rule.target_group, clause)
            ):
                choices.append((rule, match, performer, target))
        if not choices:
            reason = "contradicted_action_roles_or_state" if action.role_bindings else "unverified_action_roles"
            return (base.model_copy(update={"qualification": "rejected" if action.role_bindings else "unverified",
                                            "reason": reason}),)
        if len(choices) != 1:
            return (base.model_copy(update={"reason": "ambiguous_qualification_rule"}),)
        rule, match, performer, target = choices[0]
        date_span = _capture(match, rule.date_group, clause)
        interval = EffectiveInterval.unknown()
        if rule.date_group is not None:
            if qualifiers and (len(qualifiers) != 1 or date_span not in qualifiers):
                return (base.model_copy(update={"reason": "competing_temporal_qualifiers"}),)
            calendar = self._date(date_span)
            if calendar is None or not isinstance(calendar.value, date) or calendar.value == date.max:
                return (base.model_copy(update={"reason": "unbound_calendar_role"}),)
            interval = EffectiveInterval.calendar_day(calendar.value)
        elif qualifiers:
            return (base.model_copy(update={"reason": "unqualified_temporal_role"}),)
        self._add_key(entity_id, match, rule.action_key_group, clause)
        self._add_key(performer, match, rule.performer_key_group, clause)
        self._add_key(target, match, rule.target_key_group, clause)
        state = base.model_copy(update={"qualification": "qualified", "reason": "matched_source_rule", "interval": interval,
                                       "qualifiers": (date_span,) if date_span is not None else qualifiers})
        performer_predicate, target_predicate = ("performed_by", "work_target") if rule.state == "completed" else (
            "assigned_performer", "planned_work_target",
        )
        return (state, state.model_copy(update={"member_id": f"{action.local_id}:performer",
                "predicate": performer_predicate, "object": performer}),
                state.model_copy(update={"member_id": f"{action.local_id}:target",
                "predicate": target_predicate, "object": target}))

    def finalize_entities(self) -> tuple[tuple[SourceEntity, ...], tuple[UnresolvedItem, ...]]:
        entities = []
        unresolved = []
        for item in self.entities.values():
            keys = self.keys.get(item.member_id, set())
            literal = self.date_members.get(item.member_id)
            if len(keys) > 1:
                unresolved.append(UnresolvedItem(member_id=item.member_id, span=item.span,
                                                 reason="competing_identity_qualifiers"))
            if literal is None and is_exact_iso_date(item.span.quote):
                unresolved.append(UnresolvedItem(member_id=item.member_id, span=item.span, reason="unassociated_calendar_date"))
            entities.append(item.model_copy(update={"distinguishing_key": next(iter(keys)) if len(keys) == 1 else None,
                                                    "literal": literal}))
        return tuple(sorted(entities, key=lambda item: (*_span_key(item.span), item.member_id))), tuple(unresolved)


def qualify_candidate(message: SourceMessage, candidate: StanzaOnlyCandidateV1, pack: QualificationPack) -> tuple[
    tuple[SourceEntity, ...], tuple[SourceRelationship, ...], tuple[MemberDiagnostic, ...], tuple[UnresolvedItem, ...],
]:
    """Consume existing binder coordinates and perform no graph operations."""
    if (candidate.source_id != message.source_id or candidate.source_digest != message.digest
            or candidate.source_start != 0 or candidate.source_end != len(message.text)
            or not verify_stanza_only_candidate(candidate=candidate, source_text=message.text)):
        raise ValueError("candidate does not belong to the authorized source")
    qualifier = _Qualification(message, candidate, pack)
    proposal = candidate.proposal
    relationships = [qualifier.fact(fact) for fact in proposal.facts]
    for action in proposal.action_states:
        relationships.extend(qualifier.action(action))
    relationships.extend(qualifier.fact(item.replacement_fact, parent_id=item.local_id, old=item.corrected_fact)
                         for item in proposal.corrections)
    relationships.extend(qualifier.fact(item.retracted_fact, parent_id=item.local_id, withdrawal=True)
                         for item in proposal.retractions)
    entities, entity_unresolved = qualifier.finalize_entities()
    diagnostics = tuple(MemberDiagnostic(member_id=item.member_id, stage="qualification",
        disposition=item.qualification, reason=item.reason) for item in relationships)
    unresolved = (*entity_unresolved, *(UnresolvedItem(member_id=item.member_id, span=item.span, reason=item.reason)
                  for item in relationships if item.qualification != "qualified"))
    retained = tuple(sorted((item for item in relationships if item.qualification != "rejected"),
                            key=lambda item: (*_span_key(item.span), item.member_id)))
    return entities, retained, diagnostics, unresolved
