"""Evaluate the production Stanza class on the separate challenge corpus."""

import json
import os
from hashlib import sha256
from pathlib import Path

import pytest

from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
    stanza_only_analysis_from_batch,
)
from stanza_runtime_class_evals import CHALLENGE_SHA256, graph_scores, load_corpus, scored_graph_exact
from test_stanza_labeled_real import _extractor

HERE = Path(__file__).parent
CONFIG = os.environ.get("MEMORII_STANZA_CANDIDATE_CONFIG")
ASSETS = os.environ.get("MEMORII_STANZA_ASSETS")
pytestmark = pytest.mark.skipif(not CONFIG or not ASSETS, reason="selected real Stanza assets are required")
NOTES, DIGEST = load_corpus(HERE / "challenge-v1" / "labels.jsonl")


@pytest.mark.parametrize("note", NOTES, ids=lambda note: note["id"])
def test_direct_stanza_challenge(note):
    assert DIGEST == CHALLENGE_SHA256
    packs = [OpenGraphStanzaPack.model_validate(value) for value in json.loads(Path(CONFIG).read_text())["stanza_packs"]]
    pack = next(item for item in packs if item.language == note["language"])
    text = note["text"]
    batch = _extractor().extract(text=text, language=note["language"])
    analysis = stanza_only_analysis_from_batch(batch=batch, source_text=text, source_start=0,
        source_end=len(text), analyzer_manifest_digest=pack.manifest().contract().manifest_digest)
    candidate = create_stanza_only_candidate(source_id=note["id"], source_digest=sha256(text.encode()).hexdigest(),
        source_text=text, source_start=0, source_end=len(text), language=note["language"],
        selection_digest="a" * 64, origin="stanza", proposal=batch.proposal, stanza_analysis=analysis)
    counts = graph_scores(note, candidate)
    assert scored_graph_exact(counts), {"scores": counts, "proposal": candidate.proposal.model_dump(mode="json")}
