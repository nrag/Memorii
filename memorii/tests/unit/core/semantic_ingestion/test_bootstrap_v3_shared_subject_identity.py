"""Different operations sharing a mention must keep distinct identities."""
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_interpreter import _member_digest
from memorii.core.semantic_ingestion.bootstrap_v3_member_identity import bootstrap_v3_legacy_member_ordering_digest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    decode_semantic_contract,
    encode_semantic_contract,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_event_proposals import build_source_event_proposal
from memorii.core.semantic_ingestion.source_normalization_stage import _operation_member_for_subject
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def test_shared_subject_operations_use_own_digests_and_replay_legacy_ordinals():
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    candidate = build_source_event_proposal(source=source, bundle=bundle, selection=selection)
    assert candidate is not None
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    proposal = normalize_bootstrap_provider_proposal(provider=candidate.proposal, request=request,
        originating_attempt_digest="a" * 64, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority)
    actor, target = proposal.operation_members
    assert actor.kind == target.kind == "fact" and actor.predicate_id != target.predicate_id
    assert actor.subject_mention_digest == target.subject_mention_digest
    assert _member_digest(actor) == actor.fact_digest and _member_digest(target) == target.fact_digest
    assert actor.fact_digest != target.fact_digest
    legacy = bootstrap_v3_legacy_member_ordering_digest(actor)
    assert legacy == bootstrap_v3_legacy_member_ordering_digest(target) == actor.subject_mention_digest
    for ordinal, fact in enumerate((actor, target)):
        current = SimpleNamespace(kind="fact", member_ordinal=ordinal, member_digest=fact.fact_digest)
        old = SimpleNamespace(kind="fact", member_ordinal=ordinal, member_digest=legacy)
        assert _operation_member_for_subject(proposal, current) == fact
        assert _operation_member_for_subject(proposal, old) == fact
    with pytest.raises(ValueError, match="does not match"):
        _operation_member_for_subject(proposal, SimpleNamespace(kind="fact", member_ordinal=1,
                                                                 member_digest=actor.fact_digest))
    with pytest.raises(ValueError, match="outside"):
        _operation_member_for_subject(proposal, SimpleNamespace(kind="fact", member_ordinal=2, member_digest=legacy))
    # The stored V3 proposal ordering remains readable, including legacy ties.
    assert decode_semantic_contract(encode_semantic_contract(proposal), BootstrapNormalizedProposalV3) == proposal
