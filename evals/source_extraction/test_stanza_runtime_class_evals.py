"""The class evaluator scores source labels, direction, and citations honestly."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import pytest

from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState,
    ProviderEntityObject,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
)
from stanza_runtime_class_evals import (
    CHALLENGE_SHA256, CORPUS_SHA256, ClassJournal, controlled_failure,
    graph_scores, load_corpus, scored_graph_exact,
)


def test_class_runner_accepts_only_unchanged_versioned_corpora(tmp_path):
    folder = Path(__file__).parent
    original, original_digest = load_corpus(folder / "labels.jsonl")
    challenge_path = folder / "challenge-v1" / "labels.jsonl"
    challenge, challenge_digest = load_corpus(challenge_path)
    assert (len(original), original_digest) == (50, CORPUS_SHA256)
    assert (len(challenge), challenge_digest) == (16, CHALLENGE_SHA256)
    assert not ({note["id"] for note in original} & {note["id"] for note in challenge})
    subprocess.run([sys.executable, str(folder / "challenge-v1" / "materialize.py"), "--check"], check=True)
    altered = tmp_path / "altered.jsonl"
    altered.write_bytes(challenge_path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="known version"):
        load_corpus(altered)


def test_graph_scores_exact_direction_label_and_citation():
    text = "Mira curates Orion."
    proposal = ProviderSemanticProposal(
        mentions=(ProviderMention(local_id="m", mention_quote="Mira", mention_context_quote=text,
                                  proposed_type="person"),
                  ProviderMention(local_id="o", mention_quote="Orion", mention_context_quote=text,
                                  proposed_type="collection")),
        facts=(ProviderFact(local_id="f", predicate_id="curates", subject_entity_ref="m",
                            object=ProviderEntityObject(entity_ref="o"), assertion_quote=text,
                            predicate_anchor_quote="curates", polarity="positive", commitment="asserted"),),
        abstained=False,
    )
    candidate = create_stanza_only_candidate(source_id="source:1", source_digest=sha256(text.encode()).hexdigest(),
        source_text=text, source_start=0, source_end=len(text), language="en", selection_digest="a" * 64,
        origin="luna", proposal=proposal)
    note = {"expected": {"entities": [
        {"id": "m", "type": "person", "mention": {"start": 0, "end": 4}},
        {"id": "o", "type": "collection", "mention": {"start": 13, "end": 18}}],
        "relationships": [{"predicate": "curates", "subject_id": "m", "object_id": "o",
                           "evidence": {"start": 0, "end": len(text)}}]}}
    assert graph_scores(note, candidate)["matched_exact_citations"] == 1
    assert graph_scores(note, candidate)["matched_directed_endpoints"] == 1
    assert scored_graph_exact(graph_scores(note, candidate))
    note["expected"]["relationships"][0]["predicate"] = "maintains"
    assert graph_scores(note, candidate)["matched_directed_edges"] == 0
    assert graph_scores(note, candidate)["matched_directed_endpoints"] == 1
    note["expected"]["relationships"][0]["predicate"] = "curates"
    note["expected"]["relationships"][0]["evidence"]["end"] -= 1
    scores = graph_scores(note, candidate)
    assert scores["matched_directed_edges"] == 1
    assert scores["matched_exact_citations"] == 0
    assert scores["matched_covering_citations"] == 1
    assert not scored_graph_exact(scores)
    note["expected"]["relationships"][0]["evidence"]["end"] += 1
    note["expected"]["relationships"][0]["polarity"] = "negative"
    assert graph_scores(note, candidate)["matched_directed_edges"] == 0
    note["expected"]["relationships"][0]["polarity"] = "positive"
    note["expected"]["relationships"][0]["subject_id"] = "o"
    note["expected"]["relationships"][0]["object_id"] = "m"
    assert graph_scores(note, candidate)["matched_directed_edges"] == 0
    assert graph_scores(note, candidate)["matched_covering_citations"] == 0
    assert graph_scores(note, candidate)["matched_directed_endpoints"] == 0


def test_controlled_failure_respects_permit():
    journal = ClassJournal()
    assert controlled_failure(None, source_text="x", permit=lambda: True).outcome == "retryable_failure"
    assert controlled_failure(None, source_text="x", permit=lambda: False).outcome == "denied"
    assert journal.read() == (True, None)


def test_unscored_literal_and_untyped_mention_cannot_pass_as_exact():
    text = "Mira noted 42."
    proposal = ProviderSemanticProposal(
        mentions=(ProviderMention(local_id="m", mention_quote="Mira", mention_context_quote=text),),
        facts=(ProviderFact(local_id="f", predicate_id="noted", subject_entity_ref="m",
                            object=ProviderLiteralObject(literal_type="number", canonical_value="42"),
                            assertion_quote=text, predicate_anchor_quote="noted", polarity="positive",
                            commitment="asserted"),),
        abstained=False,
    )
    candidate = create_stanza_only_candidate(source_id="source:literal", source_digest=sha256(text.encode()).hexdigest(),
        source_text=text, source_start=0, source_end=len(text), language="en", selection_digest="a" * 64,
        origin="luna", proposal=proposal)
    scores = graph_scores({"expected": {"entities": [], "relationships": []}}, candidate)
    assert scores["unscored_members"] == 2
    assert not scored_graph_exact(scores)


def test_event_state_score_requires_the_correct_source_span_and_state():
    text = "Mira will file the note."
    proposal = ProviderSemanticProposal(
        mentions=(ProviderMention(local_id="e", mention_quote="file the note", mention_context_quote=text,
                                  proposed_type="event"),),
        action_states=(ProviderActionState(local_id="a", logical_action_local_id="e", action_anchor_quote="file the note",
                        role_bindings=(), state_id="planned", state_anchor_quote="will", assertion_quote=text),),
        abstained=False,
    )
    candidate = create_stanza_only_candidate(source_id="source:state", source_digest=sha256(text.encode()).hexdigest(),
        source_text=text, source_start=0, source_end=len(text), language="en", selection_digest="a" * 64,
        origin="luna", proposal=proposal)
    note = {"expected": {"entities": [{"id": "e", "type": "event", "state": "planned",
                                       "mention": {"start": 10, "end": 23}}], "relationships": []}}
    assert graph_scores(note, candidate)["matched_event_states"] == 1
    assert scored_graph_exact(graph_scores(note, candidate))
    note["expected"]["entities"][0]["state"] = "completed"
    assert graph_scores(note, candidate)["matched_event_states"] == 0
    assert not scored_graph_exact(graph_scores(note, candidate))
