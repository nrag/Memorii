"""Independent trials retain only source-bound candidates and leave controls intact."""
from dataclasses import replace

import pytest
from memorii.core.semantic_ingestion.belief_entity_contracts import PriorAssessment
from memorii.core.semantic_ingestion.context_prompts import SchemaHint
from memorii.core.semantic_ingestion.experiment_candidates import (
    bind_frames,
    prepare_typing,
    project_links,
    recover_mentions,
)
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueReply,
    FrameReply,
    LinkReply,
    ProjectionReply,
    TypeReply,
)
from test_relationship_candidates import _decision, _link
from test_relationship_guidance import _catalogue, _screened
from test_relationship_occurrences import _entity, _message, _result


def test_recovery_preserves_source_facts_and_rejects_all_competing_mentions():
    message = _message("Luz ve a Eva. Eva busca a Luis.")
    original = _entity(message.text, 0, 3, "known")
    raw = _result(message, (original,))
    recovered, reasons = recover_mentions(message, raw, (
        ("Eva", 1, "persona"), ("Eva", 2, "persona"), ("Luz", 1, "nuevo"),
        ("Eva", 1, " bad "), ("Luis", 2, "persona"), ("Luis", 1, "unsafe\nmarker"),
        ("missing", 1, "invalid"), ("busca", 0, "accion"), ("ve", 1, "x" * 161),
        ("busca", 1, "accion"), ("busca", 1, "evento"),
    ))
    assert reasons == ("duplicate_mention", "duplicate_mention", "duplicate_mention",
                       "invalid_span", "invalid_label", "invalid_span", "invalid_span", "invalid_label",
                       "duplicate_mention", "duplicate_mention")
    kept, added = recovered.entities
    assert raw.entities == (kept,) == (original,)
    assert added.span.start == message.text.rindex("Eva") and added.proposed_type == "persona"
    assert added.identity == added.disposition == "unresolved"
    evidence, = added.evidence
    assert (evidence.digest, evidence.span, evidence.scope) == (message.digest, added.span, message.scope)
    assert recovered.relationships == raw.relationships == ()
    assert "marker" not in recovered.model_dump_json()


def test_recovery_requires_adapter_context_and_exact_source():
    message = _message("aaaa")
    raw = _result(message)
    assert recover_mentions(message, raw, (("aa", 2, "chunk"),)) == (raw, ("ambiguous_context",))
    with pytest.raises(ValueError, match="source mismatch"):
        recover_mentions(_message("aabb"), raw, (("aa", 1, "chunk"),))


def _types(*items):
    return TypeReply.model_validate({"entities": [{"index": index, "label": label} for index, label in items]})


def test_typing_changes_only_selected_labels_and_preserves_order_and_occurrences():
    message, screened = _screened()
    prior = screened.entities[0].model_copy(update={"proposed_type": "nombre"})
    screened = screened.model_copy(update={"entities": (prior, *screened.entities[1:])})
    hint = SchemaHint(name="Bea", type_label=None, predicates=("mira",))
    catalogue = prepare_catalogue(message, screened, (), (hint,)).bind(CatalogueReply(mentions=[]))
    batch = prepare_typing(catalogue, screened)
    assert not batch.empty
    assert batch.observation() == {
        "source_text": message.text, "context": [hint.model_dump(mode="json")],
        "entities": [
            {"index": 1, "quote": "aa", "occurrence": 2, "type_label": "nombre"},
            {"index": 2, "quote": "Bea", "occurrence": 1, "type_label": None},
            {"index": 3, "quote": "Teo", "occurrence": 1, "type_label": None},
        ],
    }
    result = batch.apply(_types((3, None), (2, "persona"), (1, None)))
    first, second, last = screened.entities
    assert result == screened.model_copy(update={"entities": (
        first, second.model_copy(update={"proposed_type": "persona"}), last,
    )})
    assert second.proposed_type is None and len(result.relationships) == 3
    for reply in (_types((1, None), (2, None)), _types((1, None), (1, "name"), (3, None)),
                  _types((1, None), (2, None), (4, None)), _types((1, None), (2, "name"), (3, " bad "))):
        with pytest.raises(ValueError):
            batch.apply(reply)
    with pytest.raises(ValueError, match="source mismatch"):
        prepare_typing(catalogue, _result(_message("other")))


def test_typing_excludes_proof_participants_disputes_foreign_evidence_and_ambiguous_references():
    message, screened = _screened()
    catalogue = prepare_catalogue(message, screened, (), ()).bind(CatalogueReply(mentions=[]))
    protected = screened.relationships[0].model_copy(update={"source_evidence_id": "proof"})
    assert prepare_typing(catalogue, screened.model_copy(update={"relationships": (protected,)})).empty
    first, second, last = screened.entities
    disputed = first.model_copy(update={"existence": PriorAssessment(status="disputed")})
    foreign = second.model_copy(update={"evidence": (second.evidence[0].model_copy(update={"scope": "other"}),)})
    competing = _entity(message.text, 6, 10, "other", reference=last.reference)
    ineligible = screened.model_copy(update={"entities": (disputed, foreign, last, competing)})
    batch = prepare_typing(catalogue, ineligible)
    assert batch.empty and batch.observation()["entities"] == []
    assert batch.apply(_types()) == ineligible
    with pytest.raises(ValueError, match="indices"):
        batch.apply(_types((1, "person")))


def _frame(text, *roles, occurrence=1):
    return {"evidence": text, "occurrence": occurrence,
            "participants": [{"index": index, "role": role} for index, role in roles]}


def _projection(**changes):
    return {"frame": 1, "subject": 1, "object": 2, "predicate": "guides",
            "polarity": "positive", "modality": "asserted", "attribution": None, **changes}


def test_frame_validation_keeps_dense_unique_role_sets_on_the_exact_occurrence():
    claim = "Mia guides Sol"
    base = _catalogue(f"{claim}. {claim}.", ("Mia", 1), ("Sol", 1), ("Mia", 2), ("Sol", 2))
    roles = ((1, "guide"), (2, "visitor"))
    reply = FrameReply.model_validate({"frames": [
        _frame(claim, *roles, occurrence=3), _frame(claim, *roles), _frame(claim, *reversed(roles)),
        _frame(claim, (1, "guide"), (3, "visitor")), _frame(claim, (1, "guide"), (1, "visitor")),
        _frame(claim, (1, "guide"), (8, "visitor")), _frame(claim, (1, " bad "), (2, "visitor")),
        _frame(claim, (1, "leader"), (2, "visitor")), _frame(claim, (3, "guide"), (4, "visitor"), occurrence=2),
    ]})
    frames, rejected = bind_frames(base, reply)
    assert frames == (reply.frames[1], reply.frames[7], reply.frames[8])
    assert rejected == ("invalid_evidence", "duplicate_frame", "participant_outside_claim",
                        "duplicate_participant", "unknown_participant", "invalid_role")
    found, indices, reasons = project_links(base, frames, ProjectionReply.model_validate({"relationships": [
        _projection(frame=3, subject=3, object=4), _projection(frame=1, object=4),
    ]}))
    assert indices == (3,) and reasons == ("operand_outside_frame",)
    assert found.new_links[0].span.start == base.message.text.rindex(claim)
    assert found.observation()["relationships"][0]["subject_occurrence"] == 2
    with pytest.raises(ValueError, match="source mismatch"):
        bind_frames(replace(base, message=_message("other")), reply)


def test_projection_requires_membership_and_preserves_attribution_force_and_aliases_through_screening():
    text = "Ana dice que Tom no sigue a Leo."
    message = _message(text)
    raw = _result(message, (_entity(text, 0, 3, "known"),))
    base = prepare_catalogue(message, raw, (), ()).bind(CatalogueReply.model_validate({"mentions": [
        {"quote": quote, "occurrence": 1, "label": None} for quote in ("Tom", "Leo")
    ]}))
    roles = ((1, "actor"), (2, "destino"))
    frames, rejected = bind_frames(base, FrameReply.model_validate({"frames": [
        _frame(text, *roles), _frame(text, *roles, (3, "hablante")),
    ]}))
    assert not rejected and base.aliases == (base.slots[2],)
    proposal = _projection(frame=2, attribution=3, polarity="negative", modality="reported", predicate="sigue")
    found, indices, reasons = project_links(base, frames, ProjectionReply.model_validate({"relationships": [
        _projection(frame=3), _projection(attribution=3), _projection(subject=3), proposal, proposal,
        _projection(object=1), _projection(predicate=" bad "),
    ]}))
    assert reasons == ("unknown_frame", "attribution_outside_frame", "operand_outside_frame")
    assert indices == (2, 2, 1, 1) and found.rejections == ("duplicate_link", "same_operand", "invalid_label")
    link, = found.new_links
    assert link.attributed_to == base.aliases[0].reference and link.attribution_span == base.aliases[0].span
    assert (link.polarity, link.modality, link.qualification) == ("negative", "reported", "unverified")
    assert found.observation()["relationships"][0]["attribution"] == "Ana"
    assert found.screen(_decision("unsupported", evidence=text)) == base.expanded
    screened = found.screen(_decision(evidence=text))
    assert screened.entities == (*base.expanded.entities, *base.aliases)
    assert [item["quote"] for item in prepare_typing(base, screened).observation()["entities"]] == ["Tom", "Leo"]
    with pytest.raises(ValueError, match="inconsistent"):
        found.screen(_decision(evidence=text, attribution=False))


def test_reversed_proposal_gets_its_own_vote_and_primary_relationship_survives_rejection():
    text = "Mia guides Sol"
    base = _catalogue(text, ("Mia", 1), ("Sol", 1))
    link = _link(predicate="guides", modality="asserted", attribution=None, evidence=text)
    raw = base.bind(LinkReply.model_validate({"relationships": [link]})).combined
    catalogue = prepare_catalogue(base.message, raw, (), ()).bind(CatalogueReply(mentions=[]))
    frames, _ = bind_frames(catalogue, FrameReply.model_validate({"frames": [
        _frame(text, (1, "guide"), (2, "visitor")),
    ]}))
    found, indices, reasons = project_links(catalogue, frames, ProjectionReply.model_validate({"relationships": [
        _projection(), _projection(subject=2, object=1),
    ]}))
    assert indices == (1, 1) and not reasons and found.rejections == ("duplicate_link",)
    assert len(found.combined.relationships) == 2
    assert found.observation()["relationships"][0]["subject"] == "Sol"
    assert found.screen(_decision("contradicted", evidence=text)) == raw
