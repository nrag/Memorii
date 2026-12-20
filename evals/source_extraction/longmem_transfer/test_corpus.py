"""Separate the complete archive from the eligible discovery population."""

import json

from .corpus import records
from .test_transfer import sample


def test_archive_retains_future_original_without_leaking_into_windows():
    row = sample()
    row["haystack_sessions"][1].append({"role": "assistant", "content": "Received."})
    output = list(records([row, row]))
    for scope in (0, 1):
        scoped = [(kind, data) for kind, data in output if data[0] == scope]
        assert len([data for kind, data in scoped if kind == "original"]) == 4
        assert any("future_hidden" in data for kind, data in scoped if kind == "original")
        (window,) = [data for kind, data in scoped if kind == "window"]
        assert window[2] == ["s0001t0000", "s0001t0001"]
        assert window[3] == "Accepted two items.\nReceived."
    for private in ("has_answer", row["answer"], row["question"], row["question_id"]):
        assert private not in json.dumps(output)


def test_changing_question_or_labels_does_not_change_ingestion():
    row = sample()
    expected = list(records([row]))
    row.update(question="Different?", answer="Changed", answer_session_ids=[])
    assert list(records([row])) == expected
