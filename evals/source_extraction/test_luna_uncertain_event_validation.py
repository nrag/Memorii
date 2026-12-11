"""Exercise the frozen uncertain-event prompt comparison with a controlled transport."""

import json
from hashlib import sha256
from pathlib import Path

import luna_stanza_citation_replay as citation_replay
import pytest
from luna_direct_class_evals import main
from luna_prompt_quality import (
    COMPARISON_REPORTS,
    STANDING_PROMPT_ASSETS,
    UNCERTAIN_EVENT_DEMONSTRATIONS_SHA256,
    UNCERTAIN_EVENT_VARIANT,
    UNCERTAIN_EVENT_WORKFLOW,
)
from stanza_runtime_class_evals import UNCERTAIN_EVENT_VALIDATION_SHA256, load_corpus
from test_luna_direct_class_evals import (
    _ASSERTIONS,
    _completed,
    _controlled_factory,
    _json_digest,
)

_CORPUS = Path(__file__).with_name("uncertain-event-validation-v1") / "labels.jsonl"


def _live_args(tmp_path, workflow=UNCERTAIN_EVENT_WORKFLOW):
    return ["--workflow", workflow, "--baseline", "persona", "--model", "controlled",
            "--corpus", str(_CORPUS), "--output", str(tmp_path / "direct-live.json")]


class _EmptyAnalyzer:
    def __init__(self):
        self.metadata = {lang: {"analyzer_fingerprint": lang} for lang in ("en", "es")}

    def prepare(self, languages):
        assert set(languages) == {"en", "es"}

    def analyze(self, *, text, language):
        assert text and language in self.metadata
        return ()


def test_uncertain_event_validation_only_adds_demonstrations_and_replays_both_arms(tmp_path, monkeypatch):
    notes, digest = load_corpus(_CORPUS)
    assert digest == UNCERTAIN_EVENT_VALIDATION_SHA256
    requests = []

    def respond(**request):
        note = notes[len(requests) % len(notes)]
        requests.append(request)
        entity = note["expected"]["entities"][0]
        mention = entity["mention"]
        quote = note["text"][mention["start"]:mention["end"]]
        occurrence = note["text"][:mention["end"]].count(quote)
        return _completed({**_ASSERTIONS, "entities": [
            {"id": 1, "type": entity["type"], "quote": quote, "occurrence": occurrence,
             "state": "none", "state_anchor": None, "state_evidence": None},
        ]})

    main(_live_args(tmp_path), sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 32
    for control, candidate in zip(requests[:16], requests[16:], strict=True):
        assert {key: value for key, value in control.items() if key != "input"} == {
            key: value for key, value in candidate.items() if key != "input"}
        assert candidate["input"][:len(control["input"]) - 1] == control["input"][:-1]
        assert candidate["input"][-1] == control["input"][-1]
        assert _json_digest(control["input"][1:-1]) == STANDING_PROMPT_ASSETS["demonstration_messages_sha256"]
        assert _json_digest(candidate["input"][1:-1]) == UNCERTAIN_EVENT_DEMONSTRATIONS_SHA256
        assert sha256(control["input"][0]["content"].encode()).hexdigest() == STANDING_PROMPT_ASSETS["system_prompt_sha256"]

    added = requests[16]["input"][len(requests[0]["input"]) - 1:-1]
    assert len(added) == 8
    for index, message in enumerate(added[1::2]):
        graph = json.loads(message["content"])
        evidence = added[2 * index]["content"]
        speculative_clause = evidence.split(". ")[1]
        people_and_dates = [item for item in graph["entities"] if item["quote"] in speculative_clause]
        assert {item["type"] for item in people_and_dates} == {"person", "time_expression"}
        assert all(item["state"] == "none" for item in people_and_dates)
        assert sum(item["type"] == "event" for item in graph["entities"]) == 1
        assert not graph["action_states"]
        assert all(item["evidence"] not in speculative_clause for item in graph["relationships"])
        assert {item["predicate"] for item in graph["relationships"]} == (
            {"assigned_to", "scheduled_for"} if index < 2 else {"performed_by", "occurred_at"})

    names = COMPARISON_REPORTS[UNCERTAIN_EVENT_WORKFLOW]
    comparison = json.loads((tmp_path / names[UNCERTAIN_EVENT_WORKFLOW]).read_text())
    assert comparison["eval_split"] == "validation" and comparison["complete"]
    for arm in ("original", UNCERTAIN_EVENT_VARIANT):
        assert comparison["scores"][arm]["en"]["provider_attempts"] == 8
        assert comparison["scores"][arm]["es"]["provider_attempts"] == 8
        assert comparison["arm_report_sha256"][arm] == sha256((tmp_path / names[arm]).read_bytes()).hexdigest()

    replay_calls = []
    replay = citation_replay.replay

    def capture_replay(notes, report, analyzer, **options):
        replay_calls.append((report["workflow"], analyzer, options))
        return replay(notes, report, analyzer, **options)

    monkeypatch.setattr(citation_replay, "replay", capture_replay)
    replay_args = ["--comparison-dir", str(tmp_path), "--comparison-workflow", UNCERTAIN_EVENT_WORKFLOW,
                   "--corpus", str(_CORPUS), "--stanza-config", "unused", "--stanza-assets", "unused",
                   "--output", str(tmp_path / "direct-uncertain-events-controlled-stanza.json")]
    analyzer = _EmptyAnalyzer()
    citation_replay.main(replay_args, analyzer_factory=lambda *_: analyzer)
    options = {
        "normalize_articles": True, "repair_stitched": False, "trim_scope": True, "trim_punctuation": True,
        "trim_targets": False, "protect_assignment_subject": True, "repair_schedules": True,
        "repair_standalone_schedules": True, "trim_standalone_event_articles": True, "repair_past_occurrences": True,
    }
    assert replay_calls == [("original", analyzer, options), (UNCERTAIN_EVENT_VARIANT, analyzer, options)]
    report = json.loads(Path(replay_args[-1]).read_text())
    assert report["stanza_replay_profile"] == "standing-temporal-v2"
    assert report["stanza_assets"] == analyzer.metadata
    assert report["additional_provider_attempts"] == 0 and len(requests) == 32
    assert {lang: sum(counts.values()) for lang, counts in report["paired_normalized_exact_graphs"].items()} == {
        "all": 16, "en": 8, "es": 8}
    for arm in ("original", UNCERTAIN_EVENT_VARIANT):
        for case in report["arms"][arm]["cases"]:
            counts = case["normalized_graph_counts"]
            assert counts["proposed_entities"] == counts["matched_entities"] == 1
            assert counts["proposed_edges"] == counts["proposed_event_states"] == 0


@pytest.mark.parametrize(("workflow", "limit", "message"), [
    ("one-call", [], "requires its dedicated frozen validation corpus"),
    (UNCERTAIN_EVENT_WORKFLOW, ["--limit", "1"], "requires the full selected split"),
])
def test_uncertain_event_validation_rejects_wrong_workflow_and_partial_splits(tmp_path, capsys, workflow, limit, message):
    def reject_dispatch(**_):
        pytest.fail("invalid options reached transport")

    with pytest.raises(SystemExit, match="2"):
        main([*_live_args(tmp_path, workflow), *limit], sdk_factory=reject_dispatch,
             credential_resolver=lambda: "test-key")
    assert message in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
