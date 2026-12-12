"""Replay real controlled-provider output through the world fixture."""

from dataclasses import replace
from datetime import timedelta
from hashlib import sha256

import pytest
from belief_extractor_eval_fixture import (
    NOW,
    SCOPE,
    class_under_test,
    message,
    rule_pack,
)
from belief_extractor_eval_notes import NOTES, entity, envelope, relation
from belief_worlds import replay as replay_module
from belief_worlds.catalog import Delivery
from belief_worlds.conversation_forms import (
    CURRENT_BOOKING_REVISION,
    SCHEDULED_DELIVERY,
    booking_revision_rules,
    conversation_forms,
    conversation_source_evidence,
)
from belief_worlds.equipment_records import (
    LATCH_MATCHED,
    RELEASE_SIGNED,
    equipment_records,
)
from belief_worlds.producer import make_session
from belief_worlds.replay import ReplayInputError, reassess, replay
from belief_worlds.replay_context import (
    ContextGrant,
    ContextKey,
    Reassessment,
    SourceReceipt,
)
from belief_worlds.vineyard import RELEASE_ACTORS, SERVICE_ACTORS, load_vineyard
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    EffectiveInterval,
    EvidenceRule,
)
from run_belief_world_evals import BUNDLE_ROOT, _incident_replay_profile
from test_belief_aware_extractor import _correction


def _policy():
    return BeliefPolicy(policy_id="calibration-trial", rules=(
        EvidenceRule(scope=SCOPE, key="task_lead", source_classes=("staff",), correction_actors=("user:coordinator",)),
    ))


def _delivery(note, source_id, step, *, text=None, origin=None, actor="user:coordinator"):
    return message(note, text, source_id=source_id, actor=actor,
                   origin=AttestedOrigin(origin_id=origin or source_id, occurrence_id=f"{origin or source_id}:copy")
                   ).model_copy(update={"observed_at": NOW + timedelta(days=step)})


def _lead(note, person, text):
    return envelope((entity(1, person, "person"), entity(2, note.task, "task")),
                    (relation("leads", 1, 2, text, note.lead_anchor),))


def _run(sut, note, deliveries, *, clock=lambda: NOW):
    return replay(sut, deliveries, scope=SCOPE, qualification=rule_pack(note.language), policy=_policy(), clock=clock)


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note.language)
def test_add_attach_copy_and_exact_replay_use_one_dispatch_per_delivery(note):
    original = _delivery(note, "original", 0)
    corroboration = _delivery(note, "independent", 1)
    copy = _delivery(note, "forward", 1, origin="independent")
    payload = _lead(note, note.person, note.lead)
    sut, control = class_under_test(note, payload, payload, payload)
    run = _run(sut, note, (original, corroboration, copy, original))

    first, second, third, fourth = run.steps
    assert [effect.disposition for effect in first.admitted] == ["add"]
    assert [effect.disposition for effect in second.admitted] == ["attach_evidence"]
    assert second.admitted[0].predecessor == first.admitted[0].proposition
    assert third.admitted == fourth.admitted == ()
    assert fourth.operation == "duplicate"
    assert fourth.recorded_outcome is first.recorded_outcome
    assert fourth.before is fourth.after is third.after
    assert run.graph.cursor == run.graph.knowledge_ordinal == 3
    assert run.graph.cutoff == corroboration.observed_at
    assert [failure.reason for failure in third.failures] == ["origin_already_recorded"]
    assert run.graph.propositions == (second.admitted[0].proposition,)
    person = next(item for item in run.graph.entities if item.distinguishing_key == "E-28")
    assert person.evidence.span.quote == note.person
    assert person.key_evidence.span.quote == "E-28"
    assert [entry.source_id for entry in run.graph.propositions[0].evidence] == ["original", "independent"]
    assert [entry.source_id for entry in run.graph.history[0].evidence] == ["original"]
    assert [action for action, _ in control.events].count("sdk") == 3
    assert fourth.new_provider_dispatches.upper == 0
    assert all(step.source.provider_dispatch_bounds.lower == step.result.provider_dispatch_bounds.upper == 1
               for step in run.steps)

    control.authorized = False
    denied, = replay(sut, (original,), scope=SCOPE, qualification=rule_pack(note.language), policy=_policy(),
                     clock=lambda: NOW, initial_graph=run.graph).steps
    assert denied.recorded_outcome is None
    assert denied.after is run.graph
    assert denied.failures[0].reason == "source_processing_unauthorized"
    assert [action for action, _ in control.events].count("sdk") == 3

    isolated, _ = class_under_test(note, payload)
    ablated = _run(isolated, note, (corroboration,))
    assert ablated.steps[0].source == second.source
    assert [effect.disposition for effect in ablated.steps[0].admitted] == ["add"]
    assert {item.distinguishing_key for item in ablated.graph.entities} == {"E-28", "T-14"}


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note.language)
def test_authorized_correction_versions_and_resolves_only_its_dispute_slice(note):
    old_text = note.lead.replace(note.person, note.prior_person).replace("E-28", "E-17")
    old_payload = _lead(note, note.prior_person, old_text)
    rival = _lead(note, note.person, note.lead)
    third_name = "Samira Choi"
    third_text = note.lead.replace(note.person, third_name).replace("E-28", "E-52")
    third_payload = _lead(note, third_name, third_text)
    sut, _ = class_under_test(note, old_payload, rival, third_payload, old_payload, _correction(note), _correction(note))
    old = _delivery(note, "old", 0, text=old_text)
    first_rival = _delivery(note, "rival", 1)
    third = _delivery(note, "third", 1, text=third_text)
    corroboration = _delivery(note, "corroboration", 2, text=old_text)
    unauthorized = _delivery(note, "denied", 2, text=note.correction, actor="user:observer")
    correction = _delivery(note, "correction", 3, text=note.correction)

    run = _run(sut, note, (old, first_rival, third, corroboration, unauthorized, correction))
    add, dispute, competing, attached, denied, fixed = run.steps
    assert [effect.disposition for effect in add.admitted] == ["add"]
    assert dispute.admitted == competing.admitted == denied.admitted == ()
    assert [effect.disposition for effect in attached.admitted] == ["attach_evidence"]
    assert not any(item.distinguishing_key in {"E-28", "E-52"} for item in denied.after.entities)
    assert [effect.disposition for effect in fixed.admitted] == ["correct"]
    assert fixed.result.relationships[0].assessment.projected_status == "disputed"
    assert fixed.admitted[0].predecessor == attached.admitted[0].proposition
    assert {item.distinguishing_key for item in run.graph.entities} == {"E-17", "E-28", "T-14"}
    assert {entry.source_id for entry in fixed.admitted[0].proposition.evidence} == {"correction"}

    graph = run.graph
    request = {"scope": SCOPE, "slot": "task_lead", "interval": EffectiveInterval.current(first_rival.observed_at)}
    assert not graph.read_disputes(**request, cursor=1, cutoff=first_rival.observed_at)
    assert [item.dispute.asserted.evidence.source_id
            for item in graph.read_disputes(**request, cursor=2, cutoff=third.observed_at)] == ["rival"]
    assert [item.status for item in graph.read_disputes(**request, cursor=5)] == ["open", "open"]
    assert [(item.dispute.asserted.evidence.source_id, item.status) for item in graph.read_disputes(**request)] == [
        ("rival", "resolved"), ("rival", "open"), ("third", "open"),
    ]
    assert not graph.read_disputes(**{**request, "scope": "workspace:foreign"})
    assert graph.read_propositions(scope=SCOPE, cursor=2, effective_at=first_rival.observed_at) == (
        add.admitted[0].proposition,
    )
    historical, = graph.read_propositions(scope=SCOPE, effective_at=first_rival.observed_at)
    assert historical.subject_id == add.admitted[0].proposition.subject_id
    assert historical.interval.end == correction.observed_at
    assert graph.read_propositions(scope=SCOPE, effective_at=correction.observed_at) == (fixed.admitted[0].proposition,)


def test_changed_envelope_is_rejected_after_withheld_delivery():
    note = NOTES[0]
    original = _delivery(note, "immutable", 0)
    changed = original.model_copy(update={"actor_id": "user:different"})
    sut, control = class_under_test(note, authorized=False)

    with pytest.raises(ReplayInputError, match="immutable_source_envelope_changed"):
        _run(sut, note, (original, changed))

    assert not control.events


def test_consumer_rechecks_expiry_after_real_assessment():
    note = NOTES[0]
    payload = _lead(note, note.person, note.lead)
    sut, _ = class_under_test(note, payload)
    clock = iter((NOW, NOW, NOW + timedelta(minutes=1))).__next__
    run = _run(sut, note, (_delivery(note, "expired", 0),), clock=clock)
    step, = run.steps

    assert [item.disposition for item in step.result.relationships] == ["add"]
    assert [item.reason for item in step.failures] == ["graph_snapshot_expired"]
    assert step.admitted == run.graph.propositions == run.graph.entities == ()


def test_graph_forks_preserve_source_receipts_and_isolate_effects():
    note = NOTES[0]
    original = _delivery(note, "initial", 0)
    payload = _lead(note, note.person, note.lead)
    sut, control = class_under_test(note, payload, payload, payload)
    prefix = _run(sut, note, (original,))

    arguments = {"scope": SCOPE, "qualification": rule_pack(note.language), "policy": _policy(),
                 "clock": lambda: NOW, "initial_graph": prefix.graph}
    branch_a = replay(sut, (_delivery(note, "sibling-a", 1),), **arguments)
    branch_b = replay(sut, (_delivery(note, "sibling-b", 1),), **arguments)
    assert branch_a.steps[0].before is branch_b.steps[0].before is prefix.graph
    assert [entry.source_id for entry in branch_a.graph.propositions[0].evidence] == ["initial", "sibling-a"]
    assert [entry.source_id for entry in branch_b.graph.propositions[0].evidence] == ["initial", "sibling-b"]
    changed = original.model_copy(update={"timezone": "Europe/Madrid"})
    with pytest.raises(ReplayInputError, match="immutable_source_envelope_changed"):
        replay(sut, (changed,), **arguments)
    assert [action for action, _ in control.events].count("sdk") == 3


def _incident_session(*locators, omit_signing=False):
    bundle, signed = load_vineyard(BUNDLE_ROOT)
    deliveries = {item.locator: item for item in bundle.deliveries}
    deliveries[signed.locator] = signed
    correction = deliveries["b22-revision-two"].message
    service = deliveries["supplier-latch-replacement"].message

    def variant(source, identity, text, clock):
        deliveries[identity] = Delivery(identity, source.model_copy(update={
            "source_id": identity, "text": text, "digest": sha256(text.encode()).hexdigest(), "observed_at": clock,
            "origin": AttestedOrigin(origin_id=f"observation:{identity}", occurrence_id=identity,
                                     actor_id=source.actor_id, source_class=source.source_class),
        }))

    for key, old, new in (("wrong-booking-asset", "the E-41 booking", "the E-42 booking"),
                          ("wrong-booking-day", "Sat Aug 16", "Sun Aug 17"),
                          ("wrong-preserved-clock", "11 a.m.", "12 p.m.")):
        variant(correction, key, correction.text.replace(old, new), correction.observed_at)
    variant(correction, "revision-after-signing",
            "B-22 revision 3 changes the E-41 booking on Sat Aug 16 from 2 p.m. to 3 p.m. "
            "Keep revision 2 in the booking history and attach this correction to revision 3.",
            signed.message.observed_at + timedelta(minutes=1))
    variant(service, "second-live-card", service.text.replace("JC-411", "JC-512"),
            signed.message.observed_at - timedelta(minutes=1))
    selected = tuple(deliveries[key] for key in locators)
    forms, policy = equipment_records(bundle.scope, service_actors=SERVICE_ACTORS, release_actors=RELEASE_ACTORS)
    if omit_signing:
        policy = tuple(rule for rule in policy if rule.key != RELEASE_SIGNED)
    revisions, issuers, revisions_policy = booking_revision_rules(bundle.scope, dispatch_actors=bundle.correction_actors)
    conversation, conversation_policy = conversation_forms(
        bundle.scope, staff_actors=bundle.staff_actors, service_actors=SERVICE_ACTORS,
        dispatch_actors=bundle.correction_actors,
    )
    source_forms, source_policy = conversation_source_evidence(
        bundle.scope, dispatch_actors=bundle.correction_actors, release_actors=RELEASE_ACTORS,
    )
    session = make_session(
        (item.message for item in selected), scope=bundle.scope, language=bundle.language,
        correction_actors=bundle.correction_actors, backend="controlled", model="fixture",
        record_forms=forms, conversation_forms=conversation,
        record_policy=(*policy, *conversation_policy, *revisions_policy, *source_policy), versioned_slots=revisions,
        conversation_issuers=issuers, source_evidence_forms=source_forms,
    )
    profile = _incident_replay_profile(bundle.scope, selected)
    return tuple(item.message for item in selected), session, profile


def test_reassessment_requires_fresh_grant_and_publishes_into_a_new_knowledge_cut():
    (signed, booking, correction, card), session, profile = _incident_session(
        "ellis-signs-e41-release", "original-b22-booking", "b22-revision-two", "supplier-latch-replacement",
    )
    received = replay(session.extractor, (signed, signed, booking, correction, card), scope=signed.scope,
                      qualification=session.qualification, policy=session.policy, clock=session.clock, profile=profile)
    initial, duplicate, *later = received.steps
    assert initial.failures
    assert {item.family for item in initial.failures} == {"release_completion"}
    assert not initial.admitted and duplicate.operation == "duplicate"
    assert received.graph.cursor == len(later) + 1
    assert received.graph.cutoff == signed.observed_at
    assert {delivery.known_at for delivery in received.graph.deliveries} == {signed.observed_at}
    assert not received.graph.release_groups
    request = Reassessment(SourceReceipt.from_message(signed), signed, "release_completion", received.graph.prefix_id)
    arguments = {"graph": received.graph, "qualification": session.qualification, "policy": session.policy,
                 "clock": session.clock, "known_at": signed.observed_at}
    denied = replace(profile, context_authorize=lambda req: None if req.target_family else ContextGrant.for_request(req))
    ignored = reassess(session.extractor, request=request, profile=denied, **arguments)
    assert ignored.after is received.graph
    assert ignored.failures[0].reason == "reassessment_context_unavailable"
    narrowed = replace(profile, context_authorize=lambda req: ContextGrant.for_request(
        req, (request.receipt,) if req.purpose == "withheld_reassessment" else None,
    ))
    narrow_result = reassess(session.extractor, request=request, profile=narrowed, **arguments)
    assert narrow_result.after is received.graph and not narrow_result.admitted
    assert {item.reason for item in narrow_result.failures} == {"prior_sources_not_authorized"}
    stale = reassess(session.extractor, request=replace(request, expected_prefix=initial.after.prefix_id),
                     profile=profile, **arguments)
    assert stale.after is received.graph
    assert stale.failures[0].reason == "reassessment_prefix_or_receipt_stale"
    recovered = reassess(session.extractor, request=request, profile=profile, **arguments)
    assert recovered.recorded_outcome is initial.recorded_outcome
    assert recovered.after.cursor == received.graph.cursor
    assert recovered.after.knowledge_ordinal == received.graph.knowledge_ordinal + 1
    assert recovered.after.cutoff == received.graph.cutoff
    assert recovered.new_provider_dispatches.upper == 0
    assert {item.proposition.predicate for item in recovered.admitted} == {LATCH_MATCHED, RELEASE_SIGNED}
    group, = recovered.after.release_groups
    assert group.booking_key == "B-22"
    assert (group.asset_key, group.card_key, group.booked_party, group.delivery_at.hour) == ("E-41", "JC-411", "Fern Wash", 14)
    past = {"scope": signed.scope, "effective_at": signed.observed_at, "cursor": received.graph.cursor}
    assert recovered.after.read_propositions(**past) == received.graph.read_propositions(**past)
    assert recovered.after.read_release_groups(scope=signed.scope, cursor=received.graph.cursor) == ()
    assert recovered.after.read_release_groups(scope=signed.scope) == (group,)
    assert {item.predicate for item in recovered.after.propositions} >= {LATCH_MATCHED, RELEASE_SIGNED}
    repeated = reassess(session.extractor, request=request, profile=profile, **{**arguments, "graph": recovered.after})
    assert repeated.after is recovered.after
    assert repeated.new_provider_dispatches.upper == 0
    again, = replay(session.extractor, (signed,), scope=signed.scope, qualification=session.qualification,
                    policy=session.policy, clock=session.clock, initial_graph=recovered.after, profile=profile).steps
    assert again.after is recovered.after and again.recorded_outcome is initial.recorded_outcome
    assert again.new_provider_dispatches.upper == 0


def test_context_grant_cannot_cross_equal_clock_siblings_and_forward_preserves_original_origin():
    (original, forward, inspection), session, profile = _incident_session(
        "mo-floor-observation", "forwarded-floor-observation", "hadi-hose-inspection",
    )
    arguments = {"scope": original.scope, "qualification": session.qualification, "policy": session.policy,
                 "clock": session.clock, "profile": profile}
    opening = replay(session.extractor, (original,), **arguments)
    first = replay(session.extractor, (forward,), initial_graph=opening.graph,
                   known_at=lambda _: inspection.observed_at, **arguments)
    second = replay(session.extractor, (inspection,), initial_graph=opening.graph, **arguments)
    assert (first.graph.cursor, first.graph.cutoff) == (second.graph.cursor, second.graph.cutoff)
    original_key = ContextKey("reply", SourceReceipt.from_message(original))
    forward_key = ContextKey("reply", SourceReceipt.from_message(forward))
    original_row, forward_row = first.graph.read_context(profile, (original_key, forward_key))
    link, = forward_row.forwarded
    assert (link.original.actor_id, link.forwarding_origin.actor_id) == (original.actor_id, forward.actor_id)
    assert link.forwarded.observed_at == forward.observed_at
    assert link.original.observed_at == original.observed_at
    assert set(link.original_evidence) == {item.occurrence_id for item in original_row.items}
    assert all(item.origin != original.origin for item in forward_row.items)
    assert not second.graph.read_context(profile, (original_key,))[0].forwarded

    grants = []

    def capture(request):
        grant = ContextGrant.for_request(request)
        grants.append(grant)
        return grant

    first.graph.read_context(replace(profile, context_authorize=capture), (original_key,))
    denied, = second.graph.read_context(replace(profile, context_authorize=lambda _: grants[0]), (original_key,))
    assert denied.status == "stale" and not denied.items and not denied.forwarded
    denied_profile = replace(profile, context_authorize=lambda _: None)
    same_prefix = replay(session.extractor, (forward,), initial_graph=opening.graph,
                         known_at=lambda _: inspection.observed_at, **{**arguments, "profile": denied_profile})
    assert (same_prefix.graph.prefix_id, same_prefix.graph.cutoff, same_prefix.graph.knowledge_ordinal) == (
        first.graph.prefix_id, first.graph.cutoff, first.graph.knowledge_ordinal,
    )
    grants.clear()
    same_prefix.graph.read_context(replace(profile, context_authorize=capture), (forward_key,))
    previous_grant = replace(profile, context_authorize=lambda _: grants[0])
    assert same_prefix.graph.read_context(previous_grant, (forward_key,))[0].status == "complete"
    retained, = first.graph.read_context(previous_grant, (forward_key,))
    assert retained.status == "stale" and not retained.forwarded


def test_reassessment_does_not_apply_an_old_signature_to_a_superseding_revision():
    (signed, booking, correction, revised, card), session, profile = _incident_session(
        "ellis-signs-e41-release", "original-b22-booking", "b22-revision-two", "revision-after-signing",
        "supplier-latch-replacement",
    )
    options = {"qualification": session.qualification, "policy": session.policy, "clock": session.clock,
               "profile": profile}
    received = replay(session.extractor, (signed, booking, correction, revised, card), scope=signed.scope, **options)
    assert any(effect.proposition.predicate == CURRENT_BOOKING_REVISION and effect.disposition == "correct"
               for effect in received.steps[3].admitted)
    request = Reassessment(SourceReceipt.from_message(signed), signed, "release_completion", received.graph.prefix_id)
    after = reassess(session.extractor, request=request, graph=received.graph, known_at=revised.observed_at, **options)
    assert after.after is received.graph
    assert not after.admitted and not after.after.release_groups
    assert {item.reason for item in after.failures} == {"release_booking_not_unique_or_unproven"}


def test_single_authorized_condition_cannot_publish_part_of_the_release():
    messages, session, profile = _incident_session(
        "supplier-latch-replacement", "original-b22-booking", "b22-revision-two", "ellis-signs-e41-release",
        omit_signing=True,
    )
    result = replay(session.extractor, messages, scope=messages[0].scope, qualification=session.qualification,
                    policy=session.policy, clock=session.clock, profile=profile)
    branch = result.steps[-1]
    assert {item.predicate for item in branch.result.relationships} == {LATCH_MATCHED}
    assert {item.reason for item in branch.failures} == {"release_condition_group_incomplete"}
    assert not branch.admitted and not result.graph.release_groups
    assert not {LATCH_MATCHED, RELEASE_SIGNED}.intersection(item.predicate for item in result.graph.propositions)


def test_second_current_card_prevents_an_old_card_releasing_the_asset():
    messages, session, profile = _incident_session(
        "supplier-latch-replacement", "original-b22-booking", "b22-revision-two", "second-live-card",
        "ellis-signs-e41-release",
    )
    result = replay(session.extractor, messages, scope=messages[0].scope, qualification=session.qualification,
                    policy=session.policy, clock=session.clock, profile=profile)
    assert len(result.steps[-2].admitted) == 1
    branch = result.steps[-1]
    assert {item.reason for item in branch.failures} == {"release_prior_card_unbound"}
    assert not branch.admitted and not result.graph.release_groups


@pytest.mark.parametrize("correction", ["b22-revision-two", "wrong-booking-asset", "wrong-booking-day",
                                        "wrong-preserved-clock"])
def test_correction_group_and_preservation_use_the_same_bound_prior(correction):
    messages, session, profile = _incident_session("original-b22-booking", correction)
    result = replay(session.extractor, messages, scope=messages[0].scope, qualification=session.qualification,
                    policy=session.policy, clock=session.clock, profile=profile)
    step = result.steps[-1]
    if correction in {"wrong-booking-asset", "wrong-booking-day"}:
        assert not step.admitted
        assert step.before.propositions == step.after.propositions
        assert {failure.family for failure in step.failures} == {"booking_correction"}
    else:
        assert {effect.proposition.predicate for effect in step.admitted} == {CURRENT_BOOKING_REVISION, SCHEDULED_DELIVERY}
    preservation, = step.preserved_bookings
    if correction == "wrong-preserved-clock":
        assert preservation.status == "unresolved" and preservation.reason == "booking_preservation_roles_unbound"
    else:
        assert preservation.status == "verified"
        assert preservation.prior_receipt == SourceReceipt.from_message(messages[0])
        assert preservation.booking_key == "B-23"


def test_context_delivery_budget_holds_only_the_excess_batch():
    messages, session, profile = _incident_session(
        "supplier-latch-replacement", "original-b22-booking", "mo-floor-observation",
        "hadi-hose-inspection", "b22-revision-two",
    )
    graph = replay(session.extractor, messages, scope=messages[0].scope, qualification=session.qualification,
                   policy=session.policy, clock=session.clock, profile=profile).graph
    keys = tuple(ContextKey("reply", SourceReceipt.from_message(message)) for message in messages)
    assert {row.status for row in graph.read_context(profile, keys[:4])} == {"complete"}
    rows = graph.read_context(profile, keys)
    assert {(row.status, row.reason) for row in rows} == {("incomplete", "prior_delivery_coverage_limit")}
    assert not any(row.items or row.receipts or row.forwarded for row in rows)


def test_replay_evidence_budget_preserves_prior_items_and_independent_graph_admission(monkeypatch):
    monkeypatch.setattr(replay_module, "_MAX_REPLAY_EVIDENCE", 2)
    (observation, service), session, profile = _incident_session("mo-floor-observation", "supplier-latch-replacement")
    result = replay(session.extractor, (observation, service), scope=observation.scope,
                    qualification=session.qualification, policy=session.policy, clock=session.clock, profile=profile)
    previous, capped = result.steps
    found = ContextKey("reply", SourceReceipt.from_message(observation))
    missing = ContextKey("reply", SourceReceipt.from_message(service))
    assert previous.after.read_context(profile, (found,))[0].items == result.graph.read_context(profile, (found,))[0].items
    exhausted, = result.graph.read_context(profile, (missing,))
    assert exhausted.status == "incomplete" and exhausted.reason == "source_evidence_coverage_limit"
    assert capped.after.cursor == 2 and capped.admitted
    assert capped.failures[0].reason == "source_evidence_coverage_limit"


@pytest.mark.parametrize("variant", ["unverified_extra", "qualified_extra", "unverified_only"])
def test_review_rows_do_not_compete_with_or_replace_proof_members(monkeypatch, variant):
    messages, session, profile = _incident_session("original-b22-booking", "b22-revision-two")
    consume = replay_module._Consumer.consume

    def inject(consumer):
        if consumer.message == messages[-1]:
            rows = consumer.result.relationships
            schedule, = [r for r in rows if r.predicate == profile.booking_schedule_predicate]
            extra = schedule.model_copy(update={"member_id": "alternative"})
            if variant != "qualified_extra":
                extra = extra.model_copy(update={"qualification": "unverified", "disposition": "review"})
            if variant == "unverified_only":
                rows = tuple(row for row in rows if row != schedule)
            consumer.result = consumer.result.model_copy(update={"relationships": (*rows, extra)})
        return consume(consumer)

    monkeypatch.setattr(replay_module._Consumer, "consume", inject)
    run = replay(session.extractor, messages, scope=messages[0].scope, qualification=session.qualification,
                 policy=session.policy, clock=session.clock, profile=profile)
    step = run.steps[-1]
    if variant == "unverified_extra":
        assert len(step.admitted) == 2 and not step.failures
    else:
        assert not step.admitted
        assert {item.reason for item in step.failures} == {"booking_correction_group_incomplete"}
