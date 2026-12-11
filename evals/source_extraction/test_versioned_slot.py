"""Exercise attested versioned slots with a separate declared record form."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from belief_extractor_eval_fixture import MANIFESTS, SCOPE, SELECTION, ControlledTransport
from belief_extractor_eval_notes import envelope
from belief_worlds.replay import replay

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    ConversationProofIssuer,
    EffectiveInterval,
    EvidenceRule,
    QualificationPack,
    ScalarValue,
    SourceEgressPermit,
    SourceMessage,
    VersionedDatetime,
    VersionedSlotRule,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor

_NOW = datetime(2026, 2, 2, 13, tzinfo=UTC)
_SLOT = "current_studio_session"
_PREDICATE = "studio_session_revision"
_KEY = r"(?P<subject>[A-Z]{2,5}_[0-9]+)"
_DAY = r"(?P<day>\d{4}-\d{2}-\d{2})"
_VALUE = r"(?P<value>\d{2}:\d{2})"
_REVISION = r"(?P<revision>\d+)"
_ALLOWED = ("library-desk", "campus-desk")


def _pack():
    args = {"language": "en", "predicate": _PREDICATE, "slot": _SLOT, "subject_type": "studio_session",
            "subject_group": "subject", "revision_group": "revision", "date_group": "day", "value_group": "value"}
    return QualificationPack(versioned_slots=(
        VersionedSlotRule(**args, source_class="signed-record",
            pattern=rf"Session {_KEY} issued as edition {_REVISION} for {_DAY} at {_VALUE}\."),
        VersionedSlotRule(**args, source_class="signed-amendment",
            pattern=(rf"Session {_KEY} switches to edition {_REVISION} for {_DAY} at {_VALUE}\. "
                     r"Keep edition (?P<prior>\d+) previously on (?P<old_day>\d{4}-\d{2}-\d{2}) "
                     r"at (?P<old_value>\d{2}:\d{2}) in the record\."),
            previous_revision_group="prior", previous_date_group="old_day", previous_value_group="old_value"),
    ))


def _policy(*, correction_actors=_ALLOWED):
    classes = ("signed-record", "signed-amendment")
    return BeliefPolicy(policy_id="studio-records", rules=(EvidenceRule(
        scope=SCOPE, key=_SLOT, source_classes=classes, record_actors=_ALLOWED, correction_actors=correction_actors,
    ),), conversation_issuers=tuple(ConversationProofIssuer(
        scope=SCOPE, predicate=_PREDICATE, issuer_namespace=actor, actors=(actor,), source_classes=classes,
    ) for actor in _ALLOWED))


def _message(text, minute, *, actor="library-desk", source_class="signed-record", copied=False):
    source_id = f"studio-record:{minute}"
    origin = AttestedOrigin(origin_id=f"receipt:{source_id}", occurrence_id="earlier-record" if copied else source_id,
                            source_class=source_class, actor_id=actor)
    return SourceMessage(source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(), text=text,
        observed_at=_NOW + timedelta(minutes=minute), scope=SCOPE, language="en", actor_id=actor,
        timezone="America/Chicago", source_class=source_class, origin=origin)


def _original(minute=1, *, subject="ARTS_49", time="09:00", revision=1, **options):
    return _message(f"Session {subject} issued as edition {revision} for 2026-02-14 at {time}.", minute, **options)


def _replace(minute, *, subject="ARTS_49", revision=2, prior=1, old="09:00", time="10:00", day="2026-02-15",
             source_class="signed-amendment", **options):
    return _message(f"Session {subject} switches to edition {revision} for {day} at {time}. "
                    f"Keep edition {prior} previously on 2026-02-14 at {old} in the record.",
                    minute, source_class=source_class, **options)


def _runner(pack, policy):
    controlled = ControlledTransport([envelope((), ()) for _ in range(16)])
    return BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(lambda text, language: (), fingerprints={"en": MANIFESTS["en"][1]}),
        manifests=MANIFESTS, selection_digest=SELECTION, model="controlled", credential_resolver=lambda: "controlled-key",
        sdk_factory=controlled.sdk, processing_is_authorized=lambda message: message.scope == SCOPE,
        current_egress_permit=lambda message, model: SourceEgressPermit(
            scope=SCOPE, source_id=message.source_id, revision=message.revision, digest=message.digest,
            model=model, expires_at=_NOW + timedelta(minutes=1),
        ), qualification=pack, policy=policy, clock=lambda: _NOW,
    )


def _replay(*messages, pack=None, policy=None, initial_graph=None, mutate=None):
    pack, policy = pack or _pack(), policy or _policy()
    extractor = _runner(pack, policy)
    if mutate is not None:
        original = extractor.extract_source
        extractor.extract_source = lambda message: mutate(original(message))
    return replay(extractor, messages, scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _NOW,
                  initial_graph=initial_graph)


def _current(run, message):
    names = {entity.entity_id: entity.distinguishing_key for entity in run.graph.entities}
    return {names[row.subject_id]: row for row in run.graph.read_propositions(scope=SCOPE, effective_at=message.observed_at)}


def test_correction_retires_exact_current_version_and_does_not_touch_other_scoped_slot():
    original, separate, correction = _original(), _original(2, subject="MEDIA_8", revision=3), _replace(3)
    run = _replay(original, separate, correction, correction)
    old, = run.steps[0].admitted
    unaffected, = run.steps[1].admitted
    effect, = run.steps[2].admitted
    assert effect.disposition == "correct" and effect.predecessor == old.proposition
    assert _current(run, correction) == {"ARTS_49": effect.proposition, "MEDIA_8": unaffected.proposition}
    assert effect.proposition.object == ScalarValue(kind="versioned_datetime",
        value=VersionedDatetime(revision=2, value=datetime(2026, 2, 15, 16, tzinfo=UTC)))
    assert effect.proposition.object == ScalarValue.model_validate_json(effect.proposition.object.model_dump_json())
    assert _current(run, original)["ARTS_49"].object == old.proposition.object
    assert any(row.lifecycle == "superseded" and row.version_id == old.proposition.version_id for row in run.graph.history)
    assert not run.steps[3].admitted and len(run.graph.entities) == 2


@pytest.mark.parametrize("correction", (
    _replace(2, old="08:00"), _replace(2, prior=4, revision=5), _replace(2, actor="campus-desk"),
    _replace(2, copied=True), _replace(2, source_class="signed-record"), _replace(2, actor="visiting-user"),
    _replace(2, subject="MEDIA_8"),
))
def test_stale_foreign_ineligible_or_inexact_predecessor_keeps_prior_intact(correction):
    run = _replay(_original(), correction)
    assert not run.steps[-1].admitted
    assert _current(run, correction)["ARTS_49"].object.value.revision == 1
    assert not run.graph.history


def test_cold_correction_and_missing_correction_authority_are_noops():
    correction = _replace(2)
    assert not _replay(correction).graph.propositions
    run = _replay(_original(), correction, policy=_policy(correction_actors=()))
    assert len(run.graph.propositions) == 1 and not run.steps[-1].admitted


def test_later_correction_against_retired_revision_never_replaces_intervening_revision():
    intervening, stale = _replace(2, revision=3), _replace(3)
    run = _replay(_original(), intervening, stale)
    assert run.steps[1].admitted and not run.steps[-1].admitted
    assert _current(run, stale)["ARTS_49"].object.value.revision == 3


@pytest.mark.parametrize("conflicting", (False, True))
def test_future_effective_or_competing_slot_cannot_be_replaced(conflicting):
    graph = _replay(_original()).graph
    head, = graph._versions
    later = replace(head, proposition=head.proposition.model_copy(update={
        "proposition_id": "prospective", "version_id": "prospective-version",
        "interval": EffectiveInterval.current(_NOW + timedelta(hours=1)),
    }))
    graph = replace(graph, _versions=(head, later) if conflicting else (later,))
    run = _replay(_replace(2), initial_graph=graph)
    assert not run.steps[0].admitted
    assert run.graph._versions == graph._versions


def test_consumer_rechecks_old_value_against_literal_source_spans_after_resolution():
    correct_predecessor = _replay(_original()).graph.propositions[0].object

    def swap(stage):
        return stage.model_copy(update={"entities": tuple(
            item.model_copy(update={"literal": correct_predecessor}) if item.literal is not None else item
            for item in stage.entities)})

    run = _replay(_original(), _replace(2, old="08:00"), mutate=swap)
    assert not run.steps[-1].admitted
    assert any(failure.reason == "versioned_slot_predecessor_unbound" for failure in run.steps[-1].failures)


def test_delayed_first_declaration_does_not_overlap_already_admitted_head():
    pack, policy = _pack(), _policy()
    form = pack.versioned_slots[0]
    declaration = form.model_copy(update={"slot": "studio_hold", "predicate": "studio_hold_revision",
                                          "pattern": form.pattern.replace("Session", "Hold")})
    pack = QualificationPack(versioned_slots=(*pack.versioned_slots, declaration))
    policy = BeliefPolicy(policy_id=policy.policy_id, rules=(*policy.rules,
        policy.rules[0].model_copy(update={"key": declaration.slot})), conversation_issuers=(*policy.conversation_issuers,
        policy.conversation_issuers[0].model_copy(update={"predicate": declaration.predicate})))
    first = _message("Hold ARTS_49 issued as edition 1 for 2026-02-14 at 09:00.", 1)
    newer = _original(3, revision=2, time="11:00")
    delayed = _original(2)
    run = _replay(first, newer, delayed, pack=pack, policy=policy)
    assert run.steps[0].admitted and run.steps[1].admitted and not run.steps[2].admitted
    assert [item.reason for item in run.steps[2].failures] == ["versioned_slot_already_defined"]
    assert [row.object.value.revision for row in run.graph.propositions if row.slot == _SLOT] == [2]
