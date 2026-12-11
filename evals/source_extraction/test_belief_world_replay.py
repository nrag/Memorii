"""Replay real controlled-provider output through the world fixture."""

from datetime import timedelta

import pytest
from belief_extractor_eval_fixture import (
    NOW,
    SCOPE,
    class_under_test,
    message,
    rule_pack,
)
from belief_extractor_eval_notes import NOTES, entity, envelope, relation
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    EffectiveInterval,
    EvidenceRule,
)
from test_belief_aware_extractor import _correction

from evals.source_extraction.belief_worlds.replay import ReplayInputError, replay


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
    sut, control = class_under_test(note, payload, payload, payload, payload)
    run = _run(sut, note, (original, corroboration, copy, original))

    first, second, third, fourth = run.steps
    assert [effect.disposition for effect in first.admitted] == ["add"]
    assert [effect.disposition for effect in second.admitted] == ["attach_evidence"]
    assert second.admitted[0].predecessor == first.admitted[0].proposition
    assert third.admitted == fourth.admitted == ()
    assert [failure.reason for failure in third.failures] == ["origin_already_recorded"]
    assert run.graph.propositions == (second.admitted[0].proposition,)
    person = next(item for item in run.graph.entities if item.distinguishing_key == "E-28")
    assert person.evidence.span.quote == note.person
    assert person.key_evidence.span.quote == "E-28"
    assert [entry.source_id for entry in run.graph.propositions[0].evidence] == ["original", "independent"]
    assert [entry.source_id for entry in run.graph.history[0].evidence] == ["original"]
    assert [action for action, _ in control.events].count("sdk") == 4
    assert all(step.source.provider_dispatch_bounds.lower == step.result.provider_dispatch_bounds.upper == 1
               for step in run.steps)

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
