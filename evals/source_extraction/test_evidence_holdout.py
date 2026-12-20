"""No external corpus or language model needed."""

from dataclasses import asdict

import pytest
from evidence_holdout import history


def sample():
    return {
        "question_id": "sensitive_category_abs", "question": "When?", "question_date": "day three",
        "answer": "hidden answer", "haystack_session_ids": ["a", "b"], "answer_session_ids": ["b"],
        "haystack_dates": ["day one", "day two"],
        "haystack_sessions": [
            [{"content": "An earlier message", "role": "assistant"}],
            [{"content": "Another report", "role": "user", "has_answer": True}],
        ],
    }


def test_full_and_control_have_the_same_clock_and_no_label_metadata():
    row = sample()
    full = history(row)
    control = history(row, references_only=True)
    assert full.clock == control.clock
    assert control.sessions == (full.sessions[1],)
    assert asdict(control) == {
        "question": "When?", "clock": "day three",
        "sessions": ({"position": 1, "recorded": "day two", "turns": (("user", "Another report"),)},),
    }
    row["answer_session_ids"] = ["a"]
    row["haystack_sessions"][1][0]["has_answer"] = False
    assert history(row) == full


def test_ambiguous_controls_and_misaligned_histories_fail_closed():
    row = sample()
    row["haystack_session_ids"] = ["b", "b"]
    with pytest.raises(ValueError, match="ambiguous"):
        history(row, references_only=True)
    row["haystack_dates"] = []
    with pytest.raises(ValueError):
        history(row)
