"""Long-running source reads may refresh only their live host request."""

from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.provider.source_scoped_read_authority import ActiveSourceReadGrant
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import AuthenticatedPrincipalAgent
from memorii.domain.enums import MemoryDomain


def _setup():
    clock = [datetime(2026, 1, 1, tzinfo=UTC)]
    current = [True]
    ingress = [True]
    authority = InProcessScopedReadAuthority(now_provider=lambda: clock[0])
    handle = authority.provision(host_task_id="task", host_state_id="state",
        rows=(ScopedNamespaceGrantRow(domain=MemoryDomain.SEMANTIC, task_id="task", user_id="alice"),),
        expires_at=clock[0] + timedelta(minutes=1))
    grant = authority.resolve(handle, task_id="task", state_id="state")
    assert grant is not None
    host = CatalogReadHostRequest(handle=handle, task_id="task", state_id="state", installation_partition_id="tenant",
        session_id="session", authenticated=AuthenticatedPrincipalAgent(principal_id="alice", agent_id="agent"),
        fact_scope="user:alice", binding_is_current=lambda: current[0],
        reauthorize_expired=lambda original: authority.reauthorize_expired(handle, grant=original))
    active = ActiveSourceReadGrant(authority=authority, host=host, grant=grant, ingress_is_current=lambda: ingress[0])
    return clock, current, ingress, authority, handle, grant, active


def test_expired_grant_refreshes_only_the_exact_original_scope():
    clock, _, _, authority, _, grant, active = _setup()
    assert active.authorized()
    clock[0] += timedelta(minutes=2)
    assert active.authorized()
    fresh = active.grant
    assert fresh.rows == grant.rows and fresh.handle_id == grant.handle_id
    assert (fresh.host_task_id, fresh.host_state_id) == (grant.host_task_id, grant.host_state_id)
    assert fresh.authority_epoch > grant.authority_epoch
    assert authority.authorize_release(grant) is None
    assert authority.authorize_release(fresh) is not None


def test_revoked_request_cannot_be_refreshed_after_expiry():
    clock, _, _, authority, handle, _, active = _setup()
    authority.revoke(handle)
    clock[0] += timedelta(minutes=2)
    assert not active.authorized()


def test_changed_host_or_ingress_authority_cannot_be_refreshed():
    for changed in ("host", "ingress"):
        clock, host, ingress, authority, _, original, active = _setup()
        (host if changed == "host" else ingress)[0] = False
        clock[0] += timedelta(minutes=2)
        assert not active.authorized()
        assert active.grant == original
        assert authority.authorize_release(original) is None


def test_refresh_cannot_widen_or_substitute_grant_rows():
    from dataclasses import replace

    clock, _, _, authority, handle, grant, active = _setup()
    clock[0] += timedelta(minutes=2)
    refresh = active._host.reauthorize_expired
    assert refresh is not None
    def substituted(original):
        fresh = refresh(original)
        assert fresh is not None
        return replace(fresh, rows=(ScopedNamespaceGrantRow(domain=MemoryDomain.SEMANTIC, task_id="other"),))
    active._host = replace(active._host, reauthorize_expired=substituted)
    assert not active.authorized()
    assert active.grant == grant
    authority.revoke(handle)


@pytest.mark.parametrize("revoked", [False, True])
def test_syntax_read_reauthorizes_after_slow_rederivation_but_not_revocation(syntax_publication, revoked):
    from memorii.core.semantic_ingestion.source_syntax_read import read_source_syntax

    request, source, retained_record, overlay, publication, _ = syntax_publication
    clock, _, _, authority, handle, _, active = _setup()
    def rederive(**_kwargs):
        clock[0] += timedelta(minutes=2)
        if revoked:
            authority.revoke(handle)
        return overlay
    result = read_source_syntax(publication=publication, request=request, retained_source=source,
        retained_source_record=retained_record, rederive=rederive,
        authorize=lambda *_: active.authorized(), is_current=lambda: True)
    assert result.status == ("unavailable" if revoked else "ok")
    if not revoked:
        assert result.observations[0].quote == "Lina"


pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_syntax_publication",)
