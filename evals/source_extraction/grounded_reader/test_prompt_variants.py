"""Registration and exact-transport checks for the direct reader's opt-in prompts."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from memorii.core.prompts.render import PromptRenderer

from .models import Judgment, Observation, Original, Stage
from .transport import SCHEMAS, decode, prompt, render


def observation(stage: Stage) -> Observation:
    original = Original(
        source_id="s1", speaker="Alba", text="El concierto será el día nueve.",
        retained_at="2026-10-01T11:00:00+00:00", source_time=None, language="es", channel=None,
    )
    question = "¿Qué día es el concierto?"
    claim = Judgment(
        ordinal=1, part=1, statement="Será el día nueve.", verdict="supports",
        explanation="Alba indicó la fecha.", gap="", sources=("s1",), passages=(),
    )
    return Observation(
        question=question, reference_time=original.retained_at, messages=(original,), language="es",
        links=(), parts=(question,), statements=(), claims=(claim,) if stage == "passages" else (), candidates=(),
    )


@pytest.mark.parametrize("stage", ["draft", "passages"])
def test_variant_keeps_approved_inputs_and_validates_its_own_registration(stage: Stage):
    packet = observation(stage)
    upstream = ("previous",) if stage == "passages" else ()
    default = render(stage, packet, upstream)
    assert default == render(stage, packet, upstream, evidence_aware=False)
    candidate = render(stage, packet, upstream, evidence_aware=True)
    assert prompt(stage).version == "v1"
    contract = prompt(stage, evidence_aware=True)
    assert contract.version == "v2"
    assert candidate.registration_digest != default.registration_digest
    assert candidate.system != default.system
    assert candidate.user == default.user and candidate.upstream == default.upstream
    assert candidate.schema is default.schema
    assert contract.output_schema == prompt(stage).output_schema
    assert contract.input_schema == prompt(stage).input_schema
    assert contract.redaction == prompt(stage).redaction
    if stage == "draft":
        reply = observation("passages").claims[0].model_dump(mode="json", exclude={"passages"})
    else:
        step = {"source": "s1", "quote": packet.messages[0].text, "premise": "Alba indicó la fecha."}
        reply = {"ordinal": 1, "evidence": [step]}
    raw = json.dumps({"claims": [reply]}).encode()
    assert decode(candidate, raw) == decode(default, raw)
    for request in (
        replace(candidate, registration_digest=default.registration_digest),
        replace(default, registration_digest=candidate.registration_digest),
        replace(candidate, registration_digest="unregistered"),
    ):
        with pytest.raises(ValueError, match="Changed registration"):
            decode(request, raw)
    with pytest.raises(ValueError, match="Invalid response structure"):
        decode(candidate, json.dumps({"claims": [dict(reply, extra=1)]}).encode())
    with pytest.raises(ValueError, match="Incomplete"):
        decode(candidate, json.dumps({"claims": [reply, reply]}).encode())

    unsafe = packet.model_dump(mode="json")
    unsafe["messages"][0].update(api_key="sensitive", expected_answer="oracle", judge_outputs=["hidden"])
    rendered = PromptRenderer().render(contract=contract, variables={"observation": unsafe})
    assert rendered.user == candidate.user
    unsafe["messages"][0]["expected_ids"] = ["internal"]
    with pytest.raises(ValueError):
        PromptRenderer().render(contract=contract, variables={"observation": unsafe})


def test_only_drafting_and_passage_construction_change():
    for stage in SCHEMAS:
        if stage not in ("draft", "passages"):
            assert render(stage, observation(stage), (), evidence_aware=True) == render(stage, observation(stage), ())
