"""Open-label adaptation of the independently authored Luna demonstrations."""
from __future__ import annotations

import json
from importlib.resources import files

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import _Graph


def luna_graph_contract() -> RegisteredPromptContract:
    """Load prompt text, output schema, and policy as one registered contract."""
    return PromptRegistry().load("luna_graph_extraction:v1", owner=PromptOwner.STANZA_ONLY_LUNA_TRANSPORT,
                                 output_model=_Graph)


def render_luna_graph_prompt(source_text: str) -> RenderedPrompt:
    return PromptRenderer().render(contract=luna_graph_contract(), variables={"source_text": source_text})


# Compatibility exports are derived from the registered contract, never a
# second prompt or schema authority.
_REGISTERED = luna_graph_contract()
LUNA_GRAPH_PROMPT = _REGISTERED.system_template
LUNA_GRAPH_SCHEMA = _REGISTERED.output_schema
LUNA_GRAPH_EXAMPLE_ASSETS = (
    ("resources/luna_open_examples.v1.json", 10),
    ("resources/luna_planned_target_examples.v1.json", 2),
)


def luna_graph_examples() -> tuple[dict[str, str], ...]:
    """Load the versioned graph extraction examples in request order."""
    root = files("memorii.core.semantic_ingestion")
    messages = []
    for path, count in LUNA_GRAPH_EXAMPLE_ASSETS:
        values = json.loads(root.joinpath(path).read_text("utf-8"))
        if not isinstance(values, list) or len(values) != count:
            raise ValueError(f"Luna demonstration inventory is invalid: {path}")
        for item in values:
            graph = {**item["graph"], "action_states": [], "corrections": [], "retractions": []}
            messages.extend(({"role": "user", "content": item["source"]},
                             {"role": "assistant", "content": json.dumps(graph, ensure_ascii=False, separators=(",", ":"))}))
    return tuple(messages)
