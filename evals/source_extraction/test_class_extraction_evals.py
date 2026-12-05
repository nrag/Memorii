"""Tests of the class-level extraction evaluation."""

import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import run_class_extraction_evals as runner

from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaResponsesSdkError,
)


def test_open_class_source_identity_depends_only_on_source_text():
    from open_class_evals import _class_source_id

    text = "Une équipe entretient le phare."
    assert _class_source_id(text) == "source:extraction-eval:" + sha256(text.encode("utf-8")).hexdigest()
    assert _class_source_id(text) != _class_source_id(text + " ")


def test_class_nominal_context_uses_both_source_bound_lanes():
    from open_class_evals import _selected_nominal_context

    from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
    from tests.unit.core.semantic_ingestion.test_nominal_recovery_stage import _fixture

    _, _, _, _, _, existing = _fixture()
    nominal = existing.enrollment
    calls = []
    nominal.capture_pair = lambda **kwargs: calls.append(kwargs) or (object(), object(), existing.bundle)
    nominal.label_language = lambda language: language
    route = BootstrapDetectedSegmentLanguageRoute.model_construct(selected_language="en")
    request = SimpleNamespace(segment=SimpleNamespace(bootstrap_projection=SimpleNamespace(bootstrap_route=route)))
    material = SimpleNamespace(linguistic_request=lambda req, lane: (req, lane))
    result = _selected_nominal_context(nominal=nominal, request=request, material=material)
    assert result.bundle == existing.bundle and result.source_language == "en"
    assert calls == [{"stanza_request": (request, "stanza"), "spacy_request": (request, "spacy")}]
    nominal.capture_pair = lambda **kwargs: None
    assert _selected_nominal_context(nominal=nominal, request=request, material=material) is None


@pytest.mark.parametrize(("status", "expected"), [("selected", "no_candidate"), ("uncertain", "uncertain"),
                                                     ("unsupported", "unsupported")])
def test_open_candidate_uses_source_text_not_gold_language(tmp_path, monkeypatch, status, expected):
    from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal

    notes, digest = runner.load_labeled_notes(default_labels=runner.LABELS, default_sha256=runner.LABELS_SHA256)
    note = notes[0].model_copy(update={"language": "not-the-detected-language"})
    monkeypatch.setattr(runner, "load_labeled_notes", lambda **kwargs: ([note], digest))
    inputs = []

    class Extractor:
        def extract_detected(self, *, text, detector):
            inputs.append(text)
            decision = SimpleNamespace(status=status, language="en" if status == "selected" else None,
                                       source_digest=sha256(text.encode()).hexdigest(), model_fingerprint="a" * 64,
                                       candidates=())
            candidate = SimpleNamespace(proposal=ProviderSemanticProposal(mentions=(), facts=(), abstained=True),
                                        diagnostics=()) if status == "selected" else None
            return SimpleNamespace(decision=decision, candidate=candidate)

    report = runner.evaluate_open_candidates(assets=tmp_path, output=tmp_path / "report.json", limit=None,
                                             detector=object(), extractor=Extractor())
    assert "".join(inputs) == note.text
    assert report["cases"][0]["origin"] == expected
    assert report["cases"][0]["language"] == "not-the-detected-language"
    assert report["live_provider_calls"] == 0 and not report["writer_attached"]


@pytest.mark.parametrize(
    ("case_id", "source", "subject", "owner", "anchor", "supported"),
    [
        ("direct-project-owner-en", "The owner of the Saffron Quay project is Tessa Park",
         "Saffron Quay", "Tessa Park", "owner", True),
        ("negated-ownership-en", "Hugo Bell does not own the Violet Gate project, despite being proposed for the role",
         "Violet Gate", "Hugo Bell", "own", False),
    ],
)
def test_class_live_applies_independent_qualification(
    tmp_path, monkeypatch, case_id, source, subject, owner, anchor, supported,
):
    lines = runner.LABELS.read_bytes().splitlines()
    chosen = next(line for line in lines if json.loads(line)["id"] == case_id)
    corpus = b"\n".join([chosen, *(line for line in lines if line != chosen)]) + b"\n"
    labels = tmp_path / "labels.jsonl"
    labels.write_bytes(corpus)
    monkeypatch.setattr(runner, "LABELS", labels)
    monkeypatch.setattr(runner, "LABELS_SHA256", sha256(corpus).hexdigest())
    response = json.dumps({"abstained": False, "candidates": [{
        "predicate_id": "project_owner", "assertion_quote": source, "subject_quote": subject,
        "predicate_anchor_quote": anchor, "value_quote": owner,
    }]})
    sdk = ModuleType("openai")
    sdk.OpenAIError = LunaResponsesSdkError
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="completed", model=kwargs["model"], output=[], output_text=response)

    sdk.OpenAI = lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "openai", sdk)

    def from_manifest(*, adapter, **kwargs):
        def recover(request):
            if not supported:
                return None
            proposal, error = adapter.assess_response(request=request, response_text=response)
            assert error is None and proposal is not None
            return SimpleNamespace(proposal=proposal, analyzer_manifest_digest="a" * 64, syntax=(), source_offset=0)

        return SimpleNamespace(recover=recover, analyzer_manifest_digest="a" * 64, supported_languages=("en",))

    monkeypatch.setattr(runner.StanzaProjectAssertionRecovery, "from_manifest", from_manifest)
    report = runner.evaluate(
        mode="live", assets=tmp_path, output=tmp_path / "report.json", limit=1, key="test", model="gpt-5.4-nano",
    )
    case, = report["cases"]
    assert report["live_provider_calls"] == 1
    assert report["model"] == "gpt-5.4-nano" and calls[0]["model"] == "gpt-5.4-nano"
    assert case["origin"] == ("accepted" if supported else "rejected")
    assert len(case["proposed_edges"]) == int(supported)


def test_class_level_live_evaluation_scores_production_luna_proposal(tmp_path, monkeypatch):
    assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if assets is None:
        pytest.skip("requires pinned Stanza assets")
    calls = []
    source = "The owner of the Saffron Quay project is Tessa Park"

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="completed", model="gpt-6-luna", output=[], output_text=json.dumps({
            "abstained": False, "candidates": [{
                "predicate_id": "project_owner", "assertion_quote": source, "subject_quote": "Saffron Quay",
                "predicate_anchor_quote": "owner", "value_quote": "Tessa Park",
            }],
        }))

    sdk = ModuleType("openai")
    sdk.OpenAIError = LunaResponsesSdkError
    sdk.OpenAI = lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "openai", sdk)
    report = runner.evaluate(
        mode="live", assets=Path(assets), output=tmp_path / "live.json", limit=1, key="controlled-test",
    )
    assert len(calls) == 1
    assert report["live_provider_calls"] == 1 and report["writer_attached"] is False
    assert report["cases"][0]["matched_entities"] == 2
    assert report["cases"][0]["matched_exact_citations"] == 1
    assert report["cases"][0]["origin"] == "accepted"
    assert report["cases"][0]["unscored_literal_edges"] == []
    assert report["summary"]["all"]["unscored_literal_edges"] == 0
