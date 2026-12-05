"""Scoped projection from retained committed graph evidence."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from memorii.core.memory_plane import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.provider import open_graph_read
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.provider.open_graph_read import OpenGraphReadRequest, read_open_graph_snapshot
from memorii.core.scoped_context.authority import (
    InProcessScopedReadAuthority,
    ResolvedScopedReadGrant,
    ScopedNamespaceGrantRow,
)
from memorii.core.semantic_ingestion.catalog_authority import AuthenticatedPrincipalAgent
from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import HermesCompletedTurnRuntime
from memorii.domain.enums import MemoryDomain
from pydantic import ValidationError
from tests.integration.test_ingestion_time_seal_minting import _activated_provider, _sync
from tests.unit.core.semantic_ingestion.bootstrap_graph_production_roots_support import graph_fact_proposal
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import TEST_NOW


def test_committed_proposal_type_remains_unverified_and_scoped(tmp_path, monkeypatch):
    proposal = graph_fact_proposal()
    mentions = tuple(row.model_copy(update={"proposed_type": label}) for row, label in zip(
        proposal.mentions, ("lunar archive vessel", "interstellar cartographer"), strict=True,
    ))
    proposals = [proposal.model_copy(update={"mentions": mentions})]
    build, path, plane, provider = _activated_provider(tmp_path, monkeypatch, normalization_proposal_ref=proposals)
    _sync(provider, "novel-proposed-types")
    reopened = build(MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path)))
    reopened.activate_observation_ledger()
    _, records = reopened._memory_plane.read_snapshot()
    verifier = reopened._semantic_atomic_store
    grant = ResolvedScopedReadGrant(
        handle_id="test", host_task_id="task:one", host_state_id="state", authority_epoch=1,
        expires_at=TEST_NOW + timedelta(hours=1), rows=(ScopedNamespaceGrantRow(
            domain=MemoryDomain.SEMANTIC, task_id="task:one", user_id="user:alice",
        ),),
    )
    def read(rows, selected=grant):
        return read_open_graph_snapshot(records=rows, request=OpenGraphReadRequest(), grant=selected,
                                        verifier=verifier, now=TEST_NOW - timedelta(days=45), record_allowed=lambda _row: True)
    # Existing closed-catalog predicates are never released by the open reader.
    assert read(records).claims == ()
    # Exercise reconstruction from a real retained commit; the open profile is
    # not installed in this fixture, so its selection is simulated here only.
    monkeypatch.setattr(open_graph_read, "is_source_attributed_open_predicate", lambda _rule: True)
    result = read(records)
    projection, = (row for row in records if row.content.get("runtime_context_projection_kind"))
    assert verifier._verify_bootstrap_v3_runtime_projection(projection, records=records, require_legacy=False, required_ids=set()) == "verified"
    assert result.status == "ok"
    claim, = result.claims
    assert (claim.predicate, claim.quote) == ("owner_is", "Atlas owner is Bob.")
    assert claim.subject.proposed_type == "lunar archive vessel"
    assert claim.object.proposed_type == "interstellar cartographer"
    assert claim.subject.type_status == claim.object.type_status == "unverified"
    for entity in (claim.subject, claim.object):
        assert entity.mention_start is not None and entity.mention_end is not None
        assert claim.quote_start <= entity.mention_start < entity.mention_end <= claim.quote_end
        assert claim.quote[entity.mention_start - claim.quote_start:entity.mention_end - claim.quote_start] == entity.mention
    wrong_scope = replace(grant, rows=(ScopedNamespaceGrantRow(
        domain=MemoryDomain.SEMANTIC, task_id="other", user_id="user:alice",
    ),))
    assert read(records, wrong_scope).claims == ()
    no_commit = tuple(row for row in records if row.source_kind != "semantic_ingestion_bootstrap_graph_v3_group_commit_primary")
    assert read(no_commit).status == "unavailable"

    now = TEST_NOW - timedelta(days=45)
    authority = InProcessScopedReadAuthority(now_provider=lambda: now)
    handle = authority.provision(host_task_id="task:one", host_state_id="state", rows=grant.rows,
                                 expires_at=TEST_NOW)
    reopened._scoped_read_authority = authority
    reopened._now_provider = lambda: now
    ingress = SimpleNamespace(
        delivery_principal_binding=SimpleNamespace(principal_subject_id="user:alice", tenant_partition_id="local:tenant"),
        authenticated_agent_id="agent:alice",
        current_authorized_scopes=SimpleNamespace(scopes=("user:user:alice",)),
        required_outcome_scopes=SimpleNamespace(scopes=("task:task:one", "session:session:one")),
    )
    monkeypatch.setattr(reopened, "_resolve_catalog_read_ingress", lambda _host: ingress)
    host = CatalogReadHostRequest(
        handle=handle, task_id="task:one", state_id="state", installation_partition_id="local:tenant",
        session_id="session:one", authenticated=AuthenticatedPrincipalAgent(
            principal_id="user:alice", agent_id="agent:alice"),
        fact_scope="user:user:alice", binding_is_current=lambda: True,
    )
    response = reopened.read_open_graph(OpenGraphReadRequest(), host_read_request=host)
    assert response.status == "ok" and response.claims == result.claims
    assert reopened.read_open_graph(OpenGraphReadRequest(), host_read_request=replace(host, fact_scope="other")).status == "denied"
    authority.revoke(handle)
    assert reopened.read_open_graph(OpenGraphReadRequest(), host_read_request=host).status == "denied"

    runtime = object.__new__(HermesCompletedTurnRuntime)
    runtime._service = reopened
    runtime._installation_id = "tenant"
    runtime._issue_host_ingress = lambda *_args: object()
    runtime._scoped_read_authority = authority
    runtime._require_current_authority = lambda: None
    runtime._project_task_id = "task:one"
    runtime._authenticated_agent_id = "agent:alice"
    runtime._authenticated_author_id = "user:alice"
    # The committed fixture uses an unbound agent; match the real scoped row
    # used by the runtime without altering the stored data.
    assert runtime.read_open_graph(request=OpenGraphReadRequest(), session_id="session:one",
                                   authenticated_author_id="other", now=now).status == "denied"
    assert runtime.read_open_graph(request=OpenGraphReadRequest(), session_id="session:one",
                                   authenticated_author_id="user:alice", now=now).status == "ok"


def test_open_entity_offsets_are_optional_but_must_be_paired_and_cover_the_mention():
    from memorii.core.provider.open_graph_read import OpenGraphEntity

    old = OpenGraphEntity(entity_id="old", mention="handoff", proposed_type="event")
    assert old.mention_start is old.mention_end is None
    new = OpenGraphEntity(entity_id="new", mention="Friday", proposed_type="time expression",
                          mention_start=20, mention_end=26)
    assert (new.mention_start, new.mention_end, new.type_status) == (20, 26, "unverified")
    for offsets in ({"mention_start": 4}, {"mention_start": 4, "mention_end": 5},
                    {"mention_start": -1, "mention_end": 5}):
        with pytest.raises(ValidationError):
            OpenGraphEntity(entity_id="bad", mention="Friday", proposed_type="time expression", **offsets)


def test_open_literal_preserves_a_typed_exact_iso_source_span():
    from memorii.core.provider.open_graph_read import OpenGraphLiteral

    value = OpenGraphLiteral(literal_type="date", canonical_value="2027-12-04", quote="2027-12-04", start=15, end=25)
    assert value.kind == "literal" and value.quote == value.canonical_value
    for updates in ({"canonical_value": "2027-02-30"}, {"quote": "2027-12-05"}, {"end": 24},
                    {"literal_type": "text"}):
        with pytest.raises(ValidationError):
            OpenGraphLiteral.model_validate({**value.model_dump(mode="python"), **updates})


def test_prefetch_enriches_only_ranked_open_claims_and_preserves_old_path(monkeypatch):
    from datetime import UTC, datetime

    from memorii.core.provider.open_graph_read import OpenGraphClaim, OpenGraphEntity, OpenGraphReadResponse
    from memorii.core.scoped_context.contracts import ScopedContextStatus

    now = datetime(2026, 1, 15, tzinfo=UTC)
    runtime = object.__new__(HermesCompletedTurnRuntime)
    runtime._authenticated_author_id = "user:alice"
    runtime._authenticated_agent_id = "agent:alice"
    runtime._project_task_id = "task:one"
    runtime._require_current_authority = lambda: None
    runtime._structured_fact_read_authority = None
    runtime._scoped_read_authority = InProcessScopedReadAuthority(now_provider=lambda: now)
    runtime._service = SimpleNamespace(retrieve_context=lambda *_args, **_kwargs: SimpleNamespace(
        status=ScopedContextStatus.COMPLETE,
        optional_items=(SimpleNamespace(record_id="projection:one", rendered_text="first"),
                        SimpleNamespace(record_id="projection:two", rendered_text="second")),
    ))
    claim = OpenGraphClaim(
        claim_id="claim", projection_id="projection:one", predicate="restaura",
        subject=OpenGraphEntity(entity_id="subject", mention="Lina", proposed_type="book conservator"),
        object=OpenGraphEntity(entity_id="object", mention="Orion", proposed_type=None),
        source_id="source:one", source_digest="a" * 64, quote="Lina restaura Orion.",
        quote_start=0, quote_end=20,
    )
    calls = []
    def open_read(**kwargs):
        calls.append(kwargs["request"].projection_ids)
        return OpenGraphReadResponse(status="ok", claims=(claim,))
    monkeypatch.setattr(runtime, "read_open_graph", open_read)
    kwargs = dict(query="Orion", session_id="session:one", authenticated_author_id="user:alice", now=now)
    runtime._enable_open_graph_read = False
    assert runtime.prefetch(**kwargs) == "first\nsecond"
    assert not calls
    runtime._enable_open_graph_read = True
    assert runtime.prefetch(**kwargs) == (
        "first\nUnverified proposed entity types: Lina: book conservator\n"
        "Source: source:one [0:20]\nsecond"
    )
    assert calls == [("projection:one", "projection:two")]
