"""Adjudicate the actual direct replay and intentional report corruptions."""

import json
import os
from copy import deepcopy
from pathlib import Path

import pytest
from belief_worlds.incident_scoring import IncidentExpectations, score_incident
from belief_worlds.vineyard import load_vineyard
from run_belief_world_evals import BUNDLE_ROOT, RunSettings, _vineyard_report


@pytest.fixture(scope="module")
def scored_replay():
    config = os.environ.get("MEMORII_STANZA_CANDIDATE_CONFIG")
    assets = os.environ.get("MEMORII_STANZA_ASSETS")
    if not config or not assets:
        pytest.skip("Pinned native Stanza assets were not supplied")
    report = _vineyard_report(BUNDLE_ROOT, RunSettings("fallback", "controlled", Path(config), Path(assets)), None)
    folder = BUNDLE_ROOT / "world_drafts"
    spec = IncidentExpectations.model_validate_json((folder / "vineyard_graph_expectations.json").read_bytes())
    reference = json.loads((folder / "vineyard_expected_graph.json").read_bytes())
    bundle, release = load_vineyard(BUNDLE_ROOT)
    messages = {item.message.source_id: item.message for item in (*bundle.deliveries, release)}
    return report, spec, reference, messages


def test_incident_requires_admitted_graph_and_grounded_branch_results(scored_replay):
    report, _, _, _ = scored_replay
    result = report["construction"]
    assert result["status"] == "passed"
    assert result["branches"] == {"question": "passed", "signed_release": "passed"}
    assert result["authoritative_readiness"] == "pending"
    assert result["independent_booking"] == {"asset": True, "time": True}
    assert all(result["revisions"].values())
    assert result["forbidden_effects"] == []
    assert report["usage"]["live_provider_attempt_bounds"] == {"lower": 0, "upper": 0}


@pytest.mark.parametrize("corruption", ("unavailable_question", "misread_inspection", "rev1_wrong_basis",
                                        "different_signed_receipt", "unauthorized_cause",
                                        "competing_booking_time", "bad_card", "extra_question_claim", "dangling_forward"))
def test_incorrect_inputs_cannot_inherit_success_from_summary_flags(scored_replay, corruption):
    original, spec, reference, messages = scored_replay
    report = deepcopy(original)
    opening, branches = report["opening"], report["branches"]
    if corruption == "unavailable_question":
        question = branches["question"]
        question["trace"]["outcome"] = "unavailable"
        question["evidence"] = [item for item in question["evidence"] if item["source"]["source_id"] != spec.question_source]
    elif corruption == "misread_inspection":
        inspection, = [item for item in opening["evidence"] if (item.get("statement") or {}).get("kind") == "dry_inspection"]
        inspection["statement"]["effective_at"] = "2025-08-12T10:30:00-07:00"
    elif corruption == "rev1_wrong_basis":
        version, = [item for item in opening["graph"]["history"] if item["predicate"] == "current_booking_revision"]
        version["evidence"][0]["basis"] = "attributed"
    elif corruption == "different_signed_receipt":
        branches["signed_release"]["trace"]["source"]["source_id"] = "different-release"
    elif corruption == "competing_booking_time":
        for state in (opening, *branches.values()):
            booking, = [item for item in state["graph"]["propositions"] if item["predicate"] == "booking_delivery_time"]
            conflicting = {**booking, "version_id": "competing-time",
                           "object": {"kind": "datetime", "value": "2025-08-16T15:00:00-07:00"}}
            state["graph"]["propositions"].append(conflicting)
    elif corruption == "bad_card":
        for state in (opening, *branches.values()):
            card, = [item for item in state["graph"]["propositions"] if item["predicate"] == "replacement_latch_card"]
            card.update(scope="another-scope", evidence=[], polarity="negative")
    elif corruption == "extra_question_claim":
        question = branches["question"]
        item, = [item for item in question["evidence"] if (item.get("statement") or {}).get("kind") == "release_question"]
        invented = deepcopy(item)
        invented["occurrence_id"] = "extra-question-claim"
        invented["statement"]["modality"] = "asserted"
        question["evidence"].append(invented)
    elif corruption == "dangling_forward":
        opening["forwarded"][0]["original_evidence"] = ["dangling-original"]
        opening["forwarded"][0]["forwarding_origin"]["occurrence_id"] = "other-occurrence"
        for state in branches.values():
            state["forwarded"] = deepcopy(opening["forwarded"])
    else:
        fake = deepcopy(opening["graph"]["propositions"][0])
        fake["predicate"] = "hose_seep_confirmed"
        opening["graph"]["propositions"].append(fake)

    result = score_incident(spec, reference, messages, opening, branches, report["comparison"], canonical_inputs=True)
    assert result["status"] == "incomplete"
