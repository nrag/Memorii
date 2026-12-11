"""Exercise independent direct proof, issuer isolation and replay verification."""

import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from belief_extractor_eval_fixture import (
    MANIFESTS,
    SCOPE,
    SELECTION,
    ControlledTransport,
)
from belief_extractor_eval_notes import entity, envelope
from belief_worlds.replay import replay
from run_belief_extractor_evals import _controlled_failure_sdk

from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    ConversationLiteralForm,
    ConversationProofForm,
    ConversationProofIssuer,
    ConversationProofProfile,
    CountedInteger,
    EvidenceRule,
    QualificationPack,
    ScalarValue,
    SourceEgressPermit,
    SourceMessage,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import (
    BeliefAwareEntityExtractor,
)
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)

_CLOCK = datetime(2025, 11, 11, 16, tzinfo=UTC)
_LOCALES = {
    "en": ("is", "is not", "locked", "has a maximum load of", "not"),
    "es": ("está", "no está", "bloqueado", "admite una carga máxima de", "no"),
}


def _form(lang, kind, predicate, cue, *, value=None, unit=None, negator=None):
    return ConversationProofForm(language=lang, kind=kind, predicate=predicate, subject_type="equipment",
        cue_tokens=tuple(cue.split()), values=(ConversationLiteralForm(surface=value, normalized="locked"),) if value else (),
        units=(ConversationLiteralForm(surface=unit, normalized="kg"),) if unit else (), negator=negator)


def _pack(lang):
    positive, negative, label, measured, negator = _LOCALES[lang]
    return QualificationPack(conversation_proof=ConversationProofProfile(forms=(
        _form(lang, "attribute", "state", positive, value=label),
        _form(lang, "denial", "state", negative, value=label, negator=negator),
        _form(lang, "measurement", "maximum_load", measured, unit="kg"),
    )))


def _policy():
    predicates = ("state", "maximum_load")
    return BeliefPolicy(policy_id="proof-smoke", rules=tuple(
        EvidenceRule(scope=SCOPE, key=predicate, source_classes=("staff",)) for predicate in predicates
    ), conversation_issuers=tuple(
        ConversationProofIssuer(scope=SCOPE, predicate=predicate, issuer_namespace=actor,
                                source_classes=("staff",), actors=(actor,))
        for predicate in predicates for actor in ("north-depot", "south-depot")
    ))


def _message(text, lang, sequence, *, actor="north-depot", original=True):
    source_id = f"proof-message-{sequence}"
    origin = AttestedOrigin(origin_id=f"origin:{source_id}", occurrence_id=source_id if original else "earlier-delivery",
                            actor_id=actor, source_class="staff")
    return SourceMessage(source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(),
        text=text, scope=SCOPE, language=lang, observed_at=_CLOCK + timedelta(minutes=sequence),
        source_class="staff", actor_id=actor, origin=origin)


def _syntax(text, lang):
    matches = tuple(re.finditer(r"[\w-]+|[^\w\s]", text))
    label = _LOCALES[lang][2]
    root = next((index for index, match in enumerate(matches, 1) if match[0] == label), 2)
    unit = next((index for index, match in enumerate(matches, 1) if match[0] == "kg"), root)
    roles = {1: ("nsubj", root), root: ("root", 0)}
    modifiers = {_LOCALES[lang][4], "probably", "reportedly", "probablemente", "supuestamente"}
    tokens = []
    for index, match in enumerate(matches, 1):
        word = match[0]
        if word.isdecimal():
            role, head, upos = "nummod", unit, "NUM"
        else:
            role, head, upos = ("advmod", root, "ADV") if word in modifiers else ("dep", root, "X")
        role, head = roles.get(index, (role, head))
        tense = {"is": "Pres", "está": "Pres", "has": "Pres", "admite": "Pres", "may": "Pres",
                 "was": "Past", "will": "Fut"}.get(word)
        features = frozenset(("VerbForm=Fin", f"Tense={tense}")) if tense else frozenset()
        tokens.append(SyntaxToken(index, head, role, word, upos, features, *match.span()))
    return (SyntaxSentence(tuple(tokens), ()),)


def _extractor(lang, pack, policy, *, fallback=False, responses=None):
    transport = ControlledTransport(responses if responses is not None else [envelope((), ()) for _ in range(8)])
    local_calls = []

    def analyze(text, language):
        local_calls.append((text, language))
        return _syntax(text, language)

    def permit(message, model):
        return SourceEgressPermit(scope=message.scope, source_id=message.source_id, revision=message.revision,
                                  digest=message.digest, model=model, expires_at=_CLOCK + timedelta(minutes=1))

    extractor = BeliefAwareEntityExtractor(extractor=StanzaCandidateExtractor(analyze, fingerprints={lang: MANIFESTS[lang][1]}),
        manifests={lang: MANIFESTS[lang]}, selection_digest=SELECTION, model="controlled",
        credential_resolver=lambda: "controlled-key", sdk_factory=_controlled_failure_sdk if fallback else transport.sdk,
        processing_is_authorized=lambda message: message.scope == SCOPE, current_egress_permit=permit,
        qualification=pack, policy=policy, clock=lambda: _CLOCK)
    return extractor, local_calls


@pytest.mark.parametrize("lang", _LOCALES)
@pytest.mark.parametrize("fallback", (False, True))
def test_direct_proof_binds_labels_and_exact_quantities_once(lang, fallback):
    cue, _, label, measured, _ = _LOCALES[lang]
    pack, policy = _pack(lang), _policy()
    sut, calls = _extractor(lang, pack, policy, fallback=fallback)
    messages = (_message(f"ZX-39 {cue} {label}.", lang, 1), _message(f"ZX-39 {measured} 200 kg.", lang, 2))
    graph = replay(sut, messages, scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
    assert len(calls) == 2
    assert [step.source.source_diagnostics.fallback_attempted for step in graph.steps] == [fallback] * 2
    assert all(step.source.source_diagnostics.local_proof_analysis == "available" for step in graph.steps)
    assert [step.source.provider_dispatch_bounds.lower for step in graph.steps] == [3 if fallback else 1] * 2
    assert [actual.object for actual in graph.graph.propositions] == [
        ScalarValue(kind="label", value="locked"), ScalarValue(kind="integer", value=CountedInteger(amount=200, unit="kg")),
    ]
    assert len(graph.graph.entities) == 1 and graph.graph.entities[0].issuer_namespace == "north-depot"
    proof = graph.steps[1].source.relationships[0].conversation_proof
    assert proof is not None and proof.value.quote == "200" and proof.unit is not None and proof.unit.quote == "kg"
    assert proof.normalized == ScalarValue.model_validate_json(proof.normalized.model_dump_json())


@pytest.mark.parametrize("lang", _LOCALES)
def test_denial_compares_only_within_issuer_and_preserves_both_origins(lang):
    positive, negative, label, _, _ = _LOCALES[lang]
    pack, policy = _pack(lang), _policy()
    sut, _ = _extractor(lang, pack, policy)
    messages = (_message(f"ZX-39 {positive} {label}.", lang, 1),
                _message(f"ZX-39 {negative} {label}.", lang, 2, actor="south-depot"),
                _message(f"ZX-39 {negative} {label}.", lang, 3))
    run = replay(sut, messages, scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
    assert len(run.graph.entities) == 2 and len({item.entity_id for item in run.graph.entities}) == 2
    assert len(run.graph.propositions) == 2 and len(run.disputes) == 1
    assert {item.issuer_namespace for item in run.graph.entities} == {"north-depot", "south-depot"}
    assert run.steps[2].source.relationships[0].polarity == "negative"
    sides = run.disputes[0]
    assert {sides.prior.evidence.source_id, sides.asserted.evidence.source_id} == {messages[0].source_id, messages[2].source_id}


def test_proof_mutations_or_changed_profile_require_reextraction(monkeypatch):
    pack, policy = _pack("en"), _policy()
    sut, _ = _extractor("en", pack, policy)
    message = _message("ZX-39 is locked.", "en", 1)
    original_assess = sut.assess

    def remove_proof(resolved):
        result = original_assess(resolved)
        proposal, = result.relationships
        proposal = proposal.model_copy(update={"conversation_proof": None})
        return result.model_copy(update={"relationships": (proposal,)})

    with monkeypatch.context() as patch:
        patch.setattr(sut, "assess", remove_proof)
        run = replay(sut, (message,), scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
        assert not run.graph.propositions and run.steps[0].failures[0].reason == "conversation_proof_unverified"
    profile = pack.conversation_proof
    assert profile is not None
    other = QualificationPack(conversation_proof=ConversationProofProfile(forms=tuple(reversed(profile.forms))))
    run = replay(sut, (message,), scope=SCOPE, qualification=other, policy=policy, clock=lambda: _CLOCK)
    assert not run.graph.propositions and run.steps[0].failures[0].reason == "conversation_proof_unverified"


def test_valid_but_wrong_provider_hint_cannot_shadow_local_proof_members():
    pack, policy = _pack("en"), _policy()
    text = "ZX-39 is locked."
    payload = envelope((entity(1, "ZX-39", "park"),), actions=({
        "id": "conversation-proof:subject:0", "logical_action_id": "event:1", "action_anchor_quote": "locked",
        "assertion_quote": text, "state_label": "completed", "state_anchor_quote": "locked", "roles": [],
        "temporal_quotes": [],
    },))
    sut, _ = _extractor("en", pack, policy, responses=[payload])
    delivery = _message(text, "en", 1)
    run = replay(sut, (delivery,), scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
    stage = run.steps[0].source
    assert stage.source_diagnostics.origin == "luna"
    assert any(item.member_id == "conversation-proof:subject:0" for item in stage.relationships)
    assert any(item.member_id == "conversation-proof:subject:0:1" for item in stage.entities)
    assert run.graph.propositions[0].object == ScalarValue(kind="label", value="locked")
    assert run.graph.entities[0].proposed_type == "equipment"


@pytest.mark.parametrize("cue", ("may not be", "will not be", "was not"))
def test_enrolling_a_denial_cue_does_not_establish_current_tense_or_certainty(cue):
    form = _form("en", "denial", "state", cue, value="locked", negator="not")
    pack = QualificationPack(conversation_proof=ConversationProofProfile(forms=(form,)))
    sut, _ = _extractor("en", pack, _policy())
    source = sut.extract_source(_message(f"ZX-39 {cue} locked.", "en", 1))
    assert source.relationships == ()


@pytest.mark.parametrize(("lang", "cue"), (
    ("en", "is probably not"), ("en", "is not reportedly"),
    ("es", "probablemente no está"), ("es", "no está supuestamente"),
))
def test_enrolled_adverbial_variants_cannot_become_asserted_denials(lang, cue):
    _, _, label, _, negator = _LOCALES[lang]
    form = _form(lang, "denial", "state", cue, value=label, negator=negator)
    pack = QualificationPack(conversation_proof=ConversationProofProfile(forms=(form,)))
    sut, _ = _extractor(lang, pack, _policy())
    source = sut.extract_source(_message(f"ZX-39 {cue} {label}.", lang, 1))
    assert source.source_diagnostics.local_proof_analysis == "available"
    assert source.relationships == ()


@pytest.mark.parametrize("text,actor,original", (
    ("ZX-39 is locked?", "north-depot", True), ("Example. ZX-39 is locked.", "north-depot", True),
    ("ZX-39 is locked.", "north-depot", False), ("ZX-39 is locked.", "observer", True),
    ("ZX-39 has a maximum load of around 200 kg.", "north-depot", True),
    ("ZX-39 has a maximum load of 200 g.", "north-depot", True),
))
def test_closed_assertions_do_not_infer_unknown_or_unsupported_effects(text, actor, original):
    pack, policy = _pack("en"), _policy()
    sut, _ = _extractor("en", pack, policy)
    source = sut.extract_source(_message(text, "en", 1, actor=actor, original=original))
    assert source.relationships == ()
