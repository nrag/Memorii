"""Compose the read-only entity extractor with the existing Luna and Stanza runtime."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from hashlib import sha256
from threading import Lock

from pydantic import ValidationError

from memorii.core.semantic_ingestion.belief_entity_assessment import assess_resolved
from memorii.core.semantic_ingestion.belief_entity_business_evidence import (
    business_profile_applies,
    qualify_business_record,
    refine_stanza_types,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefPolicy,
    DispatchDiagnostic,
    EntityBeliefReader,
    ExtractionResult,
    MemberDiagnostic,
    ProviderDispatchBounds,
    QualificationPack,
    ResolvedStage,
    SourceDiagnostics,
    SourceEgressPermit,
    SourceEntity,
    SourceEvidence,
    SourceMessage,
    SourceRelationship,
    SourceStage,
    UnresolvedItem,
)
from memorii.core.semantic_ingestion.belief_entity_conversation import qualify_conversation_facts
from memorii.core.semantic_ingestion.belief_entity_conversation_proof import (
    qualify_conversation_proof,
    verify_conversation_proof,
)
from memorii.core.semantic_ingestion.belief_entity_discovery import (
    CATALOGUE_MODES,
    CONTEXT_MODES,
    STATEMENT_MODES,
    DiscoveryProfile,
    DiscoveryTrace,
    IndexedDispatch,
)
from memorii.core.semantic_ingestion.belief_entity_mentions import with_nominal_mentions
from memorii.core.semantic_ingestion.belief_entity_nominations import with_nominations
from memorii.core.semantic_ingestion.belief_entity_qualification import (
    qualify_attested_records,
    qualify_candidate,
    slot_orientations,
)
from memorii.core.semantic_ingestion.belief_entity_reader import invalidate_snapshot, resolve_source
from memorii.core.semantic_ingestion.belief_entity_source_evidence import (
    BOOKING_EVIDENCE_PREDICATES,
    extract_source_evidence,
    qualify_booking_evidence,
)
from memorii.core.semantic_ingestion.belief_entity_versioned_slot import (
    qualify_versioned_slot,
    verify_versioned_slot,
)
from memorii.core.semantic_ingestion.context_dispatch import ContextTrial, ReviewClient
from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV2,
    is_luna_recovery_dispatch_transition,
    parse_luna_dispatch_progress,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesSdkFactory
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateBatch, StanzaCandidateExtractor
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1
from memorii.core.semantic_ingestion.stanza_only_luna_transport import StanzaOnlyLunaTransport
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1, StanzaOnlyRuntime
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion, build_suggestions

_LOGGER = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


class _SourceJournal:
    """Reserve and settle attempts for one exact runtime request in memory."""

    def __init__(self, request: StanzaOnlyRequestV1) -> None:
        self._request = request
        self._state: LunaRecoveryDispatchProgressV2 | None = None
        self._lock = Lock()

    def read(self) -> tuple[bool, object]:
        with self._lock:
            return True, self._state.model_dump(mode="json") if self._state is not None else None

    def advance(self, *, expected: object, updated: object) -> bool:
        with self._lock:
            prior = self._state.model_dump(mode="json") if self._state is not None else None
            if prior != expected or not is_luna_recovery_dispatch_transition(prior, updated):
                return False
            next_state = parse_luna_dispatch_progress(updated)
            if not isinstance(next_state, LunaRecoveryDispatchProgressV2) or (
                next_state.profile_digest, next_state.request_digest
            ) != (self._request.selection_digest, self._request.request_digest):
                return False
            self._state = next_state
            return True

    def bounds(self) -> ProviderDispatchBounds:
        with self._lock:
            dispatches = self._state.dispatches if self._state else ()
            return ProviderDispatchBounds(lower=len(dispatches) - int(dispatches[-1:] == ("reserved",)),
                                          upper=len(dispatches))


class _ObservedStanza(StanzaCandidateExtractor):
    def __init__(self, extractor: StanzaCandidateExtractor, trace: DiscoveryTrace | None = None) -> None:
        self.trace = trace
        self._delegate = extractor
        self.attempted = False
        self.batch: StanzaCandidateBatch | None = None
        self.prepared: StanzaCandidateBatch | None = None
        self._augmented: StanzaCandidateBatch | None = None
        self._local_trace: DiscoveryTrace | None = None

    def prepare(self, message: SourceMessage, fingerprint: str) -> tuple[MentionSuggestion, ...]:
        if not message.language:
            raise ValueError("Missing analysis language")
        self._local_trace = self.trace.hint_analysis() if self.trace else None
        raw = self._delegate.extract(text=message.text, language=message.language, trace=self._local_trace)
        if (raw.source_digest, raw.language, raw.analyzer_fingerprint) != (
            message.digest, message.language, fingerprint,
        ):
            raise ValueError("Unbound local analysis")
        self.prepared = raw
        self._augmented = with_nominal_mentions(raw, message.text)
        return build_suggestions(self._augmented, message.text)

    def extract(self, *, text: str, language: str, trace: DiscoveryTrace | None = None) -> StanzaCandidateBatch:
        self.attempted = True
        observer = self.trace or trace
        if self._augmented is not None and self.prepared is not None:
            if self.prepared.source_digest != sha256(text.encode()).hexdigest() or language != self.prepared.language:
                raise ValueError("Unbound native recovery")
            self.batch = self._augmented
            if observer is not None and self._local_trace is not None:
                observer.recover_hints(self._local_trace)
                observer.proposal("selected", self.prepared.proposal)
                observer.proposal("converted", self.batch.proposal)
            return self.batch
        if observer is None:
            batch = self._delegate.extract(text=text, language=language)
        else:
            observer.native()
            batch = self._delegate.extract(text=text, language=language, trace=observer)
            observer.proposal("selected", batch.proposal)
        self.batch = with_nominal_mentions(batch, text)
        if observer is not None:
            observer.proposal("converted", self.batch.proposal)
        return self.batch


class BeliefAwareEntityExtractor:
    """Return source-bound proposals from one message and a caller-owned read capability."""

    def __init__(self, *, extractor: StanzaCandidateExtractor, manifests: Mapping[str, tuple[str, str]],
                 selection_digest: str, model: str, credential_resolver: Callable[[], str | None],
                 sdk_factory: OpenAIResponsesSdkFactory | None = None,
                 processing_is_authorized: Callable[[SourceMessage], bool],
                 current_egress_permit: Callable[[SourceMessage, str], SourceEgressPermit | None],
                 qualification: QualificationPack, policy: BeliefPolicy,
                 clock: Callable[[], datetime] = _now,
                 discovery: DiscoveryProfile | None = None,
                 capture: Callable[[SourceMessage, StanzaOnlyCandidateV1, tuple[MemberDiagnostic, ...],
                                    frozenset[str]], None]
                 | None = None) -> None:
        self._analyzer = extractor
        self._manifests = dict(manifests)
        self._selection = selection_digest
        self._model = model
        self._credentials = credential_resolver
        self._sdk = sdk_factory
        self._can_process = processing_is_authorized
        self._egress = current_egress_permit
        self._qualification = QualificationPack.model_validate(qualification)
        self._orientations = slot_orientations(self._qualification)
        self._policy = BeliefPolicy.model_validate(policy)
        self._clock = clock
        self._capture = capture
        if discovery is not None and (capture is not None or discovery.selection != selection_digest
                                      or discovery.model != model):
            raise ValueError("Discovery requires one matching direct profile")
        self._discovery = discovery

    def _source_denial(self, message: SourceMessage) -> str | None:
        if not message.text or sha256(message.text.encode("utf-8")).hexdigest() != message.digest:
            return "source_binding_mismatch"
        if self._can_process(message) is not True:
            return "source_processing_unauthorized"
        profile = self._discovery
        if profile and not profile.permitted(message, profile.run_id, profile.mode):
            return "discovery_unauthorized"
        return None

    def source_processing_is_authorized(self, message: SourceMessage) -> bool:
        """Check the exact envelope and current host processing permission."""
        return self._source_denial(SourceMessage.model_validate(message)) is None

    @staticmethod
    def _unavailable(message: SourceMessage, reason: str, *, diagnostics: SourceDiagnostics | None = None,
                     bounds: ProviderDispatchBounds | None = None) -> SourceStage:
        base = diagnostics or SourceDiagnostics()
        return SourceStage(message=message, outcome="unavailable", source_diagnostics=base.model_copy(update={
            "reason": reason, "prebinding": "unavailable", "nominations": (),
        }),
            provider_dispatch_bounds=bounds or ProviderDispatchBounds(lower=0, upper=0),
            unresolved=(UnresolvedItem(reason=reason),))

    def extract_source(self, message: SourceMessage) -> SourceStage:
        return self._extract_source(message, None)

    def _context_allowed(self, trial: ContextTrial) -> bool:
        profile = self._discovery
        if (not profile or not profile.permits_trial or not profile.permits_trial(trial)
                or (profile.mode == "guidance") != (trial.guidance_registrations is not None)
                or (profile.mode == "experiments") != (trial.experiment_registrations is not None)
                or (profile.mode == "grounded") != (trial.grounded_registration is not None)
                or (profile.mode in CATALOGUE_MODES) != (trial.relation_registrations is not None)
                or not trial.active(profile.registration)):
            return False
        for item in (*trial.sources, trial.message):
            if item.scope != trial.message.scope or self._source_denial(item) is not None:
                return False
            try:
                permit = SourceEgressPermit.model_validate(self._egress(item, self._model))
            except ValidationError:
                return False
            if not permit.applies(item, self._model, self._clock()):
                return False
        return trial.current() and profile.permits_trial(trial)

    def _trial_current(self, trial: ContextTrial, resolved: ResolvedStage | None = None) -> bool:
        snapshot = resolved.read_context.snapshot if resolved else None
        if self._context_allowed(trial) and (snapshot is None or self._clock() < snapshot.expires_at):
            return True
        trial.revoke()
        return False

    def check_trial_access(self, trial: ContextTrial) -> None:
        """Recheck the original trial and snapshot before using the resolved result."""
        if trial.output.resolved is None or not self._trial_current(trial, trial.output.resolved):
            raise PermissionError("Trial access is unavailable")

    def _extract_source(self, message: SourceMessage, trace: DiscoveryTrace | None,
                        context: ContextTrial | None = None) -> SourceStage:
        """Check host authority, run the real producer, bind and locally qualify its members."""
        message = SourceMessage.model_validate(message)
        if self._discovery and self._discovery.mode in CONTEXT_MODES and context is None:
            return self._unavailable(message, "discovery_unauthorized")
        denial = self._source_denial(message)
        if denial is not None:
            return self._unavailable(message, denial)
        request = StanzaOnlyRequestV1.for_source(source_id=message.source_id, source_digest=message.digest,
            source_text=message.text, language=message.language or "und", selection_digest=self._selection)
        journal = _SourceJournal(request)
        analyzer = _ObservedStanza(self._analyzer, trace)
        profile = self._discovery
        indexed = IndexedDispatch(message, profile) if profile and profile.mode == "indexed" else None
        dispatches: list[DispatchDiagnostic] = []
        rejected: list[MemberDiagnostic] = []
        missing_credentials = False
        nomination: ProviderSemanticProposal | None = None

        def authorized(current: StanzaOnlyRequestV1) -> bool:
            return current == request and (
                self._trial_current(context) if context is not None else self._source_denial(message) is None
            )

        def credentials() -> str | None:
            nonlocal missing_credentials
            value = self._credentials()
            missing_credentials = not value
            return value

        trial = profile if profile and profile.mode in STATEMENT_MODES else None
        suggestions = None
        if trial is not None and trial.mode in ("suggested", "events", *CONTEXT_MODES):
            manifest = self._manifests.get(message.language or "")
            if manifest is None or not authorized(request):
                return self._unavailable(message, "local_analysis_unavailable")
            try:
                suggestions = analyzer.prepare(message, manifest[1])
            except (OSError, ValueError):
                return self._unavailable(message, "local_analysis_unavailable")
            if not authorized(request):
                return self._unavailable(message, "source_processing_unauthorized")
            if trace is not None:
                trace.suggestions(len(suggestions))
            if context is not None and context.relation_registrations is not None:
                context.output.suggestions = suggestions
                if context.guidance_registrations is not None and analyzer.prepared is not None:
                    context.output.sentences = analyzer.prepared.sentences
        transport = StanzaOnlyLunaTransport(model=self._model, is_authorized=authorized,
                                            credential_resolver=credentials, sdk_factory=self._sdk,
                                            indexed=indexed, trace=trace, profile=trial, suggestions=suggestions,
                                            hints=context.hints if context else ())

        def dispatch(current: StanzaOnlyRequestV1, *, source_text: str,
                     permit: Callable[[], bool]) -> ProjectAssertionDispatchResult:
            nonlocal nomination

            def source_egress_permitted() -> bool:
                supplied = self._egress(message, self._model)
                if supplied is None:
                    return False
                try:
                    egress = SourceEgressPermit.model_validate(supplied)
                except ValidationError:
                    return False
                return egress.applies(message, self._model, self._clock()) and permit()

            ordinal = len(dispatches) + 1
            if trace is not None:
                trace.begin(ordinal)
            result = transport(current, source_text=source_text, permit=source_egress_permitted, ordinal=ordinal)
            if context is not None and result.outcome == "denied":
                context.revoke()
            if indexed is not None and result.outcome == "accepted" and not indexed.matches(
                message, current.selection_digest, ordinal, result.proposal,
            ):
                result = ProjectAssertionDispatchResult("rejected", dispatched=result.dispatched)
            if trace is not None:
                if result.proposal is not None:
                    trace.proposal("converted", result.proposal)
                for item in result.rejected_members:
                    trace.rejection(item.local_id, item.reason)
            nomination = result.proposal
            dispatches.append(DispatchDiagnostic(ordinal=len(dispatches) + 1, outcome=result.outcome,
                                                  dispatched=result.dispatched))
            rejected.extend(MemberDiagnostic(member_id=item.local_id, stage="transport", disposition="rejected", reason=item.reason)
                            for item in result.rejected_members)
            return result

        runtime = StanzaOnlyRuntime(extractor=analyzer, manifests=self._manifests, selection_digest=self._selection,
                                   is_authorized=authorized, dispatch=dispatch)
        try:
            run = runtime.extract(request=request, source_text=message.text, journal=journal)
        except (OSError, ValueError):
            if not analyzer.attempted:
                raise
            run = None
        diagnostics = SourceDiagnostics(origin=run.origin if run else None, dispatches=tuple(dispatches),
            members=tuple(rejected), fallback_attempted=analyzer.attempted)
        bounds = journal.bounds()
        if not authorized(request):
            return self._unavailable(message, "source_processing_unauthorized", diagnostics=diagnostics, bounds=bounds)
        if business_profile_applies(message, self._qualification.business_profile):
            batch = analyzer.batch
            manifest = self._manifests.get(message.language or "")
            if batch is not None and manifest is not None and (
                batch.source_digest, batch.language, batch.analyzer_fingerprint,
            ) == (message.digest, message.language, manifest[1]):
                nomination = batch.proposal
            if nomination is not None:
                diagnostics = with_nominations(diagnostics, nomination, message.text)
        if run is None or run.candidate is None:
            return self._with_independent_source_facts(
                self._without_candidate(message, diagnostics, bounds, missing_credentials, run is not None), analyzer,
            )
        candidate = run.candidate
        if indexed is not None and candidate.origin == "luna" and not indexed.verified(candidate, len(dispatches)):
            return self._unavailable(message, "indexed_binding_mismatch", diagnostics=diagnostics, bounds=bounds)
        if trace is not None:
            trace.proposal("bound", candidate.proposal, candidate)
        rejected.extend(MemberDiagnostic(member_id=member, stage="binding", disposition="rejected", reason="invalid_source_evidence")
                        for member in candidate.rejected_members)
        entities, relationships, qualification, unresolved = qualify_candidate(message, candidate, self._qualification)
        if trace is not None:
            trace.source("verified", entities, relationships)
        if self._capture is not None:
            # This optional observer is isolated from the existing extraction path.
            try:
                self._capture(message.model_copy(deep=True), candidate.model_copy(deep=True),
                              tuple(item.model_copy(deep=True) for item in (*rejected, *qualification)),
                              frozenset(item.member_id for item in entities if item.distinguishing_key is None
                                        and item.issuer_namespace is None and item.literal is None
                                        and all(issue.member_id != item.member_id for issue in unresolved)))
            except (OSError, ValueError, TypeError, RuntimeError, LookupError):
                _LOGGER.warning("Optional candidate capture failed")
        failures = tuple(UnresolvedItem(member_id=item.member_id, reason=item.reason) for item in rejected)
        diagnostics = diagnostics.model_copy(update={"members": (*rejected, *qualification)})
        return self._with_independent_source_facts(SourceStage(message=message, entities=entities, relationships=relationships,
            unresolved=(*failures, *unresolved), outcome="partial" if failures or unresolved else "complete",
            source_diagnostics=diagnostics, provider_dispatch_bounds=bounds), analyzer)

    def _with_independent_source_facts(self, stage: SourceStage, analyzer: _ObservedStanza) -> SourceStage:
        if analyzer.trace is not None:
            analyzer.trace.source("proof", (), ())
        provider_unavailable = stage.outcome in {"source_only", "unavailable"}
        message = stage.message
        evidence, analysis = extract_source_evidence(
            message, self._qualification.source_evidence_forms, self._qualification.business_profile,
        )
        if analysis is not None:
            diagnostics = stage.source_diagnostics.model_copy(update={"source_evidence_analysis": analysis})
            if (reason := self._source_denial(message)) is not None:
                return self._unavailable(message, reason, diagnostics=diagnostics, bounds=stage.provider_dispatch_bounds)
            stage = stage.model_copy(update={"source_evidence": evidence, "source_diagnostics": diagnostics})
            if analysis == "available" and diagnostics.origin == "stanza" and stage.entities:
                stage = stage.model_copy(update={
                    "entities": refine_stanza_types(message, stage.entities, evidence, self._qualification),
                })
            if analysis == "coverage_limit":
                stage = stage.model_copy(update={
                    "unresolved": (*stage.unresolved, UnresolvedItem(reason="source_evidence_coverage_limit")),
                })
            booked = qualify_booking_evidence(message, evidence, self._policy)
            stage = self._attach_source_facts(stage, *self._give_proof_unique_members(stage, *booked),
                                              trace=analyzer.trace, collision="booking_evidence_member_collision")
            if booked[1] and provider_unavailable:
                stage = stage.model_copy(update={"outcome": "partial"})
            business = qualify_business_record(message, evidence, self._policy)
            stage = self._attach_source_facts(stage, *self._give_proof_unique_members(stage, *business),
                                              trace=analyzer.trace, collision="business_record_member_collision")
            if business[1] and provider_unavailable:
                stage = stage.model_copy(update={"outcome": "partial"})
        attested = qualify_attested_records(stage.message, self._qualification, self._policy)
        conversation = qualify_conversation_facts(stage.message, self._qualification, self._policy)
        stage = self._attach_source_facts(stage, *attested, trace=analyzer.trace, collision="attested_record_member_collision")
        stage = self._attach_source_facts(stage, *conversation, trace=analyzer.trace, collision="conversation_fact_member_collision")
        slot = qualify_versioned_slot(stage.message, self._qualification, self._policy, selection=self._selection)
        if slot[1]:
            if (reason := self._source_denial(stage.message)) is not None:
                return self._unavailable(stage.message, reason, diagnostics=stage.source_diagnostics,
                                         bounds=stage.provider_dispatch_bounds)
            stage = self._attach_source_facts(stage, *self._give_proof_unique_members(stage, *slot),
                                              trace=analyzer.trace, collision="versioned_slot_member_collision")
            if provider_unavailable:
                stage = stage.model_copy(update={"outcome": "partial"})
        profile = self._qualification.conversation_proof
        message = stage.message
        language = message.language
        if profile is None or language is None or not any(
            form.language == language for form in (*profile.forms, *profile.organization_counts)
        ):
            return stage
        manifest = self._manifests.get(language)
        batch = analyzer.prepared or analyzer.batch
        if manifest is not None and not analyzer.attempted and batch is None:
            try:
                if analyzer.trace is not None:
                    analyzer.trace.native(proof=True)
                batch = self._analyzer.extract(text=message.text, language=language)
            except (OSError, ValueError):
                batch = None
        if (reason := self._source_denial(message)) is not None:
            return self._unavailable(message, reason, diagnostics=stage.source_diagnostics, bounds=stage.provider_dispatch_bounds)
        valid = bool(batch and batch.sentences and manifest and (
            batch.source_digest, batch.language, batch.analyzer_fingerprint,
        ) == (message.digest, language, manifest[1]))
        diagnostics = stage.source_diagnostics.model_copy(update={"local_proof_analysis": "available" if valid else "unavailable"})
        stage = stage.model_copy(update={"source_diagnostics": diagnostics})
        if not valid or batch is None or manifest is None:
            return stage
        proved = qualify_conversation_proof(message, profile, self._policy, batch,
                                            selection=self._selection, fingerprint=manifest[1])
        proved = self._give_proof_unique_members(stage, *proved)
        verified = self._attach_source_facts(stage, *proved, trace=analyzer.trace, collision="conversation_proof_member_collision")
        if proved[1] and stage.outcome in {"source_only", "unavailable"}:
            return verified.model_copy(update={"outcome": "partial"})
        return verified

    def reassess_source(self, message: SourceMessage, original: SourceStage) -> SourceStage:
        """Repeat enrolled local proof checks against the original receipt without dispatching."""
        message = SourceMessage.model_validate(message)
        if original.message != message:
            return self._unavailable(message, "source_reassessment_binding_mismatch")
        if (reason := self._source_denial(message)) is not None:
            return self._unavailable(message, reason)
        stage = SourceStage(message=message, outcome="source_only", source_diagnostics=SourceDiagnostics(origin="source_only"),
                            provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0))
        return self._with_independent_source_facts(stage, _ObservedStanza(self._analyzer))

    def verify_source_evidence(self, message: SourceMessage, item: SourceEvidence) -> bool:
        """Re-derive the exact typed occurrence under the current authorized profile."""
        if self._source_denial(message) is not None:
            return False
        items, analysis = extract_source_evidence(
            message, self._qualification.source_evidence_forms, self._qualification.business_profile,
        )
        return analysis == "available" and item in items and self._source_denial(message) is None

    @staticmethod
    def _give_proof_unique_members(
        stage: SourceStage, entities: tuple[SourceEntity, ...], relationships: tuple[SourceRelationship, ...],
    ) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
        if not relationships:
            return entities, relationships
        occupied = {item.member_id for item in (*stage.entities, *stage.relationships, *stage.source_diagnostics.members)}

        def reserve(base: str) -> str:
            member = base
            suffix = 1
            while member in occupied:
                member = f"{base}:{suffix}"
                suffix += 1
            occupied.add(member)
            return member

        renamed = {entity.member_id: reserve(entity.member_id) for entity in entities}
        return tuple(entity.model_copy(update={"member_id": renamed[entity.member_id]}) for entity in entities), tuple(
            relationship.model_copy(update={"member_id": reserve(relationship.member_id),
                "subject_member_id": renamed[relationship.subject_member_id],
                "object": renamed[relationship.object] if isinstance(relationship.object, str) else relationship.object,
                "corrects_member_id": renamed[relationship.corrects_member_id] if relationship.corrects_member_id else None,
                "attributed_to_member_id": renamed[relationship.attributed_to_member_id]
                    if relationship.attributed_to_member_id else None}) for relationship in relationships
        )

    def source_proof_is_current(
        self, message: SourceMessage, qualification: QualificationPack, policy: BeliefPolicy,
        subject: SourceEntity, relationship: SourceRelationship, object_entity: SourceEntity | None = None,
    ) -> bool:
        if relationship.source_evidence_id is not None or relationship.predicate in BOOKING_EVIDENCE_PREDICATES:
            if (qualification.source_evidence_forms != self._qualification.source_evidence_forms
                    or qualification.business_profile != self._qualification.business_profile or policy != self._policy):
                return False
            if self._source_denial(message) is not None:
                return False
            items, analysis = extract_source_evidence(
                message, self._qualification.source_evidence_forms, self._qualification.business_profile,
            )
            if analysis != "available":
                return False
            if relationship.predicate in BOOKING_EVIDENCE_PREDICATES:
                entities, relationships = qualify_booking_evidence(message, items, self._policy)
            else:
                entities, relationships = qualify_business_record(message, items, self._policy)
            by_id = {entity.member_id: entity for entity in entities}
            for derived in relationships:
                if (subject != by_id[derived.subject_member_id].model_copy(update={"member_id": subject.member_id})
                        or isinstance(derived.object, str) != (object_entity is not None)):
                    continue
                if isinstance(derived.object, str) and (object_entity is None or object_entity != by_id[derived.object].model_copy(
                        update={"member_id": object_entity.member_id})):
                    continue
                if object_entity is not None and object_entity.member_id != relationship.object:
                    continue
                if relationship == derived.model_copy(update={
                    "member_id": relationship.member_id, "subject_member_id": subject.member_id,
                    "object": object_entity.member_id if object_entity is not None else derived.object,
                }):
                    return self._source_denial(message) is None
            return False
        if relationship.versioned_slot_proof is not None:
            return (self._qualification.versioned_slots == qualification.versioned_slots and policy == self._policy
                    and self._source_denial(message) is None and verify_versioned_slot(
                        message, self._qualification, policy, subject, relationship, selection=self._selection))
        return self.conversation_proof_is_current(message, qualification, policy, subject, relationship)

    def conversation_proof_is_current(
        self, message: SourceMessage, qualification: QualificationPack, policy: BeliefPolicy,
        subject: SourceEntity, relationship: SourceRelationship,
    ) -> bool:
        """Recheck an in-process proof against current source, selected profile and grants."""
        profile = self._qualification.conversation_proof
        manifest = self._manifests.get(message.language or "")
        return (profile is not None and profile == qualification.conversation_proof and policy == self._policy
                and manifest is not None and self._source_denial(message) is None
                and verify_conversation_proof(message, profile, policy, subject, relationship,
                                              selection=self._selection, fingerprint=manifest[1]))

    @staticmethod
    def _attach_source_facts(stage: SourceStage, entities: tuple[SourceEntity, ...],
                             relationships: tuple[SourceRelationship, ...], *, collision: str,
                             trace: DiscoveryTrace | None = None) -> SourceStage:
        if not relationships:
            return stage
        existing_ids = {item.member_id for item in (*stage.entities, *stage.relationships)}
        if existing_ids.intersection(item.member_id for item in (*entities, *relationships)):
            if trace is not None:
                trace.proof_collision(collision)
            return stage.model_copy(update={
                "outcome": "partial",
                "unresolved": (*stage.unresolved, UnresolvedItem(reason=collision)),
            })
        if trace is not None:
            trace.source("proof", entities, relationships, generator=collision.removesuffix("_member_collision"))
        members = tuple(MemberDiagnostic(
            member_id=item.member_id, stage="qualification", disposition="qualified", reason=item.reason,
        ) for item in relationships)
        diagnostics = stage.source_diagnostics.model_copy(update={"members": (*stage.source_diagnostics.members, *members)})
        return stage.model_copy(update={
            "entities": (*stage.entities, *entities),
            "relationships": (*stage.relationships, *relationships),
            "outcome": "partial" if stage.unresolved else "complete",
            "source_diagnostics": diagnostics,
        })

    def _without_candidate(self, message: SourceMessage, diagnostics: SourceDiagnostics, bounds: ProviderDispatchBounds,
                           missing_credentials: bool, completed_runtime: bool) -> SourceStage:
        last = diagnostics.dispatches[-1].outcome if diagnostics.dispatches else None
        if diagnostics.members and last in {"abstained", "rejected"}:
            return SourceStage(message=message, outcome="partial", provider_dispatch_bounds=bounds,
                source_diagnostics=diagnostics.model_copy(update={"reason": "analyzed_reply_members_rejected"}),
                unresolved=tuple(UnresolvedItem(member_id=item.member_id, reason=item.reason) for item in diagnostics.members))
        if completed_runtime and (last == "abstained" or diagnostics.fallback_attempted):
            reason = "primary_abstention" if last == "abstained" else "fallback_empty"
            return SourceStage(message=message, outcome="source_only", provider_dispatch_bounds=bounds,
                               source_diagnostics=diagnostics.model_copy(update={"reason": reason}))
        reasons = {"denied": "provider_egress_denied", "rejected": "malformed_provider_response",
                   "indeterminate": "provider_completion_uncertain", "unavailable": "provider_unavailable",
                   "retryable_failure": "fallback_unavailable" if diagnostics.fallback_attempted else "fallback_not_enrolled"}
        reason = reasons.get(last or "", "source_runtime_unavailable")
        if missing_credentials:
            reason = "missing_credentials"
        return self._unavailable(message, reason, diagnostics=diagnostics, bounds=bounds)

    def resolve(self, source: SourceStage, graph: EntityBeliefReader, *, context_as_of: datetime | None = None) -> ResolvedStage:
        """Perform the standalone keyed reader stage."""
        if (source.source_evidence or source.outcome not in {"unavailable", "source_only"}) and (
            reason := self._source_denial(source.message)
        ) is not None:
            denied = self._unavailable(source.message, reason, bounds=source.provider_dispatch_bounds)
            return invalidate_snapshot(denied, reason)
        return resolve_source(source, graph, self._clock, orientations=self._orientations, context_as_of=context_as_of)

    def assess(self, resolved: ResolvedStage) -> ExtractionResult:
        """Assess the resolved stage while its authorized snapshot is still current."""
        source = resolved.source
        if (source.source_evidence or source.outcome not in {"unavailable", "source_only"}) and (
            reason := self._source_denial(source.message)
        ) is not None:
            source = self._unavailable(source.message, reason, bounds=source.provider_dispatch_bounds)
            resolved = invalidate_snapshot(source, reason)
        snapshot = resolved.read_context.snapshot
        if snapshot is not None and snapshot.expires_at <= self._clock():
            resolved = invalidate_snapshot(source, "graph_snapshot_expired")
        return assess_resolved(resolved, self._policy)

    def extract(self, message: SourceMessage, graph: EntityBeliefReader, *,
                trial: ContextTrial | None = None) -> ExtractionResult:
        contextual = bool(self._discovery and self._discovery.mode in CONTEXT_MODES)
        if contextual != (trial is not None):
            raise ValueError("Context trial and profile must be selected together")
        if trial is not None:
            if trial.message != message or trial.reader is not graph or trial.output.started:
                raise ValueError("Wrong source, reader or reused context trial")
            trial.output.started = True
            if not self._trial_current(trial):
                raise PermissionError("Context trial is not authorized")
        if self._discovery is None:
            return self.assess(self.resolve(self.extract_source(message), graph))
        trace = DiscoveryTrace(message, self._discovery)
        stage = self._extract_source(message, trace, trial)
        if trial is not None:
            # Accounting survives even when the processing grant no longer allows trace publication.
            trial.output.primary_attempts = stage.source_diagnostics.dispatches
        resolved = self.resolve(stage, graph, context_as_of=trial.as_of if trial else None)
        result = self.assess(resolved)
        if trial is not None:
            def current() -> bool:
                return self._trial_current(trial, resolved)

            if not current():
                trace.finish_denied(stage)
                raise PermissionError("Trial access expired during extraction")
            trial.output.trace = trace
            if trial.experiment_registrations is not None or trial.grounded_registration is not None:
                from memorii.core.semantic_ingestion.experiment_review import review_mentions

                review_mentions(trial, result, trace)
                if not current():
                    trace.finish_denied(stage)
                    raise PermissionError("Trial access expired during local recovery")
            trace.finish(result)
            trial.review(result, ReviewClient(self._model, self._credentials, current, self._sdk))
            if not current():
                raise PermissionError("Trial access expired during review")
            trial.output.resolved = resolved
            return result
        if self._source_denial(message) is not None:
            denied = self._unavailable(message, "source_processing_unauthorized", bounds=stage.provider_dispatch_bounds)
            return self.assess(invalidate_snapshot(denied, "source_processing_unauthorized"))
        trace.finish(result)
        return result
