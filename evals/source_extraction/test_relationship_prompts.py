from __future__ import annotations

import json
from collections.abc import Callable

import pytest
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion import context_prompts
from memorii.core.semantic_ingestion.relationship_prompts import (
    PAIR_LIMIT,
    parse_catalogue,
    parse_frames,
    parse_links,
    parse_project,
    parse_types,
    relationship_contract,
    render_relationship,
)
from pydantic import ValidationError


def test_catalogue_render_and_strict_decode() -> None:
    observation = {"source_text": "Ana mira el faro.", "mentions": [], "suggestions": [], "context": []}
    rendered = render_relationship("catalogue", observation)
    assert json.loads(rendered.user) == observation
    assert relationship_contract("catalogue").model_defaults.max_tokens == 3072
    assert parse_catalogue('{"mentions":[{"quote":"Ana","occurrence":1,"label":null}]}').mentions[0].quote == "Ana"
    with pytest.raises(ValidationError):
        parse_catalogue('{"mentions":[{"quote":"Ana","occurrence":1}]}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        parse_catalogue('{"mentions":[],"mentions":[]}')
    with pytest.raises(ValueError, match="sanitization"):
        render_relationship("catalogue", {**observation, "api_key": "secret"})
    with pytest.raises(ValueError):
        render_relationship("catalogue", {**observation, "mentions": [{"quote": "Ana"}]})


def test_links_render_and_strict_decode() -> None:
    observation = {"source_text": "Ana mira el faro.", "mentions": [], "context": []}
    assert json.loads(render_relationship("links", observation).user) == observation
    link = {"subject": 1, "object": 2, "predicate": "mira", "evidence": "Ana mira el faro.",
            "occurrence": 1, "polarity": "positive", "modality": "asserted", "attribution": None}
    assert parse_links(json.dumps({"relationships": [link]})).relationships[0].object == 2
    for invalid in ({**link, "attribution": 65}, {**link, "subject": 0}, {**link, "modality": "guessed"}):
        with pytest.raises(ValidationError):
            parse_links(json.dumps({"relationships": [invalid]}))
    with pytest.raises(ValidationError):
        parse_links(json.dumps({"relationships": [link] * 49}))
    with pytest.raises(ValueError, match="unsupported"):
        relationship_contract("other")


def test_guidance_uses_registered_open_link_and_normalization_contracts() -> None:
    guided = relationship_contract("guided")
    refine = relationship_contract("refine")
    links = relationship_contract("links")
    normalize = context_prompts.context_contract("normalize")
    assert guided.output_schema == links.output_schema
    assert refine.input_schema == normalize.input_schema
    assert refine.output_schema == normalize.output_schema
    for contract, ref in ((guided, "guided_relationships:v1"), (refine, "semantic_refinement:v1")):
        assert contract.runtime_registration.prompt_ref == ref
        assert contract.runtime_registration.owning_adapter == PromptOwner.STANZA_ONLY_LUNA_TRANSPORT
        assert contract.model_defaults.max_tokens == 3072
        assert contract.model_defaults.timeout_seconds == 30
        assert contract.registration_digest not in {links.registration_digest, normalize.registration_digest}
    for stage in ("guided_relationships:v2", "semantic_refinement:v1", "refined"):
        with pytest.raises(ValueError, match="unsupported"):
            relationship_contract(stage)


def test_guided_pairs_are_bounded_and_do_not_constrain_the_answer() -> None:
    mentions = [{"index": i, "quote": f"tile-{i}", "occurrence": 1, "label": None}
                for i in range(1, 65)]
    text = "tile-1 borders tile-2. " + " ".join(f"tile-{i}" for i in range(3, 65))
    pairs = [{"left": 64, "right": i} for i in range(1, 17)]
    observation = {"source_text": text, "mentions": mentions, "pairs": pairs, "context": []}
    assert len(pairs) == PAIR_LIMIT
    rendered = render_relationship("guided", observation)
    assert json.loads(rendered.user) == observation
    link = {"subject": 1, "object": 2, "predicate": "borders", "evidence": "tile-1 borders tile-2.",
            "occurrence": 1, "polarity": "positive", "modality": "asserted", "attribution": None}
    assert parse_links(json.dumps({"relationships": [link]})).relationships[0].predicate == "borders"
    assert parse_links('{"relationships":[]}').relationships == []
    with pytest.raises(ValueError):
        render_relationship("guided", {**observation, "pairs": [*pairs, {"left": 64, "right": 17}]})
    with pytest.raises(ValueError):
        render_relationship("links", observation)


def test_guided_rejects_unbound_duplicate_and_malformed_pairs() -> None:
    mentions = [{"index": 1, "quote": "Rosa", "occurrence": 1, "label": None},
                {"index": 2, "quote": "cello", "occurrence": 1, "label": None}]
    base = {"source_text": "Rosa tunes the cello.", "mentions": mentions, "context": []}
    pair = {"left": 1, "right": 2}
    with pytest.raises(ValueError):
        render_relationship("guided", base)
    for invalid in ([pair, pair], [pair, {"left": 2, "right": 1}], [{"left": 1}],
                    [{"subject": 1, "object": 2}], [{**pair, "score": 1}]):
        with pytest.raises(ValueError):
            render_relationship("guided", {**base, "pairs": invalid})
    for left in (0, 2, 3, 65, 1.0, "1", True, float("nan")):
        with pytest.raises(ValueError):
            render_relationship("guided", {**base, "pairs": [{**pair, "left": left}]})
    for invalid_row in ({**mentions[0], "index": 2}, {**mentions[0], "occurrence": 1.0}):
        with pytest.raises(ValueError):
            render_relationship("guided", {**base, "mentions": [invalid_row, mentions[1]], "pairs": [pair]})
    with pytest.raises(ValueError, match="sanitization"):
        render_relationship("guided", {**base, "pairs": [{**pair, "Hidden-Ids": [1]}]})


def test_refine_round_trip_and_strict_decisions() -> None:
    source = "Luz pinta el mural."
    entities = [{"index": 1, "quote": "Luz", "occurrence": 1, "type_label": None},
                {"index": 2, "quote": "mural", "occurrence": 1, "type_label": None}]
    link = {"index": 1, "subject": "Luz", "subject_occurrence": 1, "object": "mural",
            "object_occurrence": 1, "predicate": "hace", "polarity": "positive", "modality": "asserted",
            "basis": "direct", "attribution": None, "interval": {"precision": "unknown", "start": None, "end": None},
            "evidence": source}
    hint = {"name": "Luz", "type_label": "persona", "predicates": ["pinta"]}
    observation = {"source_text": source, "entities": entities, "relationships": [link], "context": [hint]}
    assert json.loads(render_relationship("refine", observation).user) == observation
    with pytest.raises(ValueError, match="sanitization"):
        render_relationship("refine", {**observation, "context": [{**hint, "Api-Key": "private"}]})
    for invalid in ({**link, "subject_occurrence": 1.0}, {**link, "index": 2},
                    {**link, "interval": {"precision": "unknown"}}, {**link, "member_id": "hidden"}):
        with pytest.raises(ValueError):
            render_relationship("refine", {**observation, "relationships": [invalid]})
    decision = {"index": 1, "label": "pinta", "reverse": False}
    reply = {"entities": [{"index": 1, "label": None}, {"index": 2, "label": "obra de arte"}],
             "relationships": [decision]}
    assert context_prompts.parse_normalization(json.dumps(reply)).model_dump(mode="json") == reply
    for invalid_row in ({"index": 1, "label": None}, {**decision, "index": True},
                        {**decision, "reverse": 0}, {**decision, "predicate": "pinta"}):
        with pytest.raises(ValidationError):
            context_prompts.parse_normalization(json.dumps({**reply, "relationships": [invalid_row]}))
    with pytest.raises(ValidationError):
        context_prompts.parse_normalization(json.dumps({**reply, "relationships": [decision] * 65}))


@pytest.mark.parametrize("parse", [parse_links, context_prompts.parse_normalization])
def test_guidance_rejects_duplicate_and_nonfinite_json(parse: Callable[[str], object]) -> None:
    with pytest.raises(ValueError, match="duplicate JSON key"):
        parse('{"relationships":[{"index":1,"index":2}]}')
    with pytest.raises(ValueError, match="nonfinite JSON number"):
        parse('{"relationships":[{"index":Infinity}]}')


@pytest.mark.parametrize(("parse", "key"), [
    (parse_types, "entities"), (parse_frames, "frames"), (parse_project, "relationships"),
])
def test_experiment_replies_require_one_literal_json_object(parse: Callable[[str], object], key: str) -> None:
    with pytest.raises(ValueError, match="duplicate JSON key"):
        parse(f'{{"{key}":[], "{key}":[]}}')
    with pytest.raises(ValueError, match="nonfinite JSON number"):
        parse(f'{{"{key}":[NaN]}}')
    with pytest.raises(ValidationError):
        parse(json.dumps({"reply": {key: []}}))


def test_experiment_registrations_and_budgets() -> None:
    refs = {"types": "mention_typing:v1", "frames": "proposition_frames:v1", "project": "proposition_links:v1"}
    contracts = [relationship_contract(stage) for stage in refs]
    assert len({contract.registration_digest for contract in contracts}) == 3
    for contract, ref in zip(contracts, refs.values(), strict=True):
        assert contract.runtime_registration.prompt_ref == ref
        assert contract.runtime_registration.owning_adapter == PromptOwner.STANZA_ONLY_LUNA_TRANSPORT
        assert contract.model_defaults.max_tokens == 3072
        assert contract.model_defaults.timeout_seconds == 30
        with pytest.raises(ValueError, match="unsupported"):
            relationship_contract(ref)
    assert relationship_contract("frames").input_schema == relationship_contract("links").input_schema


def test_types_preserve_fixed_mentions_and_exclude_relationships() -> None:
    entity = {"index": 1, "quote": "lens", "occurrence": 1, "type_label": None}
    hint = {"name": "lens", "type_label": "optical element", "predicates": []}
    observation = {"source_text": "The lens focuses light.", "entities": [entity], "context": [hint]}
    assert json.loads(render_relationship("types", observation).user) == observation
    for extra in ({"relationships": []}, {"entities": [{**entity, "index": 2}]},
                  {"entities": [{**entity, "occurrence": 1.0}]}, {"context": [{**hint, "api_key": "private"}]}):
        with pytest.raises(ValueError):
            render_relationship("types", {**observation, **extra})
    decision = {"index": 1, "label": "optical element"}
    for label in (None, "optical element"):
        reply = {"entities": [{**decision, "label": label}]}
        assert parse_types(json.dumps(reply)).model_dump(mode="json") == reply
    for invalid in ({"index": 1}, {**decision, "index": True}, {**decision, "index": 1.0},
                    {**decision, "label": 5}, {**decision, "label": "x" * 161}, {**decision, "quote": "lens"}):
        with pytest.raises(ValidationError):
            parse_types(json.dumps({"entities": [invalid]}))
    for invalid_reply in ({"entities": [decision] * 65}, {"entities": [decision], "relationships": []}):
        with pytest.raises(ValidationError):
            parse_types(json.dumps(invalid_reply))


def test_frame_to_projection_preserves_catalogue_positions_and_rejects_malformed_inputs() -> None:
    source = "Paz dice que el prisma no dispersa la luz."
    mentions = [{"index": i, "quote": quote, "occurrence": 1, "label": None}
                for i, quote in enumerate(("Paz", "prisma", "luz"), 1)]
    observation = {"source_text": source, "mentions": mentions, "context": []}
    assert json.loads(render_relationship("frames", observation).user) == observation
    participants = [{"index": 2, "role": "disperser"}, {"index": 3, "role": "beam"}, {"index": 1, "role": "speaker"}]
    frame = {"evidence": source, "occurrence": 1, "participants": participants}
    frames = parse_frames(json.dumps({"frames": [frame]}))
    project = {**observation, "frames": [item.model_dump(mode="json") for item in frames.frames]}
    assert json.loads(render_relationship("project", project).user) == {**observation, "frames": [frame]}
    for stage, wire in (("frames", observation), ("project", project)):
        for invalid in ({"index": 1.0}, {"occurrence": 1.0}, {"index": 2}, {"Hidden-Ids": [1]}):
            with pytest.raises(ValueError):
                render_relationship(stage, {**wire, "mentions": [{**mentions[0], **invalid}, *mentions[1:]]})
    with pytest.raises(ValueError):
        render_relationship("frames", project)
    with pytest.raises(ValueError):
        render_relationship("project", observation)
    for invalid in ({"index": 1.0}, {"index": 4}, {"index": 2}, {"token": "private"}):
        bad = {**frame, "participants": [*participants[:2], {**participants[2], **invalid}]}
        with pytest.raises(ValueError):
            render_relationship("project", {**project, "frames": [bad]})


def test_frames_require_literal_shapes_and_bounded_participants() -> None:
    participant = {"index": 1, "role": "artist"}
    pair = [participant, {"index": 2, "role": "work"}]
    frame = {"evidence": "Faye drew the mural.", "occurrence": 1, "participants": pair}
    assert parse_frames('{"frames":[]}').frames == []
    for invalid in ({"occurrence": 0}, {"occurrence": 1.0}, {"index": 1},
                    {"evidence": ""}, {"participants": [participant]}, {"participants": [participant] * 17}):
        with pytest.raises(ValidationError):
            parse_frames(json.dumps({"frames": [{**frame, **invalid}]}))
    for invalid in ({"index": 65}, {"index": 1.0}, {"role": ""}, {"role": "x" * 161}, {"role": 3}, {"id": 1}):
        with pytest.raises(ValidationError):
            parse_frames(json.dumps({"frames": [{**frame, "participants": [{**participant, **invalid}, pair[1]]}]}))
    with pytest.raises(ValidationError):
        parse_frames(json.dumps({"frames": [frame] * 25}))


def test_projection_requires_force_and_frame_and_cannot_rewrite_evidence() -> None:
    link = {"frame": 1, "subject": 2, "object": 3, "predicate": "dispersa",
            "polarity": "negative", "modality": "reported", "attribution": 1}
    reply = {"relationships": [link]}
    assert parse_project(json.dumps(reply)).model_dump(mode="json") == reply
    assert parse_project('{"relationships":[]}').relationships == []
    for field in link:
        with pytest.raises(ValidationError):
            parse_project(json.dumps({"relationships": [{k: v for k, v in link.items() if k != field}]}))
    for invalid in ({"frame": 0}, {"frame": 25}, {"frame": True}, {"frame": 1.0}, {"subject": 0},
                    {"object": 65}, {"predicate": ""}, {"attribution": 1.0}, {"modality": "suggested"},
                    {"polarity": "?"}, {"evidence": "another passage"}, {"occurrence": 2}):
        with pytest.raises(ValidationError):
            parse_project(json.dumps({"relationships": [{**link, **invalid}]}))
    with pytest.raises(ValidationError):
        parse_project(json.dumps({"relationships": [link] * 49}))
