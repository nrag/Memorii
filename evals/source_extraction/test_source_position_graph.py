import json
from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate
from memorii.core.semantic_ingestion.stanza_only_position_graph import (
    position_graph_candidate,
    render_position_graph_prompt,
)


def span(source, text, start=0):
    offset = source.index(text, start)
    return {"start": offset, "end": offset + len(text)}


def graph():
    return {"mentions": [], "relationships": [], "action_states": [], "corrections": [], "retractions": []}


def candidate(source, proposal):
    digest = sha256(source.encode()).hexdigest()
    return create_stanza_only_candidate(
        source_id="source",
        source_digest=digest,
        source_text=source,
        source_start=0,
        source_end=len(source),
        language="en",
        selection_digest="0" * 64,
        origin="luna",
        proposal=proposal,
    )


def test_position_projection_and_binding():
    source = "Ana approved Sol. Later Ana approved Luz."
    data = graph()
    data["mentions"] = [
        {"span": span(source, text, start), "type": "person"}
        for text, start in [("Ana", 0), ("Sol", 0), ("Ana", 5), ("Luz", 0)]
    ]
    data["relationships"] = [
        {
            "subject": 3,
            "object": 4,
            "predicate": "approved",
            "assertion": span(source, "Later Ana approved Luz"),
            "cue": span(source, "approved", 20),
            "polarity": "positive",
            "commitment": "asserted",
            "attribution": None,
            "times": [],
        }
    ]
    seen = []
    proposal, rejected, bindings = position_graph_candidate(json.dumps(data), source=source, received=seen.append)
    assert len(seen) == 1 and not rejected
    bound = candidate(source, proposal)
    assert bindings.verify(bound)
    assert not bindings.verify(bound.model_copy(update={"quotes": bound.quotes[:-1]}))
    assert not bindings.verify(bound.model_copy(update={"quotes": bound.quotes + bound.quotes[:1]}))


def test_nested_group_atomic_and_original_ordinals():
    source = "Ana approved Sol; correction Ana approved Luz."
    data = graph()
    data["mentions"] = [
        {"span": span(source, x, start), "type": None} for x, start in [("Ana", 0), ("Sol", 0), ("Ana", 5), ("Luz", 0)]
    ]

    def fact(subject, obj, assertion, cue_start):
        return {
            "subject": subject,
            "object": obj,
            "predicate": "approved",
            "assertion": span(source, assertion),
            "cue": span(source, "approved", cue_start),
            "polarity": "positive",
            "commitment": "asserted",
            "attribution": None,
            "times": [],
        }

    old = fact(1, 2, "Ana approved Sol", 0)
    new = fact(3, 4, "Ana approved Luz", 20)
    data["corrections"] = [
        {"assertion": span(source, source), "cue": span(source, "correction"), "corrected": old, "replacement": new}
    ]
    data["retractions"] = [{"assertion": span(source, source), "cue": span(source, "correction"), "retracted": old}]
    data["action_states"] = [
        {
            "logical": 1,
            "assertion": span(source, "Ana approved Luz"),
            "action": span(source, "approved", 20),
            "state": "complete",
            "state_cue": span(source, "approved", 20),
            "roles": [
                {
                    "label": "actor",
                    "endpoint_kind": "actor",
                    "participants": [{"mention": 3, "grounding": span(source, "Ana", 5)}],
                }
            ],
            "times": [],
        }
    ]
    proposal, rejected, bindings = position_graph_candidate(json.dumps(data), source=source)
    assert not rejected and bindings.verify(candidate(source, proposal))
    data["corrections"][0]["replacement"]["cue"] = span(source, "approved")
    proposal, rejected, bindings = position_graph_candidate(json.dumps(data), source=source)
    assert [r.local_id for r in rejected] == ["correction:1"]
    assert not proposal.corrections and proposal.retractions and bindings.verify(candidate(source, proposal))


@pytest.mark.parametrize(
    "text",
    [
        '{"mentions":[],"mentions":[],"relationships":[],"action_states":[],"corrections":[],"retractions":[]}',
        json.dumps({**graph(), "mentions": [{"span": {"start": True, "end": 1}, "type": None}]}),
        json.dumps({**graph(), "extra": []}),
        json.dumps(graph()) + " trailing",
        "NaN",
    ],
)
def test_invalid_envelopes(text):
    with pytest.raises(ValueError):
        position_graph_candidate(text, source="abc")


def test_ambiguous_and_limits():
    data = graph()
    data["mentions"] = [{"span": {"start": 1, "end": 2}, "type": None}]
    with pytest.raises(ValueError):
        position_graph_candidate(json.dumps(data), source="aaa")
    with pytest.raises(ValueError):
        render_position_graph_prompt("a" * 2049)
    with pytest.raises(ValueError):
        render_position_graph_prompt("." * 513)
    source = "á\u0301  中文🙂\r\n!"
    fragments = json.loads(render_position_graph_prompt(source).user)
    assert "".join(x[1] for x in fragments) == source
    assert all(source[start : start + len(value)] == value for start, value in fragments)


def test_invalid_reference_does_not_discard_independent_members():
    source = "Ana meets Luz."
    data = graph()
    data["mentions"] = [{"span": span(source, x), "type": None} for x in ("Ana", "Luz")]
    data["relationships"] = [
        {
            "subject": 1,
            "object": 3,
            "predicate": "meets",
            "assertion": span(source, source),
            "cue": span(source, "meets"),
            "polarity": "positive",
            "commitment": "asserted",
            "attribution": None,
            "times": [],
        }
    ]
    proposal, rejected, bindings = position_graph_candidate(json.dumps(data), source=source)
    assert len(proposal.mentions) == 2 and not proposal.facts
    assert [item.local_id for item in rejected] == ["relationship:1"]
    assert bindings.verify(candidate(source, proposal))


def test_limits_and_invalid_names():
    assert len(json.loads(render_position_graph_prompt("." * 512).user)) == 512
    assert render_position_graph_prompt("a" * 2048)
    data = graph()
    data["mentions"] = [{"span": {"start": 0, "end": 1}, "type": "x"} for _ in range(65)]
    with pytest.raises(ValueError):
        position_graph_candidate(json.dumps(data), source="a")
    for name in (" ", "x" * 129, "x\u0000"):
        data["mentions"] = [{"span": {"start": 0, "end": 1}, "type": name}]
        with pytest.raises(ValueError):
            position_graph_candidate(json.dumps(data), source="a")
    with pytest.raises(ValueError):
        position_graph_candidate(" " * 65537, source="a")


def test_sanitizer_changes_deny_fragmentation(monkeypatch):
    from memorii.core.semantic_ingestion import stanza_only_position_graph as codec

    original = codec.redact_variables

    def redacting(*, variables, policy, forbidden_input_fields):
        if "source" in variables:
            return {"source": "[REDACTED]"}
        return original(variables=variables, policy=policy, forbidden_input_fields=forbidden_input_fields)

    monkeypatch.setattr(codec, "redact_variables", redacting)
    with pytest.raises(ValueError, match="sanitization"):
        render_position_graph_prompt("secret text")
