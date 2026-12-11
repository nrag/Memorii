"""Controlled Luna requests use real permits and retain open proposal members."""
import json
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import ProviderEntityObject
from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
from memorii.core.semantic_ingestion.stanza_only_luna_transport import StanzaOnlyLunaTransport, open_graph_candidate
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1


def _output():
    def relation(identifier):
        return {"id": identifier, "label": "an-unseen-relationship", "subject_id": "s", "object_id": "o",
            "assertion_quote": "Lina met Vega", "anchor_quote": "met", "polarity": "positive",
            "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": []}
    return {"abstained": False, "mentions": [
        {"id": "s", "quote": "Lina", "context_quote": "Lina met Vega", "type_label": "unseen-type"},
        {"id": "o", "quote": "Vega", "context_quote": "Lina met Vega", "type_label": None}],
        "relationships": [relation("edge")], "literals": [],
        "action_states": [{"id": "action", "logical_action_id": "task", "action_anchor_quote": "met",
            "assertion_quote": "Lina met Vega", "state_label": "unseen-state", "state_anchor_quote": "met",
            "roles": [{"label": "unseen-role", "endpoint_kind": "actor", "mention_ids": ["s"],
                       "grounding_quotes": ["Lina"]}], "temporal_quotes": []}],
        "corrections": [{"id": "correction", "assertion_quote": "Lina met Vega", "anchor_quote": "met",
                         "corrected": relation("before"), "replacement": relation("after")}],
        "retractions": [{"id": "retraction", "assertion_quote": "Lina met Vega", "anchor_quote": "met",
                         "retracted": relation("past")}]}


def _request():
    return StanzaOnlyRequestV1.for_source(source_id="source", source_digest="a" * 64,
        source_text="Lina met Vega.", language="en", selection_digest="b" * 64)


def _fewshot_output():
    return {"entities": [
        {"id": 1, "type": "unseen-type", "quote": "Lina", "occurrence": 1,
         "state": "none", "state_anchor": None, "state_evidence": None},
        {"id": 2, "type": "another-open-type", "quote": "Vega", "occurrence": 1,
         "state": "none", "state_anchor": None, "state_evidence": None}],
        "relationships": [{"predicate": "an-unseen-relationship", "subject_id": 1, "object_id": 2,
            "evidence": "Lina met Vega", "anchor": "met", "polarity": "positive", "commitment": "asserted",
            "attributed_to_id": None}], "action_states": [], "corrections": [], "retractions": []}


def test_open_response_keeps_arbitrary_kinds_and_independent_operations():
    proposal = open_graph_candidate(json.dumps(_output()))
    assert proposal.mentions[0].proposed_type == "unseen-type"
    assert proposal.facts[0].predicate_id == "an-unseen-relationship"
    assert proposal.action_states[0].role_bindings[0].role_id == "unseen-role"
    assert len(proposal.corrections) == len(proposal.retractions) == 1


def test_ungrounded_member_does_not_discard_a_source_grounded_sibling():
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    response = _output()
    invented = dict(response["relationships"][0], id="invented", assertion_quote="Lina wrote a novel")
    response["relationships"].append(invented)
    proposal = open_graph_candidate(json.dumps(response))
    result = create_stanza_only_candidate(source_id="source", source_digest="a" * 64,
        source_text="Lina met Vega.", source_start=0, source_end=len("Lina met Vega."), language="en",
        selection_digest="b" * 64, origin="luna", proposal=proposal)
    assert [fact.local_id for fact in result.proposal.facts] == ["edge"]
    assert "invented" in result.rejected_members and result.semantic_status == "unverified"


def test_unresolved_reference_does_not_invalidate_other_candidates():
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    response = _output()
    response["relationships"].append(dict(response["relationships"][0], id="missing", object_id="not-provided"))
    proposal = open_graph_candidate(json.dumps(response))
    assert len(proposal.facts) == 2
    result = create_stanza_only_candidate(source_id="source", source_digest="a" * 64,
        source_text="Lina met Vega.", source_start=0, source_end=len("Lina met Vega."), language="en",
        selection_digest="b" * 64, origin="luna", proposal=proposal)
    assert [fact.local_id for fact in result.proposal.facts] == ["edge"]
    assert "missing" in result.rejected_members


def test_luna_call_has_exact_source_and_one_permit():
    sent, permits = [], []
    response = SimpleNamespace(model="gpt-6-luna", status="completed", output=[], output_text=json.dumps(_fewshot_output()))
    def factory(**kwargs):
        assert kwargs["timeout"] == 10.0 and kwargs["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: sent.append(kw) or response))
    transport = StanzaOnlyLunaTransport(model="gpt-6-luna", is_authorized=lambda _: True,
                                       credential_resolver=lambda: "private", sdk_factory=factory)
    result = transport(_request(), source_text="Lina met Vega.", permit=lambda: permits.append(True) or True)
    assert result.outcome == "accepted" and len(permits) == len(sent) == 1
    assert sent[0]["input"][-1]["content"][0]["text"] == "Lina met Vega."
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import stanza_only_prompt_digest
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
        luna_graph_contract,
        luna_graph_examples,
        render_luna_graph_prompt,
    )

    contract = luna_graph_contract()
    rendered = render_luna_graph_prompt("Lina met Vega.")
    assert sent[0]["input"][0]["content"] == rendered.system
    assert tuple(sent[0]["input"][1:-1]) == luna_graph_examples()
    sections = ("Goal", "Persona types", "Common entity types", "Common relationships", "Positive and negative examples")
    for section in sections:
        assert f"## {section}\n" in rendered.system
    assert sent[0]["text"]["format"]["schema"] == rendered.expected_output_schema == contract.output_schema
    assert stanza_only_prompt_digest() == contract.registration_digest
    assert sent[0]["store"] is False and sent[0]["background"] is False
    assert result.proposal is not None and result.proposal.facts[0].predicate_id == "an-unseen-relationship"


def test_fewshot_adapter_preserves_occurrences_open_labels_and_event_state():
    from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import fewshot_graph_candidate
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    text = "Mira met Mira."
    response = {"entities": [
        {"id": 1, "type": "unseen-agent", "quote": "Mira", "occurrence": 1,
         "state": "none", "state_anchor": None, "state_evidence": None},
        {"id": 2, "type": "unseen-agent", "quote": "Mira", "occurrence": 2,
         "state": "none", "state_anchor": None, "state_evidence": None},
        {"id": 3, "type": "novel-event", "quote": "met", "occurrence": 1,
         "state": "completed", "state_anchor": "met", "state_evidence": "Mira met Mira"}],
        "relationships": [{"predicate": "unknown-directed-relation", "subject_id": 1, "object_id": 2,
            "evidence": "Mira met Mira", "anchor": "met", "polarity": "negative", "commitment": "reported",
            "attributed_to_id": None}], "action_states": [], "corrections": [], "retractions": []}
    proposal, rejected = fewshot_graph_candidate(json.dumps(response), source=text)
    assert not rejected and proposal.facts[0].predicate_id == "unknown-directed-relation"
    assert (proposal.facts[0].polarity, proposal.facts[0].commitment) == ("negative", "reported")
    assert proposal.action_states[0].state_id == "completed"
    candidate = create_stanza_only_candidate(source_id="source", source_digest="a" * 64,
        source_text=text, source_start=0, source_end=len(text), language="en",
        selection_digest="b" * 64, origin="luna", proposal=proposal)
    spans = {item.member_id: (item.start, item.end) for item in candidate.quotes if item.field == "mention"}
    assert spans["entity:1"] == (0, 4) and spans["entity:2"] == (9, 13)
    assert candidate.proposal.action_states[0].state_id == "completed"
    assert candidate.semantic_status == "unverified"


def test_fewshot_examples_are_source_bound_and_not_closed_vocabulary():
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import LUNA_GRAPH_SCHEMA, luna_graph_examples
    from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import fewshot_graph_candidate
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    messages = luna_graph_examples()
    assert len(messages) == 24
    entity_type = LUNA_GRAPH_SCHEMA["properties"]["entities"]["items"]["properties"]["type"]
    relation_type = LUNA_GRAPH_SCHEMA["properties"]["relationships"]["items"]["properties"]["predicate"]
    assert "enum" not in entity_type and "enum" not in relation_type
    for source, response in zip(messages[::2], messages[1::2], strict=True):
        proposal, rejected = fewshot_graph_candidate(response["content"], source=source["content"])
        assert not rejected
        for fact in proposal.facts:
            assert fact.predicate_anchor_quote != fact.assertion_quote, "Demonstrate a separate lexical anchor"
        candidate = create_stanza_only_candidate(source_id="demo", source_digest="a" * 64,
            source_text=source["content"], source_start=0, source_end=len(source["content"]), language="und",
            selection_digest="b" * 64, origin="luna", proposal=proposal)
        assert not candidate.rejected_members
        mentions = {mention.local_id: mention for mention in candidate.proposal.mentions}
        for fact in candidate.proposal.facts:
            if fact.predicate_id == "target":
                assert isinstance(fact.object, ProviderEntityObject)
                event = mentions[fact.subject_entity_ref]
                target = mentions[fact.object.entity_ref]
                assert target.mention_quote in event.mention_quote


def test_planned_target_examples_are_bound_to_the_profile(monkeypatch):
    from memorii.core.semantic_ingestion import open_luna_stanza_profile as profile

    fingerprint_before = profile.stanza_only_component_fingerprint()
    root = profile.files("memorii.core")

    def joinpath(path):
        installed = root.joinpath(path)
        if path == "semantic_ingestion/resources/luna_planned_target_examples.v1.json":
            return SimpleNamespace(read_bytes=lambda: installed.read_bytes() + b"\n")
        return installed

    original_files = profile.files
    monkeypatch.setattr(profile, "files", lambda package: SimpleNamespace(joinpath=joinpath)
                        if package == "memorii.core" else original_files(package))
    assert profile.stanza_only_component_fingerprint() != fingerprint_before


@pytest.mark.parametrize(("language", "expected_mentions"), [
    ("en", (("Savin Holt", "person"), ("Bellmere Observatory", "facility"))),
    ("es", (("Elia Prado", "person"), ("Taller N\u00e1car", "organization"))),
])
def test_fewshot_hypotheticals_keep_named_mentions_without_claims(language, expected_mentions):
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_examples
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    messages = luna_graph_examples()
    matching_examples = [(source, response) for source, response in zip(messages[::2], messages[1::2], strict=True)
                         if expected_mentions[0][0] in source["content"]]
    assert len(matching_examples) == 1
    (source_message, response_message), = matching_examples
    source = source_message["content"]
    request = StanzaOnlyRequestV1.for_source(source_id="demo", source_digest="a" * 64,
        source_text=source, language=language, selection_digest="b" * 64)

    response = SimpleNamespace(model="controlled", status="completed", output=[], output_text=response_message["content"])
    transport = StanzaOnlyLunaTransport(model="controlled", is_authorized=lambda _: True,
        credential_resolver=lambda: "test-key",
        sdk_factory=lambda **_: SimpleNamespace(responses=SimpleNamespace(create=lambda **_: response)))
    result = transport(request, source_text=source, permit=lambda: True)
    assert result.outcome == "accepted" and not result.rejected_members
    proposal = result.proposal
    assert proposal is not None and not proposal.abstained
    assert not (proposal.facts or proposal.action_states or proposal.corrections or proposal.retractions
                or proposal.identity_operations)

    candidate = create_stanza_only_candidate(source_id=request.source_id, source_digest=request.source_digest,
        source_text=source, source_start=0, source_end=len(source), language=language,
        selection_digest=request.selection_digest, origin="luna", proposal=proposal)
    assert candidate.proposal == proposal and not candidate.rejected_members
    assert tuple((mention.mention_quote, mention.proposed_type) for mention in proposal.mentions) == expected_mentions
    assert [(quote.quote, quote.start, quote.end) for quote in candidate.quotes if quote.field == "mention"] == [
        (name, source.index(name), source.index(name) + len(name)) for name, _ in expected_mentions
    ]


@pytest.mark.parametrize(("language", "index", "actor", "venue"), [
    ("en", 8, "Tavi North", "Linden"),
    ("es", 10, "Eva", "Vega"),
])
def test_fewshot_graphs_teach_local_references_and_separate_observation_from_state(language, index, actor, venue):
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_examples
    from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import fewshot_graph_candidate
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    messages = luna_graph_examples()
    source = messages[index]["content"]
    proposal, rejected = fewshot_graph_candidate(messages[index + 1]["content"], source=source)
    assert not rejected

    def bind(value):
        return create_stanza_only_candidate(source_id="source", source_digest="a" * 64,
            source_text=source, source_start=0, source_end=len(source), language=language,
            selection_digest="b" * 64, origin="luna", proposal=value)

    candidate = bind(proposal)
    assert not candidate.rejected_members
    spans = {item.member_id: item.start for item in candidate.quotes if item.field == "mention"}
    assignment, = [fact for fact in proposal.facts if fact.predicate_id == "assigned_to"]
    opening, = [fact for fact in proposal.facts if fact.predicate_id == "venue_opening"]
    assert isinstance(assignment.object, ProviderEntityObject)
    assert isinstance(opening.object, ProviderEntityObject)
    assert spans[assignment.object.entity_ref] == source.rindex(actor)
    assert spans[opening.subject_entity_ref] == source.rindex(venue)
    assert [action.state_id for action in proposal.action_states] == ["planned"]
    assert all(fact.predicate_id != "target" for fact in proposal.facts)
    if language == "es":
        quoted, = [fact for fact in proposal.facts if fact.commitment == "quoted"]
        assert quoted.polarity == "negative"
        assert spans[quoted.subject_entity_ref] == source.index(actor)
        assert quoted.attributed_to_entity_ref is not None and spans[quoted.attributed_to_entity_ref] == 0

    first_actor = next(member for member, start in spans.items() if start == source.index(actor))
    stale_assignment = assignment.model_copy(update={"object": ProviderEntityObject(entity_ref=first_actor)})
    stale = proposal.model_copy(update={"facts": tuple(stale_assignment if fact == assignment else fact
                                                      for fact in proposal.facts)})
    rejected_candidate = bind(stale)
    assert rejected_candidate.rejected_members == (assignment.local_id,)
    assert opening in rejected_candidate.proposal.facts


def test_fewshot_copular_role_uses_unique_descriptive_anchor():
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_examples
    from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import fewshot_graph_candidate
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    source_message, response = luna_graph_examples()[8:10]
    source = source_message["content"]
    proposal, rejected = fewshot_graph_candidate(response["content"], source=source)
    assert not rejected

    def bind(value):
        return create_stanza_only_candidate(source_id="source", source_digest="a" * 64,
            source_text=source, source_start=0, source_end=len(source), language="en",
            selection_digest="b" * 64, origin="luna", proposal=value)

    custodian, = [fact for fact in proposal.facts if fact.predicate_id == "custodian"]
    assert custodian.assertion_quote.count("is") == 2
    assert not bind(proposal).rejected_members

    bare_copula = custodian.model_copy(update={"predicate_anchor_quote": "is"})
    mutated = proposal.model_copy(update={"facts": tuple(bare_copula if fact == custodian else fact
                                                        for fact in proposal.facts)})
    candidate = bind(mutated)
    assert candidate.rejected_members == (custodian.local_id,)
    assert candidate.proposal.facts == tuple(fact for fact in proposal.facts if fact != custodian)


@pytest.mark.parametrize(("language", "source", "expected_mentions", "expected_facts", "expected_states"), [
    (
        "en", "At sunrise, Orin Vale rinsed the tools. Orin Vale weighed sample BZ-81.",
        ("sunrise", "Orin Vale", "rinsed the tools", "Orin Vale", "weighed sample BZ-81", "BZ-81"),
        (
            ("performed_by", "rinsed the tools", "Orin Vale", "Orin Vale rinsed the tools",
             "positive", "asserted", None),
            ("occurred_at", "rinsed the tools", "sunrise", "At sunrise, Orin Vale rinsed the tools",
             "positive", "asserted", None),
            ("performed_by", "weighed sample BZ-81", "Orin Vale", "Orin Vale weighed sample BZ-81",
             "positive", "asserted", None),
            ("target", "weighed sample BZ-81", "BZ-81", "weighed sample BZ-81",
             "positive", "asserted", None),
        ),
        (("rinsed the tools", "completed"), ("weighed sample BZ-81", "completed")),
    ),
    (
        "es", "Al mediod\u00eda hubo una ronda de control. Leda Maurel confirm\u00f3 que revisar\u00e1 el arn\u00e9s. "
        "Ciro Bas dijo: \u00abIna Vela no autoriz\u00f3 el registro TZ-62\u00bb.",
        ("mediod\u00eda", "ronda de control", "Leda Maurel", "revisar\u00e1 el arn\u00e9s", "Ciro Bas", "Ina Vela", "TZ-62"),
        (
            ("occurred_at", "ronda de control", "mediod\u00eda", "Al mediod\u00eda hubo una ronda de control",
             "positive", "asserted", None),
            ("assigned_to", "revisar\u00e1 el arn\u00e9s", "Leda Maurel", "Leda Maurel confirm\u00f3 que revisar\u00e1 el arn\u00e9s",
             "positive", "asserted", None),
            ("approved_by", "TZ-62", "Ina Vela", "Ciro Bas dijo: \u00abIna Vela no autoriz\u00f3 el registro TZ-62\u00bb",
             "negative", "quoted", "Ciro Bas"),
        ),
        (("revisar\u00e1 el arn\u00e9s", "planned"),),
    ),
    (
        "en", "On Friday, Iona Marsh will inspect valve VX-72. She might need a wrench.",
        ("Friday", "Iona Marsh", "inspect valve VX-72", "VX-72"),
        (
            ("assigned_to", "inspect valve VX-72", "Iona Marsh", "Iona Marsh will inspect valve VX-72",
             "positive", "asserted", None),
            ("target", "inspect valve VX-72", "VX-72", "inspect valve VX-72", "positive", "asserted", None),
            ("scheduled_for", "inspect valve VX-72", "Friday", "On Friday, Iona Marsh will inspect valve VX-72",
             "positive", "asserted", None),
        ),
        (("inspect valve VX-72", "planned"),),
    ),
    (
        "es", "El martes, Celia Prado revisar\u00e1 el manual de seguridad del puerto Alba. Quiz\u00e1 necesite una linterna.",
        ("martes", "Celia Prado", "revisar\u00e1 el manual de seguridad del puerto Alba", "manual de seguridad del puerto Alba"),
        (
            ("assigned_to", "revisar\u00e1 el manual de seguridad del puerto Alba", "Celia Prado",
             "Celia Prado revisar\u00e1 el manual de seguridad del puerto Alba", "positive", "asserted", None),
            ("target", "revisar\u00e1 el manual de seguridad del puerto Alba", "manual de seguridad del puerto Alba",
             "revisar\u00e1 el manual de seguridad del puerto Alba", "positive", "asserted", None),
            ("scheduled_for", "revisar\u00e1 el manual de seguridad del puerto Alba", "martes",
             "El martes, Celia Prado revisar\u00e1 el manual de seguridad del puerto Alba", "positive", "asserted", None),
        ),
        (("revisar\u00e1 el manual de seguridad del puerto Alba", "planned"),),
    ),
])
def test_luna_request_demonstrates_independent_participants_and_local_evidence(
    language, source, expected_mentions, expected_facts, expected_states,
):
    from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate

    def create(**kwargs):
        messages = kwargs["input"]
        assert messages[-1]["content"][0]["text"] == source
        examples = messages[1:-1]
        matches = [answer for example, answer in zip(examples[::2], examples[1::2], strict=True)
                   if example == {"role": "user", "content": source}]
        assert len(matches) == 1, "The demonstration must be sent on the real request"
        assert matches[0]["role"] == "assistant"
        return SimpleNamespace(model="controlled", status="completed", output=[], output_text=matches[0]["content"])

    transport = StanzaOnlyLunaTransport(model="controlled", is_authorized=lambda _: True,
        credential_resolver=lambda: "test-key", sdk_factory=lambda **_: SimpleNamespace(
            responses=SimpleNamespace(create=create)))
    request = StanzaOnlyRequestV1.for_source(source_id="demo", source_digest="a" * 64,
        source_text=source, language=language, selection_digest="b" * 64)
    result = transport(request, source_text=source, permit=lambda: True)
    assert result.outcome == "accepted" and result.proposal is not None and not result.rejected_members
    candidate = create_stanza_only_candidate(source_id=request.source_id, source_digest=request.source_digest,
        source_text=source, source_start=0, source_end=len(source), language=language,
        selection_digest=request.selection_digest, origin="luna", proposal=result.proposal)
    assert not candidate.rejected_members
    assert candidate.proposal == result.proposal

    mentions = {mention.local_id: mention.mention_quote for mention in candidate.proposal.mentions}
    assert tuple(mentions.values()) == expected_mentions
    facts = []
    for fact in candidate.proposal.facts:
        assert isinstance(fact.object, ProviderEntityObject)
        speaker = mentions[fact.attributed_to_entity_ref] if fact.attributed_to_entity_ref is not None else None
        facts.append((fact.predicate_id, mentions[fact.subject_entity_ref], mentions[fact.object.entity_ref],
                      fact.assertion_quote, fact.polarity, fact.commitment, speaker))
    assert tuple(facts) == expected_facts
    assert tuple((state.action_anchor_quote, state.state_id) for state in candidate.proposal.action_states) == expected_states


def test_invalid_occurrence_withholds_only_that_mention():
    from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import fewshot_graph_candidate

    response = _fewshot_output()
    response["entities"][0]["occurrence"] = 3
    proposal, rejected = fewshot_graph_candidate(json.dumps(response), source="Lina met Vega.")
    assert [item.mention_quote for item in proposal.mentions] == ["Vega"]
    assert [item.local_id for item in rejected] == ["entity:1"]
    assert len(proposal.facts) == 1  # The source binder rejects the unresolved reference separately.


def test_unavailable_key_and_denial_do_not_reserve_or_call():
    calls = []
    transport = StanzaOnlyLunaTransport(model="gpt-6-luna", is_authorized=lambda _: True,
        credential_resolver=lambda: None, sdk_factory=lambda **_: calls.append("sdk"))
    assert transport(_request(), source_text="Lina met Vega.", permit=lambda: calls.append("permit") or True).outcome == "unavailable"
    assert transport(_request(), source_text="wrong", permit=lambda: calls.append("permit") or True).outcome == "denied"
    assert calls == []


def test_missing_demonstrations_do_not_reserve_a_provider_attempt(monkeypatch):
    from memorii.core.semantic_ingestion import stanza_only_luna_transport as module

    def unavailable():
        raise FileNotFoundError("missing demonstration asset")
    monkeypatch.setattr(module, "luna_graph_examples", unavailable)
    calls = []
    transport = StanzaOnlyLunaTransport(model="gpt-6-luna", is_authorized=lambda _: True,
        credential_resolver=lambda: "private", sdk_factory=lambda **_: calls.append("sdk"))
    result = transport(_request(), source_text="Lina met Vega.", permit=lambda: calls.append("permit") or True)
    assert result.outcome == "unavailable" and not result.dispatched and calls == []


def test_unrecognized_response_status_is_indeterminate():
    transport = StanzaOnlyLunaTransport(model="gpt-6-luna", is_authorized=lambda _: True,
        credential_resolver=lambda: "private", sdk_factory=lambda **_: SimpleNamespace(
            responses=SimpleNamespace(create=lambda **_kw: SimpleNamespace(status=[]))))
    result = transport(_request(), source_text="Lina met Vega.", permit=lambda: True)
    assert result.outcome == "indeterminate" and result.dispatched


@pytest.mark.parametrize(("status", "expected"), [(500, "retryable_failure"), (None, "indeterminate")])
def test_confirmed_failure_and_unknown_completion_are_distinct(status, expected):
    def create(**_kwargs):
        raise LunaResponsesSdkError(status_code=status)
    transport = StanzaOnlyLunaTransport(model="gpt-6-luna", is_authorized=lambda _: True,
        credential_resolver=lambda: "private", sdk_factory=lambda **_: SimpleNamespace(responses=SimpleNamespace(create=create)))
    assert transport(_request(), source_text="Lina met Vega.", permit=lambda: True).outcome == expected


def test_three_confirmed_sdk_failures_route_to_stanza_once():
    from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRuntime
    from tests.unit.core.semantic_ingestion.test_stanza_only_runtime import TEXT, Journal, _extractor, _request

    calls, analyzer_calls = [], []
    def create(**_kwargs):
        calls.append(1)
        raise LunaResponsesSdkError(status_code=500)
    transport = StanzaOnlyLunaTransport(model="gpt-6-luna", is_authorized=lambda _: True,
        credential_resolver=lambda: "private", sdk_factory=lambda **_: SimpleNamespace(responses=SimpleNamespace(create=create)))
    runtime = StanzaOnlyRuntime(extractor=_extractor(analyzer_calls), manifests={"en": ("c" * 64, "b" * 64)},
        selection_digest="a" * 64, is_authorized=lambda _: True, dispatch=transport)
    result = runtime.extract(request=_request(), source_text=TEXT, journal=Journal())
    assert result is not None and result.origin == "stanza" and result.candidate is not None
    assert (result.attempts_lower_bound, result.attempts_upper_bound) == (3, 3)
    assert len(calls) == 3 and len(analyzer_calls) == 1
