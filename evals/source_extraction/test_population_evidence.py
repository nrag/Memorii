"""Check citation construction and the unchanged source binder on synthetic music notes."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256

import pytest
from belief_worlds.population_evidence import expand, repair
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

_NOTE = "Nico doubts Opal features Lyra tonight with seven bells."


def _compiler(note: str = _NOTE) -> SchemaPopulation:
    text = f"Other features. {note} {note}"
    message = SourceMessage(
        source_id="rehearsal", revision="original", scope="concert", text=text,
        digest=sha256(text.encode()).hexdigest(), observed_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    schema = BusinessSchema.parse("""{"objects":{
        "piece":{"references":{"features":["performer"]},"values":{"bells":"integer"}},
        "performer":{"references":{},"values":{}}
    }}""")
    mentions = tuple(CatalogueMention(quote=q, label=label, occurrence=2)
                     for q, label in (("Nico", "performer"), ("Opal", "piece"), ("Lyra", "performer")))
    return SchemaPopulation.prepare(message, mentions, schema)


def _reference() -> FieldReference:
    return FieldReference(owner=2, slot=2, target=3, attribution=1, polarity="negative", modality="reported",
                          evidence="features Lyra tonight", occurrence=2)


def _value() -> FieldValue:
    return FieldValue(owner=2, slot=1, value="seven", value_occurrence=2, normalized=7, attribution=1,
                      polarity="negative", modality="questioned", evidence="features", occurrence=3)


def test_rebind_preserves_the_full_seed_speaker_value_and_force():
    compiler = _compiler()
    reply = PopulationReply(references=[_reference()], values=[_value()])
    before = compiler.bind(reply.model_dump_json())
    assert before.discovery.receipts[0].reasons == ("subject_outside_claim", "speaker_outside_claim")
    assert before.rejections == ("value/1/unbound_value",)

    result = repair(compiler, reply)
    assert reply == PopulationReply(references=[_reference()], values=[_value()])
    assert result.references == [_reference().model_copy(update={"evidence": "Nico doubts Opal features Lyra tonight"})]
    assert result.values == [_value().model_copy(update={
        "evidence": "Nico doubts Opal features Lyra tonight with seven", "occurrence": 2,
    })]
    after = compiler.bind(result.model_dump_json())
    link, = after.discovery.new_links
    prop, = after.properties
    speaker, owner, target = after.discovery.catalogue.slots
    assert (link.subject, link.object, link.attributed_to) == (owner.reference, target.reference, speaker.reference)
    assert link.span.start == prop.evidence.start == speaker.span.start
    assert link.qualification == "unverified"
    assert prop.value.start == compiler.message.text.rindex("seven")
    assert (prop.normalized, prop.attribution) == (7, 1)
    assert repair(compiler, result) == result


def test_extend_both_kinds_without_attribution_and_keep_an_already_complete_quote():
    compiler = _compiler()
    edge = _reference().model_copy(update={"attribution": None, "evidence": "Opal"})
    value = _value().model_copy(update={"attribution": None, "evidence": "seven", "occurrence": 2})
    valid = _reference().model_copy(update={"evidence": _NOTE})
    result = repair(compiler, PopulationReply(references=[edge, valid], values=[value]))
    assert result.references[0].evidence == "Opal features Lyra"
    assert result.references[1] == valid
    assert result.values[0].evidence == "Opal features Lyra tonight with seven"
    bound = compiler.bind(result.model_dump_json())
    assert len(bound.discovery.new_links) == 2 and len(bound.properties) == 1


def test_invalid_selection_nonliteral_and_ambiguous_occurrences_stay_rejected():
    compiler = _compiler()
    invalid = [
        {"owner": 4}, {"owner": 1}, {"slot": 3}, {"attribution": 4},
        {"occurrence": 5}, {"evidence": " "}, {"evidence": "applause"},
        {"evidence": "Nico doubts", "occurrence": 1},
    ]
    reply = PopulationReply(
        references=[_reference().model_copy(update=u) for u in [
            *invalid, {"slot": 1}, {"target": 4}, {"target": 2}, {"occurrence": 1},
        ]],
        values=[_value().model_copy(update=u) for u in [
            *invalid, {"slot": 2}, {"normalized": True}, {"value": "eight"}, {"value_occurrence": 3},
            {"evidence": "seven bells", "occurrence": 1},
        ]],
    )
    result = repair(compiler, reply)
    assert result == reply
    bound = compiler.bind(result.model_dump_json())
    assert not bound.discovery.new_links and not bound.properties
    assert len(bound.rejections) + len(bound.discovery.rejections) == len(reply.references) + len(reply.values)


def test_unrepresentable_envelope_cannot_break_the_whole_reply():
    compiler = _compiler(_NOTE.replace("doubts", "doubts" + " " * 4096))
    reply = PopulationReply(references=[_reference()], values=[_value()])
    result = repair(compiler, reply)
    assert result == reply
    assert not compiler.bind(result.model_dump_json()).properties


def test_offset_only_construction_checks_the_original_source():
    text = "Duet. Harp."
    owner = SourceSpan(start=0, end=4, quote="Duet")
    other = SourceSpan(start=6, end=10, quote="Harp")
    seed = SourceSpan(start=6, end=11, quote="Harp.")
    window = expand(text, (owner, other), seed)
    assert (window.interval, window.occurrence) == ((0, 11), 1)
    assert expand(text, (owner, owner), seed).reason == "invalid_operands"
    with pytest.raises(ValueError, match="disagree with source"):
        expand(text, (owner, other), seed.model_copy(update={"quote": "Bass."}))
