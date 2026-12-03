from __future__ import annotations

from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityCoordinate,
    ProviderAuthorityInventory,
    require_exact_provider_grant_issuance,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.core.storage_administration.structured_grant_recovery import require_exact_recovery_publication_suffix


def _inventory(*records: ProviderAuthorityCoordinate) -> ProviderAuthorityInventory:
    return ProviderAuthorityInventory(records=tuple(sorted(records, key=lambda record: record.record_id_digest)))


def _grant(identity: str, *, revoked: bool = False) -> ProviderAuthorityCoordinate:
    return ProviderAuthorityCoordinate(
        source_kind="semantic_ingestion_structured_grant_state",
        record_id_digest=sha256(identity.encode()).hexdigest(),
        record_digest=sha256(f"{identity}:{revoked}".encode()).hexdigest(),
        grant_scope_digest=sha256(f"scope:{identity}".encode()).hexdigest(),
        terminally_revoked=revoked,
    )


_CURRENT = _grant("existing")
_HISTORICAL = _grant("historical-only")
_RETAINED_DENIAL = _grant("existing-denial", revoked=True)
_FACT = _grant("native-fact")
_CATALOG = _grant("native-catalog")
_ISSUED = (_FACT, _CATALOG)
_BEFORE = _inventory(_CURRENT, _RETAINED_DENIAL)
_RETAINED = _inventory(_CURRENT, _HISTORICAL, _RETAINED_DENIAL)
_AFTER = _inventory(*_BEFORE.records, *_ISSUED)


def test_provider_grant_issuance_retains_historical_authority_and_adds_exact_rows() -> None:
    result = require_exact_provider_grant_issuance(_RETAINED, _BEFORE, _AFTER, _ISSUED)

    assert result == _inventory(*_RETAINED.records, *_ISSUED)


@pytest.mark.parametrize(
    "after",
    [
        _inventory(*_BEFORE.records, _FACT),
        _inventory(*_AFTER.records, _grant("unapproved")),
        _inventory(*_BEFORE.records, _FACT, _grant("substituted-catalog")),
        _inventory(*_BEFORE.records, _FACT, _CATALOG.model_copy(update={"grant_scope_digest": "f" * 64})),
        _inventory(_CURRENT.model_copy(update={"record_digest": "f" * 64}), _RETAINED_DENIAL, *_ISSUED),
        _inventory(_CURRENT, *_ISSUED),
    ],
    ids=["missing", "extra", "substituted_id", "substituted_scope", "changed_existing", "removed_denial"],
)
def test_provider_grant_issuance_rejects_drift_from_planned_after_inventory(
    after: ProviderAuthorityInventory,
) -> None:
    with pytest.raises(RecoveryAuthorityError):
        require_exact_provider_grant_issuance(_RETAINED, _BEFORE, after, _ISSUED)


@pytest.mark.parametrize(
    ("before", "retained"),
    [
        (_inventory(_CURRENT, _grant("existing-denial")), _RETAINED),
        (_inventory(_grant("existing", revoked=True), _RETAINED_DENIAL), _RETAINED),
        (_BEFORE, _inventory(_HISTORICAL, _RETAINED_DENIAL)),
    ],
    ids=["retained_denial_resurrected", "unsealed_observed_denial", "unretained_before_row"],
)
def test_provider_grant_issuance_rejects_unreconciled_before_inventory(
    before: ProviderAuthorityInventory, retained: ProviderAuthorityInventory,
) -> None:
    after = _inventory(*before.records, *_ISSUED)

    with pytest.raises(RecoveryAuthorityError):
        require_exact_provider_grant_issuance(retained, before, after, _ISSUED)


@pytest.mark.parametrize(
    ("issued", "after"),
    [
        ((_HISTORICAL, _CATALOG), _inventory(*_BEFORE.records, _HISTORICAL, _CATALOG)),
        ((_CURRENT, _CATALOG), _inventory(*_BEFORE.records, _CATALOG)),
        ((_FACT, _FACT), _inventory(*_BEFORE.records, _FACT)),
        ((_grant("native-fact", revoked=True), _CATALOG),
         _inventory(*_BEFORE.records, _grant("native-fact", revoked=True), _CATALOG)),
    ],
    ids=["historical_identity", "materialized_identity", "same_identity", "revoked_issued"],
)
def test_provider_grant_issuance_rejects_nonfresh_or_denied_grants(
    issued: tuple[ProviderAuthorityCoordinate, ProviderAuthorityCoordinate], after: ProviderAuthorityInventory,
) -> None:
    with pytest.raises(RecoveryAuthorityError):
        require_exact_provider_grant_issuance(_RETAINED, _BEFORE, after, issued)


_PREPARE = ("publication_prepared", "old", "new")
_ABORT = ("publication_aborted", "old", None)
_SELECT = ("publication_finalized", None, "new")
_FINISH = ("publication_finalized", "old", "new")


@pytest.mark.parametrize(
    ("events", "selects_candidate", "intent_pending", "valid"),
    [
        ([_PREPARE, _SELECT, _FINISH], True, False, True),
        ([_PREPARE, _SELECT, _SELECT], True, False, True),
        ([_PREPARE, _SELECT, _SELECT, _SELECT], True, False, True),
        ([_PREPARE, _ABORT, _PREPARE, _SELECT, _FINISH], True, False, True),
        ([_PREPARE, _ABORT], False, False, True),
        ([_PREPARE, _SELECT], True, False, False),
        ([_PREPARE, _SELECT, _SELECT], True, True, False),
        ([_PREPARE, _SELECT, _FINISH], False, False, False),
        ([_PREPARE, _FINISH, _SELECT], True, False, False),
        ([_PREPARE, _SELECT, _ABORT], False, False, False),
        ([_PREPARE, _SELECT, _FINISH, _SELECT], True, False, False),
    ],
    ids=[
        "normal", "recovered", "repeated-recovery", "retry-after-abort", "aborted", "missing-finish",
        "pending-intent", "stale-selection", "finish-before-selection", "abort-after-selection", "drift-after-finish",
    ],
)
def test_recovery_publication_suffix_checks_the_two_signed_effects(events, selects_candidate, intent_pending, valid):
    prior = SimpleNamespace(repository_id="repository", payload_digest=lambda: "old")
    candidate = SimpleNamespace(repository_id="repository", payload_digest=lambda: "new")
    pending = SimpleNamespace(prior_anchor=SimpleNamespace(journal_ordinal=1, journal_tip="tip"))
    suffix = [SimpleNamespace(operation=op, before_digest=before, after_digest=after) for op, before, after in events]
    control = SimpleNamespace(
        read_pending_intent=lambda _: object() if intent_pending else None,
        read_authenticated_journal_suffix=lambda **_: suffix,
        read_publication_state=lambda _: candidate if selects_candidate else prior,
        next_journal_position=lambda: (2, "next"),
    )
    owner = SimpleNamespace(_service=SimpleNamespace(_control=control), _verify_pinned_journal_signature=lambda: True)
    if valid:
        require_exact_recovery_publication_suffix(owner, pending, prior, candidate)
    else:
        with pytest.raises(RecoveryAuthorityError):
            require_exact_recovery_publication_suffix(owner, pending, prior, candidate)
