"""Diagnose saved Vineyard opening facts without running extraction."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path

_EQUIPMENT_DESCRIPTION = "equipment_description"
_SCHEDULED_DELIVERY = "scheduled_delivery"
_UNLOADED_AT = "unloaded_at"
STAFFING_PREDICATES = {
    "year-round staff": "year_round_staff_count",
    "seasonal crew for harvest": "seasonal_harvest_crew_count",
}
_COUNT_WORDS = {
    word: str(value)
    for value, word in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"))
}


def _literal_span(span: dict | None, text: str) -> bool:
    if span is None:
        return False
    start, end = span.get("start"), span.get("end")
    return (
        type(start) is int and type(end) is int and 0 <= start < end <= len(text)
        and span.get("quote") == text[start:end]
    )


def _includes(outer: str, inner: str) -> bool:
    return bool(inner) and inner in outer


def _description(value: str) -> str:
    return re.sub(r"^([a-z]+)(?=-ton\b)", lambda match: _COUNT_WORDS.get(match[1], match[1]), value.casefold())


def _review_cut(reference: dict, report: dict, source: dict) -> tuple[dict, dict]:
    messages = [message for chapter in source["chapters"] for message in chapter["messages"]]
    cut = reference["cut"]
    ids = [message["id"] for message in messages]
    if reference["case_id"] != source["case_id"] or len(set(ids)) != len(ids):
        raise ValueError("Expected graph and delivered source have different identities")
    end = ids.index(cut["after_source"]) + 1
    if end >= len(ids) or (ids[end], messages[end]["at"]) != (cut["before_source"], cut["as_of"]):
        raise ValueError("Expected graph does not identify the immutable opening boundary")
    opening = report["opening"]
    if opening["cursor"] != end or [step["delivery"] for step in opening["trace"]] != ids[:end]:
        raise ValueError("Saved report has a different opening boundary or delivery order")
    by_source = {}
    for message, step in zip(messages[:end], opening["trace"], strict=True):
        receipt = step["source"]
        if (
            receipt["source_id"] != message["id"] or receipt["scope"] != report["scope"]
            or receipt["digest"] != sha256(message["text"].encode()).hexdigest()
            or receipt["observed_at"] != message["at"]
        ):
            raise ValueError(f"Saved receipt cannot be bound to opening delivery {message['id']}")
        by_source[message["id"]] = step
    return {message["id"]: message for message in messages[:end]}, by_source


def _fact_citations(fact: dict, evidence: dict, messages: dict) -> list[dict]:
    citations = []
    for label in fact["evidence"]:
        claim = {"label": label, "field": "text", **evidence[label]}
        message = messages.get(claim["source"], {})
        if claim["field"] not in {"text", "speaker"} or not _includes(message.get(claim["field"], ""), claim["quote"]):
            raise ValueError(f"Expected citation {label} is not present in the opening")
        citations.append(claim)
    return citations


def _same_source_overlaps(citations: list[dict], messages: dict, traces: dict) -> tuple[str, list[dict]]:
    overlaps = {}
    for citation in citations:
        if citation["field"] != "text":
            continue
        source_id, quote = citation["source"], citation["quote"]
        trace = traces[source_id]
        admitted = {entry["member_id"] for entry in trace["admitted"]}
        withheld = {entry["member_id"]: entry["reason"] for entry in trace["consumer_withheld"]}
        proposals = {entry["member_id"]: entry for entry in trace["relationship_proposals"]}
        for relationship in trace["source_relationships"]:
            span = relationship["span"]
            if not _literal_span(span, messages[source_id]["text"]):
                continue
            if not (_includes(span["quote"], quote) or _includes(quote, span["quote"])):
                continue
            member = relationship["member_id"]
            overlap = overlaps.setdefault((source_id, member), {
                "source": source_id, "member_id": member, "predicate": relationship["predicate"],
                "span": span, "qualification": relationship["qualification"], "reason": relationship["reason"],
                "admitted": member in admitted, "consumer_withhold": withheld.get(member),
                "assessment_reason": proposals.get(member, {}).get("assessment", {}).get("reason"),
                "expected_citations": [],
            })
            overlap["expected_citations"].append(citation["label"])
    rows = list(overlaps.values())
    if any(row["admitted"] for row in rows):
        return "admitted_citation_overlap", rows
    if any(row["qualification"] == "qualified" for row in rows):
        return "qualified_overlap", rows
    return ("only_unverified_overlap" if rows else "no_surviving_overlap"), rows


def _verified_citation(evidence: dict, citations: list[dict], messages: dict, traces: dict) -> bool:
    source_id = evidence.get("source_id")
    if source_id not in traces or evidence.get("basis") != "direct" or evidence.get("stance") != "supporting":
        return False
    receipt = traces[source_id]["source"]
    if any(evidence.get(key) != receipt[key] for key in ("scope", "source_id", "digest", "revision", "actor_id", "origin")):
        return False
    origin = receipt.get("origin")
    if origin is None or origin["occurrence_id"] != source_id or evidence.get("source_class") != origin["source_class"]:
        return False
    span = evidence.get("span")
    return _literal_span(span, messages[source_id]["text"]) and any(
        citation["source"] == source_id and citation["field"] == "text"
        and _includes(span["quote"], citation["quote"])
        and messages[source_id]["text"].count(citation["quote"]) == 1
        for citation in citations
    )


def matches_staffing_identity(entity: dict, subject_id: str) -> bool:
    # Compare the report's roster identifier to the independently labeled
    # company. The evaluation crosswalk is never input to extraction.
    return subject_id == "north-spur" and (
        entity.get("issuer_namespace"), entity.get("key"), entity.get("type")
    ) == ("business-roster", "north-spur-equipment", "organization")


def matches_staffing_value(fact: dict, row: dict, entity: dict, scope: str) -> bool:
    return (
        matches_staffing_identity(entity, fact["subject"])
        and row["predicate"] == STAFFING_PREDICATES.get(fact["predicate"])
        and row["scope"] == scope
        and (row["polarity"], row["modality"], row["status"], row["lifecycle"])
        == ("positive", "asserted", "supported", "active")
        and type(fact["value"]) is int
        and row["object"] == {"kind": "integer", "value": {"amount": fact["value"], "unit": "person"}}
        and type(row["object"]["value"]["amount"]) is int
    )


def matches_staffing_time(row: dict, observed_at: datetime) -> bool:
    interval = row["interval"]
    if row["predicate"] == STAFFING_PREDICATES["seasonal crew for harvest"]:
        # The source names a season without establishing calendar dates.
        return interval == {"precision": "unknown", "start": None, "end": None}
    return (
        interval["precision"] == "timestamp" and isinstance(interval["start"], str)
        and datetime.fromisoformat(interval["start"]) == observed_at and interval["end"] is None
    )


def _score_effect(fact: dict, subject: dict, citations: list[dict], graph: dict, scope: str,
                  messages: dict, traces: dict) -> tuple[str, str, list[str], list[str]]:
    # A schedule's revision and applicability requirements are not part of
    # the saved typed graph. Presence of a clock value is diagnostic only.
    expected_predicate, supported = {
        "equipment description": (_EQUIPMENT_DESCRIPTION, True),
        "scheduled delivery": (_SCHEDULED_DELIVERY, False),
        "delivery result": (_UNLOADED_AT, False),
    }.get(fact["predicate"], (None, False))
    staffing_predicate = STAFFING_PREDICATES.get(fact["predicate"])
    if staffing_predicate is not None:
        expected_predicate, supported = staffing_predicate, True
    if expected_predicate is None:
        return "unscored", "no_closed_typed_expectation", [], []
    keys = {entity["entity_id"]: entity for entity in graph["entities"]}
    expected_key = subject["name"].rsplit(" · ", 1)[-1]
    retained = graph["propositions"] if supported else graph["propositions"] + graph["history"]
    candidates = [proposition for proposition in retained if proposition["predicate"] == expected_predicate and (
        keys.get(proposition["subject_id"], {}).get("key") == expected_key
        or bool(staffing_predicate and matches_staffing_identity(keys.get(proposition["subject_id"], {}), fact["subject"]))
        or supported and any(_verified_citation(citation, citations, messages, traces)
                             for citation in proposition["evidence"])
    )]
    if not supported:
        return "unscored", "revision_or_event_context_requires_proof", [], [row["version_id"] for row in candidates]
    if not candidates:
        return "missing", "no_admitted_typed_fact", [], []
    matched, incorrect = [], []
    for row in candidates:
        entity = keys.get(row["subject_id"], {})
        if staffing_predicate is not None:
            valid = matches_staffing_value(fact, row, entity, scope) and any(
                _verified_citation(citation, citations, messages, traces)
                and any(citation["span"]["quote"] == expected["quote"] for expected in citations
                        if expected["source"] == citation["source_id"] and expected["field"] == "text")
                and matches_staffing_time(row, datetime.fromisoformat(traces[citation["source_id"]]["source"]["observed_at"]))
                for citation in row["evidence"]
            )
            (matched if valid else incorrect).append(row["version_id"])
            continue
        # In these legacy saved reports the equipment namespace is carried
        # by its original service-record authority, rather than in the key string.
        identity = entity.get("key") == expected_key and _verified_legacy_equipment(
            entity.get("key_evidence", {}), expected_key, messages, traces,
        )
        interval = row["interval"]
        value = row["object"].get("value")
        valid = (
            identity and row["scope"] == scope and row["polarity"] == "positive" and row["modality"] == "asserted"
            and row["status"] == "supported" and row["lifecycle"] == "active"
            and interval == {"precision": "unknown", "start": None, "end": None}
            and row["object"]["kind"] == "label" and isinstance(value, str)
            and _description(value) == _description(fact["value"])
            and any(_verified_citation(citation, citations, messages, traces) for citation in row["evidence"])
        )
        (matched if valid else incorrect).append(row["version_id"])
    return (
        ("incorrect", "admitted_fact_conflicts_with_typed_expectation", matched, incorrect)
        if incorrect else ("matched", "typed_value_and_original_citation", matched, [])
    )


def _verified_legacy_equipment(evidence: dict, key: str, messages: dict, traces: dict) -> bool:
    source_id = evidence.get("source_id")
    span = evidence.get("span")
    if span is None or span.get("quote") != key or evidence.get("source_class") != "equipment_service_record":
        return False
    return _verified_citation(evidence, [{"source": source_id, "field": "text", "quote": key}], messages, traces)


def _earliest_observed_boundary(verdict: str, overlap: str, sources: list[dict]) -> str:
    if verdict in {"matched", "incorrect"}:
        return "admitted_effect"
    if sources and all(source["outcome"] == "unavailable" for source in sources):
        return "source_unavailable"
    # A bound span can locate a trace stage without proving the member
    # asserted the expected fact. Binding diagnostics alone lack even that link.
    return {
        "no_surviving_overlap": "raw_proposal_unavailable",
        "only_unverified_overlap": "unverified_trace_overlap_only",
        "qualified_overlap": "qualified_trace_overlap_only",
        "admitted_citation_overlap": "admitted_citation_overlap_only",
    }[overlap]


def score_opening_facts(reference: dict, report: dict, source: dict) -> dict:
    """Score the closed fact slice and report stage evidence for every expected fact."""
    messages, traces = _review_cut(reference, report, source)
    subjects = {subject["id"]: subject for subject in reference["nodes"]}
    facts = []
    for fact in reference["facts"]:
        citations = _fact_citations(fact, reference["evidence"], messages)
        subject = subjects[fact["subject"]]
        overlap, rows = _same_source_overlaps(citations, messages, traces)
        verdict, reason, matches, other_effects = _score_effect(
            fact, subject, citations, report["opening"]["graph"], report["scope"], messages, traces,
        )
        sources = []
        for source_id in dict.fromkeys(citation["source"] for citation in citations):
            trace = traces[source_id]
            diagnostic = trace["source_diagnostics"]
            sources.append({
                "source": source_id, "outcome": trace["outcome"], "proposer_origin": diagnostic["origin"],
                "reason": diagnostic["reason"], "attempt_bounds": trace["provider_dispatch_bounds"],
                "raw_proposals": "unavailable_in_saved_trace",
                "unattributed_binding_rejections": [member["reason"] for member in diagnostic["members"]
                                                      if member["stage"] == "binding" and member["disposition"] == "rejected"],
            })
        facts.append({
            "expected": fact, "subject_name": subject["name"], "evidence": citations, "source_observations": sources,
            "trace_overlap": overlap, "trace_members": rows, "effect_verdict": verdict, "effect_reason": reason,
            "earliest_observed_boundary": _earliest_observed_boundary(verdict, overlap, sources),
            "matched_versions": matches, "other_versions": other_effects,
        })
    return {
        "format_version": 1, "case_id": reference["case_id"], "backend": report["backend"],
        "identity": report["identity"], "prefix_sha256": report["opening"]["prefix_sha256"],
        "input_provenance": "unpinned_diagnostic_claimed_receipts_compared",
        "summary": {
            "expected_facts": len(facts), "trace_overlap": dict(Counter(fact["trace_overlap"] for fact in facts)),
            "effect_verdicts": dict(Counter(fact["effect_verdict"] for fact in facts)),
            "earliest_observed_boundaries": dict(Counter(fact["earliest_observed_boundary"] for fact in facts)),
        },
        "facts": facts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "source", "report", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--archive-manifest", type=Path, help="Independently frozen SHA-256 allowlist of saved input bytes.")
    args = parser.parse_args()
    inputs = (args.reference, args.source, args.report)
    protected = inputs if args.archive_manifest is None else (*inputs, args.archive_manifest)
    if args.output.resolve() in {path.resolve() for path in protected}:
        parser.error("Diagnostic output must not overwrite a saved input")
    reference_bytes, source_bytes, report_bytes = (path.read_bytes() for path in inputs)
    accepted = None
    if args.archive_manifest is not None:
        manifest_bytes = args.archive_manifest.read_bytes()
        manifest = json.loads(manifest_bytes)
        try:
            _require_archived_inputs(manifest, reference_bytes, source_bytes, report_bytes)
        except ValueError as error:
            parser.error(str(error))
        accepted = sha256(manifest_bytes).hexdigest()
    report = json.loads(report_bytes)
    if report["identity"]["reference_sha256"] != sha256(reference_bytes).hexdigest():
        parser.error("Saved report and expected graph have different reference digests")
    diagnosis = score_opening_facts(json.loads(reference_bytes), report, json.loads(source_bytes))
    if accepted is not None:
        diagnosis["input_provenance"] = "frozen_archive_sha256_matches"
        diagnosis["archive_manifest_sha256"] = accepted
    args.output.write_text(json.dumps(diagnosis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _require_archived_inputs(manifest: dict, reference: bytes, source: bytes, report: bytes) -> None:
    if (
        manifest.get("format_version") != 1 or manifest.get("reference_sha256") != sha256(reference).hexdigest()
        or manifest.get("source_sha256") != sha256(source).hexdigest()
        or sha256(report).hexdigest() not in manifest.get("report_sha256", ())
    ):
        raise ValueError("Inputs do not match the independently frozen saved archive")


if __name__ == "__main__":
    main()
