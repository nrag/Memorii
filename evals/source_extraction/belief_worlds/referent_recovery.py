"""Read-only import of paired direct trials and atomic per-attempt recovery receipts."""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from memorii.core.semantic_ingestion.context_review import ReviewDecision
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import Discovery

from .candidate_inputs import _read
from .contextual_population import _verification_key
from .diagnostic_requests import Result
from .discovery_session import _digest
from .model_comparison import _cost
from .offline_comparison import _pinned
from .type_comparison import _save

ATTEMPTS = 3
PAGE_SIZE = 12
SUCCESS = ("completed", "no_candidates")
Key = tuple[str, str, str]


def retryable(attempt: dict) -> bool:
    if not attempt["dispatched"]:
        return False
    if attempt["outcome"] == "malformed":
        return attempt["reason"] != "envelope_or_model"
    return attempt["reason"] in (
        "transport_error", "invalid_response_body", "http_408", "http_429",
        "http_500", "http_502", "http_503", "http_504",
    )


def _legacy_reply(row: dict, case: dict, index: int) -> dict:
    stage = row["stage"]
    if stage == "verify":
        if case["verification_attempt"] != index or case["verification"] != row["outcome"]:
            raise ValueError("Inconsistent archived verification")
        return {"verdicts": case["decisions"], "claims": _digest(case["repaired"]["relationships"])}
    if stage == "populate":
        if (case["input_digest"] != row["input_digest"]
                or case["repair"]["reply_sha256"] != _digest(case["repair"]["reply"])):
            raise ValueError("Population receipt changed")
        return case["repair"]["reply"]
    if stage not in ("select_referents", "examine_fields"):
        raise ValueError("Unknown archived stage")
    pages = case["selection"] if stage == "select_referents" else case["examination"]["pages"]
    page, = (p for p in pages if p["attempt"] == index)
    if page["outcome"] != "completed" or _digest(page["observation"]) != row["input_digest"]:
        raise ValueError("Decision receipt changed")
    return page["reply"]


def approved_view(graph: Discovery, archived: dict, evidence: dict) -> Result:
    # Earlier files contain validated verdicts, never the individual verifier checks.
    # Use only the pinned original projection. Do not manufacture a new verifier reply.
    if _digest(evidence["relationships"]) != archived["claims"]:
        raise ValueError("Different claims for archived decisions")
    rows = [ReviewDecision.model_validate(v) for v in archived["verdicts"]]
    votes = {r.member_id: r.verdict for r in rows}
    if (len(votes) != len(rows) or set(votes) != {r.member_id for r in graph.new_links}
            or set(votes.values()) - {"supported", "contradicted", "insufficient", "unsupported"}):
        raise ValueError("Invalid archived decision set")
    kept = tuple(r for r in graph.new_links if votes[r.member_id] == "supported")
    view = graph.catalogue.project(kept)
    validate_source(graph.catalogue.message, view)
    return Result(view, graph, {"decisions": archived["verdicts"]})


@dataclass
class Ledger:
    attempts: list[dict]
    preview: bool = False
    checkpoint: Path | None = None
    header: dict = field(default_factory=dict)
    offset: int = 0
    previous: int = 0
    answers: dict[int, dict] = field(default_factory=dict)
    seen: set[int] = field(default_factory=set)
    pending: list[dict] = field(default_factory=list)
    legacy_graphs: dict[int, str] = field(default_factory=dict)
    prior_evidence: dict[tuple[int, str], str] = field(default_factory=dict)

    def import_report(self, source: Path, pin: str, expected: dict) -> None:
        original = _read(_pinned(source, pin))
        keys = ("model", "gateway", "entrypoint", "assets", "extraction_effort",
                "verification_effort", "prompts", "wire_schemas", "archives", "typing_sha256",
                "labels_sha256", "sources")
        if (any(original[k] != expected[k] for k in keys)
                or original["mode"] != "live" or original["status"] not in ("partial", "complete")
                or list(original["cases"]) != list(expected["sources"])
                or _cost(original["attempts"]) != original["cost"]):
            raise ValueError("Resume requires the identical direct trial, model, prompts, sources and schema")
        self.header["parent"] = {"sha256": pin, "implementation": original["implementation"]}
        for i, row in enumerate(original["attempts"]):
            if row["model"] != expected["model"] or row["arm"] not in row["consumers"]:
                raise ValueError("Changed model or consumer")
            if row["outcome"] in SUCCESS:
                case = original["cases"][row["source"]][row["arm"]]
                self.answers[i] = _legacy_reply(row, case, i)
                if row["stage"] == "verify":
                    for arm in row["consumers"]:
                        member = original["cases"][row["source"]][arm]
                        if _legacy_reply(row, member, i) != self.answers[i]:
                            raise ValueError("Shared verification claims or decisions changed")
                        self.prior_evidence[i, arm] = _digest(member["repaired"])
            if row["stage"] == "examine_fields":
                pages = original["cases"][row["source"]][row["arm"]]["examination"]["pages"]
                page, = (p for p in pages if p["attempt"] == i)
                row["questions"] = len(page["observation"]["questions"])
            self.attempts.append(row)
        self.offset = len(self.attempts)

    def load(self, path: Path, report: dict) -> None:
        self.checkpoint = path
        contract = {k: v for k, v in report.items() if k not in ("attempts", "cases")}
        if contract["mode"] == "preview":
            contract["mode"] = "live"
        self.header["contract"] = _digest(contract)
        if path.exists():
            data = _read(path.read_bytes())
            if data["digest"] != _digest([self.header, data["records"]]) or data["header"] != self.header:
                raise ValueError("Checkpoint contents or trial inputs changed")
            for record in data["records"]:
                row = record["attempt"]
                if row["outcome"] in SUCCESS:
                    self.answers[len(self.attempts)] = record["reply"]
                self.attempts.append(row)
        self.previous = len(self.attempts)

    def save(self, in_flight: dict | None = None) -> None:
        if self.checkpoint is None or self.preview:
            return
        records = [{"attempt": self.attempts[i], "reply": self.answers.get(i)}
                   for i in range(self.offset, len(self.attempts))]
        if in_flight is not None:
            records.append({"attempt": in_flight, "reply": None})
        _save(self.checkpoint, {"header": self.header, "records": records,
                                "digest": _digest([self.header, records])})

    def find(self, key: Key, graph: Discovery | None = None, arm: str = "") -> list[int]:
        binding = _verification_key(graph) if graph is not None else None
        found = []
        for i, row in enumerate(self.attempts):
            if (row["source"], row["stage"], row["input_digest"]) != key:
                continue
            if graph is not None:
                if i < self.offset:
                    if i not in self.legacy_graphs and arm in row["consumers"]:
                        self.legacy_graphs[i] = str(binding)
                    if self.legacy_graphs.get(i) != binding:
                        continue
                elif row["claims_digest"] != binding:
                    continue
            found.append(i)
        self.seen.update(found)
        return found

    def prior(self, indices: list[int]) -> int | None:
        hits = [i for i in indices if i in self.answers]
        if len(hits) > 1 or (hits and hits[0] != indices[-1]):
            raise ValueError("Duplicate or superseded successful decision")
        return hits[0] if hits else None

    def count(self, indices: list[int]) -> int:
        return sum(self.attempts[i]["dispatched"] for i in indices)

    def validate_replay(self) -> None:
        if set(range(self.previous)) - self.seen:
            raise ValueError("Archived requests do not match the reconstructed trial")

    def summary(self) -> dict:
        reused = [self.attempts[i] for i in self.seen if i < self.previous and i in self.answers]
        pages = Counter(("original" if i < self.offset else "small_pages", a["questions"], a["outcome"])
                        for i, a in enumerate(self.attempts)
                        if a["stage"] == "examine_fields" and "questions" in a)
        return {"page_limit": PAGE_SIZE, "attempt_limit": ATTEMPTS, "history": self.header,
                "prior_cost": _cost(self.attempts[:self.previous]),
                "new_cost": _cost(self.attempts[self.previous:]),
                "reused_calls": sum(a["dispatched"] for a in reused),
                "pending": self.pending,
                "page_outcomes": [{"policy": p, "questions": n, "outcome": o, "count": c}
                                  for (p, n, o), c in sorted(pages.items())]}


def encode(reply: dict) -> str:
    return json.dumps(reply, ensure_ascii=False, allow_nan=False)
