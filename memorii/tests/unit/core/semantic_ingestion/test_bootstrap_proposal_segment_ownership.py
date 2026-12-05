"""All source operations belong to the segment that owns their anchor."""

from __future__ import annotations

from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState,
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderIdentityOperation,
    ProviderMention,
    ProviderRetraction,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)

TEXT = "Mira shapes Redwood. Instead Kai reviews Maples."
FIRST = "Mira shapes Redwood."
SECOND = "Instead Kai reviews Maples."


def _fact(*, local_id: str, first: bool) -> ProviderFact:
    return ProviderFact(
        local_id=local_id,
        predicate_id="a_source_relation",
        subject_entity_ref="mira" if first else "kai",
        object=ProviderEntityObject(entity_ref="redwood" if first else "maples"),
        assertion_quote=FIRST if first else SECOND,
        predicate_anchor_quote="shapes" if first else "reviews",
        polarity="positive",
        commitment="asserted",
    )


def _proposal(kind: str, *, with_owned_fact: bool) -> ProviderSemanticProposal:
    other = _fact(local_id="later_fact", first=False)
    members = {
        "fact": {"facts": (other,)},
        "correction": {"corrections": (ProviderCorrection(
            local_id="correction", corrected_fact=other,
            replacement_fact=other.model_copy(update={"local_id": "replacement"}),
            assertion_quote=SECOND, correction_anchor_quote="Instead",
        ),)},
        "retraction": {"retractions": (ProviderRetraction(
            local_id="retraction", retracted_fact=other,
            assertion_quote=SECOND, retraction_anchor_quote="Instead",
        ),)},
        "action_state": {"action_states": (ProviderActionState(
            local_id="action", logical_action_local_id="action_ref", action_anchor_quote="reviews",
            role_bindings=(), state_id="declared", state_anchor_quote="reviews", assertion_quote=SECOND,
        ),)},
        "identity": {"identity_operations": (ProviderIdentityOperation(
            local_id="identity", operation="alias", predecessor_entity_refs=("kai",),
            successor_entity_refs=("maples",), assertion_quote=SECOND, identity_anchor_quote="reviews",
        ),)},
    }[kind]
    facts = ((_fact(local_id="first_fact", first=True),) if with_owned_fact else ())
    if kind == "fact":
        members["facts"] = (*facts, *members["facts"])
    elif facts:
        members["facts"] = facts
    return ProviderSemanticProposal(
        mentions=tuple(ProviderMention(local_id=name.lower(), mention_quote=name, mention_context_quote=context)
                       for name, context in (("Mira", FIRST), ("Redwood", FIRST), ("Kai", SECOND), ("Maples", SECOND))),
        abstained=False,
        **members,
    )


def _normalize(proposal: ProviderSemanticProposal, *, first_segment_only: bool = True):
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:segment-ownership", source_digest=sha256(TEXT.encode()).hexdigest(), source_text=TEXT,
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    request, = material.runtime_authority.proposal_requests
    if first_segment_only:
        segment = request.segment
        projection = segment.bootstrap_projection
        route = projection.bootstrap_route.model_copy(update={"unicode_scalar_end": len(FIRST)})
        projection = projection.model_copy(update={"bootstrap_route": route})
        segment = segment.model_copy(update={"bootstrap_projection": projection})
        request = request.model_copy(update={"segment": segment})
    return normalize_bootstrap_provider_proposal(
        provider=proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )


@pytest.mark.parametrize("kind", ("fact", "correction", "retraction", "action_state", "identity"))
@pytest.mark.parametrize("with_owned_fact", (False, True))
def test_only_operations_owned_by_the_segment_are_normalized(kind: str, with_owned_fact: bool) -> None:
    result = _normalize(_proposal(kind, with_owned_fact=with_owned_fact))
    assert [member.kind for member in result.operation_members] == (["fact"] if with_owned_fact else [])
    assert result.status == ("complete" if with_owned_fact else "abstained")


@pytest.mark.parametrize("kind", ("fact", "correction", "retraction", "action_state", "identity"))
def test_operations_owned_by_the_segment_remain_available(kind: str) -> None:
    result = _normalize(_proposal(kind, with_owned_fact=False), first_segment_only=False)
    assert [member.kind for member in result.operation_members] == [kind]
    assert result.status == "complete"


def test_unknown_type_and_relationship_labels_keep_verbatim_source_evidence() -> None:
    first = ProviderFact(
        local_id="fact", predicate_id="shapes", subject_entity_ref="mira",
        object=ProviderEntityObject(entity_ref="redwood"), assertion_quote=FIRST,
        predicate_anchor_quote="shapes", polarity="positive", commitment="asserted",
    )
    proposal = ProviderSemanticProposal(
        mentions=(
            ProviderMention(local_id="mira", mention_quote="Mira", mention_context_quote=FIRST,
                            proposed_type="archive steward"),
            ProviderMention(local_id="redwood", mention_quote="Redwood", mention_context_quote=FIRST,
                            proposed_type="research collection"),
        ),
        facts=(first,), abstained=False,
    )
    result = _normalize(proposal)
    fact, = result.operation_members
    assert fact.kind == "fact"
    assert fact.predicate_id == "shapes"
    assert fact.predicate_anchor.quote == "shapes"
    assert fact.assertion.quote == FIRST
    assert {mention.proposed_type for mention in result.mentions} == {"archive steward", "research collection"}
