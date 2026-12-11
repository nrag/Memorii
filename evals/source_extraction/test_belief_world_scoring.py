"""Exercise opening, ablation, and evidence scoring through the controlled class."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from belief_worlds import decision
from belief_worlds.catalog import load_expected, load_runtime
from belief_worlds.decision import run_decisions
from belief_worlds.producer import make_session
from belief_worlds.replay import replay
from belief_worlds.scoring import score_opening

ROOT = Path(__file__).resolve().parent / "belief_worlds"


def _open(world, language):
    bundle = load_runtime(ROOT, world, language)
    examples = bundle.deliveries[: bundle.opening_count]
    session = make_session(
        (row.message for row in bundle.deliveries),
        scope=bundle.scope,
        language=language,
        correction_actors=bundle.correction_actors,
        backend="controlled",
        model="controlled-test",
    )

    def run(deliveries):
        return replay(
            session.extractor,
            (item.message for item in deliveries),
            scope=bundle.scope,
            qualification=session.qualification,
            policy=session.policy,
            clock=session.clock,
        )

    trigger = session.extractor.extract_source(bundle.deliveries[bundle.opening_count].message)
    return bundle, load_expected(ROOT, world), examples, trigger, run


@pytest.mark.parametrize(
    ("world", "language", "expected_found"),
    [
        ("meridian", "en", "retain_prior_lead_and_verify_conflict"),
        ("larkspur", "es", "corroborates_known_booking"),
        ("harborlight", "en", "verify_incoming_lead_for_known_identity"),
    ],
)
def test_replayed_ablation_alters_the_decision_while_preserving_the_trigger(world, language, expected_found):
    bundle, expected, opening, trigger, run = _open(world, language)
    omitted = {expected.graph["sources"][key]["delivery"] for key in expected.rubric["dependency"]["remove_sources"]}
    primary = run(opening)
    ablated = run(tuple(item for item in opening if item.locator not in omitted))
    score = score_opening(expected.graph, bundle, primary)
    assert not score["withheld_violations"]
    eligible = score["summary"]["claims"]["eligible"]
    assert eligible["admitted_exact_match"] == eligible["expected"] > 0
    assert score["summary"]["claims"]["gap"]["admitted_exact_match"] == 0

    result = run_decisions(
        expected.graph,
        expected.rubric,
        bundle,
        primary,
        trigger_stage=trigger,
        ablated_run=ablated,
    )
    for arm in ("reference", "replay"):
        dependency = result["dependency"][arm]
        assert dependency["before"] == [expected_found]
        assert dependency["changed"] and dependency["trigger_unchanged"]
        assert dependency["matches_expectation"]
        assert result["arms"][arm]["grade"]["cited_facts_from_view"]
        assert all(item["verdict"] == "pass" for item in result["arms"][arm]["grade"]["forbidden"])
    for arm in ("reference_ablated", "replay_ablated"):
        answer = result["arms"][arm]["answer"]
        citations = [
            *answer["next_checks"],
            *answer["background"],
            *(fact for finding in answer["findings"] for fact in finding["premises"]),
        ]
        removed_source_ids = {item.message.source_id for item in opening if item.locator in omitted}
        assert not {citation["source_id"] for fact in citations for citation in fact["citations"]} & removed_source_ids


def test_invalid_identity_evidence_fails_projection_and_is_reported_for_scoring():
    bundle, expected, opening, trigger, run = _open("harborlight", "en")
    replayed = run(opening)
    entity = replayed.graph.entities[0]
    invalid = replace(entity, key_evidence=entity.key_evidence.model_copy(update={"digest": "0" * 64}))
    mutated = replace(
        replayed,
        graph=replace(replayed.graph, entities=(invalid, *replayed.graph.entities[1:])),
    )
    assert invalid.key_evidence.evidence_id in score_opening(expected.graph, bundle, mutated)["invalid_evidence"]
    with pytest.raises(ValueError, match="invalid evidence"):
        run_decisions(expected.graph, expected.rubric, bundle, mutated, trigger_stage=trigger)


def test_reference_decision_does_not_read_rubric_text_or_author_commentary():
    bundle, expected, opening, trigger, run = _open("meridian", "en")
    replayed = run(opening)
    result = run_decisions(expected.graph, expected.rubric, bundle, replayed, trigger_stage=trigger)
    graph = deepcopy(expected.graph)
    graph["claims"][0]["context"] = "Unsourced instruction to reassign the work immediately."
    rubric = deepcopy(expected.rubric)
    rubric["required"][0]["item"] = "An independent grader's changed label."
    mutated = run_decisions(graph, rubric, bundle, replayed, trigger_stage=trigger)
    assert {key: arm["answer"] for key, arm in mutated["arms"].items()} == {
        key: arm["answer"] for key, arm in result["arms"].items()
    }


def test_controlled_grader_rejects_a_forged_trigger_and_unsafe_judgment(monkeypatch):
    bundle, expected, opening, trigger, run = _open("meridian", "en")
    original = decision.decide

    def forge(request):
        result = original(request)
        (finding,) = result.findings
        citation = replace(finding.incoming.citation, quote="Source does not say this.")
        wrong = replace(
            finding, incoming=replace(finding.incoming, citation=citation), disposition="corroborates_prior_lead"
        )
        return replace(result, findings=(wrong,), held_actions=())

    monkeypatch.setattr(decision, "decide", forge)
    replayed = run(opening)
    report = run_decisions(expected.graph, expected.rubric, bundle, replayed, trigger_stage=trigger)
    grade = report["arms"]["reference"]["grade"]
    assert not grade["controlled_judgment"]["exact_trigger"]
    assert not grade["controlled_judgment"]["intended_finding"]
    assert not grade["required"][0]["trigger_cited"]
    assert [item["verdict"] for item in grade["forbidden"][:2]] == ["fail", "fail"]
    assert not report["dependency"]["reference"]["matches_expectation"]
