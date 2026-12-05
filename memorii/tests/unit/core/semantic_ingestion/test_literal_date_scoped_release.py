"""A selected literal date is revalidated outside the read lock before release."""

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.provider import open_graph_read
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.provider.open_graph_read import OpenGraphReadRequest, OpenGraphReadResponse
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import AuthenticatedPrincipalAgent
from memorii.domain.enums import CommitStatus, MemoryDomain


@pytest.mark.parametrize("change", ("none", "evidence", "selection", "revocation"))
@pytest.mark.parametrize("kind", ("date-v1", "date-v2", "clause", "event-fact", "nominal-date"))
def test_date_release_rechecks_snapshot_after_unlocked_rederivation(monkeypatch, change, kind):
    publication_id = {
        "date-v1": "semantic_ingestion:literal-date-publication:recovery",
        "date-v2": "semantic_ingestion:literal-date-publication-v2:recovery",
        "clause": "semantic_ingestion:source-clause-publication-v1:recovery",
        "event-fact": "semantic_ingestion:source-event-fact-publication-v1:recovery",
        "nominal-date": "semantic_ingestion:nominal-date-publication-v1:recovery",
    }[kind]
    record = CanonicalMemoryRecord(memory_id=publication_id, domain=MemoryDomain.SEMANTIC,
                                   text="original", status=CommitStatus.COMMITTED)
    state = {"rows": (record,), "locked": False, "current": True, "access": True, "rederived": 0}
    row = SimpleNamespace(domain=MemoryDomain.SEMANTIC, user_id="user", task_id="task",
                          agent_id="agent", session_id="session")
    grant = SimpleNamespace(rows=(row,))
    authority = SimpleNamespace(resolve=lambda *_a, **_k: grant,
                                authorize_release=lambda _g: grant if state["access"] else None)
    ingress = SimpleNamespace(
        delivery_principal_binding=SimpleNamespace(principal_subject_id="user", tenant_partition_id="tenant"),
        authenticated_agent_id="agent", current_authorized_scopes=SimpleNamespace(scopes=("scope",)),
        required_outcome_scopes=SimpleNamespace(scopes=("session:session",)),
    )
    host = SimpleNamespace(authenticated=SimpleNamespace(principal_id="user", agent_id="agent"),
                           installation_partition_id="tenant", fact_scope="scope", session_id="session",
                           task_id="task", state_id="state", handle="handle", binding_is_current=lambda: True,
                           reauthorize_expired=None)

    def snapshot(callback):
        assert not state["locked"]
        state["locked"] = True
        try:
            return callback(1, state["rows"])
        finally:
            state["locked"] = False

    def rederive(*, recovery_key_digest):
        assert not state["locked"] and recovery_key_digest == "recovery"
        state["rederived"] += 1
        if change == "evidence":
            state["rows"] = (record.model_copy(update={"text": "changed"}),)
        if change == "selection":
            state["current"] = False
        if change == "revocation":
            state["access"] = False
        return (object(),)

    def current():
        if not state["current"]:
            raise ValueError("selection changed")

    store = SimpleNamespace(partial_snapshot_preflight=lambda: nullcontext(None),
                            reload_selected_literal_date_operation_inputs=rederive,
                            reload_selected_source_clause_operation_inputs=rederive,
                            reload_selected_source_event_fact_operation_inputs=rederive,
                            reload_selected_source_nominal_date_operation_inputs=rederive,
                            _require_current_literal_date_selection=current,
                            _require_current_source_clause_selection=current,
                            _require_current_source_event_fact_selection=current,
                            _require_current_source_nominal_date_selection=current)
    service = SimpleNamespace(_scoped_read_authority=authority,
                              _resolve_catalog_read_ingress=lambda _i: ingress,
                              _semantic_atomic_store=store, _memory_plane=SimpleNamespace(read_snapshot_linearized=snapshot),
                              _catalog_read_suppression_view=None, _revoked_view=None, _now_provider=lambda: None)

    def read_snapshot(**kwargs):
        assert state["locked"]
        evidence_key = ("source_clause_evidence_ids" if kind == "clause" else
                        "source_event_fact_evidence_ids" if kind == "event-fact" else "literal_date_evidence_ids")
        kwargs[evidence_key].add(publication_id)
        return OpenGraphReadResponse(status="ok")

    monkeypatch.setattr(open_graph_read, "read_open_graph_snapshot", read_snapshot)
    result = ProviderMemoryService.read_open_graph(service, OpenGraphReadRequest(), host_read_request=host)
    assert state["rederived"] == 1
    assert result.status == ("ok" if change == "none" else "unavailable")


def test_date_read_refreshes_only_its_existing_expired_grant(monkeypatch):
    now = datetime(2026, 1, 1, tzinfo=UTC)
    state = {"now": now}
    authority = InProcessScopedReadAuthority(now_provider=lambda: state["now"])
    handle = authority.provision(host_task_id="task", host_state_id="state", expires_at=now + timedelta(minutes=1),
        rows=(ScopedNamespaceGrantRow(domain=MemoryDomain.SEMANTIC, task_id="task", user_id="user", agent_id="agent"),))
    host = CatalogReadHostRequest(handle=handle, task_id="task", state_id="state", installation_partition_id="tenant",
        session_id="session", authenticated=AuthenticatedPrincipalAgent(principal_id="user", agent_id="agent"),
        fact_scope="scope", binding_is_current=lambda: True,
        reauthorize_expired=lambda grant: authority.reauthorize_expired(handle, grant=grant))
    ingress = SimpleNamespace(delivery_principal_binding=SimpleNamespace(principal_subject_id="user", tenant_partition_id="tenant"),
        authenticated_agent_id="agent", current_authorized_scopes=SimpleNamespace(scopes=("scope",)),
        required_outcome_scopes=SimpleNamespace(scopes=("session:session",)))
    publication_id = "semantic_ingestion:literal-date-publication-v2:recovery"
    record = CanonicalMemoryRecord(memory_id=publication_id, domain=MemoryDomain.EXECUTION,
                                   text="", status=CommitStatus.COMMITTED)

    def rederive(**_kwargs):
        state["now"] += timedelta(seconds=65)
        return (object(),)

    store = SimpleNamespace(partial_snapshot_preflight=lambda: nullcontext(None),
        reload_selected_literal_date_operation_inputs=rederive, _require_current_literal_date_selection=lambda: None)
    service = SimpleNamespace(_scoped_read_authority=authority, _resolve_catalog_read_ingress=lambda _i: ingress,
        _semantic_atomic_store=store, _memory_plane=SimpleNamespace(read_snapshot_linearized=lambda fn: fn(1, (record,))),
        _catalog_read_suppression_view=None, _revoked_view=None, _now_provider=lambda: state["now"])

    def read_snapshot(**kwargs):
        assert kwargs["grant"].expires_at > state["now"]
        kwargs["literal_date_evidence_ids"].add(publication_id)
        return OpenGraphReadResponse(status="ok")

    monkeypatch.setattr(open_graph_read, "read_open_graph_snapshot", read_snapshot)
    assert ProviderMemoryService.read_open_graph(service, OpenGraphReadRequest(), host_read_request=host).status == "ok"
    authority.revoke(handle)
    assert ProviderMemoryService.read_open_graph(service, OpenGraphReadRequest(), host_read_request=host).status == "denied"
