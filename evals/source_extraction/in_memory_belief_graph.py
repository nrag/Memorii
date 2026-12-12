"""Data-backed graph reader for tests of the read-only belief extractor."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from unicodedata import normalize
from uuid import uuid4

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityLookupKey,
    GraphSnapshot,
    IdentityCoverage,
    IdentityMatch,
    IdentityRead,
    PriorProposition,
    PropositionCoverage,
    PropositionKey,
    PropositionRead,
)

DEFAULT_SNAPSHOT_LIFETIME = timedelta(minutes=1)


def _name(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


def _matches_identity(key: EntityLookupKey, item: IdentityMatch) -> bool:
    if item.issuer_namespace != key.issuer_namespace:
        return False
    if item.match_kind == "identifier":
        return item.matched_identifier == key.distinguishing_key
    return _name(item.matched_identifier) == _name(key.name)


def _matches_proposition(key: PropositionKey, item: PriorProposition) -> bool:
    if key.slot is not None:
        return item.slot == key.slot and item.slot_anchor_id == key.anchor_id
    return (
        item.subject_id == key.anchor_id and item.predicate == key.predicate
        and (key.value is None or item.object == key.value)
    )


class InMemoryBeliefGraph:
    """Serve one supplied, scoped prior through EntityBeliefReader.

    Each extractor call gets a current view of the supplied records. The
    fixture has no write API. A test can supply another prior for a later call.
    """

    def __init__(self, *, scope: str, clock: Callable[[], datetime], known_at: datetime | None = None,
                 identities: tuple[IdentityMatch, ...] = (), propositions: tuple[PriorProposition, ...] = (),
                 snapshot_lifetime: timedelta = DEFAULT_SNAPSHOT_LIFETIME) -> None:
        if not isinstance(snapshot_lifetime, timedelta) or snapshot_lifetime <= timedelta(0):
            raise ValueError("Snapshot lifetime must be a positive duration")
        self._snapshot_lifetime = snapshot_lifetime
        self._scope = scope
        self._clock = clock
        self._known_at = known_at
        self._identities = tuple(IdentityMatch.model_validate(item) for item in identities)
        self._propositions = tuple(PriorProposition.model_validate(item) for item in propositions)
        if any(item.scope != scope for item in (*self._identities, *self._propositions)):
            raise ValueError("The prior graph must belong to one scope")
        if (known_at is None and (self._identities or self._propositions)
                or known_at is not None and known_at.utcoffset() is None):
            raise ValueError("A populated prior requires an offset-aware knowledge time")
        if len({(item.proposition_id, item.version_id) for item in self._propositions}) != len(self._propositions):
            raise ValueError("The prior graph contains duplicate proposition versions")
        self._view: tuple[GraphSnapshot, datetime] | None = None

    def open_snapshot(self, *, scope: str, as_of: datetime) -> GraphSnapshot:
        if (scope != self._scope or as_of.utcoffset() is None
                or self._known_at is not None and as_of < self._known_at):
            raise OSError("in_memory_graph_cut_unavailable")
        now = self._clock()
        if now.utcoffset() is None:
            raise OSError("in_memory_graph_clock_has_no_offset")
        snapshot = GraphSnapshot(scope=scope, token=f"in-memory:{uuid4().hex}", expires_at=now + self._snapshot_lifetime)
        self._view = (snapshot, as_of)
        return snapshot

    def _as_of(self, snapshot: GraphSnapshot) -> datetime:
        now = self._clock()
        if self._view is None or self._view[0] != snapshot or now.utcoffset() is None or now >= snapshot.expires_at:
            raise OSError("in_memory_graph_snapshot_unavailable")
        return self._view[1]

    def resolve_entities(self, *, snapshot: GraphSnapshot, keys: tuple[EntityLookupKey, ...]) -> IdentityRead:
        self._as_of(snapshot)
        return IdentityRead(scope=snapshot.scope, token=snapshot.token, rows=tuple(
            IdentityCoverage(key=key, status="complete", matches=tuple(
                item for item in self._identities if _matches_identity(key, item)
            ))
            for key in keys
        ))

    def read_propositions(self, *, snapshot: GraphSnapshot, keys: tuple[PropositionKey, ...]) -> PropositionRead:
        as_of = self._as_of(snapshot)
        return PropositionRead(scope=snapshot.scope, token=snapshot.token, rows=tuple(
            PropositionCoverage(key=key, status="complete", propositions=tuple(
                item for item in self._propositions if item.applicable(as_of) and _matches_proposition(key, item)
            ))
            for key in keys
        ))
