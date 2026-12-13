"""Read-only occurrences never choose or expose a proposed identity."""
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefAssessment,
    EffectiveInterval,
    EntityProposal,
    EntityReference,
    ExtractionResult,
    PriorAssessment,
    ProviderDispatchBounds,
    ReadContext,
    RelationshipProposal,
    ScalarValue,
    SourceDiagnostics,
    SourceMessage,
    SourceReference,
    SourceSpan,
    UnresolvedItem,
)
from memorii.core.semantic_ingestion.relationship_occurrences import read_only_slots


def _message(text):
    return SourceMessage(source_id="s", revision="r", digest=sha256(text.encode()).hexdigest(), text=text,
                         observed_at=datetime(2025, 1, 1, tzinfo=UTC), scope="private-scope")


def _entity(text, start, end, member, **updates):
    span = SourceSpan(start=start, end=end, quote=text[start:end])
    insufficient = PriorAssessment(status="insufficient")
    values = {"member_id": member, "span": span, "proposed_type": "secret-type",
              "reference": EntityReference(kind="canonical", entity_id="secret-identity"),
              "identity": "linked", "disposition": "link", "existence": insufficient,
              "type_assessment": insufficient}
    values.update(updates)
    return EntityProposal(**values)


def _result(message, entities=(), relationships=(), unresolved=()):
    return ExtractionResult(source=SourceReference.from_message(message), read_context=ReadContext(
        scope=message.scope, status="unavailable"), extractor_policy="test", entities=tuple(entities),
        relationships=tuple(relationships), unresolved=tuple(unresolved), outcome="partial",
        source_diagnostics=SourceDiagnostics(), provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0))


def test_detaches_competing_protected_and_repeated_mentions_in_source_order():
    text = "Ana Bo Ana Cy"
    message = _message(text)
    first = _entity(text, 0, 3, "first")
    competing = _entity(text, 0, 3, "second", identity="new_referent", disposition="create")
    second = _entity(text, 4, 6, "third")
    repeat = _entity(text, 7, 10, "fourth")
    editable = _entity(text, 11, 13, "edit", proposed_type=None,
                       reference=EntityReference(kind="local", entity_id="mention:11:13"),
                       identity="unresolved", disposition="unresolved")
    row = RelationshipProposal(member_id="r", span=SourceSpan(start=0, end=6, quote="Ana Bo"),
        subject=first.reference, object=second.reference, predicate="p", qualifiers=(),
        interval=EffectiveInterval.unknown(), polarity="positive", modality="asserted", basis="direct",
        qualification="unverified", evidence=(), assessment=BeliefAssessment(projected_status="insufficient"),
        disposition="review", source_evidence_id="protected")
    original = _result(message, (repeat, competing, second, first, editable), (row,))
    aliases, overflow = read_only_slots(message, original, (editable,))
    assert overflow == 0
    assert [(e.span.start, e.span.quote) for e in aliases] == [(0, "Ana"), (4, "Bo"), (7, "Ana")]
    assert original.entities == (repeat, competing, second, first, editable)
    assert len({e.reference for e in aliases}) == 3
    for alias in aliases:
        assert alias.identity == alias.disposition == "unresolved"
        assert alias.proposed_type is alias.issuer_namespace is alias.literal is None
        assert alias.identity_evidence == () and alias.existence.status == alias.type_assessment.status == "insufficient"
        assert alias.reference.kind == "local" and alias.reference.entity_id.startswith("occurrence:")
        evidence, = alias.evidence
        assert (evidence.span, evidence.scope, evidence.digest) == (alias.span, message.scope, message.digest)
        assert "secret" not in alias.model_dump_json()


def test_skips_invalid_literal_overlapping_and_unreferenced_mentions():
    text = "aaaa 12 " + "x" * 1025
    message = _message(text)
    literal = _entity(text, 5, 7, "literal", literal=ScalarValue(kind="label", value="12"))
    overlap = _entity(text, 1, 3, "overlap")
    missing = _entity(text, 0, 2, "missing", reference=None)
    blank = _entity(text, 0, 2, "blank", reference=EntityReference(kind="local", entity_id=" "))
    long = _entity(text, 8, len(text), "long")
    invalid = _entity(text, 0, 2, "invalid").model_copy(update={"span": SourceSpan(start=0, end=2, quote="zz")})
    assert read_only_slots(message, _result(message, (literal, overlap, missing, blank, long, invalid)), ()) == ((), 0)


def test_collision_avoidance_and_inclusive_capacity():
    text = " ".join(f"x{i}" for i in range(67))
    message = _message(text)
    entities = []
    offset = 0
    for i, word in enumerate(text.split()):
        entities.append(_entity(text, offset, offset + len(word), f"entity-{i}"))
        offset += len(word) + 1
    entities[0] = entities[0].model_copy(update={"member_id": "occurrence-member:1"})
    collision = EntityReference(kind="local", entity_id="occurrence:0:2:2")
    result = _result(message, entities, unresolved=(UnresolvedItem(reason="test", candidates=(collision,)),))
    aliases, overflow = read_only_slots(message, result, (entities[-1],))
    assert len(aliases) == 63 and overflow == 3
    assert aliases[0].member_id == "occurrence-member:3" and aliases[0].reference != collision
    assert len({e.member_id for e in aliases}) == 63
    assert read_only_slots(message, result, tuple(entities[:64])) == ((), 3)


def test_source_mismatch_fails_closed():
    message = _message("Ana")
    other = _message("Bo")
    with pytest.raises(ValueError, match="source mismatch"):
        read_only_slots(message, _result(other), ())
