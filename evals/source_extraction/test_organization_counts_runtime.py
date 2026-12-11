"""Direct class and replay checks for authenticated organization affiliations."""

import os
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from belief_extractor_eval_fixture import MANIFESTS, SCOPE, SELECTION, ControlledTransport
from belief_extractor_eval_notes import envelope
from belief_worlds.organization_roster import staffing_claims
from belief_worlds.producer import make_session
from belief_worlds.replay import replay

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    CountedInteger,
    EvidenceReference,
    OrganizationAffiliation,
    QualificationPack,
    ScalarValue,
    SourceEgressPermit,
    SourceMessage,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor

_CLOCK = datetime(2026, 2, 1, 8, tzinfo=UTC)
_ISSUER = "community-roster"
_ACTORS = ("coordinator", "manager")
_COUNT = "year_round_staff_count"
_SEASONAL = "seasonal_harvest_crew_count"


def _affiliation(actor=_ACTORS[0], company="willow-company", *, scope=SCOPE, **updates):
    source_id = f"roster:{actor}:{company}"
    evidence = EvidenceReference(evidence_id=source_id, scope=scope, source_id=source_id, revision="1",
                                 digest=sha256(source_id.encode()).hexdigest(), source_class="organization_roster")
    return OrganizationAffiliation(actor_id=actor, scope=scope, issuer_namespace=_ISSUER, organization_id=company,
                                   organization_name=company.replace("-", " ").title(), evidence=evidence,
                                   known_at=_CLOCK, valid_from=_CLOCK).model_copy(update=updates)


def _policy(affiliations):
    profile, issuers, rules = staffing_claims(SCOPE, _ACTORS[0], _ISSUER)
    pack = QualificationPack(conversation_proof=profile)
    policy = BeliefPolicy(policy_id="organization-claims-test", organization_affiliations=affiliations,
                          rules=tuple(rule.model_copy(update={"record_actors": _ACTORS}) for rule in rules),
                          conversation_issuers=tuple(issuer.model_copy(update={"actors": _ACTORS}) for issuer in issuers))
    return pack, policy


def _message(text, sequence=1, *, actor=_ACTORS[0], language="en", original=True):
    source_id = f"update-{sequence}"
    origin = AttestedOrigin(origin_id=f"origin:{source_id}", occurrence_id=source_id if original else "earlier-message",
                            source_class="staff", actor_id=actor)
    return SourceMessage(source_id=source_id, revision="1", digest=sha256(text.encode()).hexdigest(),
                         text=text, scope=SCOPE, language=language, actor_id=actor,
                         observed_at=_CLOCK + timedelta(minutes=sequence), source_class="staff", origin=origin)


def _syntactic_count(text, _language):
    words = tuple(re.finditer(r"[^\s.!?]+|[.!?]", text))
    count = next((index for index, word in enumerate(words, 1) if word[0].isdigit()), 3)
    unit = len(words) - 1 if words[-1][0] == "." else len(words)
    tokens = []
    for index, word in enumerate(words, 1):
        role, head, tag, features = "dep", 2, "X", ()
        if index == 1:
            role, tag, features = "nsubj", "PRON", ("Person=1", "Number=Plur")
        elif index == 2:
            role, head, tag, features = "root", 0, "VERB", ("VerbForm=Fin", "Tense=Pres", "Mood=Ind")
        elif index == count:
            role, head, tag, features = "nummod", unit, "NUM", ("NumType=Card",)
        elif index == unit:
            role, tag = "obj", "NOUN"
        tokens.append(SyntaxToken(index, head, role, word[0].casefold(), tag, frozenset(features), *word.span()))
    return (SyntaxSentence(tuple(tokens), ()),)


def _sut(affiliations):
    pack, policy = _policy(affiliations)
    transport = ControlledTransport([envelope((), ()) for _ in range(8)])

    def permit(message, model):
        return SourceEgressPermit(scope=message.scope, source_id=message.source_id, revision=message.revision,
                                  digest=message.digest, model=model, expires_at=_CLOCK + timedelta(minutes=1))

    extractor = BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(_syntactic_count, fingerprints={"en": MANIFESTS["en"][1]}),
        manifests={"en": MANIFESTS["en"]}, selection_digest=SELECTION, model="controlled",
        credential_resolver=lambda: "controlled-key", sdk_factory=transport.sdk,
        processing_is_authorized=lambda message: message.scope == SCOPE, current_egress_permit=permit,
        qualification=pack, policy=policy, clock=lambda: _CLOCK,
    )
    return extractor, pack, policy


@pytest.mark.parametrize("enrollments", (
    (),
    (_affiliation(actor=_ACTORS[1]),),
    (_affiliation(scope="another-office"),),
    (_affiliation(issuer_namespace="different-roster"),),
    (_affiliation(known_at=_CLOCK + timedelta(hours=1)),),
    (_affiliation(valid_from=_CLOCK + timedelta(hours=1)),),
    (_affiliation(valid_until=_CLOCK + timedelta(seconds=30)),),
    (_affiliation(), _affiliation(company="second-company")),
))
def test_unresolvable_affiliations_never_supply_a_company(enrollments):
    sut, pack, policy = _sut(enrollments)
    run = replay(sut, (_message("We have 27 year-round staff."),),
                 scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
    assert not run.steps[0].source.relationships
    assert not run.graph.entities and not run.graph.propositions


@pytest.mark.parametrize("text,original", (
    ("We have 27 year-round staff?", True),
    ("'We have 27 year-round staff.'", True),
    ("Example. We have 27 year-round staff.", True),
    ("The applicant said this. We have 27 year-round staff.", True),
    ("We have about 27 year-round staff.", True),
    ("We have 27 year-round staff or fewer.", True),
    ("We have 27 year-round staff and may hire more.", True),
    ("We do not have 27 year-round staff.", True),
    ("We have 27 year-round staff.", False),
))
def test_nonasserted_or_forwarded_count_is_not_qualified(text, original):
    sut, _, _ = _sut((_affiliation(),))
    assert not sut.extract_source(_message(text, original=original)).relationships


def test_unenrolled_source_class_cannot_use_organization_affiliation():
    sut, _, _ = _sut((_affiliation(),))
    message = _message("We have 27 year-round staff.")
    assert message.origin is not None
    foreign = message.model_copy(update={"source_class": "customer", "origin": message.origin.model_copy(
        update={"source_class": "customer"},
    )})
    assert not sut.extract_source(foreign).relationships


def test_org_identity_remains_known_after_first_speaker_leaves():
    first = _affiliation(valid_until=_CLOCK + timedelta(seconds=90))
    later = _affiliation(actor=_ACTORS[1], valid_from=_CLOCK + timedelta(seconds=90))
    sut, pack, policy = _sut((first, later))
    messages = (_message("We have 27 year-round staff."),
                _message("We have 27 year-round staff.", 2, actor=_ACTORS[1]))
    run = replay(sut, messages, scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
    assert len(run.graph.entities) == 1 and run.graph.entities[0].name == "Willow Company"
    assert len(run.graph.propositions) == 1
    assert [step.admitted[0].disposition for step in run.steps] == ["add", "attach_evidence"]
    assert run.graph.entities[0].key_evidence == first.evidence
    assert run.graph.propositions[0].evidence[-1].source_id == messages[-1].source_id


def test_org_issuer_and_roster_evidence_are_rechecked_at_admission(monkeypatch):
    first = _affiliation(company="juniper-company")
    sut, pack, policy = _sut((first,))
    original_assess = sut.assess

    def change_enrollment(resolved):
        result = original_assess(resolved)
        proposal, = result.relationships
        assert proposal.conversation_proof is not None
        wrong = proposal.conversation_proof.model_copy(update={"affiliation": _affiliation()})
        return result.model_copy(update={"relationships": (proposal.model_copy(update={"conversation_proof": wrong}),)})

    monkeypatch.setattr(sut, "assess", change_enrollment)
    run = replay(sut, (_message("We have 27 year-round staff."),),
                 scope=SCOPE, qualification=pack, policy=policy, clock=lambda: _CLOCK)
    assert not run.graph.entities and not run.graph.propositions
    assert run.steps[0].failures[0].reason == "conversation_proof_unverified"


@pytest.mark.parametrize(("language", "assertions", "lead_ins", "unsafe", "value_quotes"), (
    (
        "en",
        ("We have 21 year-round staff and four seasonal crew coming in for harvest.", "We have 21 year-round staff."),
        ("Staffing update.", "Roster briefing."),
        (
            "We have 21 year-round staff. That number is wrong.",
            "We have 21 year-round staff. Correction: 20.",
            "To clarify, this was only a test. We have 21 year-round staff.",
            "We have 20 year-round staff. We have 21 year-round staff.",
            "Speaking for the loading team only. We have 21 year-round staff.",
            "Quick update on our smaller depot. We have 21 year-round staff.",
        ),
        ("21", "four"),
    ),
    (
        "es",
        ("Nosotros tenemos 21 empleados permanentes y cuatro temporeros para la cosecha.",
         "Nosotros tenemos 21 empleados permanentes."),
        ("Datos de personal.", "Resumen de la plantilla."),
        (
            "Nosotros tenemos 21 empleados permanentes. Esa cifra es incorrecta.",
            "Nosotros tenemos 21 empleados permanentes. Corrección: 20.",
            "Esto era solamente una prueba. Nosotros tenemos 21 empleados permanentes.",
            "Nosotros tenemos 20 empleados permanentes. Nosotros tenemos 21 empleados permanentes.",
            "Hablo en nombre del equipo de carga. Nosotros tenemos 21 empleados permanentes.",
            "Actualización sobre nuestro almacén pequeño. Nosotros tenemos 21 empleados permanentes.",
        ),
        ("21", "cuatro"),
    ),
))
def test_real_stanza_qualifies_closing_counts_and_withholds_unresolved_context(
    language, assertions, lead_ins, unsafe, value_quotes,
):
    config, assets = os.environ.get("MEMORII_STANZA_CANDIDATE_CONFIG"), os.environ.get("MEMORII_STANZA_ASSETS")
    if config is None or assets is None:
        pytest.skip("Pinned bilingual Stanza assets are required")
    affiliation = _affiliation(company="copper-market")
    profile, issuers, rules = staffing_claims(SCOPE, affiliation.actor_id, affiliation.issuer_namespace)
    cases = ((unsafe[0], None, ()), (f"{lead_ins[0]} {assertions[0]}", assertions[0], (_COUNT, _SEASONAL)),
             (unsafe[1], None, ()), (f"{lead_ins[1]} {assertions[1]}", assertions[1], (_COUNT,)),
             *((text, None, ()) for text in unsafe[2:]))
    messages = tuple(_message(text, index, language=language) for index, (text, _, _) in enumerate(cases, start=1))
    session = make_session(
        messages, scope=SCOPE, language=language, correction_actors=(), backend="fallback", model="controlled",
        config=Path(config), assets=Path(assets), conversation_proof=profile,
        conversation_issuers=issuers, record_policy=rules, organization_affiliations=(affiliation,),
    )
    run = replay(session.extractor, messages, scope=SCOPE, qualification=session.qualification,
                 policy=session.policy, clock=session.clock)
    assert len(run.graph.entities) == 1 and run.graph.entities[0].name == "Copper Market"
    graph = {item.predicate: item for item in run.graph.propositions}
    assert {key: item.object for key, item in graph.items()} == {
        _COUNT: ScalarValue(kind="integer", value=CountedInteger(amount=21, unit="person")),
        _SEASONAL: ScalarValue(kind="integer", value=CountedInteger(amount=4, unit="person")),
    }
    for step, (text, assertion, expected_predicates) in zip(run.steps, cases, strict=True):
        assert step.source.source_diagnostics.fallback_attempted
        proofs = tuple(item.conversation_proof for item in step.source.relationships if item.conversation_proof)
        if assertion is None:
            assert not proofs and not step.admitted
            continue
        assert {item.proposition.predicate for item in step.admitted} == set(expected_predicates)
        assert tuple(proof.value.quote for proof in proofs) == value_quotes[:len(expected_predicates)]
        assert all(proof.assertion.quote == assertion == text[proof.assertion.start:proof.assertion.end]
                   for proof in proofs)
        assert all(proof.affiliation == affiliation for proof in proofs)
        assert proofs[0].interval.start == step.message.observed_at
        if _SEASONAL in expected_predicates:
            assert proofs[1].interval.precision == "unknown"
