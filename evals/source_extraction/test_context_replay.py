"""Controlled proof of the direct history continuation and its isolation."""
import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from belief_extractor_eval_fixture import NOW, SCOPE, class_under_test, rule_pack
from belief_extractor_eval_notes import NOTES
from belief_worlds.context_replay import DirectHistory
from belief_worlds.producer import ExtractorSession
from belief_worlds.replay import ReplayInputError
from belief_worlds.replay_context import ContextGrant, ReplayProfile
from test_belief_world_replay import _delivery, _lead, _policy


def test_direct_history_uses_exact_resolved_result_and_forks():
    note = NOTES[0]
    first = _delivery(note, "first", 0)
    second = _delivery(note, "second", 1)
    third = _delivery(note, "third", 1)
    payload = _lead(note, note.person, note.lead)
    sut, control = class_under_test(note, payload, payload, payload)
    session = ExtractorSession(sut, rule_pack(note.language), _policy(), lambda: NOW)
    profile = ReplayProfile(context_authorize=ContextGrant.for_request, principal="test")
    history = DirectHistory(SCOPE, lambda: NOW, profile)

    def advance(branch, message):
        read = branch.begin(message)
        source = sut.extract_source(message)
        resolved = sut.resolve(source, read.reader, context_as_of=read.reader.as_of)
        result = sut.assess(resolved)
        with patch.object(sut, "resolve", side_effect=AssertionError("resolved twice")), \
             patch.object(sut, "assess", side_effect=AssertionError("assessed twice")), \
             patch.object(sut, "extract_source", side_effect=AssertionError("dispatched twice")):
            report = branch.advance(read, resolved, result, session)
        json.dumps(report)
        assert branch.steps[-1].resolved is resolved
        return read, report

    prior, report = advance(history, first)
    assert not prior.current()
    assert report["admitted"]
    left, right = history.fork(), history.fork()
    assert left.graph is right.graph is history.graph
    assert left.steps == right.steps == []
    left_read, left_report = advance(left, second)
    assert left_read.sources == (first,)
    assert any(h.name == note.person for h in left_read.hints)
    assert left_report["read_hits"] > 0
    assert right.graph is history.graph and right.steps == []
    advance(right, third)
    assert left.graph is not right.graph
    assert [action for action, _ in control.events].count("sdk") == 3
    with pytest.raises(ReplayInputError):
        left.begin(second)


def test_history_denial_and_expiry():
    note = NOTES[0]
    message = _delivery(note, "first", 0)
    now = [NOW]
    granted = [True]
    profile = ReplayProfile(context_authorize=lambda request: ContextGrant.for_request(request) if granted[0] else None,
                            principal="test")
    history = DirectHistory(SCOPE, lambda: now[0], profile)
    read = history.begin(message)
    assert read.current()
    granted[0] = False
    assert not read.current()
    with pytest.raises(OSError):
        read.reader._check(read.snapshot)
    with pytest.raises(ReplayInputError):
        history.begin(message)
    granted[0] = True
    now[0] += timedelta(minutes=3)
    assert not read.current()
    with pytest.raises(OSError):
        read.reader._check(read.snapshot)
