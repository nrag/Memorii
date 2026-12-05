"""Keep a fenced recovery claim current while selected analyzers run."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from threading import Event, Thread

from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryClaimV3

logger = logging.getLogger(__name__)


class SelectedAnalysisLease:
    """Renew the existing claim, then stop before sealing a final request.

    The callbacks own synchronization and must use the normal fenced
    repository renewal. A lost renewal aborts publication; it is never
    interpreted as permission to acquire another writer's claim.
    """

    def __init__(self, *, current: Callable[[], BootstrapRecoveryClaimV3], renew: Callable[[], bool],
                 now: Callable[[], datetime]) -> None:
        self._current, self._renew, self._now = current, renew, now
        self._stop = Event()
        self._lost = Event()
        self._thread = Thread(target=self._run, name="memorii-selected-analysis-lease", daemon=True)
        self._finished = False

    def __enter__(self) -> SelectedAnalysisLease:
        self._thread.start()
        return self

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                claim = self._current()
                lease = claim.control_snapshot.control_record.operation_lease_binding
                remaining = min((claim.expires_server_time - self._now()).total_seconds(),
                                (lease.lease_expires_at - self._now()).total_seconds())
                if remaining <= 0:
                    self._lost.set()
                    return
                if self._stop.wait(max(0.01, remaining / 3)):
                    return
                if not self._renew():
                    self._lost.set()
                    return
        except Exception:
            # The background thread must never leave a failed renewal looking
            # like a live claim to the publishing thread.
            logger.exception("selected_analysis_lease_failed")
            self._lost.set()

    def finish(self) -> BootstrapRecoveryClaimV3 | None:
        """Stop renewals, then acquire the final exact claim for request sealing."""
        if self._finished:
            raise ValueError("selected analysis lease has already been finished")
        self._finished = True
        self._stop.set()
        self._thread.join()
        if self._lost.is_set() or not self._renew():
            return None
        return self._current()

    def __exit__(self, *_args: object) -> None:
        self._stop.set()
        self._thread.join()
