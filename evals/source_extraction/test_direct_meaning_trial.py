"""Direct-class checks without provider calls, prior writes or agent harnesses."""

import json
import socket
import time
from dataclasses import replace
from pathlib import Path

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import NOW, SCOPE, class_under_test, message
from belief_extractor_eval_notes import NOTES
from belief_worlds.local_meaning_reader import (
    LocalMeaningReader,
    ReaderAssets,
    _digest,
    _receive,
    _runtime_digest,
    _runtime_files,
    _send,
)
from belief_worlds.meaning_trial import (
    DirectMeaningTrial,
    _maximum_matching,
    _measure,
    _passes,
)
from in_memory_belief_graph import InMemoryBeliefGraph
from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningProbe
from test_belief_aware_extractor import _main
from test_meaning_probe import _payload, _run_probe


def _trial(messages, infer):
    return DirectMeaningTrial(infer, "e" * 64, DirectMeaningTrial.digest(messages), lambda: True,
                              time.monotonic() + 300)


def test_full_direct_sequence_freezes_before_oracle(monkeypatch, tmp_path):
    from direct_meaning_report import save_trial_summary
    bundle, release = runner.load_vineyard(runner.BUNDLE_ROOT)
    inputs = tuple(item.message for item in (*bundle.deliveries, release))
    settings = runner.RunSettings("controlled", "controlled", None, None)
    baseline = runner._vineyard_extraction_report(runner.BUNDLE_ROOT, settings, None)
    finished = []
    read = Path.read_bytes
    extract = MeaningProbe.extract

    def observe(self, extractor, source, graph):
        result = extract(self, extractor, source, graph)
        finished.append(source)
        return result

    def check_late(path):
        if path.name in {"vineyard_expected_graph.json", "vineyard_graph_expectations.json",
                         "vineyard_reconstruction_expectations.json", "vineyard_extraction_labels.json"}:
            assert tuple(finished) == inputs
        return read(path)

    def refuse(*args, **kwargs):
        pytest.fail("Direct isolation invoked a consumer")

    def invalid(rendered, deadline):
        return "{}"

    monkeypatch.setattr(MeaningProbe, "extract", observe)
    monkeypatch.setattr(Path, "read_bytes", check_late)
    monkeypatch.setattr(runner._Execution, "run", refuse)
    monkeypatch.setattr(runner._Execution, "fork", refuse)
    trial = _trial(inputs, invalid)
    report = runner._vineyard_extraction_report(runner.BUNDLE_ROOT, settings, None, trial=trial)
    assert tuple(finished) == inputs and len(inputs) == 27
    for key in ("reviewed_score", "counts", "score", "identity"):
        assert baseline[key] == report[key]
    comparison = report["meaning_trial"]
    assert comparison["messages"] == len(inputs)
    assert comparison["baseline"] == comparison["names_only"]
    assert comparison["blind_only"]["relationships"]["expected"] == baseline["reviewed_score"]["relationships"]["expected"]
    assert comparison["blind_only"]["typed_predictions"] == 0
    assert not comparison["names_screen"] and not comparison["blind_screen"]
    assert comparison["blind_available"] == comparison["comparison_attempted"] == 0
    assert all(item["reason"] for item in comparison["cases"])
    destination = tmp_path / "review.json"
    save_trial_summary(destination, report)
    encoded = destination.read_text()
    saved = json.loads(encoded)
    assert saved["meaning_trial"] == comparison
    assert saved["phase_counts"] == {"opening": 25, "question": 1, "signed_release": 1}
    assert "cases" not in saved and "cases" not in saved["reviewed_score"]
    assert "checks" not in saved["score"]
    assert not any(key in encoded for key in ('"quote":', '"actor_id":', '"evidence":', '"source_id":'))
    with pytest.raises(ValueError, match="direct meaning"):
        save_trial_summary(destination, baseline)
    assert json.loads(destination.read_text()) == saved
    assert all(item.text not in encoded and item.source_id not in encoded for item in inputs)


@pytest.mark.parametrize("note", NOTES, ids=lambda item: item.language)
def test_probe_on_off_parity_and_no_authority_transfer(note):
    source = message(note)
    actual, journal = class_under_test(note, _main(note))
    control, reference_journal = class_under_test(note, _main(note))
    received = []

    def infer(rendered, deadline):
        received.append(rendered)
        if len(received) == 1:
            return json.dumps(_payload(note))
        raise TimeoutError

    trial = _trial([source], infer)
    probe = trial.prepare((source,))
    actual._capture = probe.capture
    graph = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW)
    reference = control.extract(source, graph)
    original, review = probe.extract(actual, source, graph)
    assert original.model_copy(update={"read_context": reference.read_context}) == reference
    assert original.read_context.status == reference.read_context.status
    assert original.read_context.snapshot.expires_at == reference.read_context.snapshot.expires_at
    assert sum(event[0] == "sdk" for event in journal.events) == sum(
        event[0] == "sdk" for event in reference_journal.events) == 1
    assert review.blind_available and not review.comparison_available
    assert review.reason == "comparison_timeout"
    assert len(received) == 2
    assert source.text in received[0].user and source.actor_id not in received[0].user
    assert review.blind_only.relationships[0].qualification == "unverified"
    assert review.blind_only.relationships[0].evidence[0].stance == "contextual"
    with pytest.raises(ValueError, match="cohort"):
        trial.prepare((source.model_copy(update={"source_class": "different"}),))


def test_expiry_before_capture_keeps_original_result():
    source = message(NOTES[0])
    grant = replace(_trial([source], lambda *args: pytest.fail("expired")), expires=time.monotonic() - 1)
    probe = grant.prepare((source,))
    extractor, _ = class_under_test(NOTES[0], _main(NOTES[0]))
    extractor._capture = probe.capture
    original, review = probe.extract(extractor, source, InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW))
    assert original.relationships and review.reason == "capture_unavailable" and review.candidate_digest is None


def test_matching_respects_duplicates_and_denominators(monkeypatch):
    assert _maximum_matching([{0, 1}, {0}, {0}]) == 2
    assert _maximum_matching([set(), {1}, {1}]) == 1
    result, _, _, _ = _run_probe(monkeypatch)
    source = message(NOTES[0])

    def span(item):
        return {"text": item.quote, "start": item.start, "end": item.end}

    entities = [{"id": i, "mention": span(e.span), "type": e.proposed_type} for i, e in enumerate(result.entities)]
    edge = result.relationships[0]
    correct = {"subject_id": 0, "object_id": 1, "predicate": edge.predicate, "evidence": span(edge.span)}
    label = {"id": "x", "text_sha256": source.digest,
             "expected": {"entities": entities, "relationships": [correct, correct]}}
    duplicated = result.model_copy(update={"entities": result.entities * 2, "relationships": (edge, edge)})
    measured = _measure({"messages": [label]}, {"x": source}, {"x": duplicated})
    assert measured["typed_predictions"] == measured["typed_matches"] == 2
    assert measured["directed_predictions"] == measured["directed_matches"] == 1
    assert measured["directed_precision"] == 1
    assert not _passes(measured, measured, blind=False)
    assert not _passes(measured, measured, blind=True)
    empty = result.model_copy(update={"relationships": ()})
    low = _measure({"messages": [label]}, {"x": source}, {"x": empty})
    assert low["directed_precision"] is None
    assert _passes(low, measured, blind=False) and _passes(low, measured, blind=True)
    assert not _passes(low, {**measured, "typed_precision": 0.5}, blind=True)
    assert not _passes(low, {**measured, "directed_precision": 0.5}, blind=False)


def test_assets_are_required_before_any_live_key(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "_live_key", lambda: pytest.fail("premature credentials"))
    settings = runner.RunSettings("live", "local-control", None, None)
    assets = ReaderAssets(tmp_path, tmp_path, tmp_path, "0" * 64, "0" * 64)
    with pytest.raises(ValueError, match="control report"):
        runner.run_direct_meaning_trial(runner.BUNDLE_ROOT, settings, assets, "d" * 64)
    with pytest.raises(FileNotFoundError):
        LocalMeaningReader(assets)


def test_inactive_worker_and_asset_mutation(tmp_path):
    library = tmp_path / "llama_cpp"
    library.mkdir()
    runtime = library / "__init__.py"
    runtime.write_text("raise AssertionError")
    model = tmp_path / "model"
    model.write_bytes(b"one")
    assets = ReaderAssets(model, tmp_path, tmp_path, _digest(model), _runtime_digest(tmp_path, _runtime_files(tmp_path)))
    with LocalMeaningReader(assets) as local:
        assert local.current() and local._process is None
        model.write_bytes(b"different")
        assert not local.current()
    with pytest.raises(ValueError):
        LocalMeaningReader(assets)


def test_local_protocol_limits_and_deadline():
    left, right = socket.socketpair()
    with left, right:
        with pytest.raises(TimeoutError):
            _receive(left, time.monotonic() - 1)
        with pytest.raises(ValueError):
            _send(left, {"payload": "x" * 1_048_576})

def test_contrast_gate_keeps_every_missing_receipt_in_its_language(monkeypatch):
    from typing import get_args

    from score_meaning_contrasts import (
        ContrastPair,
        ContrastTarget,
        Family,
        assess_contrasts,
    )

    _, good, _, _ = _run_probe(monkeypatch)
    member = good.decisions[0].member_id
    bad = replace(good, decisions=(replace(good.decisions[0], outcome="conflict"),))
    pairs, reviews = [], {}
    for language in ("en", "es"):
        for family in get_args(Family):
            for index in range(4):
                prefix = f"{language}-{family}-{index}"
                yes = ContrastTarget(prefix + "+", member, good.source.digest)
                no = ContrastTarget(prefix + "-", member, good.source.digest)
                pairs.append(ContrastPair(language, family, yes, no))
                if index != 3:
                    reviews[yes.case] = good
                reviews[no.case] = bad

    def score():
        return assess_contrasts(pairs, reviews, fingerprint=good.fingerprint)

    assert all(row["passed"] and row["positive"]["unavailable"] == 6 for row in score().values())
    reviews[pairs[-1].negative.case] = good
    assert not score()["es"]["passed"] and score()["en"]["passed"]
    reviews.pop(pairs[0].positive.case)
    assert not score()["en"]["passed"]
    with pytest.raises(ValueError, match="Mismatched"):
        assess_contrasts(pairs, reviews, fingerprint="another runtime")
    with pytest.raises(ValueError, match="Invalid"):
        assess_contrasts(pairs + pairs, reviews, fingerprint=good.fingerprint)


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("polarity", "negative", "scope_or_modifier_mismatch"),
    ("modality", "questioned", "scope_or_modifier_mismatch"),
    ("basis", "attributed", "scope_or_modifier_mismatch"),
    ("assertion", {"quote": NOTES[0].lead[:-1], "context": ""}, "citation_difference"),
])
def test_near_match_cannot_rename_a_fact(monkeypatch, field, value, reason):
    def change(payload):
        payload["statements"][0][field] = value

    original, review, _, _ = _run_probe(monkeypatch, modifier=change)
    assert review.names_only.relationships == original.relationships
    assert any(item.reason == reason for item in review.decisions)


def test_keyed_members_cannot_be_renamed_on_an_incomplete_read(monkeypatch):
    original_capture = MeaningProbe.capture

    def no_unkeyed_members(self, source, candidate, diagnostics, unkeyed):
        original_capture(self, source, candidate, diagnostics, frozenset())

    monkeypatch.setattr(MeaningProbe, "capture", no_unkeyed_members)
    original, review, _, _ = _run_probe(monkeypatch)
    assert review.names_only.entities == original.entities
    assert any(d.outcome == "aligned_for_review" and d.reading_kind == "mention" for d in review.decisions)


def test_timeout_stops_offline_worker(monkeypatch):
    import threading
    from types import SimpleNamespace

    local = LocalMeaningReader.__new__(LocalMeaningReader)
    local._lock = threading.Lock()
    local._connection, peer = socket.socketpair()
    local._process = None
    local._closed = False
    local.times, local.failures = [], []
    monkeypatch.setattr(local, "current", lambda: True)
    rendered = SimpleNamespace(prompt_ref="source_meaning_read:v1", system="", user="",
                               expected_output_schema={}, model_defaults=SimpleNamespace(max_tokens=1))
    with peer, local, pytest.raises(TimeoutError):
        local(rendered, time.monotonic() + 0.02)
    assert local.failures == ["timeout"] and local._connection is None

@pytest.mark.parametrize("note", NOTES, ids=lambda item: item.language)
def test_empty_pack_and_new_names_need_no_authority_or_domain_map(monkeypatch, note):
    import belief_extractor_eval_fixture as fixture
    from memorii.core.semantic_ingestion.belief_entity_contracts import (
        QualificationPack,
    )

    raw = _main(note)
    raw["entities"][0]["type"] = "unseen-α"
    raw["entities"][1]["type"] = "unseen-β"
    raw["relationships"][0]["predicate"] = "unseen-γ"
    monkeypatch.setattr(fixture, "rule_pack", lambda language: QualificationPack())
    extractor, _ = fixture.class_under_test(note, raw)
    payload = _payload(note)
    payload["mentions"][0]["name"] = "revised-α"
    payload["mentions"][1]["name"] = "revised-β"
    payload["statements"][0]["name"] = "revised-γ"
    seen = []

    def infer(rendered, deadline):
        seen.append(rendered.user)
        if len(seen) == 1:
            return json.dumps(payload)
        pairs = json.loads(rendered.user.split("Local pairs\n", 1)[1])
        return json.dumps({"comparisons": [
            {"ordinal": p["ordinal"], "source_support": "yes", "producer_implies": "yes", "reading_implies": "yes",
             "reverse_support": "inapplicable" if p["kind"] == "mention" else "no", "roles": []} for p in pairs
        ]})

    source = message(note)
    probe = _trial([source], infer).prepare((source,))
    extractor._capture = probe.capture
    original, review = probe.extract(extractor, source, InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW))
    assert len(seen) == 2 and "unseen-" not in seen[0] and "revised-" not in seen[0]
    assert all(value not in seen[1] for value in (source.source_id, source.actor_id, source.scope, source.digest))
    assert [e.proposed_type for e in original.entities] == ["unseen-α", "unseen-β"]
    assert [e.proposed_type for e in review.names_only.entities] == ["revised-α", "revised-β"]
    before, = original.relationships
    after, = review.names_only.relationships
    assert after.predicate == "revised-γ"
    assert after.model_copy(update={"predicate": before.predicate}) == before
    assert before.qualification == "unverified" and after.disposition == "review"


def test_literal_pair_requires_exact_kind_and_value():
    from memorii.core.semantic_ingestion.belief_entity_meaning import _pair_reading
    from memorii.core.semantic_ingestion.belief_entity_meaning_contracts import (
        parse_read,
        validate_read,
    )
    from memorii.core.semantic_ingestion.contracts import (
        ProviderFact,
        ProviderLiteralObject,
        ProviderMention,
        ProviderSemanticProposal,
    )
    from memorii.core.semantic_ingestion.stanza_only_candidate import (
        create_stanza_only_candidate,
    )

    note = NOTES[0]
    source = message(note, note.schedule)
    day = "2027-05-19"
    proposed = ProviderSemanticProposal(
        abstained=False,
        mentions=(ProviderMention(local_id="x", mention_quote=note.event, mention_context_quote=source.text),),
        facts=(ProviderFact(local_id="edge", subject_entity_ref="x", predicate_id="time binding",
                            assertion_quote=source.text, predicate_anchor_quote=note.schedule_anchor,
                            object=ProviderLiteralObject(canonical_value=day, literal_type="date"),
                            polarity="positive", commitment="asserted"),),
    )
    candidate = create_stanza_only_candidate(
        source_id=source.source_id, source_digest=source.digest, source_text=source.text, source_start=0,
        source_end=len(source.text), language=note.language, selection_digest="1" * 64, origin="luna",
        proposal=proposed,
    )

    def anchor(value):
        return {"quote": value, "context": ""}

    payload = _payload(note)
    payload["mentions"] = [{"name": None, "definition": None, "anchor": anchor(note.event)}]
    fact = payload["statements"][0]
    fact.update(assertion=anchor(source.text), cue=anchor(note.schedule_anchor), object_mention=None,
                name="scheduled", definition="scheduled for that day",
                object_literal={"kind": "date", "value": day, "anchor": anchor(day)})
    for kind, expected in (("date", 1), ("label", 0)):
        fact["object_literal"]["kind"] = kind
        reading = parse_read(json.dumps(payload))
        validate_read(source.text, reading)
        pairs, _ = _pair_reading(source.text, candidate, (), reading)
        assert len(pairs) == expected
        if pairs:
            assert pairs[0].pair.literal_kind == "date" and pairs[0].pair.operands[-1].quote == day


def test_nested_unknown_fields_and_duplicate_comparison_keys_are_rejected():
    from memorii.core.semantic_ingestion.belief_entity_meaning_contracts import (
        parse_comparisons,
        parse_read,
    )

    payload = _payload(NOTES[0])
    payload["mentions"][0]["anchor"]["grant"] = True
    with pytest.raises(ValueError):
        parse_read(json.dumps(payload))
    with pytest.raises(ValueError, match="duplicate"):
        parse_comparisons('{"comparisons":[{"ordinal":0,"ordinal":0}]}')

@pytest.mark.parametrize("note", NOTES, ids=lambda item: item.language)
@pytest.mark.parametrize("finish", [119, 120])
def test_direct_review_keeps_one_snapshot_through_slow_read(monkeypatch, note, finish):
    from datetime import timedelta

    from belief_worlds import producer
    from belief_worlds.meaning_trial import run_direct_messages
    from memorii.core.semantic_ingestion import belief_entity_meaning

    elapsed = 0
    monkeypatch.setattr(producer, "clock", lambda: NOW + timedelta(seconds=elapsed))
    monkeypatch.setattr(belief_entity_meaning, "monotonic", lambda: elapsed)
    source = message(note)
    calls = []

    def infer(prompt, deadline):
        nonlocal elapsed
        calls.append(deadline)
        if len(calls) == 1:
            elapsed = 91
            return json.dumps(_payload(note))
        elapsed = finish
        pairs = json.loads(prompt.user.split("Local pairs\n", 1)[1])
        return json.dumps({"comparisons": [
            {"ordinal": pair["ordinal"], "source_support": "yes", "producer_implies": "yes",
             "reading_implies": "yes", "reverse_support": "inapplicable" if pair["kind"] == "mention" else "no",
             "roles": []} for pair in pairs
        ]})

    probe = _trial([source], infer).prepare((source,))
    session = producer.make_session([source], scope=SCOPE, language=note.language, correction_actors=(),
                                    backend="controlled", model="controlled", probe=probe)
    results, reviews = run_direct_messages({"note": source}, session, SCOPE, probe=probe)
    review = reviews["note"]
    assert review.blind_available, review.reason
    assert calls == [120, 120]
    assert review.comparison_available is (finish < 120)
    assert review.reason == (None if finish < 120 else "comparison_timeout")
    assert results["note"].read_context.snapshot.expires_at > NOW + timedelta(seconds=120)

def test_in_memory_snapshot_durations_still_enforce_expiry_and_scope():
    from datetime import timedelta

    now = NOW
    for seconds in (-1, 0):
        with pytest.raises(ValueError, match="positive duration"):
            InMemoryBeliefGraph(scope=SCOPE, clock=lambda: now, snapshot_lifetime=timedelta(seconds=seconds))

    graph = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: now)
    assert graph.open_snapshot(scope=SCOPE, as_of=NOW).expires_at == NOW + timedelta(minutes=1)
    lifetime = timedelta(minutes=3)
    graph = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: now, snapshot_lifetime=lifetime)
    with pytest.raises(OSError, match="cut_unavailable"):
        graph.open_snapshot(scope="other", as_of=NOW)
    first = graph.open_snapshot(scope=SCOPE, as_of=NOW)
    current = graph.open_snapshot(scope=SCOPE, as_of=NOW)
    with pytest.raises(OSError, match="snapshot_unavailable"):
        graph.resolve_entities(snapshot=first, keys=())
    now += lifetime - timedelta(microseconds=1)
    assert graph.read_propositions(snapshot=current, keys=()).token == current.token
    now += timedelta(microseconds=1)
    with pytest.raises(OSError, match="snapshot_unavailable"):
        graph.read_propositions(snapshot=current, keys=())
    with pytest.raises(OSError, match="snapshot_unavailable"):
        graph.resolve_entities(snapshot=current, keys=())


def test_replaced_graph_snapshot_discards_reading_during_comparison(monkeypatch):
    graph = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW)

    def supersede(pair, output):
        graph.open_snapshot(scope=SCOPE, as_of=NOW)

    original, review, _, _ = _run_probe(monkeypatch, graph=graph, comparison=supersede)
    assert original.relationships and review.reason == "snapshot_unavailable"
    assert review.reading is None and review.candidate_digest is None
    assert review.blind_only is None and review.names_only is None
