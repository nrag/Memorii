"""Checks for the isolated candidate observation seam."""

import pytest
from belief_extractor_eval_fixture import class_under_test, message
from belief_extractor_eval_notes import NOTES
from test_belief_aware_extractor import _main


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note.language)
def test_candidate_capture_is_detached_and_cannot_change_source_result(note, caplog):
    raw = _main(note)
    control, _ = class_under_test(note, raw)
    observed, _ = class_under_test(note, raw)
    failing, _ = class_under_test(note, raw)
    seen = []
    observed._capture = lambda *args: seen.append(args)

    def fail(*args):
        raise RuntimeError("private details")

    failing._capture = fail
    source = message(note)
    expected = control.extract_source(source)
    assert observed.extract_source(source) == expected
    assert failing.extract_source(source) == expected
    assert len(seen) == 1
    captured_message, candidate, diagnostics, unkeyed = seen[0]
    assert captured_message == source and captured_message is not source
    assert candidate.source_id == source.source_id
    assert candidate.source_digest == source.digest
    assert diagnostics == expected.source_diagnostics.members
    assert unkeyed == frozenset(item.member_id for item in expected.entities if item.distinguishing_key is None)
    assert "private details" not in caplog.text
    assert "Optional candidate capture failed" in caplog.text


def test_read_binding_rejects_duplicate_keys_and_ambiguous_occurrences():
    from memorii.core.semantic_ingestion.belief_entity_meaning_contracts import (
        MeaningAnchor,
        bind_anchor,
        parse_read,
    )

    with pytest.raises(ValueError, match="duplicate JSON key"):
        parse_read('{"mentions":[],"mentions":[],"statements":[],"actions":[],"incomplete":[]}')
    assert bind_anchor("One Ada; another Ada.", MeaningAnchor(quote="Ada", context="One Ada")) == (4, 7)
    with pytest.raises(ValueError, match="ambiguous"):
        bind_anchor("Ada met Ada", MeaningAnchor(quote="Ada", context="Ada met Ada"))


def _payload(note):
    def anchor(quote):
        return {"quote": quote, "context": ""}

    return {
        "mentions": [
            {"anchor": anchor(note.person), "name": "individual", "definition": "a particular person"},
            {"anchor": anchor(note.task), "name": "work item", "definition": "a specific work item"},
        ],
        "statements": [{
            "assertion": anchor(note.lead), "cue": anchor(note.lead_anchor), "subject": 0, "object_mention": 1,
            "object_literal": None, "name": "directs", "definition": "has responsibility for the work",
            "polarity": "positive", "modality": "asserted", "basis": "direct", "attributed_to": None,
            "temporal": [], "qualifiers": [], "occurrence": None, "state": None,
        }],
        "actions": [], "incomplete": [],
    }


def _run_probe(monkeypatch, *, modifier=None, raw_modifier=None, comparison=None, authorize=None, graph=None,
               real_render=False):
    import json
    from types import SimpleNamespace

    from belief_extractor_eval_fixture import NOW, SCOPE
    from in_memory_belief_graph import InMemoryBeliefGraph
    from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningProbe

    note = NOTES[0]
    raw = _main(note)
    raw["relationships"][0]["predicate"] = "directs_work"
    if raw_modifier:
        raw_modifier(raw)
    extractor, control = class_under_test(note, raw)
    payload = _payload(note)
    if modifier:
        modifier(payload)
    prompts = []

    def render(ref, model, variables):
        prompts.append((ref, variables))
        return SimpleNamespace(prompt_ref=ref, variables=variables)

    if not real_render:
        monkeypatch.setattr(MeaningProbe, "_render", staticmethod(render))

    def infer(rendered, deadline):
        if rendered.prompt_ref == "source_meaning_read:v1":
            return json.dumps(payload)
        rows = []
        pairs = (json.loads(rendered.user.split("Local pairs\n", 1)[1]) if real_render
                 else rendered.variables["pairs"])
        for pair in pairs:
            item = {"ordinal": pair["ordinal"], "source_support": "yes", "producer_implies": "yes",
                    "reading_implies": "yes", "reverse_support": "inapplicable" if pair["kind"] == "mention" else "no",
                    "roles": []}
            if comparison:
                comparison(pair, item)
            rows.append(item)
        return json.dumps({"comparisons": rows})

    probe = MeaningProbe(infer=infer, authorized=authorize or (lambda _: True), fingerprint="fixture")
    extractor._capture = probe.capture
    graph = graph or InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW)
    original, review = probe.extract(extractor, message(note), graph)
    return original, review, prompts, control


def test_real_prompt_contracts_run_with_detached_views(monkeypatch):
    _, review, _, _ = _run_probe(monkeypatch, real_render=True)
    assert review.reason is None and review.blind_available and review.comparison_available
    assert review.names_only is not None and review.blind_only is not None


def test_probe_produces_detached_views_without_changing_baseline(monkeypatch):
    original, review, prompts, control = _run_probe(monkeypatch)
    assert review.reason is None and review.blind_available and review.comparison_available
    assert review.names_only is not None and review.blind_only is not None
    assert len([decision for decision in review.decisions if decision.outcome == "aligned_for_review"]) == 3
    assert [item.proposed_type for item in original.entities] == ["person", "task"]
    assert [item.proposed_type for item in review.names_only.entities] == ["individual", "work item"]
    assert original.relationships[0].predicate == "directs_work"
    assert review.names_only.relationships[0].predicate == "directs"
    assert review.names_only.relationships[0].qualification == "unverified"
    assert review.blind_only.relationships[0].qualification == "unverified"
    assert review.blind_only.relationships[0].disposition == "review"
    assert not review.blind_only.source_evidence and review.blind_only.read_context.snapshot is None
    assert [item[0] for item in prompts] == ["source_meaning_read:v1", "source_meaning_compare:v1"]
    assert set(prompts[0][1]) == {"source_text", "language"}
    assert set(prompts[1][1]) == {"source_text", "pairs"}
    assert len([entry for entry in control.events if entry[0] == "sdk"]) == 1


def test_one_way_or_reversal_never_projects_name(monkeypatch):
    def compare(pair, output):
        if pair["kind"] == "statement":
            output["reading_implies"] = "no"

    original, review, _, _ = _run_probe(monkeypatch, comparison=compare)
    assert review.names_only.relationships[0].predicate == original.relationships[0].predicate
    assert any(item.outcome == "different_specificity" for item in review.decisions)

    def reverse(pair, output):
        if pair["kind"] == "statement":
            output["reverse_support"] = "yes"

    original, review, _, _ = _run_probe(monkeypatch, comparison=reverse)
    assert review.names_only.relationships[0].predicate == original.relationships[0].predicate
    assert any(item.outcome == "conflict" for item in review.decisions)


def test_scope_mismatch_stays_unpaired(monkeypatch):
    def change(payload):
        payload["statements"][0]["subject"] = 1
        payload["statements"][0]["object_mention"] = 0

    original, review, prompts, _ = _run_probe(monkeypatch, modifier=change)
    assert review.names_only.relationships[0].predicate == original.relationships[0].predicate
    assert all(pair["kind"] != "statement" for pair in prompts[1][1]["pairs"])
    assert any(item.reading_kind == "statement" and item.outcome == "unpaired" for item in review.decisions)


def test_permission_revocation_discards_review(monkeypatch):
    calls = 0

    def authorized(_):
        nonlocal calls
        calls += 1
        return calls < 4

    _, review, _, _ = _run_probe(monkeypatch, authorize=authorized)
    assert not review.blind_available and review.names_only is None and review.blind_only is None
    assert review.reason == "authorization_unavailable"


def test_invalid_read_does_not_change_original(monkeypatch):
    def change(payload):
        payload["statements"][0]["subject"] = 99

    original, review, _, _ = _run_probe(monkeypatch, modifier=change)
    assert original.relationships and review.reason == "blind_parse_unavailable"
    assert review.blind_only is None and review.names_only is None


def test_anchor_binding_and_response_validation_boundaries():
    import json

    from memorii.core.semantic_ingestion.belief_entity_meaning_contracts import (
        MeaningAnchor,
        bind_anchor,
        parse_read,
        validate_read,
    )

    assert bind_anchor("The unique item.", MeaningAnchor(quote="unique", context="")) == (4, 10)
    with pytest.raises(ValueError, match="ambiguous"):
        bind_anchor("one one", MeaningAnchor(quote="one", context=""))
    payload = _payload(NOTES[0])
    payload["statements"].append(payload["statements"][0].copy())
    with pytest.raises(ValueError, match="duplicate statement"):
        validate_read(NOTES[0].lead, parse_read(json.dumps(payload)))
    payload["statements"].pop()
    payload["statements"][0]["object_mention"] = None
    payload["statements"][0]["object_literal"] = {
        "kind": "label", "value": "fabricated", "anchor": {"quote": NOTES[0].task, "context": ""},
    }
    with pytest.raises(ValueError, match="literal value"):
        validate_read(NOTES[0].lead, parse_read(json.dumps(payload)))


def test_actions_require_exact_roles_and_preserve_state():
    import json

    from memorii.core.semantic_ingestion.belief_entity_meaning import (
        _decision,
        _pair_reading,
    )
    from memorii.core.semantic_ingestion.belief_entity_meaning_contracts import (
        MeaningComparison,
        parse_read,
        validate_read,
    )
    from test_belief_aware_extractor import _action

    note = NOTES[0]
    extractor, _ = class_under_test(note, _action(note, completed=True))
    captured = []
    extractor._capture = lambda *args: captured.append(args)
    extractor.extract_source(message(note, note.completed))
    _, candidate, diagnostics, _ = captured[0]

    def anchor(quote, context=""):
        return {"quote": quote, "context": context}

    payload = {
        "mentions": [
            {"anchor": anchor(note.person), "name": "person", "definition": "a person"},
            {"anchor": anchor(note.target, f"{note.target} K-3"), "name": "device", "definition": "a device"},
        ],
        "statements": [],
        "actions": [{
            "assertion": anchor(note.completed), "occurrence": anchor(note.event),
            "state": anchor(note.completion_anchor), "branch": None,
            "name": "inspection", "definition": "an inspection occurrence",
            "roles": [
                {"name": "performer", "definition": "the person acting", "kind": "actor", "participants": [0],
                 "grounding": [anchor(note.person)]},
                {"name": "target", "definition": "the device inspected", "kind": "object", "participants": [1],
                 "grounding": [anchor(f"{note.target} K-3")]},
            ],
            "temporal": [anchor("2027-05-16")], "qualifiers": [],
        }],
        "incomplete": [],
    }
    reading = parse_read(json.dumps(payload))
    validate_read(note.completed, reading)
    pairs, _ = _pair_reading(note.completed, candidate, diagnostics, reading)
    action_binding, = [item for item in pairs if item.pair.kind == "action"]
    action = action_binding.pair
    assert action.qualifiers.producer_state == "completed"
    assert [item.producer_name for item in action.roles] == ["performer", "work_target"]
    response = {"ordinal": action.ordinal, "source_support": "yes", "producer_implies": "yes",
                "reading_implies": "yes", "reverse_support": "no", "roles": ()}
    with pytest.raises(ValueError, match="role coverage"):
        _decision(action_binding, MeaningComparison.model_validate(response))
    response["roles"] = tuple({"ordinal": index, "producer_implies": "yes", "reading_implies": "yes",
                               "distinct": "yes"} for index in range(2))
    assert _decision(action_binding, MeaningComparison.model_validate(response)).outcome == "aligned_for_review"
    payload["actions"][0]["roles"][1]["kind"] = "actor"
    reading = parse_read(json.dumps(payload))
    validate_read(note.completed, reading)
    pairs, _ = _pair_reading(note.completed, candidate, diagnostics, reading)
    assert not [item for item in pairs if item.pair.kind == "action"]


def test_malformed_batch_keeps_only_authorized_blind_view(monkeypatch):
    def duplicate(pair, output):
        output["ordinal"] = 0

    original, review, _, _ = _run_probe(monkeypatch, comparison=duplicate)
    assert original.relationships and review.reason == "comparison_unavailable"
    assert review.blind_available and review.blind_only is not None
    assert review.names_only is None and not review.comparison_available and review.comparison_attempted
    assert review.prebinding == original.source_diagnostics.prebinding


def test_duplicate_capture_is_not_comparable(monkeypatch):
    from belief_extractor_eval_fixture import NOW, SCOPE
    from in_memory_belief_graph import InMemoryBeliefGraph
    from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningProbe

    note = NOTES[0]
    extractor, _ = class_under_test(note, _main(note))
    calls = []
    probe = MeaningProbe(infer=lambda rendered, deadline: calls.append(rendered) or "{}",
                         authorized=lambda _: True, fingerprint="fixture")

    def duplicate(*args):
        probe.capture(*args)
        probe.capture(*args)

    extractor._capture = duplicate
    original, review = probe.extract(extractor, message(note), InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW))
    assert original.relationships and review.reason == "capture_unavailable"
    assert not calls and review.reading is None and review.names_only is None


def test_expired_graph_receipt_discards_blind_output(monkeypatch):
    import json
    from datetime import timedelta
    from types import SimpleNamespace

    from belief_extractor_eval_fixture import NOW, SCOPE
    from in_memory_belief_graph import InMemoryBeliefGraph
    from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningProbe

    note = NOTES[0]
    current = [NOW]
    extractor, _ = class_under_test(note, _main(note), clock=lambda: current[0])
    graph = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: current[0])
    monkeypatch.setattr(MeaningProbe, "_render", staticmethod(lambda ref, model, variables: SimpleNamespace(prompt_ref=ref)))

    def infer(rendered, deadline):
        current[0] = NOW + timedelta(seconds=61)
        return json.dumps(_payload(note))

    probe = MeaningProbe(infer=infer, authorized=lambda _: True, fingerprint="fixture")
    extractor._capture = probe.capture
    original, review = probe.extract(extractor, message(note), graph)
    assert original.relationships and review.reason == "snapshot_expired"
    assert review.reading is None and review.blind_only is None and review.candidate_digest is None


def test_blind_input_excludes_producer_changes(monkeypatch):
    _, first, first_prompts, _ = _run_probe(monkeypatch)

    def change(raw):
        raw["entities"][0]["type"] = "novel type"

    _, second, second_prompts, _ = _run_probe(monkeypatch, raw_modifier=change)
    assert first.reason is None and second.reason is None
    assert first_prompts[0] == second_prompts[0]
    assert first_prompts[1] != second_prompts[1]
    assert "novel type" in str(second_prompts[1][1]["pairs"])
    assert "novel type" not in str(second_prompts[0][1])


def test_empty_read_does_not_call_comparator(monkeypatch):
    def empty(payload):
        payload["mentions"] = []
        payload["statements"] = []

    original, review, prompts, _ = _run_probe(monkeypatch, modifier=empty)
    assert len(prompts) == 1
    assert review.reason == "no_eligible_pairs" and review.blind_available
    assert not review.comparison_attempted and not review.comparison_available
    assert review.names_only == original and not review.blind_only.entities


def test_valid_candidate_with_no_relations_still_reads(monkeypatch):
    def no_producer_relations(raw):
        raw["relationships"] = []

    def no_blind_relations(payload):
        payload["statements"] = []

    original, review, _, _ = _run_probe(monkeypatch, raw_modifier=no_producer_relations, modifier=no_blind_relations)
    assert not original.relationships and review.blind_available and review.comparison_available
    assert review.names_only is not None and review.blind_only is not None


def test_views_are_accepted_by_unchanged_strict_scorer(monkeypatch):
    from belief_worlds.reviewed_extraction_scoring import score_reviewed_extraction

    note = NOTES[0]
    original, review, _, _ = _run_probe(monkeypatch)
    source = message(note)

    def span(value):
        start = source.text.index(value)
        return {"start": start, "end": start + len(value), "text": value}

    labels = {"messages": [{"id": "one", "text_sha256": source.digest, "expected": {
        "entities": [{"id": "person", "mention": span(note.person), "type": "individual"},
                     {"id": "task", "mention": span(note.task), "type": "work item"}],
        "relationships": [{"subject_id": "person", "object_id": "task", "predicate": "directs",
                           "evidence": span(note.lead)}],
    }}]}
    assert review.names_only is not None and review.blind_only is not None
    baseline = score_reviewed_extraction(labels, {"one": source}, {"one": original})
    names = score_reviewed_extraction(labels, {"one": source}, {"one": review.names_only})
    blind = score_reviewed_extraction(labels, {"one": source}, {"one": review.blind_only})
    assert baseline["relationships"]["exact_citation"] == 0
    assert names["relationships"]["exact_citation"] == blind["relationships"]["exact_citation"] == 1
    assert names["relationships"]["exact_citation_and_qualified"] == blind["relationships"]["exact_citation_and_qualified"] == 0


def test_revocation_during_comparison_discards_buffered_read(monkeypatch):
    permitted = [True]

    def revoke(pair, output):
        permitted[0] = False

    original, review, _, _ = _run_probe(monkeypatch, comparison=revoke, authorize=lambda _: permitted[0])
    assert original.relationships and review.reason == "authorization_unavailable"
    assert review.reading is None and review.blind_only is None and review.names_only is None
    assert review.candidate_digest is None


def test_comparator_failure_preserves_blind_only(monkeypatch):
    def fail(pair, output):
        raise OSError("unavailable")

    _, review, _, _ = _run_probe(monkeypatch, comparison=fail)
    assert review.reason == "comparison_unavailable" and review.blind_only is not None
    assert review.reading is not None and review.names_only is None and review.comparison_attempted
