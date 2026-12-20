"""Isolate post-seal semantic grading from ordinary retrieval and reading."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from grounded_reader.models import Reading
from pydantic import BaseModel, ConfigDict

from memorii.core.prompts.registry import PromptRegistry
from memorii.core.prompts.render import PromptRenderer
from memorii.core.prompts.runtime_manifest import PromptOwner, PromptSemanticContract, _registration


class Assessment(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    correct: bool
    grounded: bool
    abstained: bool
    reason: str


@dataclass(frozen=True)
class GradeRequest:
    system: str
    user: str
    registration_digest: str
    schema: type[BaseModel] = Assessment
    stage: str = "assess"
    upstream: tuple[str, ...] = ()


@lru_cache
def contract():
    name = "transfer_assessment:v1"
    owner = PromptOwner.MEANING_PROBE
    spec = _registration(name, owner, semantic_contract=PromptSemanticContract.NONE)
    return PromptRegistry(prompt_root=Path(__file__).parent / "prompts", registrations={name: spec}).load(
        name, owner=owner, output_model=Assessment
    )


def check(data):
    def unique(entries):
        if len(dict(entries)) != len(entries):
            raise ValueError("Duplicate grader member")
        return dict(entries)
    result = Assessment.model_validate(json.loads(data.decode(), object_pairs_hook=unique))
    if not result.reason.strip():
        raise ValueError("No grading reason")
    return result


def assessment(row, reading: Reading, originals):
    if not reading.complete:
        raise ValueError("Cannot grade missing reading")
    sources = {m.source_id: m for m in originals}
    answer = []
    for item in reading.judgments:
        quotes = []
        if set(item.sources) != {p.source for p in item.passages}:
            raise ValueError("Unbound source")
        for p in item.passages:
            original = sources[p.source]
            raw = original.text.encode()
            if not (0 <= p.start < p.end <= len(raw) and raw[p.start:p.end] == p.quote.encode()):
                raise ValueError("Unbound citation")
            quotes.append(dict(speaker=original.speaker, recorded=original.retained_at.isoformat(), quote=p.quote))
        answer.append(dict(statement=item.statement, verdict=item.verdict, explanation=item.explanation,
                           missing=item.gap, quotes=quotes))
    visible = dict(question=row["question"], reference_time=row["question_date"], task=row["question_type"],
                   reference=str(row["answer"]), unanswerable=row["question_id"].endswith("_abs"),
                   answer=json.dumps(answer, ensure_ascii=False))
    registration = contract()
    result = PromptRenderer().render(contract=registration, variables={"observation": visible})
    if json.loads(result.user) != visible:
        raise ValueError("Grader input changed during rendering")
    return GradeRequest(result.system, result.user, registration.registration_digest)
