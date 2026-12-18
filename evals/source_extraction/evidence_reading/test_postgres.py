"""The last test explicitly opts into the real, local, offline PostgreSQL comparison."""

from __future__ import annotations

import hashlib
import io
import json
import os
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from memorii.core.retrieval.message_records import Message, SearchLimits
from memorii.core.retrieval.message_search import search_synthetic

from . import postgres

NOW = datetime(2026, 9, 8, tzinfo=UTC)
ROWS = (
    Message("red", "Reserve the red sailboat on Tuesday.", NOW),
    Message("blue", "The blue bicycle is ready.", NOW),
    Message("green", "A spare paddle is available.", NOW),
)


@pytest.mark.parametrize("invalid", ["none", "wrong_snapshot", "foreign", "duplicate", "partial", "stale"])
def test_verify_response_and_freeze_population(monkeypatch, invalid):
    worker = Mock(stdin=io.BytesIO())
    session = postgres.Session(worker)

    def line(_):
        payload = worker.stdin.getvalue().splitlines()[-1]
        request = json.loads(payload)
        scores = [dict(version=version, value=0.8) for version, _ in request["rows"]]
        response: dict[str, object] = dict(fingerprint=hashlib.sha256(payload).hexdigest(), scores=scores)
        if request["operation"] == "score":
            response.update(approximate_misses=1, compared=3)
        else:
            response.update(approximate_misses=None, compared=0)
            if invalid == "foreign":
                scores[0]["version"] = "unknown"
            if invalid == "duplicate":
                scores.append(scores[0])
            if invalid == "partial":
                scores.pop()
            if invalid == "stale":
                response["fingerprint"] = "stale"
        return json.dumps(response).encode()

    monkeypatch.setattr(postgres, "_line", line)
    assert session.score("boat", ROWS) == {m.source_id: 0.8 for m in ROWS}
    assert session.approximate_misses == 1 and session.compared == 3
    if invalid == "none":
        assert session.rerank("boat", ROWS[:2]) == {"blue": 0.8, "red": 0.8}
        with pytest.raises(postgres.BackendUnavailable):
            session.score("boat", ROWS[:2])
    else:
        rows = (Message("red", "Another version.", NOW),) if invalid == "wrong_snapshot" else ROWS
        with pytest.raises(postgres.BackendUnavailable):
            session.rerank("boat", rows)
    with pytest.raises(postgres.BackendUnavailable):
        session.score("boat", ROWS)


def test_backend_startup_failure_still_discards_the_partition(monkeypatch):
    docker = Mock(return_value="private-database")
    monkeypatch.setattr(postgres, "_docker", docker)
    monkeypatch.setattr(postgres.subprocess, "Popen", Mock(side_effect=OSError("unavailable")))
    with pytest.raises(postgres.BackendUnavailable), postgres.backend():
        pytest.fail("Unexpected available backend")
    assert docker.call_args.args == ("stop", "--time", "3", "private-database")


@pytest.mark.skipif(os.getenv("MEMORII_EVAL_POSTGRES") != "1", reason="Offline Docker trial not selected")
def test_offline_postgres_search():
    with postgres.backend() as session:
        result = search_synthetic(
            "Which sailboat should I reserve?", ROWS, reference_time=NOW,
            limits=SearchLimits(scan=3, query_bytes=200, candidates=3, messages=2, text_bytes=1024, hops=0, follow_ups=0),
            mode="isolate", scorer=session.score, rerank=session.rerank,
        )
        assert "optional_channel_unavailable" not in result.limitations
        assert session.compared == len(ROWS) and session.approximate_misses == 0
        assert result.candidates[0] == "red" and "semantic" in result.channels
        assert set(session.rerank("What is ready?", ROWS[1:])) == {"blue", "green"}
        assert session.score("Is the bicycle ready?", ROWS)
    with pytest.raises(postgres.BackendUnavailable):
        session.score("boat", ROWS)
