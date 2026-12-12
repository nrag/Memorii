import json
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.contracts import (
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateBatch,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_contract
from memorii.core.semantic_ingestion.statement_extraction import (
    MentionSuggestion,
    build_suggestions,
    render_statement_prompt,
    statement_contract,
    validate_suggestions,
)


def batch(source, spans):
    mentions = tuple(
        ProviderMention(
            local_id=f"mention:{start}:{end}",
            mention_quote=source[start:end],
            mention_context_quote=source[start:end],
        )
        for start, end in spans
    )
    return StanzaCandidateBatch(
        language="es",
        source_digest=sha256(source.encode()).hexdigest(),
        analyzer_fingerprint="a" * 64,
        sentences=(),
        names=(),
        proposal=ProviderSemanticProposal(mentions=mentions, abstained=not mentions),
    )


def graph(entities):
    return json.dumps(
        {
            "entities": entities,
            "relationships": [],
            "action_states": [],
            "corrections": [],
            "retractions": [],
        }
    )


def entity(id, quote, occurrence):
    return {
        "id": id,
        "quote": quote,
        "occurrence": occurrence,
        "type": "person",
        "state": "none",
        "state_anchor": None,
        "state_evidence": None,
    }


def test_build_source_bound_suggestions_and_render():
    source = "Ana y Ana visitan Bogotá."
    suggestions = build_suggestions(batch(source, [(6, 9), (0, 3), (18, 24)]), source)
    assert suggestions == (
        MentionSuggestion(1001, "Ana", 1),
        MentionSuggestion(1002, "Ana", 2),
        MentionSuggestion(1003, "Bogotá", 1),
    )
    for mode in ("suggested", "events"):
        rendered = render_statement_prompt(mode, source, suggestions)
        assert json.loads(rendered.user) == {
            "source_text": source,
            "suggestions": [
                {"id": s.id, "quote": s.quote, "occurrence": s.occurrence}
                for s in suggestions
            ],
        }
        assert (
            statement_contract(mode).output_schema
            == luna_graph_contract().output_schema
        )
    validate_suggestions(
        graph([entity(1002, "Ana", 2), entity(3, "Bogotá", 1)]), suggestions
    )
    with pytest.raises(ValueError):
        build_suggestions(batch(source, []), source + "!")
    with pytest.raises(ValueError):
        render_statement_prompt(
            "suggested", source, (MentionSuggestion(1001, "Ana", 3),)
        )


def test_overlaps_and_cap():
    source = "aaa"
    # The adapter uses non-overlapping matches, so the second "aa" is not addressable.
    assert build_suggestions(batch(source, [(0, 2), (1, 3), (1, 2)]), source) == (
        MentionSuggestion(1001, "aa", 1),
        MentionSuggestion(1002, "a", 2),
    )
    source = " ".join(f"x{i}" for i in range(70))
    spans = [(m.start(), m.end()) for m in __import__("re").finditer(r"x\d+", source)]
    assert len(build_suggestions(batch(source, spans), source)) == 64


def test_reserved_bindings_and_strict_json():
    suggestions = (MentionSuggestion(1001, "Ana", 1),)
    for payload in (
        graph([entity(1001, "Ana", 2)]),
        graph([entity(1002, "Ana", 1)]),
        '{"entities":[],"entities":[],"relationships":[],"action_states":[],"corrections":[],"retractions":[]}',
        graph([]).replace("[]", "[NaN]", 1),
    ):
        with pytest.raises(ValueError):
            validate_suggestions(payload, suggestions)
    with pytest.raises(ValueError):
        statement_contract("observe")
