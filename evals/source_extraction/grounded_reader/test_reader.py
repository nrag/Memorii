"""Direct, credential-free proofs over released synthetic records."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from memorii.core.prompts.render import PromptRenderer
from memorii.core.retrieval.message_records import Link, Message

from . import Reader, Request, decode, prompt
from .models import Mode
from .transport import SCHEMAS

NOW = datetime(2026, 9, 10, 20, tzinfo=UTC)
SHEET = (
    Message("a", "Caf\u00e9: permit X.", NOW),
    Message("b", "Permit Y replaces X.", NOW),
    Message("c", "Permit Y is in force.", NOW),
    Message("d", "Other permit Z.", NOW),
)
ONE = "Permit Y is in force."
TWO = "A separate permit exists."


def claim(n=1, statement=ONE, sources=("c",), verdict="supports", gap=""):
    return dict(
        ordinal=n, part=n, statement=statement, sources=sources, verdict=verdict,
        explanation="According to the delivered record.", gap=gap,
    )


def step(source="c", quote=ONE, **fields):
    return dict(source=source, quote=quote, premise="Exact reported wording.", **fields)


def chain(*evidence, n=1):
    return dict(ordinal=n, evidence=evidence)


def review(*evidence, n=1, verdict="supports", implies="supports", gap=""):
    return dict(
        ordinal=n, verdict=verdict, explanation="Reviewed premise.", draft_implies=implies,
        gap=gap, evidence=evidence,
    )


def path(*steps, n=1, current="c", result="matches"):
    return dict(
        ordinal=n, steps=steps, current_source=current, result=result,
        explanation="Identity continues through replacement.",
    )


def proof(*evidence, n=1, yes="proven", no="unproven", gap=""):
    return dict(
        ordinal=n, affirmative=yes, negative=no, gap=gap, explanation="One set of records.",
        evidence=evidence,
    )


class Script:
    def __init__(self, **responses):
        self.responses = responses
        self.calls: list[Request] = []

    def __call__(self, request: Request) -> bytes | None:
        self.calls.append(request)
        value = self.responses[request.stage]
        if value is None or isinstance(value, bytes):
            return value
        return json.dumps({"choices" if request.stage == "clock" else "claims": value}).encode()

    def read(
        self, *, messages=SHEET, statements=(ONE,), parts=(), links=(), mode: Mode = "routed", limitations=(),
    ):
        return Reader(self).read(
            question="What happened?", messages=messages, statements=statements, parts=parts,
            reference_time=NOW, links=links, mode=mode, limitations=limitations,
        )


def test_open_question_frozen_before_drafting_and_empty_draft():
    parts = ("Which permit?", "When?")
    run = Script(draft=[claim()], passages=[chain(step())])
    reading = run.read(statements=(), parts=parts)
    assert reading.complete and reading.provisional and reading.uncovered == parts[1:]
    assert reading.judgments[0].verdict == "supports"
    before = json.loads(run.calls[0].user)
    assert before["parts"] == list(parts) and before["statements"] == [] and before["claims"] == []
    assert json.loads(run.calls[1].user)["claims"][0]["statement"] == ONE
    empty = Script(draft=[]).read(statements=(), parts=parts)
    assert empty.complete and not empty.judgments and empty.uncovered == parts


def test_unknown_source_replaced_and_removal_flagged():
    run = Script(
        draft=[claim(sources=("b", "invented"))], passages=[chain(step())], review=[review(step())],
    )
    reading = run.read()
    assert reading.checks[0].removed == ("b", "invented")
    assert reading.judgments[0].sources == ("c",)
    assert [r.stage for r in run.calls] == ["draft", "passages", "review"]
    assert all("invented" not in r.user for r in run.calls)


def test_unselected_neighbor_duplicate_and_future_rejected_before_dispatch():
    run = Script()
    with pytest.raises(ValueError):
        run.read(links=(Link("a", "missing", "forward"),))
    with pytest.raises(ValueError):
        run.read(messages=(SHEET[0], SHEET[0]))
    with pytest.raises(ValueError):
        run.read(messages=(Message("x", "Tomorrow.", NOW + timedelta(days=1)),))
    with pytest.raises(ValueError):
        run.read(links=(Link("a", "c", "reply"),))
    assert not run.calls


@pytest.mark.parametrize("bad", [
    None, b'\xff', b'{"claims":[]}', b'{"claims":[],"claims":[]}', b'{"claims":[{"ordinal":1,"ordinal":1}]}',
    b'{"claims":[{"ordinal":true,"evidence":[]}]}', b'{"claims":[{"ordinal":"1","evidence":[]}]}',
    b'{"claims":[{"ordinal":1.0,"evidence":[]}]}', b'{"claims":[{"ordinal":1,"evidence":[]}],"version":1}',
    [chain(step(), n=2)], [chain(step()), chain(step())], [chain(step(expected_ids=["bad"]))],
])
def test_malformed_or_missing_batch_is_not_abstention(bad):
    run = Script(draft=[claim()], passages=bad)
    reading = run.read()
    assert not reading.complete and not reading.judgments
    assert reading.failure == ("passages_unavailable" if bad is None else "passages_malformed")
    if isinstance(bad, bytes):
        with pytest.raises(ValueError):
            decode(run.calls[1], bad)


def test_byte_offsets_adjacent_passages_and_distinct_witnesses():
    run = Script(
        draft=[claim(sources=("a",))],
        passages=[chain(step("a", "Caf\u00e9"), step("a", ": permit"))],
    )
    answer, = run.read().judgments
    assert answer.sources == ("a",)
    assert [(p.start, p.end) for p in answer.passages] == [(0, 5), (5, 13)]
    assert all(SHEET[0].text.encode()[p.start:p.end] == p.quote.encode() for p in answer.passages)


@pytest.mark.parametrize("invalid", [
    chain(step("a", "Cafe")), chain(step("b", ONE)), chain(step("absent")),
    chain(step("a", "permit X"), step("a", "X")), chain(step(), step()), chain(step("e", "aa")),
])
def test_bad_proof_loses_only_its_claim(invalid):
    run = Script(
        draft=[claim(n=2, statement=TWO, sources=("d",)), claim()],
        passages=[chain(step("d", "Other"), n=2), invalid],
    )
    reading = run.read(messages=SHEET + (Message("e", "aaa", NOW),), statements=(ONE, TWO), mode="draft")
    assert reading.complete and [c.verdict for c in reading.judgments] == ["unresolved", "supports"]
    assert reading.routes[0].proof_gap and not reading.routes[1].proof_gap
    assert not reading.judgments[0].sources and reading.judgments[1].sources == ("d",)


def test_incidental_reversal_needs_every_passage_and_same_sources():
    first = step("a", "Caf\u00e9")
    second = step("a", "permit X")
    other = step("d", "Other")
    for offered, expected in [([first], "supports"), ([first, second], "contradicts")]:
        run = Script(
            draft=[claim(sources=("a",)), claim(2, TWO, ("d",), "unresolved", "Check")],
            passages=[chain(first, second), chain(other, n=2)],
            review=[
                review(other, n=2),
                review(*offered, verdict="contradicts", implies="contradicts"),
            ],
        )
        reading = run.read(statements=(ONE, TWO), mode="reviewed")
        assert reading.judgments[0].verdict == expected
        assert len(run.calls) == 3


@pytest.mark.parametrize("implies,complete,verdict,opposition", [
    ("contradicts", True, "unresolved", True),
    ("contradicts", False, "supports", True),
    ("supports", True, "supports", False),
    ("unclear", True, "supports", False),
])
def test_sibling_review_checks_rationale_without_replacing_the_chain(implies, complete, verdict, opposition):
    first, second = step("a", "Caf\u00e9"), step("a", "permit X")
    other = step("d", "Other")
    offered = (first, second) if complete else (first,)
    run = Script(
        draft=[claim(sources=("a",)), claim(2, TWO, ("d",), "unresolved", "Need confirmation.")],
        passages=[chain(first, second), chain(other, n=2)],
        review=[review(other, n=2), review(*offered, implies=implies)],
        opposition=[proof(first, second), proof(other, n=2)],
    )
    reading = run.read(statements=(ONE, TWO))
    assert reading.routes[0].opposition is opposition
    assert reading.routes[0].corroboration == ("contradicts" if complete and implies == "contradicts" else None)
    assert reading.judgments[0].verdict == verdict
    assert reading.judgments[1].verdict == "supports" and not reading.routes[1].opposition
    assert reading.checks[0].proposal is not None
    assert reading.judgments[0].passages == reading.checks[0].proposal.passages
    if opposition:
        assert json.loads(run.calls[-1].user)["claims"][0]["explanation"] == claim()["explanation"]
    if verdict == "unresolved":
        assert "rationale" in reading.judgments[0].gap


def test_later_reply_triggers_review_but_rejected_rebuttal_keeps_verified_chain():
    run = Script(
        draft=[claim()], passages=[chain(step())],
        review=[review(step("d", "Other"), verdict="contradicts", implies="contradicts")],
        opposition=[proof(step(), yes="unproven", gap="No evidence.")],
    )
    result = run.read(links=(Link("d", "c", "reply"),))
    assert result.judgments[0].verdict == "supports"
    assert result.routes[0].opposition and not result.routes[0].proof_gap
    assert result.checks[-1].decision == "unsupported_downgrade"


def test_explicit_support_shortfall_and_unsettled_rationale():
    run = Script(draft=[claim()], passages=[chain(step())])
    answer, = run.read(limitations=("incomplete_support",)).judgments
    assert answer.verdict == "unresolved" and answer.sources == ("c",)
    run = Script(
        draft=[claim()], passages=[chain(step())], review=[review(step(), implies="contradicts")],
        opposition=[proof(step())],
    )
    answer, = run.read(links=(Link("d", "c", "reply"),)).judgments
    assert answer.verdict == "unresolved" and "rationale" in answer.gap


A = step("a", "permit X")
B = step("b", "Permit Y replaces X.")
C = step()
ORIGIN = dict(A, parent=None, effect="origin")
REPLACE = dict(B, parent="a", effect="replaces")
FACT = dict(C, parent="b", effect="establishes")


def sequence(line, challenge, *, sources=("a", "b", "c"), verdict="unresolved", gap="Unclear"):
    evidence = tuple(x for x in (A, B, C) if x["source"] in sources)
    return Script(
        draft=[claim(sources=sources, verdict=verdict, gap=gap)], passages=[chain(*evidence)],
        review=[review(*evidence, verdict=verdict, implies=verdict, gap=gap)],
        continuity=[line], opposition=[challenge],
    )


def test_continuity_and_opposition_independent_and_equal_proof_tie():
    run = sequence(path(ORIGIN, REPLACE, FACT), proof(A, B, C))
    result = run.read(links=(Link("b", "a", "revision"),))
    assert result.checks[-1].decision == "continuity"
    assert result.judgments[0].explanation == "Identity continues through replacement."
    left, right = run.calls[-2:]
    assert left.upstream == right.upstream and left.user == right.user
    assert [left.stage, right.stage] == ["continuity", "opposition"]
    assert "Identity continues" not in right.user
    changed = sequence(path(ORIGIN, REPLACE, FACT, result="incompatible"), proof(A, B, C))
    conflicting = changed.read(links=(Link("b", "a", "revision"),))
    assert result.routes == conflicting.routes
    assert conflicting.checks[-1].decision == "conflicting_proofs"
    assert conflicting.judgments[0].verdict == "unresolved"
    assert changed.calls[-1] == right


@pytest.mark.parametrize("line,reason", [
    (path(ORIGIN, dict(REPLACE, effect="establishes"), FACT), "no_identity_link"),
    (path(ORIGIN, REPLACE, dict(FACT, parent="a")), "inactive_parent"),
    (path(ORIGIN, dict(REPLACE, effect="distinguishes"), FACT), "inactive_parent"),
    (path(ORIGIN, REPLACE, FACT, current="b"), "stale_current"),
    (path(ORIGIN, FACT, REPLACE), "delivery_order"),
    (path(ORIGIN, REPLACE, dict(FACT, parent="c")), "inactive_parent"),
])
def test_bad_transition_leaves_independent_opposing_proof(line, reason):
    reading = sequence(line, proof(A, B, C)).read()
    assert reading.checks[-3].decision == reason
    assert reading.judgments[0].verdict == "supports"
    assert reading.checks[-1].decision == "opposition"


def test_corresponding_shorter_proof_wins_and_no_union():
    reading = sequence(path(ORIGIN, REPLACE, FACT), proof(A, C), sources=("a", "c")).read()
    assert reading.judgments[0].sources == ("a", "c")
    assert reading.checks[-1].decision == "opposition"


def test_routed_all_and_missing_checks():
    run = sequence(path(ORIGIN, REPLACE, FACT), proof(A, B, C), verdict="supports", gap="")
    retained = run.read()
    assert [r.stage for r in run.calls] == ["draft", "passages"]
    checked = run.read(mode="all")
    assert checked.judgments == retained.judgments
    assert checked.checks[-1].decision == "unchanged"
    run.responses["opposition"] = None
    assert run.read(mode="all").failure == "opposition_unavailable"


def timing(n, candidate, *, relation="unrelated", evidence=()):
    return dict(
        ordinal=n, candidate=candidate, relation=relation, evidence=evidence,
        decisive=bool(evidence), dates_unambiguous=bool(evidence), same_local_clock=bool(evidence),
        explanation="This is the signed observation and its deadline.",
    )


@pytest.mark.parametrize("when,relation,expected,seconds", [
    ("15:59", "at_or_before", "supports", -60),
    ("16:00", "at_or_before", "supports", 0),
    ("16:00", "before", "contradicts", 0),
    ("16:01", "at_or_before", "contradicts", 60),
])
def test_signed_clock_locks_one_claim_and_ignores_ineligible_vote(when, relation, expected, seconds):
    deadline = Message("rule", "Sign by 2026-09-10T16:00Z.", NOW)
    observed = Message("signed", f"Signed 2026-09-10T{when}Z.", NOW)
    rule = step("rule", deadline.text)
    event = step("signed", observed.text)
    second = step("d", "Other permit Z.")
    statement = "The form met the cutoff."
    run = Script(
        draft=[claim(1, statement, ("signed", "rule")), claim(2, TWO, ("d",), "unresolved", "No decision")],
        passages=[chain(event, rule), chain(second, n=2)],
        review=[review(event, rule), review(second, n=2, verdict="unresolved", implies="unclear", gap="Pending")],
        clock=[timing(2, 2), timing(1, 1), timing(2, 1), timing(1, 2, relation=relation, evidence=(event, rule))],
        opposition=[proof(event, rule), proof(second, n=2)],
    )
    packet = (deadline, observed, SHEET[3])
    reading = run.read(messages=packet, statements=(statement, TWO))
    assert reading.complete and reading.routes[0].locked and not reading.routes[0].opposition
    assert reading.routes[1].opposition and not reading.routes[1].continuity
    assert reading.judgments[0].verdict == expected and reading.judgments[1].verdict == "supports"
    assert next(e.seconds for e in reading.checks if e.stage == "clock" and e.ordinal == 1) == seconds
    run.responses["clock"].pop()
    assert run.read(messages=packet, statements=(statement, TWO)).failure == "clock_malformed"


def test_unzoned_times_require_a_matching_attested_local_day():
    rule = step("rule", "Firmar hoy a las 16:00.")
    event = step("signed", "Firmado hoy a las 16:01.")
    for source_time in (None, NOW):
        deadline = Message("rule", rule["quote"], NOW, source_time=source_time)
        observation = Message("signed", event["quote"], NOW, source_time=source_time)
        run = Script(
            draft=[claim(sources=("signed", "rule"))], passages=[chain(event, rule)],
            clock=[timing(1, 1), timing(1, 2, relation="at_or_before", evidence=(event, rule))],
        )
        result = run.read(messages=(deadline, observation))
        assert result.routes[0].locked == (source_time is not None)
        assert ("clock" in [r.stage for r in run.calls]) == (source_time is not None)


@pytest.mark.parametrize("when,seconds", [
    ("04:01 PM", 60),
    ("04:01 p.m.", 60),
    ("12:01 AM", -57540),
    ("12:01 PM", -14340),
    ("16:01 +02:00", -7140),
    ("04:01 PM +02:00", -7140),
    ("16:01 -02:00", 7260),
])
def test_clock_consumes_the_full_printed_time(when, seconds):
    deadline = Message("rule", "Sign by 2026-09-10T16:00Z.", NOW)
    observed = Message("signed", f"Signed 2026-09-10 {when}.", NOW, source_time=NOW)
    rule, event = step("rule", deadline.text), step("signed", observed.text)
    run = Script(
        draft=[claim(sources=("signed", "rule"))], passages=[chain(event, rule)],
        clock=[timing(1, 1), timing(1, 2, relation="at_or_before", evidence=(event, rule))],
    )
    reading = run.read(messages=(deadline, observed))
    assert reading.routes[0].locked and reading.checks[-1].decision == "locked_clock"
    assert next(check.seconds for check in reading.checks if check.stage == "clock") == seconds
    assert reading.judgments[0].verdict == ("supports" if seconds <= 0 else "contradicts")


@pytest.mark.parametrize("when", ["14:01 PM", "00:01 AM", "16:01 +02", "16:01 +02:65", "16:01 UTC+02:00"])
def test_invalid_time_suffix_cannot_fall_back_to_a_local_minute(when):
    deadline = Message("rule", "Sign by 2026-09-10T16:00Z.", NOW)
    observed = Message("signed", f"Signed 2026-09-10 {when}.", NOW, source_time=NOW)
    rule, event = step("rule", deadline.text), step("signed", observed.text)
    run = Script(draft=[claim(sources=("signed", "rule"))], passages=[chain(event, rule)])
    result = run.read(messages=(deadline, observed))
    assert not result.routes[0].locked and [r.stage for r in run.calls] == ["draft", "passages"]


def test_corroboration_and_full_chain_required_to_reverse_a_definite_verdict():
    replacement = path(ORIGIN, REPLACE, FACT, result="incompatible")
    for opposing, verdict in [
        (proof(A, B, C, yes="unproven", no="proven"), "contradicts"),
        (proof(A, B, C, yes="unproven", gap="Insufficient."), "supports"),
        (proof(A, B, yes="unproven", no="proven"), "supports"),
    ]:
        run = sequence(replacement, opposing, verdict="supports", gap="")
        assert run.read(mode="all").judgments[0].verdict == verdict


def test_original_citation_gap_cannot_be_resolved_by_fixed_sources_alone():
    run = Script(
        draft=[claim(verdict="unresolved", gap="No confirmation.")],
        passages=[chain(step("c", "elsewhere"))], review=[review(step())], opposition=[proof(step())],
    )
    result = run.read()
    assert result.complete and result.routes[0].proof_gap
    assert result.judgments[0].verdict == "unresolved" and not result.judgments[0].passages


def test_ambiguous_roles_or_unbound_event_cannot_lock():
    deadline = Message("rule", "Sign by 2026-09-10T16:00Z.", NOW)
    observed = Message("signed", "Signed 2026-09-10T16:01Z.", NOW)
    rule = step("rule", deadline.text)
    event = step("signed", observed.text)
    for first in [timing(1, 1), timing(1, 1, relation="ambiguous")]:
        run = Script(
            draft=[claim(sources=("rule",))], passages=[chain(rule)],
            clock=[first, timing(1, 2, relation="before", evidence=(event, rule))],
        )
        reading = run.read(messages=(deadline, observed))
        assert not reading.routes[0].locked and reading.judgments[0].verdict == "unresolved"


def test_registered_contracts_reject_hidden_fields_and_unknown_responses():
    run = Script(draft=[claim()], passages=[chain(step())])
    run.read()
    safe = json.loads(run.calls[0].user)
    for stage in SCHEMAS:
        contract = prompt(stage)
        assert contract.registration_digest
        variables = json.loads(run.calls[0].user)
        variables["messages"][0].update(api_key="private", expected_ids="hidden")
        with pytest.raises(ValueError):
            PromptRenderer().render(contract=contract, variables={"observation": variables})
        variables["messages"][0].pop("expected_ids")
        variables["messages"][0].update(expected_answer="oracle", judge_outputs=["verdict"])
        output = PromptRenderer().render(contract=contract, variables={"observation": variables})
        assert json.loads(output.user) == safe
        with pytest.raises(ValueError):
            SCHEMAS[stage].model_validate_json('{"unexpected_field": true}')
