"""Exercise the direct class with real Stanza and fresh bilingual claims."""

import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest
from belief_worlds.producer import make_session
from belief_worlds.replay import replay

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    ConversationLiteralForm,
    ConversationProofForm,
    ConversationProofIssuer,
    ConversationProofProfile,
    CountedInteger,
    EvidenceRule,
    SourceMessage,
)

CONFIG = os.environ.get("MEMORII_STANZA_CANDIDATE_CONFIG")
ASSETS = os.environ.get("MEMORII_STANZA_ASSETS")
pytestmark = pytest.mark.skipif(not CONFIG or not ASSETS, reason="selected real Stanza assets are required")

_STATE = "seal_state"
_LOAD = "maximum_load"
_SCOPE = "lifting-equipment-training-facility"
_ISSUER = "equipment-custodian"
_SOURCE_CLASS = "equipment_observation"
_ACTOR = "closing-inspector"


def _profile() -> ConversationProofProfile:
    forms = []
    for language, state_cue, measurement_cue, denial_cue, state, negator in (
        ("en", ("is",), ("has", "a", "maximum", "load", "of"), ("is", "not"), "sealed", "not"),
        ("es", ("está",), ("tiene", "una", "carga", "máxima", "de"), ("no", "está"), "sellado", "no"),
    ):
        literal = ConversationLiteralForm(surface=state, normalized="sealed")
        forms.extend((
            ConversationProofForm(language=language, kind="attribute", predicate=_STATE, subject_type="equipment",
                                  cue_tokens=state_cue, values=(literal,)),
            ConversationProofForm(language=language, kind="measurement", predicate=_LOAD, subject_type="equipment",
                                  cue_tokens=measurement_cue, units=(ConversationLiteralForm(surface="kg", normalized="kg"),)),
            ConversationProofForm(language=language, kind="denial", predicate=_STATE, subject_type="equipment",
                                  cue_tokens=denial_cue, negator=negator, values=(literal,)),
        ))
    return ConversationProofProfile(forms=tuple(forms))


_CASES = (
    ("en", "LD-57 is sealed.", (_STATE, "positive", "sealed")),
    ("en", "LD-57 has a maximum load of 310 kg.", (_LOAD, "positive", CountedInteger(amount=310, unit="kg"))),
    ("en", "LD-57 is not sealed.", (_STATE, "negative", "sealed")),
    ("en", "Is LD-57 sealed?", None),
    ("en", "If LD-57 is sealed, update the inspection log.", None),
    ("en", "LD-57 has a maximum load of about 310 kg.", None),
    ("es", "PL-84 está sellado.", (_STATE, "positive", "sealed")),
    ("es", "PL-84 tiene una carga máxima de 420 kg.", (_LOAD, "positive", CountedInteger(amount=420, unit="kg"))),
    ("es", "PL-84 no está sellado.", (_STATE, "negative", "sealed")),
    ("es", "¿Está sellado PL-84?", None),
    ("es", "Si PL-84 está sellado, avisa al supervisor.", None),
    ("es", "PL-84 tiene una carga máxima de aproximadamente 420 kg.", None),
)


def _message(language, text, source_id, *, hour=13):
    return SourceMessage(
        source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(), text=text,
        observed_at=datetime(2025, 5, 18, hour, tzinfo=UTC), scope=_SCOPE, language=language,
        actor_id=_ACTOR, source_class=_SOURCE_CLASS, origin=AttestedOrigin(
            origin_id=source_id, occurrence_id=source_id, actor_id=_ACTOR, source_class=_SOURCE_CLASS,
        ),
    )


def _execute(*messages):
    policy = tuple(EvidenceRule(scope=_SCOPE, key=predicate, source_classes=(_SOURCE_CLASS,))
                   for predicate in (_STATE, _LOAD))
    issuers = tuple(ConversationProofIssuer(scope=_SCOPE, predicate=predicate, issuer_namespace=_ISSUER,
                    source_classes=(_SOURCE_CLASS,), actors=(_ACTOR,)) for predicate in (_STATE, _LOAD))
    session = make_session(
        messages, scope=_SCOPE, language=messages[0].language, correction_actors=(), backend="fallback", model="gpt-6-luna",
        config=Path(CONFIG), assets=Path(ASSETS), conversation_proof=_profile(), conversation_issuers=issuers,
        record_policy=policy,
    )
    return replay(
        session.extractor, messages, scope=_SCOPE,
        qualification=session.qualification, policy=session.policy, clock=session.clock,
    )


@pytest.mark.parametrize(("language", "text", "expected"), _CASES)
def test_real_stanza_qualification_of_fresh_direct_claims(language, text, expected):
    result = _execute(_message(language, text, "observation"))
    step, = result.steps
    assert step.source.source_diagnostics.fallback_attempted
    assert step.source.provider_dispatch_bounds.lower == step.source.provider_dispatch_bounds.upper == 3
    if expected is None:
        assert not step.admitted
        assert not result.graph.propositions
        return
    effect, = step.admitted
    claim = effect.proposition
    assert (claim.predicate, claim.polarity, claim.object.value) == expected
    assert claim.evidence[0].span.quote == text
    subject, = result.graph.entities
    assert subject.issuer_namespace == _ISSUER


@pytest.mark.parametrize(("language", "earlier", "unrelated", "later"), (
    ("en", "RH-76 is sealed.", "RH-14 is sealed.", "RH-76 is not sealed."),
    ("es", "DF-28 está sellado.", "DF-69 está sellado.", "DF-28 no está sellado."),
))
def test_same_later_denial_depends_on_the_correct_scoped_earlier_claim(language, earlier, unrelated, later):
    latter = _message(language, later, "recheck")
    warm = _execute(_message(language, earlier, "initial", hour=12), latter)
    alternate = _execute(_message(language, unrelated, "initial", hour=12), latter)
    earlier_effect, = warm.steps[0].admitted
    final = warm.steps[-1]
    alternate_final = alternate.steps[-1]
    assert final.source.message == alternate_final.source.message == latter
    warm_claim, = (item for item in final.result.relationships if item.conversation_proof is not None)
    alternate_claim, = (item for item in alternate_final.result.relationships if item.conversation_proof is not None)
    assert {item.version_id for item in warm_claim.compared} == {earlier_effect.proposition.version_id}
    assert warm_claim.assessment.projected_status == "disputed"
    assert not final.admitted
    assert len(warm.graph.disputes) == 1
    assert not alternate_claim.compared
    assert alternate_claim.assessment.projected_status == "supported"
    assert len(alternate_final.admitted) == 1
    assert not alternate.graph.disputes
