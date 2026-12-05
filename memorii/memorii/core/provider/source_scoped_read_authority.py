"""Request-local refresh of a still-authorized source observation read."""

from __future__ import annotations

from collections.abc import Callable

from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.scoped_context.authority import ResolvedScopedReadGrant, ScopedHostReadAuthority


class ActiveSourceReadGrant:
    """Keep exactly the host's original grant while a source analyzer runs."""

    def __init__(self, *, authority: ScopedHostReadAuthority, host: CatalogReadHostRequest,
                 grant: ResolvedScopedReadGrant, ingress_is_current: Callable[[], bool]) -> None:
        self._authority, self._host = authority, host
        self._grant, self._ingress_is_current = grant, ingress_is_current

    @property
    def grant(self) -> ResolvedScopedReadGrant:
        return self._grant

    def authorized(self) -> bool:
        if not self._host.binding_is_current() or not self._ingress_is_current():
            return False
        if self._authority.authorize_release(self._grant) is not None:
            return True
        refresh = self._host.reauthorize_expired
        if refresh is None:
            return False
        old = self._grant
        fresh = refresh(old)
        if (fresh is None or (fresh.handle_id, fresh.host_task_id, fresh.host_state_id, fresh.rows,
                              fresh.structured_fact_read_authorities)
                != (old.handle_id, old.host_task_id, old.host_state_id, old.rows,
                    old.structured_fact_read_authorities)
                or fresh.authority_epoch <= old.authority_epoch or fresh.expires_at <= old.expires_at):
            return False
        self._grant = fresh
        return (self._host.binding_is_current() and self._ingress_is_current()
                and self._authority.authorize_release(fresh) is not None)
