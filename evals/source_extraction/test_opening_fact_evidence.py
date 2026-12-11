"""Exercise archived fact scoring independently of either producer."""

from copy import deepcopy
from hashlib import sha256

import pytest
from belief_worlds.opening_fact_evidence import (
    _require_archived_inputs,
    score_opening_facts,
)


@pytest.fixture
def archived_case():
    text = "A-4 is the two-ton bin tipper. Read the serial on card C-3."
    receipt = {
        "source_id": "service-note", "scope": "dock", "revision": "1",
        "digest": sha256(text.encode()).hexdigest(), "observed_at": "2025-04-20T10:00:00+00:00",
        "actor_id": "service", "origin": {
            "origin_id": "note", "occurrence_id": "service-note",
            "actor_id": "service", "source_class": "equipment_service_record",
        },
    }
    claim = "A-4 is the two-ton bin tipper."
    citation = {
        **receipt, "source_class": "equipment_service_record", "basis": "direct", "stance": "supporting",
        "span": {"start": 0, "end": len(claim), "quote": claim},
    }
    proposition = {
        "version_id": "v-storage", "predicate": "equipment_description", "subject_id": "asset-4",
        "object": {"kind": "label", "value": "2-ton bin tipper"}, "scope": "dock",
        "polarity": "positive", "modality": "asserted", "status": "supported", "lifecycle": "active",
        "interval": {"precision": "unknown", "start": None, "end": None}, "evidence": [citation],
    }
    reference = {
        "case_id": "dock", "cut": {
            "after_source": "service-note", "before_source": "question", "as_of": "2025-04-20T10:02:00+00:00",
        },
        "nodes": [{"id": "forklift", "name": "A-4"}],
        "evidence": {"equipment": {"source": "service-note", "quote": claim}},
        "facts": [
            {"subject": "forklift", "predicate": "equipment description", "value": "Two-ton bin tipper", "evidence": ["equipment"]},
            {"subject": "forklift", "predicate": "service origin", "value": "North dock", "evidence": ["equipment"]},
        ],
    }
    story = {
        "case_id": "dock", "chapters": [{"messages": [
            {"id": "service-note", "at": receipt["observed_at"], "text": text, "speaker": "Service"},
            {"id": "question", "at": reference["cut"]["as_of"], "text": "What equipment is A-4?", "speaker": "Office"},
        ]}],
    }
    step = {
        "delivery": "service-note", "outcome": "partial", "provider_dispatch_bounds": {"lower": 1, "upper": 1},
        "source": receipt, "source_diagnostics": {"origin": "luna", "reason": None, "members": [
            {"member_id": "unlinked-claim", "stage": "binding", "reason": "invalid_source_evidence", "disposition": "rejected"},
        ]},
        "source_relationships": [
            {"member_id": "proposed", "span": dict(citation["span"]),
             "predicate": "target", "qualification": "unverified", "reason": "unsupported_source_form"},
        ],
        "relationship_proposals": [], "consumer_withheld": [], "admitted": [],
    }
    report = {
        "scope": "dock", "identity": {}, "backend": "live", "opening": {
            "cursor": 1, "prefix_sha256": "archived-prefix", "trace": [step],
            "graph": {"entities": [{"entity_id": "asset-4", "key": "A-4", "key_evidence": {
                **citation, "span": {"start": 0, "end": 3, "quote": "A-4"},
            }}], "propositions": [proposition], "history": []},
        },
    }
    return reference, report, story


def test_effect_and_overlap_are_separate(archived_case):
    data = score_opening_facts(*archived_case)
    assert data["input_provenance"] == "unpinned_diagnostic_claimed_receipts_compared"
    assert data["summary"]["expected_facts"] == 2
    exact, unsupported = data["facts"]
    assert exact["effect_verdict"] == "matched"
    assert exact["earliest_observed_boundary"] == "admitted_effect"
    assert exact["trace_overlap"] == "only_unverified_overlap"
    assert unsupported["effect_verdict"] == "unscored"
    assert unsupported["earliest_observed_boundary"] == "unverified_trace_overlap_only"
    assert unsupported["source_observations"][0]["unattributed_binding_rejections"] == ["invalid_source_evidence"]
    assert unsupported["source_observations"][0]["raw_proposals"] == "unavailable_in_saved_trace"


@pytest.mark.parametrize("mutation", ("value", "polarity", "scope", "time", "basis", "source", "span", "stance"))
def test_false_typed_match_is_incorrect(archived_case, mutation):
    _, report, _ = archived_case
    row, = report["opening"]["graph"]["propositions"]
    citation, = row["evidence"]
    match mutation:
        case "value":
            row["object"]["value"] = "3-ton bin tipper"
        case "polarity":
            row["polarity"] = "negative"
        case "scope":
            row["scope"] = "other"
        case "time":
            row["interval"]["start"] = "2025-04-20"
        case "basis":
            citation["basis"] = "inferred"
        case "source":
            citation["source_id"] = "other-source"
        case "span":
            citation["span"]["end"] -= 1
        case "stance":
            citation["stance"] = "contextual"
    assert score_opening_facts(*archived_case)["facts"][0]["effect_verdict"] == "incorrect"


def test_correct_effect_cannot_hide_wrong_subject_effect_using_same_quote(archived_case):
    _, report, _ = archived_case
    graph = report["opening"]["graph"]
    wrong = deepcopy(graph["propositions"][0])
    wrong["subject_id"] = "other-asset"
    wrong["version_id"] = "v-wrong"
    graph["propositions"].append(wrong)
    result = score_opening_facts(*archived_case)["facts"][0]
    assert result["effect_verdict"] == "incorrect"
    assert result["matched_versions"] == ["v-storage"]
    assert result["other_versions"] == ["v-wrong"]


def test_missing_surviving_proposal_is_not_a_proven_nomination_miss(archived_case):
    _, report, _ = archived_case
    report["opening"]["trace"][0]["source_relationships"] = []
    report["opening"]["graph"]["propositions"] = []
    data = score_opening_facts(*archived_case)
    assert data["summary"]["trace_overlap"] == {"no_surviving_overlap": 2}
    assert data["facts"][0]["effect_verdict"] == "missing"
    assert data["facts"][0]["earliest_observed_boundary"] == "raw_proposal_unavailable"


def test_mutated_receipt_does_not_pass_text_checks(archived_case):
    _, _, story = archived_case
    story["chapters"][0]["messages"][0]["text"] += " More text."
    with pytest.raises(ValueError, match="Saved receipt cannot be bound"):
        score_opening_facts(*archived_case)


def test_coordinated_archive_mutation_does_not_pass_independent_hash_check():
    reference, source, report = b"gold", b"source with original actor", b"report with original actor"
    manifest = {
        "format_version": 1,
        "reference_sha256": sha256(reference).hexdigest(),
        "source_sha256": sha256(source).hexdigest(),
        "report_sha256": [sha256(report).hexdigest()],
    }
    _require_archived_inputs(manifest, reference, source, report)
    with pytest.raises(ValueError, match="independently frozen"):
        _require_archived_inputs(manifest, reference, source.replace(b"original", b"other"), report.replace(b"original", b"other"))


@pytest.fixture
def staffing_case(archived_case):
    reference, report, story = archived_case
    text = "A briefing. We have 14 year-round staff and six seasonal crew coming in for harvest."
    quote = text.removeprefix("A briefing. ")
    report["backend"] = "fallback"
    trace = report["opening"]["trace"][0]
    receipt = trace["source"]
    receipt["digest"] = sha256(text.encode()).hexdigest()
    receipt["origin"]["source_class"] = "staff"
    story["chapters"][0]["messages"][0]["text"] = text
    trace["source_relationships"] = []
    reference["nodes"] = [{"id": "north-spur", "name": "North Spur"}]
    reference["evidence"] = {"staffing": {"source": receipt["source_id"], "quote": quote}}
    reference["facts"] = [
        {"subject": "north-spur", "predicate": "year-round staff", "value": 14, "evidence": ["staffing"]},
        {"subject": "north-spur", "predicate": "seasonal crew for harvest", "value": 6, "evidence": ["staffing"]},
    ]
    graph = report["opening"]["graph"]
    graph["entities"] = [{
        "entity_id": "roster-org", "key": "north-spur-equipment", "issuer_namespace": "business-roster",
        "type": "organization",
    }]
    sample, = graph["propositions"]
    graph["propositions"] = []
    for fact, predicate in zip(reference["facts"], ("year_round_staff_count", "seasonal_harvest_crew_count"), strict=True):
        graph["propositions"].append({
            **sample,
            "version_id": predicate, "predicate": predicate, "subject_id": "roster-org",
            "object": {"kind": "integer", "value": {"amount": fact["value"], "unit": "person"}},
            "interval": (
                {"precision": "timestamp", "start": receipt["observed_at"], "end": None}
                if predicate == "year_round_staff_count" else {"precision": "unknown", "start": None, "end": None}
            ),
            "evidence": [{
                **receipt, "source_class": "staff", "basis": "direct", "stance": "supporting",
                "span": {"start": text.index(quote), "end": len(text), "quote": quote},
            }],
        })
    return reference, report, story


def test_staffing_counts_require_distinct_roles(staffing_case):
    result = score_opening_facts(*staffing_case)
    assert result["summary"]["effect_verdicts"] == {"matched": 2}
    assert [item["matched_versions"] for item in result["facts"]] == [
        ["year_round_staff_count"], ["seasonal_harvest_crew_count"],
    ]


@pytest.mark.parametrize("mutation", ("issuer", "organization", "unit", "amount", "time", "short_quote"))
def test_staffing_score_requires_identity_value_time_and_exact_citation(staffing_case, mutation):
    _, report, story = staffing_case
    graph = report["opening"]["graph"]
    entity, = graph["entities"]
    row = graph["propositions"][0]
    match mutation:
        case "issuer":
            entity["issuer_namespace"] = "other-roster"
        case "organization":
            entity["key"] = "other-company"
        case "unit":
            row["object"]["value"]["unit"] = "teams"
        case "amount":
            row["object"]["value"]["amount"] = 6
        case "time":
            row["interval"]["start"] = "2025-04-01T10:00:00+00:00"
        case "short_quote":
            span = row["evidence"][0]["span"]
            span["end"] -= 1
            span["quote"] = story["chapters"][0]["messages"][0]["text"][span["start"]:span["end"]]
    result = score_opening_facts(*staffing_case)
    assert result["facts"][0]["effect_verdict"] == "incorrect"


def test_seasonal_complement_is_not_a_current_headcount(staffing_case):
    _, report, _ = staffing_case
    current, seasonal = report["opening"]["graph"]["propositions"]
    seasonal["interval"] = current["interval"]
    assert score_opening_facts(*staffing_case)["facts"][1]["effect_verdict"] == "incorrect"
