"""Fixed direct-class cases for claim-local support and final consistency."""

from __future__ import annotations

import pytest
from memorii.core.retrieval.message_records import Link, Message
from memorii.core.retrieval.message_search import IdentifierGap, identifier_gaps

from .reader import Reader
from .test_reader import NOW, Script, chain, claim, step

MESSAGES = (
    Message("z", "Lot L-8 has request A-11 and case B-2.", NOW),
    Message("q", "The courier left.", NOW),
    Message("a", "The museum opened.", NOW),
)
WARN = ("incomplete_support",)
GAPS = (IdentifierGap("z", "A-11", False), IdentifierGap("z", "B-2", True))


def test_all_dangling_bridges_survive_discovery_order_and_a_forward_is_not_an_account():
    visible = (*MESSAGES, Message("u", "B-2 closed.", NOW), Message("v", "A-11 copy.", NOW))
    links = (Link("v", "z", "forward"),)
    query = "Where is L-8?"
    assert tuple(identifier_gaps(query, visible, ("z", "v"), links)) == GAPS
    assert tuple(identifier_gaps(query, visible, ("u", "z", "v"), links)) == GAPS[:1]
    assert not tuple(identifier_gaps(query, visible, ("v",), links))


def pair(first, second, *, sources=("z", "q"), contrary=False):
    messages = {m.source_id: m.text for m in MESSAGES}
    return Script(
        draft=[
            claim(1, first, sources[:1]),
            claim(2, second, sources[1:], "contradicts" if contrary else "supports"),
        ],
        passages=[chain(step(s, messages[s]), n=i) for i, s in enumerate(sources, 1)],
    )


def check(script, **kwargs):
    return Reader(script).read(
        question="What happened?", parts=("First?", "Second?"), messages=MESSAGES,
        reference_time=NOW, mode="routed", evidence_aware=True, **kwargs,
    )


def test_missing_dependency_holds_only_the_affected_sibling_but_unknown_scope_stays_global():
    def run():
        return pair("The request is live.", "The courier left.")

    local = check(run(), limitations=WARN, identifier_gaps=GAPS)
    assert [j.verdict for j in local.judgments] == ["unresolved", "supports"]
    assert [c.ordinal for c in local.checks if c.stage == "support"] == [1]
    global_result = check(run(), limitations=WARN)
    assert all(c.verdict == "unresolved" for c in global_result.judgments)
    assert all(c.passages for c in global_result.judgments)
    with pytest.raises(ValueError, match="Unbound"):
        check(run(), limitations=WARN, identifier_gaps=(IdentifierGap("q", "A-11", True),))
    with pytest.raises(ValueError, match="policy"):
        check(run(), identifier_gaps=GAPS)


def test_reference_in_claim_or_forward_chain_remains_blocked_without_direct_citation():
    script = pair("Update on b-2.", "The museum opened.", sources=("q", "a"))
    result = check(script, limitations=WARN, identifier_gaps=GAPS)
    assert [j.verdict for j in result.judgments] == ["unresolved", "supports"]
    via = pair("The courier left.", "The museum opened.", sources=("q", "a"))
    linked = check(
        via, limitations=WARN, identifier_gaps=GAPS,
        links=(Link("a", "q", "forward"), Link("q", "z", "forward")),
    )
    assert all(j.verdict == "unresolved" for j in linked.judgments)


def test_incompatible_final_verdicts_on_the_same_proposition_are_withheld():
    script = pair("The courier left.", "The courier left.", contrary=True)
    result = check(script)
    assert result.complete
    assert all(j.verdict == "unresolved" and "Conflicting" in j.gap for j in result.judgments)
    other = check(pair("The courier left yesterday.", "The courier left today.", contrary=True))
    assert [j.verdict for j in other.judgments] == ["supports", "contradicts"]


@pytest.mark.parametrize("quoted,expected", [("Café abierto.", "supports"), ("abierto.", "unresolved")])
def test_other_sentence_in_the_same_original(quoted, expected):
    message = Message("m", "Pedido H-8. Café abierto. Ruta X-3.", NOW)
    script = Script(
        draft=[claim(statement="Café abierto.", sources=("m",))], passages=[chain(step("m", quoted))],
    )
    result = Reader(script).read(
        question="¿Está abierto?", messages=(message,), mode="draft", reference_time=NOW, evidence_aware=True,
        limitations=WARN, identifier_gaps=(IdentifierGap("m", "X-3", True),),
    )
    assert result.judgments[0].verdict == expected


def test_evidence_aware_path_still_rejects_nonliteral_quotes_and_failed_calls():
    script = Script(
        draft=[claim(sources=("q",))], passages=[chain(step("q", "The courier arrived."))],
    )
    result = Reader(script).read(
        question="What happened?", messages=MESSAGES, mode="draft", reference_time=NOW, evidence_aware=True,
    )
    assert result.judgments[0].verdict == "unresolved"
    assert result.judgments[0].sources == ()
    bad = check(Script(draft=None))
    assert not bad.complete and bad.failure == "draft_unavailable"
