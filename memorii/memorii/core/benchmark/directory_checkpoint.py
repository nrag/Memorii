"""Installed diagnostic for the governed directory checkpoint."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.directory_checkpoint_authority import (
    DiagnosticCheckpointAuthority,
    open_directory_checkpoint_writer,
)
from memorii.core.benchmark.governed_provider_evidence import (
    GovernedProviderEvidence,
    ObservedScenarioProviderEvidence,
    collect_measured_provider_evidence,
)
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import (
    GovernedOwnershipRead,
    ObservedOwnershipClaim,
    ObservedOwnershipPrefix,
    OwnershipIntake,
    evaluate_governed_ownership_scenario,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointReadRequest,
    RuntimeObservation,
    runtime_checkpoint_batches,
    runtime_observation,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DIRECTORY_FIXTURE_AUTHORITY,
    DirectoryFixtureInputs,
    DirectoryFixtureInvocationReceipt,
    DirectoryFixtureSource,
)
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict, LatentGraphScenario, SurfaceObservation
from memorii.core.memory_evolution.admission import (
    ProtectedAdmissionIndex,
    is_protected_admission_record,
    source_admission_index_record_id,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    DetachedSemanticObservationAuthority,
    ownership_alias_evidence_from_detached,
)
from memorii.core.memory_evolution.bootstrap_profile import ProfileInputOutcome
from memorii.core.memory_evolution.directory_report import read_ownership_report
from memorii.core.memory_evolution.directory_source import (
    DirectoryToolCompletionV1,
    HostObservedSourceV1,
    OwnershipSourceProof,
    OwnershipSourceVerifier,
    OwnershipSubjectV1,
    VerifiedOwnershipSource,
    ownership_assertion_spans,
    read_ownership_source,
)
from memorii.core.memory_evolution.graph_effect_contracts import (
    IngestionObservationDelta,
    SourceFinalizationObservationDelta,
)
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedHostIngress
from memorii.core.memory_evolution.models import ProviderAttemptStatus
from memorii.core.memory_evolution.query_analysis.analyzers import EnglishLexicalQueryAnalyzer
from memorii.core.memory_evolution.query_text import contains_query_phrase, normalize_query_text
from memorii.core.memory_evolution.temporal_contracts import (
    QueryTemporalKind,
    TemporalAnchorCatalog,
    TemporalEntityCandidate,
)
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.provider.directory_read import (
    OwnershipClaimEvidenceV1,
    RankedOwnershipEvidenceRequestV1,
    RankedOwnershipEvidenceResponseV1,
)
from memorii.core.provider.service import OwnershipEvidenceReadIngress
from memorii.core.semantic_ingestion.capability import BuiltInLocalHostSemanticIngestionCapability
from memorii.core.semantic_ingestion.contracts import ClaimAssertion

if TYPE_CHECKING:
    from memorii.core.benchmark.directory_checkpoint_transport import DirectoryCheckpointNormalization
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
    from memorii.core.provider.service import ProviderMemoryService
    from memorii.core.scoped_context.authority import ScopedHostReadAuthority
    from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatch

DirectoryCheckpointFamily = Literal[
    "source_trust_conflict",
    "belief_dependency_and_reranking",
    "current_vs_historical_truth",
    "modality_suppression",
    "same_entity_vocabulary_different_role",
]


@dataclass(frozen=True)
class DirectoryCheckpointReadAccess:
    host_authority: ScopedHostReadAuthority
    prepare: Callable[[ProviderMemoryService], CatalogReadHostRequest]
    provision: Callable[[ProviderMemoryService], None]


@dataclass(frozen=True)
class DirectoryCheckpointRuntimeInputs:
    """Inputs owned by the protected launcher outside the installed wheel."""

    authority: DiagnosticCheckpointAuthority
    authority_root: Path
    capability: BuiltInLocalHostSemanticIngestionCapability
    source_verifier: OwnershipSourceVerifier
    observe_source: Callable[
        [DirectoryFixtureSource, bytes], tuple[OwnershipSourceProof, AuthenticatedHostIngress]
    ]
    fixture_receipt: DirectoryFixtureInvocationReceipt
    fixture_enrollment_key: Ed25519PublicKey
    directory_connector: Callable[[str], bytes]
    now_provider: Callable[[], datetime]
    normalization: DirectoryCheckpointNormalization | None = None
    read_access: DirectoryCheckpointReadAccess | None = None
    family: DirectoryCheckpointFamily = "source_trust_conflict"


@dataclass(frozen=True)
class _Delivery:
    proof: OwnershipSourceProof
    raw: bytes
    ingress: AuthenticatedHostIngress
    intake: OwnershipIntake


@dataclass(frozen=True)
class _DirectoryOwnershipSession:
    ingest: Callable[[int, RuntimeObservation], OwnershipIntake | None]
    read_checkpoint: Callable[[RuntimeCheckpointReadRequest], GovernedOwnershipRead | None]


def directory_checkpoint_fixture(
    family: DirectoryCheckpointFamily = "source_trust_conflict",
) -> tuple[DirectoryFixtureInputs, tuple[SurfaceObservation, ...]]:
    """Select an original policy world for the protected ownership diagnostic."""
    fixture, world = _directory_checkpoint_world(family)
    return fixture, tuple(world.observations)


def _directory_checkpoint_world(family: DirectoryCheckpointFamily) -> tuple[DirectoryFixtureInputs, LatentGraphScenario]:
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    authored: list[DirectoryFixtureInputs] = []
    worlds = generate_memory_evolution_sim_scenarios(
        profile=policy.profile,
        scenario_count=policy.scenarios_per_replicate,
        seed=19,
        min_events=policy.minimum_events,
        max_events=policy.maximum_events,
        noise_rate=policy.noise_rate,
        on_directory_fixture=authored.append,
    )
    world_index = {
        "current_vs_historical_truth": 1,
        "same_entity_vocabulary_different_role": 2,
        "modality_suppression": 4,
        "source_trust_conflict": 13,
        "belief_dependency_and_reranking": 18,
    }[family]
    world = worlds[world_index]
    if world.family != family or len(authored) != len(worlds):
        raise ValueError("directory checkpoint fixture is unavailable")
    return authored[world_index], world


def run_directory_checkpoint(
    *,
    storage_root: Path,
    authority_root: Path,
    inputs: DirectoryCheckpointRuntimeInputs,
) -> dict[str, object]:
    """Exercise the installed directory path with launcher-owned inputs."""
    if (
        storage_root.resolve() != inputs.authority.storage_path
        or authority_root.resolve(strict=True) != inputs.authority_root
        or storage_root.exists()
        or storage_root.resolve().is_relative_to(inputs.authority_root)
        or inputs.authority_root.is_relative_to(storage_root.resolve())
    ):
        raise ValueError("directory checkpoint path binding mismatch")
    if inputs.read_access is not None and inputs.normalization is None:
        raise ValueError("directory checkpoint read requires controlled normalization")
    fixture, world = _directory_checkpoint_world(inputs.family)
    observations = world.observations
    fixture_digest = sha256(fixture.model_dump_json().encode("utf-8")).hexdigest()
    if fixture_digest != inputs.authority.verified_fixture_sha256:
        raise ValueError("directory checkpoint fixture binding mismatch")
    invocation = fixture.invocation()
    coordinate = invocation.source
    original = observations[coordinate.observation_index]
    inputs.fixture_receipt.verify(
        enrollment_key=inputs.fixture_enrollment_key,
        expected=invocation,
        observation=original,
        observation_index=coordinate.observation_index,
    )
    normalization = inputs.normalization
    service = _open_checkpoint_writer(inputs, fresh=True)
    journal = JsonlMemoryPlaneStore(storage_root)
    deliveries: list[_Delivery] = []
    sources = fixture.sources if normalization is not None else (coordinate,)
    enrolled = {source.observation_index: source for source in sources}
    if len(enrolled) != len(sources):
        raise ValueError("directory checkpoint enrollment repeats an observation")

    def ingest(position: int, visible: RuntimeObservation) -> OwnershipIntake | None:
        if position not in enrolled:
            return None
        source = fixture.source_at(position, visible)
        if source is None:
            raise ValueError("directory source does not match the fixture")
        expected_bytes = visible.text.encode("utf-8")
        if source.invocation_reference is not None:
            raw = inputs.directory_connector(source.external_subject_reference)
            if raw != expected_bytes:
                raise ValueError("directory connector returned a different result")
        else:
            raw = expected_bytes
        proof, ingress = inputs.observe_source(source, raw)
        verify_fixture_delivery(source, proof)
        source_id = _admit_checkpoint_source(service, proof, raw, ingress)
        subject = proof.subject.subject
        if proof.kind == "anonymous_report":
            intake = OwnershipIntake(source_id, "unverified_report", subject)
        elif source.modality == "quoted_or_pasted":
            intake = OwnershipIntake(source_id, "pasted_note", subject)
        elif ownership_assertion_spans(VerifiedOwnershipSource(proof, visible.text)) is not None:
            intake = OwnershipIntake(source_id, "ownership_assertion", subject)
        else:
            intake = OwnershipIntake(source_id, "source_only", subject)
        deliveries.append(_Delivery(proof, raw, ingress, intake))
        return intake

    replay: _Replay | None = None
    ranked_reads: list[RankedOwnershipEvidenceResponseV1 | None] = []

    def read_checkpoint(request: RuntimeCheckpointReadRequest) -> GovernedOwnershipRead | None:
        nonlocal replay
        replay = _replay_checkpoint_deliveries(inputs, journal, deliveries)
        read = _read_ranked_checkpoint(inputs, request, replay, deliveries)
        ranked_reads.append(read.response if read is not None else None)
        return read

    if normalization is not None and inputs.read_access is not None:
        scores = evaluate_governed_ownership_scenario(
            scenario=world, session=_DirectoryOwnershipSession(ingest, read_checkpoint),
        )
    else:
        for position, source in enrolled.items():
            ingest(position, runtime_observation(observations[source.observation_index]))
        replay = _replay_checkpoint_deliveries(inputs, journal, deliveries)
        scores = ()
    if replay is None or len(deliveries) != len(enrolled):
        raise ValueError("directory checkpoint did not consume its entire enrolled source prefix")
    directory, = (entry for entry in deliveries if isinstance(entry.proof, DirectoryToolCompletionV1))
    first_attempts = replay.attempts
    evidence: dict[str, object] = {
        "status": "directory_extraction_attempted" if first_attempts else "directory_admission_verified",
        "fixture_version": fixture.version,
        "scenario_family": world.family,
        "fixture_digest": fixture_digest,
        "wheel_sha256": inputs.authority.verified_wheel_sha256,
        "source_id": directory.intake.source_id,
        "source_digest": coordinate.content_digest,
        "controlled_sdk_attempts": len(first_attempts),
        "controlled_sdk_attempt_trace": [asdict(attempt) for attempt in first_attempts],
        "replay_write_revision": replay.revision,
        "release_qualification": False,
    }
    if not scores:
        return evidence
    score, ranked = scores[-1], ranked_reads[-1]
    evidence.update(
        judge_verdict=score.judge.verdict.value,
        judge_failures={
            vote.judge_id: vote.failure_buckets for vote in score.judge.votes
            if vote.verdict == JudgeVerdict.FAIL and vote.judge_id in score.judge.required_judge_ids
        },
        governed_prefix_issues=score.issues,
        original_prefix_observation_count=score.observations_seen,
        outside_diagnostic_enrollment=score.observations_outside_enrollment,
    )
    if len(scores) > 1:
        evidence["checkpoints"] = [
            {
                "question": batch.checkpoint.query_or_task,
                "verdict": result.judge.verdict.value,
                "judge_failures": {
                    vote.judge_id: vote.failure_buckets for vote in result.judge.votes
                    if vote.verdict == JudgeVerdict.FAIL and vote.judge_id in result.judge.required_judge_ids
                },
                "issues": result.issues,
                "scoped_result": response.model_dump(mode="json") if response is not None else None,
            }
            for batch, result, response in zip(runtime_checkpoint_batches(world), scores, ranked_reads, strict=True)
        ]
    if any(result.judge.verdict != JudgeVerdict.PASS for result in scores) or score.observed_prefix is None or ranked is None:
        evidence["status"] = "directory_ranked_checkpoint_unverified"
        return evidence
    claims = score.observed_prefix.claims
    claims_by_source = {claim.source_id: claim.claim_id for claim in claims}
    committed_coordinates = {
        (claim.source_id, claim.source_digest, claim.preparation_fingerprint, claim.segment_id)
        for claim in claims
    }
    dispatch_coordinates = tuple(
        (attempt.source_id, attempt.source_digest, attempt.preparation_fingerprint, attempt.segment_id)
        for attempt in first_attempts
    )
    succeeded = tuple(
        coordinate for coordinate, attempt in zip(dispatch_coordinates, first_attempts, strict=True)
        if attempt.provider_status is ProviderAttemptStatus.SUCCEEDED and attempt.semantic_validation == "accepted"
    )
    if (
        len(succeeded) != len(committed_coordinates)
        or set(succeeded) != committed_coordinates
        or not set(dispatch_coordinates).issubset(committed_coordinates)
        or any(attempt.outcome == "dispatched" for attempt in first_attempts)
        or len({attempt.attempt_id for attempt in first_attempts}) != len(first_attempts)
    ):
        raise ValueError("governed directory controlled dispatch did not reconcile with committed sources")
    directory_attempt_outcomes = tuple(
        attempt.outcome for attempt in first_attempts if attempt.source_id == directory.intake.source_id
    )
    checkpoint = world.checkpoints[-1]
    evidence.update(
        status="directory_checkpoint_verified",
        preserved_fixture_question=checkpoint.query_or_task,
        checkpoint_input="resolved_authenticated_source_labels",
        scoped_result=ranked.model_dump(mode="json"),
        committed_claims_by_source=claims_by_source,
        verified_prefix=asdict(score.observed_prefix),
        provider_evidence=_collect_checkpoint_provider_evidence(replay, deliveries).model_dump(mode="json"),
        verified_directory_retry=directory_attempt_outcomes == ("sdk_error", "response_received"),
    )
    return evidence


@dataclass(frozen=True)
class _Replay:
    reopened: ProviderMemoryService
    journal: JsonlMemoryPlaneStore
    revision: int
    attempts: tuple[ProjectAssertionDispatch, ...]


def _collect_checkpoint_provider_evidence(replay: _Replay, deliveries: list[_Delivery]) -> GovernedProviderEvidence:
    service = replay.reopened
    profile = service._bootstrap_profile
    if profile is None:
        raise ValueError("directory provider inventory lacks a verified bootstrap profile")
    grants = {
        item.intake.source_id: service._resolve_ingress(item.ingress)
        for item in deliveries if item.intake.role == "ownership_assertion"
    }

    def collect(revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> GovernedProviderEvidence:
        if revision != replay.revision:
            raise ValueError("directory provider inventory changed after authorization")
        snapshot = {record.memory_id: record for record in records}
        terminals = []
        for item in deliveries:
            if item.intake.role != "ownership_assertion":
                continue
            identity = item.proof.delivery_identity
            index_id = source_admission_index_record_id(identity.delivery_key_digest)
            index_record, source = snapshot.get(index_id), snapshot.get(item.intake.source_id)
            if index_record is None or source is None or not is_protected_admission_record(
                index_record, record_id=index_id, source_kind="semantic_ingestion_admission_index",
            ):
                raise ValueError("directory provider inventory is missing admitted source authority")
            index = ProtectedAdmissionIndex.model_validate(index_record.content)
            scopes = index.authorize(delivery=identity, ingress=grants[source.memory_id])
            if scopes is None:
                raise ValueError("directory provider inventory authorization expired")
            terminal = service._semantic_atomic_store.reload_admitted_source_terminal_v3(
                operation_fence=index.operation_fence_binding, source=source,
                required_scopes=scopes,
                snapshot=snapshot, verified_profile=profile,
            )
            if terminal is None:
                raise ValueError("directory provider inventory is missing a completed source terminal")
            terminals.append(terminal)
        return collect_measured_provider_evidence(
            (ObservedScenarioProviderEvidence(0, replay.attempts, tuple(terminals)),),
        )

    result = replay.journal.read_verified_write_snapshot_linearized(collect)
    if not isinstance(result, GovernedProviderEvidence):
        raise ValueError("directory provider inventory is unavailable")
    return result


def _replay_checkpoint_deliveries(
    inputs: DirectoryCheckpointRuntimeInputs,
    journal: JsonlMemoryPlaneStore,
    deliveries: list[_Delivery],
) -> _Replay:
    reopened = _open_checkpoint_writer(inputs)
    before_replay, _ = journal.read_write_snapshot()
    normalization = inputs.normalization
    attempts = normalization.attempts() if normalization is not None else ()
    for entry in deliveries:
        if _admit_checkpoint_source(reopened, entry.proof, entry.raw, entry.ingress) != entry.intake.source_id:
            raise ValueError("governed directory admission replay is unavailable")
    if normalization is not None and normalization.attempts() != attempts:
        raise ValueError("exact directory replay unexpectedly dispatched")
    after_replay, _ = journal.read_write_snapshot()
    if before_replay != after_replay:
        raise ValueError("exact directory replay changed the durable writer revision")
    return _Replay(reopened, journal, after_replay, attempts)


def _read_ranked_checkpoint(
    inputs: DirectoryCheckpointRuntimeInputs, visible: RuntimeCheckpointReadRequest,
    replay: _Replay, deliveries: list[_Delivery],
) -> GovernedOwnershipRead | None:
    read_access = inputs.read_access
    if read_access is None:
        return None
    request = resolve_governed_ownership_query(
        visible.query_or_task, reference_time=visible.reference_time, language=visible.query_language,
        sources=((entry.proof, entry.raw) for entry in deliveries),
    )
    if request is None:
        return None
    directory, = (entry for entry in deliveries if isinstance(entry.proof, DirectoryToolCompletionV1))
    host_request = read_access.prepare(replay.reopened)
    if (
        visible.task_id not in (None, host_request.task_id)
        or visible.session_id not in (None, host_request.session_id)
        or visible.user_id not in (None, host_request.authenticated.principal_id)
    ):
        return None
    access = OwnershipEvidenceReadIngress(directory.ingress, host_request)
    if inputs.family in {"source_trust_conflict", "belief_dependency_and_reranking"} and not _verify_ownership_cutover(
        replay, request, access, directory, deliveries,
    ):
        return None
    ranked = replay.reopened.retrieve_context(request, opaque_host_ingress=access)
    selected = ranked.selected
    by_source = {delivery.intake.source_id: delivery for delivery in deliveries}
    source = by_source.get(selected.source_id) if selected is not None else None
    if (
        ranked.status != "selected" or selected is None or source is None
        or source.intake.role != "ownership_assertion"
        or selected.content_digest != source.proof.content_digest
        or selected.quote.encode("utf-8") != source.raw
        or selected.observed_at != source.proof.source_time
        or selected.quote_start != 0 or selected.quote_end != len(selected.quote)
    ):
        return None
    prefix = _observe_verified_prefix(replay, deliveries, request.subject, inputs.now_provider)
    excluded: list[OwnershipClaimEvidenceV1] = []
    if inputs.family in {"current_vs_historical_truth", "modality_suppression"}:
        for alternative in deliveries:
            if (
                alternative is source or alternative.intake.role != "ownership_assertion"
                or alternative.intake.subject != request.subject or alternative.proof.source_time > visible.reference_time
            ):
                continue
            other = replay.reopened.retrieve_context(
                RankedOwnershipEvidenceRequestV1(subject=request.subject, reference_time=alternative.proof.source_time),
                opaque_host_ingress=access,
            ).selected
            if other is None or other.source_id != alternative.intake.source_id or other.quote.encode("utf-8") != alternative.raw:
                return None
            excluded.append(other)
    return GovernedOwnershipRead(request, ranked, source.proof.subject, prefix, tuple(excluded))


def _verify_ownership_cutover(
    replay: _Replay, request: RankedOwnershipEvidenceRequestV1, access: OwnershipEvidenceReadIngress,
    directory: _Delivery, deliveries: list[_Delivery],
) -> bool:
    report, = (entry for entry in deliveries if entry.intake.role == "unverified_report")
    prior, = (entry for entry in deliveries if entry.intake.role == "ownership_assertion" and entry is not directory)

    def retrieve(at: datetime) -> RankedOwnershipEvidenceResponseV1:
        return replay.reopened.retrieve_context(
            RankedOwnershipEvidenceRequestV1(subject=request.subject, reference_time=at, purpose=request.purpose),
            opaque_host_ingress=access,
        )

    historical = retrieve(directory.proof.source_time - timedelta(microseconds=1))
    at_directory = retrieve(directory.proof.source_time)
    before_report = retrieve(report.proof.source_time - timedelta(microseconds=1))
    at_report = retrieve(report.proof.source_time)
    return (
        historical.selected is not None and historical.selected.source_id == prior.intake.source_id
        and not historical.reports
        and at_directory.selected is not None and at_directory.selected.source_id == directory.intake.source_id
        and not at_directory.reports and before_report == at_directory
        and at_report.selected == at_directory.selected
        and tuple(item.source_id for item in at_report.reports) == (report.intake.source_id,)
    )


def _observe_verified_prefix(
    replay: _Replay, deliveries: list[_Delivery], subject: OwnershipSubjectV1,
    now: Callable[[], datetime],
) -> ObservedOwnershipPrefix:
    atomic = replay.reopened._semantic_atomic_store

    def read(revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> DetachedSemanticObservationAuthority:
        if revision != replay.revision:
            raise ValueError("governed directory structural evidence changed before release")
        return atomic.read_detached_observation_authority(
            write_revision=revision, records=records, snapshot_created_at=now(),
        )

    detached = replay.journal.read_verified_write_snapshot_linearized(read)
    if not isinstance(detached, DetachedSemanticObservationAuthority):
        raise ValueError("verified directory structural evidence is unavailable")
    if ownership_alias_evidence_from_detached(detached, subject=subject) is None:
        raise ValueError("verified directory ownership alias is unavailable")
    records = {record.memory_id: record for record in detached.records}
    delta_by_digest = {delta.delta_digest: delta for delta in detached.graph_deltas}
    expected_commits = {entry.intake.source_id for entry in deliveries if entry.intake.role == "ownership_assertion"}
    if (
        {entry.delta.source_id for entry in detached.observation.entries} != expected_commits
        or {source for delta in detached.graph_deltas for source in delta.source_ids} != expected_commits
        or {entry.source_id for entry in detached.semantic_state.materialized_records} != expected_commits
    ):
        raise ValueError("directory structural evidence contains an unexpected source")
    claims = []
    source_only_ids = []
    reports = []
    pasted_notes = []
    for delivery in deliveries:
        source_id = delivery.intake.source_id
        source = records.get(source_id)
        if (
            source is None
            or not is_protected_admission_record(source, record_id=source_id, source_kind="semantic_ingestion_source")
            or source.text.encode("utf-8") != delivery.raw
            or read_ownership_source(source) != delivery.proof
        ):
            raise ValueError("directory retained source does not match its authenticated admission")
        entries = tuple(entry for entry in detached.observation.entries if entry.delta.source_id == source_id)
        materialized = tuple(entry for entry in detached.semantic_state.materialized_records if entry.source_id == source_id)
        if delivery.intake.role != "ownership_assertion":
            if entries or materialized or any(source_id in delta.source_ids for delta in detached.graph_deltas):
                raise ValueError("directory source-only observation produced a graph or terminal effect")
            source_only_ids.append(source_id)
            if delivery.intake.role == "unverified_report":
                report = read_ownership_report(source)
                alias = ownership_alias_evidence_from_detached(detached, subject=delivery.intake.subject)
                if report is None or alias is None or report.alias.logical_entity_id != alias.logical_entity_id:
                    raise ValueError("directory report lacks retained unverified evidence")
                reports.append(source_id)
            if delivery.intake.role == "pasted_note":
                index_id = source_admission_index_record_id(delivery.proof.delivery_identity.delivery_key_digest)
                outcome_id = index_id + ":outcome"
                outcome_record = records.get(outcome_id)
                if outcome_record is None or not is_protected_admission_record(
                    outcome_record, record_id=outcome_id, source_kind="semantic_ingestion_profile_outcome",
                ):
                    raise ValueError("pasted note lacks a verified source-only outcome")
                outcome = ProfileInputOutcome.model_validate(outcome_record.content)
                if (
                    outcome.kind != "unsupported_input" or outcome.reason != "unsupported_grammar"
                    or outcome.source_admission.source_id != source_id
                    or outcome.source_admission.source_digest != source_admission_source_digest(source)
                ):
                    raise ValueError("pasted note incorrectly qualified for extraction")
                pasted_notes.append(source_id)
            continue
        terminals = tuple(item.delta for item in entries if isinstance(item.delta, SourceFinalizationObservationDelta))
        if len(terminals) != 1 or terminals[0].source_outcome.final_status != "fully_committed":
            raise ValueError("directory ownership assertion lacks a verified committed source terminal")
        terminal = terminals[0]
        groups = tuple(item for item in entries if isinstance(item.delta, IngestionObservationDelta))
        if (
            terminal.source_digest != source_admission_source_digest(source)
            or terminal.delivery_key_digest != delivery.proof.delivery_identity.delivery_key_digest
            or terminal.delivery_principal_binding_digest != delivery.proof.delivery_identity.delivery_principal_binding_digest
            or set(terminal.source_outcome.group_result_digests) != {item.result_digest for item in groups}
        ):
            raise ValueError("directory source terminal does not bind its admitted source and groups")
        owner_claims = tuple(item.record for item in materialized if isinstance(item.record, ClaimAssertion))
        if len(owner_claims) != 1:
            raise ValueError("directory ownership assertion lacks a unique materialized claim")
        claim = owner_claims[0]
        identity = claim.claim_identity
        if identity is None:
            raise ValueError("directory ownership claim is missing its semantic identity")
        slot = identity.assertion_key_at_recording.slot
        alias = ownership_alias_evidence_from_detached(detached, subject=delivery.intake.subject)
        if (
            slot.predicate_id != "project_owner"
            or alias is None or slot.subject_logical_entity_id != alias.logical_entity_id
            or claim.operation_id not in terminal.operation_ids
            or not any(
                change.record_id == claim.claim_assertion_id and change.after_digest == claim.record_digest
                for entry in groups if isinstance(entry.delta, IngestionObservationDelta)
                if (delta := delta_by_digest.get(entry.delta.graph_revision_delta_digest or "")) is not None
                for change in delta.record_changes
            )
        ):
            raise ValueError("directory ownership claim is missing from the verified source graph delta")
        compiled_inputs = tuple(
            materialized.reduction.native_compilation.operation_input
            for group in detached.group_requests
            if group.operation_fence_binding.operation_fence_id == terminal.operation_fence_id
            for materialized in group.ordered_operation_inputs
            if materialized.operation_id == claim.operation_id
        )
        if len(compiled_inputs) != 1:
            raise ValueError("verified directory claim has no unique compiled proposal")
        compiled = compiled_inputs[0]
        proposal = compiled.normalized_proposal
        if (proposal.source_id, proposal.source_digest) != (source_id, terminal.source_digest):
            raise ValueError("verified directory proposal does not bind the terminal source")
        claims.append(ObservedOwnershipClaim(
            source_id=source_id, source_digest=terminal.source_digest,
            preparation_fingerprint=proposal.preparation_fingerprint, segment_id=proposal.segment_id,
            operation_fence_id=terminal.operation_fence_id, claim_id=claim.claim_assertion_id,
            subject_binding_digest=delivery.intake.subject.binding_digest(), subject_logical_entity_id=slot.subject_logical_entity_id,
            source_terminal_digest=terminal.source_outcome.record_digest,
        ))
    return ObservedOwnershipPrefix(
        detached.graph.graph_revision, detached.observation.head.observation_revision,
        tuple(claims), tuple(source_only_ids), tuple(reports), tuple(pasted_notes),
    )


def resolve_governed_ownership_query(
    query: str, *, reference_time: datetime, language: str, sources: Iterable[tuple[OwnershipSourceProof, bytes]],
) -> RankedOwnershipEvidenceRequestV1 | None:
    """Resolve the original question using only replayed host-authenticated source labels."""
    subjects: dict[str, OwnershipSubjectV1] = {}
    names: dict[str, set[str]] = {}
    directory_cutovers: dict[str, list[datetime]] = {}
    for proof, raw in sources:
        if proof.source_time > reference_time or proof.kind == "anonymous_report":
            continue
        mention = proof.subject
        subject = mention.subject
        subject_id = subject.binding_digest()
        subjects[subject_id] = subject
        labels = names.setdefault(subject_id, set())
        labels.add(mention.quote)
        if isinstance(proof, DirectoryToolCompletionV1):
            directory_cutovers.setdefault(subject_id, []).append(proof.source_time)
        if proof.kind == "participant_assertion" and subject.kind == "project":
            alias = _authored_project_alias(proof, raw)
            if alias is not None:
                labels.add(alias)

    analysis = EnglishLexicalQueryAnalyzer().analyze(
        query=query, language=language, reference_time=reference_time, anchor_catalog=TemporalAnchorCatalog(),
        entity_candidates=[
            TemporalEntityCandidate(entity_id=key, names=sorted(labels), entity_type=subjects[key].kind)
            for key, labels in names.items()
        ],
    )
    frame = analysis.temporal_frame
    if (
        analysis.predicate_id != "owner"
        or analysis.abstention_reason is not None
        or frame is None
        or frame.temporal_kind not in {QueryTemporalKind.CURRENT, QueryTemporalKind.BELIEF, QueryTemporalKind.HISTORICAL}
        or (frame.temporal_kind == QueryTemporalKind.CURRENT and frame.evaluation_time != reference_time)
        or (frame.temporal_kind == QueryTemporalKind.BELIEF and frame.evaluation_time not in (None, reference_time))
        or len(frame.resolved_entity_ids) != 1
    ):
        return None
    subject_id = frame.resolved_entity_ids[0]
    resolved = subjects.get(subject_id)
    if resolved is None or resolved.kind != "project":
        return None
    if frame.temporal_kind == QueryTemporalKind.HISTORICAL:
        if frame.valid_from is None or frame.valid_to is None or frame.valid_from >= reference_time:
            return None
        until = min(frame.valid_to, reference_time)
        question = normalize_query_text(query).replace("-", " ")
        if contains_query_phrase(question, "before"):
            if not any(contains_query_phrase(question, anchor) for anchor in ("org directory update", "directory correction")):
                return None
            anchors = directory_cutovers.get(subject_id, ())
            if len(anchors) != 1:
                return None
            until = min(until, anchors[0])
        if until <= frame.valid_from:
            return None
        reference_time = until - timedelta(microseconds=1)
    return RankedOwnershipEvidenceRequestV1(
        subject=resolved, reference_time=reference_time,
        purpose="belief" if frame.temporal_kind == QueryTemporalKind.BELIEF else "answer",
    )


def _authored_project_alias(proof: HostObservedSourceV1, raw: bytes) -> str | None:
    """Read a visible alias label from the verified project introduction."""
    if sha256(raw).hexdigest() != proof.content_digest:
        return None
    text = raw.decode("utf-8")
    mention = proof.subject
    if not mention.matches(text):
        return None
    before, after = text[:mention.start], text[mention.end:]
    if before == "" and after.startswith(" is a project also called ") and after.endswith("."):
        alias = after.removeprefix(" is a project also called ").removesuffix(".")
    elif before == "The " and after.startswith(" project is also known as ") and after.endswith("."):
        alias = after.removeprefix(" project is also known as ").removesuffix(".")
    elif before.endswith(" is an alias for the ") and after == " project.":
        alias = before.removesuffix(" is an alias for the ")
    else:
        return None
    if not alias or alias != alias.strip() or any(character in alias for character in ".!?;\r\n"):
        return None
    return alias


def _open_checkpoint_writer(inputs: DirectoryCheckpointRuntimeInputs, *, fresh: bool = False) -> ProviderMemoryService:
    normalization = inputs.normalization
    capability = inputs.capability
    if normalization is not None:
        capability = replace(
            capability,
            source_normalization_host_bundle_builder=normalization.new_normalization_builder(),
            policy_provider=normalization.policy_provider,
        )
    return open_directory_checkpoint_writer(
        authority=inputs.authority,
        capability=capability,
        now_provider=inputs.now_provider,
        source_verifier=inputs.source_verifier,
        source_only=normalization is None,
        egress_policy=normalization.egress_policy if normalization is not None else None,
        report_policy_digest=normalization.policy_digest if normalization is not None else None,
        scoped_read_authority=inputs.read_access.host_authority if inputs.read_access is not None else None,
        ownership_trust_policy=(
            normalization.policy_provider.arbitration_bundle.trust_policy if normalization is not None else None
        ),
        provision_scoped_read=inputs.read_access.provision if fresh and inputs.read_access is not None else None,
    )


def verify_fixture_delivery(source: DirectoryFixtureSource, proof: OwnershipSourceProof) -> None:
    if source.invocation_reference is not None:
        if not isinstance(proof, DirectoryToolCompletionV1) or proof.invocation_reference != source.invocation_reference:
            raise ValueError("directory host completion does not bind the fixture")
    elif not isinstance(proof, HostObservedSourceV1) or proof.kind != (
        "anonymous_report" if source.modality == "third_party_claim" else "participant_assertion"
    ):
        raise ValueError("directory observed source does not bind the fixture")
    if (
        proof.delivery_identity.normalized_delivery_id.value != source.delivery_reference
        or proof.source_time != source.timestamp
        or proof.content_digest != source.content_digest
        or proof.subject.start != source.subject_start
        or proof.subject.quote != source.subject_quote
        or proof.subject.subject.connector_namespace != DIRECTORY_FIXTURE_AUTHORITY
        or proof.subject.subject.kind != source.subject_kind
        or proof.subject.subject.external_id != source.external_subject_reference
    ):
        raise ValueError("directory host completion does not bind the fixture")


def _admit_checkpoint_source(
    service: ProviderMemoryService, proof: OwnershipSourceProof, original_bytes: bytes, ingress: AuthenticatedHostIngress,
) -> str:
    if isinstance(proof, DirectoryToolCompletionV1):
        admission = service.submit_tool_result(
            proof=proof, original_bytes=original_bytes, authenticated_host_ingress=ingress,
        )
    else:
        admission = service.submit_observed_source(
            proof=proof, original_bytes=original_bytes, authenticated_host_ingress=ingress,
        )
    if len(admission.transcript_ids) != 1:
        raise ValueError("governed directory admission is unavailable")
    return admission.transcript_ids[0]
