"""Discovery diagnostics preserve direction, lineage and unknown evidence."""

import json
import unicodedata
from copy import deepcopy
from hashlib import sha256

from belief_worlds.discovery import _first_losses, _native_opportunity, _stage, compare_discovery
from belief_worlds.discovery_session import _digest, prompt_identities


def _row(key, kind, span, **values):
    return {"key": key, "kind": kind, "span": span, "parents": [], "origin": "luna", **values}


def test_stage_uses_distinct_directed_covering_predictions():
    edge = {
        "subject": (0, 3),
        "object": (8, 11),
        "span": (0, 11),
        "label": "owns",
        "polarity": "positive",
        "modality": "asserted",
        "attribution": None,
    }
    rows = [
        _row("a", "mention", [0, 3]),
        _row("b", "mention", [8, 11]),
        _row(
            "r",
            "relationship",
            [0, 11],
            subject=[0, 3],
            object=[8, 11],
            label="owns",
            polarity="positive",
            modality="asserted",
        ),
        _row("duplicate", "relationship", [0, 11], subject=[0, 3], object=[8, 11]),
        _row("reverse", "relationship", [0, 11], subject=[8, 11], object=[0, 3]),
    ]
    result = _stage({"status": "observed", "rows": rows}, [(0, 3), (8, 11)], [edge], "Ava met Bo.")
    metrics = result["metrics"]
    assert metrics["covering_pairs"] == 1
    assert metrics["pair_predictions"] == 2
    assert metrics["pair_matches"] == 1
    assert metrics["pair_precision"] == 0.5
    assert metrics["edges"][0]["differences"] == [[], ["name", "force"]]
    assert _stage({"status": "partial", "rows": rows}, [], [edge], "Ava met Bo.")["metrics"] is None


def test_lineage_is_not_guessed_across_collisions_or_missing_stages():
    edge = {
        "subject": (0, 1),
        "object": (2, 3),
        "span": (0, 3),
        "label": "x",
        "polarity": "positive",
        "modality": "asserted",
        "attribution": None,
    }
    rows = [_row("r", "relationship", [0, 3], subject=[0, 1], object=[2, 3])]
    observed = _stage({"status": "observed", "rows": rows}, [], [edge], "a b")
    observed["rows"] = rows
    stages = {name: deepcopy(observed) for name in ("received", "converted", "bound", "verified", "returned")}
    assert _first_losses(stages, [edge], "luna")[0]["reason"] == "unavailable_lineage"
    stages["converted"] = {"status": "unavailable", "metrics": None, "rows": []}
    assert _first_losses(stages, [edge], "luna")[0]["reason"] == "unavailable_lineage"


def _reports():
    strict = {
        "cases": {
            "one": {
                "entities": [{"verdict": "matched"}],
                "relationships": [{"verdict": "missing_relationship"}, {"verdict": "matched"}],
            }
        }
    }
    precision = {
        "entities": {"exact_span": 1, "exact_span_and_type": 1},
        "relationships": {"exact_direction_and_semantics": 1, "exact_citation": 1, "exact_citation_and_qualified": 0},
        "typed_precision": 1.0,
        "directed_precision": 1.0,
    }
    summary = {
        "complete": True,
        "strict": strict,
        "precision": precision,
        "cases": {
            "one": {
                "origin": "luna",
                "stages": {
                    "bound": {
                        "metrics": {
                            "covering_pairs": 1,
                            "pair_precision": 1.0,
                            "pair_matches": 1,
                            "pair_predictions": 1,
                        }
                    }
                },
            }
        },
    }
    report = {
        "backend": "live",
        "identity": {"luna_prompt_registration_sha256": "d" * 64, "luna_examples_sha256": "e" * 64},
        "score": {
            "expected": 1,
            "passed": True,
            "checks": {"proof": {"matched": True}},
            "unexpected_business_statements": [],
        },
        "reviewed_score": strict,
        "cases": [{"delivery": "one", "result": {"entities": [], "relationships": []}}],
        "discovery": {
            "profile": "observe",
            "shared_sha256": "a" * 64,
            "selection_sha256": "b" * 64,
            "run_id": "one",
            "summary": summary,
        },
    }
    arms = prompt_identities()
    pins = {
        "arms": arms,
        "base_selection": "b" * 64,
        "thresholds": "strict_discovery:v1",
        "inputs": {},
        "model": "fixture",
    }
    report["model"] = "fixture"
    report["identity"]["luna_prompt_registration_sha256"], report["identity"]["luna_examples_sha256"] = arms["observe"]
    report["discovery"].update(shared=pins, shared_sha256=_digest(pins))
    trial = deepcopy(report)
    trial["identity"]["luna_prompt_registration_sha256"] = arms["indexed"][0]
    trial["identity"]["luna_examples_sha256"] = sha256(b"[]").hexdigest()
    selection = [
        "source_position_graph:v1",
        "b" * 64,
        arms["indexed"][0],
        "unicode_fragments:v1",
        unicodedata.unidata_version,
        sha256(b"[]").hexdigest(),
    ]
    selected = sha256(json.dumps(selection, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    trial["discovery"].update(profile="indexed", run_id="two", selection_sha256=selected)
    trial["reviewed_score"]["cases"]["one"]["relationships"][0]["verdict"] = "citation_differs"
    trial["discovery"]["summary"]["precision"]["relationships"]["exact_direction_and_semantics"] = 2
    trial["discovery"]["summary"]["cases"]["one"]["stages"]["bound"]["metrics"]["covering_pairs"] = 2
    return report, trial


def test_comparison_fails_closed_and_only_screens_complete_live_receipts():
    base, trial = _reports()
    comparison = compare_discovery(base, trial)
    assert comparison["comparable"] and comparison["decision"] == "further_testing"
    assert comparison["per_message"]["one"]["relationships"]["added"] == [0]
    base["backend"] = "controlled"
    assert "live_backend" in compare_discovery(base, trial)["reasons"]
    base["backend"] = "live"
    trial["discovery"]["summary"]["cases"]["one"]["origin"] = "stanza"
    assert "mixed_or_nonlive_origin" in compare_discovery(base, trial)["reasons"]
    trial["discovery"]["summary"]["complete"] = False
    assert "incomplete" in compare_discovery(base, trial)["reasons"]


def test_comparison_rejects_changed_authority_and_missing_proof():
    base, trial = _reports()
    trial["cases"][0]["result"]["relationships"].append({"qualification": "qualified", "member_id": "x"})
    assert compare_discovery(base, trial)["decision"] == "keep_control"
    base, trial = _reports()
    trial["score"]["passed"] = False
    assert "independent_proof_checks" in compare_discovery(base, trial)["screen_failures"]


def test_ambiguous_unaddressed_rows_do_not_become_a_first_loss():
    edge = {
        "subject": (0, 1),
        "object": (2, 3),
        "span": (0, 3),
        "label": "x",
        "polarity": "positive",
        "modality": "asserted",
        "attribution": None,
    }
    rows = [_row("ambiguous", "relationship", None, subject=[0, 1], object=[2, 3], reason="unbound_assertion")]
    stage = _stage({"status": "observed", "rows": rows}, [], [edge], "a b a b")
    stage["rows"] = rows
    stages = {name: deepcopy(stage) for name in ("received", "converted", "bound", "verified", "returned")}
    assert _first_losses(stages, [edge], "luna")[0]["reason"] == "unavailable_lineage"


def test_native_opportunities_keep_selection_and_cap_separate():
    edge = {
        "subject": (0, 1),
        "object": (4, 5),
        "span": (0, 5),
        "label": "x",
        "polarity": "positive",
        "modality": "asserted",
        "attribution": None,
    }

    def mention(key, span):
        return {**_row(key, "mention", span), "origin": "stanza"}

    relation = {**_row("r", "relationship", [0, 5], subject=[0, 1], object=[4, 5]), "origin": "stanza"}
    stages = {name: {"status": "observed", "rows": []} for name in ("received", "selected", "converted")}
    stages["received"]["rows"] = [mention("a", [0, 1]), mention("b", [4, 5]), relation]
    result = _native_opportunity(stages, [edge], "a   b")
    assert (
        result["ordered_pairs"],
        result["reachable_expected"],
        result["received_directed"],
        result["selected_directed"],
        result["removed_by_selection"],
    ) == (2, 1, 1, 0, 1)
    stages["converted"]["rows"] = [mention(str(i), [i, i + 1]) for i in range(129)]
    result = _native_opportunity(stages, [edge], "x" * 129)
    assert not result["complete"] and result["ordered_pairs"] is None


def test_pair_precision_is_aggregated_and_shared_pin_drift_is_incomparable():
    base, trial = _reports()
    old = base["discovery"]["summary"]["cases"]["one"]["stages"]["bound"]["metrics"]
    new = trial["discovery"]["summary"]["cases"]["one"]["stages"]["bound"]["metrics"]
    old.update(pair_matches=1, pair_predictions=2)
    new.update(pair_matches=1, pair_predictions=3)
    assert "unavailable_or_regressed:pair_precision" in compare_discovery(base, trial)["screen_failures"]
    trial["discovery"]["shared_sha256"] = "c" * 64
    assert "shared_sha256" in compare_discovery(base, trial)["reasons"]


def test_unexpected_proof_and_unqualified_identity_are_not_accepted():
    base, trial = _reports()
    trial["score"]["unexpected_business_statements"] = [["source", "unexpected"]]
    assert "independent_proof_checks" in compare_discovery(base, trial)["screen_failures"]
    base, trial = _reports()
    trial["cases"][0]["result"]["relationships"] = [
        {"qualification": "qualified", "subject": {"kind": "local", "entity_id": "missing"}}
    ]
    assert compare_discovery(base, trial)["decision"] == "keep_control"


def test_selection_and_prompt_identity_drift_are_incomparable():
    base, trial = _reports()
    trial["discovery"]["selection_sha256"] = "a" * 64
    assert "selection_sha256" in compare_discovery(base, trial)["reasons"]
    base, trial = _reports()
    trial["identity"]["luna_examples_sha256"] = "e" * 64
    assert "indexed_examples" in compare_discovery(base, trial)["reasons"]


def test_proof_selection_must_match_its_own_arm_before_comparing_authority():
    base, trial = _reports()
    for report in (base, trial):
        report["cases"][0]["result"]["relationships"] = [
            {
                "qualification": "qualified",
                "conversation_proof": {"selection_digest": report["discovery"]["selection_sha256"], "issuer": "actor"},
                "versioned_slot_proof": {"selection_digest": report["discovery"]["selection_sha256"], "revision": 2},
            }
        ]
    frozen = deepcopy(trial)
    assert compare_discovery(base, trial)["decision"] == "further_testing"
    assert trial == frozen
    for field in ("conversation_proof", "versioned_slot_proof"):
        proof = trial["cases"][0]["result"]["relationships"][0][field]
        proof["selection_digest"] = base["discovery"]["selection_sha256"]
        assert compare_discovery(base, trial)["decision"] == "keep_control"
        proof["selection_digest"] = trial["discovery"]["selection_sha256"]
        proof["issuer"] = "different"
        assert compare_discovery(base, trial)["decision"] == "keep_control"
        trial = deepcopy(frozen)
