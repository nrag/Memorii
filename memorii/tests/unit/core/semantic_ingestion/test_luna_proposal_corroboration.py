"""Source-derived facts must corroborate primary proposals before publication."""

from __future__ import annotations

from memorii.core.memory_evolution.source_graph_parser import SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.luna_proposal_corroboration import corroborates_luna_proposal
from tests.unit.core.semantic_ingestion.test_project_assertions import _response
from tests.unit.core.semantic_ingestion.test_stanza_project_assertions import _request_and_adapter

TEXT = "Atlas project owner is Ada."


def _proposal(subject: str = "Atlas", person: str = "Ada"):
    request, adapter = _request_and_adapter(TEXT)
    response = _response({
        "predicate_id": "project_owner", "assertion_quote": TEXT,
        "subject_quote": subject, "predicate_anchor_quote": "owner", "value_quote": person,
    })
    proposal = adapter.from_response(request=request, response_text=response)
    assert proposal is not None
    return request, adapter, proposal


def test_same_independently_derived_role_bindings_pass() -> None:
    request, adapter, proposal = _proposal()
    assert corroborates_luna_proposal(
        request=request, proposal=proposal, corroborating=proposal, resolve_quote=adapter._resolve_quote,
    )


def test_different_source_mention_is_not_corroboration() -> None:
    request, adapter, correct = _proposal()
    _, _, different = _proposal(subject="Atla")
    assert not corroborates_luna_proposal(
        request=request, proposal=different, corroborating=correct, resolve_quote=adapter._resolve_quote,
    )


def test_connected_project_noun_phrase_corroborates_name_only_binding() -> None:
    request, adapter, correct = _proposal()
    _, _, wider = _proposal(subject="Atlas project")
    syntax = (SyntaxSentence(tokens=(
        SyntaxToken(1, 2, "compound", "atlas", "PROPN", frozenset(), 0, 5),
        SyntaxToken(2, 3, "nmod", "project", "NOUN", frozenset(), 6, 13),
    ), names=()),)
    assert corroborates_luna_proposal(
        request=request, proposal=wider, corroborating=correct, resolve_quote=adapter._resolve_quote, syntax=syntax,
    )
    assert not corroborates_luna_proposal(
        request=request, proposal=wider, corroborating=correct, resolve_quote=adapter._resolve_quote,
    )


def test_an_additional_proper_name_cannot_expand_project_identity() -> None:
    request, adapter, correct = _proposal()
    _, _, wider = _proposal(subject="Atlas project")
    syntax = (SyntaxSentence(tokens=(
        SyntaxToken(1, 2, "compound", "atlas", "PROPN", frozenset(), 0, 5),
        SyntaxToken(2, 3, "nmod", "project", "PROPN", frozenset(), 6, 13),
    ), names=()),)
    assert not corroborates_luna_proposal(
        request=request, proposal=wider, corroborating=correct, resolve_quote=adapter._resolve_quote, syntax=syntax,
    )


def test_reversed_role_bindings_are_not_corroboration() -> None:
    request, adapter, correct = _proposal()
    _, _, reversed_roles = _proposal(subject="Ada", person="Atlas")
    assert not corroborates_luna_proposal(
        request=request, proposal=reversed_roles, corroborating=correct, resolve_quote=adapter._resolve_quote,
    )
