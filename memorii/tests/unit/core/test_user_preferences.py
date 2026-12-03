from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import Barrier, Thread

import pytest
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore, MemoryPlaneRevisionConflictError
from memorii.core.user_context.preference_delegations import PreferenceDelegationRepository
from memorii.core.user_context.preferences import (
    ConfirmedPreferenceRequest,
    ConfirmedPreferenceSelection,
    ConfirmedPreferenceUnavailable,
    PreferenceAccessGrant,
    PreferenceAccessPolicy,
    PreferenceHolderAuthority,
    PreferenceReadRequest,
    PreferenceService,
    PreferenceWriteRequest,
)

NOW = datetime(2026, 9, 27, tzinfo=UTC)
APPROVAL_EVIDENCE = ("source:approval", sha256(b"approval").hexdigest(), 0, 8)
EXACT_READ = ConfirmedPreferenceRequest(
    holder_user_id="user:a", agent_id="agent:a", canonical_topic_id="entity:tea", preference_key="drink",
)


def request(
    value: str = "tea", source: str = "one", *, origin: str = "user_assertion", until: datetime | None = None
) -> PreferenceWriteRequest:
    return PreferenceWriteRequest(
        holder_user_id="user:a",
        authenticated_author_id="user:a",
        authenticated_source_id="source:" + source,
        authenticated_agent_id="agent:a",
        topic_type="ProductService",
        topic_quote="tea",
        canonical_topic_id="entity:tea",
        preference_key="drink",
        value=value,
        source_id="source:" + source,
        source_digest=sha256(source.encode()).hexdigest(),
        assertion_start=0,
        assertion_end=3,
        origin=origin,
        event_time=NOW,
        valid_until=until,
    )


def service(plane: MemoryPlaneService | None = None, *, now=lambda: NOW) -> PreferenceService:
    owner = PreferenceService(
        memory_plane=plane or MemoryPlaneService(),
        policy=PreferenceAccessPolicy(
            holder_authorities=(PreferenceHolderAuthority(holder_user_id="user:a", primary_agent_id="agent:a"),),
            grants=(
                PreferenceAccessGrant(holder_user_id="user:a", agent_id="agent:a"),
                PreferenceAccessGrant(holder_user_id="user:a", agent_id="agent:delegate", delegated=True),
                PreferenceAccessGrant(holder_user_id="user:a", agent_id="agent:nondelegate"),
            ),
        ),
        topic_identity_is_current=lambda holder, topic, topic_type, quote: (
            holder == "user:a"
            and topic == "entity:tea"
            and topic_type == "ProductService"
            and quote == "tea"
        ),
        now=now,
    )
    return owner


def confirm(owner: PreferenceService, candidate, *, agent_id: str = "agent:a", value: str | None = None):
    return owner.confirm(
        preference_id=candidate.preference_id,
        holder_user_id="user:a",
        agent_id=agent_id,
        preference_key=candidate.preference_key,
        value=candidate.value if value is None else value,
        source_digest=candidate.source_digest,
        approval_evidence=APPROVAL_EVIDENCE,
    )


def current(owner: PreferenceService, *, agent_id: str = "agent:a"):
    return owner.read(PreferenceReadRequest(holder_user_id="user:a", agent_id=agent_id))


def history(owner: PreferenceService, *, agent_id: str = "agent:a"):
    return owner.read(PreferenceReadRequest(holder_user_id="user:a", agent_id=agent_id, history=True))


def test_candidate_admission_abstention_coalescing_and_exact_confirmation() -> None:
    owner = service()
    candidate = owner.create_candidate(request())
    assert candidate is not None
    assert candidate.authenticated_source_id == candidate.source_id
    assert owner.create_candidate(request()) == candidate
    for origin in ("agent_summary", "inference", "third_party"):
        assert owner.create_candidate(request(origin=origin)) is None
    assert (
        owner.create_candidate(request(source="untrusted").model_copy(update={"authenticated_author_id": "user:b"}))
        is None
    )
    assert (
        owner.create_candidate(
            request(source="untrusted").model_copy(update={"authenticated_source_id": "source:other"})
        )
        is None
    )

    assert confirm(owner, candidate, value="coffee") is None
    assert (
        owner.confirm(
            preference_id=candidate.preference_id,
            holder_user_id="user:a",
            agent_id="agent:a",
            preference_key=candidate.preference_key,
            value=candidate.value,
            source_digest=sha256(b"substituted").hexdigest(),
        )
        is None
    )
    assert current(owner) == ()
    confirmed = confirm(owner, candidate)
    assert confirmed is not None
    assert current(owner) == (confirmed,)
    rejected_candidate = owner.create_candidate(request("coffee", "rejected"))
    assert rejected_candidate is not None
    rejected = owner.close(
        preference_id=rejected_candidate.preference_id,
        holder_user_id="user:a",
        agent_id="agent:a",
        preference_key=rejected_candidate.preference_key,
        value=rejected_candidate.value,
        source_digest=rejected_candidate.source_digest,
        state="rejected",
        evidence=APPROVAL_EVIDENCE,
    )
    assert rejected is not None and rejected.state == "rejected"


def test_correction_atomically_supersedes_prior_current_and_history_is_protected() -> None:
    owner = service()
    original = owner.create_candidate(request())
    assert original is not None
    first = confirm(owner, original)
    assert first is not None
    replacement = owner.create_candidate(request("coffee", "two"))
    assert replacement is not None
    assert replacement.predecessor_id == first.preference_id
    second = confirm(owner, replacement)
    assert second is not None
    assert second.predecessor_id == first.preference_id
    assert current(owner) == (second,)
    assert {(item.preference_id, item.state) for item in history(owner)} == {
        (first.preference_id, "superseded"),
        (second.preference_id, "confirmed"),
    }
    assert history(owner, agent_id="agent:delegate") == history(owner)
    assert current(owner, agent_id="agent:nondelegate") == ()
    assert current(owner, agent_id="agent:no") == ()
    assert owner.read(PreferenceReadRequest(holder_user_id="user:b", agent_id="agent:a", history=True)) == ()


def test_expiry_requires_explicit_valid_until_and_retraction_requires_confirmed_revocation() -> None:
    clock = [NOW]
    owner = service(now=lambda: clock[0])
    expiring = owner.create_candidate(request(until=NOW + timedelta(minutes=1)))
    assert expiring is not None
    clock[0] += timedelta(minutes=2)
    assert (
        owner.close(
            preference_id=expiring.preference_id,
            holder_user_id="user:a",
            agent_id="agent:a",
            preference_key=expiring.preference_key,
            value=expiring.value,
            source_digest=expiring.source_digest,
            state="expired",
            evidence=APPROVAL_EVIDENCE,
        )
        is None
    )
    clock[0] = NOW
    expiring_confirmed = confirm(owner, expiring)
    assert expiring_confirmed is not None
    assert (
        owner.close(
            preference_id=expiring_confirmed.preference_id,
            holder_user_id="user:a",
            agent_id="agent:a",
            preference_key=expiring_confirmed.preference_key,
            value=expiring_confirmed.value,
            source_digest=expiring_confirmed.source_digest,
            state="expired",
            evidence=APPROVAL_EVIDENCE,
        )
        is None
    )
    clock[0] += timedelta(minutes=2)
    expired = owner.close(
        preference_id=expiring_confirmed.preference_id,
        holder_user_id="user:a",
        agent_id="agent:a",
        preference_key=expiring_confirmed.preference_key,
        value=expiring_confirmed.value,
        source_digest=expiring_confirmed.source_digest,
        state="expired",
        evidence=APPROVAL_EVIDENCE,
    )
    assert expired is not None and expired.state == "expired"

    retained = owner.create_candidate(request("coffee", "two"))
    assert retained is not None
    retained_confirmed = confirm(owner, retained)
    assert retained_confirmed is not None
    retracted = owner.close(
        preference_id=retained_confirmed.preference_id,
        holder_user_id="user:a",
        agent_id="agent:a",
        preference_key=retained_confirmed.preference_key,
        value=retained_confirmed.value,
        source_digest=retained_confirmed.source_digest,
        state="retracted",
        evidence=APPROVAL_EVIDENCE,
    )
    assert retracted is not None and retracted.state == "retracted"
    assert current(owner) == ()
    assert {item.state for item in history(owner)} == {"expired", "retracted"}


def test_stale_write_is_rejected_by_conditional_precondition() -> None:
    owner = service()
    candidate = owner.create_candidate(request())
    assert candidate is not None
    assert confirm(owner, candidate) is not None
    stale_candidate = candidate.model_copy(update={"value": "coffee"})
    with pytest.raises(MemoryPlaneRevisionConflictError, match="record_digest"):
        owner._write(
            stale_candidate,
            predecessor=candidate,
            events=(owner._event(stale_candidate, event_type="confirmed", actor_id="agent:a"),),
        )


def test_tampered_state_and_event_digests_fail_closed() -> None:
    plane = MemoryPlaneService()
    owner = service(plane)
    candidate = owner.create_candidate(request())
    assert candidate is not None
    confirmed = confirm(owner, candidate)
    assert confirmed is not None

    state_record = plane.get_record(confirmed.preference_id)
    assert state_record is not None
    tampered_preference = {**state_record.content["preference"], "record_digest": "0" * 64}
    plane.write_records(
        (state_record.model_copy(update={"content": {**state_record.content, "preference": tampered_preference}}),)
    )
    assert current(owner) == ()

    event = owner.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a"))[0]
    event_record = plane.get_record(event.event_id)
    assert event_record is not None
    tampered_event = {**event_record.content["event"], "event_digest": "0" * 64}
    plane.write_records(
        (event_record.model_copy(update={"content": {**event_record.content, "event": tampered_event}}),)
    )
    assert event not in owner.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a"))


def test_jsonl_reopen_preserves_protected_current_and_history(tmp_path) -> None:
    path = tmp_path / "preferences"
    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    owner = service(plane)
    candidate = owner.create_candidate(request())
    assert candidate is not None
    confirmed = confirm(owner, candidate)
    assert confirmed is not None
    correction_candidate = owner.create_candidate(request("coffee", "correction"))
    assert correction_candidate is not None
    corrected = confirm(owner, correction_candidate)
    assert corrected is not None
    reopened = service(MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path)))
    assert current(reopened) == (corrected,)
    assert {item.state for item in history(reopened)} == {"confirmed", "superseded"}
    assert {
        event.event_type
        for event in reopened.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a"))
    } == {
        "candidate_observed",
        "confirmed",
        "superseded",
    }
    head = reopened.load_head(confirmed.logical_key)
    assert head is not None
    assert head.current_confirmed_id == corrected.preference_id
    assert head.candidate_ids == ()


def test_stale_head_cas_leaves_no_partial_state_or_event() -> None:
    owner = service()
    first = owner.create_candidate(request())
    assert first is not None
    stale_head = owner.load_head(first.logical_key)
    assert stale_head is not None
    second = owner.create_candidate(request("coffee", "second"))
    assert second is not None
    before_history = history(owner)
    before_events = owner.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a"))
    stale_update = owner._with_state(first, state="confirmed")
    with pytest.raises(MemoryPlaneRevisionConflictError, match="user-preference-head"):
        owner._write(
            stale_update,
            predecessor=first,
            events=(owner._event(stale_update, event_type="confirmed", actor_id="agent:a", evidence=APPROVAL_EVIDENCE),),
            head_snapshot=stale_head,
        )
    assert history(owner) == before_history
    assert owner.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a")) == before_events
    head = owner.load_head(first.logical_key)
    assert head is not None and head.candidate_ids == tuple(sorted((first.preference_id, second.preference_id)))


def test_duplicate_retry_and_competing_candidates_keep_one_current_value() -> None:
    owner = service()
    first = owner.create_candidate(request())
    assert first is not None
    head_before = owner.load_head(first.logical_key)
    events_before = owner.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a"))
    assert owner.create_candidate(request()) == first
    assert owner.load_head(first.logical_key) == head_before
    assert owner.read_events(PreferenceReadRequest(holder_user_id="user:a", agent_id="agent:a")) == events_before

    second = owner.create_candidate(request("coffee", "competing"))
    assert second is not None
    confirmed_first = confirm(owner, first)
    assert confirmed_first is not None
    confirmed_second = confirm(owner, second)
    assert confirmed_second is not None
    assert current(owner) == (confirmed_second,)
    assert {(item.preference_id, item.state) for item in history(owner)} == {
        (confirmed_first.preference_id, "superseded"),
        (confirmed_second.preference_id, "confirmed"),
    }


def test_concurrent_confirmations_conflict_then_retry_supersedes_atomically() -> None:
    owner = service()
    first = owner.create_candidate(request("tea", "concurrent-one"))
    second = owner.create_candidate(request("coffee", "concurrent-two"))
    assert first is not None and second is not None
    original_load_head = owner._load_head
    barrier = Barrier(2)

    def synchronized_load(logical_key: str):
        head = original_load_head(logical_key)
        barrier.wait()
        return head

    owner._load_head = synchronized_load
    results: list[object] = []

    def run(candidate) -> None:
        try:
            results.append(confirm(owner, candidate))
        except MemoryPlaneRevisionConflictError as exc:
            results.append(exc)

    threads = [Thread(target=run, args=(candidate,)) for candidate in (first, second)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    owner._load_head = original_load_head
    assert sum(item is not None and not isinstance(item, Exception) for item in results) == 1
    assert sum(isinstance(item, MemoryPlaneRevisionConflictError) for item in results) == 1

    loaded_first = owner.load_preference(first.preference_id)
    assert loaded_first is not None
    loser = first if loaded_first.state == "candidate" else second
    assert confirm(owner, loser) is not None
    assert len(current(owner)) == 1
    assert {item.state for item in history(owner)} == {"confirmed", "superseded"}


def test_write_authority_and_utc_validation_fail_closed() -> None:
    owner = service()
    denied = request().model_copy(update={"authenticated_agent_id": "agent:nondelegate"})
    assert owner.create_candidate(denied) is None
    assert history(owner) == ()

    payload = request().model_dump(mode="python")
    payload["valid_until"] = datetime(2026, 9, 28)
    with pytest.raises(ValueError, match="timezone-aware"):
        PreferenceWriteRequest.model_validate(payload)


def test_exact_selector_verifies_two_sources_without_writing_or_scanning(monkeypatch) -> None:
    plane = MemoryPlaneService()
    owner = service(plane)
    candidate = owner.create_candidate(request(until=NOW + timedelta(minutes=1)))
    assert candidate is not None

    def no_evidence(_: ConfirmedPreferenceSelection) -> bool:
        pytest.fail("an ineligible selection cannot reach the evidence verifier")

    assert owner.select_confirmed(EXACT_READ, verify_evidence=no_evidence) is None
    confirmed = confirm(owner, candidate)
    assert confirmed is not None
    # Exercise a separately enrolled agent without losing the holder.
    delegated = EXACT_READ.model_copy(update={"agent_id": "agent:delegate"})
    lookups: list[str] = []
    get_record = plane.get_record

    def exact_get(memory_id: str):
        lookups.append(memory_id)
        return get_record(memory_id)

    def unavailable(*_args, **_kwargs):
        pytest.fail("the protected selector cannot scan or write")

    monkeypatch.setattr(plane, "get_record", exact_get)
    monkeypatch.setattr(plane, "list_records", unavailable)
    monkeypatch.setattr(plane, "conditionally_write_records", unavailable)

    blocked: set[str] = set()

    def current_evidence(evidence: ConfirmedPreferenceSelection) -> bool:
        assert (evidence.record.source_id, evidence.record.source_digest) == (
            candidate.source_id,
            candidate.source_digest,
        )
        assert (
            evidence.confirmation.evidence_source_id,
            evidence.confirmation.evidence_source_digest,
            evidence.confirmation.evidence_start,
            evidence.confirmation.evidence_end,
        ) == APPROVAL_EVIDENCE
        return not blocked.intersection((evidence.record.source_id, evidence.confirmation.evidence_source_id))

    selection = owner.select_confirmed(delegated, verify_evidence=current_evidence)
    assert selection is not None and selection.record == confirmed
    assert lookups == [
        "user-preference-current:" + confirmed.logical_key,
        confirmed.preference_id,
        selection.confirmation.event_id,
    ]
    for source in (candidate.source_id, APPROVAL_EVIDENCE[0]):
        blocked = {source}
        assert owner.select_confirmed(EXACT_READ, verify_evidence=current_evidence) is None

    denied = EXACT_READ.model_copy(update={"agent_id": "agent:nondelegate"})
    lookups.clear()
    assert owner.select_confirmed(denied, verify_evidence=no_evidence) is None
    assert lookups == []


def test_exact_selector_follows_replacement_expiry_and_retraction() -> None:
    clock = [NOW]
    owner = service(now=lambda: clock[0])

    def selected() -> str | None:
        result = owner.select_confirmed(EXACT_READ, verify_evidence=lambda _: True)
        return None if result is None else result.record.value

    initial = owner.create_candidate(request())
    assert initial is not None and confirm(owner, initial) is not None
    assert selected() == "tea"
    correction = owner.create_candidate(request("coffee", "new", until=NOW + timedelta(minutes=1)))
    assert correction is not None
    assert selected() == "tea"
    assert confirm(owner, correction) is not None
    assert selected() == "coffee"
    clock[0] += timedelta(minutes=1)
    assert selected() is None
    retained = owner.load_preference(correction.preference_id)
    assert retained is not None and retained.state == "confirmed"
    assert len(owner.expire_due(holder_user_id="user:a", agent_id="agent:a")) == 1
    assert selected() is None
    latest = owner.create_candidate(request("water", "latest"))
    assert latest is not None and confirm(owner, latest) is not None
    assert selected() == "water"
    assert (
        owner.close(
            preference_id=latest.preference_id,
            holder_user_id="user:a",
            agent_id="agent:a",
            preference_key=latest.preference_key,
            value=latest.value,
            source_digest=latest.source_digest,
            state="retracted",
            evidence=APPROVAL_EVIDENCE,
        )
        is not None
    )
    assert selected() is None


def test_exact_selector_refuses_missing_and_substituted_evidence_without_changing_legacy_reads() -> None:
    plane = MemoryPlaneService()
    owner = service(plane)
    candidate = owner.create_candidate(request())
    assert candidate is not None
    confirmed = confirm(owner, candidate)
    assert confirmed is not None
    selected = owner.select_confirmed(EXACT_READ, verify_evidence=lambda _: True)
    assert selected is not None
    records = tuple(plane.list_records())
    legacy_records = tuple(row for row in records if row.source_kind != "user_preference_current_confirmation_v1")
    assert len(legacy_records) + 1 == len(records)
    legacy = MemoryPlaneService()
    legacy.write_records(legacy_records)
    legacy_owner = service(legacy)
    assert current(legacy_owner) == (confirmed,)
    assert legacy_owner.select_confirmed(EXACT_READ, verify_evidence=lambda _: True) is None
    assert tuple(legacy.list_records()) == legacy_records

    missing_event = MemoryPlaneService()
    missing_event.write_records(tuple(row for row in records if row.memory_id != selected.confirmation.event_id))
    with pytest.raises(ConfirmedPreferenceUnavailable, match="confirmation is unverified"):
        service(missing_event).select_confirmed(EXACT_READ, verify_evidence=lambda _: True)

    event_row = plane.get_record(selected.confirmation.event_id)
    assert event_row is not None
    plane.write_records(
        (
            event_row.model_copy(
                update={
                    "content": {**event_row.content, "event": {**event_row.content["event"], "evidence_start": 1}},
                }
            ),
        )
    )
    with pytest.raises(ConfirmedPreferenceUnavailable, match="confirmation is unverified"):
        owner.select_confirmed(EXACT_READ, verify_evidence=lambda _: True)


def test_exact_selector_refuses_confirmation_from_the_assertion_source() -> None:
    owner = service()
    candidate = owner.create_candidate(request())
    assert candidate is not None
    # An older writer could accept contradictory coordinates for one source ID.
    assert (
        owner.confirm(
            preference_id=candidate.preference_id,
            holder_user_id=candidate.holder_user_id,
            agent_id="agent:a",
            preference_key=candidate.preference_key,
            value=candidate.value,
            source_digest=candidate.source_digest,
            approval_evidence=(candidate.source_id, APPROVAL_EVIDENCE[1], 0, 8),
        )
        is not None
    )
    with pytest.raises(ConfirmedPreferenceUnavailable, match="confirmation is unverified"):
        owner.select_confirmed(EXACT_READ, verify_evidence=lambda _: True)


def test_exact_selector_rechecks_durable_holder_delegation() -> None:
    plane = MemoryPlaneService()
    signing_owner = service(plane)
    candidate = signing_owner.create_candidate(request())
    assert candidate is not None and confirm(signing_owner, candidate) is not None
    delegations = PreferenceDelegationRepository(plane)
    owner = PreferenceService(
        memory_plane=plane,
        policy=PreferenceAccessPolicy(
            holder_authorities=(PreferenceHolderAuthority(holder_user_id="user:a", primary_agent_id="agent:a"),),
            grants=(),
            delegation_repository=delegations,
        ),
        topic_identity_is_current=lambda *_args: False,
        delegation_repository=delegations,
        now=lambda: NOW,
    )
    requested = EXACT_READ.model_copy(update={"agent_id": "agent:delegate"})
    assert owner.select_confirmed(requested, verify_evidence=lambda _: True) is None
    for state in ("active", "revoked"):
        assert owner.set_delegation(
            holder_user_id="user:a",
            acting_agent_id="agent:a",
            delegated_agent_id="agent:delegate",
            state=state,
            evidence=APPROVAL_EVIDENCE,
        ) is not None
        selected = owner.select_confirmed(requested, verify_evidence=lambda _: True)
        assert (selected is not None) == (state == "active")
    assert owner.select_confirmed(EXACT_READ, verify_evidence=lambda _: True) is not None
