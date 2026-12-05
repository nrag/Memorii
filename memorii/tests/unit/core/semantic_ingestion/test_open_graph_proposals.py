"""Open labels are proposal data; only exact source evidence reaches normalization."""

from __future__ import annotations

import json
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaOpenGraphTransport
from memorii.core.semantic_ingestion.open_graph_proposals import (
    OPEN_GRAPH_OUTPUT_SCHEMA,
    OPEN_GRAPH_ISO_DATE_PROMPT,
    OPEN_GRAPH_PROMPT,
    OpenGraphProposalAdapter,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.domain.enums import ExtractionFailureCode
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def _fixture(text: str):
    prepared = build_bootstrap_freeform_prepared_source(
        source_id="source:open-graph", source_digest=sha256(text.encode()).hexdigest(), source_text=text,
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=prepared)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    adapter = OpenGraphProposalAdapter(resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
    return request, material, quotes, adapter


def _response(*, text: str, subject: str, anchor: str, obj: str, relation: str, subject_type: str, object_type: str,
              polarity: str = "positive", commitment: str = "asserted", attributed_to_id: str | None = None):
    return {
        "abstained": False,
        "mentions": [
            {"id": "first", "quote": subject, "context_quote": text, "type_label": subject_type},
            {"id": "second", "quote": obj, "context_quote": text, "type_label": object_type},
        ],
        "relationships": [{
            "id": "relation", "label": relation, "subject_id": "first", "object_id": "second",
            "assertion_quote": text, "anchor_quote": anchor, "polarity": polarity,
            "commitment": commitment, "attributed_to_id": attributed_to_id, "temporal_quotes": [],
        }],
    }


@pytest.mark.parametrize(
    ("text", "subject", "anchor", "obj", "relation", "subject_type", "object_type"),
    [
        ("Mira curates the meteorite archive", "Mira", "curates", "meteorite archive",
         "responsible for preserving", "archivist", "scientific collection"),
        ("Lucía restaura la vasija antigua", "Lucía", "restaura", "vasija antigua",
         "restores", "craftsperson", "artifact"),
        ("Camille protège la forêt humide", "Camille", "protège", "forêt humide",
         "protects", "guardian", "ecosystem"),
    ],
)
def test_arbitrary_multilingual_labels_remain_data_and_normalize(
    text, subject, anchor, obj, relation, subject_type, object_type,
) -> None:
    request, material, quotes, adapter = _fixture(text)
    response = _response(text=text, subject=subject, anchor=anchor, obj=obj, relation=relation,
                         subject_type=subject_type, object_type=object_type)
    proposal, error = adapter.assess_response(request=request, response_text=json.dumps(response, ensure_ascii=False))
    assert error is None and proposal is not None and not proposal.abstained
    assert [item.proposed_type for item in proposal.mentions] == [subject_type, object_type]
    assert proposal.facts[0].predicate_id == relation
    normalized = normalize_bootstrap_provider_proposal(
        provider=proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    fact, = normalized.operation_members
    assert fact.kind == "fact" and fact.predicate_id == relation


def test_negation_attribution_and_inferred_labels_are_preserved_as_candidates() -> None:
    text = "Mira says Niko does not guard the comet garden"
    request, _, _, adapter = _fixture(text)
    response = _response(text=text, subject="Niko", anchor="guard", obj="comet garden",
                         relation="protects", subject_type="guardian", object_type="garden",
                         polarity="negative", commitment="reported", attributed_to_id="speaker")
    response["mentions"].append({"id": "speaker", "quote": "Mira", "context_quote": text, "type_label": None})
    proposal, error = adapter.assess_response(request=request, response_text=json.dumps(response))
    assert error is None and proposal is not None
    fact, = proposal.facts
    assert (fact.predicate_id, fact.polarity, fact.commitment, fact.attributed_to_entity_ref) == (
        "protects", "negative", "reported", "speaker",
    )


def test_multiple_open_relationships_share_one_source_grounded_mention() -> None:
    text = "Mira curates the meteorite archive and advises Noor"
    request, material, quotes, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="meteorite archive", relation="curates",
                         subject_type="curator", object_type="collection")
    response["mentions"].append({"id": "third", "quote": "Noor", "context_quote": text, "type_label": "artist"})
    response["relationships"].append({
        "id": "other-relation", "label": "advises", "subject_id": "first", "object_id": "third",
        "assertion_quote": text, "anchor_quote": "advises", "polarity": "positive", "commitment": "asserted",
        "attributed_to_id": None, "temporal_quotes": [],
    })
    proposal, error = adapter.assess_response(request=request, response_text=json.dumps(response))
    assert error is None and proposal is not None
    assert len(proposal.mentions) == 3 and {fact.predicate_id for fact in proposal.facts} == {"curates", "advises"}
    normalized = normalize_bootstrap_provider_proposal(
        provider=proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    assert {item.predicate_id for item in normalized.operation_members} == {"curates", "advises"}


@pytest.mark.parametrize("failure", ("fabricated_quote", "missing_endpoint", "duplicate_id", "outside_assertion"))
def test_rejects_bad_source_or_reference_evidence_without_a_fact(failure: str) -> None:
    text = "Mira curates the meteorite archive"
    request, _, _, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="meteorite archive", relation="curates",
                         subject_type="archivist", object_type="collection")
    if failure == "fabricated_quote":
        response["relationships"][0]["anchor_quote"] = "invented"
    elif failure == "missing_endpoint":
        response["relationships"][0]["object_id"] = "missing"
    elif failure == "duplicate_id":
        response["mentions"][1]["id"] = "first"
    else:
        response["relationships"][0]["assertion_quote"] = "Mira curates"
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.proposal is not None and not assessment.proposal.facts
    if failure in {"missing_endpoint", "duplicate_id"}:
        assert assessment.proposal.abstained and assessment.failure == ExtractionFailureCode.SCHEMA_VALIDATION
    else:
        assert not assessment.proposal.abstained and assessment.failure is None
        assert len(assessment.proposal.mentions) == 2
        assert [(item.kind, item.local_id, item.reason) for item in assessment.rejected_members] == [
            ("relationship", "relation", "invalid_source_evidence"),
        ]


def test_invalid_relationship_does_not_hide_a_valid_sibling_or_its_evidence() -> None:
    text = "Mira curates the meteorite archive and advises Noor"
    request, _, _, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="meteorite archive", relation="curates",
                         subject_type="curator", object_type="collection")
    response["mentions"].append({"id": "third", "quote": "Noor", "context_quote": text, "type_label": "artist"})
    response["relationships"].append({
        "id": "bad", "label": "sponsors", "subject_id": "first", "object_id": "third",
        "assertion_quote": text, "anchor_quote": "invented", "polarity": "positive", "commitment": "asserted",
        "attributed_to_id": None, "temporal_quotes": [],
    })
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.failure is None and assessment.proposal is not None
    assert [fact.predicate_id for fact in assessment.proposal.facts] == ["curates"]
    assert {mention.local_id for mention in assessment.proposal.mentions} == {"first", "second", "third"}
    assert [(item.kind, item.local_id, item.reason) for item in assessment.rejected_members] == [
        ("relationship", "bad", "invalid_source_evidence"),
    ]
    compatible, error = adapter.assess_response(request=request, response_text=json.dumps(response))
    assert compatible is None and error == ExtractionFailureCode.OUTPUT_VALIDATION


def test_invalid_mentions_and_dependent_relationships_are_reported_and_abstain() -> None:
    text = "Mira curates the meteorite archive"
    request, _, _, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="meteorite archive", relation="curates",
                         subject_type="curator", object_type="collection")
    response["mentions"][0]["quote"] = "Someone else"
    response["mentions"][1]["quote"] = "Imaginary collection"
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.proposal is not None and assessment.proposal.abstained
    assert assessment.failure == ExtractionFailureCode.OUTPUT_VALIDATION
    assert [(item.kind, item.local_id, item.reason) for item in assessment.rejected_members] == [
        ("mention", "first", "invalid_source_evidence"),
        ("mention", "second", "invalid_source_evidence"),
        ("relationship", "relation", "unusable_mention"),
    ]


def test_open_action_roles_state_and_relative_time_are_preserved_as_candidates() -> None:
    text = "On Friday Mira will review the archive"
    request, material, quotes, adapter = _fixture(text)
    response = {
        "abstained": False,
        "mentions": [
            {"id": "actor", "quote": "Mira", "context_quote": text, "type_label": "reviewer"},
            {"id": "target", "quote": "archive", "context_quote": text, "type_label": "collection"},
        ],
        "relationships": [],
        "action_states": [{
            "id": "action", "logical_action_id": "review-action", "action_anchor_quote": "review",
            "assertion_quote": text, "state_label": "planned", "state_anchor_quote": "will",
            "roles": [
                {"label": "reviewer", "endpoint_kind": "actor", "mention_ids": ["actor"],
                 "grounding_quotes": ["Mira"]},
                {"label": "reviewed item", "endpoint_kind": "object", "mention_ids": ["target"],
                 "grounding_quotes": ["archive"]},
            ],
            "temporal_quotes": ["Friday"],
        }],
    }
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.failure is None and not assessment.rejected_members and assessment.proposal is not None
    action, = assessment.proposal.action_states
    assert action.state_id == "planned" and action.temporal_qualifier_quotes == ("Friday",)
    assert [role.role_id for role in action.role_bindings] == ["reviewer", "reviewed item"]
    normalized = normalize_bootstrap_provider_proposal(
        provider=assessment.proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    normalized_action, = normalized.operation_members
    assert normalized_action.kind == "action_state"
    assert [item.quote for item in normalized_action.temporal_qualifiers] == ["Friday"]


def test_open_correction_and_retraction_keep_explicit_source_evidence() -> None:
    text = "Mira, not Noor, curates the archive"
    request, material, quotes, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="archive", relation="curates",
                         subject_type="curator", object_type="collection")
    response["mentions"].append({"id": "previous", "quote": "Noor", "context_quote": text, "type_label": "curator"})
    replacement = {**response["relationships"].pop(), "id": "new-fact"}
    corrected = {**replacement, "id": "old-fact", "subject_id": "previous"}
    retracted = {**corrected, "id": "retracted-fact"}
    response["corrections"] = [{"id": "correction", "assertion_quote": text, "anchor_quote": "not",
                                "corrected": corrected, "replacement": replacement}]
    response["retractions"] = [{"id": "retraction", "assertion_quote": text, "anchor_quote": "not",
                                "retracted": retracted}]
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.failure is None and not assessment.rejected_members and assessment.proposal is not None
    assert len(assessment.proposal.corrections) == len(assessment.proposal.retractions) == 1
    normalized = normalize_bootstrap_provider_proposal(
        provider=assessment.proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    assert {item.kind for item in normalized.operation_members} == {"correction", "retraction"}


def test_unbound_typed_date_is_reported_while_other_evidence_survives() -> None:
    text = "Mira will review the archive on 2027-03-10"
    request, material, quotes, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="review", obj="archive", relation="reviews",
                         subject_type="reviewer", object_type="collection")
    response["relationships"][0]["temporal_quotes"] = ["2027-03-10"]
    response["literals"] = [{"id": "date", "type_label": "date", "canonical_value": "2027-03-10",
                             "quote": "2027-03-10", "context_quote": text}]
    response["relationships"].append({**response["relationships"][0], "id": "date-relation",
                                       "label": "scheduled for", "object_id": "date"})
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.proposal is not None and assessment.failure is None
    assert [(item.kind, item.local_id, item.reason) for item in assessment.rejected_members] == [
        ("literal", "date", "unbound_literal_provenance"),
        ("relationship", "date-relation", "unusable_mention"),
    ]
    assert len(assessment.proposal.facts) == 1
    normalized = normalize_bootstrap_provider_proposal(
        provider=assessment.proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    fact, = normalized.operation_members
    assert fact.kind == "fact" and [item.quote for item in fact.temporal_qualifiers] == ["2027-03-10"]


def test_selected_iso_literal_is_a_typed_fact_with_separate_source_span():
    text = "Mira scheduled 2027-03-10"
    request, material, quotes, _ = _fixture(text)
    adapter = OpenGraphProposalAdapter(resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
                                       allow_source_bound_iso_dates=True)
    response = _response(text=text, subject="Mira", anchor="scheduled", obj="2027-03-10", relation="scheduled",
                         subject_type="person", object_type="date")
    response["mentions"] = response["mentions"][:1]
    response["literals"] = [{"id": "date", "type_label": "local_date", "canonical_value": "2027-03-10",
                             "quote": "2027-03-10", "context_quote": text}]
    response["relationships"][0]["object_id"] = "date"
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert assessment.failure is None and not assessment.rejected_members and assessment.proposal is not None
    assert assessment.proposal.facts[0].object.kind == "literal"
    normalized = normalize_bootstrap_provider_proposal(
        provider=assessment.proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority)
    fact, = normalized.operation_members
    assert fact.object.kind == "literal" and fact.object.value.canonical_value == "2027-03-10"
    quote, = (item for item in normalized.mentions if item.mention_quote == "2027-03-10")
    assert quote.proposed_type is None and text[quote.mention_span.projection_span.start:
                                               quote.mention_span.projection_span.end] == "2027-03-10"


def test_date_prompt_requires_selected_request_provenance():
    from memorii.core.semantic_ingestion.source_literal_date_overlay import (
        SourceLiteralDateSelectionV1,
        source_literal_date_component_fingerprint,
    )

    assert "Leave unsupported typed literals empty" in OPEN_GRAPH_PROMPT
    assert "exact ISO calendar date" in OPEN_GRAPH_ISO_DATE_PROMPT
    assert OPEN_GRAPH_ISO_DATE_PROMPT != OPEN_GRAPH_PROMPT
    request, _, quotes, default_adapter = _fixture("Lina scheduled 2027-12-04")
    selected_adapter = OpenGraphProposalAdapter(resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
                                                allow_source_bound_iso_dates=True)
    selection = SourceLiteralDateSelectionV1.create(base_selection_digest="a" * 64,
        component_fingerprint=source_literal_date_component_fingerprint())
    def transport(adapter, selected=None):
        return LunaOpenGraphTransport(adapter=adapter, egress_authorized=lambda _: True,
            credential_resolver=lambda: "unused", model="test-model", dispatches=ProjectAssertionDispatchRecorder(),
            literal_date_selection=selected)
    assert transport(default_adapter)._prompt == OPEN_GRAPH_PROMPT
    selected = transport(selected_adapter, selection)
    assert selected._prompt == OPEN_GRAPH_ISO_DATE_PROMPT
    assert selected.dispatch_once(request, permit=lambda: True).outcome == "denied"
    with pytest.raises(ValueError, match="selected date capability"):
        transport(selected_adapter)


@pytest.mark.parametrize(("type_label", "value", "quote"), [
    ("date", "2027-03-11", "2027-03-10"), ("date", "20270310", "2027-03-10"),
    ("text", "2027-03-10", "2027-03-10"), ("date", "2027-02-30", "2027-02-30"),
])
def test_selected_iso_literal_rejects_noncanonical_or_unsupported_values(type_label, value, quote):
    text = f"Mira scheduled {quote}"
    request, _, quotes, _ = _fixture(text)
    adapter = OpenGraphProposalAdapter(resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
                                       allow_source_bound_iso_dates=True)
    response = _response(text=text, subject="Mira", anchor="scheduled", obj=quote, relation="scheduled",
                         subject_type="person", object_type="date")
    response["mentions"] = response["mentions"][:1]
    response["literals"] = [{"id": "date", "type_label": type_label, "canonical_value": value,
                             "quote": quote, "context_quote": text}]
    response["relationships"][0]["object_id"] = "date"
    assessment = adapter.assess_response_detailed(request=request, response_text=json.dumps(response))
    assert any(item.reason == "unbound_literal_provenance" for item in assessment.rejected_members)
    assert assessment.proposal is None or not assessment.proposal.facts


def test_open_dispatch_uses_one_counted_sdk_call_and_open_schema() -> None:
    text = "Mira curates the meteorite archive"
    request, _, _, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="meteorite archive",
                         relation="curates", subject_type="archivist", object_type="collection")
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="completed", model="configured-model", output=[], output_text=json.dumps(response))

    recorder = ProjectAssertionDispatchRecorder()
    transport = LunaOpenGraphTransport(
        adapter=adapter, egress_authorized=lambda _request: True, credential_resolver=lambda: "controlled-test",
        model="configured-model", dispatches=recorder,
        sdk_factory=lambda **_kwargs: SimpleNamespace(responses=SimpleNamespace(create=create)),
    )
    result = transport.dispatch_once(request, permit=lambda: True)
    assert result.outcome == "accepted" and result.proposal is not None
    assert len(calls) == len(recorder.attempts()) == 1
    assert recorder.attempts()[0].semantic_validation == "not_evaluated"
    assert calls[0]["input"][0]["content"][0]["text"] == OPEN_GRAPH_PROMPT
    assert calls[0]["text"]["format"]["schema"] == OPEN_GRAPH_OUTPUT_SCHEMA
    assert calls[0]["input"][1]["content"][0]["text"] == text
    assert result.proposal.facts[0].predicate_id == "curates"


@pytest.mark.parametrize("all_invalid", (False, True))
def test_open_dispatch_preserves_rejected_member_diagnostics(all_invalid: bool) -> None:
    text = "Mira curates the meteorite archive"
    request, _, _, adapter = _fixture(text)
    response = _response(text=text, subject="Mira", anchor="curates", obj="meteorite archive", relation="curates",
                         subject_type="curator", object_type="collection")
    if all_invalid:
        response["mentions"][0]["quote"] = "Someone else"
        response["mentions"][1]["quote"] = "Imaginary collection"
    else:
        response["relationships"].append({
            **response["relationships"][0], "id": "bad", "anchor_quote": "invented",
        })
    recorder = ProjectAssertionDispatchRecorder()
    transport = LunaOpenGraphTransport(
        adapter=adapter, egress_authorized=lambda _request: True, credential_resolver=lambda: "controlled-test",
        model="configured-model", dispatches=recorder,
        sdk_factory=lambda **_kwargs: SimpleNamespace(responses=SimpleNamespace(create=lambda **_kwargs: SimpleNamespace(
            status="completed", model="configured-model", output=[], output_text=json.dumps(response),
        ))),
    )
    result = transport.dispatch_once(request, permit=lambda: True)
    attempt, = recorder.attempts()
    if all_invalid:
        assert result.outcome == "rejected" and result.proposal is None
        assert len(result.rejected_members) == 3 and attempt.semantic_validation == "invalid_evidence"
    else:
        assert result.outcome == "accepted" and result.proposal is not None
        assert [item.predicate_id for item in result.proposal.facts] == ["curates"]
        assert [(item.kind, item.local_id, item.reason) for item in result.rejected_members] == [
            ("relationship", "bad", "invalid_source_evidence"),
        ]
        assert attempt.semantic_validation == "not_evaluated"
