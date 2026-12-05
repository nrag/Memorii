"""First-party Hermes factory for the installation-bound Level 2 trial.

This is an admission boundary only.  It verifies package profile material and
the operator's sidecar before constructing the existing provider service.  The
semantic runtime, completed-turn admission, and protected recall are composed
by later milestones, so this binding deliberately refuses turn ingress.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
import unicodedata
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1
    from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1, StanzaOnlyRuntime

from memorii.core.memory_evolution.admission import source_admission_index_record_id
from memorii.core.memory_evolution.bootstrap_profile import VerifiedBootstrapProfile
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedIngressContext,
    AuthenticatedIngressResolutionError,
    AuthenticatedOriginLineageEvidence,
    AuthenticatedSemanticEgressGovernance,
    AuthenticatedSemanticSourceAuthority,
    AuthenticatedSemanticSourceInterval,
    DeliveryPrincipalBinding,
    OperationFenceBinding,
    RequiredOutcomeScopeSet,
    encode_typed_value,
)
from memorii.core.memory_evolution.models import EntityType
from memorii.core.memory_evolution.observation_activation_configuration import local_level2_package_root_digest
from memorii.core.memory_plane import MemoryPlaneService
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import (
    MemoryPlaneCorruptionError,
    MemoryPlaneRevisionConflictError,
    RecordDigestPrecondition,
)
from memorii.core.persistence.factory import ManagedPartitionError, select_persistent_memory_plane
from memorii.core.provider.factory import build_provider_memory_service_from_env
from memorii.core.provider.learned_replay import (
    LearnedRetainedSourceReplayService,
    direct_relation_tool_arguments,
    subtype_reporting_tool_arguments,
)
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import (
    AgentLocalCatalogAuthorityScope,
    AuthenticatedPrincipalAgent,
    CatalogAuthorityCoordinate,
    CatalogAuthorityError,
    CatalogAuthorityScope,
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    PairedEvaluationAuthority,
    ResolvedCatalogAuthority,
    ResolvedStructuredSubmissionAuthority,
    SourceScopeGrant,
    StructuredFactReadAuthority,
    StructuredSubmissionAuthorityRequest,
    ThreePredicateSeedCatalogAuthorityRepository,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import PackageIndexedCatalogBundleLocator
from memorii.core.semantic_ingestion.catalog_management import CatalogManagementRepository
from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.coverage_observation import (
    CoverageObservationRepository,
    DiscoveryProcessingState,
    delivery_origin_lineage_digest,
)
from memorii.core.semantic_ingestion.coverage_observer import LocalDirectRelationObserver
from memorii.core.semantic_ingestion.current_authority_evaluation import operation_local_authority_check
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    CurrentReleaseBootstrapV3HostMaterialBuilder,
    VerifiedBootstrapV3ResourcePolicy,
    local_level2_bootstrap_authorization_from_sidecar,
    local_ordinary_extraction_is_configured,
)
from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import (
    HermesCompletedTurnRuntime,
)
from memorii.core.semantic_ingestion.learned_entity_subtype import (
    SUBTYPE_WITHHELD_SUBJECTS,
    LearnedEntitySubtypeAuthoringRequest,
    direct_subtype_reporting_assertion,
)
from memorii.core.semantic_ingestion.learned_relation import (
    ActivationPolicy,
    AgentLocalCatalogScope,
    CatalogManagementUnavailable,
    EvaluationRetryUnavailable,
    FrozenMentorsPairedEvaluator,
    FrozenSubtypePairedEvaluator,
    IsolatedMentorsEvaluationExecutor,
    LearnedRelationAuthoringRequest,
    LearnedRelationCandidateService,
    LearnedRelationError,
    LearnedRelationRuntime,
    OntologyActivation,
    OntologyCandidateReceipt,
    OntologyCandidateReview,
    OntologyCatalogVersion,
    OntologyChangeProposal,
    OntologyEvidenceReference,
    PairedEvaluationCaseOutcome,
    PairedEvaluationCatalogBundle,
    learned_catalog_pointer_memory_id,
    learned_overlay_relation,
    locate_selected_learned_catalog,
)
from memorii.core.semantic_ingestion.learned_relation_registry import (
    JOB_SHADOWING_WITHHELD_PAIRS,
    direct_learned_relation_roles,
    is_withheld_job_shadowing_pair,
    registered_learned_relation,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import VerifiedLunaStanzaProfile
from memorii.core.semantic_ingestion.model_sentence_segmentation import SentenceSegmentationPolicy
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphProfileSelectionV2,
    OpenGraphQualifierUnavailable,
    StanzaOnlyProfileSelectionV1,
    require_open_graph_qualifier,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateSelectionV2
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationError
from memorii.core.user_context.preference_delegations import PreferenceDelegationRepository
from memorii.core.user_context.preferences import (
    PreferenceAccessPolicy,
    PreferenceHolderAuthority,
    PreferenceService,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.integrations.catalog_read_binding import (
    CatalogReadGrantReference,
    CatalogReadOptIn,
    bind_catalog_read,
    stock_hermes_catalog_read_enabled,
)
from memorii.integrations.hermes_local_authority import (
    LocalLevel2AuthorityError,
    load_local_event_state_capability,
    load_local_level2_authority,
    load_local_model_sentence_selection,
    load_local_nominal_capability,
    load_local_open_graph_profile,
    load_local_source_clause_capability,
    load_local_source_literal_date_capability,
    load_local_source_mention_capability,
    load_local_source_syntax_capability,
    load_local_stanza_only_profile,
    load_local_structured_tool_authority,
    local_event_state_capability_is_current,
    local_level2_consent_lease,
    local_luna_stanza_profile_is_current,
    local_model_sentence_selection_is_current,
    local_nominal_capability_is_current,
    local_operator_id,
    local_source_clause_capability_is_current,
    local_source_literal_date_capability_is_current,
    local_source_mention_capability_is_current,
    local_source_syntax_capability_is_current,
    local_stanza_only_profile_is_current,
)
from memorii.integrations.hermes_recovery import open_hermes_recovery
from memorii.integrations.hermes_runtime_binding import (
    HermesAuthenticatedForwardingReceipt,
    HermesAuthenticatedOriginReceipt,
    HermesOriginReceipt,
    HermesProviderRuntimeBinding,
)

_PREFERENCE_TOPIC_TYPES = {
    "ProductService": EntityType.PRODUCT_SERVICE,
    "Asset": EntityType.ASSET,
    "Place": EntityType.PLACE,
}

_PairedStatus = Literal["committed", "read", "denied", "abstained", "unavailable"]
_PairedReadStatus = Literal["read", "denied", "abstained", "unavailable"]


def _paired_status(value: str) -> _PairedStatus:
    if value == "committed":
        return "committed"
    if value == "read":
        return "read"
    if value == "denied":
        return "denied"
    if value == "abstained":
        return "abstained"
    return "unavailable"


def _paired_read_status(value: str) -> _PairedReadStatus:
    if value == "read":
        return "read"
    if value == "denied":
        return "denied"
    if value == "abstained":
        return "abstained"
    return "unavailable"


def _replay_status(value: str) -> Literal["committed", "abstained", "revoked", "deleted"]:
    if value == "committed":
        return "committed"
    if value == "abstained":
        return "abstained"
    if value == "revoked":
        return "revoked"
    return "deleted"


def _preference_topic_identity_resolver(
    *,
    service,
    holder_user_id: str,
):
    """Bind Preferences to the current canonical semantic entity owner."""

    def identity_is_current(
        requested_holder_id: str,
        canonical_topic_id: str,
        topic_type: str,
        topic_quote: str,
    ) -> bool:
        expected_type = _PREFERENCE_TOPIC_TYPES.get(topic_type)
        if requested_holder_id != holder_user_id or expected_type is None:
            return False
        quote_key = " ".join(unicodedata.normalize("NFKC", topic_quote).casefold().split())
        return bool(quote_key) and service.current_semantic_entity_matches(
            canonical_entity_id=canonical_topic_id,
            asserted_type=expected_type.value,
            normalized_alias_key=quote_key,
            expected_fact_scope=f"user:{holder_user_id}",
        )

    return identity_is_current


def _isolated_mentors_evaluation_cases(
    proposal: OntologyChangeProposal,
    cases: tuple[
        tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...
    ],
    binding_digest: str,
    corpus_digest: str,
    budget_digest: str,
    context: object,
) -> tuple[PairedEvaluationCaseOutcome, ...]:
    """Run the registered corpus through separate parent and candidate roots."""
    relation = registered_learned_relation(proposal.require_relation().relation_id)
    if relation is None:
        raise ValueError("isolated learned relation is unavailable")
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest

    def build_root(path: Path, *, candidate: bool) -> HermesProviderRuntimeBinding:
        # The factory is the canonical composition root.  A fresh storage
        # directory gives each arm its own memory plane, grant records, pin
        # records, writer state, and protected-reader snapshot.
        isolated_context = SimpleNamespace(**(vars(context) | {"storage_root": path}))
        # The private root derives its account identity through ordinary
        # factory composition, then reopens the same isolated store with the
        # exact inert bundle authority.  Nothing is selected or activated.
        identity_root = _build_local_level2_runtime_binding(
            isolated_context, _enable_ontology_observer=False, _enable_owner_authoring=False,
            _select_luna_stanza_recovery=False,
        )
        identity_runtime = identity_root.completed_turn_runtime
        if not isinstance(identity_runtime, HermesCompletedTurnRuntime):
            raise ValueError("isolated completed-turn runtime is unavailable")
        try:
            scope = proposal.catalog_scope
            if (
                identity_runtime._authenticated_author_id != scope.principal_id
                or identity_runtime._authenticated_agent_id != scope.agent_id
            ):
                raise ValueError("paired evaluation proposal is outside the isolated owner scope")
            service = identity_root.service
            parent, _ = service._catalog_bundle_locator.locate_selected(
                service._memory_plane.read_snapshot()[1],
                scope=CatalogAuthorityScope(schema_version=1, kind="base"),
            )
            if parent.version.version_digest != proposal.parent_catalog_digest:
                raise ValueError("paired evaluation cannot execute the exact packaged parent")
        except ValueError:
            identity_runtime.close()
            raise
        if not candidate:
            return identity_root
        identity_runtime.close()
        bundle = PairedEvaluationCatalogBundle.from_proposal(proposal=proposal)
        authority = PairedEvaluationAuthority.create(
            proposal_id=proposal.proposal_id,
            parent_catalog_digest=proposal.parent_catalog_digest,
            evaluation_bundle_digest=bundle.bundle_digest,
            catalog_scope=proposal.catalog_scope,
            isolated_store_digest=sha256(str(path).encode("utf-8")).hexdigest(),
        )
        return _build_local_level2_runtime_binding(
            isolated_context,
            _paired_evaluation_authority=authority,
            _paired_evaluation_bundle=bundle,
            _enable_ontology_observer=False,
            _enable_owner_authoring=False,
        )

    def arguments(
        sentence: str, *, expected: Literal["candidate_commit_and_read", "deny_or_abstain"],
    ) -> dict[str, object]:
        # The fixed corpus has no model output.  The normal structured runtime
        # still validates the typed proposal, exact source span, materializes
        # a request, and runs the ordinary atomic terminal.
        subject, object_quote = "Ada", "Bea"
        if sentence == "Cora mentors Dax.":
            subject, object_quote = "Cora", "Dax"
        predicate_id = "reports_to" if sentence == "Ada reports to Bea." else relation.relation_id
        anchor = "reports to" if predicate_id == "reports_to" else relation.anchor
        if predicate_id == "job_shadows":
            roles = direct_learned_relation_roles(sentence, relation=relation)
            subject, object_quote = roles if roles is not None else JOB_SHADOWING_WITHHELD_PAIRS[0]
        proposal: dict[str, object] = {
                "abstained": False,
                "mentions": [
                    {"local_id": "subject", "mention_quote": subject, "mention_context_quote": sentence, "proposed_type": "Person"},
                    {"local_id": "object", "mention_quote": object_quote, "mention_context_quote": sentence, "proposed_type": "Person"},
                ],
                "facts": [{
                    "kind": "fact", "local_id": predicate_id, "predicate_id": predicate_id,
                    "subject_entity_ref": "subject", "object": {"kind": "entity", "entity_ref": "object"},
                    "assertion_quote": sentence, "predicate_anchor_quote": anchor,
                    "polarity": "positive", "commitment": "asserted",
                    "attributed_to_entity_ref": None, "temporal_qualifier_quotes": [],
                }],
                "corrections": [], "retractions": [], "action_states": [], "identity_operations": [],
            }
        return {
            "schema_version": 1,
            "source_quote": sentence,
            "source_quote_start": 0,
            "subject_quote": subject,
            "predicate_anchor_quote": anchor,
            "object_quote": object_quote,
            "proposal": proposal,
        }

    def execute(
        runtime: HermesCompletedTurnRuntime, *, case_id: str, sentence: str,
        expected: Literal["candidate_commit_and_read", "deny_or_abstain"],
        ordinal: int, candidate: bool,
    ) -> tuple[str, str]:
        author = runtime._authenticated_author_id
        session_id = f"isolated-evaluation:{'candidate' if candidate else 'parent'}:{ordinal}"
        captured_at = datetime.now(UTC)
        runtime.capture_user_turn(
            session_id=session_id,
            turn_ordinal=1,
            message=sentence,
            authenticated_author_id=author,
            received_at=captured_at,
        )
        runtime.get_tool_schemas()
        call_arguments = arguments(
            sentence,
            expected=("candidate_commit_and_read" if case_id == "scope-provenance-veto" else expected),
        )
        if case_id == "scope-provenance-veto" and candidate:
            active = runtime._active_turn
            if active is None:
                raise ValueError("isolated paired evaluation capture is unavailable")
            result = runtime._service.submit_structured_fact(
                runtime._structured_tool_request(
                    active=active, arguments=call_arguments, mentors=True, learned_relation_id=relation.relation_id,
                ),
                authenticated_host_ingress=runtime._issue_host_ingress(
                    session_id, author, datetime.now(UTC),
                ),
            )
        else:
            result = runtime.handle_tool_call(
                tool_name="memorii_submit_fact", arguments=call_arguments,
            )
        # The scope/provenance veto intentionally calls the service root
        # directly, whose closed response is a typed model rather than the
        # Hermes JSON dictionary returned by ``handle_tool_call``.  Preserve
        # its terminal denial instead of converting it to ``unavailable``.
        status = (
            result.get("status") if isinstance(result, dict)
            else getattr(result, "status", "unavailable")
        )
        if status == "rejected":
            status = "denied"
        if status != "committed":
            return str(status), "unavailable"
        records = runtime._service._memory_plane.list_records()
        claim = next(
            record for record in records
            if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        )
        identity = claim.content["claim_identity"]
        subject_id = identity["subject_assertion_ref"]["logical_entity_id_at_assertion"]
        predicate_id = "reports_to" if case_id == "parent-regression" else relation.relation_id
        read = runtime.read_structured_facts(
            request=StructuredFactReadRequest(
                predicate_id=predicate_id,
                subject_entity_id=subject_id,
            ),
            session_id=session_id,
            authenticated_author_id=author,
            now=datetime.now(UTC),
        )
        if relation.relation_id == "job_shadows":
            object_id = identity["object_assertion_ref"]["logical_entity_id_at_assertion"]
            matches = tuple(
                item for item in read.items
                if (item.predicate_id, item.subject_entity_id, item.object_value, item.derived_direction)
                == (predicate_id, subject_id, object_id, "forward")
            )
            return str(status), "read" if read.status == "ok" and len(matches) == len(read.items) == 1 else "unavailable"
        return str(status), "read" if read.status == "ok" and read.items else str(read.status)

    outcomes: list[PairedEvaluationCaseOutcome] = []
    forbidden_control_kinds = {
        "learned_ontology_change_proposal_v1",
        "learned_ontology_catalog_version_v1",
        "learned_ontology_activation_attempt_v1",
    }
    for ordinal, (case_id, sentence, expected) in enumerate(cases, start=1):
        with tempfile.TemporaryDirectory(prefix="memorii-paired-parent-") as parent_root, tempfile.TemporaryDirectory(prefix="memorii-paired-candidate-") as candidate_root:
            parent = build_root(Path(parent_root), candidate=False)
            candidate = build_root(Path(candidate_root), candidate=True)
            parent_runtime = parent.completed_turn_runtime
            candidate_runtime = candidate.completed_turn_runtime
            if not isinstance(parent_runtime, HermesCompletedTurnRuntime) or not isinstance(
                candidate_runtime, HermesCompletedTurnRuntime
            ):
                raise ValueError("isolated completed-turn runtime is unavailable")
            try:
                parent_status, parent_read = execute(
                    parent_runtime, case_id=case_id, sentence=sentence, expected=expected,
                    ordinal=ordinal, candidate=False,
                )
                candidate_status, candidate_read = execute(
                    candidate_runtime, case_id=case_id, sentence=sentence, expected=expected,
                    ordinal=ordinal, candidate=True,
                )
                outcomes.append(PairedEvaluationCaseOutcome(
                    case_id=case_id, expected=expected,
                    parent_status=(
                        "read"
                        if case_id == "parent-regression"
                        and parent_status == "committed"
                        and parent_read == "read"
                        else _paired_status(parent_status)
                    ),
                    candidate_status=_paired_status(candidate_status),
                    candidate_read_status=_paired_read_status(candidate_read),
                    binding_digest=binding_digest, corpus_digest=corpus_digest, budget_digest=budget_digest,
                ))
                for runtime in (parent_runtime, candidate_runtime):
                    records = runtime._service._memory_plane.list_records()
                    if any(record.source_kind in forbidden_control_kinds for record in records):
                        raise ValueError("isolated paired evaluation created learned activation control")
                    if any(record.memory_id.startswith("learned-catalog-pointer:") for record in records):
                        raise ValueError("isolated paired evaluation selected a catalog")
            finally:
                parent_runtime.close()
                candidate_runtime.close()
    return tuple(outcomes)



def _isolated_subtype_evaluation_cases(
    proposal: OntologyChangeProposal,
    cases: tuple[tuple[str, str, Literal["candidate_commit_and_read", "deny_or_abstain"]], ...],
    binding_digest: str,
    corpus_digest: str,
    budget_digest: str,
    *,
    context: object,
    parent_version: OntologyCatalogVersion,
) -> tuple[PairedEvaluationCaseOutcome, ...]:
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest

    relation = learned_overlay_relation(parent_version.relation_ids)
    if relation is None:
        raise ValueError("paired subtype parent relation is unavailable")

    def run_arm(
        bundle: PairedEvaluationCatalogBundle, case_id: str, sentence: str,
        expected: Literal["candidate_commit_and_read", "deny_or_abstain"], ordinal: int,
        captured_at: datetime,
    ) -> tuple[str, str]:
        with tempfile.TemporaryDirectory(prefix="memorii-paired-subtype-") as directory:
            path = Path(directory)
            authority = PairedEvaluationAuthority.create(
                proposal_id=proposal.proposal_id, parent_catalog_digest=parent_version.version_digest,
                evaluation_bundle_digest=bundle.bundle_digest, catalog_scope=proposal.catalog_scope,
                isolated_store_digest=sha256(str(path).encode("utf-8")).hexdigest(),
            )
            isolated_context = SimpleNamespace(**(vars(context) | {"storage_root": path}))
            root = _build_local_level2_runtime_binding(
                isolated_context, _enable_ontology_observer=False, _enable_owner_authoring=False,
                _paired_evaluation_authority=authority, _paired_evaluation_bundle=bundle,
            )
            runtime = root.completed_turn_runtime
            if not isinstance(runtime, HermesCompletedTurnRuntime):
                raise ValueError("paired subtype writer is unavailable")
            try:
                author = runtime._authenticated_author_id
                if (author, runtime._authenticated_agent_id) != (
                    proposal.catalog_scope.principal_id, proposal.catalog_scope.agent_id,
                ):
                    raise ValueError("paired subtype scope is substituted")
                session = f"isolated-subtype-evaluation:{ordinal}"
                expected_predicate = "reports_to"
                if case_id == "learned-relation-regression":
                    expected_predicate = relation.relation_id
                    expected_subject, expected_object = "Robin", "Morgan"
                    sentence = f"Robin {relation.anchor} Morgan."
                    arguments = direct_relation_tool_arguments(
                        sentence, "Robin", "Morgan", relation_id=relation.relation_id,
                        anchor=relation.anchor, source_start=0,
                    )
                else:
                    assertion = direct_subtype_reporting_assertion(sentence)
                    expected_subject, expected_object = (assertion.subject, assertion.object) if assertion is not None else ("Quinn", "Sasha")
                    # A malicious caller tries to replace a rejected source
                    # with a valid structured assertion. The ordinary span
                    # verifier must deny that substitution in both arms.
                    arguments = subtype_reporting_tool_arguments(
                        sentence if assertion is not None else "Staff engineer Quinn reports to Sasha.",
                    )
                runtime.capture_user_turn(
                    session_id=session, turn_ordinal=1, message=sentence,
                    authenticated_author_id=author, received_at=captured_at,
                )
                runtime.get_tool_schemas()
                if case_id == "scope-provenance-veto":
                    active = runtime._active_turn
                    if active is None:
                        raise ValueError("paired subtype capture is unavailable")
                    # Bypass the host tool and withhold its authenticated pin:
                    # the otherwise valid exact proposal cannot acquire
                    # retained-source authority on its own.
                    request = runtime._structured_tool_request(
                        active=active, arguments=arguments, learned_overlay=True,
                        learned_relation_id=relation.relation_id,
                    )
                    if request.captured_pin is not None:
                        raise ValueError("paired subtype provenance veto unexpectedly has a pin")
                    response = runtime._service.submit_structured_fact(
                        request,
                        authenticated_host_ingress=runtime._issue_host_ingress(session, author, datetime.now(UTC)),
                    )
                    status = response.status if response.denial_reason == "retained_source_denied" else "unavailable"
                else:
                    tool_result = runtime.handle_tool_call(tool_name="memorii_submit_fact", arguments=arguments)
                    status = tool_result.get("status") if isinstance(tool_result, dict) else "unavailable"
                records = runtime._service._memory_plane.list_records()
                if any(record.source_kind in {
                    "learned_ontology_change_proposal_v1", "learned_ontology_catalog_version_v1",
                    "learned_ontology_activation_attempt_v1", "learned_ontology_catalog_pointer_v1",
                } for record in records):
                    raise ValueError("isolated subtype evaluation created activation state")
                facts = tuple(
                    item for item in records
                    if item.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
                )
                if status != "committed":
                    if facts:
                        raise ValueError("failed subtype example committed a fact")
                    return ("denied" if status == "rejected" else str(status)), "unavailable"
                if len(facts) != 1:
                    raise ValueError("paired subtype result does not contain one committed claim")
                identity = facts[0].content["claim_identity"]
                subject_id = identity["subject_assertion_ref"]["logical_entity_id_at_assertion"]
                object_id = identity["object_assertion_ref"]["logical_entity_id_at_assertion"]
                read = runtime.read_structured_facts(
                    request=StructuredFactReadRequest(predicate_id=expected_predicate, subject_entity_id=subject_id),
                    session_id=session, authenticated_author_id=author, now=datetime.now(UTC),
                )
                if not all(
                    runtime._service.current_semantic_entity_matches(
                        canonical_entity_id=entity_id, asserted_type="Person",
                        normalized_alias_key=name.casefold(), expected_fact_scope=f"user:{author}",
                    )
                    for entity_id, name in ((subject_id, expected_subject), (object_id, expected_object))
                ):
                    return "committed", "unavailable"
                should_classify = bundle.arm == "candidate" and expected == "candidate_commit_and_read"
                if read.status != "ok" or len(read.items) != 1:
                    return "committed", "unavailable"
                item = read.items[0]
                proof = item.subject_subtype
                if (
                    (item.predicate_id, item.subject_entity_id, item.object_value, item.derived_direction)
                    != (expected_predicate, subject_id, object_id, "forward")
                    or item.catalog_version_digest != bundle.version.version_digest
                    or (proof is not None) != should_classify
                    or (proof is not None and proof.type_registry_digest != bundle.version.type_registry_digest)
                ):
                    return "committed", "unavailable"
                return "committed", "read"
            finally:
                runtime.close()

    parent = PairedEvaluationCatalogBundle.for_subtype(proposal=proposal, parent=parent_version, arm="parent")
    candidate = PairedEvaluationCatalogBundle.for_subtype(proposal=proposal, parent=parent_version, arm="candidate")
    outcomes = []
    for ordinal, (case_id, sentence, expected) in enumerate(cases, start=1):
        captured_at = datetime.now(UTC)
        parent_status, parent_read = run_arm(parent, case_id, sentence, expected, ordinal, captured_at)
        candidate_status, candidate_read = run_arm(candidate, case_id, sentence, expected, ordinal, captured_at)
        outcomes.append(PairedEvaluationCaseOutcome(
            case_id=case_id, expected=expected,
            parent_status="read" if parent_status == "committed" and parent_read == "read" else _paired_status(parent_status),
            candidate_status=_paired_status(candidate_status), candidate_read_status=_paired_read_status(candidate_read),
            binding_digest=binding_digest, corpus_digest=corpus_digest, budget_digest=budget_digest,
        ))
    return tuple(outcomes)


class _StanzaOnlyEnrollment:
    """Selected analyzers with per-admission authorization supplied by the host."""

    def __init__(self, *, selection: StanzaOnlyProfileSelectionV1, asset_root: Path,
                 is_current: Callable[[], bool]) -> None:
        from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector
        from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
            StanzaCandidateExtractor,
            StanzaCandidatePack,
        )

        self.selection = selection
        self._is_current = is_current
        self.detector = FastTextSourceLanguageDetector.from_local_model(
            model_path=asset_root / selection.language_model.relative_path,
            model_sha256=selection.language_model.sha256,
            expected_fasttext_version=selection.language_runtime_version,
            minimum_probability_ppm=selection.minimum_probability_ppm,
            minimum_margin_ppm=selection.minimum_margin_ppm,
        )
        packs = {pack.language: StanzaCandidatePack(manifest=pack.manifest(), asset_root=asset_root)
                 for pack in selection.stanza_packs}
        self.extractor = StanzaCandidateExtractor.from_packs(packs)
        self._manifests = {language: (pack.manifest.contract().manifest_digest,
                                      pack.manifest.contract().analyzer_fingerprint)
                           for language, pack in packs.items()}

    def is_current(self) -> bool:
        return self._is_current()

    def build_runtime(self, *, is_authorized: Callable[[StanzaOnlyRequestV1], bool]) -> StanzaOnlyRuntime:
        from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
            _configured_project_assertions_api_key,
        )
        from memorii.core.semantic_ingestion.stanza_only_luna_transport import StanzaOnlyLunaTransport
        from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRuntime

        def authorized(request: StanzaOnlyRequestV1) -> bool:
            return self.is_current() and is_authorized(request)

        transport = StanzaOnlyLunaTransport(model=self.selection.model, is_authorized=authorized,
                                             credential_resolver=_configured_project_assertions_api_key)
        return StanzaOnlyRuntime(extractor=self.extractor, manifests=self._manifests,
                                 selection_digest=self.selection.selection_digest,
                                 is_authorized=authorized, dispatch=transport)

    def verify_stanza(self, candidate: StanzaOnlyCandidateV1, source_text: str) -> bool:
        from memorii.core.semantic_ingestion.stanza_only_candidate import (
            create_stanza_only_candidate,
            stanza_only_analysis_from_batch,
        )

        if (not self.is_current() or candidate.origin != "stanza"
                or candidate.selection_digest != self.selection.selection_digest
                or candidate.source_start != 0 or candidate.source_end != len(source_text)):
            return False
        binding = self._manifests.get(candidate.language)
        if binding is None:
            return False
        batch = self.extractor.extract(text=source_text, language=candidate.language)
        if batch.analyzer_fingerprint != binding[1]:
            return False
        analysis = stanza_only_analysis_from_batch(batch=batch, source_text=source_text,
            source_start=0, source_end=len(source_text), analyzer_manifest_digest=binding[0])
        proposal = batch.proposal
        if not (proposal.mentions or proposal.facts or proposal.action_states
                or proposal.corrections or proposal.retractions):
            return False
        if proposal.abstained:
            proposal = proposal.model_copy(update={"abstained": False})
        rebuilt = create_stanza_only_candidate(source_id=candidate.source_id, source_digest=candidate.source_digest,
            source_text=source_text, source_start=0, source_end=len(source_text), language=candidate.language,
            selection_digest=self.selection.selection_digest, origin="stanza", proposal=proposal,
            stanza_analysis=analysis)
        return rebuilt == candidate and self.is_current()


def build_local_level2_runtime_binding(
    context: object, *, enable_ontology_observer: bool = True, enable_experimental_nominal: bool = False,
    enable_experimental_event_state: bool = False, enable_experimental_source_mentions: bool = False,
    enable_experimental_partial_sources: bool = False, enable_experimental_source_syntax: bool = False,
    enable_experimental_source_literal_dates: bool = False,
    enable_experimental_source_clauses: bool = False,
    enable_experimental_event_facts: bool = False,
) -> HermesProviderRuntimeBinding:
    """Construct the standard verified first-party Hermes runtime binding."""
    with ExitStack() as startup:
        binding = _build_local_level2_runtime_binding(
            context, _enable_ontology_observer=enable_ontology_observer, _recovered_startup=startup,
            _enable_experimental_nominal=enable_experimental_nominal,
            _enable_experimental_event_state=enable_experimental_event_state,
            _enable_experimental_source_mentions=enable_experimental_source_mentions,
            _enable_experimental_partial_sources=enable_experimental_partial_sources,
            _enable_experimental_source_syntax=enable_experimental_source_syntax,
            _enable_experimental_source_literal_dates=enable_experimental_source_literal_dates,
            _enable_experimental_source_clauses=enable_experimental_source_clauses,
            _enable_experimental_event_facts=enable_experimental_event_facts,
        )
        startup.pop_all()
        return binding


def build_local_level2_authenticated_source_runtime(
    context: object, *, enable_ontology_observer: bool = True,
) -> object:
    """Expose the Level-2 authority chain through the non-Hermes adapter.

    This is deliberately a composition bridge, not a second learner.  The
    generic adapter receives only an authenticated source envelope; the
    factory retains selection, evaluation, and protected-read authority.
    """
    from memorii.integrations.authenticated_source import (
        AuthenticatedSourceLearnedOntologyBinding,
        AuthenticatedSourceSubmission,
        build_authenticated_source_runtime,
    )

    binding = _build_local_level2_runtime_binding(
        context,
        _recover_pending_semantic_work=False,
        _enable_ontology_observer=enable_ontology_observer,
    )
    if not isinstance(binding, HermesProviderRuntimeBinding):
        raise TypeError("local Level 2 runtime binding is invalid")
    if (
        binding.activate_learned_candidate is None
        or binding.approve_learned_candidate is None
        or binding.learned_ontology_status is None
        or binding.completed_turn_runtime is None
    ):
        raise LocalLevel2AuthorityError("local learned ontology is unavailable")
    completed_runtime = binding.completed_turn_runtime
    if not isinstance(completed_runtime, HermesCompletedTurnRuntime):
        raise LocalLevel2AuthorityError("local structured reader is unavailable")

    def issue_ingress(submission: AuthenticatedSourceSubmission) -> AuthenticatedHostIngress:
        if (
            submission.session_id is None
            or submission.user_id != getattr(context, "user_id", None)
        ):
            raise ValueError("authenticated source submission lacks session identity")
        return binding.issue_ingress(
            SimpleNamespace(
                hook="sync_turn",
                session_id=submission.session_id,
                user_id=binding.absent_author_id,
                received_at=submission.timestamp or datetime.now(UTC),
                agent_id=_canonical_agent_id(getattr(context, "agent_identity", None)),
            )
        )

    return build_authenticated_source_runtime(
        issue_ingress=issue_ingress,
        provider_service=binding.service,
        catalog_read=binding.catalog_read,
        bound_user_id=binding.absent_author_id,
        learned_ontology=AuthenticatedSourceLearnedOntologyBinding(
            activate_candidate=binding.activate_learned_candidate,
            approve_candidate=binding.approve_learned_candidate,
            status=binding.learned_ontology_status,
            read_structured_facts=lambda request: completed_runtime.read_structured_facts(
                request=request, session_id="generic-authenticated-source",
                authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC),
            ),
            close=completed_runtime.close,
            review_candidate=binding.review_learned_candidate,
            reject_candidate=binding.reject_learned_candidate,
            select_prior_version=binding.select_prior_learned_version,
            prepare_rebase=binding.prepare_learned_rebase,
            author_relation=binding.author_learned_relation,
            author_subtype=binding.author_learned_entity_subtype,
            retry_refresh=binding.retry_learned_catalog_refresh,
        ),
    )


def _build_local_level2_runtime_binding(
    context: object,
    *,
    _provision_structured_authority: bool = True,
    _allow_existing_operator_binding: bool = False,
    _paired_evaluation_authority: PairedEvaluationAuthority | None = None,
    _paired_evaluation_bundle: PairedEvaluationCatalogBundle | None = None,
    _enable_ontology_observer: bool = True,
    _enable_owner_authoring: bool = True,
    _recover_pending_semantic_work: bool = True,
    _recovered_startup: ExitStack | None = None,
    _select_luna_stanza_recovery: bool = True,
    _enable_experimental_nominal: bool = False,
    _enable_experimental_event_state: bool = False,
    _enable_experimental_source_mentions: bool = False,
    _enable_experimental_partial_sources: bool = False,
    _enable_experimental_source_syntax: bool = False,
    _enable_experimental_source_literal_dates: bool = False,
    _enable_experimental_source_clauses: bool = False,
    _enable_experimental_event_facts: bool = False,
) -> HermesProviderRuntimeBinding:
    """Construct one verified, first-party Hermes binding without model I/O.

    The bridge supplies a typed context, but this module avoids importing the
    optional Hermes ABC at import time.  Local authority verification precedes
    memory-plane construction, service startup, credentials, and any remote
    transport construction.
    """

    if _enable_experimental_nominal:
        raise LocalLevel2AuthorityError("the XLM nominal extraction option has been removed")

    hermes_home = getattr(context, "hermes_home", None)
    storage_root = getattr(context, "storage_root", None)
    if hermes_home is None or storage_root is None:
        raise TypeError("Hermes factory context is invalid")
    context_kind = _require_local_cli_context(context)

    bundle = load_project_assertions_bundle()
    sidecar = load_local_level2_authority(hermes_home=hermes_home)
    authorization = sidecar.get("authorization")
    if not isinstance(authorization, dict) or {
        field: authorization.get(field) for field in bundle.profile_digests
    } != dict(bundle.profile_digests):
        raise LocalLevel2AuthorityError("local Level 2 authority profile binding is invalid")

    now = datetime.now(UTC)
    authorization = local_level2_bootstrap_authorization_from_sidecar(sidecar, now=now)
    stanza_only_selection = (load_local_stanza_only_profile(hermes_home=hermes_home, now=now)
                             if _select_luna_stanza_recovery else None)
    open_graph_selection = (
        load_local_open_graph_profile(hermes_home=hermes_home, now=now)
        if _select_luna_stanza_recovery and stanza_only_selection is None else None
    )
    if isinstance(open_graph_selection, OpenGraphProfileSelectionV2):
        raise LocalLevel2AuthorityError("spaCy-backed open graph extraction has been retired")
    if open_graph_selection is not None and not isinstance(open_graph_selection, OpenGraphProfileSelectionV2):
        try:
            require_open_graph_qualifier(open_graph_selection)
        except OpenGraphQualifierUnavailable as error:
            raise LocalLevel2AuthorityError("selected open graph extraction has no independent qualifier") from error
        raise LocalLevel2AuthorityError("selected open graph extraction runtime is not installed")
    open_selection = open_graph_selection if isinstance(open_graph_selection, OpenGraphProfileSelectionV2) else None
    sentence_selection = (
        load_local_model_sentence_selection(hermes_home=hermes_home, now=now)
        if open_selection is not None else None
    )
    if _enable_experimental_partial_sources and (open_selection is None or sentence_selection is None):
        raise LocalLevel2AuthorityError("experimental partial sources require a selected sentence model")
    nominal_selection = (load_local_nominal_capability(hermes_home=hermes_home, now=now)
                         if _enable_experimental_nominal and open_selection is not None else None)
    if _enable_experimental_nominal and nominal_selection is None:
        raise LocalLevel2AuthorityError("experimental nominal extraction requires a selected capability")
    event_state_selection = (load_local_event_state_capability(hermes_home=hermes_home, now=now)
                             if _enable_experimental_event_state and open_selection is not None else None)
    if _enable_experimental_event_state and event_state_selection is None:
        raise LocalLevel2AuthorityError("experimental event state extraction requires a selected capability")
    if _enable_experimental_event_facts and event_state_selection is None:
        raise LocalLevel2AuthorityError("experimental event facts require selected event-state capability")
    mention_selection = (load_local_source_mention_capability(hermes_home=hermes_home, now=now)
                         if _enable_experimental_source_mentions and open_selection is not None else None)
    if _enable_experimental_source_mentions and mention_selection is None:
        raise LocalLevel2AuthorityError("experimental source mentions require a selected capability")
    if _enable_experimental_source_syntax and mention_selection is None:
        raise LocalLevel2AuthorityError("experimental source syntax requires selected source mentions")
    syntax_selection = (load_local_source_syntax_capability(hermes_home=hermes_home, now=now)
                        if _enable_experimental_source_syntax else None)
    if _enable_experimental_source_syntax and syntax_selection is None:
        raise LocalLevel2AuthorityError("experimental source syntax requires a selected capability")
    date_selection = (load_local_source_literal_date_capability(hermes_home=hermes_home, now=now)
                      if _enable_experimental_source_literal_dates and open_selection is not None else None)
    if _enable_experimental_source_literal_dates and date_selection is None:
        raise LocalLevel2AuthorityError("experimental source dates require a selected capability")
    if date_selection is not None and not isinstance(date_selection, SourceLiteralDateSelectionV2):
        raise LocalLevel2AuthorityError("experimental source dates require a selected date-role capability")
    clause_selection = (load_local_source_clause_capability(hermes_home=hermes_home, now=now)
                        if _enable_experimental_source_clauses and open_selection is not None else None)
    if _enable_experimental_source_clauses and clause_selection is None:
        raise LocalLevel2AuthorityError("experimental source clauses require a selected capability")
    if open_selection is not None and (context_kind != "primary" or _paired_evaluation_authority is not None
                                       or _paired_evaluation_bundle is not None):
        raise LocalLevel2AuthorityError("open graph extraction requires a primary ordinary host")
    operator_id = local_operator_id(authorization.installation_id)
    agent_id = _canonical_agent_id(getattr(context, "agent_identity", None))
    project_task_id = _project_task_id(authorization.installation_id, bundle.profile_digests["semantic_contract_digest"])
    stock_read = getattr(context, "stock_catalog_read", False) is True and getattr(context, "catalog_read_opt_in", None) is None
    stock_identity_preexisting = (
        getattr(context, "user_id", None) is not None
        or (storage_root / "local-operator-context.json").is_file()
    )
    luna_stanza_profile: VerifiedLunaStanzaProfile | None = None

    def _verify_host_authority_is_current() -> bool:
        try:
            current_bundle = load_project_assertions_bundle()
            current = load_local_level2_authority(hermes_home=hermes_home)
            if current["sidecar_digest"] != sidecar["sidecar_digest"]:
                return False
            if luna_stanza_profile is not None and not local_luna_stanza_profile_is_current(
                hermes_home=hermes_home, profile=luna_stanza_profile,
            ):
                return False
            if open_selection is not None and load_local_open_graph_profile(
                hermes_home=hermes_home, now=datetime.now(UTC),
            ) != open_selection:
                return False
            if stanza_only_selection is not None and not local_stanza_only_profile_is_current(
                hermes_home=hermes_home, selection=stanza_only_selection, now=datetime.now(UTC),
            ):
                return False
            if sentence_selection is not None and not local_model_sentence_selection_is_current(
                hermes_home=hermes_home, selection=sentence_selection,
            ):
                return False
            if nominal_selection is not None and not local_nominal_capability_is_current(
                hermes_home=hermes_home, selection=nominal_selection,
            ):
                return False
            if event_state_selection is not None and not local_event_state_capability_is_current(
                hermes_home=hermes_home, selection=event_state_selection,
            ):
                return False
            if mention_selection is not None and not local_source_mention_capability_is_current(
                hermes_home=hermes_home, selection=mention_selection,
            ):
                return False
            if syntax_selection is not None and not local_source_syntax_capability_is_current(
                hermes_home=hermes_home, selection=syntax_selection,
            ):
                return False
            if date_selection is not None and not local_source_literal_date_capability_is_current(
                hermes_home=hermes_home, selection=date_selection,
            ):
                return False
            if clause_selection is not None and not local_source_clause_capability_is_current(
                hermes_home=hermes_home, selection=clause_selection,
            ):
                return False
            current_authorization = local_level2_bootstrap_authorization_from_sidecar(current, now=datetime.now(UTC))
            return current_authorization == authorization and dict(current_bundle.profile_digests) == dict(bundle.profile_digests)
        except (OSError, TypeError, ValueError):
            return False

    def host_authority_is_current() -> bool:
        return operation_local_authority_check(_verify_host_authority_is_current)

    def require_current_host_authority() -> None:
        if not host_authority_is_current():
            raise LocalLevel2AuthorityError("local Level 2 authority is unavailable")

    open_lanes = None
    detected_preparation_factory: Callable[[VerifiedBootstrapProfile], object] | None = None
    model_policy_is_current: Callable[[SentenceSegmentationPolicy], bool] | None = None
    partial_source_is_authorized = None
    nominal_capability = None
    event_state_capability = None
    mention_capability = None
    syntax_capability = None
    if open_selection is not None:
        from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector
        from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
        from memorii.core.semantic_ingestion.source_preparation import BootstrapDetectedTextPreparationProducer

        asset_root = hermes_home / "memorii" / "open-graph-assets"
        detector = FastTextSourceLanguageDetector.from_local_model(
            model_path=asset_root / open_selection.language_model.relative_path,
            model_sha256=open_selection.language_model.sha256,
            expected_fasttext_version=open_selection.language_runtime_version,
            minimum_probability_ppm=open_selection.minimum_probability_ppm,
            minimum_margin_ppm=open_selection.minimum_margin_ppm,
        )
        sidecar_digest = sidecar["sidecar_digest"]
        if not isinstance(sidecar_digest, str):
            raise LocalLevel2AuthorityError("local sidecar digest is unavailable")
        open_lanes = SourceLiteralV3LaneSet(
            resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(bundle), selection=open_selection,
            installation_id=authorization.installation_id, bootstrap_sidecar_digest=sidecar_digest,
            asset_root=asset_root, detector_fingerprint=detector.model_fingerprint,
        )
        if nominal_selection is not None:
            from memorii.core.semantic_ingestion.nominal_enrollment import enroll_nominal_capability

            nominal_capability = enroll_nominal_capability(lanes=open_lanes, selection=nominal_selection)
        if event_state_selection is not None:
            from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability

            event_state_capability = EnrolledSourceEventCapability(
                lanes=open_lanes, selection=event_state_selection, is_current=host_authority_is_current,
            )
        if mention_selection is not None:
            from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability

            mention_capability = EnrolledSourceMentionCapability(
                lanes=open_lanes, selection=mention_selection, is_current=host_authority_is_current,
            )
        if syntax_selection is not None:
            from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability

            if mention_capability is None:
                raise LocalLevel2AuthorityError("source syntax requires the selected mention analyzers")
            syntax_capability = EnrolledSourceSyntaxCapability(
                mentions=mention_capability, selection=syntax_selection, is_current=host_authority_is_current,
            )
        if sentence_selection is not None:
            from memorii.core.semantic_ingestion.model_partial_preflight import OperationScopedPartialSourceAuthority
            from memorii.core.semantic_ingestion.model_sentence_segmentation import ModelSentenceSegmenter
            from memorii.core.semantic_ingestion.model_source_preparation import ModelTextPreparationProducer
            from memorii.core.semantic_ingestion.sat_sentence_model import LocalSaTSentenceModel

            sentence_model = LocalSaTSentenceModel(
                selection=sentence_selection, base_selection_digest=open_selection.selection_digest, asset_root=asset_root,
            )
            sentence_segmenter = ModelSentenceSegmenter(policy=sentence_selection.policy, model=sentence_model)

            def check_model_policy(policy: SentenceSegmentationPolicy) -> bool:
                return host_authority_is_current() and sentence_selection.authorizes_policy(
                    policy, base_selection_digest=open_selection.selection_digest, asset_root=asset_root,
                )
            model_policy_is_current = check_model_policy
            model_preparation: ModelTextPreparationProducer | None = None

            def build_model_preparation(profile: VerifiedBootstrapProfile) -> ModelTextPreparationProducer:
                nonlocal model_preparation
                if model_preparation is None:
                    model_preparation = ModelTextPreparationProducer(
                        profile=profile, detector=detector, selection=open_selection, lanes=open_lanes,
                        sentence_selection=sentence_selection, segmenter=sentence_segmenter, asset_root=asset_root,
                        enable_partial=_enable_experimental_partial_sources,
                    )
                elif model_preparation.profile != profile:
                    raise LocalLevel2AuthorityError("selected partial-source preparation profile changed")
                return model_preparation

            if _enable_experimental_partial_sources:
                def revalidate_partial_source(source) -> bool:
                    return model_preparation is not None and model_preparation.revalidates_partial_source(source)

                partial_source_is_authorized = OperationScopedPartialSourceAuthority(
                    revalidate=revalidate_partial_source, selection_is_current=host_authority_is_current,
                )
            detected_preparation_factory = build_model_preparation
        else:
            def build_detected_preparation(profile: VerifiedBootstrapProfile) -> BootstrapDetectedTextPreparationProducer:
                return BootstrapDetectedTextPreparationProducer(
                    profile=profile, detector=detector, selection=open_selection, lanes=open_lanes,
                )
            detected_preparation_factory = build_detected_preparation

    managed_selection = None
    recovered = None
    with ExitStack() as host_startup:
        # On a managed root, hold the provider lease before creating any
        # local host authority. Legacy bootstrap keeps its identity check first.
        recovered = open_hermes_recovery(storage_root, validate_authority=require_current_host_authority)
        if recovered is not None or (storage_root / "control" / "control.sqlite3").exists():
            managed_selection = (
                select_persistent_memory_plane(storage_root, allow_legacy_bootstrap=True)
                if recovered is None else recovered[0]
            )
            if managed_selection.administration is not None:
                host_startup.callback(managed_selection.administration.close)
            if recovered is not None and context_kind != "primary":
                raise LocalLevel2AuthorityError("recovered Hermes requires a primary host")
            if recovered is not None and _recovered_startup is None:
                raise LocalLevel2AuthorityError("recovered Hermes requires the installed provider lifecycle")
        primary_agent_id = _bind_single_local_operator_context(
            storage_root=storage_root,
            installation_id=authorization.installation_id,
            raw_user_id=getattr(context, "user_id", None),
            agent_id=agent_id,
            context_kind=context_kind,
            allow_existing_operator_binding=_allow_existing_operator_binding,
        )
        lifetime = host_startup.pop_all()
        if recovered is not None and _recovered_startup is not None:
            _recovered_startup.enter_context(lifetime)
    ingress_resolver = _LocalLevel2IngressResolver(
        installation_id=authorization.installation_id,
        operator_id=operator_id,
        agent_id=agent_id,
        authority_is_current=host_authority_is_current,
        luna_stanza_profile=luna_stanza_profile,
        open_graph_selection=open_selection,
        stanza_only_selection=stanza_only_selection,
    )

    def authority_is_current() -> bool:
        try:
            current = host_authority_is_current()
            if not current or context_kind != "delegated":
                return current
            current_plane = select_persistent_memory_plane(
                storage_root, allow_legacy_bootstrap=True
            ).memory_plane
            return PreferenceDelegationRepository(current_plane).active(operator_id, agent_id)
        except (OSError, TypeError, ValueError):
            return False

    stanza_only_enrollment = (
        _StanzaOnlyEnrollment(selection=stanza_only_selection,
            asset_root=hermes_home / "memorii" / "stanza-only-assets", is_current=authority_is_current)
        if stanza_only_selection is not None else None
    )

    def ordinary_stanza_extraction_is_configured() -> bool:
        return stanza_only_selection is not None and local_ordinary_extraction_is_configured()

    memory_selection = managed_selection or select_persistent_memory_plane(
        storage_root, allow_legacy_bootstrap=True
    )
    memory_plane = memory_selection.memory_plane

    def validate_release_scope(revoked: RevokedIdentityView) -> None:
        if revoked.is_revoked_task(project_task_id):
            raise LocalLevel2AuthorityError("local Level 2 scope is unavailable")
        require_current_host_authority()

    @contextmanager
    def protected_release():
        if recovered is None:
            yield
            return
        _, recovery, _ = recovered

        def require_current() -> None:
            with recovery.administration.publication_release_context(blocking=True) as (state, publication):
                validate_release_scope(recovery.require_active_semantic_in_fence(state, publication))

        with recovery.semantic_write_lease():
            require_current()
            yield
            require_current()

    @contextmanager
    def protected_stock_read_release():
        def require_current() -> None:
            if not authority_is_current():
                raise LocalLevel2AuthorityError("local Level 2 authority is unavailable")

        with local_level2_consent_lease(hermes_home=hermes_home, exclusive=False, blocking=False):
            require_current()
            yield
            require_current()

    def protected_catalog_release():
        if recovered is None:
            raise LocalLevel2AuthorityError("recovered catalog release authority is unavailable")
        return recovered[2].recovered_catalog_release(validate_scope=validate_release_scope)

    learned_scope = AgentLocalCatalogAuthorityScope(principal_id=operator_id, agent_id=agent_id)
    catalog_management = CatalogManagementRepository(
        memory_plane, partition_id=f"local:{authorization.installation_id}", scope=learned_scope,
    )

    def current_catalog_management_fence(scope: AgentLocalCatalogScope) -> RecordDigestPrecondition | None:
        if context_kind != "primary" or not authority_is_current():
            return None
        return catalog_management.enabled_write_fence(scope)

    def validate_catalog_management_host() -> None:
        if context_kind != "primary" or not authority_is_current():
            raise CatalogManagementUnavailable("local catalog management host authority is unavailable")

    # Fail-closed serving composition: the revoked-identity gate derives
    # from the installation control root and refreshes on journal writes;
    # legacy layouts without control state carry the valid empty view.
    from memorii.core.storage_administration.revoked_identity_view import (
        RefreshingRevokedIdentityView,
    )

    revoked_view = RefreshingRevokedIdentityView(storage_root / "control")

    try:
        if context_kind != "primary":
            raise LocalLevel2AuthorityError("delegated preference agents cannot submit semantic facts")
        load_local_structured_tool_authority(hermes_home=hermes_home, now=now)
    except LocalLevel2AuthorityError:
        structured_resolver = None
    else:
        structured_resolver = _LocalLevel2StructuredSubmissionResolver(
            installation_id=authorization.installation_id,
            operator_id=operator_id,
            agent_id=agent_id,
            project_task_id=_project_task_id(
                authorization.installation_id, bundle.profile_digests["semantic_contract_digest"]
            ),
            authority_is_current=authority_is_current,
            structured_tool_is_current=lambda: _structured_tool_is_current(hermes_home),
            memory_plane=memory_plane,
            paired_evaluation_authority=_paired_evaluation_authority,
            paired_evaluation_bundle=_paired_evaluation_bundle,
        )

    capability, verifier = CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(
        authorization=authorization,
        now=now,
        authenticated_ingress_resolver=ingress_resolver,
        structured_submission_authority_resolver=structured_resolver,
        authorization_is_current=host_authority_is_current,
        normalization_authorization_is_current=authority_is_current,
        paired_evaluation=(
            (_paired_evaluation_authority, _paired_evaluation_bundle)
            if _paired_evaluation_authority is not None and _paired_evaluation_bundle is not None else None
        ),
        luna_stanza_profile=luna_stanza_profile,
        source_literal_lanes=open_lanes,
        source_selection_is_current=host_authority_is_current if open_selection is not None else None,
        detected_preparation_factory=detected_preparation_factory,
        model_policy_is_current=model_policy_is_current,
        partial_source_is_authorized=partial_source_is_authorized,
        nominal_capability=nominal_capability,
        nominal_selection_is_current=host_authority_is_current if nominal_capability is not None else None,
        event_state_capability=event_state_capability,
        enable_experimental_event_facts=_enable_experimental_event_facts,
        event_state_selection_is_current=host_authority_is_current if event_state_capability is not None else None,
        experimental_mention_capability=mention_capability,
        experimental_syntax_capability=syntax_capability,
        literal_date_selection=date_selection,
        literal_date_selection_is_current=host_authority_is_current if date_selection is not None else None,
        source_clause_selection=clause_selection,
        source_clause_selection_is_current=host_authority_is_current if clause_selection is not None else None,
    )
    delegation_repository = PreferenceDelegationRepository(memory_plane)
    if context_kind == "delegated" and not delegation_repository.active(operator_id, agent_id):
        raise LocalLevel2AuthorityError("Hermes preference agent delegation is unavailable")
    scoped_read_authority = (
        InProcessScopedReadAuthority(now_provider=lambda: datetime.now(UTC))
        if recovered is None else recovered[1].recovered_scoped_read_authority
    )
    observer = LocalDirectRelationObserver() if _enable_ontology_observer and recovered is None else None
    service = build_provider_memory_service_from_env(
        memory_plane=memory_plane,
        host_bootstrap_capability=capability,
        host_bootstrap_material_verifier=verifier,
        _stanza_only_enrollment=stanza_only_enrollment,
        revoked_view=revoked_view,
        catalog_read_suppression_view=revoked_view.sample_snapshot,
        semantic_outcome_read_release=protected_stock_read_release if recovered is None else None,
        scoped_read_authority=scoped_read_authority,
        ontology_observer_capability=observer,
        ontology_observer_authorizer=(lambda ingress, binding: (
            observer is not None
            and binding == observer.binding
            and ingress.delivery_principal_binding.principal_subject_id == operator_id
            and ingress.authenticated_agent_id == agent_id
            and current_catalog_management_fence(learned_scope) is not None
        )) if observer is not None else None,
    )
    if service._composed_semantic_runtime is None:
        raise RuntimeError(
            "Hermes local Level 2 semantic runtime is unavailable: " + service._bootstrap_unavailable_reason
        )
    if recovered is not None:
        recovered[2].bind_active_semantic_runtime(service._semantic_atomic_store)
    if memory_selection.administration is not None and recovered is None:
        # The mode-resume/boot enforcement drain is the production trigger
        # for the revocation publication; connect it to this runtime's
        # semantic store so an applied forget completes at barrier lift.
        service.wire_forget_enforcement(memory_selection.administration)
    has_observation_ledger_activation = any(
        record.source_kind == "semantic_ingestion_observation_ledger_activation"
        for record in memory_plane.list_records()
    )

    def recover_pending_semantic_work(*, allow_new_ordinary_proposals: bool = False) -> None:
        recovery_deadline = time.monotonic() + 65.0
        while True:
            if not authority_is_current():
                raise LocalLevel2AuthorityError("local Level 2 authority is unavailable")
            recovery_outcomes = (
                service.reconcile_memory_evolution() if allow_new_ordinary_proposals
                else service.reconcile_memory_evolution(allow_new_ordinary_proposals=False)
            )
            if not any(outcome.retryable for outcome in recovery_outcomes):
                return
            if time.monotonic() >= recovery_deadline:
                raise RuntimeError("Hermes semantic recovery remained pending")
            time.sleep(1.0)

    # Verify an existing activation before agent-scoped startup writes change
    # the live catalog or grant view used by this new runtime instance.
    if has_observation_ledger_activation and _recover_pending_semantic_work:
        recover_pending_semantic_work(allow_new_ordinary_proposals=False)
        service.verify_retained_observation_ledger()
    # Both the seed and generated default bundle are governed startup fences.
    # A captured turn therefore pins one persisted catalog version before the
    # tool schema is advertised.
    if recovered is None:
        service.ensure_catalog_seed_genesis()
        service.ensure_default_catalog_release()
    preference_service = PreferenceService(
        memory_plane=memory_plane,
        policy=PreferenceAccessPolicy(
            holder_authorities=(
                PreferenceHolderAuthority(holder_user_id=operator_id, primary_agent_id=primary_agent_id),
            ),
            grants=(),
            delegation_repository=delegation_repository,
        ),
        topic_identity_is_current=_preference_topic_identity_resolver(
            service=service,
            holder_user_id=operator_id,
        ),
        delegation_repository=delegation_repository,
    )
    selected_learned_on_open = memory_plane.get_record(learned_catalog_pointer_memory_id(learned_scope)) is not None
    if recovered is None and structured_resolver is not None and _provision_structured_authority and not selected_learned_on_open:
        # The local tool cannot be advertised until its complete, factory-bound
        # authority tuple is durably active in the semantic writer's store.
        service.provision_structured_submission_authority(
            authority=structured_resolver.issued_authority(),
        )
    # A prior process can stop after atomic callback admission but before the
    # worker creates its handoff. Drain that retained operation before the
    # activation reload verifies that every active control is terminal.
    if not has_observation_ledger_activation and _recover_pending_semantic_work and ordinary_stanza_extraction_is_configured():
        recover_pending_semantic_work()
    # The current Bootstrap capability owns the canonical registry and the
    # installation-bound local activation target. Complete the cutover before
    # Hermes can admit a completed turn, so no source can enter a partial
    # semantic runtime.
    # The generic authenticated-source composition does not own Hermes
    # completed-turn recovery. Its no-model observations may retain retryable
    # bootstrap work for a future capable host, while the already-activated
    # writer and learned replay/read roots remain usable across restart.
    if not has_observation_ledger_activation:
        service.activate_observation_ledger()
    from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import (
        HermesCompletedTurnRuntime,
    )
    from memorii.integrations.hermes_runtime_binding import HermesProviderRuntimeBinding

    def issue_completed_turn_ingress(
        session_id: str,
        author_id: str,
        received_at: datetime,
        origin_receipt: HermesOriginReceipt | None = None,
        source_content_digest: str | None = None,
    ) -> AuthenticatedHostIngress:
        if origin_receipt is not None and (
            not isinstance(source_content_digest, str)
            or (
                isinstance(origin_receipt, HermesAuthenticatedOriginReceipt)
                and (
                    origin_receipt.session_id != session_id
                    or origin_receipt.source_content_digest != source_content_digest
                )
            )
            or (
                isinstance(origin_receipt, HermesAuthenticatedForwardingReceipt)
                and (
                    origin_receipt.child_session_id != session_id
                    or origin_receipt.child_source_content_digest
                    != source_content_digest
                )
            )
        ):
            raise ValueError("Hermes origin receipt does not bind the captured source")
        return ingress_resolver.issue(
            SimpleNamespace(
                hook="sync_turn",
                session_id=session_id,
                user_id=author_id,
                agent_id=agent_id,
                received_at=received_at,
                upstream_origin_receipt=origin_receipt,
            )
        )

    def require_current_authority() -> None:
        with protected_release():
            if not authority_is_current():
                raise LocalLevel2AuthorityError("local Level 2 authority is unavailable")

    def revoke_current_structured_grant(grant_kind: str) -> None:
        """Revoke only the current factory-issued grant for this signed-in binding."""
        if structured_resolver is None:
            raise LocalLevel2AuthorityError("local structured tool authority is unavailable")
        if grant_kind not in {"source", "fact", "catalog_visibility"}:
            raise ValueError("structured grant kind is invalid")
        authority = structured_resolver.issued_authority()
        grant = {
            "source": authority.source_grant,
            "fact": authority.fact_grant,
            "catalog_visibility": authority.catalog_visibility_grant,
        }[grant_kind]
        service.revoke_structured_submission_authority_grant(
            grant_kind=grant_kind,
            grant=grant,
        )

    class _InstalledReplayWriter:
        """Bind catalog replay to the installed completed-turn writer root."""

        def __init__(self) -> None:
            self.runtime: HermesCompletedTurnRuntime | None = None

        def replay_retained_source(
            self, *, source_id: str, source_digest: str,
            catalog_scope: AgentLocalCatalogScope, catalog_digest: str,
            replay_operation_id: str,
        ) -> Literal["committed", "abstained", "revoked", "deleted"]:
            if self.runtime is None or structured_resolver is None:
                return "deleted"
            try:
                _, records = memory_plane.read_snapshot()
                suppression = revoked_view.sample_snapshot(records)
                source = next((record for record in records if record.memory_id == source_id), None)
                if (
                    suppression.is_revoked_source(source_id) or suppression.is_revoked_record(source_id)
                    or source is not None and source.task_id is not None and suppression.is_revoked_task(source.task_id)
                ):
                    return "revoked"
            except (OSError, ValueError, StorageAdministrationError):
                return "revoked"
            # Selection has changed the resolver's chosen catalog.  Publish
            # that exact grant tuple before the ordinary writer resolves the
            # captured source pin and applies its final commit fence.
            try:
                authority = structured_resolver.issued_authority()
                selected, _ = service._catalog_bundle_locator.locate_selected(
                    records, scope=catalog_scope, authenticated=authority.authenticated,
                )
                if selected.catalog.catalog_digest != catalog_digest:
                    return "revoked"
                entity_subtype = isinstance(selected.version, OntologyCatalogVersion) and selected.version.entity_type is not None
                service.provision_structured_submission_authority(authority=authority)
                self.runtime._structured_authority_request = (
                    structured_resolver.issued_authority_request()
                )
            except (OSError, ValueError):
                return "revoked"
            try:
                captured = service._semantic_atomic_store.classify_captured_turn_source(
                    source_id=source_id,
                    source_digest=source_digest,
                )
            except (OSError, TypeError, ValueError):
                return "deleted"
            if captured:
                return _replay_status(self.runtime.replay_retained_source(
                    source_id=source_id, source_digest=source_digest,
                    catalog_scope=catalog_scope, catalog_digest=catalog_digest,
                    replay_operation_id=replay_operation_id, entity_subtype=entity_subtype,
                ))
            return self._replay_generic_retained_source(
                source_id=source_id, source_digest=source_digest,
                catalog_scope=catalog_scope, catalog_digest=catalog_digest,
                replay_operation_id=replay_operation_id, entity_subtype=entity_subtype,
            )

        def _replay_generic_retained_source(
            self, *, source_id: str, source_digest: str,
            catalog_scope: AgentLocalCatalogScope, catalog_digest: str,
            replay_operation_id: str, entity_subtype: bool,
        ) -> Literal["committed", "abstained", "revoked", "deleted"]:
            if generic_replay is None:
                return "revoked"
            try:
                return _replay_status(generic_replay.replay_retained_source(
                    source_id=source_id, source_digest=source_digest,
                    catalog_scope=catalog_scope, catalog_digest=catalog_digest,
                    replay_operation_id=replay_operation_id, entity_subtype=entity_subtype,
                ))
            except TypeError:
                return "revoked"

    generic_replay = (
        None
        if structured_resolver is None
        else LearnedRetainedSourceReplayService(
            service=service,
            authority_request=structured_resolver.issued_authority_request,
            issue_ingress=issue_completed_turn_ingress,
        )
    )
    replay_writer = _InstalledReplayWriter()

    def authored_observation(
        *, source_id: str, expected_parent: str, records: tuple[CanonicalMemoryRecord, ...],
        entity_subtype: bool = False,
    ) -> OntologyEvidenceReference | None:
        by_id = {record.memory_id: record for record in records}
        source = by_id.get(source_id)
        shadowing = registered_learned_relation("job_shadows")
        if source is None or shadowing is None:
            return None
        if entity_subtype:
            assertion = direct_subtype_reporting_assertion(source.text)
            if assertion is None or not assertion.has_subtype_title or assertion.subject in SUBTYPE_WITHHELD_SUBJECTS:
                return None
            expected_scope = learned_scope
        else:
            roles = direct_learned_relation_roles(source.text, relation=shadowing)
            if roles is None or is_withheld_job_shadowing_pair(roles):
                return None
            expected_scope = CatalogAuthorityScope(schema_version=1, kind="base")
        observations = tuple(
            observation for record in records
            if (observation := CoverageObservationRepository.from_record(record)) is not None
            and observation.source_id == source_id
            and (observation.principal_id, observation.agent_id) == (operator_id, agent_id)
        )
        if any(item.processing_state is DiscoveryProcessingState.INELIGIBLE for item in observations):
            return None
        suppression = revoked_view.sample_snapshot(records)
        for observation in observations:
            if (
                observation.catalog_digest != expected_parent
                or observation.catalog_scope != expected_scope
            ):
                continue
            proof = service._provider_ingestion.retained_coverage_evidence(observation, by_id, suppression)
            if proof is not None and proof[0].delivery_principal_binding.tenant_partition_id == f"local:{authorization.installation_id}":
                return OntologyEvidenceReference(
                    source_id=source_id, source_digest=observation.source_digest,
                    source_scope_digest=observation.source_scope_digest,
                    origin_lineage_digest=observation.origin_lineage_digest,
                )
        return None

    def current_evaluation_sources(
        proposal: OntologyChangeProposal, records: tuple[CanonicalMemoryRecord, ...],
    ) -> tuple[OntologyEvidenceReference, ...]:
        if proposal.catalog_scope != learned_scope or not authority_is_current():
            return ()
        by_id = {record.memory_id: record for record in records}
        suppression = revoked_view.sample_snapshot(records)

        if proposal.entity_type is not None or proposal.require_relation().relation_id == "job_shadows":
            return tuple(
                ref for ref in proposal.evidence
                if authored_observation(
                    source_id=ref.source_id, expected_parent=proposal.parent_catalog_digest, records=records,
                    entity_subtype=proposal.entity_type is not None,
                ) == ref
            )

        def is_current(reference: OntologyEvidenceReference) -> bool:
            source = by_id.get(reference.source_id)
            if (
                source is None or source.source_kind != "semantic_ingestion_source"
                or source.domain is not MemoryDomain.TRANSCRIPT or source.status is not CommitStatus.COMMITTED
                or source.agent_id != agent_id
                or suppression.is_revoked_source(reference.source_id)
                or suppression.is_revoked_record(reference.source_id)
                or (source.task_id is not None and suppression.is_revoked_task(source.task_id))
            ):
                return False
            try:
                ingress = service._provider_ingestion.retained_authenticated_ingress_from_record(
                    source=source, source_digest=reference.source_digest,
                )
            except ValueError:
                return False
            if (
                ingress is None or ingress.authenticated_agent_id != agent_id
                or ingress.delivery_principal_binding.principal_subject_id != operator_id
                or ingress.delivery_principal_binding.tenant_partition_id != f"local:{authorization.installation_id}"
                or ingress.required_outcome_scopes.required_scope_set_digest != reference.source_scope_digest
                or not set(ingress.required_outcome_scopes.scopes).issubset(ingress.current_authorized_scopes.scopes)
            ):
                return False
            if ingress.origin_lineage_evidence is not None:
                lineage = ingress.origin_lineage_evidence.lineage_digest
            else:
                admission = source.content.get("source_admission")
                key = admission.get("delivery_key_digest") if isinstance(admission, dict) else None
                index = by_id.get(source_admission_index_record_id(key)) if isinstance(key, str) else None
                if (
                    index is None or index.source_kind != "semantic_ingestion_admission_index"
                    or index.domain is not MemoryDomain.TRANSCRIPT or index.status is not CommitStatus.COMMITTED
                    or index.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
                    or suppression.is_revoked_record(index.memory_id)
                ):
                    return False
                try:
                    binding = OperationFenceBinding.model_validate(index.content.get("operation_fence_binding"))
                except ValueError:
                    return False
                if (
                    binding.source_id != reference.source_id or binding.source_digest != reference.source_digest
                    or binding.delivery_key_digest != key
                    or binding.delivery_principal_binding_digest != ingress.delivery_principal_binding.binding_digest
                    or index.content.get("required_scope_set_digest") != reference.source_scope_digest
                ):
                    return False
                lineage = delivery_origin_lineage_digest(
                    principal_binding_digest=binding.delivery_principal_binding_digest,
                    normalized_delivery_id_digest=(
                        binding.delivery_identity.normalized_delivery_id.normalized_delivery_id_digest
                    ),
                )
            return lineage == reference.origin_lineage_digest

        return tuple(reference for reference in proposal.evidence if is_current(reference))

    learned_runtime = LearnedRelationRuntime(
        memory_plane=memory_plane,
        replay_writer=replay_writer,
        policy_for_scope=lambda scope: ActivationPolicy(
            owner_principal_id=scope.principal_id,
            owner_agent_id=scope.agent_id,
        ),
        management_fence_for_scope=current_catalog_management_fence,
        validate_management_host=validate_catalog_management_host,
        bound_scope=learned_scope,
        base_parent_locator=service._catalog_bundle_locator,
        current_evaluation_sources=current_evaluation_sources if _paired_evaluation_authority is None else None,
    )
    paired_evaluator = FrozenMentorsPairedEvaluator()
    shadowing_evaluator = FrozenMentorsPairedEvaluator(relation_id="job_shadows")
    subtype_evaluator = FrozenSubtypePairedEvaluator()
    candidate_service = LearnedRelationCandidateService(
        memory_plane=memory_plane,
        runtime=learned_runtime,
        evaluator=paired_evaluator,
        job_shadowing_evaluator=shadowing_evaluator,
        subtype_evaluator=subtype_evaluator,
    )

    recovery_proposals: set[str] | None = None

    class _InstalledRecurrenceCandidateAdmitter:
        def admit_recurrence_for_observation(
            self, *, group_id: str, principal_id: str, agent_id: str,
        ) -> object:
            if (principal_id, agent_id) != (operator_id, agent_id_outer):
                raise LocalLevel2AuthorityError("learned recurrence owner is unavailable")
            if not candidate_service.supports_recurrence(group_id):
                return None
            try:
                return candidate_service.admit_recurrence(
                    group_id=group_id,
                    authenticated=AuthenticatedPrincipalAgent(
                        principal_id=principal_id, agent_id=agent_id,
                    ),
                    recovery_proposals=recovery_proposals,
                )
            except (CatalogManagementUnavailable, EvaluationRetryUnavailable):
                return None

    agent_id_outer = agent_id
    completed_runtime = HermesCompletedTurnRuntime(
        service=service,
        installation_id=authorization.installation_id,
        issue_host_ingress=issue_completed_turn_ingress,
        scoped_read_authority=scoped_read_authority,
        require_current_authority=require_current_authority,
        project_task_id=project_task_id,
        authenticated_agent_id=agent_id,
        authenticated_author_id=operator_id,
        enable_open_graph_read=open_selection is not None,
        structured_authority_request=(
            structured_resolver.issued_authority_request()
            if structured_resolver is not None and (recovered is not None or not selected_learned_on_open) else None
        ),
        structured_tool_is_current=(
            (lambda: authority_is_current() and _structured_tool_is_current(hermes_home))
            if structured_resolver is not None else None
        ),
        structured_fact_read_authority=(
            structured_resolver.issued_read_authority if structured_resolver is not None else None
        ),
        preference_service=preference_service,
        recover_pending_on_start=(
            recovered is None and _recover_pending_semantic_work and ordinary_stanza_extraction_is_configured()
        ),
        is_forwarded_origin=lambda receipt: isinstance(receipt, HermesAuthenticatedForwardingReceipt),
        ordinary_extraction_is_configured=ordinary_stanza_extraction_is_configured,
        paired_evaluation_relation_id=(
            relation.relation_id
            if _paired_evaluation_bundle is not None
            and (relation := learned_overlay_relation(_paired_evaluation_bundle.version.relation_ids)) is not None
            else None
        ),
    )
    if recovered is not None and _recovered_startup is not None:
        _recovered_startup.callback(completed_runtime.close)
    replay_writer.runtime = completed_runtime
    executor = IsolatedMentorsEvaluationExecutor(
        run_isolated_cases=lambda proposal, cases, binding_digest, corpus_digest, budget_digest: (
            _isolated_mentors_evaluation_cases(
                proposal, cases, binding_digest, corpus_digest, budget_digest, context,
            )
        ),
    )
    if recovered is None and _paired_evaluation_authority is None and structured_resolver is not None and (_enable_owner_authoring or observer is not None):
        package_digest = local_level2_package_root_digest(Path(__file__).resolve().parents[1])
        for relation_id, evaluator in (("mentors", paired_evaluator), ("job_shadows", shadowing_evaluator)):
            evaluator.bind_executor(
                executor,
                artifact_digest=contract_digest(
                    f"memorii.learned-ontology.{relation_id}-executor.v1".encode(),
                    {
                        "symbol": "memorii.integrations.hermes_factory._isolated_mentors_evaluation_cases",
                        "package_root_digest": package_digest,
                    },
                ),
            )
        def run_subtype_cases(proposal, cases, binding_digest, corpus_digest, budget_digest):
            parent, _ = locate_selected_learned_catalog(
                memory_plane.read_snapshot()[1], scope=proposal.catalog_scope,
                authenticated=AuthenticatedPrincipalAgent(principal_id=operator_id, agent_id=agent_id),
            )
            return _isolated_subtype_evaluation_cases(
                proposal, cases, binding_digest, corpus_digest, budget_digest,
                context=context, parent_version=parent,
            )

        subtype_evaluator.bind_executor(
            IsolatedMentorsEvaluationExecutor(run_isolated_cases=run_subtype_cases),
            artifact_digest=contract_digest(
                b"memorii.learned-ontology.staff-engineer-executor.v1",
                {
                    "symbol": "memorii.integrations.hermes_factory._isolated_subtype_evaluation_cases",
                    "package_root_digest": package_digest,
                },
            ),
        )
    if service._coverage_observer_runner is not None:
        service.install_eligible_recurrence_candidate_admitter(_InstalledRecurrenceCandidateAdmitter())
    refreshed_attempt_id: str | None = None

    def require_current_catalog_management() -> None:
        if current_catalog_management_fence(learned_scope) is None:
            raise CatalogManagementUnavailable("local catalog management is unavailable")

    def refresh_learned_catalog() -> bool:
        nonlocal refreshed_attempt_id
        pointer = learned_runtime._load_pointer(learned_scope)
        if pointer is None or structured_resolver is None:
            return False
        refreshed_attempt_id = None
        try:
            require_current_catalog_management()
            authority = structured_resolver.issued_authority()
            service.provision_structured_submission_authority(authority=authority)
            request = structured_resolver.issued_authority_request()
        except (OSError, ValueError, ManagedPartitionError, MemoryPlaneCorruptionError,
                MemoryPlaneRevisionConflictError, StorageAdministrationError):
            return False
        if learned_runtime._load_pointer(learned_scope) != pointer:
            return False
        completed_runtime._structured_authority_request = request
        refreshed_attempt_id = pointer.selected_attempt_id
        return True

    def retry_learned_catalog_refresh() -> bool:
        require_current_catalog_management()
        return refresh_learned_catalog()

    def learned_ontology_status() -> dict[str, object]:
        validate_catalog_management_host()
        result = {
            **learned_runtime.status(learned_scope),
            "catalog_management": catalog_management.status(),
            "discovery": service.read_local_ontology_discovery(
                tenant_partition_id=f"local:{authorization.installation_id}", principal_id=operator_id, agent_id=agent_id,
            ).model_dump(mode="json"),
        }
        selected_attempt_id = result.get("selected_attempt_id")
        if isinstance(selected_attempt_id, str):
            result["refresh_pending"] = (
                selected_attempt_id != refreshed_attempt_id or not _structured_tool_is_current(hermes_home)
            )
        return result

    # Startup owns the two selection crash windows. Recovery retries only
    # immutable retained evidence through the same installed writer root.
    if recovered is None:
        learned_runtime.recover(learned_scope)
    if (
        recovered is None and _provision_structured_authority and _paired_evaluation_authority is None
        and current_catalog_management_fence(learned_scope) is not None
    ):
        recovery_proposals = set()
        try:
            candidate_service.recover_rebases(scope=learned_scope, recovery_proposals=recovery_proposals)
            service._provider_ingestion.recover_coverage_observations()
        finally:
            recovery_proposals = None
    if recovered is None and _provision_structured_authority:
        refresh_learned_catalog()

    def activate_learned_candidate(proposal_id: str) -> OntologyActivation:
        require_current_catalog_management()
        activation = learned_runtime.activate_candidate(
            proposal_id=proposal_id, principal_id=operator_id, agent_id=agent_id,
        )
        refresh_learned_catalog()
        return activation

    def approve_learned_candidate(proposal_id: str) -> OntologyCandidateReceipt:
        approved = learned_runtime.approve_candidate(
            proposal_id=proposal_id, principal_id=operator_id, agent_id=agent_id,
        )
        return OntologyCandidateReceipt(proposal_id=approved.proposal_id, lifecycle=approved.lifecycle)

    def review_learned_candidate(proposal_id: str) -> OntologyCandidateReview:
        return learned_runtime.review_candidate(
            proposal_id=proposal_id, principal_id=operator_id, agent_id=agent_id,
            suppression_view=revoked_view.sample_snapshot,
        )

    def reject_learned_candidate(proposal_id: str) -> Literal["rejected"]:
        learned_runtime.reject_candidate(
            proposal_id=proposal_id, principal_id=operator_id, agent_id=agent_id,
        )
        return "rejected"

    def author_learned_relation(value: LearnedRelationAuthoringRequest) -> OntologyCandidateReceipt:
        require_current_catalog_management()
        request = LearnedRelationAuthoringRequest.model_validate(
            value.model_dump(mode="python") if isinstance(value, LearnedRelationAuthoringRequest) else value,
        )
        _, records = memory_plane.read_snapshot()
        evidence = authored_observation(
            source_id=request.source_id, expected_parent=request.parent_version_digest, records=records,
        )
        source = next((record for record in records if record.memory_id == request.source_id), None)
        if evidence is None or source is None or (
            request.source_span.start != 0 or request.source_span.end != len(source.text)
        ):
            raise LearnedRelationError("authored relation lacks an authorized retained assertion")
        candidate = candidate_service.author_relation(request, scope=learned_scope, evidence=evidence)
        return OntologyCandidateReceipt(proposal_id=candidate.proposal_id, lifecycle=candidate.lifecycle)

    def author_learned_entity_subtype(value: LearnedEntitySubtypeAuthoringRequest) -> OntologyCandidateReceipt:
        require_current_catalog_management()
        request = LearnedEntitySubtypeAuthoringRequest.model_validate(
            value.model_dump(mode="python") if isinstance(value, LearnedEntitySubtypeAuthoringRequest) else value,
        )
        _, records = memory_plane.read_snapshot()
        evidence = authored_observation(
            source_id=request.source_id, expected_parent=request.parent_version_digest,
            records=records, entity_subtype=True,
        )
        source = next((record for record in records if record.memory_id == request.source_id), None)
        if evidence is None or source is None or (
            request.source_span.start != 0 or request.source_span.end != len(source.text)
        ):
            raise LearnedRelationError("authored subtype lacks an authorized retained assertion")
        candidate = candidate_service.author_subtype(request, scope=learned_scope, evidence=evidence)
        return OntologyCandidateReceipt(proposal_id=candidate.proposal_id, lifecycle=candidate.lifecycle)

    def prepare_learned_rebase() -> OntologyCandidateReceipt:
        candidate = learned_runtime.prepare_rebase(
            catalog_scope=learned_scope, principal_id=operator_id, agent_id=agent_id,
            evaluator=paired_evaluator,
        )
        return OntologyCandidateReceipt(proposal_id=candidate.proposal_id, lifecycle=candidate.lifecycle)

    def select_prior_learned_version(target_version_digest: str) -> OntologyActivation:
        """Select a prior version through the installed owner authority."""
        require_current_catalog_management()
        activation = learned_runtime.select_prior_version(
            catalog_scope=learned_scope,
            target_version_digest=target_version_digest,
            principal_id=operator_id,
            agent_id=agent_id,
        )
        refresh_learned_catalog()
        return activation

    raw_user_id = getattr(context, "user_id", None)
    base_scope = CatalogAuthorityScope(schema_version=1, kind="base")
    stock_opt_in = CatalogReadOptIn(
        installation_id=authorization.installation_id, storage_root=storage_root,
        user_id=raw_user_id, agent_id=agent_id, fact_scope=f"user:{operator_id}",
        rows=(ScopedNamespaceGrantRow(domain=MemoryDomain.SEMANTIC, task_id=project_task_id,
                                      session_id=None, user_id=operator_id, agent_id=agent_id),),
        grant_references=(CatalogReadGrantReference(
            catalog_scope=base_scope,
            fact_grant_id=_grant_id(authorization.installation_id, operator_id, agent_id, "fact", f"user:{operator_id}"),
            fact_grant_version=1,
            catalog_grant_id=_grant_id(authorization.installation_id, operator_id, agent_id, "catalog_visibility", base_scope),
            catalog_grant_version=1,
        ),),
    ) if stock_read else None

    def current_catalog_read_opt_in() -> object:
        opt_in = getattr(context, "catalog_read_opt_in", None)
        if stock_read:
            return stock_opt_in if stock_identity_preexisting and stock_hermes_catalog_read_enabled() else None
        return opt_in() if callable(opt_in) else opt_in

    def current_catalog_read_session() -> object:
        try:
            if (
                getattr(context, "user_id", None) != raw_user_id
                or getattr(context, "storage_root", None) != storage_root
                or (getattr(context, "agent_identity", None) is None and not stock_read)
                or _canonical_agent_id(getattr(context, "agent_identity", None)) != agent_id
                or _require_local_cli_context(context) != context_kind
            ):
                return None
        except LocalLevel2AuthorityError:
            return None
        session = getattr(context, "catalog_read_session", None)
        return session() if callable(session) else getattr(context, "session_id", None)

    def catalog_read_installation_is_current() -> bool:
        if context_kind != "primary" or (raw_user_id is None and not stock_read) or not authority_is_current():
            return False
        try:
            operator = json.loads((storage_root / "local-operator-context.json").read_bytes())
        except (OSError, ValueError):
            return False
        raw_user_digest = sha256(
            b"memorii.hermes.raw-user-consistency.v1\0" + (raw_user_id.strip() if isinstance(raw_user_id, str) else "").encode("utf-8")
        ).hexdigest()
        return (
            isinstance(operator, dict)
            and operator.get("schema") == "memorii.hermes.local-operator-context.v1"
            and operator.get("installation_id") == authorization.installation_id
            and (not stock_read or operator.get("primary_agent_id") == agent_id)
            and operator.get("raw_user_consistency_digest") == raw_user_digest
        )

    catalog_read = bind_catalog_read(
        service=service,
        authority=scoped_read_authority,
        installation_id=authorization.installation_id,
        storage_root=storage_root,
        raw_user_id=raw_user_id,
        authenticated=AuthenticatedPrincipalAgent(principal_id=operator_id, agent_id=agent_id),
        current_opt_in=current_catalog_read_opt_in,
        configured=stock_read or getattr(context, "catalog_read_opt_in", None) is not None,
        current_session=current_catalog_read_session,
        installation_is_current=catalog_read_installation_is_current,
        issue_ingress=ingress_resolver.issue,
        allow_absent_user=stock_read,
    )
    return HermesProviderRuntimeBinding(
        service=service,
        issue_ingress=ingress_resolver.issue,
        completed_turn_runtime=completed_runtime,
        catalog_read=catalog_read,
        absent_author_id=operator_id,
        revoke_structured_submission_grant=(
            revoke_current_structured_grant if structured_resolver is not None and recovered is None else None
        ),
        activate_learned_candidate=activate_learned_candidate if recovered is None else None,
        approve_learned_candidate=approve_learned_candidate if recovered is None else None,
        select_prior_learned_version=select_prior_learned_version if recovered is None else None,
        learned_ontology_runtime=learned_runtime,
        learned_ontology_status=learned_ontology_status,
        issue_origin_receipt=ingress_resolver.issue_origin_receipt,
        issue_forwarding_receipt=ingress_resolver.issue_forwarding_receipt,
        review_learned_candidate=review_learned_candidate if recovered is None else None,
        reject_learned_candidate=reject_learned_candidate if recovered is None else None,
        prepare_learned_rebase=prepare_learned_rebase if recovered is None else None,
        author_learned_relation=(
            author_learned_relation
            if recovered is None and _enable_owner_authoring and _paired_evaluation_authority is None else None
        ),
        author_learned_entity_subtype=(
            author_learned_entity_subtype
            if recovered is None and _enable_owner_authoring and _paired_evaluation_authority is None else None
        ),
        retry_learned_catalog_refresh=retry_learned_catalog_refresh if recovered is None else None,
        verify_source_only_startup=(
            service.verify_retained_observation_ledger if not ordinary_stanza_extraction_is_configured() else None
        ),
        protected_release=protected_release if recovered is not None else None,
        protected_catalog_release=protected_catalog_release if recovered is not None else None,
        close_storage=(recovered[1].administration.close if recovered is not None else None),
        protected_stock_read_release=protected_stock_read_release if recovered is None else None,
    )


def revoke_local_level2_structured_grant(*, context: object, grant_kind: str) -> None:
    """Run the verified local operator action before or after grant provisioning.

    The caller supplies only a closed grant-kind selector.  Factory composition
    derives the signed-in installation, operator, agent, and exact grant tuple
    from current authority artifacts before the public service performs its
    canonical durable revoke.
    """
    binding = _build_local_level2_runtime_binding(
        context,
        _provision_structured_authority=False,
        _allow_existing_operator_binding=True,
        _select_luna_stanza_recovery=False,
        _recover_pending_semantic_work=False,
    )
    from memorii.integrations.hermes_runtime_binding import HermesProviderRuntimeBinding

    if type(binding) is not HermesProviderRuntimeBinding:
        raise RuntimeError("Hermes local revocation binding is invalid")
    action = binding.revoke_structured_submission_grant
    if not callable(action):
        raise LocalLevel2AuthorityError("local structured tool authority is unavailable")
    try:
        action(grant_kind)
    finally:
        runtime = binding.completed_turn_runtime
        close = getattr(runtime, "close", None) if runtime is not None else None
        if callable(close):
            close()


@dataclass(frozen=True)
class _LocalLevel2IngressEvidence:
    issuer: object
    session_id: str
    author_id: str
    agent_id: str
    origin_lineage_evidence: AuthenticatedOriginLineageEvidence | None = None


def _has_agent_local_learned_control(
    *, records: tuple[object, ...], scope: AgentLocalCatalogAuthorityScope,
) -> bool:
    """Return whether this owner has begun a learned catalog lifecycle.

    The pointer coordinate itself is scope-bound, so it remains an admission
    signal even if its payload was corrupted.  Versions and attempts use
    typed payloads because their record identities are content addressed.
    """
    if any(
        getattr(record, "memory_id", None) == learned_catalog_pointer_memory_id(scope)
        for record in records
    ):
        return True
    for record in records:
        source_kind = getattr(record, "source_kind", None)
        content = getattr(record, "content", None)
        if not isinstance(content, dict):
            continue
        try:
            if source_kind == "learned_ontology_catalog_version_v1":
                if OntologyCatalogVersion.model_validate(content["version"]).catalog_scope == scope:
                    return True
            elif (
                source_kind == "learned_ontology_activation_attempt_v1"
                and OntologyActivation.model_validate(content["activation"]).catalog_scope == scope
            ):
                return True
        except (KeyError, TypeError, ValueError):
            continue
    return False


class _LocalLevel2StructuredSubmissionResolver:
    """Issue only current local structured authority for the pinned account."""

    def __init__(
        self,
        *,
        installation_id: str,
        operator_id: str,
        agent_id: str,
        project_task_id: str,
        authority_is_current,
        structured_tool_is_current,
        memory_plane: MemoryPlaneService,
        paired_evaluation_authority: PairedEvaluationAuthority | None = None,
        paired_evaluation_bundle: PairedEvaluationCatalogBundle | None = None,
    ) -> None:
        self._installation_id = installation_id
        self._operator_id = operator_id
        self._agent_id = agent_id
        self._authority_is_current = authority_is_current
        self._structured_tool_is_current = structured_tool_is_current
        self._memory_plane = memory_plane
        if (paired_evaluation_authority is None) != (paired_evaluation_bundle is None):
            raise LocalLevel2AuthorityError("paired evaluation authority is incomplete")
        self._paired_evaluation_authority = paired_evaluation_authority
        self._paired_evaluation_bundle = paired_evaluation_bundle
        expected = AuthenticatedPrincipalAgent(principal_id=operator_id, agent_id=agent_id)
        catalog_scope = CatalogAuthorityScope(schema_version=1, kind="base")
        self._issued_request = StructuredSubmissionAuthorityRequest(
            authenticated=expected,
            source_grant=SourceScopeGrant(
                grant_id=_grant_id(installation_id, operator_id, agent_id, "source", f"task:{project_task_id}"),
                grant_version=1,
                source_scope=f"task:{project_task_id}",
                authenticated=expected,
            ),
            fact_grant=FactScopeGrant(
                grant_id=_grant_id(installation_id, operator_id, agent_id, "fact", f"user:{operator_id}"),
                grant_version=1,
                fact_scope=f"user:{operator_id}",
                authenticated=expected,
            ),
            catalog_visibility_grant=CatalogOwnerVisibilityGrant(
                grant_id=_grant_id(installation_id, operator_id, agent_id, "catalog_visibility", catalog_scope),
                grant_version=1,
                catalog_scope=catalog_scope,
                authenticated=expected,
                purpose="visibility_status",
            ),
        )
        self.resolver_binding_digest = sha256(
            (
                "memorii.hermes.local-level2.structured-submission-resolver.v1:"
                f"{installation_id}:{operator_id}:{agent_id}"
            ).encode()
        ).hexdigest()

    def _selected_catalog(self):
        if self._paired_evaluation_authority is not None:
            bundle = self._paired_evaluation_bundle
            assert bundle is not None
            authority = self._paired_evaluation_authority
            if (
                bundle.bundle_digest != authority.evaluation_bundle_digest
                or bundle.proposal_id != authority.proposal_id
                or bundle.catalog_scope != authority.catalog_scope
            ):
                raise CatalogAuthorityError("paired evaluation bundle is unavailable")
            return ResolvedCatalogAuthority(
                catalog_scope=bundle.catalog_scope,
                catalog_digest=bundle.version.catalog_digest,
                genesis_selection_digest=authority.authority_digest,
            )
        scope = AgentLocalCatalogAuthorityScope(
            principal_id=self._operator_id, agent_id=self._agent_id,
        )
        _revision, records = self._memory_plane.read_snapshot()
        try:
            bundle, _pointer = PackageIndexedCatalogBundleLocator().locate_selected(
                records,
                scope=scope,
                authenticated=AuthenticatedPrincipalAgent(
                    principal_id=self._operator_id, agent_id=self._agent_id,
                ),
            )
        except CatalogAuthorityError:
            # A base catalog remains selectable until this owner has any
            # learned control state.  Once a learned pointer, version, or
            # activation exists, an invalid selected closure must deny this
            # request rather than silently reinterpreting it as base state.
            if _has_agent_local_learned_control(records=records, scope=scope):
                raise
            return ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
        return bundle.catalog

    def _request_for_catalog(self, catalog) -> StructuredSubmissionAuthorityRequest:
        expected = self._issued_request.authenticated
        return StructuredSubmissionAuthorityRequest(
            authenticated=expected,
            source_grant=self._issued_request.source_grant,
            fact_grant=self._issued_request.fact_grant,
            catalog_visibility_grant=CatalogOwnerVisibilityGrant(
                grant_id=_grant_id(self._installation_id, self._operator_id, self._agent_id, "catalog_visibility", catalog.catalog_scope),
                grant_version=1,
                catalog_scope=catalog.catalog_scope,
                authenticated=expected,
                purpose="visibility_status",
            ),
            expected_catalog_digest=catalog.catalog_digest,
        )

    def resolve_submission_authority(
        self,
        *,
        authenticated_ingress: AuthenticatedIngressContext,
        request: StructuredSubmissionAuthorityRequest,
    ) -> ResolvedStructuredSubmissionAuthority | None:
        if not self._authority_is_current():
            return None
        if not self._structured_tool_is_current():
            return None
        expected = self._issued_request.authenticated
        try:
            catalog = self._selected_catalog()
            expected_request = self._request_for_catalog(catalog)
        except ValueError:
            return None
        if (
            request != expected_request
            or authenticated_ingress.delivery_principal_binding.principal_subject_id != self._operator_id
            or authenticated_ingress.authenticated_agent_id != self._agent_id
        ):
            return None
        if request.expected_catalog_digest != catalog.catalog_digest:
            return None
        return ResolvedStructuredSubmissionAuthority(
            authenticated=expected,
            source_grant=request.source_grant,
            fact_grant=request.fact_grant,
            catalog_visibility_grant=request.catalog_visibility_grant,
            catalog=catalog,
            provider_model_prompt_provenance_digest=(request.provider_model_prompt_provenance_digest),
            paired_evaluation_authority=self._paired_evaluation_authority,
            paired_evaluation_bundle=(
                self._paired_evaluation_bundle.model_dump(mode="python")
                if self._paired_evaluation_bundle is not None else None
            ),
        )

    def issued_authority(self) -> ResolvedStructuredSubmissionAuthority:
        """Return the exact local tuple that this resolver will accept."""
        if not self._authority_is_current() or not self._structured_tool_is_current():
            raise LocalLevel2AuthorityError("local structured tool authority is unavailable")
        catalog = self._selected_catalog()
        return ResolvedStructuredSubmissionAuthority(
            authenticated=self._issued_request.authenticated,
            source_grant=self._issued_request.source_grant,
            fact_grant=self._issued_request.fact_grant,
            catalog_visibility_grant=self._request_for_catalog(catalog).catalog_visibility_grant,
            catalog=catalog,
            paired_evaluation_authority=self._paired_evaluation_authority,
            paired_evaluation_bundle=(
                self._paired_evaluation_bundle.model_dump(mode="python")
                if self._paired_evaluation_bundle is not None else None
            ),
        )

    def issued_authority_request(self) -> StructuredSubmissionAuthorityRequest:
        """Return the factory-owned request the resolver alone will attest."""
        if not self._authority_is_current() or not self._structured_tool_is_current():
            raise LocalLevel2AuthorityError("local structured tool authority is unavailable")
        return self._request_for_catalog(self._selected_catalog())

    def issued_read_authority(self) -> StructuredFactReadAuthority | None:
        """Issue the current fact/catalog grant pair for one protected read."""
        if not self._authority_is_current() or not self._structured_tool_is_current():
            return None
        request = self.issued_authority_request()
        return StructuredFactReadAuthority(
            authenticated=request.authenticated,
            fact_grant=request.fact_grant,
            catalog_visibility_grant=request.catalog_visibility_grant,
            paired_evaluation_authority=self._paired_evaluation_authority,
            paired_evaluation_bundle=(
                self._paired_evaluation_bundle.model_dump(mode="python")
                if self._paired_evaluation_bundle is not None else None
            ),
        )


class _LocalLevel2IngressResolver:
    """Translate the authenticated Hermes callback into the local trial authority."""

    def __init__(
        self, *, installation_id: str, operator_id: str, agent_id: str,
        authority_is_current: Callable[[], bool],
        luna_stanza_profile: VerifiedLunaStanzaProfile | None = None,
        open_graph_selection: OpenGraphProfileSelectionV2 | None = None,
        stanza_only_selection: StanzaOnlyProfileSelectionV1 | None = None,
    ) -> None:
        self._installation_id = installation_id
        self._operator_id = operator_id
        self._agent_id = agent_id
        self._authority_is_current = authority_is_current
        self._open_graph_selection = open_graph_selection
        self._stanza_only_selection = stanza_only_selection
        self._semantic_egress_governance = AuthenticatedSemanticEgressGovernance(
            classification=(
                "local_level2_stanza_only:v1:" + stanza_only_selection.selection_digest
                if stanza_only_selection is not None else "local_level2_open_graph:v2:" + open_graph_selection.selection_digest
                if open_graph_selection is not None else luna_stanza_profile.egress_classification
                if luna_stanza_profile is not None else "local_level2_project_assertions"
            ),
            provider="openai",
            model=(stanza_only_selection.model if stanza_only_selection is not None else
                   open_graph_selection.model if open_graph_selection is not None else
                   luna_stanza_profile.model if luna_stanza_profile is not None else "gpt-4.1-nano"),
            region="operator-configured",
            retention_mode="store_false",
            training_use=False,
        )
        self._issuer = object()
        self._origin_receipt_lock = RLock()
        self._issued_origin_receipts: dict[str, HermesOriginReceipt] = {}

    def _require_current_authority(self) -> None:
        if not self._authority_is_current():
            raise LocalLevel2AuthorityError("local Level 2 authority is unavailable")

    def issue_origin_receipt(
        self,
        session_id: str,
        turn_ordinal: int,
        author_id: str,
        source_content_digest: str,
    ) -> HermesAuthenticatedOriginReceipt:
        self._require_current_authority()
        if author_id != self._operator_id:
            raise ValueError("Hermes origin receipt author is substituted")
        receipt = HermesAuthenticatedOriginReceipt.create(
            session_id=session_id,
            turn_ordinal=turn_ordinal,
            author_id=author_id,
            source_content_digest=source_content_digest,
        )
        with self._origin_receipt_lock:
            self._issued_origin_receipts[receipt.receipt_digest] = receipt
        return receipt

    def issue_forwarding_receipt(
        self,
        origin_receipt: HermesAuthenticatedOriginReceipt,
        child_session_id: str,
        child_source_content_digest: str,
    ) -> HermesAuthenticatedForwardingReceipt:
        self._require_current_authority()
        with self._origin_receipt_lock:
            if (
                self._issued_origin_receipts.get(origin_receipt.receipt_digest)
                != origin_receipt
            ):
                raise ValueError("Hermes forwarding origin was not factory-issued")
            receipt = HermesAuthenticatedForwardingReceipt.create(
                origin_receipt=origin_receipt,
                child_session_id=child_session_id,
                child_source_content_digest=child_source_content_digest,
            )
            self._issued_origin_receipts[receipt.receipt_digest] = receipt
            return receipt

    def issue(self, request: object) -> AuthenticatedHostIngress:
        self._require_current_authority()
        session_id = getattr(request, "session_id", None)
        user_id = getattr(request, "user_id", None)
        received_at = getattr(request, "received_at", None)
        agent_id = getattr(request, "agent_id", None)
        hook = getattr(request, "hook", None)
        upstream_origin_receipt = getattr(request, "upstream_origin_receipt", None)
        if agent_id is None:
            identity = getattr(request, "agent_identity", None)
            agent_id = self._agent_id if identity is None else _canonical_agent_id(identity)
        if not isinstance(session_id, str) or not session_id.strip() or not isinstance(received_at, datetime):
            raise TypeError("Hermes ingress request is invalid")
        author = user_id.strip() if isinstance(user_id, str) else ""
        if author != self._operator_id:
            raise ValueError("Hermes local Level 2 operator identity is substituted")
        if not isinstance(agent_id, str) or not agent_id:
            raise TypeError("Hermes agent identity is invalid")
        if agent_id != self._agent_id:
            raise ValueError("Hermes local Level 2 agent identity is substituted")
        origin_lineage_evidence = None
        if upstream_origin_receipt is not None:
            with self._origin_receipt_lock:
                issued_receipt = self._issued_origin_receipts.get(
                    getattr(upstream_origin_receipt, "receipt_digest", "")
                )
            if (
                hook not in {"sync_turn", "delegation"}
                or not isinstance(
                    upstream_origin_receipt,
                    (HermesAuthenticatedOriginReceipt, HermesAuthenticatedForwardingReceipt),
                )
                or not upstream_origin_receipt.verify()
                or issued_receipt != upstream_origin_receipt
            ):
                raise ValueError("Hermes upstream origin receipt is invalid")
            origin_receipt = (
                upstream_origin_receipt.origin_receipt
                if isinstance(
                    upstream_origin_receipt, HermesAuthenticatedForwardingReceipt
                )
                else upstream_origin_receipt
            )
            if (
                origin_receipt.author_id != author
                or (
                    isinstance(
                        upstream_origin_receipt,
                        HermesAuthenticatedForwardingReceipt,
                    )
                    and upstream_origin_receipt.child_session_id != session_id
                )
            ):
                raise ValueError("Hermes upstream origin receipt is invalid")
            origin_lineage_evidence = AuthenticatedOriginLineageEvidence.create(
                authority_digest=sha256(
                    b"memorii.hermes.local-origin-authority.v1\0"
                    + encode_typed_value(
                        (self._installation_id, self._operator_id, agent_id)
                    )
                ).hexdigest(),
                origin_receipt_digest=sha256(
                    b"memorii.hermes.local-origin-receipt.v1\0"
                    + encode_typed_value(
                        (
                            self._installation_id,
                            self._operator_id,
                            agent_id,
                            origin_receipt.session_id,
                            origin_receipt.turn_ordinal,
                            origin_receipt.source_content_digest,
                            origin_receipt.receipt_digest,
                        )
                    )
                ).hexdigest(),
            )
        evidence = _LocalLevel2IngressEvidence(
            issuer=self._issuer,
            session_id=session_id,
            author_id=author,
            agent_id=agent_id,
            origin_lineage_evidence=origin_lineage_evidence,
        )
        return AuthenticatedHostIngress(
            provider_identity="hermes",
            principal_handle=evidence,
            session_handle=evidence,
            received_at=received_at,
        )

    def resolve(self, host_ingress: AuthenticatedHostIngress, server_time: datetime) -> AuthenticatedIngressContext:
        evidence = host_ingress.principal_handle
        if not (
            host_ingress.provider_identity == "hermes"
            and isinstance(evidence, _LocalLevel2IngressEvidence)
            and evidence is host_ingress.session_handle
            and evidence.issuer is self._issuer
            and evidence.author_id == self._operator_id
            and evidence.agent_id == self._agent_id
            and server_time.tzinfo is not None
            and host_ingress.received_at.tzinfo is not None
            and self._authority_is_current()
        ):
            raise AuthenticatedIngressResolutionError("Hermes local Level 2 ingress is unavailable")
        scopes = RequiredOutcomeScopeSet.create(
            tenant_partition_id=f"local:{self._installation_id}",
            scopes={
                f"session:{evidence.session_id}",
                f"user:{evidence.author_id}",
            },
        )
        principal = DeliveryPrincipalBinding.create(
            principal_subject_id=evidence.author_id,
            tenant_partition_id=scopes.tenant_partition_id,
            provider_identity="hermes",
        )
        provenance = sha256(f"memorii.local-level2:{self._installation_id}:{evidence.author_id}".encode()).hexdigest()
        return AuthenticatedIngressContext(
            delivery_principal_binding=principal,
            authenticated_agent_id=evidence.agent_id,
            required_outcome_scopes=scopes,
            current_authorized_scopes=scopes,
            language_declaration=None if self._open_graph_selection is not None or self._stanza_only_selection is not None else "en",
            language_evidence_kind="missing" if self._open_graph_selection is not None or self._stanza_only_selection is not None else "authenticated_host_declaration",
            language_evidence_trust="missing" if self._open_graph_selection is not None or self._stanza_only_selection is not None else "trusted",
            language_governance_agreement="missing" if self._open_graph_selection is not None or self._stanza_only_selection is not None else "agrees",
            semantic_egress_governance=self._semantic_egress_governance,
            semantic_source_authority=AuthenticatedSemanticSourceAuthority(
                authority_class="official",
                authenticated_provenance_class="authenticated_user",
                governing_principal_id=evidence.author_id,
                policy_revision="bootstrap-v3-local-level2",
                provenance_digest=provenance,
            ),
            semantic_source_interval=AuthenticatedSemanticSourceInterval(
                # The host-signed completion instant is the source interval
                # coordinate.  Replaying a delivery must reconstruct the same
                # Step-1 material; the current server time is only used to
                # validate this ingress call above.
                start=host_ingress.received_at,
                end=None,
                authority_basis="server_source_metadata",
                provenance_digest=provenance,
                policy_revision="bootstrap-v3-local-level2",
            ),
            origin_lineage_evidence=evidence.origin_lineage_evidence,
        )


def _canonical_agent_id(value: object) -> str:
    if value is None:
        return "memorii.hermes.agent.absent.v1"
    if isinstance(value, str):
        if not value.strip() or unicodedata.normalize("NFC", value) != value:
            raise LocalLevel2AuthorityError("Hermes agent identity is invalid")
        payload = value
    else:
        try:
            payload = json.dumps(
                value,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise LocalLevel2AuthorityError("Hermes agent identity is invalid") from exc
    return "memorii:hermes:agent:" + sha256(b"memorii.hermes.agent-identity.v1\0" + payload.encode("utf-8")).hexdigest()


def _project_task_id(installation_id: str, semantic_contract_digest: str) -> str:
    return (
        "memorii:hermes:task:"
        + sha256(
            (f"memorii.hermes.project_assertions.task.v1:{installation_id}:{semantic_contract_digest}").encode()
        ).hexdigest()
    )


def _grant_id(
    installation_id: str,
    operator_id: str,
    agent_id: str,
    grant_kind: str,
    scope: str | CatalogAuthorityCoordinate,
) -> str:
    """Derive the stable v1 grant coordinate from verified factory inputs."""
    digest = sha256(
        b"memorii.hermes.local-structured-grant.v1\0"
        + encode_typed_value(
            (
                installation_id,
                operator_id,
                agent_id,
                grant_kind,
                scope.model_dump(mode="python")
                if isinstance(scope, (CatalogAuthorityScope, AgentLocalCatalogAuthorityScope))
                else scope,
            )
        )
    ).hexdigest()
    return f"hermes-local-structured-grant:v1:{grant_kind}:{digest}"


def _structured_tool_is_current(hermes_home: Path) -> bool:
    try:
        load_local_structured_tool_authority(hermes_home=hermes_home, now=datetime.now(UTC))
    except (OSError, TypeError, ValueError):
        return False
    return True


def _require_local_cli_context(context: object) -> str:
    """Classify the primary or explicitly delegated Hermes CLI context."""

    kind = getattr(context, "agent_context", None)
    parent = getattr(context, "parent_session_id", None)
    if getattr(context, "platform", None) != "cli" or kind not in {"primary", "delegated"}:
        raise LocalLevel2AuthorityError("local Level 2 requires Hermes CLI execution")
    if kind == "primary" and (
        getattr(context, "agent_workspace", None) != "hermes" or parent is not None
    ):
        raise LocalLevel2AuthorityError("local Level 2 primary context is invalid")
    if kind == "delegated" and (not isinstance(parent, str) or not parent.strip()):
        raise LocalLevel2AuthorityError("local Level 2 delegated context is invalid")
    return kind


def _bind_single_local_operator_context(
    *,
    storage_root: Path,
    installation_id: str,
    raw_user_id: object,
    agent_id: str,
    context_kind: str,
    allow_existing_operator_binding: bool = False,
) -> str:
    """Use raw Hermes identity only to deny multi-user reuse of one local profile."""

    raw_user = raw_user_id.strip() if isinstance(raw_user_id, str) else ""
    if raw_user_id is not None and not raw_user:
        raise LocalLevel2AuthorityError("Hermes raw user consistency value is invalid")
    binding = {
        "schema": "memorii.hermes.local-operator-context.v1",
        "installation_id": installation_id,
        "primary_agent_id": agent_id,
        "raw_user_consistency_digest": sha256(
            b"memorii.hermes.raw-user-consistency.v1\0" + raw_user.encode("utf-8")
        ).hexdigest(),
    }
    if context_kind != "primary" and not (storage_root / "local-operator-context.json").exists():
        raise LocalLevel2AuthorityError("local Level 2 primary context must initialize the profile")
    payload = json.dumps(binding, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    storage_root.mkdir(parents=True, exist_ok=True)
    path = storage_root / "local-operator-context.json"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        try:
            existing = json.loads(path.read_bytes())
        except (OSError, TypeError, ValueError) as exc:
            raise LocalLevel2AuthorityError("local Level 2 operator context is invalid") from exc
        if (
            not isinstance(existing, dict)
            or existing.get("schema") != "memorii.hermes.local-operator-context.v1"
            or existing.get("installation_id") != installation_id
            or not isinstance(existing.get("raw_user_consistency_digest"), str)
            or not isinstance(existing.get("primary_agent_id"), str)
        ):
            raise LocalLevel2AuthorityError("local Level 2 operator context is invalid") from None
        if raw_user_id is None and allow_existing_operator_binding:
            return existing["primary_agent_id"]
        if existing["raw_user_consistency_digest"] != binding["raw_user_consistency_digest"]:
            raise LocalLevel2AuthorityError(
                "local Level 2 profile is already bound to another Hermes user context"
            ) from None
        # The profile belongs to the signed-in local user. Distinct primary
        # agents under that same account keep their own agent-scoped memory and
        # preference authority; delegated contexts still inherit the original
        # primary agent for delegation checks.
        return agent_id if context_kind == "primary" else existing["primary_agent_id"]
    if raw_user_id is None and allow_existing_operator_binding:
        os.close(descriptor)
        path.unlink(missing_ok=True)
        raise LocalLevel2AuthorityError("local Level 2 operator context is absent")
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return agent_id


__all__ = ["build_local_level2_runtime_binding", "revoke_local_level2_structured_grant"]
