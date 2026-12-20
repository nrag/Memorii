"""Plan one grounded search over the ranked original messages."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from evidence_reading.attempts import Journal
from memorii.core.prompts.registry import PromptRegistry
from memorii.core.prompts.render import PromptRenderer
from memorii.core.prompts.runtime_manifest import (
    PromptOwner,
    PromptSemanticContract,
    _registration,
)
from memorii.core.retrieval.indexed_search import SearchPlan
from memorii.core.retrieval.message_records import Message, digest
from pydantic import BaseModel, ConfigDict


class Output(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    decision: Literal["satisfied", "unsupported", "search"]
    need: int
    gap: str
    query: str
    anchor: str
    source_id: str


@dataclass(frozen=True)
class Request:
    system: str
    user: str
    registration_digest: str
    schema: type[BaseModel] = Output
    stage: str = "plan"
    upstream: tuple[str, ...] = ()


@lru_cache
def registration():
    name = "message_follow_up:v1"
    owner = PromptOwner.MEANING_PROBE
    spec = _registration(name, owner, semantic_contract=PromptSemanticContract.NONE)
    return PromptRegistry(
        prompt_root=Path(__file__).parent / "prompts", registrations={name: spec}
    ).load(name, owner=owner, output_model=Output)


def _unique(entries):
    if len(dict(entries)) != len(entries):
        raise ValueError("Duplicate planner member")
    return dict(entries)


def _parse(raw: bytes) -> Output:
    json.loads(raw.decode(), object_pairs_hook=_unique)
    return Output.model_validate_json(raw)


def plan(
    journal: Journal,
    identity: str,
    clock: str,
    needs: tuple[str, ...],
    originals: tuple[Message, ...],
) -> SearchPlan | None:
    if not needs:
        raise ValueError("Missing question")
    visible = {
        "question": needs[0],
        "parts": [{"need": i, "text": value} for i, value in enumerate(needs[1:], 1)],
        "clock": clock,
        "originals": [
            {
                "source_id": m.source_id,
                "text": m.text,
                "speaker": m.speaker,
                "retained_at": m.retained_at.isoformat(),
                "source_time": m.source_time.isoformat() if m.source_time else None,
                "channel": m.channel,
                "language": m.language,
            }
            for m in originals
        ],
    }
    contract = registration()
    rendered = PromptRenderer().render(
        contract=contract, variables={"observation": visible}
    )
    if json.loads(rendered.user) != visible:
        raise ValueError("Planner input changed during rendering")
    scope = digest([identity, clock, list(needs), [m.version for m in originals]])
    raw = journal.request(
        scope,
        Request(rendered.system, rendered.user, contract.registration_digest),
        _parse,
    )
    if raw is None:
        return None
    return SearchPlan(**_parse(raw).model_dump())
