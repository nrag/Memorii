"""Paired experiments with direct extractor instances and a controlled provider."""

import json
import sys
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import MANIFESTS
from belief_extractor_eval_notes import entity, envelope
from belief_worlds import producer
from belief_worlds.context_controls import run_controls
from belief_worlds.experiment_comparison import _participants
from belief_worlds.relationship_comparison import compare_relationships
from memorii.core.semantic_ingestion.context_dispatch import ReviewClient
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_context_trial import _support
from test_guidance_comparison import _syntax
from test_relationship_trial import _links


def _frame(text, left=1, right=2):
    return {"evidence": text, "occurrence": 1, "participants": [
        {"index": left, "role": "maker"}, {"index": right, "role": "work"},
    ]}


def test_only_same_frame_and_directed_bound_links_count():
    gold = {"entities": [{"id": i, "mention": {"start": i, "end": i+1}} for i in (1, 2, 3)],
            "relationships": [{"subject_id": 1, "object_id": 2}]}
    case = {"binding_trace": {"slots": [[1, 2], [2, 3], [3, 4]], "rows": []},
            "frames": [_frame("abc", 1, 3), _frame("abc", 2, 3)], "frame_indices": []}
    assert _participants(case, gold)["same_frame"] == 0
    case["frames"].append(_frame("abc"))
    case["frame_indices"] = [3]
    row = {"subject": 2, "object": 1, "attribution": None, "occurrence": 1, "reasons": []}
    case["binding_trace"]["rows"].append(row)
    result = _participants(case, gold)
    assert (result["selectable"], result["same_frame"], result["bound_direction"]) == (1, 1, 0)
    row.update(subject=1, object=2)
    assert _participants(case, gold)["bound_direction"] == 1
    case["frame_indices"] = [1]
    with pytest.raises(ValueError, match="frame"):
        _participants(case, gold)


def _controlled_answer(obs, fields, ordinal):
    text = obs["source_text"]
    if "action_states" in fields:
        first, second = text.split()[:2]
        response = envelope([entity(1, first, "referent"), entity(2, second, "participant")])
        if ordinal == 1:
            response["entities"].append(entity(3, "absent from this source", "rejected_marker"))
        if ordinal == 2:
            response["action_states"] = [{
                "id": "rejected_marker", "logical_action_id": "x", "action_anchor_quote": first,
                "assertion_quote": text, "state_label": "done", "state_anchor_quote": first, "temporal_quotes": [],
                "roles": [{"label": "rejected_marker", "endpoint_kind": "actor",
                           "mention_ids": ["1"], "grounding_quotes": []}],
            }]
        return response
    if "mentions" in fields:
        return {"mentions": [{"quote": word, "occurrence": 1, "label": None} for word in text.split()[:4]]}
    if "entities" in fields:
        assert "relationships" not in obs
        return {"entities": [{"index": e["index"], "label": "open_category"} for e in obs["entities"]]}
    if "frames" in fields:
        return {"frames": [] if ordinal == 5 else [_frame(text)]}
    if "relationships" in fields:
        link = _links(text)["relationships"][0]
        if "frames" in obs:
            return {"relationships": [{"frame": 1, "subject": 1, "object": 2, "predicate": "proposed_meaning",
                                       "attribution": None, "polarity": "positive", "modality": "asserted"}]}
        return {"relationships": [link, {**link, "subject": 2, "object": 1}]}
    votes = [_support(row["index"], row["evidence"]) for row in obs["relationships"]]
    if obs["relationships"][0]["predicate"] == "proposed_meaning":
        votes[0].update(verdict="insufficient", meaning=False)
    return {"decisions": votes}


def test_direct_comparison_preserves_rejected_and_unpaired_cohorts(monkeypatch, tmp_path):
    config = tmp_path / "packs.json"
    config.write_text("[]")
    analyzer = StanzaCandidateExtractor(_syntax, fingerprints={"en": MANIFESTS["en"][1]})
    monkeypatch.setattr(producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]}))
    monkeypatch.setattr(runner, "_live_key", lambda: "controlled-key")
    primaries, calls = [], []

    def sdk(**options):
        assert options["max_retries"] == 0

        def create(**request):
            assert not request["store"] and request["max_output_tokens"] == 3072
            obs = json.loads(request["input"][-1]["content"][0]["text"])
            fields = request["text"]["format"]["schema"]["properties"]
            if "action_states" in fields:
                primaries.append(obs)
            calls.append(request["model"])
            answer = _controlled_answer(obs, fields, len(primaries))
            status = "completed"
            if "decisions" in fields and len(primaries) in (3, 4):
                links = obs["relationships"]
                if len(links) == 2:
                    status = "incomplete"
                elif len(primaries) == 4 and links[0]["subject"] == obs["source_text"].split()[1]:
                    answer = {"decisions": []}
            return SimpleNamespace(model=request["model"], output=[], status=status,
                                   incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                                   usage=SimpleNamespace(input_tokens=11, output_tokens=4),
                                   output_text=json.dumps(answer))

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError))
    path = tmp_path / "experiments.json"
    rc = runner.main(["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery", "experiments",
                      "--config", str(config), "--assets", str(tmp_path), "--output", str(path), "--allow-prior-schema"])
    assert rc in (0, 1) and len(primaries) == 27
    assert "rejected_marker" not in path.read_text()
    report = json.loads(path.read_bytes())
    controls = run_controls(ReviewClient(calls[0], lambda: "controlled-key", lambda: True))
    result = compare_relationships(report, controls)
    assert result["decision"] == "keep_control"
    assert result["all_calls"] == {"dispatches": len(calls), "input_tokens": len(calls)*11,
                                   "output_tokens": len(calls)*4}
    a = result["arms"]
    assert set(a) == {"catalogue", "recovery", "typing", "propositions"}
    control = report["context"]
    keys = list(control["cases"])
    assert control["replay"]["usage"]["executed_source_stages"] == 27
    assert control["provisional"]["opening"]["deliveries"] == 25
    assert control["provisional"]["question"]["deliveries"] == control["provisional"]["signed_release"]["deliveries"] == 26
    recovery = a["recovery"]
    assert recovery["adapter_recovery"]["messages"] == keys[1:2]
    assert recovery["diagnostics"]["recovered_mentions"] == 2
    assert recovery["new_screens"]["messages"] == keys[2:3]
    assert recovery["partial_screens"] == keys[3:4]
    assert recovery["incremental_cost"]["dispatches"] == 4
    assert a["typing"]["typed_available"] == a["catalogue"]["screened_available"] == 24
    assert a["propositions"]["diagnostics"]["expected"] == 146
    assert a["propositions"]["new_links_only"]["combined"]["binary_proposals"] == 25
    assert a["propositions"]["new_links_only"]["screened"]["binary_proposals"] == 0
    variants = control["variants"]
    first = variants["propositions"]["cases"][keys[0]]
    for item, field, value in (
        (first, "frame_indices", [5]), (first, "attempts", first["attempts"][::-1]),
        (first, "decisions", []), (variants["recovery"]["cases"][keys[2]], "decisions", []),
        (variants["typing"]["cases"][keys[0]]["proposals"]["typed"], "relationships", []),
        (variants["typing"]["cost"]["types"], "dispatches", 999),
    ):
        with monkeypatch.context() as patch, pytest.raises(ValueError):
            patch.setitem(item, field, value)
            compare_relationships(report, controls)
