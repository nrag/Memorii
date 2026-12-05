from __future__ import annotations

import json
from hashlib import sha256
from typing import Final

import pytest

from memorii.core.memory_evolution.source_graph import (
    SourceGraphEntity,
    SourceGraphProposal,
    SourceGraphRelationship,
    SourceGraphSpan,
)
from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxAnalyzer, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion import stanza_project_assertions
from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions import ProjectAssertionProviderProposalAdapter
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.domain.enums import SourceModality
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)

_MANIFEST: Final = "a" * 64
_OWNER_TEXT: Final = "Ada owns Atlas project."
_DEADLINE_TEXT: Final = "Atlas project is due 2027-08-19."


def _request_and_adapter(
    text: str,
) -> tuple[BootstrapSemanticProposalRequestV3, ProjectAssertionProviderProposalAdapter]:
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:stanza-project-recovery", source_digest=sha256(text.encode("utf-8")).hexdigest(),
        source_text=text,
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    closure = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(closure)
    request, = closure.runtime_authority.proposal_requests
    return request, ProjectAssertionProviderProposalAdapter(
        semantic_contract_digest=policy.catalog_digest, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
    )


def _sentence(
    text: str, parsed_words: tuple[tuple[str, str, str, int, str], ...], names: tuple[tuple[str, str], ...] = (),
) -> tuple[SyntaxSentence, ...]:
    tokens = []
    offset = 0
    for index, (surface, lemma, upos, head, role) in enumerate(parsed_words, start=1):
        start = text.index(surface, offset)
        offset = start + len(surface)
        tokens.append(SyntaxToken(index, head, role, lemma, upos, frozenset(), start, offset))
    ners = tuple(NamedSpan(text.index(name), text.index(name) + len(name), kind) for name, kind in names)
    return (SyntaxSentence(tokens=tuple(tokens), names=ners),)


def _owners(text: str, language: str) -> tuple[SyntaxSentence, ...]:
    assert text == _OWNER_TEXT and language == "en"
    return _sentence(
        text,
        (
            ("Ada", "ada", "PROPN", 2, "nsubj"),
            ("owns", "own", "VERB", 0, "root"),
            ("Atlas", "atlas", "PROPN", 4, "compound"),
            ("project", "project", "NOUN", 2, "obj"),
            (".", ".", "PUNCT", 2, "punct"),
        ),
        (("Ada", "PERSON"),),
    )


def _deadline(text: str, language: str) -> tuple[SyntaxSentence, ...]:
    assert text == _DEADLINE_TEXT and language == "en"
    return _sentence(
        text,
        (
            ("Atlas", "atlas", "PROPN", 2, "compound"),
            ("project", "project", "NOUN", 4, "nsubj"),
            ("is", "be", "AUX", 4, "cop"),
            ("due", "due", "ADJ", 0, "root"),
            ("2027-08-19", "2027-08-19", "NUM", 4, "obl"),
            (".", ".", "PUNCT", 4, "punct"),
        ),
    )


@pytest.mark.parametrize(
    ("text", "analyze", "predicate", "anchor", "object_quote"),
    [
        (_OWNER_TEXT, _owners, "project_owner", "owns", "Ada"),
        (_DEADLINE_TEXT, _deadline, "project_deadline", "due", "2027-08-19"),
    ],
)
def test_stanza_recovery_seals_locally_corroborated_project_hints(
    text: str, analyze: SyntaxAnalyzer, predicate: str, anchor: str, object_quote: str,
) -> None:
    request, adapter = _request_and_adapter(text)
    recovery = stanza_project_assertions.StanzaProjectAssertionRecovery(
        adapter=adapter, analyze=analyze, analyzer_manifest_digest=_MANIFEST,
    )
    result = recovery.recover(request)
    assert result is not None
    assert result.analyzer_manifest_digest == _MANIFEST
    assert result == recovery.recover(request)
    fact, = result.proposal.facts
    assert fact.predicate_id == predicate
    assert fact.predicate_anchor_quote == anchor
    if fact.object.kind == "literal":
        assert fact.object.canonical_value == object_quote
    else:
        by_id = {item.local_id: item for item in result.proposal.mentions}
        assert by_id[fact.object.entity_ref].mention_quote == object_quote
    assert json.loads(result.artifact_bytes) == {
        "schema_id": "memorii.semantic_ingestion.stanza_project_assertion_artifact",
        "schema_version": 1,
        "producer": "stanza",
        "corroborator": "deterministic_source_graph",
        "analyzer_manifest_digest": _MANIFEST,
        "request_digest": request.request_digest,
        "hints": {"abstained": False, "candidates": [{
            "assertion_quote": text.rstrip("."), "predicate_id": predicate, "predicate_anchor_quote": anchor,
            "subject_quote": "Atlas", "value_quote": object_quote,
        }]},
    }


@pytest.mark.parametrize(
    "text",
    (
        '"Ada owns Atlas project."',
        "Ada does not own Atlas project.",
        "The project would be owned by Ada.",
        "Ada owns Atlas project. Bea owns Atlas project.",
        "Ada does not own Atlas project. Bea owns Atlas project.",
        "This is unverified. Ada owns Atlas project.",
        "Ada owns Atlas project. We met yesterday.",
        "Ada owns Atlas project.\nThe deployment is pending.",
        "Atlas project status is active.",
    ),
)
def test_stanza_independent_checker_withholds_out_of_scope_source_before_loading_models(text: str) -> None:
    request, adapter = _request_and_adapter(text)

    def unexpected(_text: str, _language: str) -> tuple[SyntaxSentence, ...]:
        raise AssertionError("out-of-scope source reached Stanza")

    recovery = stanza_project_assertions.StanzaProjectAssertionRecovery(
        adapter=adapter, analyze=unexpected, analyzer_manifest_digest=_MANIFEST,
    )
    assert recovery.recover(request) is None


def test_stanza_recovery_withholds_role_direction_disagreement(monkeypatch: pytest.MonkeyPatch) -> None:
    request, adapter = _request_and_adapter(_OWNER_TEXT)
    project = SourceGraphEntity(id="e9-14", type="project", mention=SourceGraphSpan(text="Atlas", start=9, end=14))
    person = SourceGraphEntity(id="e0-3", type="person", mention=SourceGraphSpan(text="Ada", start=0, end=3))
    reversed_edge = SourceGraphRelationship(
        predicate="owner", subject_id=person.id, object_id=project.id,
        evidence=SourceGraphSpan(text=_OWNER_TEXT.rstrip("."), start=0, end=len(_OWNER_TEXT) - 1),
    )

    def reversed_graph(observation, _analyze):
        return SourceGraphProposal(
            source_id=observation.source_id, language="en", status="proposed", entities=(person, project),
            relationships=(reversed_edge,),
        )

    monkeypatch.setattr(stanza_project_assertions, "extract_parser_source_graph", reversed_graph)
    recovery = stanza_project_assertions.StanzaProjectAssertionRecovery(
        adapter=adapter, analyze=_owners, analyzer_manifest_digest=_MANIFEST,
    )
    assert recovery.recover(request) is None


@pytest.mark.parametrize(
    "mutation",
    ("deny", "hypothetical", "foreign_segment", "missing_admission", "unsupported_language", "unsupported_catalog"),
)
def test_stanza_recovery_checks_bound_scope_before_loading_models(mutation: str) -> None:
    request, adapter = _request_and_adapter(_OWNER_TEXT)
    segment = request.segment
    if mutation in {"deny", "hypothetical"}:
        update = (
            {"egress_disposition": "deny"}
            if mutation == "deny"
            else {"modality": SourceModality.HYPOTHETICAL}
        )
        governance = segment.segment_governance.model_copy(update=update)
        segment = segment.model_copy(update={"segment_governance": governance})
    elif mutation == "foreign_segment":
        segment = segment.model_copy(update={"segment_text": "Bob owns Atlas project."})
    elif mutation == "unsupported_language":
        projection = segment.bootstrap_projection
        foreign = projection.bootstrap_route.model_copy(update={"declared_language": "es"})
        projection = projection.model_copy(update={"bootstrap_route": foreign})
        segment = segment.model_copy(update={"bootstrap_projection": projection})
    elif mutation == "unsupported_catalog":
        catalog = request.predicate_catalog
        allowed = tuple(item for item in catalog.predicates if item.predicate_id != "project_owner")
        request = request.model_copy(update={"predicate_catalog": catalog.model_copy(update={"predicates": allowed})})
    else:
        segment = segment.model_copy(update={"message_admission_identity": None})

    def unexpected(_text: str, _language: str) -> tuple[SyntaxSentence, ...]:
        raise AssertionError("out-of-scope source reached Stanza")

    recovery = stanza_project_assertions.StanzaProjectAssertionRecovery(
        adapter=adapter, analyze=unexpected, analyzer_manifest_digest=_MANIFEST,
    )
    assert recovery.recover(request.model_copy(update={"segment": segment})) is None
