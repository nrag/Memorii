"""Verify isolated request changes and offline reuse of all three arms."""

import json
from hashlib import sha256
from pathlib import Path

import pytest
import luna_stanza_citation_replay as citation_replay
from luna_direct_class_evals import _repeated_bound_completions, main
from luna_prompt_quality import (
    _COMPLETION_BINDING_REPAIR,
    _DENIAL_REPAIR,
    _EVENT_SPAN_REFINEMENT,
    _FUTURE_ASSIGNMENT_RULE,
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
    ACCEPTED_RESPONSIBILITY_VARIANT,
    ASSIGNMENT_TYPING_WORKFLOW,
    CLOSURE_VARIANT,
    CLOSURE_WORKFLOW,
    COMPARISON_REPORTS,
    CONTEXTUAL_TYPING_VARIANT,
    COORDINATION_VARIANT,
    COORDINATION_WORKFLOW,
    ENGLISH_ASSIGNMENT_EDITS_WORKFLOW,
    EVENT_ANCHOR_VARIANT,
    EVENT_EVIDENCE_VARIANT,
    EVENT_EVIDENCE_WORKFLOW,
    EVENT_INTEGRITY_VARIANT,
    EVENT_INTEGRITY_WORKFLOW,
    EVENT_SPAN_VARIANT,
    EVENT_SPAN_WORKFLOW,
    FUTURE_ASSIGNMENT_VARIANT,
    PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW,
    PLANNED_GRAPH_DEMONSTRATIONS_SHA256,
    PLANNED_GRAPH_TYPING_WORKFLOW,
    PLANNED_GRAPH_VARIANT,
    RELATIONSHIP_EXAMPLES_VARIANT,
    RELATIONSHIP_EXAMPLES_WORKFLOW,
    RELATIONSHIP_FOLLOWUP_WORKFLOW,
    REPEATED_EVENT_BINDING_VARIANT,
    REPEATED_EVENT_BINDING_WORKFLOW,
    REPORT_NAMES,
    SCHEDULE_CITATION_VARIANT,
    SPAN_CONTROL_WORKFLOWS,
    STANDING_ONE_CALL_WORKFLOW,
    STANDING_PROMPT_ASSETS,
    STANDING_RELATIONSHIP_VARIANT,
    TARGET_CITATION_VARIANT,
    TARGET_CITATION_WORKFLOW,
    TARGET_EVIDENCE_VARIANT,
    TARGET_EVIDENCE_WORKFLOW,
    TYPE_SPECIFICITY_VARIANT,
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


@pytest.mark.parametrize("corpus", (_EVENT_INTEGRITY / "validation.labels.jsonl",
                                    _EVENT_INTEGRITY.parent / "assignment-typing-validation-v1" / "labels.jsonl"),
                         ids=("regression", "focused"))
def test_assignment_and_typing_preserve_standing_control(tmp_path, corpus):
    notes, _ = load_corpus(corpus)
    training = json.loads((_EVENT_INTEGRITY / "contextual-entity-demonstrations.training.json").read_bytes())
    assert {entry["source"] for entry in training}.isdisjoint(note["text"] for note in notes)
    if corpus.parent.name == "assignment-typing-validation-v1":
        for language in ("en", "es"):
            assignment_notes = [note for note in notes if note["language"] == language
                                and note["family"] == "future-assignment"]
            counts = [sum(edge["predicate"] == "assigned_to" for edge in note["expected"]["relationships"])
                      for note in assignment_notes]
            assert len(counts) == 4 and counts.count(0) >= 1 and sum(counts) >= 2
            assert sum(note["language"] == language and note["family"] == "entity-typing" for note in notes) == 4

    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    workflow = ASSIGNMENT_TYPING_WORKFLOW
    main(["--workflow", workflow, "--baseline", "persona", "--model", "controlled",
          "--corpus", str(corpus), "--output", str(tmp_path / "unused.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 48
    for baseline, assignment, typing in zip(requests[:16], requests[16:32], requests[32:], strict=True):
        control, future, types = (request["input"] for request in (baseline, assignment, typing))
        assert sha256(control[0]["content"].encode()).hexdigest() == _SPAN_PROMPT_SHA256
        assert _json_digest(control[1:-1]) == _STANDING_DEMONSTRATIONS_SHA256
        assert future[0]["content"].replace(_FUTURE_ASSIGNMENT_RULE + " ", "", 1) == control[0]["content"]
        assert future[1:] == control[1:]
        assert types[:len(control) - 1] == control[:-1] and types[-1] == control[-1]
        additions = types[len(control) - 1:-1]
        assert [message["content"] for message in additions[::2]] == [entry["source"] for entry in training]
        assert [json.loads(message["content"]) for message in additions[1::2]] == [entry["graph"] for entry in training]
        expected_settings = {key: value for key, value in baseline.items() if key != "input"}
        assert all({key: value for key, value in request.items() if key != "input"} == expected_settings
                   for request in (assignment, typing))

    manifest_path = tmp_path / COMPARISON_REPORTS[workflow][workflow]
    manifest = json.loads(manifest_path.read_bytes())
    arms = ("original", FUTURE_ASSIGNMENT_VARIANT, CONTEXTUAL_TYPING_VARIANT)
    assert manifest["eval_split"] == "validation" and manifest["execution_order"] == list(arms)
    assert all(manifest["scores"][arm]["all"]["provider_attempts"] == 16 for arm in arms)
    output = tmp_path / "replay.json"
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", workflow, "--corpus", str(corpus),
                 "--output", str(output), "--stanza-config", "unused", "--stanza-assets", "unused",
                 "--trim-scope", "--trim-punctuation"], analyzer_factory=lambda *_: _EmptyAnalyzer())
    replay = json.loads(output.read_bytes())
    assert replay["comparison_sha256"] == sha256(manifest_path.read_bytes()).hexdigest()
    assert replay["eval_split"] == "validation" and replay["additional_provider_attempts"] == 0
    assert list(replay["arms"]) == list(arms)
    assert all(len(entry["cases"]) == 16 and entry["source_report_sha256"] == manifest["arm_report_sha256"][arm]
               for arm, entry in replay["arms"].items())


@pytest.mark.parametrize(("workflow", "dataset"), (
    (PLANNED_GRAPH_TYPING_WORKFLOW, "assignment-typing-validation-v1"),
    (PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW, "planned-assignment-validation-v1"),
), ids=("focused", "confirmation"))
def test_planned_graph_and_type_specificity_comparison_uses_training_only(tmp_path, workflow, dataset):
    corpus = _EVENT_INTEGRITY.parent / dataset / "labels.jsonl"
    notes, _ = load_corpus(corpus)
    training_files = {PLANNED_GRAPH_VARIANT: "planned-assignment-demonstrations.training.json"}
    if workflow == PLANNED_GRAPH_TYPING_WORKFLOW:
        training_files[TYPE_SPECIFICITY_VARIANT] = "type-specificity-demonstrations.training.json"
    else:
        earlier_validation = _EVENT_INTEGRITY.parent / "assignment-typing-validation-v1" / "labels.jsonl"
        with pytest.raises(SystemExit) as error:
            main(["--workflow", workflow, "--baseline", "persona", "--corpus", str(earlier_validation),
                  "--output", str(tmp_path / "refused.json")], credential_resolver=lambda: "test-key",
                 sdk_factory=lambda **_: pytest.fail("previous validation reached the provider"))
        assert error.value.code == 2
        assert {note["text"] for note in notes}.isdisjoint(
            note["text"] for note in load_corpus(earlier_validation)[0])
        for language in ("en", "es"):
            language_notes = [note for note in notes if note["language"] == language]
            assert len(language_notes) == 8
            assert sum(note["family"] == "confirmed-assignment" for note in language_notes) == 6
            assert sum(note["family"] == "unconfirmed-action" for note in language_notes) == 2
        for note in notes:
            graph = note["expected"]
            assigned = [edge for edge in graph["relationships"] if edge["predicate"] == "assigned_to"]
            planned = [entity["id"] for entity in graph["entities"] if entity.get("state") == "planned"]
            assert len(assigned) == len(planned) == int(note["family"] == "confirmed-assignment")
            assert [edge["subject_id"] for edge in assigned] == planned
    training = {arm: json.loads((_EVENT_INTEGRITY / path).read_bytes()) for arm, path in training_files.items()}
    validation_sources = {note["text"] for note in notes}
    for entries in training.values():
        assert [entry["language"] for entry in entries] == ["en", "es", "en", "es"]
        assert all(entry["split"] == "training" and entry["source"] not in validation_sources for entry in entries)

    training_corpus = _EVENT_INTEGRITY.parent / "labels.jsonl"
    original_training = {note["id"]: note for note in map(json.loads, training_corpus.read_text().splitlines())}
    for entry in training[PLANNED_GRAPH_VARIANT]:
        labeled = original_training[entry["training_case_id"]]
        assert entry["source"] == labeled["text"]
        graph = entry["graph"]
        entities = {entity["id"]: entity for entity in graph["entities"]}
        planned, = [entity for entity in entities.values() if entity["state"] == "planned"]
        assigned, = [edge for edge in graph["relationships"] if edge["predicate"] == "assigned_to"]
        assert planned["type"] == "event" and assigned["subject_id"] == planned["id"]
        assert entities[assigned["object_id"]]["type"] == "person" and not graph["action_states"]
        assert planned["state_evidence"] == assigned["evidence"]

    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    main(["--workflow", workflow, "--baseline", "persona", "--model", "controlled",
          "--corpus", str(corpus), "--output", str(tmp_path / "unused.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    arms = ("original", *training)
    assert len(requests) == len(arms) * 16
    batches = [requests[start:start + 16] for start in range(0, len(requests), 16)]
    for original, *candidates in zip(*batches, strict=True):
        control = original["input"]
        assert sha256(control[0]["content"].encode()).hexdigest() == _SPAN_PROMPT_SHA256
        assert _json_digest(control[1:-1]) == _STANDING_DEMONSTRATIONS_SHA256
        for arm, candidate in zip(training, candidates, strict=True):
            messages = candidate["input"]
            assert messages[:len(control) - 1] == control[:-1] and messages[-1] == control[-1]
            additions = messages[len(control) - 1:-1]
            entries = training[arm]
            assert [message["role"] for message in additions] == ["user", "assistant"] * 4
            assert [message["content"] for message in additions[::2]] == [entry["source"] for entry in entries]
            assert [json.loads(message["content"]) for message in additions[1::2]] == [entry["graph"] for entry in entries]
            assert {key: value for key, value in candidate.items() if key != "input"} == {
                key: value for key, value in original.items() if key != "input"}

    manifest_path = tmp_path / COMPARISON_REPORTS[workflow][workflow]
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["eval_split"] == "validation"
    assert manifest["execution_order"] == list(arms)
    assert manifest["prompt_assets"][PLANNED_GRAPH_VARIANT]["graph"]["demonstration_messages_sha256"] == (
        PLANNED_GRAPH_DEMONSTRATIONS_SHA256)
    output = tmp_path / "replay.json"
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", workflow, "--corpus", str(corpus),
                 "--output", str(output), "--stanza-config", "unused", "--stanza-assets", "unused",
                 "--trim-scope", "--trim-punctuation"], analyzer_factory=lambda *_: _EmptyAnalyzer())
    replay = json.loads(output.read_bytes())
    assert replay["comparison_sha256"] == sha256(manifest_path.read_bytes()).hexdigest()
    assert replay["additional_provider_attempts"] == 0
    assert list(replay["arms"]) == manifest["execution_order"]
    assert all(len(result["cases"]) == 16 and result["source_report_sha256"] == manifest["arm_report_sha256"][arm]
               for arm, result in replay["arms"].items())


def test_english_assignment_edits_share_controls_and_change_one_english_example(tmp_path):
    workflow = ENGLISH_ASSIGNMENT_EDITS_WORKFLOW
    corpus = _EVENT_INTEGRITY.parent / "english-assignment-validation-v1" / "labels.jsonl"
    notes, _ = load_corpus(corpus)
    earlier = _EVENT_INTEGRITY.parent / "planned-assignment-validation-v1" / "labels.jsonl"
    sources = {note["text"] for note in notes}
    assert sources.isdisjoint(note["text"] for note in load_corpus(earlier)[0])
    for language in ("en", "es"):
        assert sum(note["language"] == language and note["split"] == "validation" for note in notes) == 8

    args = ["--workflow", workflow, "--baseline", "persona", "--model", "controlled",
            "--output", str(tmp_path / "unused.json")]
    for path, extra in ((earlier, []), (corpus, ["--limit", "15"])):
        with pytest.raises(SystemExit) as error:
            main([*args, "--corpus", str(path), *extra], credential_resolver=lambda: "test-key",
                 sdk_factory=lambda **_: pytest.fail("a mismatched selection reached the provider"))
        assert error.value.code == 2

    requests = []

    def respond(**request):
        note = notes[len(requests) % len(notes)]
        mention = next(item for item in note["expected"]["entities"] if item["type"] == "person")["mention"]
        assert note["text"] in request["input"][-1]["content"][0]["text"]
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": [
            {"id": 1, "type": "person", "quote": mention["text"], "occurrence": 1,
             "state": "none", "state_anchor": None, "state_evidence": None},
        ]})

    main([*args, "--corpus", str(corpus)], sdk_factory=_controlled_factory(respond),
         credential_resolver=lambda: "test-key")
    arms = ("original", PLANNED_GRAPH_VARIANT, SCHEDULE_CITATION_VARIANT, ACCEPTED_RESPONSIBILITY_VARIANT)
    assert len(requests) == len(arms) * len(notes)
    batches = [requests[start:start + len(notes)] for start in range(0, len(requests), len(notes))]
    edits = json.loads((_EVENT_INTEGRITY / "english-assignment-edits.training.json").read_bytes())
    training_sources = {note["text"] for note in map(json.loads,
                        (_EVENT_INTEGRITY / "training.labels.jsonl").read_bytes().splitlines())}
    assert sources.isdisjoint(training_sources)
    for standing, planned, citation, acceptance in zip(*batches, strict=True):
        standing_messages = standing["input"]
        planned_messages, citation_messages, acceptance_messages = (arm["input"] for arm in (planned, citation, acceptance))
        assert _json_digest(standing_messages[1:-1]) == _STANDING_DEMONSTRATIONS_SHA256
        assert _json_digest(planned_messages[1:-1]) == PLANNED_GRAPH_DEMONSTRATIONS_SHA256
        for messages in (planned_messages, citation_messages, acceptance_messages):
            assert messages[:len(standing_messages) - 1] == standing_messages[:-1]
            assert messages[-1] == standing_messages[-1]
            assert not sources.intersection(message["content"] for message in messages[1:-1:2])
        assert citation_messages[-9] == planned_messages[-9]
        assert citation_messages[:-8] == planned_messages[:-8] and citation_messages[-7:] == planned_messages[-7:]
        expected_citation_graph = json.loads(planned_messages[-8]["content"])
        scheduled, = [edge for edge in expected_citation_graph["relationships"] if edge["predicate"] == "scheduled_for"]
        scheduled["evidence"] = edits["schedule_citation"]["evidence"]
        assert json.loads(citation_messages[-8]["content"]) == expected_citation_graph
        assert acceptance_messages[:-5] == planned_messages[:-5] and acceptance_messages[-3:] == planned_messages[-3:]
        assert acceptance_messages[-5]["content"] == edits["accepted_responsibility"]["source"]
        assert json.loads(acceptance_messages[-4]["content"]) == edits["accepted_responsibility"]["graph"]
        assert all({k: v for k, v in arm.items() if k != "input"} ==
                   {k: v for k, v in standing.items() if k != "input"} for arm in (planned, citation, acceptance))

    manifest_path = tmp_path / COMPARISON_REPORTS[workflow][workflow]
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["eval_split"] == "validation" and manifest["execution_order"] == list(arms)
    assert manifest["prompt_assets"]["original"]["graph"] == STANDING_PROMPT_ASSETS
    assert {variant: pair["control_arm"] for variant, pair in manifest["comparisons"].items()} == {
        PLANNED_GRAPH_VARIANT: "original", SCHEDULE_CITATION_VARIANT: PLANNED_GRAPH_VARIANT,
        ACCEPTED_RESPONSIBILITY_VARIANT: PLANNED_GRAPH_VARIANT,
    }
    for arm, batch in zip(arms, batches, strict=True):
        assert manifest["prompt_assets"][arm]["graph"]["demonstration_messages_sha256"] == _json_digest(batch[0]["input"][1:-1])
        assert manifest["scores"][arm]["all"]["provider_attempts"] == len(notes)
        assert manifest["scores"][arm]["all"]["matched_entities"] == len(notes)

    output = tmp_path / "replay.json"
    replay_main(["--comparison-dir", str(tmp_path), "--comparison-workflow", workflow, "--corpus", str(corpus),
                 "--output", str(output), "--stanza-config", "unused", "--stanza-assets", "unused",
                 "--trim-scope", "--trim-punctuation"], analyzer_factory=lambda *_: _EmptyAnalyzer())
    replay = json.loads(output.read_bytes())
    assert replay["comparison_sha256"] == sha256(manifest_path.read_bytes()).hexdigest()
    assert replay["additional_provider_attempts"] == 0 and list(replay["arms"]) == list(arms)


@pytest.mark.parametrize("version", [None, 1, 2], ids=("original", "combined", "temporal"))
def test_frozen_standing_runner_dispatches_one_prompt_and_replays(tmp_path, monkeypatch, version):
    combined = version is not None
    validation = (_EVENT_INTEGRITY.parent / f"standing-stanza-validation-v{version}" / "labels.jsonl" if combined else
                  _EVENT_INTEGRITY / "validation.labels.jsonl")
    notes, _ = load_corpus(validation)
    requests = []

    def respond(**request):
        note = notes[len(requests)]
        assert note["text"] in request["input"][-1]["content"][0]["text"]
        requests.append(request)
        entities = []
        if combined and note["expected"]["entities"]:
            entry = note["expected"]["entities"][0]
            entities.append({"id": 1, "type": entry["type"], "quote": entry["mention"]["text"], "occurrence": 1,
                             "state": "none", "state_anchor": None, "state_evidence": None})
        return _completed({**_ASSERTIONS, "entities": entities})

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
    assert manifest["workflow"] == STANDING_ONE_CALL_WORKFLOW and manifest["complete"] and manifest["eval_split"] == "validation"
    assert manifest["prompt_assets"] == {"graph": STANDING_PROMPT_ASSETS}
    assert manifest["scores"]["all"]["provider_attempts"] == 16
    replay = tmp_path / ("direct-standing-stanza-baseline.json" if combined else "direct-standing-stanza-punctuation.json")
    shared_args = ["--corpus", str(validation), "--stanza-config", "unused", "--stanza-assets", "unused"]
    profile_args = ["--standing-stanza-baseline"] if combined else ["--trim-scope", "--trim-punctuation"]
    invalid_profile = [] if combined else ["--standing-stanza-baseline"]
    with pytest.raises(SystemExit) as error:
        replay_main([*shared_args, *invalid_profile, "--report", str(live), "--output", str(replay)],
                    analyzer_factory=lambda *_: pytest.fail("wrong profile and corpus reached Stanza"))
    assert error.value.code == 2

    settings = []
    real_replay = citation_replay.replay

    def replay_with_settings(*args, **options):
        settings.append(options)
        return real_replay(*args, **options)

    monkeypatch.setattr(citation_replay, "replay", replay_with_settings)
    replay_args = [*shared_args, *profile_args]
    replay_main([*replay_args, "--report", str(live), "--output", str(replay)],
                analyzer_factory=lambda *_: _EmptyAnalyzer())
    report = json.loads(replay.read_bytes())
    assert report["source_report_sha256"] == sha256(live.read_bytes()).hexdigest()
    assert report["additional_provider_attempts"] == 0
    assert len(report["cases"]) == 16
    expected_settings = {"normalize_articles": True, "repair_stitched": False, "trim_scope": True,
                         "trim_punctuation": True, "trim_targets": False, "protect_assignment_subject": combined,
                         "repair_schedules": combined}
    if version == 2:
        expected_settings.update(repair_standalone_schedules=True, trim_standalone_event_articles=True,
                                 repair_past_occurrences=True)
    assert settings == [expected_settings]
    profiles = {None: None, 1: citation_replay.STANDING_STANZA_BASELINE_PROFILE,
                2: citation_replay.STANDING_TEMPORAL_BASELINE_PROFILE}
    assert report.get("stanza_replay_profile") == profiles[version]
    assert all(("schedule_repairs" in row) == combined for row in report["cases"])
    assert all(("occurrence_repairs" in row) == (version == 2) for row in report["cases"])
    if combined:
        assert report["normalized_scores"]["en"]["notes"] == report["normalized_scores"]["es"]["notes"] == 8
        assert report["normalized_scores"]["all"]["matched_entities"] > 0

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
