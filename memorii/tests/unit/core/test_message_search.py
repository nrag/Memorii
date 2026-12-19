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


def test_focused_literal_search_can_replace_only_unprotected_tail():
    initial = (
        Message("seed", "DB-41 pasó a Ñ-20", NOW, "Ana"),
        Message("second", "DB-41 en ruta", NOW, "Ana"),
        Message("third", "DB-41 retrasado", NOW, "Ana"),
        Message("old", "plan", NOW),
        Message("revision", "nuevo plan", NOW),
        Message("weak", "otra cosa", NOW),
        Message("weakest", "otra vez", NOW),
    )
    accounts = (
        Message("a", "Ñ-20 en ruta", NOW, "Ana"),
        Message("b", "Ñ-20 reenviado", NOW, "Luis"),
        Message("c", "Ñ-201 y Ñ-20_ext", NOW, "Ian"),
        Message("d", "Ñ-201, después Ñ-20", NOW, "Luis"),
        Message("e", "Veo Ñ-20", NOW, "Lila"),
    )
    docs = (*initial, *accounts)
    limits = replace(LIMITS, candidates=7, messages=3, hops=0)
    links = (Link("revision", "old", "revision"), Link("b", "a", "forward"))
    query = "¿Llegó DB-41?"
    scores = {m.source_id: 1 - i / 10 for i, m in enumerate(initial)}
    scores.update(old=0.05, revision=0.04)
    rankings = {**scores, "d": 0.99, "e": 0.98}

    def score(question, eligible):
        assert question == query and eligible == docs
        return scores

    def rerank(question, pool):
        assert question == query and len(pool) == limits.candidates
        return {m.source_id: rankings[m.source_id] for m in pool}

    options = dict(limits=limits, links=links, scorer=score, rerank=rerank)
    control = search(docs, query, **options)
    assert not control.rounds
    result = search(docs, query, focused=True, **options)
    assert len(result.rounds) == 1
    attempt = result.rounds[0]
    assert attempt.attempt == FollowUp(0, "Ñ-20", "Ñ-20", "seed")
    assert attempt.admitted == ("d", "e") and attempt.displaced == ("weakest", "weak")
    assert result.hits[:len(control.hits)] == control.hits
    assert {m.source_id for m in control.messages} <= set(result.candidates)
    assert {"old", "revision"} <= set(result.candidates)
    assert result.messages == (accounts[3], accounts[4], initial[0])
    assert "context_limited" in result.limitations and "follow_up_exhausted" not in result.limitations
    for hit in result.hits[len(control.hits):]:
        assert hit.via == "seed" and hit.channel == "literal"
        message = next(m for m in accounts if m.source_id == hit.source_id)
        ((start, end),) = hit.ranges
        assert message.text.encode()[start:end] == "Ñ-20".encode()


def test_focused_search_is_grounded_in_admitted_records_and_shares_one_budget():
    docs = (
        Message("a", "Águila viajó con R-31 y T-42", NOW),
        Message("b", "R-31 salió", NOW),
        Message("c", "T-42 llegó", NOW),
        Message("d", "remoto X-50", NOW),
    )
    query = "¿Dónde quedó águila?"

    def lookup(rounds):
        return search(docs, query, focused=True, limits=replace(LIMITS, hops=0, follow_ups=rounds))

    zero, one, two = (lookup(i) for i in range(3))
    assert not zero.rounds and zero.messages == docs[:1]
    assert one.rounds[0].admitted == ("b",) and one.messages == docs[:2]
    assert zero.limitations[-2:] == one.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")
    assert [r.attempt.query for r in two.rounds] == ["R-31", "T-42"]
    assert two.messages == docs[:3] and "follow_up_exhausted" not in two.limitations
    # A number alone, an unrelated identifier or a different subject cannot seed a lookup.
    for query in ("31", "X-51 águila", "T-420"):
        assert not search(docs, query, focused=True, limits=replace(LIMITS, hops=0)).rounds


def test_focused_search_stops_on_absence_failure_or_no_safe_capacity(monkeypatch):
    docs = (Message("a", "Gate O-12", NOW), Message("b", "O-123", NOW))
    limits = replace(LIMITS, hops=0, follow_ups=3)
    missed = search(docs, "Gate?", focused=True, limits=limits)
    assert len(missed.rounds) == 1 and missed.rounds[0].stop == "no_new_evidence"
    assert missed.messages == docs[:1] and missed.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")
    small = search(docs, "Gate?", focused=True, limits=replace(limits, messages=1))
    assert not small.rounds and "incomplete_support" in small.limitations
    full = search(
        (*docs, Message("c", "now", NOW)), "gate now?", focused=True,
        limits=replace(limits, messages=2, candidates=2), links=(Link("c", "a", "reply"),),
    )
    assert not full.rounds and full.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")

    def fail(*args):
        raise TimeoutError

    monkeypatch.setattr("memorii.core.retrieval.message_search._Snapshot.lookup_identifier", fail)
    failed = search(docs, "Gate?", focused=True, limits=limits)
    assert len(failed.rounds) == 1 and failed.rounds[0].stop == "failed"
    assert failed.limitations[-3:] == ("optional_channel_unavailable", "incomplete_support", "follow_up_exhausted")


def test_complementary_selection_reconsiders_the_pool_without_spending_a_round():
    docs = (
        Message("a", "DB-41 now R-9", NOW, "Ana"),
        Message("b", "DB-41 delay", NOW, "Ana"),
        Message("c", "DB-41 delay repeated", NOW, "Ana"),
        Message("d", "R-9 signed", NOW, "Luis"),
    )
    scores = {"a": 1.0, "b": 0.99, "c": 0.9, "d": 0.1}
    limits = replace(LIMITS, messages=3, hops=0, follow_ups=0)
    options = dict(limits=limits, scorer=lambda *_: scores, rerank=lambda *_: scores)
    assert search(docs, "DB-41?", **options).messages == docs[:3]
    for focused in (False, True):
        result = search(docs, "DB-41?", complementary=True, focused=focused, **options)
        assert result.messages == (docs[0], docs[1], docs[3])
        assert not result.rounds and "follow_up_exhausted" not in result.limitations
        assert not result.links
    distinct = search(docs, "DB-41?", complementary=True, rewrites=("repeated",), **options)
    assert distinct.messages == docs[:3]


def test_complementary_selection_favors_forward_origin_but_keeps_required_correction():
    docs = tuple(Message(k, "cargo " + k, NOW, k) for k in "abcd")
    scores = {"a": 1.0, "b": 0.96, "c": 0.8, "d": 0.01}
    options = dict(limits=replace(LIMITS, messages=3), rerank=lambda *_: scores, complementary=True)
    forward = Link("a", "d", "forward")
    result = search(docs, "cargo?", links=(forward,), **options)
    assert result.messages == (docs[0], docs[1], docs[3]) and result.links == (forward,)
    correction = Link("c", "a", "revision")
    revised = search(docs, "cargo?", links=(forward, correction), **options)
    assert correction in revised.links and len(revised.messages) == 3


@pytest.mark.parametrize("already_visible", [True, False])
def test_distinct_accounts_of_a_new_identifier_outrank_repetition(already_visible):
    docs = (
        Message("seed", "VX-41 restaged aboard O-122", NOW, "Mira"),
        Message("second", "VX-41 awaiting dispatch", NOW, "Mira"),
        Message("third", "VX-41 status unchanged", NOW, "Mira"),
        Message("fourth", "VX-41 status unchanged again", NOW, "Mira"),
        Message("report", "O-122 arrived", NOW, "Felix"),
        Message("copy", "O-122 arrived again", NOW, "Felix"),
        Message("other", "O-122 cargo missing", NOW, "Cam"),
    )
    scores = dict(zip((m.source_id for m in docs), (1.0, 0.99, 0.98, 0.97, 0.04, 0.03, 0.02), strict=True))
    result = search(
        docs, "VX-41 status?", limits=replace(LIMITS, hops=0, messages=4),
        scorer=(lambda *_: scores) if already_visible else None,
        rerank=lambda _, pool: {m.source_id: scores[m.source_id] for m in pool},
        focused=True, complementary=True,
    )
    assert len(result.rounds) == (0 if already_visible else 1)
    assert {m.source_id for m in result.messages} == {"seed", "second", "report", "other"}
    assert not result.links


@pytest.mark.parametrize("complementary", [False, True])
def test_forwarded_copy_does_not_resolve_the_originals_reference(complementary):
    docs = (
        Message("a", "DB-41 now R-9", NOW, "Ana"),
        Message("b", "DB-41 now R-9", NOW, "Ben"),
        Message("c", "R-9 signed", NOW, "Luis"),
    )
    options = dict(
        focused=True, complementary=complementary, links=(Link("b", "a", "forward"),),
        limits=replace(LIMITS, hops=0),
    )
    query = "Who independently confirmed DB-41?"
    found = search(docs, query, **options)
    assert found.messages == docs
    assert found.rounds[0].attempt == FollowUp(0, "R-9", "R-9", "a")
    assert found.rounds[0].admitted == ("c",)
    assert "incomplete_support" not in found.limitations
    missed = search(docs[:2], query, **options)
    assert missed.rounds[0].stop == "no_new_evidence"
    assert missed.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")


@pytest.mark.parametrize("complementary", [False, True])
def test_identifier_match_cannot_replace_the_original_that_connects_it(complementary):
    seed = Message("seed", "DB-41 now called X-10", NOW)
    accounts = tuple(Message(str(i), f"X-10 update {i}", NOW) for i in range(8))
    docs = (seed, *accounts)

    def rerank(_, pool):
        return {m.source_id: 0.01 if m == seed else 0.99 for m in pool}

    options = dict(focused=True, complementary=complementary, rerank=rerank)
    limits = replace(LIMITS, hops=0, messages=6)
    result = search(docs, "DB-41?", limits=limits, **options)
    assert len(result.messages) == 6 and seed in result.messages
    assert "incomplete_support" not in result.limitations
    short = search(docs, "DB-41?", limits=replace(limits, text_bytes=len(seed.text)), **options)
    assert short.messages == (seed,) and "incomplete_support" in short.limitations
    ranked = search_synthetic(
        "DB-41?", docs, reference_time=NOW, limits=limits, mode="ranked",
        focused=True, complementary=complementary, rerank=rerank,
    )
    assert seed not in ranked.messages and "incomplete_support" in ranked.limitations


def test_identifier_already_tried_as_a_canonical_rewrite_is_not_dispatched_again():
    seed = Message("a", "Gate O-12", NOW)
    result = search((seed,), "Gate?", rewrites=("o-12",), focused=True, limits=replace(LIMITS, hops=0))
    assert not result.rounds and result.messages == (seed,)
    assert result.limitations[-2:] == ("incomplete_support", "follow_up_exhausted")
