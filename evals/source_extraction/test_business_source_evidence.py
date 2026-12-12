"""Independent renamed controls for attributed roles, scoped records and replay."""

from datetime import UTC, datetime
from hashlib import sha256

import pytest
from belief_extractor_eval_fixture import MANIFESTS, NOW, SELECTION, ControlledTransport
from belief_extractor_eval_notes import entity, envelope, relation
from belief_worlds.conversation_forms import DISPATCH_BOOKING, booking_revision_rules, conversation_source_evidence
from belief_worlds.producer import make_session
from belief_worlds.replay import replay
from in_memory_belief_graph import InMemoryBeliefGraph
from pydantic import ValidationError

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    BusinessEvidenceProfile,
    BusinessStatement,
    ConversationProofIssuer,
    EvidenceRule,
    QualificationPack,
    SourceMessage,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor

_SCOPE = "rental-trial"
_ACTOR = "desk-operator"
_CLASS = "regional-register"


def _message(text, language="en", *, source="notice", actor=_ACTOR, original=None):
    return SourceMessage(
        source_id=source, revision="1", digest=sha256(text.encode()).hexdigest(), text=text, language=language,
        observed_at=datetime(2026, 1, 2, 16, tzinfo=UTC), scope=_SCOPE, timezone="Europe/Madrid",
        actor_id=actor, source_class=_CLASS, origin=AttestedOrigin(
            origin_id="record", occurrence_id=original or source, actor_id=actor, source_class=_CLASS,
        ),
    )


def _profile(language="en", **kwargs):
    return BusinessEvidenceProfile(
        scope=_SCOPE, language=language, source_classes=(_CLASS,), actor_issuer_namespace="trial-actor", **kwargs,
    )


def _session(message, *, profile=None, predicate=None, issuer=None):
    return make_session(
        (message,), scope=_SCOPE, language=message.language, correction_actors=(), backend="controlled", model="test",
        business_profile=profile,
        record_policy=(EvidenceRule(scope=_SCOPE, key=predicate, source_classes=(_CLASS,), record_actors=(_ACTOR,)),)
        if predicate else (),
        conversation_issuers=(ConversationProofIssuer(
            scope=_SCOPE, predicate=issuer, actors=(_ACTOR,), source_classes=(_CLASS,), issuer_namespace="trial-ledger",
        ),) if issuer else (),
    )


def _read(message):
    extractor = _session(message, profile=_profile(message.language)).extractor
    source = extractor.extract_source(message)
    assert source.source_diagnostics.source_evidence_analysis == "available"
    assert not source.relationships
    for item in source.source_evidence:
        assert extractor.verify_source_evidence(message, item)
        assert all(message.text[span.start:span.end] == span.quote for span in item.spans)
        assert item.statement is None
        assert item.business_statement.actor.actor_id == message.actor_id
    return [item.business_statement for item in source.source_evidence]


@pytest.mark.parametrize(("language", "text", "expected"), (
    ("en", "Birch supplies chains and spare wheels, and Maple provides fans and carts.",
     [("Birch", "chains", "spare wheels"), ("Maple", "fans", "carts")]),
    ("es", "Álamo suministra motores y cables, y Río Azul provee tornillos y palas.",
     [("Álamo", "motores", "cables"), ("Río Azul", "tornillos", "palas")]),
    ("en", "Maple handles pulleys and lifting straps.", [("Maple", "pulleys", "lifting straps")]),
))
def test_product_roles_follow_their_own_vendor(language, text, expected):
    statements = _read(_message(text, language))
    assert all(statement.kind == "supply" for statement in statements)
    assert [tuple(item.span.quote for item in statement.roles) for statement in statements] == expected


@pytest.mark.parametrize(("language", "text", "ordered"), (
    ("en", "Elm and Fog are the two largest accounts in descending order.", ("Elm", "Fog")),
    ("en", "Fog, Ash, Sky, and Elm are our 4 top accounts in that order.", ("Fog", "Ash", "Sky", "Elm")),
    ("es", "Cielo, Sol y Mar son nuestras tres cuentas principales en ese orden.", ("Cielo", "Sol", "Mar")),
))
def test_each_rank_needs_exact_order_cue_and_cardinality(language, text, ordered):
    rows = _read(_message(text, language))
    assert [(s.ordinal, s.roles[0].span.quote) for s in rows] == list(enumerate(ordered, 1))
    assert all(s.kind == "ranking" and s.roles[1].role == "cue" for s in rows)


@pytest.mark.parametrize(("language", "text", "kinds"), (
    ("en", "We lease audio equipment from the Meadow yard. Both serve Lake County.",
     ["single_site_operation", "territory"]),
    ("es", "Nosotros alquilamos bicicletas desde el taller de Évora y el almacén de Lugo. Ambos cubren Galicia.",
     ["site_operation", "territory"]),
    ("en", "I am Pilar, the Deer Run loading supervisor. When I accept a load by radio, I log it on the board.",
     ["loading_lead", "board_practice"]),
    ("en", "I examined the cables on UT-72 in bay 17. They were intact at 15:05. I did not verify the latch serial.",
     ["inspection_bay", "serial_unverified"]),
    ("en", "We still own the loan generators and bill for the days you use them, 45 days from the monthly statement. "
     "You may rent the loan machines to approved customers after your depot clears them.", ["loan_terms", "loan_permission"]),
    ("en", "We still own the carts on loan to Orchard Works and bill for the days you use them, "
     "30 days from our monthly statement.", ["loan_terms"]),
    ("en", "For tomorrow's TN-65 delivery, use the rear gate near the red wall. I will text Sue when the truck leaves.",
     ["visit_route", "notification_intent"]),
    ("en", "Could you bring the forklift at 4 p.m. instead of 7? Please tell me whether you have cleared the unit.",
     ["change_request", "clearance_question"]),
    ("es", "¿Puedes enviarme un mensaje cuando salga el camión? UD-93 salió de A Coruña. Inés firmó el comprobante de entrega a las 13:22.",
     ["text_request", "departure", "signature"]),
    ("en", "Our service technician installed a replacement chain yesterday and recorded the fitted serial number on service card LP-93.",
     ["replacement"]),
    ("en", "I found a spill beside LT-51 in bay 8. I completed LT-51's loading walkaround and verified the asset tag.",
     ["floor_bay", "walkaround"]),
))
def test_renamed_source_roles_and_speech_acts(language, text, kinds):
    rows = _read(_message(text, language))
    assert [s.kind for s in rows] == kinds
    for row in rows:
        assert (row.modality == "denied") == (row.polarity == "negative")
        if row.family in {"request", "policy"} or row.kind == "notification_intent":
            assert row.modality in {"requested", "questioned", "conditional"}


@pytest.mark.parametrize(("language", "text", "values"), (
    ("en", "Rental inventory is 93 at Ash and 41 at Fog. Eight there and five here belong to suppliers.",
     [("inventory", 93), ("inventory", 41), ("supplier_subsets", 8), ("supplier_subsets", 5)]),
    ("es", "El inventario de alquiler es de 41 en Lago y 93 en Monte.", [("inventory", 41), ("inventory", 93)]),
    ("en", "May totals: 34 active customer accounts. Require a 17% deposit for special-order cables.",
     [("accounts", 34), ("deposit", 17)]),
    ("es", "Abril, cifras de planificación: 103 cuentas de clientes activas. Exige un depósito del 8% para repuestos de pedido especial.",
     [("accounts", 103), ("deposit", 8)]),
    ("en", "We typically run about 70 delivery stops per week and plan for 88 during the 9 busiest weeks, about 81 per week over the year.",
     [("delivery_rate", 70), ("delivery_rate", 88), ("delivery_rate", 9), ("delivery_rate", 81)]),
))
def test_numeric_roles_preserve_qualifiers_and_unresolved_locations(language, text, values):
    rows = _read(_message(text, language))
    assert [(s.kind, r.number) for s in rows for r in s.roles if r.number is not None] == values
    assert all(r.role != "site" for s in rows if s.kind == "supplier_subsets" for r in s.roles)


@pytest.mark.parametrize("text", (
    "Are there 39 active customer accounts?", "May totals: -3 active customer accounts.",
    "Use a 102% deposit for special-order chairs.", "This is a draft. Use a 14% deposit for special-order drums.",
    "If Cedar handles cables and wheels, contact me.", "Cedar handles cables and not wheels.",
    "Cedar handles cables and cables.", "Cedar handles cables and wheels, but not tires.",
    "Cedar handles cables and wheels, and Cedar handles motors and fans.",
    "Fog and Fog are our two largest accounts in that order.", "Sky and Fog are our three biggest accounts in that order.",
    "Sky and Fog are our two largest accounts.", "Rental inventory is 9 in Hill and 2 in Hill.",
    "I did not unload PR-81 at Ash.", "PR-81 will be unloaded at Ash.", "PR-81 was unloaded at Ash?",
    "“PR-81 was unloaded at Ash.”", "Do not use this example. PR-81 was unloaded at Ash.",
    "Dana signed the delivery ticket at 26:20.", "I completed PR-81's loading walkaround but did not verify the tag.",
))
def test_ambiguous_or_nonassertive_clauses_are_not_verified(text):
    assert not _read(_message(text))


@pytest.mark.parametrize(("text", "language", "predicate"), (
    ("Worker FW-88 leads loading at site QU-44.", "en", "leads_loading_at_site"),
    ("La empresa OV-31 opera la sede BA-64.", "es", "operates_site"),
    ("Organization OV-31 serves region RG-17.", "en", "serves_region"),
    ("La empresa PJ-46 atiende la región TR-18.", "es", "serves_region"),
    ("Site QU-44 has 83 rental units.", "en", "reported_rental_unit_count"),
    ("La sede BA-64 deriva las reparaciones al taller TS-72.", "es", "routes_repairs_to_workshop"),
    ("Customer OT-46 requests gate GS-32 for deliveries.", "en", "requested_delivery_gate"),
    ("El equipo SN-11 se descargó en la sede BA-64 el 2025-12-30.", "es", "unloaded_at_site"),
))
def test_explicit_record_needs_an_independent_scoped_grant_for_each_family(text, language, predicate):
    for issuer, key, actor, expected in (
        (predicate, predicate, _ACTOR, True), (None, predicate, _ACTOR, False),
        ("wrong_predicate", predicate, _ACTOR, False), (predicate, None, _ACTOR, False),
        (predicate, predicate, "unenrolled-operator", False),
    ):
        message = _message(text, language, actor=actor)
        session = _session(message, profile=_profile(language), predicate=key, issuer=issuer)
        run = replay(session.extractor, (message,), scope=_SCOPE, qualification=session.qualification,
                     policy=session.policy, clock=session.clock)
        step, = run.steps
        assert len(step.result.source_evidence) == 1
        assert bool(step.admitted) is expected
        if expected:
            effect, = step.admitted
            assert effect.proposition.predicate == predicate
            assert all(entity.issuer_namespace.startswith("trial-ledger:") for entity in run.graph.entities)
            assert all(r.source_evidence_id == step.result.source_evidence[0].occurrence_id for r in step.source.relationships)
        else:
            assert not step.source.relationships and not run.graph.entities


def test_missing_pack_foreign_actor_forward_and_digest_change_deny_business_evidence():
    message = _message("Aster provides hoses and clamps.")
    for profile in (None, _profile("es"), _profile(actors=("other",)), _profile().model_copy(update={"scope": "elsewhere"}),
                    _profile().model_copy(update={"source_classes": ("press",)})):
        assert not _session(message, profile=profile).extractor.extract_source(message).source_evidence
    for changed in (_message(message.text, original="elsewhere"), message.model_copy(update={"digest": "a" * 64})):
        assert not _session(changed, profile=_profile()).extractor.extract_source(changed).source_evidence


def _fallback(message, span, pack):
    control = ControlledTransport(["failed"] * 3, named_span=span)
    language = message.language
    return BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(control.analyze, fingerprints={language: MANIFESTS[language][1]}),
        manifests=MANIFESTS, selection_digest=SELECTION, model="controlled", credential_resolver=lambda: "controlled-key",
        sdk_factory=control.sdk, processing_is_authorized=lambda source: source == message,
        current_egress_permit=control.permit, qualification=pack,
        policy=BeliefPolicy(policy_id="controls", rules=()), clock=lambda: NOW,
    )


@pytest.mark.parametrize(("language", "text", "span", "expected"), (
    ("en", "Rental inventory is 20 at Cedar.", "Cedar", "site"),
    ("es", "El inventario de alquiler es de 14 en Lago.", "Lago", "site"),
    ("es", "UD-93 salió de A Coruña.", "UD-93", "equipment"),
    ("en", "I examined the cables on UT-72 in bay 17. They were clean at 15:05.", "UT-72", "equipment"),
    ("en", "I examined the cables on UT-72 in bay 17.", "UT-72", "person"),
    ("en", "Rental inventory is 20 at Cedar Falls.", "Cedar", "person"),
    ("en", "Cedar arrived. Rental inventory is 20 at Cedar.", "Cedar", "person"),
    ("en", "Cedar supplies fans and motors.", "Cedar", "person"),
))
def test_direct_fallback_refines_only_an_exact_enrolled_role_without_identity(language, text, span, expected):
    message = _message(text, language)
    for profile, kind in ((_profile(language), expected), (None, "person"), (_profile(language, actors=("other",)), "person")):
        extractor = _fallback(message, span, QualificationPack(business_profile=profile))
        result = extractor.extract(message, InMemoryBeliefGraph(scope=_SCOPE, clock=lambda: NOW))
        assert result.source_diagnostics.origin == "stanza"
        proposal, = result.entities
        assert proposal.proposed_type == kind and proposal.span.start == text.index(span)
        assert proposal.type_assessment.status == "insufficient" and proposal.identity == "unresolved"
        assert proposal.disposition == "unresolved" and not result.relationships


@pytest.mark.parametrize(("first", "second", "expected"), (
    ("XZ-97", "QR-16", "equipment"),
    ("QR-16", "XZ-97", "booking"),
))
def test_same_identifier_takes_its_role_from_the_current_record(first, second, expected):
    text = f"Sat Jan 3: Alder Mill booked {first} for 10 a.m., {second} revision 1."
    source = _message(text)
    message = source.model_copy(update={
        "source_class": DISPATCH_BOOKING, "origin": source.origin.model_copy(update={"source_class": DISPATCH_BOOKING}),
    })
    forms, _ = conversation_source_evidence(_SCOPE, dispatch_actors=(_ACTOR,), release_actors=())
    slots, _, _ = booking_revision_rules(_SCOPE, dispatch_actors=(_ACTOR,))
    profile = _profile().model_copy(update={"source_classes": (DISPATCH_BOOKING,)})
    pack = QualificationPack(business_profile=profile, source_evidence_forms=forms, versioned_slots=slots)
    extractor = _fallback(message, "XZ-97", pack)
    stage = extractor.extract_source(message)
    proposal, = stage.entities
    assert proposal.span.quote == "XZ-97" and proposal.proposed_type == expected
    assert proposal.distinguishing_key is None and not stage.relationships


def test_reverification_rejects_forged_semantics_and_an_over_limit_receipt():
    message = _message("Rental inventory is 81 at Meadow.")
    extractor = _session(message, profile=_profile()).extractor
    item, = extractor.extract_source(message).source_evidence
    statement = item.business_statement
    amount, site = statement.roles
    altered = statement.model_copy(update={"roles": (amount.model_copy(update={"number": 9}), site)})
    assert not extractor.verify_source_evidence(message, item.model_copy(update={"business_statement": altered}))
    assert not extractor.verify_source_evidence(message.model_copy(update={"revision": "2"}), item)
    for fields in ({"roles": (amount, amount)}, {"family": "event"}, {"modality": "denied"}, {"ordinal": 4}):
        with pytest.raises(ValidationError):
            BusinessStatement.model_validate(statement.model_copy(update=fields))
    over = _message(" ".join("Rental inventory is 8 at Ash." for _ in range(33)))
    stage = _session(over, profile=_profile()).extractor.extract_source(over)
    assert not stage.source_evidence and stage.source_diagnostics.source_evidence_analysis == "coverage_limit"
    assert "source_evidence_coverage_limit" in {item.reason for item in stage.unresolved}


@pytest.mark.parametrize(("route", "bounds", "expected"), (
    ("luna", (1, 1), "available"), ("stanza", (3, 3), "available"),
    ("abstain", (1, 1), "available"), ("indeterminate", (1, 2), "unavailable"),
    ("denied", (0, 0), "unavailable"),
))
def test_diagnostics_retain_only_source_offsets_and_cannot_authorize_effects(route, bounds, expected):
    message = _message("Aster supplies motors and cables.")
    replies = {
        "luna": [envelope((entity(1, "Aster", "company"), entity(2, "motors", "product")),
                          (relation("supplies", 1, 2, message.text, "supplies"),))],
        "stanza": ["failed"] * 3, "abstain": [envelope()], "indeterminate": ["failed", "in_progress"], "denied": [],
    }
    control = ControlledTransport(replies[route], named_span="Aster", authorized=route != "denied")
    extractor = BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(control.analyze, fingerprints={"en": MANIFESTS["en"][1]}),
        manifests=MANIFESTS, selection_digest=SELECTION, model="controlled", credential_resolver=lambda: "controlled-key",
        sdk_factory=control.sdk, processing_is_authorized=lambda source: control.authorized and source == message,
        current_egress_permit=control.permit, qualification=QualificationPack(business_profile=_profile()),
        policy=BeliefPolicy(policy_id="controls", rules=()), clock=lambda: NOW,
    )
    stage = extractor.extract_source(message)
    diagnostics = stage.source_diagnostics
    assert (stage.provider_dispatch_bounds.lower, stage.provider_dispatch_bounds.upper) == bounds
    assert diagnostics.prebinding == expected
    assert not any(proposal.qualification == "qualified" for proposal in stage.relationships)
    assert bool(stage.source_evidence) is (route != "denied")
    assert bool(diagnostics.nominations) is (route in {"luna", "stanza"})
    for item in diagnostics.nominations:
        assert set(item.model_dump()) == {"member_id", "role", "start", "end"}
        assert message.text[item.start:item.end] in {"Aster", "supplies", "motors", message.text}
    if route == "luna":
        assert {"subject", "object", "predicate"} <= {item.role for item in diagnostics.nominations}
    control.authorized = False
    assert all(not extractor.verify_source_evidence(message, item) for item in stage.source_evidence)


def test_business_proof_rechecks_record_endpoint_grant_and_exact_profile():
    message = _message("Organization OV-31 operates site BA-64.")
    session = _session(message, profile=_profile(), predicate="operates_site", issuer="operates_site")
    stage = session.extractor.extract_source(message)
    source, = stage.relationships
    subject, site = stage.entities
    verify = session.extractor.source_proof_is_current
    assert verify(message, session.qualification, session.policy, subject, source, site)
    assert not verify(message, session.qualification, session.policy, subject, source,
                      site.model_copy(update={"distinguishing_key": "BA-17"}))
    assert not verify(message, session.qualification, session.policy.model_copy(update={"conversation_issuers": ()}),
                      subject, source, site)
    assert not verify(message, session.qualification.model_copy(update={"business_profile": None}), session.policy,
                      subject, source, site)
    assert not verify(message, session.qualification, session.policy, subject,
                      source.model_copy(update={"source_evidence_id": "foreign"}), site)


@pytest.mark.parametrize("text", (
    "Equipment SN-11 was unloaded at site BA-64 on 2026-02-01.",
    "Equipment SN-11 was unloaded at site BA-64 on 2025-02-29.",
    "Equipment SN-11 was unloaded at site BA-64 on 2025-02-28. This may be wrong.",
    "Equipment SN-11 was unloaded at site SN-11 on 2025-02-28.",
    "Equipment SN-11 was unloaded at site Grove on 2025-02-28.",
))
def test_ineligible_dates_competing_claims_and_labels_cannot_supply_an_unload_record(text):
    message = _message(text)
    session = _session(message, profile=_profile(), predicate="unloaded_at_site", issuer="unloaded_at_site")
    assert not session.extractor.extract_source(message).relationships
