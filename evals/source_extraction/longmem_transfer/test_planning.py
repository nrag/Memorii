"""Offline tests through the public direct adapter and actual model dispatch boundary."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from belief_worlds.jury_openrouter import OpenRouter
from evidence_holdout import history
from evidence_reading.attempts import Journal, Receipt
from evidence_reading.run import BUDGET

from .indexed import IndexedReader
from .planning import plan
from .retrieve import eligible
from .standard import Dispatch, manifest
from .test_indexed import respond, window_stub
from .test_transfer import sample, stub


def proposal(**updates):
    return {
        "decision": "search",
        "need": 0,
        "gap": "Missing total",
        "anchor": "Cedar",
        "source_id": "s0001t0000",
        "query": "Cedar total",
        **updates,
    }


def example(*, separate_payment=False):
    row = sample()
    row["question"] = "What is the approved total?"
    row["haystack_sessions"][2] = []
    row["haystack_sessions"][1] = [
        {"role": "user", "content": "Approved under Cedar file J7 with ref P9."},
        *[
            {"role": "assistant", "content": f"Other record number {i}."}
            for i in range(1, 24)
        ],
        {"role": "user", "content": "Final payment reached thirty."},
    ]
    if separate_payment:
        # Keep the empty follow-up fixture independent of the final window.
        row["haystack_dates"][2] = row["haystack_dates"][1]
        row["haystack_sessions"][2] = [row["haystack_sessions"][1].pop()]
    return history(row)


def test_full_pool_one_grounded_search_then_rerank(tmp_path):
    public = example()
    calls = []

    def backend(operation, query, rows):
        calls.append((operation, query))
        if operation == "score" and query == public.question:
            return stub(operation, query, rows[:-1])
        if operation == "rerank":
            assert query == public.question
            return {m.source_id: (1.0 if "payment" in m.text else 0.1) for m in rows}
        return stub(operation, query, rows)

    def send(call, budget):
        if (
            call.stage == "hints"
            and "payment" in json.loads(call.user)["current"]["original"]
        ):
            return Receipt(
                b'{"pairs":[{"question":"Cedar?","answer":"thirty","quote":"thirty","context":[]}],"entities":[{"quote":"payment","category":"Cedar","confidence":97}]}',
                1,
                1,
                0.0,
            )
        if call.stage != "plan":
            return respond(call, budget)
        visible = json.loads(call.user)
        assert len(visible["originals"]) == 24
        assert all(
            term not in call.user
            for term in ("future_hidden", "never_show_the_key", "payment", "has_answer")
        )
        return Receipt(json.dumps(proposal()).encode(), 1, 1, 0.0)

    with Journal(
        tmp_path / "calls", run="fixture", model="fixture", budget=BUDGET, send=send
    ) as journal:
        result = IndexedReader(journal, backend, window_stub).retrieve(public)
        p = result.packet
        assert p.planning == "admitted"
        (step,) = p.seed.rounds
        assert step.admitted == ("s0001t0024",) and step.displaced == ("s0001t0023",)
        assert len(p.seed.candidates) == 24 and p.seed.candidates[0] == "s0001t0024"
        assert {h.channel for h in p.seed.hits if h.source_id == "s0001t0024"} >= {
            "qa",
            "entities",
            "semantic",
        }
        assert {m.source_id for m in p.seed.messages} >= {"s0001t0000", "s0001t0024"}
        assert calls == [
            ("build", ""),
            ("score", public.question),
            ("rerank", public.question),
            ("score", "Cedar total"),
            ("rerank", public.question),
        ]
        assert "Cedar" not in json.dumps(result.record())
        result.verify(public)


def test_selected_semantic_distractor_does_not_resolve_gap(tmp_path):
    row = sample()
    row["question"] = "What is the approved total?"
    # A same-session pair would already surface the distractor before planning.
    row["haystack_dates"][2] = row["haystack_dates"][1]
    row["haystack_sessions"][1] = [{"role": "user", "content": "Approved under Cedar."}]
    row["haystack_sessions"][2] = [{"role": "assistant", "content": "Lunch tomorrow."}]
    public = history(row)

    def backend(operation, query, rows):
        if operation == "score" and query == public.question:
            return stub(operation, query, rows[:1])
        return stub(operation, query, rows)

    def send(call, budget):
        if call.stage == "plan":
            return Receipt(json.dumps(proposal()).encode(), 1, 1, 0.0)
        return respond(call, budget)

    with Journal(
        tmp_path / "calls", run="fixture", model="fixture", budget=BUDGET, send=send
    ) as journal:
        packet = IndexedReader(journal, backend, window_stub).retrieve(public).packet
        assert packet.planning == "admitted" and not packet.gaps
        assert len(packet.seed.messages) == 2
        assert packet.limitations == ("incomplete_support", "follow_up_exhausted")


def test_support_outside_top_twelve_suppresses_search(tmp_path):
    scores = []

    def backend(operation, query, rows):
        if operation == "score":
            scores.append(query)
        return stub(operation, query, rows)

    def send(call, budget):
        if call.stage == "plan":
            assert (
                json.loads(call.user)["originals"][12]["text"]
                == "Other record number 12."
            )
        return respond(call, budget)

    public = example()
    with Journal(
        tmp_path / "log", run="fixture", model="fixture", budget=BUDGET, send=send
    ) as journal:
        p = IndexedReader(journal, backend, window_stub).retrieve(public).packet
        assert p.planning == "satisfied" and not p.seed.rounds
        assert scores == [public.question]


@pytest.mark.parametrize(
    "updates,expected",
    [
        ({"need": 2}, "invalid"),
        ({"source_id": "not-visible"}, "invalid"),
        ({"anchor": "Cedar", "source_id": ""}, "invalid"),
        ({"query": "Cedar invented"}, "invalid"),
        (
            {"query": "total approved the is What", "anchor": "total", "source_id": ""},
            "invalid",
        ),
        ({"query": "Cedar", "anchor": "total"}, "invalid"),
        ({"gap": ""}, "invalid"),
        (
            {"decision": "unsupported", "query": "", "anchor": "", "source_id": ""},
            "unsupported",
        ),
    ],
)
def test_no_search_when_unbound(tmp_path, updates, expected):
    searches = []

    def backend(operation, query, rows):
        if operation == "score":
            searches.append(query)
        return stub(operation, query, rows)

    def send(call, budget):
        if call.stage == "plan":
            return Receipt(json.dumps(proposal(**updates)).encode(), 1, 1, 0.0)
        return respond(call, budget)

    public = example()
    with Journal(
        tmp_path / "log", run="fixture", model="fixture", budget=BUDGET, send=send
    ) as journal:
        result = IndexedReader(journal, backend, window_stub).retrieve(public)
        assert result.packet.planning == expected
        assert result.packet.seed.messages and not result.packet.seed.rounds
        assert searches == [public.question]
        if expected == "invalid":
            with pytest.raises(ValueError, match="Incomplete retrieval"):
                result.verify(public)


def test_terra_run_plans_with_luna_and_reuses_only_exact_pool(tmp_path, monkeypatch):
    calls = []

    def post(self, data, **kwargs):
        body = json.loads(data)
        calls.append(body["model"])
        assert body["response_format"]["json_schema"]["name"] == "evidence_plan"
        content = respond(SimpleNamespace(stage="plan"), BUDGET).content.decode()
        return SimpleNamespace(
            error=None,
            body={
                "model": body["model"],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
            },
        )

    monkeypatch.setattr(OpenRouter, "post", post)
    public = example()
    originals = eligible(public)[:24]
    sender = Dispatch("fixture", "terra")
    with Journal(
        tmp_path / "log",
        run="fixture",
        model=sender.reader.slug,
        budget=BUDGET,
        send=sender,
    ) as journal:
        for rows in (
            originals,
            originals,
            originals[::-1],
            (replace(originals[0], text="Changed"), *originals[1:]),
        ):
            assert (
                plan(journal, "scope", public.clock, (public.question,), rows).decision
                == "satisfied"
            )
        assert journal.totals()["reused"] == 1
    assert calls == [manifest("terra")["planner"]["slug"]] * 3
    assert sender.reader.slug not in calls


@pytest.mark.parametrize("failure", ["score", "rerank", "empty", "malformed"])
def test_failure_preserves_initial_selection(tmp_path, failure):
    public = example(separate_payment=True)
    events = []

    def backend(operation, query, rows):
        events.append(operation)
        if operation == "score" and query == public.question:
            return stub(operation, query, rows[:-1])
        if len(events) > 3 and operation == failure:
            raise OSError("offline failure")
        if operation == "score" and failure == "empty":
            return {}
        return stub(operation, query, rows)

    def send(call, budget):
        if call.stage == "plan":
            raw = (
                b'{"need":1,"need":0}'
                if failure == "malformed"
                else json.dumps(proposal()).encode()
            )
            return Receipt(raw, 1, 1, 0.0)
        return respond(call, budget)

    with Journal(
        tmp_path / "log", run="fixture", model="fixture", budget=BUDGET, send=send
    ) as journal:
        p = IndexedReader(journal, backend, window_stub).retrieve(public).packet
        assert p.seed.messages == eligible(public)[:12]
        assert len(p.seed.rounds) == int(failure != "malformed")
        if failure == "malformed":
            assert journal.totals()["attempts"] == 25 + BUDGET.per_request
        assert p.planning == {
            "malformed": "unavailable",
            "empty": "no_new_evidence",
        }.get(failure, "failed")
