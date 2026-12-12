"""Exercise the complete direct-class Vineyard composition under controlled transport."""

import json
from pathlib import Path

import pytest
from belief_worlds.catalog import Delivery
from belief_worlds.replay import ReplayRun
from belief_worlds.reviewed_extraction_scoring import score_reviewed_extraction
from belief_worlds.vineyard import load_vineyard
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import (
    BeliefAwareEntityExtractor,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_contract
from run_belief_world_evals import (
    BUNDLE_ROOT,
    DEFAULT_MODEL,
    RunSettings,
    _Execution,
    _vineyard_report,
    main,
)


def test_reconstruction_reads_real_source_evidence_and_forks_the_learned_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    read_bytes = Path.read_bytes
    fork = _Execution.fork
    completed_branches: list[str] = []

    def record_completed_branch(self: _Execution, opening: ReplayRun, delivery: Delivery) -> ReplayRun:
        result = fork(self, opening, delivery)
        completed_branches.append(delivery.message.source_id)
        return result

    def read_after_replay(path: Path) -> bytes:
        if path.name in {"vineyard_expected_graph.json", "vineyard_graph_expectations.json",
                         "vineyard_reconstruction_expectations.json"}:
            assert len(completed_branches) == 2
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read_after_replay)
    monkeypatch.setattr(_Execution, "fork", record_completed_branch)
    report = _vineyard_report(BUNDLE_ROOT, RunSettings("controlled", DEFAULT_MODEL, None, None), None)
    opening = report["opening"]
    branches = report["branches"]
    incident = report["construction"]

    assert report["identity"]["luna_prompt_registration_sha256"] == luna_graph_contract().registration_digest
    assert report["usage"]["live_provider_attempt_bounds"] == {"lower": 0, "upper": 0}
    assert report["usage"]["executed_source_stages"] == 27
    assert opening["cursor"] == 25
    assert any(item.get("business_statement") is not None for item in opening["evidence"])
    assert len(incident["evidence"]) == 20
    assert all(result["status"] == "matched" for result in incident["evidence"].values())
    assert incident["branches"] == {"question": "passed", "signed_release": "passed"}
    assert incident["readiness_by_branch"] == {"question": "pending", "signed_release": "cleared"}
    assert branches["question"]["graph"] == opening["graph"]
    assert branches["signed_release"]["graph"] != opening["graph"]
    assert all(branch["prefix_sha256"] == opening["prefix_sha256"] for branch in branches.values())
    reconstruction = report["reconstruction"]
    assert len(reconstruction["rows"]) == 89
    assert reconstruction["branches"] == {"question": "passed", "signed_release": "passed"}
    # The control uses no native assets. The gate must not hide missing
    # staffing proofs by giving a source-evidence-only graph a passing grade.
    assert not reconstruction["passed"]
    assert "required_effects" in reconstruction["violations"]
    assert reconstruction["effects"]["staff"] == reconstruction["effects"]["seasonal"] == "missing"
    finances = reconstruction["unknown_controls"][0]
    assert finances["verdict"] == "incomplete"
    assert finances["missing"] == ["staff", "seasonal"] and not finances["accepted"]



def test_vineyard_isolation_scores_the_extractor_without_the_replay_consumer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    def unexpected_replay(*args: object, **kwargs: object) -> None:
        pytest.fail("Extraction-only invoked the graph consumer")

    extract = BeliefAwareEntityExtractor.extract
    read = Path.read_bytes
    completed = []

    def observe_extraction(self, source, graph):
        result = extract(self, source, graph)
        completed.append(source.source_id)
        return result

    def read_labels_after_extraction(path: Path) -> bytes:
        if path.name in {"vineyard_expected_graph.json", "vineyard_graph_expectations.json",
                         "vineyard_reconstruction_expectations.json", "vineyard_extraction_labels.json"}:
            assert len(completed) == 27
        return read(path)

    monkeypatch.setattr(BeliefAwareEntityExtractor, "extract", observe_extraction)
    monkeypatch.setattr(Path, "read_bytes", read_labels_after_extraction)
    monkeypatch.setattr(_Execution, "run", unexpected_replay)
    monkeypatch.setattr(_Execution, "fork", unexpected_replay)
    output = tmp_path / "isolated.json"
    assert main(["--world", "vineyard", "--extract-only", "--output", str(output)]) == 0
    report = json.loads(output.read_bytes())
    assert report["entrypoint"] == "BeliefAwareEntityExtractor.extract"
    assert report["prior"] == "empty_in_memory"
    assert report["score"]["expected"] == report["score"]["matched"] == 69
    assert report["counts"]["live_provider_attempt_bounds"] == {"lower": 0, "upper": 0}
    assert [item["phase"] for item in report["cases"]] == ["opening"] * 25 + ["question", "signed_release"]
    assert report["counts"]["entity_proposals"]
    assert report["counts"]["relationship_proposals"]
    labels = json.loads((BUNDLE_ROOT / "world_drafts" / "vineyard_extraction_labels.json").read_bytes())
    reviewed = report["reviewed_score"]
    assert list(reviewed["cases"]) == [row["id"] for row in labels["messages"]]
    assert reviewed["entities"]["expected"] == sum(len(row["expected"]["entities"]) for row in labels["messages"])
    assert reviewed["relationships"]["expected"] == sum(
        len(row["expected"]["relationships"]) for row in labels["messages"]
    )
    assert reviewed["tasks"]["expected"] == sum(len(row.get("tasks", ())) for row in labels["messages"])
    assert reviewed["tasks"]["scoring"] == "unavailable_without_typed_task_proposals"


def test_reviewed_score_accepts_unseen_labels_and_checks_qualification_on_the_exact_citation(tmp_path: Path) -> None:
    output = tmp_path / "isolated.json"
    assert main(["--world", "vineyard", "--extract-only", "--output", str(output)]) == 0
    report = json.loads(output.read_bytes())
    bundle, _ = load_vineyard(BUNDLE_ROOT)
    delivery = next(item for item in bundle.deliveries if item.locator == "original-b22-booking")
    case = next(item for item in report["cases"] if item["delivery"] == delivery.locator)
    result = ExtractionResult.model_validate_json(json.dumps(case["result"]))
    edge = next(item for item in result.relationships if item.qualification == "qualified"
                and isinstance(item.object, EntityReference))
    labels = {"id": delivery.locator, "text_sha256": delivery.message.digest,
              "expected": {"entities": [], "relationships": []}}

    def reviewed_span(span):
        return {"start": span.start, "end": span.end, "text": span.quote}

    entities = []
    for name, ref in (("left", edge.subject), ("right", edge.object)):
        entity = next(item for item in result.entities if item.reference == ref
                      and edge.span.start <= item.span.start < item.span.end <= edge.span.end)
        kind = f"custom_{name}_kind"
        entities.append(entity.model_copy(update={"proposed_type": kind}))
        labels["expected"]["entities"].append({"id": name, "type": kind, "mention": reviewed_span(entity.span)})
    proof = next(item for item in edge.evidence if item.span is not None)
    labels["expected"]["relationships"].append({"subject_id": "left", "object_id": "right",
        "predicate": "custom_relationship", "commitment": edge.modality, "polarity": edge.polarity,
        "evidence": reviewed_span(proof.span)})
    edge = edge.model_copy(update={"predicate": "custom_relationship"})
    wrong_citation = edge.model_copy(update={"evidence": (proof.model_copy(update={"span": None}),)})
    unqualified = edge.model_copy(update={"qualification": "unverified", "disposition": "review"})
    result = result.model_copy(update={"entities": tuple(entities), "relationships": (wrong_citation, unqualified)})
    score = score_reviewed_extraction({"messages": [labels]}, {delivery.locator: delivery.message},
                                       {delivery.locator: result})
    assert score["entities"]["exact_span_and_type"] == 2
    assert score["relationships"]["exact_citation"] == 1
    assert score["relationships"]["exact_citation_and_qualified"] == 0
