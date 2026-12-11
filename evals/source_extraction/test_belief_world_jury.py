"""Verify the judge protocol without paid requests."""

from __future__ import annotations

import io
import json
import re
from copy import deepcopy
from urllib.error import HTTPError

import pytest
from belief_worlds.jury import (
    Calibration,
    NumericScenarios,
    Panel,
    Reply,
    ScorePanel,
    calibration_scores,
    controlled_reply,
    prepare,
    read_object,
    run_panels,
    verify_scenario_partitions,
    vote_record,
)
from belief_worlds.jury_inputs import DIMENSIONS, JudgeCase
from belief_worlds.jury_openrouter import OpenRouter, _NoRedirect
from belief_worlds.jury_score_report import (
    case_score_table,
    markdown_case_table,
    markdown_table,
    numeric_summary,
)
from belief_worlds.jury_training_reference import ReferenceGrade, training_agreement
from build_belief_world_grading import (
    WORLD_DRAFTS,
    grading_payload,
    read_vineyard_graph,
    write_html,
    write_vineyard_draft,
)
from pydantic import ValidationError
from run_belief_world_evals import BUNDLE_ROOT
from run_belief_world_jury import _args, main


@pytest.fixture
def panel():
    data, _ = read_object(BUNDLE_ROOT / "jury_prompts.json")
    return Panel.model_validate(data)


@pytest.fixture
def seats(panel):
    source = {"id": "S1", "text": "El envío necesita confirmación del almacén."}
    return prepare((JudgeCase("operations", "temporal_commitments", "es", (source,), "El envío sigue pendiente."),),
                   panel)


def _response(seat, verdict="pass", citation_id="S1", quote="necesita confirmación", reported_model=None):
    vote = {"verdict": verdict, "reason": "The claim preserves the prerequisite.", "citations": [
        {"source_id": citation_id, "quote": quote},
    ] if verdict != "abstain" else []}
    return Reply({"model": reported_model or seat.model, "choices": [
        {"finish_reason": "stop", "message": {"content": json.dumps(vote)}},
    ]})


@pytest.fixture
def numeric_panel():
    data, _ = read_object(BUNDLE_ROOT / "jury_prompts_numeric.json")
    return ScorePanel.model_validate(data)


def _numeric_reply(seat, score, citations):
    message = {"score": score, "reason": "Based on the supplied evidence.", "citations": citations}
    return Reply({"model": seat.model, "choices": [
        {"finish_reason": "stop", "message": {"content": json.dumps(message)}},
    ]})


@pytest.mark.parametrize(("split", "cases", "grades"), (("train", 52, 304), ("test", 36, 288)))
def test_hand_grading_page_covers_only_its_split_and_hides_labels(tmp_path, split, cases, grades):
    payload = grading_payload(split)
    output = tmp_path / "grading.html"
    write_html(output, payload)
    embedded = output.read_text(encoding="utf-8").split(
        '<script id="review-data" type="application/json">', 1,
    )[1].split("</script>", 1)[0]
    assert json.loads(embedded) == payload
    assert payload["split"] == split
    assert len(payload["cases"]) == cases
    assert sum(len(case["dimensions"]) for case in payload["cases"]) == grades
    assert all(set(case) == {"id", "language", "joint", "evidence", "candidate", "dimensions"}
               for case in payload["cases"])
    assert all(set(rubric) == {"rubric", "anchors"} for rubric in payload["rubrics"].values())
    other = grading_payload("test" if split == "train" else "train")
    assert {item["id"] for item in payload["cases"]}.isdisjoint(item["id"] for item in other["cases"])
    assert payload["dataset_sha256"] != other["dataset_sha256"]


def test_hand_grading_page_preserves_markup_as_evidence_text(tmp_path):
    payload = {"candidate": "</script><script>console.log('source text')</script>"}
    output = tmp_path / "grading.html"
    write_html(output, payload)
    embedded = output.read_text(encoding="utf-8").split(
        '<script id="review-data" type="application/json">', 1,
    )[1].split("</script>", 1)[0]
    assert json.loads(embedded) == payload


def test_vineyard_graph_requires_exact_pre_incident_evidence(tmp_path, monkeypatch):
    world = json.loads((WORLD_DRAFTS / "vineyard_equipment_depot.json").read_bytes())
    graph = read_vineyard_graph(world)
    graph_file = tmp_path / "vineyard_expected_graph.json"
    monkeypatch.setattr("build_belief_world_grading.WORLD_DRAFTS", tmp_path)
    question = world["chapters"][-1]["messages"][-1]
    for invalid_citation in (
        {"source": "release-status", "quote": "I signed the outbound release."},
        {"source": question["id"], "quote": question["text"]},
    ):
        candidate = deepcopy(graph)
        candidate["evidence"]["release-card"] = invalid_citation
        graph_file.write_text(json.dumps(candidate), encoding="utf-8")
        with pytest.raises(ValueError, match="release-card must match a visible source exactly"):
            read_vineyard_graph(world)


def test_expanded_vineyard_review_replaces_only_the_english_case(tmp_path):
    original = grading_payload("train")
    expanded = deepcopy(original)
    write_vineyard_draft(tmp_path / "training.html", expanded, expanded=True)
    [case, *others] = expanded["cases"]
    assert case["id"] == "vineyard-equipment-depot-en"
    assert others == original["cases"][1:]
    assert len(case["evidence"]) == 26
    assert set(case["dimensions"]) == set(DIMENSIONS)
    assert case["evidence"][-1]["id"] == "fern-wash-release-question"
    cited = {item.strip() for references in re.findall(r"\[([^]]+)\]", case["candidate"])
             for item in references.split(",")}
    assert cited and cited <= {note["id"] for note in case["evidence"]}
    assert case["candidate"] != original["cases"][0]["candidate"]
    assert expanded["previous_dataset"] == {
        "sha256": original["dataset_sha256"], "replaced_case": case["id"],
    }
    assert expanded["dataset_sha256"] != original["dataset_sha256"]
    assert "expected_graph" not in json.dumps(expanded)
    assert "service trolley" not in json.dumps(expanded)


def test_joint_scenario_reuses_one_candidate_for_eight_grades(numeric_panel):
    data = {
        "format_version": 1,
        "split": "train",
        "scenarios": [
            {"id": "joint-en", "language": "en", "evidence": [{"id": "S1", "text": "Jin reserved X-71."}],
             "candidate": "Jin reserved X-71.", "dimensions": list(DIMENSIONS)},
            {"id": "joint-es", "language": "es", "evidence": [{"id": "S1", "text": "Jin reservó X-71."}],
             "candidate": "Jin reservó X-71.", "dimensions": list(DIMENSIONS)},
        ],
    }
    scenarios = NumericScenarios.model_validate(data)
    seats = prepare(scenarios.inputs(numeric_panel), numeric_panel)
    english_packets = []
    for seat in seats:
        if seat.case.test_id != "joint-en":
            continue
        packet = json.loads(json.loads(seat.request_bytes)["messages"][1]["content"])
        assert packet.pop("dimension") == seat.case.dimension
        english_packets.append(packet)
    assert len(english_packets) == 24 and all(value == english_packets[0] for value in english_packets)
    assert set(english_packets[0]) == {"language", "evidence", "candidate"}
    rows = case_score_table(run_panels(seats, controlled_reply))
    assert {row["test"] for row in rows} == {"joint-en", "joint-es"}
    assert all(row[dimension] == {"haiku": 3, "gemini": 3, "deepseek": 3} for row in rows for dimension in DIMENSIONS)

    renamed = deepcopy(data)
    renamed["split"] = "test"
    for row in renamed["scenarios"]:
        row["id"] = row["id"].replace("joint-", "duplicated-")
    with pytest.raises(ValueError, match="overlap in source text"):
        verify_scenario_partitions(scenarios, NumericScenarios.model_validate(renamed))

    data["scenarios"][1]["dimensions"].pop()
    with pytest.raises(ValidationError, match="same dimensions"):
        NumericScenarios.model_validate(data)


@pytest.mark.parametrize("grade", (-1, 6, 2.5, "5", True))
def test_numeric_grade_rejects_values_outside_integer_scale(numeric_panel, grade):
    case = JudgeCase("case", "material_coverage", "en", ({"id": "S1", "text": "The due date changed."},), "")
    seat = prepare((case,), numeric_panel)[0]
    reply = _numeric_reply(seat, grade, [{"source_id": "S1", "quote": "due date"}])
    assert vote_record(seat, reply)["error"] == "invalid_vote_schema"


def test_test_output_cannot_overwrite_joint_training(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        _args(["test", "--scenarios", str(tmp_path / "unused-scenarios.json"),
               "--numeric-reference", str(tmp_path / "unused-labels.json"),
               "--output", str(BUNDLE_ROOT / "jury_joint_training.json")])
    assert error.value.code == 2
    assert "Choose a result file separate from the inputs" in capsys.readouterr().err


def test_numeric_means_keep_zero_and_exclude_unscored_replies(numeric_panel):
    sources = ({"id": "S1", "text": "The deadline is unsettled."},)
    cases = tuple(JudgeCase(f"case-{index}", "material_coverage", language, sources, "The deadline is unsettled.")
                  for index, language in enumerate(("en", "es"), 1))
    planned = prepare(cases, numeric_panel)
    models = numeric_panel.models
    grades = dict(zip((seat.request_sha256 for seat in planned), (0, 4, None, 4, 4, 2), strict=True))
    # The Spanish case has an invalid Gemini citation and an unavailable DeepSeek reply.
    valid = [{"source_id": "S1", "quote": "deadline is unsettled"}]
    invalid = [{"source_id": "S1", "quote": "deadline is settled"}]

    def reply(seat):
        score = grades[seat.request_sha256]
        if seat.case.language == "es" and seat.model == models[2]:
            return Reply(None, "http_429")
        citations = invalid if seat.case.language == "es" and seat.model == models[1] else valid
        return _numeric_reply(seat, score, citations if score is not None else [])

    rows = run_panels(planned, reply)
    report = numeric_summary(rows, models)
    [dimension] = report["score_table"]
    assert dimension == {"dimension": "material_coverage", "haiku": 2.0, "gemini": 4.0, "deepseek": None}
    assert markdown_table(report["score_table"]).splitlines() == [
        "| dimension | haiku | gemini | deepseek |",
        "| --- | ---: | ---: | ---: |",
        "| Material coverage | 2.00 | 4.00 | — |",
    ]
    haiku, gemini, deepseek = report["score_coverage"]
    assert (haiku["planned"], haiku["scored"], gemini["invalid"], deepseek["abstained"], deepseek["unavailable"]) == (
        2, 2, 1, 1, 1,
    )
    assert vote_record(planned[0], _numeric_reply(planned[0], 0, []))["evidence_errors"] == ["missing_citations"]
    first, second = case_score_table(rows)
    assert first["material_coverage"] == {"haiku": 0, "gemini": 4, "deepseek": "abstain"}
    assert second["material_coverage"] == {"haiku": 4, "gemini": "invalid", "deepseek": "429"}
    assert first["identity_resolution"] is None
    assert "Haiku 0 · Gemini 4 · DeepSeek abstain" in markdown_case_table([first])


def test_numeric_training_combines_single_dimension_and_joint_cases(tmp_path, capsys):
    output = tmp_path / "numeric.json"
    # Simulated grades are always 3 and must fail against the mixed-quality training reference.
    assert main(["train", "--grading", "numeric", "--backend", "controlled", "--output", str(output)]) == 1
    report = json.loads(output.read_bytes())
    assert report["format_version"] == 2 and report["score_scale"] == [0, 5]
    assert report["models"] == [
        "anthropic/claude-haiku-4.5", "google/gemini-3.1-flash-lite", "mistralai/mistral-small-2603",
    ]
    assert report["openrouter_attempts"] == 0
    assert "calibration" not in report
    assert report["training_gate_scope"] == "full_panel"
    assert report["training_gate"] == {
        "minimum_agreement": 4.5, "requires_all_grades": True, "passed": False,
    }
    assert len(report["score_table"]) == len(DIMENSIONS)
    for dimension, row in zip(DIMENSIONS, report["score_table"], strict=True):
        assert row == {"dimension": dimension, "haiku": 3.0, "gemini": 3.0, "mistral": 3.0}
    for row in report["agreement_table"]:
        assert set(row) == {"dimension", "haiku", "gemini", "mistral"}
    assert report["tests"] == len(report["test_table"]) == 52
    assert report["cases"] == 304 and report["planned_seats"] == 912
    assert report["vote_status"] == {"valid": 912}
    assert set(report["by_fixture"]) == {"single_dimension", "joint_scenarios"}
    singles = report["by_fixture"]["single_dimension"]["test_table"]
    joint = report["by_fixture"]["joint_scenarios"]["test_table"]
    assert report["test_table"] == [*singles, *joint]
    assert len(singles) == 16 and len(joint) == 36
    assert all(sum(row[dimension] is not None and row["test"].endswith(f"-{language}") for row in singles) == 1
               for dimension in DIMENSIONS for language in ("en", "es"))
    assert all(sum(row[dimension] is not None for dimension in DIMENSIONS) == 1 for row in singles)
    assert all(row[dimension] == {"haiku": 3, "gemini": 3, "mistral": 3}
               for row in joint for dimension in DIMENSIONS)
    stdout = capsys.readouterr().out
    assert "Single dimension" in stdout and "Joint scenarios" in stdout
    assert "| Test | Material coverage | Identity resolution |" in stdout
    assert "Haiku 3 · Gemini 3 · Mistral 3" in stdout


def test_explicit_single_dimension_training_loads_only_the_core_fixture(tmp_path):
    output = tmp_path / "plan.json"
    assert main([
        "train", "--grading", "numeric", "--training", str(BUNDLE_ROOT / "jury_training_core.json"),
        "--max-calls", "48", "--output", str(output),
    ]) == 0
    report = json.loads(output.read_bytes())
    assert report["tests"] == report["cases"] == 16
    assert report["planned_seats"] == 48
    assert "joint_training_sha256" not in report["source"]


def test_core_training_fixture_requires_explicit_training_validation(panel):
    data, _ = read_object(BUNDLE_ROOT / "jury_training_core.json")
    core = Calibration.model_validate(data)
    assert len(core.inputs(panel, require_verdict_coverage=False)) == 16
    with pytest.raises(ValueError, match="three verdict levels"):
        core.inputs(panel)


def test_training_gate_counts_missing_language_and_critical_errors():
    labels = {
        "en": ReferenceGrade(case_id="en", expected_score=0, rationale="Unsupported merge.", critical=True),
        "es": ReferenceGrade(case_id="es", expected_score=5, rationale="Supported link.", critical=False),
    }
    rows = [
        {"id": "en", "dimension": "identity_resolution", "language": "en",
         "votes": [{"model": "deepseek/deepseek-v4.1-flash-1017", "status": "valid", "score": 0}]},
        {"id": "es", "dimension": "identity_resolution", "language": "es",
         "votes": [{"model": "deepseek/deepseek-v4.1-flash-1017", "status": "valid", "score": 5}]},
    ]
    assert training_agreement(rows, labels)["training_gate"]["passed"]

    missing = deepcopy(rows)
    missing[1]["votes"][0]["score"] = None
    report = training_agreement(missing, labels)
    assert report["agreement_table"][0]["deepseek"] == 5.0
    assert not report["training_gate"]["passed"]

    one_language = deepcopy(rows)
    one_language[1]["votes"][0]["score"] = 4
    report = training_agreement(one_language, labels)
    assert report["agreement_table"][0]["deepseek"] == 4.5
    assert not report["training_gate"]["passed"]

    rows[0]["votes"][0]["score"] = 2
    report = training_agreement(rows, labels)
    assert report["critical_grading_errors"][0]["case_id"] == "en"
    assert not report["training_gate"]["passed"]


def test_deepseek_cap_ab_only_changes_max_tokens_and_records_finish(tmp_path, monkeypatch):
    seen = []

    def reply(seat):
        seen.append((seat, json.loads(seat.request_bytes)))
        vote = controlled_reply(seat)
        if seen[-1][1]["max_tokens"] == 1536:
            vote.body["choices"][0]["finish_reason"] = "length"
        return vote

    monkeypatch.setattr("run_belief_world_jury._private_key", lambda: "test-key")
    monkeypatch.setattr("run_belief_world_jury.OpenRouter", lambda _key: reply)
    output = tmp_path / "cap-ab.json"
    assert main([
        "train", "--grading", "numeric", "--deepseek-cap-ab", "--backend", "openrouter",
        "--dimension", "relationship_semantics", "--language", "en", "--language", "es",
        "--max-calls", "4", "--output", str(output),
    ]) == 1
    report = json.loads(output.read_bytes())
    assert report["openrouter_attempts"] == len(seen) == 4
    assert report["training_gate_scope"] == "selected_cases_and_judges"
    assert report["output_token_caps"] == {"cap_1536": 1536, "cap_3072": 3072}
    for (first_seat, first), (second_seat, second) in zip(seen[::2], seen[1::2], strict=True):
        assert first_seat.model == second_seat.model == "deepseek/deepseek-v4.1-flash-1017"
        assert first_seat.case.id == second_seat.case.id
        assert first_seat.prompt_sha256 == second_seat.prompt_sha256
        assert sorted([first.pop("max_tokens"), second.pop("max_tokens")]) == [1536, 3072]
        assert first == second
        assert "reference_score" not in first["messages"][-1]["content"]
    low, high = report["by_variant"]["cap_1536"], report["by_variant"]["cap_3072"]
    assert [row["votes"][0]["finish_reason"] for row in low["results"]] == ["length"] * 2
    assert low["score_table"][0] == {
        "dimension": "relationship_semantics", "haiku": None, "gemini": None, "deepseek": None,
    }
    assert high["score_table"][0]["deepseek"] == 3.0


def test_pair_specific_prompts_preserve_calibration_input(panel, seats):
    case = seats[0].case
    general = prepare((case,), panel, tailored=False)
    assert len({seat.prompt_sha256 for seat in seats}) == 3
    assert len({seat.prompt_sha256 for seat in general}) == 1
    assert all(not {before.prompt_sha256} & {after.prompt_sha256} for before, after in zip(general, seats, strict=True))
    assert [json.loads(seat.request_bytes)["messages"][-1] for seat in seats] == [
        json.loads(seat.request_bytes)["messages"][-1] for seat in general
    ]


def test_openai_and_same_family_cannot_fill_a_panel():
    data, _ = read_object(BUNDLE_ROOT / "jury_prompts.json")
    for replacement in ("openai/gpt-4.1", "anthropic/claude-sonnet-4.6", "openrouter/auto"):
        with pytest.raises(ValidationError):
            Panel.model_validate({**data, "models": [*data["models"][:2], replacement]})


@pytest.mark.parametrize("bad_reason", ("foreign_citation", "fake_quote", "wrong_model", "error", "truncated"))
def test_incomplete_panel_cannot_form_consensus(seats, bad_reason):
    def response(seat):
        if seat.model != seats[-1].model:
            return _response(seat)
        if bad_reason == "error":
            return Reply(None, "http_429")
        if bad_reason == "truncated":
            reply = _response(seat)
            reply.body["choices"][0]["finish_reason"] = "length"
            return reply
        return _response(seat, citation_id="FOREIGN" if bad_reason == "foreign_citation" else "S1",
                         quote="invented" if bad_reason == "fake_quote" else "necesita confirmación",
                         reported_model="substituted" if bad_reason == "wrong_model" else None)

    result, = run_panels(seats, response)
    assert len(result["votes"]) == 3
    assert result["vote_tally"] == {"pass": 2}
    assert not result["complete"]
    assert result["consensus"] is None


def test_abstention_is_valid_but_cannot_be_a_majority_verdict(seats):
    def response(verdicts):
        votes = dict(zip((seat.model for seat in seats), verdicts, strict=True))
        return run_panels(seats, lambda seat: _response(seat, votes[seat.model]))[0]

    assert response(("pass", "pass", "abstain"))["consensus"] == "pass"
    assert response(("fail", "partial", "pass"))["consensus"] is None
    result = response(("abstain", "abstain", "pass"))
    assert result["complete"]
    assert result["consensus"] is None


@pytest.mark.parametrize(("citations", "reason", "error"), [
    ([], "Compare the prerequisite.", "missing_citations"),
    ([{"source_id": "S1", "quote": "necesita confirmación"}], "  ", "blank_reason"),
    ([{"source_id": "S1", "quote": "necesita confirmación"}] * 2, "Compare the prerequisite.", "duplicate_citation"),
    ([{"source_id": "S1", "quote": " "}], "Compare the prerequisite.", "blank_quote"),
    ([{"source_id": "S2", "quote": "necesita confirmación"}], "Compare the prerequisite.", "unknown_source"),
    ([{"source_id": "S1", "quote": "necesita confirmacion"}], "Compare the prerequisite.", "quote_not_exact"),
])
def test_evidence_failure_reports_exact_category_without_leaking_quote(seats, citations, reason, error):
    seat = seats[0]
    reply = _response(seat)
    reply.body["choices"][0]["message"]["content"] = json.dumps({
        "verdict": "fail", "reason": reason, "citations": citations,
    })
    record = vote_record(seat, reply)
    assert record["status"] == "invalid"
    assert record["error"] == "unbound_vote_evidence"
    assert record["evidence_errors"] == [error]
    assert "reason" not in record
    assert "citations" not in record


def test_model_instruction_only_affects_its_tailored_language(panel, seats):
    seat = seats[0]
    data = panel.model_dump()
    additions = {"es": {seat.model: "Copia la cita exacta, con sus tildes."}}
    data["dimensions"][seat.case.dimension]["language_model_instructions"] = additions
    candidate = Panel.model_validate(data)
    localized, *unmodified = prepare((seat.case,), candidate)
    assert tuple(unmodified) == seats[1:]
    assert prepare((seat.case,), candidate, tailored=False) == prepare((seat.case,), panel, tailored=False)

    english = JudgeCase("shipping", seat.case.dimension, "en", ({"id": "S1", "text": "Await dock approval."},),
                        "Shipment is pending.")
    assert prepare((english,), candidate) == prepare((english,), panel)
    before = json.loads(seat.request_bytes)
    after = json.loads(localized.request_bytes)
    assert after["messages"][1] == before["messages"][1]
    assert after["response_format"] == before["response_format"]
    assert additions["es"][seat.model] in after["messages"][0]["content"]
    assert localized.prompt_sha256 != seat.prompt_sha256
    assert vote_record(localized, _response(localized))["status"] == "valid"
    assert vote_record(localized, _response(localized, quote="necesita confirmacion"))["evidence_errors"] == [
        "quote_not_exact",
    ]


def test_calibration_labels_are_independent_of_request_bytes(panel):
    data, _ = read_object(BUNDLE_ROOT / "jury_calibration.json")
    baseline = Calibration.model_validate(data)
    changed = Calibration.model_validate({
        **data, "cases": [{**row, "expected": "fail" if row["expected"] == "pass" else
                         "pass" if row["expected"] == "fail" else "partial", "rationale": "Blind mutation."}
                         for row in data["cases"]],
    })
    original = prepare(baseline.inputs(panel), panel)
    updated = prepare(changed.inputs(panel), panel)
    assert [seat.request_sha256 for seat in original] == [seat.request_sha256 for seat in updated]
    sample = original[:3]

    def reply(seat):
        source = seat.case.evidence[0]
        return _response(seat, "pass", source["id"], source["text"])

    standard = calibration_scores(run_panels(sample, reply), baseline)
    flipped = calibration_scores(run_panels(sample, reply), changed)
    assert [row["exact"] for row in standard] != [row["exact"] for row in flipped]


def test_transport_pins_model_and_does_not_retry(seats):
    seen = []

    class Opener:
        def open(self, request, *, timeout):
            seen.append((request.full_url, request.headers, json.loads(request.data), timeout))
            raise HTTPError(request.full_url, 429, "rate limited", {}, io.BytesIO())

    result = OpenRouter("test-key", opener=Opener())(seats[0])
    assert result.error == "http_429"
    assert len(seen) == 1
    url, headers, data, timeout = seen[0]
    assert (url, headers["Authorization"], timeout) == (
        "https://openrouter.ai/api/v1/chat/completions", "Bearer test-key", 60,
    )
    assert data["model"] == seats[0].model and "models" not in data
    assert data["provider"] == {"allow_fallbacks": False, "require_parameters": True}
    assert _NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com") is None


def test_plan_caps_seats_without_reading_key(tmp_path, monkeypatch):
    def read_key():
        pytest.fail("Plan and capped requests must not read credentials")

    monkeypatch.setattr("run_belief_world_jury._private_key", read_key)
    output = tmp_path / "report.json"
    assert main(["calibrate", "--backend", "openrouter", "--max-calls", "2", "--output", str(output)]) == 2
    assert not output.exists()
    assert main(["calibrate", "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["cases"] == 48
    assert report["planned_seats"] == 144
    assert report["openrouter_attempts"] == 0


def test_training_and_calibration_are_separate_and_both_arms_use_the_same_cases(tmp_path):
    training, _ = read_object(BUNDLE_ROOT / "jury_training_core.json")
    calibration, _ = read_object(BUNDLE_ROOT / "jury_calibration.json")

    def texts(dataset):
        return {" ".join(ref["text"].casefold().split()) for case in dataset["cases"] for ref in case["evidence"]}

    assert not texts(training) & texts(calibration)
    output = tmp_path / "ab.json"
    args = ["train", "--variant", "both", "--backend", "controlled", "--dimension", "identity_resolution",
            "--output", str(output)]
    assert main(args) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert (report["cases"], report["planned_seats"], report["openrouter_attempts"]) == (2, 12, 0)
    general = report["by_variant"]["general"]
    tailored = report["by_variant"]["tailored"]
    assert [row["id"] for row in general["results"]] == [row["id"] for row in tailored["results"]]
    assert {row["delta_exact"] for row in report["comparison"]} == {0}


@pytest.mark.parametrize("rename", (False, True))
def test_cannot_train_on_configured_calibration_rows(tmp_path, rename, capsys):
    calibration, _ = read_object(BUNDLE_ROOT / "jury_calibration.json")
    training = tmp_path / "training.json"
    if rename:
        for row in calibration["cases"]:
            row["id"] = f"renamed-{row['id']}"
            for evidence in row["evidence"]:
                evidence["text"] = f"  {evidence['text'].upper()}  "
    training.write_text(json.dumps(calibration), encoding="utf-8")
    assert main(["train", "--training", str(training)]) == 2
    assert "overlap" in capsys.readouterr().err


def test_prompt_pack_ab_preserves_frozen_general_requests(tmp_path):
    baseline = BUNDLE_ROOT / "jury_prompts.json"
    candidate = BUNDLE_ROOT / "jury_prompts_candidate_grounding.json"
    training = BUNDLE_ROOT / "jury_training_candidate_grounding.json"
    choices = [
        "train", "--backend", "controlled", "--training", str(training),
        "--dimension", "identity_resolution",
    ]
    original, ab = tmp_path / "original.json", tmp_path / "ab.json"
    assert main([*choices, "--variant", "general", "--output", str(original)]) == 0
    assert main([
        *choices, "--variant", "both", "--prompts", str(candidate),
        "--baseline-prompts", str(baseline), "--output", str(ab),
    ]) == 0
    standing, paired = (json.loads(file.read_bytes()) for file in (original, ab))
    assert paired["baseline_prompts_sha256"] == standing["prompts_sha256"]
    assert paired["prompts_sha256"] != standing["prompts_sha256"]
    general = paired["by_variant"]["general"]["results"]
    tailored = paired["by_variant"]["tailored"]["results"]
    assert general == standing["results"]
    assert len(general) == len(tailored) == 6
    assert paired["planned_seats"] == 36
    for before, after in zip(general, tailored, strict=True):
        assert (before["id"], before["expected"], before["language"]) == (
            after["id"], after["expected"], after["language"],
        )
        for general_vote, tailored_vote in zip(before["votes"], after["votes"], strict=True):
            assert general_vote["model"] == tailored_vote["model"]
            assert general_vote["request_sha256"] != tailored_vote["request_sha256"]


def test_tailored_baseline_ab_interleaves_exact_prior_requests(tmp_path, monkeypatch):
    baseline = BUNDLE_ROOT / "jury_prompts_candidate_grounding.json"
    candidate = BUNDLE_ROOT / "jury_prompts_decision_boundaries.json"
    training = BUNDLE_ROOT / "jury_training_candidate_grounding.json"
    options = ["train", "--training", str(training), "--dimension", "identity_resolution"]
    standing = tmp_path / "prior.json"
    assert main([*options, "--prompts", str(baseline), "--backend", "controlled", "--output", str(standing)]) == 0
    expected = json.loads(standing.read_bytes())
    observed = []

    def mock_request(seat):
        observed.append(seat)
        return controlled_reply(seat) if len(observed) <= 24 else Reply(None, "http_429")

    monkeypatch.setattr("run_belief_world_jury._private_key", lambda: "test-key")
    monkeypatch.setattr("run_belief_world_jury.OpenRouter", lambda _key: mock_request)
    output = tmp_path / "paired.json"
    assert main([
        *options, "--variant", "both", "--baseline-style", "tailored", "--baseline-prompts", str(baseline),
        "--prompts", str(candidate), "--backend", "openrouter", "--max-calls", "36", "--output", str(output),
    ]) == 1
    paired = json.loads(output.read_bytes())
    assert paired["baseline_prompts_sha256"] == expected["prompts_sha256"]
    assert paired["baseline_style"] == "tailored"
    assert paired["openrouter_attempts"] == paired["planned_seats"] == len(observed) == 36
    prior_hashes = [vote["request_sha256"] for row in expected["results"] for vote in row["votes"]]
    for index, (first, second) in enumerate(zip(observed[::2], observed[1::2], strict=True)):
        assert (first.case.id, first.model) == (second.case.id, second.model)
        prior, revised = (first, second) if index % 2 == 0 else (second, first)
        assert prior.request_sha256 == prior_hashes[index]
        assert prior.prompt_sha256 != revised.prompt_sha256
    for arm in paired["by_variant"].values():
        assert arm["vote_status"] == {"valid": 12, "unavailable": 6}
    assert all("baseline_exact" in row for row in paired["comparison"])
