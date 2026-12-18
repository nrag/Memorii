"""Derive disposable discovery terms only from each eligible prefix."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from memorii.core.prompts.registry import PromptRegistry
from memorii.core.prompts.render import PromptRenderer
from memorii.core.prompts.runtime_manifest import PromptOwner, PromptSemanticContract, _registration
from memorii.core.retrieval.message_records import (
    Index,
    Mention,
    Message,
    Occurrence,
    Pair,
    Projection,
    ProjectionPolicy,
    prefix,
    publish,
)

from .attempts import Journal


class Closed(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Question(Closed):
    quote: str
    question: str
    answer: str
    context: tuple[str, ...]


class Entity(Closed):
    quote: str
    category: str
    confidence: int


class Output(Closed):
    pairs: tuple[Question, ...]
    entities: tuple[Entity, ...]


@dataclass(frozen=True)
class Generate:
    system: str
    user: str
    registration_digest: str
    schema: type[BaseModel] = Output
    upstream: tuple[str, ...] = ()
    stage: str = "hints"


@lru_cache
def registration():
    name = "message_discovery:v1"
    owner = PromptOwner.MEANING_PROBE
    item = _registration(name, owner, semantic_contract=PromptSemanticContract.NONE)
    return PromptRegistry(prompt_root=Path(__file__).parent / "prompts", registrations={name: item}).load(
        name, owner=owner, output_model=Output
    )


def _unique(entries):
    if len(dict(entries)) != len(entries):
        raise ValueError("Duplicate member")
    return dict(entries)


def _parse(raw: bytes) -> Output:
    json.loads(raw.decode(), object_pairs_hook=_unique)
    return Output.model_validate_json(raw)


def _spot(m: Message, quote: str) -> Occurrence:
    original, phrase = m.text.encode(), quote.encode()
    start = original.find(phrase)
    if start != original.rfind(phrase):
        start = -1
    return Occurrence(start, start + len(phrase), quote)


def _visible(m: Message) -> dict[str, str | None]:
    return dict(
        source=m.source_id,
        original=m.text,
        speaker=m.speaker,
        language=m.language,
        retained_at=m.retained_at.isoformat(),
    )


def build(messages: tuple[Message, ...], policy: ProjectionPolicy, journal: Journal) -> Index | None:
    contract = registration()
    if policy.prompt_digest != contract.registration_digest or policy.context_policy != "recent_ten":
        raise ValueError("Incompatible projection policy")
    rows = []
    for i, m in enumerate(messages):
        prior = messages[max(0, i - 10) : i]
        versions = {s.source_id: s.version for s in prior}
        visible = {"current": _visible(m), "context": [_visible(s) for s in prior]}
        req = PromptRenderer().render(contract=contract, variables={"observation": visible})
        if json.loads(req.user) != visible:
            return None
        population = prefix(policy, messages[: i + 1])
        raw = journal.request(population, Generate(req.system, req.user, policy.prompt_digest), _parse)
        if raw is None:
            return None
        reply = _parse(raw)
        pairs = tuple(
            Pair(_spot(m, p.quote), p.question, p.answer, tuple(versions.get(k, "") for k in p.context))
            for p in reply.pairs
        )
        mentions = tuple(
            Mention(_spot(m, e.quote), e.category, e.confidence / 100)
            for e in reply.entities
            if 0 <= e.confidence <= 100
        )
        rows.append(Projection(m.version, population, tuple(versions.values()), (), m.retained_at, pairs, mentions))
    return publish(policy, messages, tuple(rows))
