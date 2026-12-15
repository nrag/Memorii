"""Exercise the offline population treatments on independent synthetic sources."""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from belief_worlds.diagnostic_archive import Cohort
from belief_worlds.population_diagnostics import (
    _audit,
    _rebind,
    _variants,
    _verification,
)
from belief_worlds.population_semantics import (
    _clock,
    _typed_literal,
    _zone_label,
    normalize,
    reframe,
)
from belief_worlds.population_trial import _request
from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    SourceMessage,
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

_SCHEMA = BusinessSchema.parse("""{"objects":{
    "curator":{"references":{},"values":{}},
    "program":{"references":{"features":["work"]},"values":{"mood":"text","screening":"local_time"}},
    "work":{"references":{},"values":{}}
}}""")
_ORIGIN = AttestedOrigin(origin_id="festival", occurrence_id="note", actor_id="ada")
_BODY = "Faro presenta Lirio."
_FWD = f"Nota de Ada: «{_BODY}»"
_LINK = FieldReference(owner=2, target=3, slot=1, attribution=None, polarity="positive",
                       modality="asserted", evidence=_BODY, occurrence=1)


def _message(text, actor="ada"):
    return SourceMessage(text=text, actor_id=actor, origin=_ORIGIN, scope="festival", revision="current",
                         digest=sha256(text.encode()).hexdigest(), source_id=actor, language="es",
                         observed_at=datetime(2026, 4, 1, tzinfo=UTC), timezone="Europe/Madrid")


def _compiler(message, who="Ada"):
    mentions = tuple(CatalogueMention(quote=q, label=t, occurrence=1)
                     for q, t in ((who, "curator"), ("Faro", "program"), ("Lirio", "work")))
    return SchemaPopulation.prepare(message, mentions, _SCHEMA)


def _syntax(text, word, tag, *features):
    pos = text.index(word)
    token = SyntaxToken(1, 0, "root", word, tag, frozenset(features), pos, pos+len(word))
    return (SyntaxSentence((token,), ()),)


def _forward():
    message = _message(_FWD, "reader")
    prior = _message(_BODY).model_copy(update={"observed_at": message.observed_at - timedelta(hours=1)})
    return _compiler(message), prior, _syntax(_FWD, "Ada", "PROPN")


@pytest.mark.parametrize("mode", ["asserted", "believed", "instructed", "questioned", "hypothetical"])
def test_attested_full_forward_adds_literal_byline_without_overwriting_existing_force(mode):
    compiler, prior, syntax = _forward()
    seed = PopulationReply(references=[_LINK.model_copy(update={"modality": mode})], values=[])
    result = reframe(compiler, seed, syntax, (prior,))
    claim, = result.references
    assert claim.attribution == 1 and claim.evidence == "Ada: «" + _BODY
    assert claim.modality == ("quoted" if mode == "asserted" else mode)
    link, = compiler.bind(result.model_dump_json()).discovery.new_links
    assert link.attribution_span and link.attribution_span.quote == "Ada"
    assert link.qualification == "unverified" and seed.references[0].attribution is None


def test_forward_needs_matching_prior_origin_text_scope_time_and_unambiguous_author():
    compiler, prior, syntax = _forward()
    reply = PopulationReply(references=[_LINK], values=[])
    for past in [(), (prior, prior), (prior.model_copy(update={"scope": "other"}),),
                 (prior.model_copy(update={"observed_at": compiler.message.observed_at}),),
                 (prior.model_copy(update={"origin": _ORIGIN.model_copy(update={"origin_id": "other"})}),),
                 (prior.model_copy(update={"actor_id": "other"}),),
                 (prior.model_copy(update={"text": "Faro"}),)]:
        assert reframe(compiler, reply, syntax, past) == reply
    assert reframe(compiler, reply, (), (prior,)) == reply
    attributed = _LINK.model_copy(update={"attribution": 1, "evidence": _FWD})
    original = PopulationReply(references=[attributed], values=[])
    assert reframe(compiler, original, syntax, (prior,)) == original


def test_narration_keeps_actor_denial_and_question_and_never_reuses_votes():
    text = "Yo pregunto si Faro no presenta Lirio."
    compiler = _compiler(_message(text), "Yo")
    request = _request(compiler.message, compiler.mentions, _SCHEMA)
    syntax = _syntax(text, "Yo", "PRON", "Person=1", "Number=Sing")
    link = _LINK.model_copy(update={"evidence": text, "modality": "questioned",
                                   "polarity": "negative", "attribution": 1})
    seed = PopulationReply(references=[link], values=[])
    baseline = _rebind(request, seed)
    arms, edits = _variants(request, _SCHEMA, baseline, syntax, ())
    assert edits["voice"] == edits["combined"] and not edits["display"]
    alternative = arms["voice"]
    changed, = alternative.view.relationships
    assert changed.attributed_to is None and changed.polarity == "negative"
    assert changed.modality == "questioned" and alternative.view.source.actor_id == "ada"
    assert changed.qualification == "unverified" and baseline.view.relationships[0].attributed_to
    units = _verification(baseline, alternative, {"decisions": [
        {"member_id": changed.member_id, "verdict": "supported"}]})
    assert units[0]["disputed_voice"] and units[0]["archived_vote"] == "supported"
    assert _verification(baseline, alternative, {})[0]["archived_vote"] is None
    for mode in ("quoted", "reported"):
        protected = PopulationReply(references=[link.model_copy(update={"modality": mode})], values=[])
        assert reframe(compiler, protected, syntax, ()) == protected
    assert reframe(compiler, seed, _syntax(text, "Yo", "PRON", "Person=3"), ()) == seed
    assert reframe(replace(compiler, message=_message(text, "other")), seed, syntax, ()) == seed
    with pytest.raises(ValueError, match="unchanged binder"):
        _rebind(request, PopulationReply(references=[link.model_copy(update={"evidence": "Faro"})], values=[]))


@pytest.mark.parametrize("raw,normalized,ok", [
    ("8:17", "08:17", True), ("8:17", "20:17", False), ("7 p.m.", "19:00", True),
    ("8:17", "08:17+02:00", False), ("08:17+00:00", "08:17+00:00", False),
    ("7 p.m.", "07:00", False), ("7", "07:00", False), ("19:00 UTC", "19:00", False),
    ("5:00", "5:00", False), ("3.5 pm", "15:00", False), ("12 a.m.", "00:00", True),
])
def test_local_clock_requires_matching_literal_and_valid_wall_time(raw, normalized, ok):
    assert _clock(raw, normalized, "en") is ok


def test_zone_comes_from_metadata_and_unknown_zones_never_default():
    msg = _message(_BODY)
    assert not _zone_label(msg.model_copy(update={"timezone": None}))
    assert not _zone_label(msg.model_copy(update={"timezone": "Imaginary/Continent"}))
    east = msg.model_copy(update={"language": "en", "timezone": "America/New_York"})
    assert _zone_label(east) == "Eastern"
    assert _zone_label(msg) != "hora"


def test_normalization_preserves_identifiers_literal_proofs_and_nonasserted_values():
    text = "Ada dice que Faro presenta Lirio, tranquilo, a las 18:45."
    compiler = _compiler(_message(text))
    raw = FieldValue(owner=2, slot=2, attribution=1, polarity="positive", modality="believed",
                     evidence=text, occurrence=1, value="tranquilo", value_occurrence=1, normalized=None)
    clock = raw.model_copy(update={"slot": 3, "value": "18:45", "normalized": "18:45"})
    seed = PopulationReply(references=[], values=[raw, clock])
    alt = normalize(compiler, seed, _syntax(text, "tranquilo", "ADJ"))
    desc, when = compiler.bind(alt.model_dump_json()).properties
    assert desc.normalized == "Tranquilo" and desc.value.quote == raw.value
    assert when.normalized == f"18:45 {_zone_label(compiler.message)}"
    assert all(p.modality == "believed" and p.attribution == 1 and p.evidence.quote == text for p in (desc, when))
    assert normalize(compiler, seed, _syntax(text, "tranquilo", "PROPN")).values[0] == raw
    assert normalize(compiler, seed, _syntax(text, "tranquilo", "NOUN")).values[0] == raw
    assert seed.values[0].normalized is None


@pytest.mark.parametrize("kind,raw,expected", [
    ("integer", "٠", 0), ("integer", "24", 24), ("integer", "4 units", None),
    ("text", "004", None), ("date", "2028-02-29", "2028-02-29"), ("date", "2027-02-29", None),
    ("date", "March 12", None), ("date_time", "2026-12-15T12:00", None),
    ("date_time", "2026-12-15T12:00Z", "2026-12-15T12:00:00+00:00"),
])
def test_typed_literals_never_infer_missing_context(kind, raw, expected):
    assert _typed_literal(kind, raw) == expected


def test_abstention_never_borrows_a_supported_vote_or_consults_scores_to_select_rows():
    compiler, prior, syntax = _forward()
    msg = compiler.message
    key = msg.source_id
    request = _request(msg, compiler.mentions, _SCHEMA)
    result = _rebind(request, PopulationReply(references=[_LINK], values=[]))
    variants, _ = _variants(request, _SCHEMA, result, syntax, (prior,))
    claim, = result.view.relationships
    votes = {"decisions": [{"member_id": claim.member_id, "verdict": "supported"}]}
    label = {"id": key, "text_sha256": msg.digest, "expected": {
        "entities": [{"id": str(i), "type": e.proposed_type, "mention": {
            "start": e.span.start, "end": e.span.end, "text": e.span.quote}}
            for i, e in enumerate(result.view.entities)],
        "properties": [], "relationships": [
            {"subject_id": "1", "object_id": "2", "predicate": "features",
             "evidence": {"text": _BODY, "start": claim.span.start, "end": claim.span.end}}]}}
    cohort = Cohort({key: msg}, 1, "controlled", "arts", {"messages": [label]}, {}, {}, {}, {})
    for predicate in ("features", "omits"):
        label["expected"]["relationships"][0]["predicate"] = predicate
        units = _verification(result, variants["voice"], votes)
        audit = _audit(cohort, {key: result}, {key: units})
        assert audit["isolated_verdicts"] is None
        metrics = audit["abstention"]["metrics"]
        assert metrics["saved"]["directed_predictions"] == 1
        assert metrics["hold_disputed"]["directed_predictions"] == 0
        assert metrics["saved"]["directed_matches"] == int(predicate == "features")
    missing = _verification(result, variants["voice"], {})
    assert _audit(cohort, {key: result}, {key: missing})["abstention"]["excluded"] == [key]
