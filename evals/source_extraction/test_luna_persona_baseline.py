from __future__ import annotations

import json
import sys
from types import ModuleType, SimpleNamespace

from luna_persona_baseline import (
    PERSONA_PROMPT_DIGEST,
    persona_baseline,
    persona_sdk_factory,
)
from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
    StanzaOnlyLunaTransport,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1


def test_production_transport_sends_the_historical_persona_packet():
    contract, examples = persona_baseline()
    assert contract.registration_digest == PERSONA_PROMPT_DIGEST
    assert len(examples) == 16

    sent = []
    source = "Sal met Dhara."
    model = "controlled"

    def create(**wire):
        sent.append(wire)
        graph = {key: [] for key in contract.output_schema["required"]}
        return SimpleNamespace(status="completed", model=model, output=[], output_text=json.dumps(graph))

    def sdk_factory(**_):
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    transport = StanzaOnlyLunaTransport(
        model=model, is_authorized=lambda _: True, credential_resolver=lambda: "test-key",
        sdk_factory=persona_sdk_factory(contract, examples, sdk_factory),
    )
    request = StanzaOnlyRequestV1.for_source(
        source_id="note", source_digest="a" * 64, source_text=source,
        language="en", selection_digest="b" * 64,
    )
    result = transport(request, source_text=source, permit=lambda: True)
    assert result.dispatched and result.outcome == "abstained"
    wire, = sent
    assert wire["input"][0] == {"role": "system", "content": contract.system_template}
    assert tuple(wire["input"][1:-1]) == examples
    assert wire["input"][-1]["content"][0]["text"] == source
    assert wire["text"]["format"]["schema"] == contract.output_schema


def test_persona_baseline_pins_the_same_provider_endpoint(monkeypatch):
    calls = []

    def sdk(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(responses=SimpleNamespace())

    module = ModuleType("openai")
    module.OpenAI = sdk
    module.OpenAIError = RuntimeError
    monkeypatch.setitem(sys.modules, "openai", module)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid/v1")
    contract, examples = persona_baseline()
    persona_sdk_factory(contract, examples)(api_key="test-key", timeout=10.0, max_retries=0)
    assert calls == [{"api_key": "test-key", "base_url": "https://api.openai.com/v1",
                      "timeout": 10.0, "max_retries": 0}]
