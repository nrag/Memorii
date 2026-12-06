"""Verify isolated request changes and offline reuse of all three arms."""

import json
from hashlib import sha256
from pathlib import Path

import pytest
from luna_direct_class_evals import _repeated_bound_completions, main
from luna_prompt_quality import (
    _COMPLETION_BINDING_REPAIR,
    _DENIAL_REPAIR,
    _EVENT_SPAN_REFINEMENT,
    _RELATIONSHIP_ANCHOR_UNIQUENESS,
    _RELATIONSHIP_EVIDENCE_TRIM_RULE,
    _REPEATED_EVENT_ANCHOR_RULE,
    _REPEATED_RELATIONSHIP_ANCHOR,
    _REPEATED_STATE_ANCHOR,
    _STATE_ANCHOR_UNIQUENESS,
    _STATE_REPAIR,
    _TARGET_CITATION_ONLY_RULE,
    _TARGET_CITATION_REPAIR,
    _TARGET_EVIDENCE_SENTENCE,
    CLOSURE_VARIANT,
    CLOSURE_WORKFLOW,
    COMPARISON_REPORTS,
    COORDINATION_VARIANT,
    COORDINATION_WORKFLOW,
    EVENT_ANCHOR_VARIANT,
    EVENT_EVIDENCE_VARIANT,
    EVENT_EVIDENCE_WORKFLOW,
    EVENT_INTEGRITY_VARIANT,
    EVENT_INTEGRITY_WORKFLOW,
    EVENT_SPAN_VARIANT,
    EVENT_SPAN_WORKFLOW,
    RELATIONSHIP_EXAMPLES_VARIANT,
    RELATIONSHIP_EXAMPLES_WORKFLOW,
    RELATIONSHIP_FOLLOWUP_WORKFLOW,
    REPEATED_EVENT_BINDING_VARIANT,
    REPEATED_EVENT_BINDING_WORKFLOW,
    REPORT_NAMES,
    SPAN_CONTROL_WORKFLOWS,
    STANDING_ONE_CALL_WORKFLOW,
    STANDING_PROMPT_ASSETS,
    STANDING_RELATIONSHIP_VARIANT,
    TARGET_CITATION_VARIANT,
    TARGET_CITATION_WORKFLOW,
    TARGET_EVIDENCE_VARIANT,
    TARGET_EVIDENCE_WORKFLOW,
    VARIANTS,
    WORKFLOW,
)
from luna_stanza_citation_replay import main as replay_main
from stanza_runtime_class_evals import load_corpus
from test_luna_direct_class_evals import _ASSERTIONS, _completed, _controlled_factory, _json_digest, _relationship

_CORPUS = Path(__file__).with_name("prompt-quality-holdout-v1") / "labels.jsonl"
_CLOSURE_CORPUS = _CORPUS.parent.parent / "relationship-closure-holdout-v1" / "labels.jsonl"
_COORDINATION_CORPUS = _CORPUS.parent.parent / "coordinated-extraction-holdout-v1" / "labels.jsonl"
_EVENT_INTEGRITY = _CORPUS.parent.parent / "event-integrity-v1"
_SPAN_PROMPT_SHA256 = "59c9ff6e327334c1b21a2d68d772f9276b2edc24ffc31a0a670a8deb12fea0aa"
_STANDING_DEMONSTRATIONS_SHA256 = "23c22444bf0708b392287a098b2c5a5ca7a4565e35043071730eeba7be744883"


class _EmptyAnalyzer:
    metadata = {}

    def prepare(self, languages):
        assert set(languages) == {"en", "es"}

    def analyze(self, *, text, language):
        assert text and language in {"en", "es"}
        return ()


def test_prompt_quality_preserves_shared_luna_draft_and_replays_all_arms(tmp_path):
    notes, _ = load_corpus(_CORPUS)
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    main(["--workflow", WORKFLOW, "--baseline", "persona", "--model", "controlled", "--corpus", str(_CORPUS),
          "--output", str(tmp_path / "direct-live.json")], sdk_factory=_controlled_factory(respond),
         credential_resolver=lambda: "test-key")
    assert len(notes) == 16
    original, typing, relationships = requests[:16], requests[16:32], requests[32:]
    assert len(requests) == 48
    for control, typed, directed in zip(original, typing, relationships, strict=True):
        base_input = control["input"]
        assert sha256(base_input[0]["content"].encode()).hexdigest() == (
            "1bcf738f1fc20cf7518f7bdf6cdd90c97acc763c64fa33ea24f380b3b8450bb2")
        assert _json_digest(base_input[1:-1]) == "15aa3adcb1c9602d128deb8c6976870d8ce13ce0debdd7972a5d0ff44fbd50c9"
        assert typed["input"][1:] == base_input[1:]
        assert typed["input"][0] != base_input[0]
        assert directed["input"][0] != base_input[0]
        changed = [(first, second) for first, second in zip(base_input[1:], directed["input"][1:], strict=True)
                   if first != second]
        assert len(changed) == 1
        first, second = (json.loads(message["content"]) for message in changed[0])
        assert first["relationships"][0]["predicate"] == "located_at"
        first["relationships"][0]["predicate"] = "located_in"
        assert first == second
        for changed_request in (typed, directed):
            assert {key: value for key, value in changed_request.items() if key != "input"} == {
                key: value for key, value in control.items() if key != "input"}

    manifest = json.loads((tmp_path / REPORT_NAMES[WORKFLOW]).read_text())
    assert set(manifest["comparisons"]) == set(VARIANTS)
    for arm in ("original", *VARIANTS):
        for language in ("en", "es"):
            assert manifest["scores"][arm][language]["provider_attempts"] == 8

    output = tmp_path / "stanza.json"
    replay_args = ["--comparison-dir", str(tmp_path), "--corpus", str(_CORPUS),
                   "--output", str(output), "--stanza-config", "unused", "--stanza-assets", "unused", "--trim-scope"]
    replay_main(replay_args, analyzer_factory=lambda *_: _EmptyAnalyzer())
    result = json.loads(output.read_text())
    assert result["additional_provider_attempts"] == 0
    assert set(result["arms"]) == {"original", *VARIANTS}
    assert all(len(arm["cases"]) == 16 for arm in result["arms"].values())

    input_path = tmp_path / REPORT_NAMES[VARIANTS[0]]
    tampered = json.loads(input_path.read_text())
    tampered["selection_digest"] = "0" * 64
    input_path.write_text(json.dumps(tampered))
    output.unlink()
    with pytest.raises(SystemExit) as error:
        replay_main(replay_args, analyzer_factory=lambda *_: pytest.fail("mixed arms reached Stanza"))
    assert error.value.code == 2
    assert not output.exists()


def _controlled_events(note, *, declare_events):
    graph = note["expected"]
    mentions = {entity["id"]: entity for entity in graph["entities"]}
    identifiers = {entity_id: index for index, entity_id in enumerate(mentions, 1)}
    events = {entity_id: entity for entity_id, entity in mentions.items() if entity.get("state") == "completed"}
    if not events:
        return {**_ASSERTIONS, "entities": []}
    state_quotes = {edge["subject_id"]: edge["evidence"]["text"] for edge in graph["relationships"]
                    if edge["predicate"] == "performed_by"}
    anchors = {entity_id: event["mention"]["text"].split()[0] for entity_id, event in events.items()}
    entities = []
    for entity_id, entity in mentions.items():
        if entity_id in events and not declare_events:
            continue
        mention = entity["mention"]
        entities.append({"id": identifiers[entity_id], "type": entity["type"], "quote": mention["text"],
                         "occurrence": 1 + note["text"][:mention["start"]].count(mention["text"]),
                         "state": entity.get("state", "none"), "state_anchor": anchors.get(entity_id),
                         "state_evidence": state_quotes.get(entity_id)})
    return {**_ASSERTIONS, "entities": entities, "relationships": [
        _relationship(identifiers[edge["subject_id"]], identifiers[edge["object_id"]], edge["evidence"]["text"],
                      predicate=edge["predicate"], anchor=anchors[edge["subject_id"]])
        for edge in graph["relationships"]
    ]}


def test_relationship_closure_comparison_and_replay_preserve_the_baseline(tmp_path):
    notes, _ = load_corpus(_CLOSURE_CORPUS)
    requests = []

    def respond(**request):
        requests.append(request)
        system = request["input"][0]["content"]
        source = request["input"][-1]["content"][0]["text"]
        note = next(note for note in notes if note["text"] in source)
        refined = "Build the entities array first" in system
        invalid_declaration = not refined and note["id"] == "holdout-waterworks-maintenance-en"
        response = _controlled_events(note, declare_events=refined or invalid_declaration)
        if invalid_declaration:
            next(entity for entity in response["entities"] if entity["state"] == "completed")["occurrence"] = 1000
        return _completed(response)

    names = COMPARISON_REPORTS[CLOSURE_WORKFLOW]
    main(["--workflow", CLOSURE_WORKFLOW, "--baseline", "persona", "--model", "controlled",
          "--corpus", str(_CLOSURE_CORPUS), "--output", str(tmp_path / "direct-live.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 32
    for original, candidate in zip(requests[:16], requests[16:], strict=True):
        system = original["input"][0]["content"]
        assert sha256(system.encode()).hexdigest() == "1bcf738f1fc20cf7518f7bdf6cdd90c97acc763c64fa33ea24f380b3b8450bb2"
        assert _json_digest(original["input"][1:-1]) == "15aa3adcb1c9602d128deb8c6976870d8ce13ce0debdd7972a5d0ff44fbd50c9"
        assert candidate["input"][-1] == original["input"][-1]
        assert {key: value for key, value in candidate.items() if key != "input"} == {
            key: value for key, value in original.items() if key != "input"}

    manifest = json.loads((tmp_path / names[CLOSURE_WORKFLOW]).read_text())
    pair = manifest["comparisons"][CLOSURE_VARIANT]
    assert pair["undeclared_relationship_totals"] == {
        "original": {"all": 12, "en": 4, "es": 8}, CLOSURE_VARIANT: {"all": 0, "en": 0, "es": 0},
    }
    invalid = pair["cases"][0]["original"]
    assert any(member["kind"] == "mention" for member in invalid["transport_rejected_members"])
    assert invalid["undeclared_relationship_references"] == []
    assert pair["paired_exact_graphs"]["all"][f"{CLOSURE_VARIANT}_only"] == 4
    output = tmp_path / "stanza.json"
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", CLOSURE_WORKFLOW,
                 "--corpus", str(_CLOSURE_CORPUS), "--output", str(output), "--stanza-config", "unused",
                 "--stanza-assets", "unused", "--trim-scope"], analyzer_factory=lambda *_: _EmptyAnalyzer())
    replayed = json.loads(output.read_text())
    assert replayed["additional_provider_attempts"] == 0
    assert len(replayed["arms"][CLOSURE_VARIANT]["cases"]) == 16
    assert replayed["arms"][CLOSURE_VARIANT]["normalized_scores"]["all"]["scored_graph_exact_notes"] == 4


def test_coordinated_comparison_preserves_refined_prompt_and_replays_both_arms(tmp_path):
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    names = COMPARISON_REPORTS[COORDINATION_WORKFLOW]
    main(["--workflow", COORDINATION_WORKFLOW, "--baseline", "persona", "--model", "controlled",
          "--corpus", str(_COORDINATION_CORPUS), "--output", str(tmp_path / "direct-live.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 32
    for control, treatment in zip(requests[:16], requests[16:], strict=True):
        assert sha256(control["input"][0]["content"].encode()).hexdigest() == (
            "d6712f98ad3be8814a0d142dbf5c32148e0286916c3156799cc24ddcd0b3dd46")
        assert _json_digest(control["input"][1:-1]) == "5531c7c6dc1a895261973757183605ef34d2a8f57a16e1320c1cd90837316f50"
        assert control["input"][1:] == treatment["input"][1:]
        assert "For coordinated clauses, check each action separately." in treatment["input"][0]["content"]
        assert "Keep a physical object distinct" in treatment["input"][0]["content"]
        assert {key: value for key, value in treatment.items() if key != "input"} == {
            key: value for key, value in control.items() if key != "input"}
    manifest = json.loads((tmp_path / names[COORDINATION_WORKFLOW]).read_text())
    assert set(manifest["comparisons"]) == {COORDINATION_VARIANT}
    for arm in ("original", COORDINATION_VARIANT):
        assert manifest["scores"][arm]["en"]["provider_attempts"] == 8
        assert manifest["scores"][arm]["es"]["provider_attempts"] == 8

    output = tmp_path / "punctuation.json"
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", COORDINATION_WORKFLOW,
                 "--corpus", str(_COORDINATION_CORPUS), "--output", str(output), "--stanza-config", "unused",
                 "--stanza-assets", "unused", "--trim-scope", "--trim-punctuation"],
                analyzer_factory=lambda *_: _EmptyAnalyzer())
    report = json.loads(output.read_text())
    assert report["additional_provider_attempts"] == 0
    assert set(report["arms"]) == {"original", COORDINATION_VARIANT}
    for arm in report["arms"].values():
        assert len(arm["cases"]) == 16
        assert all(case["punctuation_repairs"] == [] for case in arm["cases"])


@pytest.mark.parametrize(("workflow", "variant", "span_guidance"), [
    (EVENT_INTEGRITY_WORKFLOW, EVENT_INTEGRITY_VARIANT, "Do not append the distant target"),
    (EVENT_SPAN_WORKFLOW, EVENT_SPAN_VARIANT, "keep its full contiguous phrase in the event mention"),
    (EVENT_EVIDENCE_WORKFLOW, EVENT_EVIDENCE_VARIANT, _EVENT_SPAN_REFINEMENT),
    (TARGET_CITATION_WORKFLOW, TARGET_CITATION_VARIANT, _EVENT_SPAN_REFINEMENT),
    (TARGET_EVIDENCE_WORKFLOW, TARGET_EVIDENCE_VARIANT, _RELATIONSHIP_EVIDENCE_TRIM_RULE),
    (RELATIONSHIP_EXAMPLES_WORKFLOW, RELATIONSHIP_EXAMPLES_VARIANT, _EVENT_SPAN_REFINEMENT),
    (REPEATED_EVENT_BINDING_WORKFLOW, REPEATED_EVENT_BINDING_VARIANT, _EVENT_SPAN_REFINEMENT),
])
def test_event_comparisons_preserve_prior_candidate_and_record_validation_split(tmp_path, workflow, variant, span_guidance):
    validation = _EVENT_INTEGRITY / "validation.labels.jsonl"
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    names = COMPARISON_REPORTS[workflow]
    main(["--workflow", workflow, "--baseline", "persona", "--model", "controlled",
          "--corpus", str(validation), "--output", str(tmp_path / "direct-live.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 32
    for baseline, treatment in zip(requests[:16], requests[16:], strict=True):
        control_system = baseline["input"][0]["content"]
        candidate_system = treatment["input"][0]["content"]
        expected_control = (_SPAN_PROMPT_SHA256 if workflow in SPAN_CONTROL_WORKFLOWS
                            else "c734e7822ac3ea72173a047221d8ca41100ef4ab411da0aa99b2002b069809e5")
        assert sha256(control_system.encode()).hexdigest() == expected_control
        expected_demonstrations = (_STANDING_DEMONSTRATIONS_SHA256 if workflow == REPEATED_EVENT_BINDING_WORKFLOW else
                                   "5531c7c6dc1a895261973757183605ef34d2a8f57a16e1320c1cd90837316f50")
        assert _json_digest(baseline["input"][1:-1]) == expected_demonstrations
        if workflow == RELATIONSHIP_EXAMPLES_WORKFLOW:
            control_messages = baseline["input"]
            candidate_messages = treatment["input"]
            assert candidate_messages[:len(control_messages) - 1] == control_messages[:-1]
            assert candidate_messages[-1] == control_messages[-1]
            additions = candidate_messages[len(control_messages) - 1:-1]
            training = json.loads((_EVENT_INTEGRITY / "relationship-demonstrations.training.json").read_bytes())
            assert len(training) == 8 and len(additions) == 16
            assert [m["role"] for m in additions] == ["user", "assistant"] * 8
            assert [m["content"] for m in additions[::2]] == [entry["source"] for entry in training]
            assert [json.loads(m["content"]) for m in additions[1::2]] == [entry["graph"] for entry in training]
        else:
            assert baseline["input"][1:] == treatment["input"][1:]
        assert _STATE_REPAIR in candidate_system
        assert _DENIAL_REPAIR in candidate_system
        assert span_guidance in candidate_system
        if workflow == EVENT_INTEGRITY_WORKFLOW:
            assert sha256(candidate_system.encode()).hexdigest() == (
                "4bad86731758ab2e82ae4d05f62f9cb4354c5682568b7556a24746036733dba5")
        if workflow == EVENT_SPAN_WORKFLOW:
            assert sha256(candidate_system.encode()).hexdigest() == _SPAN_PROMPT_SHA256
        if workflow == EVENT_EVIDENCE_WORKFLOW:
            previous_span_system = candidate_system.replace(_COMPLETION_BINDING_REPAIR, "").replace(_TARGET_CITATION_REPAIR, "")
            assert sha256(previous_span_system.encode()).hexdigest() == _SPAN_PROMPT_SHA256
            assert _COMPLETION_BINDING_REPAIR in candidate_system
            assert _TARGET_CITATION_REPAIR in candidate_system
        if workflow == TARGET_CITATION_WORKFLOW:
            assert candidate_system.count(_TARGET_CITATION_ONLY_RULE) == 1
            assert candidate_system.replace(_TARGET_CITATION_ONLY_RULE, "", 1) == control_system
            assert sha256(candidate_system.encode()).hexdigest() == (
                "114c29559257bb278aea38b5b321f3269075e1d0e4e87dfd828c66e03052a773")
        if workflow == TARGET_EVIDENCE_WORKFLOW:
            assert candidate_system.count(_TARGET_EVIDENCE_SENTENCE) == 1
            assert candidate_system.replace(_TARGET_EVIDENCE_SENTENCE, "", 1) == control_system
            evidence_paragraph, = (line for line in candidate_system.splitlines() if line.startswith("For each relationship,"))
            assert _RELATIONSHIP_EVIDENCE_TRIM_RULE + _TARGET_EVIDENCE_SENTENCE in evidence_paragraph
            assert _TARGET_EVIDENCE_SENTENCE.count(".") == 1
        if workflow == REPEATED_EVENT_BINDING_WORKFLOW:
            assert candidate_system == control_system.replace(
                _RELATIONSHIP_ANCHOR_UNIQUENESS, _RELATIONSHIP_ANCHOR_UNIQUENESS + _REPEATED_RELATIONSHIP_ANCHOR, 1,
            ).replace(
                _STATE_ANCHOR_UNIQUENESS, _STATE_ANCHOR_UNIQUENESS + _REPEATED_STATE_ANCHOR, 1,
            )
        assert {key: value for key, value in baseline.items() if key != "input"} == {
            key: value for key, value in treatment.items() if key != "input"}
    manifest = json.loads((tmp_path / names[workflow]).read_text())
    assert manifest["eval_split"] == "validation"
    assert set(manifest["comparisons"]) == {variant}
    assert manifest["comparisons"][variant]["repeated_bound_completion_totals"] == {
        arm: {"all": 0, "en": 0, "es": 0} for arm in ("original", variant)
    }
    output = tmp_path / "event-integrity-stanza.json"
    target_options = ["--trim-targets"] if workflow == TARGET_EVIDENCE_WORKFLOW else []
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", workflow,
                 "--corpus", str(validation), "--output", str(output), "--stanza-config", "unused",
                 "--stanza-assets", "unused", "--trim-scope", "--trim-punctuation", *target_options],
                analyzer_factory=lambda *_: _EmptyAnalyzer())
    replay = json.loads(output.read_text())
    assert replay["additional_provider_attempts"] == 0
    assert replay["eval_split"] == "validation"
    assert all(result["eval_split"] == "validation" and len(result["cases"]) == 16 for result in replay["arms"].values())
    if target_options:
        assert all(case["target_repairs"] == [] for result in replay["arms"].values() for case in result["cases"])
    mislabeled = json.loads((tmp_path / names["original"]).read_text())
    mislabeled["eval_split"] = "test"
    mislabeled_report = tmp_path / "mislabeled.json"
    mislabeled_report.write_text(json.dumps(mislabeled))
    with pytest.raises(SystemExit) as error:
        replay_main(["--report", str(mislabeled_report), "--corpus", str(validation),
                     "--output", str(tmp_path / "refused.json"), "--stanza-config", "unused",
                     "--stanza-assets", "unused"], analyzer_factory=lambda *_: pytest.fail("wrong split reached Stanza"))
    assert error.value.code == 2


def test_event_anchor_and_standing_comparison_preserves_control_and_replays(tmp_path):
    validation = _EVENT_INTEGRITY / "validation.labels.jsonl"
    notes, _ = load_corpus(validation)
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    workflow = RELATIONSHIP_FOLLOWUP_WORKFLOW
    names = COMPARISON_REPORTS[workflow]
    main(["--workflow", workflow, "--baseline", "persona", "--model", "controlled",
          "--corpus", str(validation), "--output", str(tmp_path / "unused.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 48
    control, anchors, standing = requests[:16], requests[16:32], requests[32:]
    training = json.loads((_EVENT_INTEGRITY / "standing-relationship-demonstrations.training.json").read_bytes())
    validated_sources = {note["text"] for note in notes}
    assert {entry["source"] for entry in training}.isdisjoint(validated_sources)
    for original, anchor, stand in zip(control, anchors, standing, strict=True):
        control_messages = original["input"]
        anchor_messages = anchor["input"]
        standing_messages = stand["input"]
        system = control_messages[0]["content"]
        assert sha256(system.encode()).hexdigest() == _SPAN_PROMPT_SHA256
        assert _json_digest(control_messages[1:-1]) == "500f0a16bd888ea832a9b681bf025c70babfd999d1dc293147363333c3647fcd"
        assert anchor_messages[0]["content"] == system.replace(
            _RELATIONSHIP_EVIDENCE_TRIM_RULE, _RELATIONSHIP_EVIDENCE_TRIM_RULE + _REPEATED_EVENT_ANCHOR_RULE, 1)
        assert anchor_messages[1:] == control_messages[1:]
        assert standing_messages[:len(control_messages) - 1] == control_messages[:-1]
        assert standing_messages[-1] == control_messages[-1]
        additions = standing_messages[len(control_messages) - 1:-1]
        assert [message["role"] for message in additions] == ["user", "assistant"] * 4
        assert [message["content"] for message in additions[::2]] == [entry["source"] for entry in training]
        assert [json.loads(message["content"]) for message in additions[1::2]] == [entry["graph"] for entry in training]
        for candidate in (anchor, stand):
            assert {key: value for key, value in candidate.items() if key != "input"} == {
                key: value for key, value in original.items() if key != "input"}

    manifest = json.loads((tmp_path / names[workflow]).read_bytes())
    arms = ("original", EVENT_ANCHOR_VARIANT, STANDING_RELATIONSHIP_VARIANT)
    assert manifest["execution_order"] == list(arms)
    assert manifest["eval_split"] == "validation"
    assert all(manifest["scores"][arm]["all"]["provider_attempts"] == 16 for arm in arms)
    output = tmp_path / "result.json"
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", workflow, "--corpus", str(validation),
                 "--output", str(output), "--stanza-config", "unused", "--stanza-assets", "unused",
                 "--trim-scope", "--trim-punctuation"], analyzer_factory=lambda *_: _EmptyAnalyzer())
    replay = json.loads(output.read_bytes())
    assert replay["comparison_sha256"] == sha256((tmp_path / names[workflow]).read_bytes()).hexdigest()
    assert replay["eval_split"] == "validation"
    assert replay["additional_provider_attempts"] == 0
    assert tuple(replay["arms"]) == arms
    for arm, result in replay["arms"].items():
        assert result["source_report_sha256"] == manifest["arm_report_sha256"][arm]
        assert len(result["cases"]) == 16
        assert all({"scope_repairs", "punctuation_repairs"} <= case.keys() for case in result["cases"])


def test_frozen_standing_runner_dispatches_one_prompt_and_replays(tmp_path):
    validation = _EVENT_INTEGRITY / "validation.labels.jsonl"
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    live = tmp_path / "direct-standing.json"
    args = ["--workflow", STANDING_ONE_CALL_WORKFLOW, "--baseline", "persona", "--model", "controlled",
            "--corpus", str(validation), "--output", str(live)]
    with pytest.raises(SystemExit) as error:
        main([*args, "--limit", "15"], sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert error.value.code == 2
    assert not requests and not live.exists()

    main(args, sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 16
    for request in requests:
        assert sha256(request["input"][0]["content"].encode()).hexdigest() == _SPAN_PROMPT_SHA256
        assert _json_digest(request["input"][1:-1]) == _STANDING_DEMONSTRATIONS_SHA256
    manifest = json.loads(live.read_bytes())
    assert manifest["workflow"] == STANDING_ONE_CALL_WORKFLOW and manifest["complete"]
    assert manifest["prompt_assets"] == {"graph": STANDING_PROMPT_ASSETS}
    assert manifest["scores"]["all"]["provider_attempts"] == 16
    replay = tmp_path / "direct-standing-stanza-punctuation.json"
    replay_args = ["--corpus", str(validation), "--stanza-config", "unused", "--stanza-assets", "unused",
                   "--trim-scope", "--trim-punctuation"]
    replay_main([*replay_args, "--report", str(live), "--output", str(replay)],
                analyzer_factory=lambda *_: _EmptyAnalyzer())
    report = json.loads(replay.read_bytes())
    assert report["source_report_sha256"] == sha256(live.read_bytes()).hexdigest()
    assert report["additional_provider_attempts"] == 0
    assert len(report["cases"]) == 16

    manifest["prompt_assets"]["graph"]["demonstration_messages_sha256"] = "0" * 64
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(manifest))
    with pytest.raises(SystemExit) as error:
        replay_main([*replay_args, "--report", str(changed), "--output", str(tmp_path / "refused.json")],
                    analyzer_factory=lambda *_: pytest.fail("changed prompt reached Stanza"))
    assert error.value.code == 2


def test_event_integrity_rejects_previously_exposed_corpus(tmp_path):
    with pytest.raises(SystemExit) as error:
        main(["--workflow", EVENT_INTEGRITY_WORKFLOW, "--baseline", "persona", "--corpus", str(_COORDINATION_CORPUS),
              "--output", str(tmp_path / "direct-live.json")], credential_resolver=lambda: "test-key",
             sdk_factory=lambda **_: pytest.fail("an exposed corpus reached the dispatch seam"))
    assert error.value.code == 2
    assert not list(tmp_path.iterdir())


def test_repeated_completion_diagnostic_uses_bound_event_span():
    states = [{"local_id": state_id, "state_id": label} for state_id, label in (
        ("entity-completion", "completed"), ("action-completion", "completed"),
        ("independent-event", "completed"), ("different-state", "planned"), ("unbound", "completed"),
    )]
    quotes = [{"member_id": state_id, "field": "action", "start": start, "end": end}
              for state_id, start, end in (("entity-completion", 5, 12), ("action-completion", 5, 12),
                                           ("independent-event", 25, 30), ("different-state", 5, 12))]
    row = {"candidate": {"proposal": {"action_states": states}, "quotes": quotes}}
    assert _repeated_bound_completions(row) == [{"start": 5, "end": 12,
                                               "state_ids": ["entity-completion", "action-completion"]}]
