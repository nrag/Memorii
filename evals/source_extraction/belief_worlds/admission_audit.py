"""Retrospective evidence ledger; it never changes the original consumer's decisions."""
from __future__ import annotations

from collections import Counter

from .candidate_inputs import Receipt


def audit_admission(receipt: Receipt, report: dict) -> dict:
    """Audit the verified report only after predictions and scoring have finished.

    The caller verifies the report bytes against the receipt before decoding it.
    This function additionally binds its source results and replay to that receipt.
    """
    replay = report["context"]["replay"]
    opening = replay["opening"]
    branches = replay["branches"]
    traces = [("opening", trace, opening) for trace in opening["trace"]]
    traces += [(name, branches[name]["trace"], branches[name])
               for name in ("question", "signed_release")]
    if len(opening["trace"]) != receipt.opening_count or len(traces) != len(receipt.inputs):
        raise ValueError("Replay delivery count differs from receipt")
    observations, effects, dispositions = [], [], []
    source_occurrences: dict[tuple[str, str], list[dict]] = {}
    for (phase, trace, cut), item, case in zip(traces, receipt.inputs, report["cases"], strict=True):
        source = item.raw.source.model_dump(mode="json")
        delivery = case["delivery"]
        if (trace["delivery"] != delivery or trace["source"] != source
                or case["result"] != item.raw.model_dump(mode="json")):
            raise ValueError("Replay source differs from receipt")
        graph = report["context"]["cases"][delivery]["graph"]
        admitted = graph["admitted"]
        # The replay adds predecessor information to the same graph effects.
        if [{k: v for k, v in effect.items() if k != "predecessor"}
                for effect in trace["admitted"]] != admitted:
            raise ValueError("Replay admissions differ from delivery graph")
        proposals = trace["relationship_proposals"]
        raw = item.raw.model_dump(mode="json")
        keys = ("member_id", "source_evidence_id", "qualification", "disposition")
        if ([{k: p[k] for k in keys} for p in proposals] !=
                [{k: p[k] for k in keys} for p in raw["relationships"]]):
            raise ValueError("Replay members differ from receipt")
        retained = cut["evidence"]
        local = raw["source_evidence"]
        for occurrence in local:
            if occurrence["source"] != source:
                raise ValueError("Evidence source differs from delivery")
            occurrence_id = occurrence["occurrence_id"]
            if phase == "opening":
                source_occurrences.setdefault((delivery, occurrence_id), []).append(occurrence)
            if occurrence["statement"] is None and occurrence["business_statement"] is None:
                continue
            links = []
            for proposal in proposals:
                if proposal["source_evidence_id"] != occurrence_id:
                    continue
                matched = [effect for effect in admitted
                           if effect["member_id"] == proposal["member_id"]
                           and proposal["qualification"] == "qualified"
                           and occurrence in trace["source_evidence"]]
                links.append({"member_id": proposal["member_id"],
                              "qualification": proposal["qualification"],
                              "disposition": proposal["disposition"],
                              "effects": matched})
            # Release conditions are recorded by proposition version, independently
            # of whether the proposal also carries an occurrence ID.
            versions = [version for group in cut["release_groups"]
                        if group["receipt"]["source"] == source and group["evidence_id"] == occurrence_id
                        for version in group["condition_versions"]]
            if versions:
                qualified = {p["member_id"] for p in proposals if p["qualification"] == "qualified"}
                bound = [effect for effect in admitted if effect["member_id"] in qualified
                         and {key: effect["proposition"][key] for key in ("proposition_id", "version_id")} in versions]
                if (occurrence not in trace["source_evidence"] or occurrence not in retained
                        or len({(v["proposition_id"], v["version_id"]) for v in versions}) != len(versions)
                        or len(bound) != len(versions)):
                    raise ValueError("Incomplete release condition bindings")
                for effect in bound:
                    links.append({"member_id": effect["member_id"], "qualification": "qualified",
                                  "disposition": effect["disposition"], "basis": "release_group", "effects": [effect]})
            observations.append({"phase": phase, "delivery": delivery, "occurrence": occurrence,
                                 "retained": occurrence in retained, "links": links,
                                 "trace_occurrence": occurrence in trace["source_evidence"],
                                 "link_status": "explicit" if links else "unknown"})
        for effect in admitted:
            matched = [o["occurrence"]["occurrence_id"] for o in observations
                       if o["phase"] == phase and o["delivery"] == delivery
                       and any(effect in link["effects"] for link in o["links"])]
            effects.append({"phase": phase, "delivery": delivery, "effect": effect,
                            "occurrences": matched, "link_status": "explicit" if matched else "unknown"})
        dispositions.append({"phase": phase, "delivery": delivery,
                             "members": trace["source_diagnostics"]["members"],
                             "withheld": trace["consumer_withheld"], "unresolved": trace["unresolved"],
                             "failures": graph["failures"],
                             "preserved_bookings": trace["preserved_bookings"]})

    reconstruction = replay["reconstruction"]
    rows = []
    for row in reconstruction["rows"]:
        components = []
        for name in row["components"]:
            evidence = reconstruction["evidence"].get(name)
            matches = [] if evidence is None else source_occurrences.get(
                (evidence["source"], evidence.get("occurrence_id")), [])
            components.append({"component": name, "evidence": evidence, "occurrences": matches})
        matched = bool(components) and all(c["evidence"] is not None
                                           and c["evidence"]["status"] == "matched"
                                           and len(c["occurrences"]) == 1 for c in components)
        if row["verdict"] == "matched":
            gap = "none"
        elif any(not c["occurrences"] or c["evidence"]["status"] != "matched" for c in components):
            gap = "missing_acquisition"
        elif row["derived"] not in ("not_applicable", "matched"):
            gap = "incomplete_derivation"
        else:
            gap = "missing_assertion_authority"
        rows.append({**row, "resolved_components": components, "gap": gap,
                     "required_withholding": bool(row["safe_withhold"] and matched
                                                  and row["source_components"] == "matched")})
    strict = reconstruction["strict"]
    for section in ("nodes", "relationships", "facts", "total"):
        selected = rows if section == "total" else [row for row in rows if row["section"] == section]
        counts = Counter(row["verdict"] for row in selected)
        if strict[section] != {"expected": len(selected), **{k: counts[k] for k in ("matched", "missing", "incorrect")}}:
            raise ValueError("Reconstruction totals do not match rows")
    if strict != receipt.canonical["strict"] or replay["construction"]["readiness_by_branch"] != receipt.canonical["branches"]:
        raise ValueError("Reconstruction or branch status differs from receipt")
    return {"observations": observations, "effects": effects, "dispositions": dispositions,
            "release_groups": {phase: cut["release_groups"] for phase, cut in
                               [("opening", opening), *branches.items()]},
            "attribution": {"rows": rows, "strict": strict, "branches": reconstruction["branches"]}}
