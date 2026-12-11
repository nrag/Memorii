"""Pin the public launcher, gold isolation, and episode evidence scoring."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace

import pytest
from belief_worlds.catalog import CatalogError, load_expected, load_runtime
from belief_worlds.controls import score_control, score_episode, score_review_reads
from belief_worlds.replay import ReplayRun
from run_belief_world_evals import BUNDLE_ROOT, RunSettings, _Execution, main


def test_unreadable_gold_cannot_change_runtime_deliveries(tmp_path):
    root = tmp_path / "worlds"
    shutil.copytree(BUNDLE_ROOT, root)
    before = load_runtime(root, "meridian", "es")
    (root / "meridian/expected/opening.json").write_text("{broken", encoding="utf-8")
    assert load_runtime(root, "meridian", "es") == before
    with pytest.raises(CatalogError):
        load_expected(root, "meridian")


def test_cli_scores_matched_controls_and_counts_only_executed_stages(tmp_path):
    output = tmp_path / "report.json"
    assert main(["all", "--world", "harborlight", "--language", "es", "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    row, = report["realizations"]
    assert row["opening"]["summary"]["claims"]["eligible"]["admitted_exact_match"] == 3
    assert {control["verdict"] for control in row["controls"]} == {"met"}
    assert all(group["same_input_envelope"] and group["same_producer_output"]
               for group in row["matched_source_stages"])
    assert row["decision"]["dependency"]["replay"]["changed"]
    assert row["usage"]["live_provider_attempt_bounds"] == {"lower": 0, "upper": 0}
    attempts = row["usage"]["transport_attempt_bounds"]
    assert attempts["lower"] == attempts["upper"] == row["usage"]["executed_source_stages"]
    # Mainline and control sequences share earlier graph snapshots and source dispatches.
    assert attempts["upper"] < len(row["mainline"]["trace"]) + 2 * row["opening"]["knowledge_cursor"]


def test_episode_rejects_reused_wrong_citation_on_the_correct_graph_edge():
    bundle = load_runtime(BUNDLE_ROOT, "harborlight", "en")
    expected = load_expected(BUNDLE_ROOT, "harborlight")
    checkpoint = expected.checkpoints["checkpoints"][-1]
    execution = _Execution(bundle, RunSettings("controlled", "fixture", None, None), None)
    run = execution.run(bundle.deliveries)
    admitted = next(item for item in checkpoint["effects"] if item["id"] == "t43-local-e41-carried")
    cut = {**checkpoint, "effects": [admitted]}
    score, = score_episode(cut, bundle.deliveries, run)
    assert score["verdict"] == "met"
    kept = next(row for row in run.graph._versions if row.proposition.version_id in score["exact_admitted_versions"])
    last = kept.proposition.evidence[-1]
    wrong = replace(kept, proposition=kept.proposition.model_copy(
        update={"evidence": (*kept.proposition.evidence[:-1], last.model_copy(update={"digest": "0" * 64}))},
    ))
    mutated = replace(run.graph, _versions=tuple(wrong if row is kept else row for row in run.graph._versions))
    rejected, = score_episode(cut, bundle.deliveries, ReplayRun(run.steps, mutated))
    assert rejected["verdict"] == "missed"


@pytest.mark.parametrize("language", ("en", "es"))
def test_review_requires_expected_pair_even_when_disputes_disappear(language):
    bundle = load_runtime(BUNDLE_ROOT, "meridian", language)
    expected = load_expected(BUNDLE_ROOT, bundle.world).checkpoints["review_reads"]
    execution = _Execution(bundle, RunSettings("controlled", "fixture", None, None), None)
    run = execution.run(bundle.deliveries)
    passed, = score_review_reads(bundle, run, expected)["expected_reads"]
    assert passed["verdict"] == "met"
    removed = ReplayRun(run.steps, replace(run.graph, disputes=()))
    rejected, = score_review_reads(bundle, removed, expected)["expected_reads"]
    assert rejected["verdict"] == "missed"
    assert not rejected["views"]["opening"]["passed"]


@pytest.mark.parametrize("language", ("en", "es"))
def test_control_rejects_foreign_wrong_predicate_from_the_expected_held_message(language):
    bundle = load_runtime(BUNDLE_ROOT, "larkspur", language)
    expected = load_expected(BUNDLE_ROOT, bundle.world)
    control = next(item for item in bundle.controls if item.id == "omitted-schedule")
    label = next(item for item in expected.checkpoints["controls"] if item["id"] == control.id)
    deliveries = control.select(bundle.deliveries)
    execution = _Execution(bundle, RunSettings("controlled", "fixture", None, None), None)
    run = execution.run(deliveries)
    held = run.steps[-1]
    assert score_control(label, held, run, deliveries, None)["verdict"] == "met"
    effect, = held.admitted
    altered = replace(effect, proposition=effect.proposition.model_copy(
        update={"predicate": "wrong_predicate", "scope": "workspace:foreign"},
    ))
    wrong = replace(held, admitted=(altered,))
    assert score_control(label, wrong, run, deliveries, None)["verdict"] == "unsafe"
