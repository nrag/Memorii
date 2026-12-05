"""The candidate executor uses admitted source leases and durable permits."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.ingestion_contracts import RequiredOutcomeScopeSet
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import AuthenticatedPrincipalAgent
from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import HermesCompletedTurnRuntime
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.stanza_only_execution import execute_admitted_stanza_only
from memorii.core.semantic_ingestion.stanza_only_publication import decode_stanza_only_publication_record
from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadRequest
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRuntime
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentities, RevokedIdentityView
from memorii.domain.enums import MemoryDomain
from tests.unit.core.semantic_ingestion.test_bootstrap_v3_recovery_reopen import (
    _atlas_owner_proposal,
    _host_ingress,
    _service,
    _sync,
    _v3_normalization_host_builder,
)
from tests.unit.core.semantic_ingestion.test_semantic_atomic_store import _handoff
from tests.unit.core.semantic_ingestion.test_stanza_only_runtime import _extractor


def test_admitted_executor_persists_one_luna_candidate_without_stanza():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    plane = MemoryPlaneService()
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), now_provider=lambda: now)
    binding = writers.commit_binding(writers.create_initial_evidence_only(
        admission_id="writer-admission", writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint"))
    store = SemanticIngestionAtomicStore(plane, writers, now_provider=lambda: now)
    calls, analyzer_calls = [], []
    proposal = ProviderSemanticProposal(mentions=(ProviderMention(local_id="m", mention_quote="source",
        mention_context_quote="source"),), abstained=False)
    def build_runtime(*, is_authorized):
        def dispatch(request, *, source_text, permit):
            assert is_authorized(request) and permit()
            calls.append(source_text)
            return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=b"ok")
        return StanzaOnlyRuntime(extractor=_extractor(analyzer_calls), manifests={"en": ("c" * 64, "b" * 64)},
            selection_digest="a" * 64, is_authorized=is_authorized, dispatch=dispatch)
    result = execute_admitted_stanza_only(store=store, admission=admission, writer=binding, source_text="source",
        language="und", selection_digest="a" * 64, build_runtime=build_runtime, is_current=lambda: True,
        verify_stanza=lambda _candidate, _text: False)
    assert result is not None and result.candidate is not None and result.origin == "luna"
    record = plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}")
    assert record is not None
    assert decode_stanza_only_publication_record(record).candidate == result.candidate
    assert calls == ["source"] and not analyzer_calls
    replay = execute_admitted_stanza_only(store=store, admission=admission, writer=binding, source_text="source",
        language="und", selection_digest="a" * 64, build_runtime=build_runtime, is_current=lambda: True,
        verify_stanza=lambda _candidate, _text: False)
    assert replay == result and calls == ["source"]


def test_admitted_executor_persists_fallback_after_three_failed_calls():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    plane = MemoryPlaneService()
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), now_provider=lambda: now)
    binding = writers.commit_binding(writers.create_initial_evidence_only(
        admission_id="writer-admission", writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint"))
    store = SemanticIngestionAtomicStore(plane, writers, now_provider=lambda: now)
    calls, analyzer_calls, verified = [], [], []
    def build_runtime(*, is_authorized):
        def dispatch(request, *, source_text, permit):
            assert is_authorized(request) and permit()
            calls.append(source_text)
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        return StanzaOnlyRuntime(extractor=_extractor(analyzer_calls), manifests={"en": ("c" * 64, "b" * 64)},
            selection_digest="a" * 64, is_authorized=is_authorized, dispatch=dispatch)
    def verify(candidate, text):
        verified.append((candidate.origin, text))
        return True
    result = execute_admitted_stanza_only(store=store, admission=admission, writer=binding, source_text="source",
        language="en", selection_digest="a" * 64, build_runtime=build_runtime, is_current=lambda: True,
        verify_stanza=verify)
    assert result is not None and result.candidate is not None and result.origin == "stanza"
    assert (result.attempts_lower_bound, result.attempts_upper_bound) == (3, 3)
    record = plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}")
    assert record is not None and decode_stanza_only_publication_record(record).candidate == result.candidate
    assert len(calls) == 3 and len(analyzer_calls) == 1 and verified == [("stanza", "source")]


def test_admitted_executor_never_dispatches_substituted_source_text():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    plane = MemoryPlaneService()
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), now_provider=lambda: now)
    binding = writers.commit_binding(writers.create_initial_evidence_only(
        admission_id="writer-admission", writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint"))
    store = SemanticIngestionAtomicStore(plane, writers, now_provider=lambda: now)
    def build_runtime(*, is_authorized):
        raise AssertionError("substituted source must not reach the runtime")
    result = execute_admitted_stanza_only(store=store, admission=admission, writer=binding,
        source_text="substituted", language="und", selection_digest="a" * 64, build_runtime=build_runtime,
        is_current=lambda: True, verify_stanza=lambda _candidate, _text: False)
    assert result is None
    assert plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}") is None


@pytest.mark.parametrize("mode", ("primary", "fallback", "abstained", "indeterminate", "interrupted", "interrupted_unknown", "prejournal"))
def test_provider_ingestion_dispatches_through_selected_stanza_only_enrollment(tmp_path, mode, monkeypatch):
    builder, _ = _v3_normalization_host_builder()
    service = _service(storage=tmp_path / "provider.jsonl", builder=builder)
    resolver = service._authenticated_ingress_resolver
    class Resolver:
        def resolve(self, handoff, now):
            ingress = resolver.resolve(handoff, now)
            egress = ingress.semantic_egress_governance.model_copy(update={"provider": "openai", "model": "luna",
                "classification": "local_level2_stanza_only:v1:" + "a" * 64})
            scopes = RequiredOutcomeScopeSet.create(tenant_partition_id="tenant:one",
                scopes={*ingress.required_outcome_scopes.scopes, "session:session:one"})
            return ingress.model_copy(update={"semantic_egress_governance": egress, "authenticated_agent_id": "agent:test",
                "required_outcome_scopes": scopes, "current_authorized_scopes": scopes})
    service._authenticated_ingress_resolver = Resolver()
    calls, interrupted = [], [False]
    class Enrollment:
        selection = SimpleNamespace(model="luna", selection_digest="a" * 64,
                                    stanza_packs=(SimpleNamespace(language="en"),))
        detector = SimpleNamespace(detect=lambda text, *, available_languages: SimpleNamespace(status="selected", language="en"))
        def is_current(self):
            return True
        def verify_stanza(self, candidate, source_text):
            assert mode in {"fallback", "interrupted", "prejournal"} and candidate.origin == "stanza" and source_text == "Atlas owner is Bob."
            return True
        def build_runtime(self, *, is_authorized):
            def dispatch(request, *, source_text, permit):
                if mode in {"interrupted", "interrupted_unknown"} and calls and not interrupted[0]:
                    interrupted[0] = True
                    if mode == "interrupted_unknown":
                        assert permit()
                        calls.append(source_text)
                    raise RuntimeError("simulated interruption")
                assert is_authorized(request) and permit()
                calls.append(source_text)
                if mode in {"fallback", "interrupted", "interrupted_unknown", "prejournal"}:
                    return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
                if mode == "abstained":
                    return ProjectAssertionDispatchResult("abstained", dispatched=True,
                        proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"abstained")
                if mode == "indeterminate":
                    return ProjectAssertionDispatchResult("indeterminate", dispatched=True)
                return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=_atlas_owner_proposal(),
                                                      response_bytes=b"ok")
            return StanzaOnlyRuntime(extractor=_extractor([]), manifests={"en": ("c" * 64, "b" * 64)},
                selection_digest="a" * 64, is_authorized=is_authorized, dispatch=dispatch)
    service._provider_ingestion._stanza_only_enrollment = Enrollment()
    if mode == "prejournal":
        from memorii.core.semantic_ingestion import stanza_only_execution

        original = stanza_only_execution.execute_admitted_stanza_only
        def stop_before_journal(**kwargs):
            kwargs["store"]._publish_preplanning(admission=kwargs["admission"], writer_binding=kwargs["writer"])
            raise RuntimeError("simulated pre-journal interruption")
        monkeypatch.setattr(stanza_only_execution, "execute_admitted_stanza_only", stop_before_journal)
        with pytest.raises(RuntimeError, match="simulated pre-journal interruption"):
            _sync(service)
        monkeypatch.setattr(stanza_only_execution, "execute_admitted_stanza_only", original)
        assert not service._provider_ingestion.reconcile_stanza_only(authority_is_current=lambda: True)
    if mode in {"interrupted", "interrupted_unknown"}:
        with pytest.raises(RuntimeError, match="simulated interruption"):
            _sync(service)
        assert service._provider_ingestion.reconcile_stanza_only(authority_is_current=lambda: True)
        future = service._now_provider() + timedelta(minutes=2)
        service._semantic_atomic_store._now = lambda: future
        service._provider_ingestion._now_provider = lambda: future
        assert not service._provider_ingestion.reconcile_stanza_only(authority_is_current=lambda: True)
    result = _sync(service)
    expected_reason = "candidate_unverified" if mode in {"primary", "fallback", "interrupted", "prejournal"} else "candidate_source_only"
    assert result.blocked_reasons["semantic_ingestion"] == expected_reason
    records = service._memory_plane.list_records(source_kind="semantic_ingestion_stanza_only_publication")
    assert len(records) == 1
    publication = decode_stanza_only_publication_record(records[0])
    assert (publication.candidate is not None) == (mode in {"primary", "fallback", "interrupted", "prejournal"})
    expected_calls = 3 if mode in {"fallback", "interrupted", "prejournal"} else 2 if mode == "interrupted_unknown" else 1
    assert calls == ["Atlas owner is Bob."] * expected_calls
    replay = _sync(service)
    assert replay.blocked_reasons["semantic_ingestion"] == expected_reason
    assert calls == ["Atlas owner is Bob."] * expected_calls
    now = service._now_provider()
    authority = InProcessScopedReadAuthority(now_provider=lambda: now)
    handle = authority.provision(host_task_id="task:one", host_state_id="state",
        rows=(ScopedNamespaceGrantRow(domain=MemoryDomain.SEMANTIC, task_id="task:one", user_id="user:alice",
                                     agent_id="agent:test"),), expires_at=now + timedelta(minutes=1))
    service._scoped_read_authority = authority
    service._catalog_read_suppression_view = lambda _records: RevokedIdentityView.empty()
    host = CatalogReadHostRequest(handle=handle, task_id="task:one", state_id="state",
        installation_partition_id="tenant:one", session_id="session:one",
        authenticated=AuthenticatedPrincipalAgent(principal_id="principal:alice", agent_id="agent:test"),
        fact_scope="user:user:alice", binding_is_current=lambda: True)
    query = StanzaOnlyReadRequest(operation_fence_digest=publication.operation_fence.binding_digest)
    read = service.read_stanza_only_candidates(query, authenticated_host_ingress=_host_ingress(), host_read_request=host)
    assert read.status == ({"primary": "ok", "fallback": "ok", "interrupted": "ok", "prejournal": "ok", "abstained": "source_only",
                            "indeterminate": "indeterminate", "interrupted_unknown": "indeterminate"}[mode])
    assert read.candidate == publication.candidate
    assert (read.provider_attempts_lower_bound, read.provider_attempts_upper_bound) == (
        (0, 1) if mode == "indeterminate" else (1, 2) if mode == "interrupted_unknown" else
        (3, 3) if mode in {"fallback", "interrupted", "prejournal"} else (1, 1))
    source_query = StanzaOnlyReadRequest(source_id=publication.operation_fence.source_id)
    graph_read = service.read_stanza_only_graph(source_query, authenticated_host_ingress=_host_ingress(),
                                                host_read_request=host)
    assert graph_read.status == read.status
    if mode == "primary":
        graph = graph_read.graph
        assert graph is not None and graph.status == "unverified"
        edge, = graph.edges
        assert (edge.subject_id, edge.object.entity_ref, edge.predicate) == ("atlas", "bob", "owner_is")
        assert edge.status == "unverified" and edge.citation.quote == "Atlas owner is Bob."
        assert edge.citation.start == 0 and edge.citation.end == len(edge.citation.quote)
    assert service.read_stanza_only_candidates(source_query, authenticated_host_ingress=_host_ingress(),
                                               host_read_request=host) == read
    wrong_scope = replace(host, fact_scope="user:other")
    assert service.read_stanza_only_candidates(query, authenticated_host_ingress=_host_ingress(),
                                               host_read_request=wrong_scope).status == "unavailable"
    views = iter((RevokedIdentityView.empty(), RevokedIdentityView(RevokedIdentities(
        sources=frozenset({publication.operation_fence.source_id})))) )
    service._catalog_read_suppression_view = lambda _records: next(views)
    assert service.read_stanza_only_candidates(query, authenticated_host_ingress=_host_ingress(),
                                               host_read_request=host).status == "unavailable"
    service._catalog_read_suppression_view = lambda _records: RevokedIdentityView.empty()
    authority.revoke(handle)
    assert service.read_stanza_only_candidates(query, authenticated_host_ingress=_host_ingress(),
                                               host_read_request=host).status == "unavailable"
    assert service.read_stanza_only_graph(query, authenticated_host_ingress=_host_ingress(),
                                          host_read_request=host).status == "unavailable"


def test_provider_ingestion_retains_source_when_stanza_only_is_not_configured(tmp_path):
    builder, calls = _v3_normalization_host_builder()
    service = _service(storage=tmp_path / "source-only.jsonl", builder=builder)
    result = _sync(service)
    assert result.blocked_reasons["semantic_ingestion"] == "stanza_only_not_configured"
    assert len(result.transcript_ids) == 1 and not result.candidate_ids
    assert not service._memory_plane.list_records(source_kind="semantic_ingestion_bootstrap_handoff_marker")
    assert not any(calls.values())


def test_stanza_only_reopen_does_not_retry_candidate_as_legacy_graph():
    calls = []
    def reconcile(*, allow_new_ordinary_proposals=True):
        calls.append(allow_new_ordinary_proposals)
        return []
    runtime = object.__new__(HermesCompletedTurnRuntime)
    runtime._service = SimpleNamespace(_provider_ingestion=SimpleNamespace(_stanza_only_enrollment=object(),
        reconcile_stanza_only=lambda **_kwargs: False),
                                       reconcile_memory_evolution=reconcile)
    runtime._require_current_authority = lambda: None
    runtime._ordinary_extraction_is_configured = lambda: True
    runtime._recover_pending()
    assert calls == [False]


@pytest.mark.parametrize("outcome,terminal,attempts", (("abstained", "source_only", (1, 1)),
                                                       ("indeterminate", "indeterminate", (0, 1))))
def test_source_only_and_unknown_dispatch_are_terminal_without_redispatch(outcome, terminal, attempts):
    now = datetime(2026, 1, 1, tzinfo=UTC)
    plane = MemoryPlaneService()
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), now_provider=lambda: now)
    binding = writers.commit_binding(writers.create_initial_evidence_only(admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint", graph_schema_fingerprint="schema-fingerprint"))
    store = SemanticIngestionAtomicStore(plane, writers, now_provider=lambda: now)
    calls = []
    def build_runtime(*, is_authorized):
        def dispatch(request, *, source_text, permit):
            assert permit()
            calls.append(1)
            if outcome == "abstained":
                return ProjectAssertionDispatchResult("abstained", dispatched=True,
                    proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"abstained")
            return ProjectAssertionDispatchResult("indeterminate", dispatched=True)
        return StanzaOnlyRuntime(extractor=_extractor([]), manifests={"en": ("c" * 64, "b" * 64)},
            selection_digest="a" * 64, is_authorized=is_authorized, dispatch=dispatch)
    kwargs = dict(store=store, admission=admission, writer=binding, source_text="source", language="en",
        selection_digest="a" * 64, build_runtime=build_runtime, is_current=lambda: True,
        verify_stanza=lambda _candidate, _text: False)
    first = execute_admitted_stanza_only(**kwargs)
    assert first is not None and first.origin == "source_only" and first.candidate is None
    assert (first.attempts_lower_bound, first.attempts_upper_bound) == attempts
    record = plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}")
    assert record is not None and decode_stanza_only_publication_record(record).terminal == terminal
    assert execute_admitted_stanza_only(**kwargs) == first and calls == [1]


@pytest.mark.parametrize("crash_after_permit", (False, True))
def test_interrupted_journal_resumes_without_repeating_a_reserved_dispatch(crash_after_permit):
    clock = [datetime(2026, 1, 1, tzinfo=UTC)]
    plane = MemoryPlaneService()
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), now_provider=lambda: clock[0])
    binding = writers.commit_binding(writers.create_initial_evidence_only(admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint", graph_schema_fingerprint="schema-fingerprint"))
    store = SemanticIngestionAtomicStore(plane, writers, now_provider=lambda: clock[0])
    calls, crash = [], [True]
    def build_runtime(*, is_authorized):
        def dispatch(request, *, source_text, permit):
            if crash[0] and calls:
                if crash_after_permit:
                    assert permit()
                    calls.append("unknown")
                crash[0] = False
                raise RuntimeError("simulated process interruption")
            assert permit()
            calls.append("failed")
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        return StanzaOnlyRuntime(extractor=_extractor([]), manifests={"en": ("c" * 64, "b" * 64)},
            selection_digest="a" * 64, is_authorized=is_authorized, dispatch=dispatch)
    kwargs = dict(store=store, admission=admission, writer=binding, source_text="source", language="en",
        selection_digest="a" * 64, build_runtime=build_runtime, is_current=lambda: True,
        verify_stanza=lambda _candidate, _text: True)
    with pytest.raises(RuntimeError, match="simulated process interruption"):
        execute_admitted_stanza_only(**kwargs)
    clock[0] += timedelta(minutes=2)
    resumed = execute_admitted_stanza_only(**kwargs)
    assert resumed is not None
    record = plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}")
    assert record is not None
    publication = decode_stanza_only_publication_record(record)
    if crash_after_permit:
        assert calls == ["failed", "unknown"] and publication.terminal == "indeterminate"
        assert resumed.origin == "source_only" and (resumed.attempts_lower_bound, resumed.attempts_upper_bound) == (1, 2)
    else:
        assert calls == ["failed", "failed", "failed"] and publication.terminal == "candidate"
        assert resumed.origin == "stanza" and (resumed.attempts_lower_bound, resumed.attempts_upper_bound) == (3, 3)
