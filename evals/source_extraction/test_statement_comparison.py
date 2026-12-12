"""Offline receipt and paired-cohort checks for the statement trial."""

from copy import deepcopy

import pytest
from belief_worlds import statement_comparison as comparison
from belief_worlds.discovery_session import _digest
from memorii.core.semantic_ingestion.belief_entity_discovery import (
    statement_budget,
    statement_ref,
    statement_selection,
)
from test_discovery_metrics import _reports


@pytest.fixture
def reports(monkeypatch):
    identities = {
        name: (character * 64, "e" * 64)
        for name, character in zip(
            ("observe", "indexed", "expanded", "suggested", "events"),
            "abcdf",
            strict=True,
        )
    }
    monkeypatch.setattr(comparison, "prompt_identities", lambda: identities)
    monkeypatch.setattr(comparison, "implementation_digest", lambda: "c" * 64)
    monkeypatch.setattr(comparison, "_COHORT_SIZE", 1)
    base, _ = _reports()
    pins = {
        "arms": identities,
        "base_selection": "1" * 64,
        "thresholds": "strict_discovery:v1",
        "inputs": {},
        "model": "fixture",
        "ordered_sources": "2" * 64,
        "code": "c" * 64,
    }
    base.update(mode="extraction_only", world="vineyard", language="en")
    base["cases"][0]["result"]["source"] = {"message_id": "one", "digest": "9" * 64}
    base["counts"] = {"live_provider_attempt_bounds": {"lower": 1, "upper": 1}}
    base["discovery"]["summary"]["cases"]["one"].update(complete=True, first_losses=[])
    base["discovery"]["traces"] = {
        "one": {
            "complete": True,
            "origin": "luna",
            "attempts": [],
            "source_sha256": "9" * 64,
            "native_hint_calls": 0,
            "suggestion_count": 0,
        }
    }
    output = []
    for number, profile in enumerate(comparison._PROFILES):
        report = deepcopy(base)
        reg, examples = identities[profile]
        report["identity"] = {
            "luna_prompt_registration_sha256": reg,
            "luna_examples_sha256": examples,
        }
        maximum, timeout = statement_budget(profile)
        report["discovery"].update(
            profile=profile,
            run_id=str(number),
            shared=pins,
            shared_sha256=_digest(pins),
            selection_sha256=pins["base_selection"]
            if profile == "observe"
            else statement_selection(pins["base_selection"], profile, reg, examples),
            codec=statement_ref(profile),
            budget={"max_output_tokens": maximum, "timeout_seconds": timeout},
        )
        output.append(report)
    return output


def test_completed_pairs_show_scores_and_strict_rows(reports):
    result = comparison.compare_statements(*reports)
    assert not result["reasons"]
    pair = result["comparisons"]["observe_to_expanded"]
    assert pair["status"] == "conclusive"
    assert pair["denominators"] == {"messages": 1, "entities": 1, "relationships": 2}
    assert pair["per_message"]["one"]["strict_changes"]["relationships"] == {
        "added": [],
        "lost": [],
    }
    assert "required_improvement" in pair["screen_failures"]
    assert result["decision"] == "keep_control"


def test_incomplete_reports_keep_full_scores_and_paired_intersection(reports):
    reports[1]["discovery"]["summary"]["complete"] = False
    result = comparison.compare_statements(*reports)
    assert result["arms"]["expanded"]["reviewed_score"] == reports[1]["reviewed_score"]
    assert result["comparisons"]["observe_to_expanded"]["status"] == "inconclusive"
    assert result["comparisons"]["observe_to_expanded"]["completed_luna"] == ["one"]
    reports[1]["discovery"]["summary"]["cases"]["one"]["complete"] = False
    reports[1]["discovery"]["traces"]["one"]["complete"] = False
    result = comparison.compare_statements(*reports)
    assert result["comparisons"]["observe_to_expanded"]["denominators"]["messages"] == 0


@pytest.mark.parametrize(
    "mutation,reason",
    [
        (lambda r: r[1]["discovery"].update(profile="events"), "profile"),
        (lambda r: r[1]["discovery"]["budget"].update(timeout_seconds=1), "budget"),
        (
            lambda r: r[1]["discovery"].update(run_id=r[0]["discovery"]["run_id"]),
            "run_id",
        ),
        (
            lambda r: r[1]["discovery"].update(selection_sha256="0" * 64),
            "selection_sha256",
        ),
        (
            lambda r: r[1]["identity"].update(luna_examples_sha256="0" * 64),
            "report_identity",
        ),
        (
            lambda r: r[1]["cases"][0]["result"].update(source={"message_id": "other"}),
            "source_identity",
        ),
        (lambda r: r[1]["discovery"]["shared"].update(code="0" * 64), "code"),
        (lambda r: r[1]["discovery"]["traces"].clear(), "cohort"),
        (lambda r: r[1].pop("score"), "missing_or_invalid_evidence"),
    ],
)
def test_rejects_wrong_or_missing_receipts(reports, mutation, reason):
    mutation(reports)
    assert reason in comparison.compare_statements(*reports)["reasons"]


def test_proof_custody_and_failed_independent_evidence(reports):
    for report in reports:
        report["cases"][0]["result"]["relationships"] = [
            {
                "qualification": "qualified",
                "conversation_proof": {
                    "selection_digest": report["discovery"]["selection_sha256"],
                    "issuer": "actor",
                },
            }
        ]
    reports[1]["cases"][0]["result"]["relationships"][0]["conversation_proof"][
        "selection_digest"
    ] = reports[0]["discovery"]["selection_sha256"]
    reports[1]["score"]["passed"] = False
    pair = comparison.compare_statements(*reports)["comparisons"]["observe_to_expanded"]
    assert "independent_proof_checks" in pair["screen_failures"]
    assert "proof_custody:one" in pair["screen_failures"]
    assert pair["decision"] == "keep_control"


def test_native_recovery_is_excluded_and_stale_trace_rejected(reports):
    discovery = reports[2]["discovery"]
    discovery["summary"]["cases"]["one"]["origin"] = "stanza"
    trace = discovery["traces"]["one"]
    trace["origin"] = "stanza"
    pair = comparison.compare_statements(*reports)["comparisons"][
        "expanded_to_suggested"
    ]
    assert pair["status"] == "inconclusive" and not pair["completed_luna"]
    trace["source_sha256"] = "f" * 64
    assert "source_identity" in comparison.compare_statements(*reports)["reasons"]
