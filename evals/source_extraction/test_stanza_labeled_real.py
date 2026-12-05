"""Real Stanza regression against unchanged English and Spanish labeled notes."""
import json
import os
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import pytest
from memorii.core.semantic_ingestion.contracts import ProviderEntityObject
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
    StanzaCandidatePack,
)

CORPUS_SHA256 = "37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5"
CONFIG = os.environ.get("MEMORII_STANZA_CANDIDATE_CONFIG")
ASSETS = os.environ.get("MEMORII_STANZA_ASSETS")
pytestmark = pytest.mark.skipif(not CONFIG or not ASSETS, reason="selected real Stanza assets are required")


@lru_cache(maxsize=1)
def _extractor():
    config = json.loads(Path(CONFIG).read_text())
    packs = [OpenGraphStanzaPack.model_validate(value) for value in config["stanza_packs"]]
    return StanzaCandidateExtractor.from_packs({
        pack.language: StanzaCandidatePack(manifest=pack.manifest(), asset_root=Path(ASSETS)) for pack in packs
    })


@lru_cache(maxsize=50)
def _result(case_id):
    data = Path(__file__).with_name("labels.jsonl").read_bytes()
    assert sha256(data).hexdigest() == CORPUS_SHA256
    note = next(item for line in data.splitlines() if (item := json.loads(line))["id"] == case_id)
    batch = _extractor().extract(text=note["text"], language=note["language"])
    return note, batch


@pytest.mark.parametrize("case_id", [
    json.loads(line)["id"] for line in Path(__file__).with_name("labels.jsonl").read_text().splitlines()
    if line.strip()
])
@pytest.mark.parametrize("check", ["entities", "relationships", "citations", "event_states"])
def test_real_stanza_matches_labeled_graph(case_id, check):
    note, batch = _result(case_id)
    entities = {item["id"]: item for item in note["expected"]["entities"]}
    expected_entities = {(e["type"].casefold(), e["mention"]["start"], e["mention"]["end"]) for e in entities.values()}
    spans = {}
    actual_entities = set()
    for mention in batch.proposal.mentions:
        fields = mention.local_id.split(":")
        if len(fields) == 3 and fields[0] == "mention" and all(value.isdecimal() for value in fields[1:]):
            start, end = int(fields[1]), int(fields[2])
        else:
            start = note["text"].find(mention.mention_quote)
            assert start >= 0 and note["text"].find(mention.mention_quote, start + 1) < 0
            end = start + len(mention.mention_quote)
        assert note["text"][start:end] == mention.mention_quote
        spans[mention.local_id] = (start, end)
        actual_entities.add(((mention.proposed_type or "").casefold(), start, end))
    expected_edges = {(edge["predicate"].casefold(),
        entities[edge["subject_id"]]["mention"]["start"], entities[edge["subject_id"]]["mention"]["end"],
        entities[edge["object_id"]]["mention"]["start"], entities[edge["object_id"]]["mention"]["end"],
        edge.get("polarity", "positive"), edge.get("commitment", "asserted"),
        edge["evidence"]["start"], edge["evidence"]["end"]) for edge in note["expected"]["relationships"]}
    actual_edges = set()
    for fact in batch.proposal.facts:
        assert isinstance(fact.object, ProviderEntityObject), "literal facts are not covered by this graph corpus"
        assert fact.subject_entity_ref in spans and fact.object.entity_ref in spans
        start = note["text"].find(fact.assertion_quote)
        assert start >= 0 and note["text"].find(fact.assertion_quote, start + 1) < 0
        actual_edges.add((fact.predicate_id.casefold(), *spans[fact.subject_entity_ref],
                          *spans[fact.object.entity_ref], fact.polarity, fact.commitment,
                          start, start + len(fact.assertion_quote)))
    expected_states = {(entity["mention"]["start"], entity["mention"]["end"], entity["state"].casefold())
                       for entity in entities.values() if entity.get("state")}
    actual_states = set()
    for state in batch.proposal.action_states:
        start = note["text"].find(state.action_anchor_quote)
        assert start >= 0 and note["text"].find(state.action_anchor_quote, start + 1) < 0
        actual_states.add((start, start + len(state.action_anchor_quote), state.state_id.casefold()))
    detail = {"expected": note["expected"], "names": [vars(n) for n in batch.names],
              "proposal": batch.proposal.model_dump(mode="json"), "actual_edges": actual_edges}
    if check == "entities":
        assert actual_entities == expected_entities, detail
    elif check == "relationships":
        assert {edge[:7] for edge in actual_edges} == {edge[:7] for edge in expected_edges}, detail
    elif check == "citations":
        assert actual_edges == expected_edges, detail
    else:
        assert actual_states == expected_states, detail


@pytest.mark.parametrize(("language", "text", "subject", "lemma", "verb", "object_quote"), [
    ("en", "Mira curates Orion.", "Mira", "curate", "curates", "Orion"),
    ("es", "Lina coordina Nebula.", "Lina", "coordinar", "coordina", "Nebula"),
    ("en", "Mara mentors Ivo.", "Mara", "mentor", "mentors", "Ivo"),
    ("en", "Priya coaches Tomas.", "Priya", "coach", "coaches", "Tomas"),
    ("en", "Morgan advises Imani.", "Morgan", "advise", "advises", "Imani"),
    ("es", "Rosa asesora a Miguel.", "Rosa", "asesorar", "asesora", "Miguel"),
    ("es", "Lucia capacita a Mateo.", "Lucia", "capacitar", "capacita", "Mateo"),
    ("es", "Diego entrevista a Elena.", "Diego", "entrevistar", "entrevista", "Elena"),
])
def test_real_stanza_keeps_open_verb_and_direction(language, text, subject, lemma, verb, object_quote):
    proposal = _extractor().extract(text=text, language=language).proposal
    mentions = {item.local_id: item.mention_quote for item in proposal.mentions}
    assert any(fact.predicate_id in {lemma, verb} and fact.predicate_anchor_quote == verb
               and mentions.get(fact.subject_entity_ref) == subject
               and isinstance(fact.object, ProviderEntityObject)
               and mentions.get(fact.object.entity_ref) == object_quote
               and fact.polarity == "positive" and fact.commitment == "asserted"
               for fact in proposal.facts)
