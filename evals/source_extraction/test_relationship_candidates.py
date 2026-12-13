"""Detached discovery binds literal occurrences and preserves original state."""
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    ExtractionResult,
    PriorAssessment,
    ProviderDispatchBounds,
    ReadContext,
    SourceDiagnostics,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_prompts import Verification
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueReply,
    LinkReply,
)


def _fixture():
    text = "Ana asked if Bo helps Ana. Bo denied it."
    message = SourceMessage(source_id="s", revision="1", digest=sha256(text.encode()).hexdigest(), text=text,
                            observed_at=datetime(2025, 1, 1, tzinfo=UTC), scope="scope")
    span = SourceSpan(start=0, end=3, quote="Ana")
    insufficient = PriorAssessment(status="insufficient")
    entity = EntityProposal(member_id="original", span=span, proposed_type="person",
        reference=EntityReference(kind="local", entity_id="mention:0:3"), identity="unresolved",
        existence=insufficient, type_assessment=insufficient, disposition="unresolved")
    result = ExtractionResult(source=SourceReference.from_message(message), read_context=ReadContext(scope="scope",
        status="unavailable"), extractor_policy="test", entities=(entity,), outcome="partial",
        source_diagnostics=SourceDiagnostics(), provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0))
    return message, result


def _catalogue(request):
    return request.bind(CatalogueReply.model_validate({"mentions": [
        {"quote": "Ana", "occurrence": 1, "label": "participant"},
        {"quote": "Bo", "occurrence": 1, "label": "person"},
        {"quote": "Ana", "occurrence": 2, "label": None},
        {"quote": "missing", "occurrence": 1, "label": None},
    ]}))


def _link(**changes):
    row = {"subject": 1, "object": 2, "predicate": "helps", "evidence": "Ana asked if Bo helps Ana",
           "occurrence": 1, "polarity": "positive", "modality": "questioned", "attribution": 1}
    row.update(changes)
    return row


def _decision(verdict="supported", **changes):
    row = {"index": 1, "verdict": verdict, "evidence": "Ana asked if Bo helps Ana", "grounding": True,
           "direction": True, "meaning": True, "force": True, "attribution": True, "identity": True,
           "temporal": True, "conflict": False}
    row.update(changes)
    return Verification.model_validate({"decisions": [row]})


def test_binding_and_screen_preserve_original_and_force():
    message, original = _fixture()
    request = prepare_catalogue(message, original, (), ())
    catalogue = _catalogue(request)
    assert catalogue.rejections == ("invalid_span",)
    assert original.entities[0].proposed_type == "person"
    assert catalogue.typed.entities[0].proposed_type == "participant"
    assert len(catalogue.expanded.entities) == 3
    assert [r["occurrence"] for r in catalogue.observation()["mentions"]] == [1, 1, 2]
    discovery = catalogue.bind(LinkReply.model_validate({"relationships": [_link()]}))
    row, = discovery.new_links
    assert row.modality == "questioned" and row.basis == "attributed"
    assert row.interval.precision == "unknown" and row.assessment.projected_status == "insufficient"
    assert discovery.observation()["relationships"][0]["subject"] == "Ana"
    assert discovery.screen(_decision()).relationships == (row,)
    assert discovery.screen(_decision("unsupported")).relationships == ()
    with pytest.raises(ValueError, match="inconsistent"):
        discovery.screen(_decision(force=False))
    with pytest.raises(ValueError, match="evidence"):
        discovery.screen(_decision(evidence="invented"))


def test_rejections_and_existing_relationships_are_preserved():
    message, original = _fixture()
    catalogue = _catalogue(prepare_catalogue(message, original, (), ()))
    discovery = catalogue.bind(LinkReply.model_validate({"relationships": [_link(), _link(),
        _link(object=3, evidence="Bo helps"), _link(attribution=4), _link(subject=4),
        _link(predicate="  "), _link(polarity="negative", modality="asserted")]}))
    assert discovery.rejections == ("duplicate_link", "subject_outside_claim", "unknown_attribution",
                                    "unknown_subject", "invalid_label")
    assert len(discovery.new_links) == 2 and discovery.new_links[1].polarity == "negative"
    again = prepare_catalogue(message, discovery.combined, (), ()).bind(CatalogueReply.model_validate(
        {"mentions": [{"quote": "Ana", "occurrence": 1, "label": None},
                      {"quote": "Bo", "occurrence": 1, "label": None}]}))
    second = again.bind(LinkReply.model_validate({"relationships": [_link()]}))
    assert second.rejections == ("duplicate_link",)
    assert second.screen(Verification(decisions=[])).relationships == discovery.combined.relationships


def test_ambiguous_and_protected_entities_are_not_retyped():
    message, original = _fixture()
    entity = original.entities[0]
    linked = entity.model_copy(update={"member_id": "linked", "identity": "linked", "disposition": "link",
                                       "reference": EntityReference(kind="canonical", entity_id="person")})
    raw = original.model_copy(update={"entities": (entity, linked)})
    request = prepare_catalogue(message, raw, (), ())
    assert request.observation()["mentions"] == []
    catalogue = request.bind(CatalogueReply.model_validate({"mentions": [
        {"quote": "Ana", "occurrence": 1, "label": "changed"}]}))
    assert catalogue.rejections == ("protected_or_ambiguous_mention",)
    assert catalogue.expanded.entities == raw.entities


def test_empty_catalogue_edits_keep_original_candidates():
    message, original = _fixture()
    catalogue = prepare_catalogue(message, original, (), ()).bind(CatalogueReply(mentions=[]))
    assert catalogue.typed == original and catalogue.expanded == original
    assert catalogue.observation()["mentions"] == [{"index": 1, "quote": "Ana", "occurrence": 1,
                                                     "label": "person"}]


def test_read_only_operand_survives_review_without_resolving_or_retyping_competitors():
    from belief_worlds.provisional import ProvisionalGraph

    message, original = _fixture()
    first = original.entities[0]
    linked = first.model_copy(update={"member_id": "linked", "identity": "linked", "disposition": "link",
                                     "reference": EntityReference(kind="canonical", entity_id="hidden-identity")})
    raw = original.model_copy(update={"entities": (first, linked)})
    catalogue = _catalogue(prepare_catalogue(message, raw, (), ()))
    assert catalogue.expanded.entities[:2] == raw.entities
    assert "hidden-identity" not in str(catalogue.observation())
    assert catalogue.trace().read_only == (3,)
    assert catalogue.slots[2].span == first.span and catalogue.slots[2].proposed_type is None
    found = catalogue.bind(LinkReply.model_validate({"relationships": [
        _link(subject=3, object=1, attribution=None),
    ]}))
    assert "hidden-identity" not in str(found.observation())
    assert found.new_links[0].subject not in (first.reference, linked.reference)
    assert found.screen(_decision("unsupported")) == catalogue.expanded
    screened = found.screen(_decision())
    assert screened.entities[:-1] == catalogue.expanded.entities
    assert screened.entities[-1] == catalogue.aliases[0]
    graph = ProvisionalGraph(message.scope, lambda _: True)
    graph.advance(message, screened, ())
    exported = graph.export()
    assert exported["claims"][0]["subject"] == exported["entities"][-1]["id"]
    assert exported["claims"][0]["object"] == exported["entities"][2]["id"]
    assert exported["beliefs"][0]["qualification"] == "unverified"
    assert original.entities == (first,) and original.relationships == ()


def test_literal_receipts_distinguish_span_errors_and_hide_rejected_text():
    message, original = _fixture()
    catalogue = _catalogue(prepare_catalogue(message, original, (), ()))
    discovery = catalogue.bind(LinkReply.model_validate({"relationships": [
        _link(evidence="private fabricated quote", predicate="private label"),
        _link(evidence="   "), _link(occurrence=2),
        _link(subject=2, object=3, evidence="Bo helps Ana"),
        _link(object=3, evidence="Bo helps"), _link(subject=2, object=2),
    ]}))
    trace = catalogue.trace(discovery.receipts)
    assert not discovery.new_links and discovery.combined == catalogue.expanded
    assert "private" not in repr(trace)
    assert [r.reasons for r in discovery.receipts] == [
        ("nonliteral_evidence",), ("blank_evidence",), ("occurrence_out_of_range",),
        ("speaker_outside_claim",), ("subject_outside_claim", "object_outside_claim", "speaker_outside_claim"),
        ("same_operand",),
    ]
