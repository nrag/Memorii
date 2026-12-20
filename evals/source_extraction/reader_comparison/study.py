"""Freeze inputs, collect answers, then attach public IDs and accept supplied grades."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from evidence_holdout import FULL, HASHES, history
from evidence_reading.attempts import Budget, Journal, Send
from grounded_reader.models import Reading, Value
from grounded_reader.reader import Reader
from longmem_transfer.compare import inputs
from longmem_transfer.measure import rankings
from longmem_transfer.retrieve import FROZEN, dataset, stamp
from memorii.core.retrieval.message_records import Message, digest
from memorii.core.retrieval.message_search import IdentifierGap
from memorii.core.retrieval.planner import split_question

RANKING = "5f2c2e96aa865a5bddbb38e0bc071c74d776e3ab39310972e83119851ad2cffe"
SCORES = "78591ca8749680608490dd326d1039e5dbb9b7cd95328cf5b8037980ad699fe5"
CONTROL = ("historical",)
PAIR = ("baseline", "candidate")
SETTINGS = {"mode": "routed", "trial": "timeline", "language": "en", "evidence_aware": True}


@dataclass(frozen=True)
class Transport:
    model: str
    send: Send


@dataclass(frozen=True)
class Evidence:
    question: str
    clock: str
    parts: tuple[str, ...]
    messages: tuple[Message, ...]
    flags: tuple[str, ...]
    gaps: tuple[IdentifierGap, ...]

    @property
    def scope(self) -> str:
        return digest(
            [
                self.question,
                self.clock,
                self.parts,
                [m.version for m in self.messages],
                self.flags,
                [asdict(gap) for gap in self.gaps],
            ]
        )


class Answer(Value):
    ordinal: int
    evidence: str
    missing: str | None
    hypothesis: str


class Label(Value):
    model: Literal["gpt-4o-2024-08-06"]
    label: bool


class Grade(Value):
    question_id: str
    hypothesis: str
    autoeval_label: Label


def _unique(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("Duplicate JSON key")
        obj[key] = value
    return obj


def _write(path: Path, value: object):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _freeze(data: Path, paired: Path):
    rows = dataset(data)
    if not paired.is_dir():
        raise ValueError("Expected paired rankings")
    ranks = rankings(paired)
    if digest(ranks) != RANKING:
        raise ValueError("Changed rankings")
    packets = []
    for row, rank in zip(rows, ranks, strict=True):
        public = history(row)
        packets.append(
            Evidence(
                public.question, public.clock, split_question(public.question), *inputs(row, rank, "retrieved")
            )
        )
    return rows, packets


def _render(reading: Reading) -> str:
    prefixes = {
        "supports": "",
        "contradicts": "I deny the following claim: ",
        "unresolved": "I cannot establish the following claim: ",
    }
    return "\n".join(prefixes[j.verdict] + j.statement for j in reading.judgments)


def _read(journal: Journal, ordinal: int, packet: Evidence) -> Answer:
    scope = packet.scope
    if journal.stopped:
        return Answer(ordinal=ordinal, evidence=scope, missing=journal.stopped, hypothesis="")
    result = Reader(journal.reader(scope)).read(
        question=packet.question,
        reference_time=stamp(packet.clock),
        parts=packet.parts,
        messages=packet.messages,
        limitations=packet.flags,
        identifier_gaps=packet.gaps,
        **SETTINGS,
    )
    reason = journal.stopped or (None if result.complete else result.failure or "unavailable")
    return Answer(ordinal=ordinal, evidence=scope, missing=reason, hypothesis="" if reason else _render(result))


def _counts(answers: list[Answer]):
    return {
        "total": len(answers),
        "missing": sum(a.missing is not None for a in answers),
        "completed_blank": sum(a.missing is None and not a.hypothesis.strip() for a in answers),
    }


def _export(rows, answers):
    return "".join(
        json.dumps({"question_id": row["question_id"], "hypothesis": a.hypothesis}, ensure_ascii=False) + "\n"
        for row, a in zip(rows, answers, strict=True)
    ).encode()


def _files(arms):
    if arms not in (CONTROL, PAIR):
        raise ValueError("Unknown arms")
    names = ["summary.json", "answers.json", *(arm + ".jsonl" for arm in arms)]
    return names + (["strict.json"] if arms == CONTROL else [arm + ".sqlite" for arm in arms])


def _publish(out, rows, groups, summary):
    arms = tuple(groups)
    names = _files(arms)
    _write(out / "answers.json", {k: [a.model_dump() for a in v] for k, v in groups.items()})
    for arm, answers in groups.items():
        with (out / (arm + ".jsonl")).open("xb") as stream:
            stream.write(_export(rows, answers))
        summary[arm] = _counts(answers)
    _write(out / "summary.json", summary)
    _write(out / "seal.json", {name: sha256((out / name).read_bytes()).hexdigest() for name in names})
    return summary


def historical(data: Path, paired: Path, scores: Path, out: Path):
    body = scores.read_bytes()
    if sha256(body).hexdigest() != SCORES:
        raise ValueError("Changed historical scores")
    strict = [row["NC"]["score"] for row in json.loads(body, object_pairs_hook=_unique)]
    rows, packets = _freeze(data, paired)
    answers = [
        Answer(ordinal=i, evidence=p.scope, missing=s.get("failure"), hypothesis=s["answer"])
        for i, (p, s) in enumerate(zip(packets, strict, strict=True))
    ]
    correct = sum(s.get("correct", False) for s in strict)
    proofs = sum(s.get("complete_proof", False) for s in strict)
    if (correct, proofs) != (300, 208) or _counts(answers) != {"total": 500, "missing": 21, "completed_blank": 20}:
        raise ValueError("Unexpected historical cohort")
    out.mkdir(mode=0o700, parents=True)
    _write(out / "strict.json", strict)
    return _publish(
        out,
        rows,
        {"historical": answers},
        {"scores": SCORES, "ranking": RANKING, "correct": correct, "complete_proof": proofs},
    )


def pair(data: Path, paired: Path, out: Path, baseline: Transport, candidate: Transport, budget: Budget):
    models = [baseline.model, candidate.model]
    if any(not m or m.strip() != m for m in models) or len(set(models)) != 2:
        raise ValueError("Expected distinct model identities")
    rows, packets = _freeze(data, paired)
    config = {
        "corpus": HASHES[FULL],
        "ranking": RANKING,
        "reader": FROZEN,
        "settings": SETTINGS,
        "models": models,
        "budget": asdict(budget),
        "evidence": digest([p.scope for p in packets]),
    }
    out.mkdir(mode=0o700, parents=True)
    groups, usage = {}, {}
    for arm, transport in zip(PAIR, (baseline, candidate), strict=True):
        ledger = out / (arm + ".sqlite")
        ledger.touch(mode=0o600, exist_ok=False)
        with Journal(
            ledger, run=digest([config, arm]), model=transport.model, budget=budget, send=transport.send
        ) as journal:
            groups[arm] = [_read(journal, i, packet) for i, packet in enumerate(packets)]
            usage[arm] = journal.totals()
    return _publish(out, rows, groups, {"config": config, "usage": usage})


def _labels(path: Path, expected: dict[str, Answer]):
    labels = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            grade = Grade.model_validate(json.loads(line, object_pairs_hook=_unique))
            key = grade.question_id
            if key in labels or key not in expected or grade.hypothesis != expected[key].hypothesis:
                raise ValueError("Duplicate, foreign or mismatched result")
            labels[key] = grade.autoeval_label.label
    if labels.keys() != expected.keys():
        raise ValueError("Incomplete grades")
    return labels


def regrade(data: Path, run: Path, out: Path, *grades: Path):
    """Import one historical label file or both baseline and candidate label files."""
    arms = CONTROL if len(grades) == 1 else PAIR
    names = _files(arms)
    seals = json.loads((run / "seal.json").read_bytes(), object_pairs_hook=_unique)
    artifacts = {name: (run / name).read_bytes() for name in names}
    if seals != {name: sha256(body).hexdigest() for name, body in artifacts.items()}:
        raise ValueError("Changed or incomplete run")
    rows = dataset(data)
    ids = [r["question_id"] for r in rows]
    groups = json.loads(artifacts["answers.json"], object_pairs_hook=_unique)
    if set(groups) != set(arms):
        raise ValueError("Unexpected arms")
    summary, results, marks = {}, {key: {} for key in ids}, {}
    if arms == CONTROL:
        strict = json.loads(artifacts["strict.json"], object_pairs_hook=_unique)
        marks["strict"] = {k: s.get("correct", False) for k, s in zip(ids, strict, strict=True)}
        summary["strict"] = {
            "correct": sum(marks["strict"].values()),
            "complete_proof": sum(s.get("complete_proof", False) for s in strict),
        }
        for key in ids:
            results[key]["strict"] = marks["strict"][key]
    for arm, path in zip(arms, grades, strict=True):
        answers = [Answer.model_validate(item) for item in groups[arm]]
        if (
            any(a.ordinal != i for i, a in enumerate(answers))
            or _export(rows, answers) != artifacts[arm + ".jsonl"]
        ):
            raise ValueError("Changed hypothesis or order")
        expected = dict(zip(ids, answers, strict=True))
        raw = _labels(path, expected)
        marks[arm] = {}
        for key, answer in expected.items():
            hit = raw[key] and answer.missing is None and bool(answer.hypothesis.strip())
            marks[arm][key] = hit
            results[key][arm] = {"raw": raw[key], "operational": hit, "missing": answer.missing}
        hits = sum(marks[arm].values())
        summary[arm] = dict(
            **_counts(answers),
            raw_correct=sum(raw.values()),
            operational_correct=hits,
            raw_accuracy=sum(raw.values()) / len(ids),
            operational_accuracy=hits / len(ids),
        )
    before, after = marks.values()
    changes = {"win": 0, "loss": 0, "unchanged": 0}
    for key in ids:
        change = "unchanged" if before[key] == after[key] else "win" if after[key] else "loss"
        results[key]["change"] = change
        changes[change] += 1
    summary.update(total=len(ids), changes=changes, comparison=list(marks), source=digest(seals))
    out.mkdir(mode=0o700, parents=True)
    _write(out / "results.json", results)
    _write(out / "summary.json", summary)
    return summary
