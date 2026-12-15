"""Source-local grouping before schema population, with no live model or historical fixtures."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, ReviewClient
from memorii.core.semantic_ingestion.mention_grouping import MentionGrouping
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    render_relationship,
)

_TEXT = "Casa Salina alberga Coral. La casa protege Coral."


def _message(text=_TEXT):
    return SourceMessage(source_id="private-source", revision="local", digest=sha256(text.encode()).hexdigest(),
                         text=text, observed_at=datetime(2026, 1, 1, tzinfo=UTC), scope="private-scope")


def _mention(quote, occurrence=1, label: str | None = "edificio"):
    return CatalogueMention(quote=quote, occurrence=occurrence, label=label)


@pytest.fixture
def plan():
    return MentionGrouping(_message(), (
        _mention("Casa Salina"), _mention("Salina"), _mention("Coral", 1, "coleccion"),
        _mention("La casa"), _mention("Coral", 2, "coleccion"),
    ))


def _group(**changes):
    return {"representative": 1, "aliases": [2, 4], "evidence": _TEXT, "occurrence": 1} | changes


def test_nested_contextual_and_repeated_mentions_use_original_occurrences(plan):
    before = plan.observation()
    assert before == {"source_text": _TEXT, "mentions": [
        dict(index=i, **m.model_dump()) for i, m in enumerate(plan.mentions, 1)]}
    repeated = _group(representative=5, aliases=[3])
    result = plan.bind(json.dumps({"groups": [repeated, _group()]}))
    assert [(e.span.start, e.span.quote, e.proposed_type) for e in result.entities] == [
        (0, "Casa Salina", "edificio"), (_TEXT.rindex("Coral"), "Coral", "coleccion")]
    assert all(e.identity == "unresolved" and not e.identity_evidence for e in result.entities)
    assert not result.relationships
    assert plan.observation() == before
    # Grouping a subset never removes unlisted occurrences, even identical ones.
    subset = plan.bind(json.dumps({"groups": [_group()]}))
    assert [e.span.start for e in subset.entities] == [0, _TEXT.index("Coral"), _TEXT.rindex("Coral")]


def test_ambiguous_repeated_names_can_abstain():
    plan = MentionGrouping(_message("Sol y otra Sol."), (_mention("Sol"), _mention("Sol", 2)))
    result = plan.bind('{"groups":[]}')
    assert [e.span.start for e in result.entities] == [0, 11]


def test_citation_must_cover_the_specified_occurrences():
    clause = "Casa Salina abre."
    plan = MentionGrouping(_message(f"{clause} {clause}"), (_mention("Casa Salina", 2), _mention("Salina", 2)))
    group = _group(aliases=[2], evidence=clause)
    with pytest.raises(ValueError, match="cover every occurrence"):
        plan.bind(json.dumps({"groups": [group]}))
    result = plan.bind(json.dumps({"groups": [group | {"occurrence": 2}]}))
    assert result.entities[0].span.start == len(clause) + 1


@pytest.mark.parametrize("changes", [
    {"representative": 6}, {"representative": 0}, {"aliases": [6]}, {"aliases": [True]},
    {"aliases": []}, {"aliases": [1]}, {"aliases": [2, 2]}, {"aliases": [3]},
    {"evidence": "Casa Salina"}, {"evidence": "Salina alberga Coral. La casa"},
    {"evidence": "Casa Salina ... La casa"}, {"occurrence": 2}, {"occurrence": 1.0},
    {"label": "otro"}, {"quote": "Coral"},
])
def test_invalid_group_cannot_replace_or_drop_operands(plan, changes):
    with pytest.raises(ValueError):
        plan.bind(json.dumps({"groups": [_group(**changes)]}))


@pytest.mark.parametrize("other", [_group(), _group(representative=2, aliases=[4]),
                                   _group(representative=4, aliases=[1])])
def test_intersecting_groups_reject_the_whole_reply(plan, other):
    with pytest.raises(ValueError, match="Repeated group member"):
        plan.bind(json.dumps({"groups": [_group(), other]}))


@pytest.mark.parametrize("raw", ['{"groups":[],"groups":[]}', '{"groups":[],"discard":[1]}', '{}'])
def test_closed_reply_shape(plan, raw):
    with pytest.raises(ValueError):
        plan.bind(raw)


def test_invalid_catalogue_cannot_be_hidden_by_grouping(plan):
    for invalid in (_mention("Salina"), _mention("Salina", 2), _mention("Casa", label=None),
                    _mention("Casa", label=" "), _mention("invented")):
        with pytest.raises(ValueError):
            MentionGrouping(plan.message, (*plan.mentions, invalid))
    with pytest.raises(ValueError, match="Stale"):
        MentionGrouping(plan.message.model_copy(update={"text": "new"}), plan.mentions)


def test_registered_dispatch_and_safe_rejections(plan):
    sdk = Mock()
    create = sdk.return_value.responses.create
    client = ReviewClient("offline", lambda: "test-only", lambda: True, sdk)
    observation = plan.observation()
    for row, reason in ((_group(), None), (_group(aliases=[3]), "binding/group_type"),
                        (_group(aliases=["private"]), "schema/groups/1/aliases/1/int_type")):
        create.return_value = SimpleNamespace(model="offline", status="completed",
                                              output_text=json.dumps({"groups": [row]}))
        attempt = ReviewAttempt("group_mentions")
        result = client.request(attempt, observation, plan.bind)
        assert attempt.dispatched and attempt.reason == reason
        assert (result is not None) == (reason is None)
        assert attempt.outcome == ("completed" if reason is None else "malformed")
    request = create.call_args.kwargs
    assert json.loads(request["input"][-1]["content"][0]["text"]) == observation
    assert request["text"]["format"]["schema"]["required"] == ["groups"]
    for change in ({"index": 2}, {"occurrence": 1.0}, {"source_id": "private-source"}):
        invalid = plan.observation()
        invalid["mentions"][0].update(change)
        with pytest.raises(ValueError):
            render_relationship("group_mentions", invalid)
