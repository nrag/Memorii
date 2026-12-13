from __future__ import annotations

import copy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from belief_worlds.admission_audit import audit_admission
from belief_worlds.candidate_inputs import Receipt


class Model:
    def __init__(self, value: dict):
        self.value = value
        self.source = SimpleNamespace(model_dump=lambda **_: value["source"])

    def model_dump(self, **_: object) -> dict:
        return self.value


def sample() -> tuple[Receipt, dict]:
    inputs, cases, traces, case_graphs = [], [], [], {}
    for name in ("alpha", "question", "release"):
        source = {"source_id": name}
        evidence = {"source": source, "occurrence_id": "same-id", "statement": {"kind": "pledge"},
                    "business_statement": None}
        proposals = [{"member_id": member, "source_evidence_id": "same-id", "qualification": qualification,
                      "disposition": "add"} for member, qualification in (("a", "qualified"),
                                                                            ("b", "qualified"),
                                                                            ("c", "unverified"))]
        raw = {"source": source, "source_evidence": [evidence], "relationships": proposals}
        admitted = [{"member_id": member, "disposition": "add"} for member in ("a", "b", "c")]
        trace = {"delivery": name, "source": source, "source_evidence": [evidence],
                 "relationship_proposals": proposals, "admitted": admitted,
                 "source_diagnostics": {"members": []}, "consumer_withheld": [], "unresolved": [],
                 "preserved_bookings": []}
        inputs.append(SimpleNamespace(raw=Model(raw)))
        cases.append({"delivery": name, "result": raw})
        traces.append(trace)
        case_graphs[name] = {"graph": {"admitted": admitted, "failures": []}}
    strict = {section: {"expected": int(section in ("nodes", "total")), "matched": 0,
                        "missing": int(section in ("nodes", "total")), "incorrect": 0}
              for section in ("nodes", "relationships", "facts", "total")}
    row = {"section": "nodes", "verdict": "missing", "components": ["pledge"],
           "source_components": "matched", "evidence": "matched", "derived": "not_applicable",
           "safe_withhold": True, "missing_prerequisite": "No ownership authority.", "required_effects": []}
    recon = {"rows": [row], "strict": strict, "branches": {"question": "passed", "signed_release": "passed"},
             "evidence": {"pledge": {"source": "alpha", "occurrence_id": "same-id", "status": "matched"}}}
    opening = {"trace": [traces[0]], "evidence": traces[0]["source_evidence"], "release_groups": []}
    branches = {name: {"trace": trace, "evidence": trace["source_evidence"], "release_groups": []}
                for name, trace in zip(("question", "signed_release"), traces[1:], strict=True)}
    replay = {"opening": opening, "branches": branches, "reconstruction": recon,
              "construction": {"readiness_by_branch": {"question": "pending", "signed_release": "cleared"}}}
    receipt = Mock(spec=Receipt, inputs=inputs, opening_count=1,
                   canonical={"strict": strict, "branches": replay["construction"]["readiness_by_branch"]})
    return receipt, {"cases": cases, "context": {"cases": case_graphs, "replay": replay}}


def test_occurrence_links_are_qualified_local_and_many_to_many() -> None:
    receipt, report = sample()
    result = audit_admission(receipt, report)
    assert len(result["observations"][0]["links"]) == 3
    assert [len(link["effects"]) for link in result["observations"][0]["links"]] == [1, 1, 0]
    assert result["effects"][2]["link_status"] == "unknown"
    assert result["attribution"]["rows"][0]["required_withholding"]
    assert result["attribution"]["rows"][0]["gap"] == "missing_assertion_authority"
    assert result["effects"][3]["delivery"] == "question"


def test_missing_and_sibling_evidence_do_not_support_withholding() -> None:
    receipt, report = sample()
    report["context"]["replay"]["reconstruction"]["evidence"]["pledge"]["source"] = "release"
    row = audit_admission(receipt, report)["attribution"]["rows"][0]
    assert not row["required_withholding"]
    assert row["gap"] == "missing_acquisition"


def test_mismatched_trace_and_counts_fail_closed() -> None:
    receipt, report = sample()
    altered = copy.deepcopy(report)
    altered["context"]["replay"]["opening"]["trace"][0]["relationship_proposals"][0]["qualification"] = "unverified"
    with pytest.raises(ValueError):
        audit_admission(receipt, altered)
    altered = copy.deepcopy(report)
    altered["context"]["replay"]["reconstruction"]["rows"][0]["verdict"] = "matched"
    with pytest.raises(ValueError):
        audit_admission(receipt, altered)


def test_release_conditions_need_exact_local_versions() -> None:
    receipt, report = sample()
    cut = report["context"]["replay"]["branches"]["signed_release"]
    trace = cut["trace"]
    versions = []
    for proposal, effect in zip(trace["relationship_proposals"], trace["admitted"], strict=True):
        proposal["source_evidence_id"] = None
        version = {"proposition_id": effect["member_id"], "version_id": "accepted"}
        effect["proposition"] = version
        if proposal["qualification"] == "qualified":
            versions.append(version.copy())
    cut["release_groups"] = [{"receipt": {"source": trace["source"]}, "evidence_id": "same-id",
                              "condition_versions": versions}]
    ledger = audit_admission(receipt, report)
    assert [link["basis"] for link in ledger["observations"][-1]["links"]] == ["release_group"] * 2
    assert ledger["effects"][-1]["link_status"] == "unknown"
    versions[1]["version_id"] = "stale"
    with pytest.raises(ValueError, match="condition bindings"):
        audit_admission(receipt, report)
