"""Render private, registered evaluation contracts and check complete response batches."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import get_args

from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer
from memorii.core.prompts.runtime_manifest import (
    PromptOwner,
    PromptSemanticContract,
    _registration,
)

from .models import (
    Chains,
    Challenges,
    Comparisons,
    Drafts,
    Event,
    Input,
    Lineages,
    Locations,
    Observation,
    Request,
    Reviews,
    Stage,
    Timeline,
    TimelineInput,
    TimelineObservation,
    Trial,
)
from .timeline import locate, organize

Reply = Drafts | Chains | Reviews | Comparisons | Lineages | Challenges | Timeline | Locations
SCHEMAS: dict[Stage, type[Reply]] = {
    "locate": Locations,
    "timeline": Timeline,
    "draft": Drafts,
    "passages": Chains,
    "review": Reviews,
    "clock": Comparisons,
    "continuity": Lineages,
    "opposition": Challenges,
}


@lru_cache(typed=True)
def prompt(stage: Stage, *, evidence_aware: bool = False, trial: Trial | None = None) -> RegisteredPromptContract:
    if type(evidence_aware) is not bool or (
        trial is not None and (not evidence_aware or trial not in get_args(Trial))
    ):
        raise ValueError("Invalid reader prompt selection")
    version = "v2" if evidence_aware and stage in ("draft", "passages") else "v1"
    if stage == "draft" and trial:
        version = {"minimal": "v3", "timeline": "v4", "combined": "v5"}[trial]
    elif stage == "passages" and trial in ("minimal", "combined"):
        version = "v3"
    ref = f"message_{stage}:{version}"
    owner = PromptOwner.MEANING_PROBE
    registration = _registration(ref, owner, semantic_contract=PromptSemanticContract.NONE)
    registry = PromptRegistry(prompt_root=Path(__file__).parent / "prompts", registrations={ref: registration})
    return registry.load(ref, owner=owner, output_model=SCHEMAS[stage])


def render(
    stage: Stage, visible: Observation, upstream: tuple[str, ...], *, evidence_aware: bool = False,
    trial: Trial | None = None,
) -> Request:
    contract = prompt(stage, evidence_aware=evidence_aware, trial=trial)
    timed = stage == "draft" and trial in ("timeline", "combined")
    if timed != isinstance(visible, TimelineObservation):
        raise ValueError("Unexpected timeline input")
    envelope = TimelineInput(observation=visible) if isinstance(visible, TimelineObservation) else Input(observation=visible)
    variables = envelope.model_dump(mode="json")
    rendered = PromptRenderer().render(contract=contract, variables=variables)
    if json.loads(rendered.user) != variables["observation"]:
        raise ValueError("Evidence changed during rendering")
    return Request(stage, rendered.system, rendered.user, SCHEMAS[stage], contract.registration_digest, upstream)


def _unique(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate key")
    return result


def _unsupported_number(_: str) -> None:
    raise ValueError("Expected only integer ordinals")


_PROFILES: tuple[tuple[bool, Trial | None], ...] = (
    (False, None), (True, None), (True, "minimal"), (True, "timeline"), (True, "combined"),
)


def decode(request: Request, raw: bytes) -> Reply:
    """Validate before receipting a response. Proof semantics are checked per claim separately."""
    schema = SCHEMAS[request.stage]
    # Match the registered input shape as well as the output type and prompt text.
    for aware, trial in _PROFILES:
        contract = prompt(request.stage, evidence_aware=aware, trial=trial)
        if contract.registration_digest == request.registration_digest:
            break
    else:
        raise ValueError("Changed registration")
    if request.stage == "draft" and trial in ("timeline", "combined"):
        timed = TimelineObservation.model_validate_json(request.user)
        original = Observation.model_validate(timed.model_dump(exclude={"history"}))
        events = tuple(Event.model_validate(c.model_dump(include=set(Event.model_fields))) for c in timed.history)
        visible = organize(original, Timeline(events=events))
    else:
        visible = Observation.model_validate_json(request.user)
    if request != render(request.stage, visible, request.upstream, evidence_aware=aware, trial=trial):
        raise ValueError("Changed registration")
    if not isinstance(raw, bytes):
        raise ValueError("Expected UTF-8 response bytes")
    try:
        json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_float=_unsupported_number,
            parse_constant=_unsupported_number,
        )
        parsed = schema.model_validate_json(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid response structure") from exc
    if isinstance(parsed, Locations):
        locate(visible, parsed)
    elif isinstance(parsed, Timeline):
        organize(visible, parsed)
    elif isinstance(parsed, Drafts):
        expected = len(visible.statements) if visible.statements else len(parsed.claims)
        for item in parsed.claims:
            if not item.statement.strip() or item.part > len(visible.parts) or not item.explanation.strip():
                raise ValueError("Invalid draft claim")
            if visible.statements and (
                item.ordinal > expected
                or item.statement != visible.statements[item.ordinal - 1]
                or item.part != (1 if len(visible.parts) == 1 else item.ordinal)
            ):
                raise ValueError("Changed statement")
        if sorted(c.ordinal for c in parsed.claims) != list(range(1, expected + 1)):
            raise ValueError("Incomplete draft")
    elif isinstance(parsed, Comparisons):
        observed = sorted((r.ordinal, r.candidate) for r in parsed.choices)
        if observed != [(c.ordinal, p.candidate) for c in visible.claims for p in visible.candidates]:
            raise ValueError("Incomplete temporal assignments")
    elif sorted(c.ordinal for c in parsed.claims) != [c.ordinal for c in visible.claims]:
        raise ValueError("Incomplete batch")
    return parsed
