from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.benchmark.memory_evolution_runtime.native_session import NativeCertificationSession
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import RuntimeCheckpointReadRequest
from memorii.core.memory_evolution.directory_source import (
    DirectoryToolCompletionV1,
    HostObservedSourceV1,
    OwnershipSubjectMentionV1,
    OwnershipSubjectV1,
)
from memorii.core.memory_evolution.ingestion_contracts import DeliveryIdentity
from memorii.core.memory_evolution.ownership_ranking import OwnershipRankCandidate, rank_authorized_ownership
from memorii.core.provider.directory_read import (
    OwnershipBeliefEvidenceV1,
    OwnershipClaimEvidenceV1,
    RankedOwnershipEvidenceResponseV1,
)
from memorii.core.semantic_ingestion.contracts import PredicateTrustRule


@pytest.mark.parametrize("wrong_digest", [False, True])
def test_later_lower_ranked_claim_is_verified_without_needing_to_win(monkeypatch, wrong_digest) -> None:
    directory_time = datetime(2026, 1, 1, tzinfo=UTC)
    participant_time = directory_time + timedelta(days=1)
    subject = OwnershipSubjectV1(
        connector_namespace="directory", tenant_partition_id="workspace",
        fact_scope="global", kind="project", external_id="atlas",
    )
    disclosures = (
        ("directory", "Alice", directory_time, "org_directory result: Atlas owner = Alice."),
        ("participant", "Bob", participant_time, "Bob owns the Atlas project for now."),
    )
    sources, citations, candidates = {}, {}, []
    for authority, owner, observed_at, statement in disclosures:
        raw = statement.encode("utf-8")
        start = statement.index("Atlas")
        common = dict(
            enrollment_id="benchmark", delivery_identity=DeliveryIdentity.create(
                SimpleNamespace(binding_digest="0" * 64), authority,
            ),
            retained_message_reference=authority, source_time=observed_at,
            content_digest=sha256(raw).hexdigest(), required_scope_set_digest="0" * 64,
            subject=OwnershipSubjectMentionV1(subject=subject, start=start, end=start + len("Atlas"), quote="Atlas"),
            signature="0" * 128,
        )
        proof = (
            DirectoryToolCompletionV1(invocation_reference="lookup-atlas", **common)
            if authority == "directory" else HostObservedSourceV1(kind="participant_assertion", **common)
        )
        sources[authority] = proof, raw
        claim_id = f"{authority}-claim"
        owner_start = statement.index(owner)
        citations[claim_id] = OwnershipClaimEvidenceV1(
            claim_id=claim_id, source_id=authority, content_digest=proof.content_digest,
            observed_at=observed_at, owner=owner, owner_start=owner_start, owner_end=owner_start + len(owner),
            quote=statement, quote_start=0, quote_end=len(statement),
        )
        candidates.append(OwnershipRankCandidate(claim_id, owner, authority, observed_at))

    if wrong_digest:
        citations["participant-claim"] = citations["participant-claim"].model_copy(update={"content_digest": "1" * 64})
    policy = PredicateTrustRule(
        predicate_id="project_owner", eligible_authority_classes=frozenset({"directory", "participant"}),
        authority_rank_by_class={"directory": 2, "participant": 1},
    )
    read_requests = []
    access = object()

    def retrieve(request, *, opaque_host_ingress):
        assert opaque_host_ingress is access
        read_requests.append(request)
        tiers = rank_authorized_ownership(
            [item for item in candidates if citations[item.claim_id].observed_at <= request.reference_time], rule=policy,
        )
        assert tiers is not None
        ranked = tuple(tuple(citations[claim_id] for claim_id in tier) for tier in tiers)
        assert ranked[0][0].source_id == "directory"
        return RankedOwnershipEvidenceResponseV1(
            status="selected", selected=ranked[0][0],
            belief=OwnershipBeliefEvidenceV1(tiers=ranked) if request.purpose == "belief" else None,
        )

    class ReachedCanonicalGraph(Exception):
        pass

    def capture_graph():
        raise ReachedCanonicalGraph

    session = NativeCertificationSession(0, SimpleNamespace(
        ownership_access=lambda _request, _subject: access, provider=SimpleNamespace(retrieve_context=retrieve),
    ))
    monkeypatch.setattr(session, "_ownership_sources", sources)
    monkeypatch.setattr(session, "_capture_graph_authority", capture_graph)
    visible = RuntimeCheckpointReadRequest(
        "Who owns the Atlas now?", participant_time + timedelta(days=1), "en", None, None, None,
    )
    if wrong_digest:
        assert session._read_ownership(visible, authorize_belief=lambda: True) is None
    else:
        with pytest.raises(ReachedCanonicalGraph):
            session._read_ownership(visible, authorize_belief=lambda: True)
    assert [(request.purpose, request.reference_time) for request in read_requests] == [
        ("answer", visible.reference_time), ("belief", participant_time),
    ]
