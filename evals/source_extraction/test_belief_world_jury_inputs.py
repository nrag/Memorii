"""Prove synthetic jury inputs are cut-bound and exclude evaluation labels."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest
from belief_worlds.catalog import load_runtime
from belief_worlds.jury_inputs import DIMENSIONS, world_cases
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EvidenceReference,
    SourceSpan,
)
from run_belief_world_evals import BUNDLE_ROOT, main
from run_belief_world_jury import main as jury_main


@pytest.fixture(scope="module")
def saved_report(tmp_path_factory):
    output = tmp_path_factory.mktemp("world-jury") / "report.json"
    assert (
        main(
            ["all", "--world", "meridian", "--language", "es", "--output", str(output)]
        )
        == 0
    )
    return json.loads(output.read_text())


def test_saved_world_table_groups_all_dimensions_into_one_test(saved_report, tmp_path):
    source = tmp_path / "world.json"
    source.write_text(json.dumps(saved_report), encoding="utf-8")
    output = tmp_path / "scores.json"
    assert jury_main(["score", "--input", str(source), "--backend", "controlled", "--output", str(output)]) == 0
    [row] = json.loads(output.read_bytes())["test_table"]
    assert row["test"] == "meridian/es"
    assert all(row[dimension] == {"haiku": 3, "gemini": 3, "mistral": 3} for dimension in DIMENSIONS)


def test_gold_labels_and_typed_decision_extras_do_not_reach_judges(saved_report):
    before = world_cases(saved_report, BUNDLE_ROOT)
    altered = deepcopy(saved_report)
    row = altered["realizations"][0]
    row["opening"] = {"secret": "private authoring gold"}
    row["checkpoints"] = {"secret": "private checkpoint"}
    row["controls"] = {"secret": "private control outcomes"}
    row["mainline"]["review_reads"]["expected_reads"] = {
        "secret": "private review labels"
    }
    row["decision"]["arms"]["reference"]["answer"] = {
        "secret": "private reference answer"
    }
    replay = row["decision"]["arms"]["replay"]
    replay["grade"] = {"secret": "private grades"}
    replay["answer"]["findings"][0]["incoming"]["secret"] = "unrecognized nested field"

    assert world_cases(altered, BUNDLE_ROOT) == before
    assert tuple(case.dimension for case in before) == DIMENSIONS
    bundle = load_runtime(BUNDLE_ROOT, "meridian", "es")
    assert [len(case.evidence) for case in before] == [
        *(bundle.opening_count for _ in range(5)),
        len(bundle.deliveries),
        len(bundle.deliveries),
        bundle.opening_count + 1,
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda report, row: report["identity"].update(runtime_catalog_sha256="0" * 64),
        lambda report, row: row.update(opening_prefix_sha256="0" * 64),
        lambda report, row: row.update(scope="other"),
        lambda report, row: row["mainline"]["trace"].reverse(),
        lambda report, row: row["mainline"]["trace"][0]["source"].update(
            digest="0" * 64
        ),
    ],
)
def test_rejects_saved_reports_with_a_mismatched_public_receipt(saved_report, mutate):
    altered = deepcopy(saved_report)
    mutate(altered, altered["realizations"][0])
    with pytest.raises(ValueError):
        world_cases(altered, BUNDLE_ROOT)


def test_citation_to_a_real_future_delivery_is_redacted_from_the_opening_case(
    saved_report,
):
    altered = deepcopy(saved_report)
    bundle = load_runtime(BUNDLE_ROOT, "meridian", "es")
    message = bundle.deliveries[-1].message
    evidence = EvidenceReference(
        evidence_id="future-citation",
        scope=message.scope,
        source_id=message.source_id,
        revision=message.revision,
        digest=message.digest,
        source_class=message.source_class,
        actor_id=message.actor_id,
        origin=message.origin,
        span=SourceSpan(start=0, end=len(message.text), quote=message.text),
    )
    trace = altered["realizations"][0]["mainline"]["trace"]
    step = next(
        item for item in trace[: bundle.opening_count] if item["entity_proposals"]
    )
    step["entity_proposals"][0]["identity_evidence"] = [
        evidence.model_dump(mode="json")
    ]

    cases = world_cases(altered, BUNDLE_ROOT)
    opening = next(case for case in cases if case.dimension == "identity_resolution")
    content = json.dumps(opening.candidate, ensure_ascii=False)
    assert "invalid_citation" in content
    assert "future-citation" not in content
    assert message.text not in content
