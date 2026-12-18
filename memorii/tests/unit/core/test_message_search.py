"""The core receives already authorized originals. Hints never grant access."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.retrieval.message_records import (
    Mention,
    Occurrence,
    Pair,
    Projection,
    ProjectionPolicy,
    prefix,
    publish,
)
from memorii.core.retrieval.message_search import (
    FollowUp,
    InsufficientBudget,
    Link,
    Message,
    SearchLimits,
    search_native,
    search_synthetic,
)

NOW = datetime(2026, 3, 21, tzinfo=UTC)
LIMITS = SearchLimits(30, 200, 12, 4, 5000, 1, 1, 2)
POLICY = ProjectionPolicy("sample", "public", "owner", "generator", "prompt", "recent", "verified", 0.9)


def search(rows, query, **kwargs):
    limits = kwargs.pop("limits", LIMITS)
    return search_synthetic(query, rows, reference_time=NOW, limits=limits, mode="isolate", **kwargs)


def test_raw_exact_cut_and_cost():
    rows = tuple(Message(str(i), f"café {i}", NOW) for i in range(9))
    result = search_native("café 0", rows, reference_time=NOW, limits=LIMITS)
    assert rows[0] in result.messages and result.candidates[0] == "0"
    assert result.channels == ("lexical", "metadata", "literal")
    matches = search((Message("s", "💡", NOW),), "💡")
    assert matches.hits[0].ranges == ((0, 4),)
    assert not search(rows, "absent").messages
    assert len(search((rows[0], rows[0]), "café").messages) == 1
    with pytest.raises(ValueError):
        search(rows, "test", limits=replace(LIMITS, scan=8))
    with pytest.raises(InsufficientBudget):
        search(rows, "café", limits=replace(LIMITS, text_bytes=4))
    for incorrect in (replace(rows[0], text="collision"), replace(rows[0], retained_at=NOW + timedelta(seconds=1))):
        with pytest.raises(ValueError):
            search((*rows, incorrect), "café")


def seeded():
    docs = (Message("x", "old", NOW), Message("y", "entrada", NOW), Message("z", "café abierto", NOW))
    spot = Occurrence(0, 5, "café")
    rows = [Projection(m.version, prefix(POLICY, docs[: i + 1]), (), (), NOW, (), ()) for i, m in enumerate(docs)]
    valid = Pair(spot, "reservation", "April", (docs[1].version,))
    rows[-1] = replace(
        rows[-1],
        context_versions=(docs[0].version, docs[1].version),
        pairs=(valid,),
        mentions=(Mention(spot, "venue", 0.9),),
    )
    return docs, tuple(rows)


def test_both_indexes_recover_only_originals():
    docs, rows = seeded()
    for term in ("reservation", "April", "venue"):
        out = search(docs, term, policy=POLICY, index=publish(POLICY, docs, rows))
        assert out.messages == docs[1:]
        assert {"entities", "qa"} <= set(out.channels)
        assert out.links == ()
    weaker = replace(rows[-1], mentions=(replace(rows[-1].mentions[0], confidence=0.899),))
    assert not search(docs, "venue", policy=POLICY, index=publish(POLICY, docs, (*rows[:2], weaker))).messages


def test_prior_version_closure_and_sibling_preservation():
    docs, rows = seeded()
    before = search(docs, "April", policy=POLICY, index=publish(POLICY, docs, rows))
    for refs in (("missing",), (docs[-1].version,), (docs[0].version,) * 2):
        invalid = Pair(Occurrence(6, 13, "abierto"), "April", "missing", refs)
        mixed = replace(rows[-1], pairs=(invalid, *rows[-1].pairs))
        after = search(docs, "April", policy=POLICY, index=publish(POLICY, docs, (*rows[:2], mixed)))
        assert replace(after, discarded=0) == before
    for broken in (
        replace(rows[-1], recorded_at=NOW + timedelta(seconds=1)),
        replace(rows[-1], prefix="another"),
        replace(rows[-1], upstream_versions=("stale",)),
    ):
        assert not search(docs, "April", policy=POLICY, index=publish(POLICY, docs, (*rows[:2], broken))).messages
    stale = publish(POLICY, docs, rows)
    for altered in (replace(stale, seal="bad"), replace(stale, policy=replace(POLICY, branch="other"))):
        result = search(docs, "café", policy=POLICY, index=altered)
        assert result.messages and "optional_channel_unavailable" in result.limitations
    with pytest.raises(ValueError):
        publish(POLICY, docs, rows[1:])


def test_correction_retires_uncited_inputs_and_travels_with_original():
    docs, rows = seeded()
    revised = Link("y", "x", "revision")
    assert not search(docs, "April", policy=POLICY, index=publish(POLICY, docs, rows), links=(revised,)).messages
    assert search(docs, "old", links=(revised,)).messages == docs[:2]
    small = search(docs, "old", links=(revised,), limits=replace(LIMITS, messages=1))
    assert "incomplete_support" in small.limitations
    assert not small.links


def test_reselection_uses_only_admitted_bridge():
    docs = tuple(Message(k, t, NOW) for k, t in zip("abcd", ("quartz", "basalt", "quartz", "ticket"), strict=True))
    links = (Link("d", "a", "reply"), Link("b", "d", "reply"))
    result = search(docs, "quartz basalt", links=links, rewrites=("quartz basalt",), limits=replace(LIMITS, messages=3))
    assert result.messages == (docs[0], docs[1], docs[3])
    assert set(result.links) == set(links)
    limited = search(docs, "quartz basalt", links=links, limits=replace(LIMITS, hops=0))
    assert "d" not in limited.candidates


def test_only_unmet_needs_can_spend_one_round():
    rows = (Message("s", "reference cobalt", NOW), Message("t", "cobalt shipped", NOW))
    limits = replace(LIMITS, hops=0, messages=1)

    def plan(needs, gaps, visible):
        assert gaps == (1,) and visible == rows[:1]
        return FollowUp(1, "cobalt", "cobalt", "s")

    out = search(rows, "reference", rewrites=("progress",), limits=limits, planner=plan)
    assert out.rounds[0].admitted == ("t",)
    assert "context_limited" in out.limitations and "incomplete_support" in out.limitations
    assert not search(rows, "cobalt", limits=limits, planner=plan).rounds

    def fail(query, eligible):
        if query == "cobalt":
            raise TimeoutError()
        return {}

    failed = search(rows, "reference", rewrites=("progress",), limits=limits, scorer=fail, planner=plan)
    assert len(failed.rounds) == 1 and failed.rounds[0].stop == "failed"
    assert failed.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")
    assert failed.messages == rows[:1]
    invalid = search(
        rows,
        "reference",
        rewrites=("progress",),
        limits=limits,
        planner=lambda *_: FollowUp(1, "external", "external", "s"),
    )
    assert not invalid.rounds and invalid.messages == rows[:1]


def test_follow_up_does_not_reset_other_paths_and_envelope_tracks_whole_question():
    docs = tuple(
        Message(str(i), value, NOW)
        for i, value in enumerate(("reference cobalt", "cobalt bridge", "bridge satellite", "unknown-record"))
    )
    result = search_native("reference? status unknown?", docs, reference_time=NOW, limits=LIMITS)
    assert result.rounds and result.rounds[0].admitted == ("3",)
    assert result.messages == (docs[0], docs[1], docs[3])
    reduced = search_native(
        "reference",
        docs,
        reference_time=NOW,
        limits=LIMITS,
        fits=lambda messages, flags: docs[0] not in messages,
    )
    assert reduced.messages == (docs[1],)
    assert "incomplete_support" in reduced.limitations


def test_similar_words_cannot_disqualify_an_unlinked_original():
    docs = tuple(
        Message(str(i), value, NOW)
        for i, value in enumerate(("desk alpha hold", "desk beta ready", "desk beta ready", "desk alpha hold"))
    )
    limits = replace(LIMITS, messages=2)
    result = search(
        docs, "desk request", limits=limits, rerank=lambda query, candidates: {"0": 1.0, "1": 0.9, "2": 0.2, "3": 0.1}
    )
    assert result.exchanges == () and result.messages == docs[:2]
    # A separate authenticated thread supplies the missing positive signal.
    linked = search(
        docs, "desk request", limits=limits, links=(Link("2", "1", "forward"),),
        rerank=lambda query, candidates: {"0": 1.0, "1": 0.9, "2": 0.2, "3": 0.1}
    )
    assert linked.exchanges == (("isolation", "1", "3"),)


def test_similarity_alone_leaves_a_gap_but_never_overruns_capacity():
    docs = (Message("a", "cobalt code", NOW), Message("b", "cobalt resolved", NOW))
    queries = []

    def nearest(query, rows):
        queries.append(query)
        return {"a": 0.99}

    def focus(needs, gaps, visible):
        assert gaps == (0,) and visible == docs[:1]
        return FollowUp(0, "cobalt", "cobalt", "a")

    result = search(
        docs, "resolution?", scorer=nearest, planner=focus, limits=replace(LIMITS, hops=0),
    )
    assert queries == ["resolution?", "cobalt"]
    assert result.rounds[0].admitted == ("b",)
    assert result.messages == docs
    queries.clear()
    full = search(
        docs, "resolution?", scorer=nearest, planner=focus,
        limits=replace(LIMITS, hops=0, messages=1, candidates=1),
    )
    assert queries == ["resolution?"] and not full.rounds
    assert full.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")


def test_reranked_sources_survive_diversity_and_incidental_reply_but_not_required_revision():
    docs = tuple(Message(k, text, NOW) for k, text in (
        ("first", "cargo ready"), ("second", "cargo verified"), ("third", "cargo extra paperwork"),
    ))
    scores = {"first": 1.0, "second": 0.96, "third": 0.1}

    def lookup(link):
        return search(
            docs, "cargo extra paperwork?", links=(Link("third", "first", link),),
            limits=replace(LIMITS, messages=2), rerank=lambda *_: scores,
        )

    assert lookup("reply").messages == docs[:2]
    assert lookup("revision").messages == (docs[0], docs[2])


@pytest.mark.parametrize("query", ["cargo", "cargo paperwork?"])
@pytest.mark.parametrize("first,second", [(1.0, 0.96), (0.8, 1.0)])
def test_admitted_revision_precedes_redundant_literal_or_term_hits(query, first, second):
    docs = tuple(Message(str(i), text, NOW) for i, text in enumerate(
        ("cargo ready", "cargo paperwork", "cargo cancelled"),
    ))

    def choose(mode, size):
        return search_synthetic(
            query, docs, reference_time=NOW, mode=mode, limits=replace(LIMITS, messages=size),
            links=(Link("2", "0", "revision"),), rerank=lambda *_: {"0": first, "1": second, "2": 0.55},
        )

    assert choose("ranked", 2).messages == docs[:2]
    for mode in ("joint", "complete", "isolate"):
        selected = choose(mode, 2)
        assert selected.messages == (docs[0], docs[2])
        assert "incomplete_support" not in selected.limitations
        single = choose(mode, 1)
        if single.messages == docs[:1]:
            assert "incomplete_support" in single.limitations


def test_revision_chain_respects_the_byte_limit_and_independent_needs():
    docs = tuple(Message(str(i), text, NOW) for i, text in enumerate(
        ("cargo ready", "cargo paperwork", "cargo cancelled", "cargo rebooked", "cargo delay"),
    ))
    scores = {"0": 0.95, "1": 1.0, "2": 0.2, "3": 0.1, "4": 0.9}

    def choose(budget, rewrites=()):
        return search(
            docs, "cargo", limits=replace(LIMITS, messages=3, text_bytes=budget), rewrites=rewrites,
            links=(Link("2", "0", "revision"), Link("3", "2", "revision")), rerank=lambda *_: scores,
        )

    chain = (docs[0], docs[2], docs[3])
    size = sum(len(m.text.encode()) for m in chain)
    assert choose(size).messages == chain
    limited = choose(size - 1)
    assert "incomplete_support" in limited.limitations
    assert sum(len(m.text.encode()) for m in limited.messages) < size
    distinct = choose(500, ("paperwork",))
    assert docs[1] in distinct.messages and "incomplete_support" in distinct.limitations


def test_uncovered_question_part_beats_reranker_preference():
    docs = (Message("a", "central quay", NOW), Message("b", "central station", NOW), Message("c", "rail", NOW))
    outcome = search(
        docs, "central?", rewrites=("rail?",), limits=replace(LIMITS, messages=2),
        rerank=lambda *_: {"a": 1.0, "b": 0.99, "c": 0.01},
    )
    assert outcome.messages == (docs[0], docs[2])
