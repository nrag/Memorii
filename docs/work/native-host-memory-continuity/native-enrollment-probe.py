"""Exercise installed sidecar primitives without a socket or a model.

Run with the pinned checkout's Python path and installed test dependencies.
"""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from unittest.mock import patch

from memorii.core.harness_state import native_sources
from memorii.core.harness_state.managed_enrollment import (
    HostEnrollmentRequest,
    ManagedHostEnrollment,
)
from memorii.core.harness_state.native_sources import resolve_native_source_binding
from memorii.core.harness_state.sidecar import RuntimeSidecar
from memorii.core.harness_state.write_authority import (
    NativeSourceScope,
    ResolvedHostCommandAuthority,
)
from memorii.core.memory_evolution.admission import (
    GovernedSourceAdmissionService,
    RetainedSourceOperationRequest,
)
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
    VerifiedBootstrapProfile,
    classify_bootstrap_input,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
)
from memorii.core.memory_evolution.record_projection import (
    source_observation_from_record,
)
from memorii.core.memory_plane.models import (
    CanonicalMemoryRecord,
    MemoryRecordVisibility,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.persistence.runtime_contracts import RuntimeCommandReceipt
from memorii.core.provider.ingestion import (
    ProviderIngestionCoordinator,
    StructuredFactSubmissionRequest,
)
from memorii.core.scoped_context.authority import (
    InProcessScopedReadAuthority,
    ScopedNamespaceGrantRow,
)
from memorii.core.scoped_context.service import record_is_in_scoped_read_grant
from memorii.core.semantic_ingestion.catalog_authority import (
    StructuredClaimCatalogBinding,
)
from memorii.core.semantic_ingestion.source_preparation import (
    BootstrapTextPreparationProducer,
    TextPreparationRequest,
)
from memorii.core.storage_administration.managed_spool_selection import (
    open_managed_spool,
)
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain

EARLIER_TEXT = "Atlas owner is Bob."
FIXTURE_AGENT = "fixture-agent"
TRUSTED_ENGLISH = {
    "language_declaration": "en",
    "language_evidence_kind": "authenticated_host_declaration",
    "language_evidence_trust": "trusted",
    "language_governance_agreement": "agrees",
}


def prove_scope(
    host: Literal["pi", "openclaw"],
    profile: VerifiedBootstrapProfile,
    *,
    prospective: bool = False,
) -> None:
    with TemporaryDirectory(prefix="memorii-native-continuity-") as directory:
        root = Path(directory)
        with StorageAdministrationService(root / "installation") as administration:
            administration.initialize()
            enrollment = ManagedHostEnrollment(administration)
            owner = mint_owner_capability(administration, "owner")
            earlier = NativeSourceScope(kind=host, session_id=f"{host}-earlier")
            fresh = NativeSourceScope(kind=host, session_id=f"{host}-fresh")
            expires_at = datetime.now(UTC) + timedelta(hours=1)
            earlier_file, fresh_file = root / "earlier", root / "fresh"
            earlier_receipt = enrollment.enroll(
                HostEnrollmentRequest(
                    operation_id="enroll-earlier",
                    principal="fixture-owner",
                    source=earlier,
                    goal="Remember a scoped decision",
                    expires_at=expires_at,
                ),
                capability=owner,
                credential_file=earlier_file,
            )
            fresh_receipt = enrollment.enroll(
                HostEnrollmentRequest(
                    operation_id="enroll-fresh",
                    principal="fixture-owner",
                    source=fresh,
                    task_id=earlier_receipt.task_id,
                    expires_at=expires_at,
                ),
                capability=owner,
                credential_file=fresh_file,
            )
            assert earlier_receipt.task_id == fresh_receipt.task_id
            assert earlier_receipt.command_grant_id != fresh_receipt.command_grant_id
            assert earlier_receipt.client_namespace != fresh_receipt.client_namespace
            assert earlier_receipt.read_grant_id != fresh_receipt.read_grant_id
            spool = open_managed_spool(administration)
            sidecar = RuntimeSidecar.for_managed_installation(
                administration,
                credentials=enrollment.credentials,
                enrollment=enrollment,
                spool=spool,
            )
            earlier_credential = earlier_file.read_text()
            fresh_credential = fresh_file.read_text()

            def request(credential, source, *, delivery=None):
                payload = {
                    "task_id": earlier_receipt.task_id,
                    "source": source.model_dump(mode="json"),
                }
                if delivery is not None:
                    payload |= {"delivery_id": delivery, "text": delivery}
                status, data = sidecar.handle_native_source_request(
                    bearer_token=credential,
                    origin=None,
                    host=None,
                    body=json.dumps(payload).encode(),
                    capture=delivery is not None,
                )
                return status, json.loads(data)

            deliveries = []
            for credential, source, text in (
                (earlier_credential, earlier, EARLIER_TEXT),
                (fresh_credential, fresh, "fresh message"),
            ):
                status, data = request(credential, source, delivery=text)
                assert status == 200
                committed = RuntimeCommandReceipt.model_validate(data)
                assert committed.operation_origin is not None
                entry = spool.find(committed.operation_origin)
                assert entry is not None and entry.state == "committed"
                with administration.verified_operation_context() as (_, publication):
                    ingress, _, _ = resolve_native_source_binding(
                        administration,
                        entry.delivery.command,
                        committed.operation_origin,
                        publication,
                    )
                deliveries.append((committed, ingress))
            assert request(fresh_credential, earlier)[0] == 403
            assert request(earlier_credential, fresh)[0] == 403
            for credential, source, text in (
                (earlier_credential, earlier, EARLIER_TEXT),
                (fresh_credential, fresh, "fresh message"),
            ):
                status, data = request(credential, source)
                assert status == 200
                assert [message["text"] for message in data["messages"]] == [text]

            source_receipt, earlier_ingress = deliveries[0]
            _, fresh_ingress = deliveries[1]
            assert source_receipt.source_admission is not None
            retained = RetainedSourceOperationRequest(
                source_id=source_receipt.source_admission.source_id,
                source_digest=source_receipt.source_admission.provider_source_digest,
                canonical_envelope=b'{"purpose":"retained-operation-feasibility"}',
            )
            plane = MemoryPlaneService(record_store=administration.memory_plane_store())
            admissions = GovernedSourceAdmissionService(plane)
            accepted = admissions.allocate_retained_source_operation(
                request=retained,
                authenticated_ingress=earlier_ingress,
            )
            assert (
                accepted.required_outcome_scopes
                == earlier_ingress.required_outcome_scopes
            )
            assert (
                admissions.allocate_retained_source_operation(
                    request=retained,
                    authenticated_ingress=earlier_ingress,
                )
                == accepted
            )
            assert source_receipt.operation_origin is not None
            assert (
                accepted.operation_fence_binding.operation_id
                != source_receipt.operation_origin.operation_id
            )
            try:
                admissions.allocate_retained_source_operation(
                    request=retained, authenticated_ingress=fresh_ingress
                )
            except ValueError as error:
                assert str(error) == "retained source access is denied"
            else:
                raise AssertionError(
                    "fresh native ingress received authority over the earlier retained source"
                )

            source = plane.get_record(retained.source_id)
            assert source is not None and source.text == EARLIER_TEXT
            assert (
                ProviderIngestionCoordinator.retained_authenticated_ingress_from_record(
                    source=source,
                    source_digest=retained.source_digest,
                )
                == earlier_ingress
            )
            egress = earlier_ingress.semantic_egress_governance
            assert egress is not None and (
                egress.provider,
                egress.model,
                egress.region,
            ) == ("local", "none", "local")
            observation = source_observation_from_record(source)
            assert (
                observation.is_step_one_admitted
                and observation.bootstrap_language_evidence is not None
            )
            preparation_request = TextPreparationRequest(
                observation=observation,
                policy=profile.artifacts.profile_manifest.preparation_policy,
            )
            producer = BootstrapTextPreparationProducer(profile=profile)
            if prospective:
                assert (
                    source.agent_id
                    == earlier_ingress.authenticated_agent_id
                    == FIXTURE_AGENT
                )
                prepared = producer(preparation_request)
                assert prepared.source_id == retained.source_id
                assert prepared.source_digest == retained.source_digest
                assert prepared.sentence_spans and prepared.token_spans
                prove_structured_commit_and_read(
                    administration,
                    earlier_ingress,
                    retained,
                    destination=fresh,
                    task_id=earlier_receipt.task_id,
                )
                assert request(fresh_credential, earlier)[0] == 403
            else:
                assert source.agent_id is earlier_ingress.authenticated_agent_id is None
                language_control = earlier_ingress.model_copy(update=TRUSTED_ENGLISH)
                assert classify_bootstrap_input(
                    profile=profile,
                    ingress=language_control,
                    normalized_segment=source.text.encode(),
                ) == ("selected_pipeline_pending", None, None)
                try:
                    producer(preparation_request)
                except ValueError as error:
                    assert (
                        str(error)
                        == "bootstrap freeform preparation input is nonpromoting: missing_language_declaration"
                    )
                else:
                    raise AssertionError(
                        "native evidence without a language declaration reached preparation"
                    )
            assert plane.get_record(source.memory_id) == source

    print(
        f"{host}: same task, isolated raw reads, deterministic retained operation only for the original ingress"
    )
    if prospective:
        print(
            f"{host}: prospective fixture authority supports signed preparation, canonical commit, and bounded recipient read"
        )
    else:
        print(
            f"{host}: semantic preparation refuses the sealed native source with missing language declaration"
        )


def prove_prospective_metadata(
    host: Literal["pi", "openclaw"], profile: VerifiedBootstrapProfile
) -> None:
    """Replace only the installed owner-policy decision in an isolated fixture."""
    existing_ingress = native_sources._ingress
    earlier = NativeSourceScope(kind=host, session_id=f"{host}-earlier")

    def fixture_ingress(
        grant: ResolvedHostCommandAuthority, task_id: str
    ) -> AuthenticatedIngressContext:
        verified = existing_ingress(grant, task_id)
        if grant.principal != "fixture-owner" or grant.native_source != earlier:
            return verified
        return AuthenticatedIngressContext.model_validate(
            {
                **verified.model_dump(),
                **TRUSTED_ENGLISH,
                "authenticated_agent_id": FIXTURE_AGENT,
            }
        )

    with patch.object(native_sources, "_ingress", new=fixture_ingress):
        prove_scope(host, profile, prospective=True)


def prove_structured_commit_and_read(
    administration: StorageAdministrationService,
    ingress: AuthenticatedIngressContext,
    retained: RetainedSourceOperationRequest,
    *,
    destination: NativeSourceScope,
    task_id: str,
) -> None:
    """Use the existing no-key fixture composition with the same signed native source."""
    from tests.integration.test_observation_ledger_activation import (
        _signed_monitoring_authority,
    )
    from tests.unit.core.semantic_ingestion import (
        test_semantic_provider_composition as fixtures,
    )

    authenticated = fixtures.AuthenticatedPrincipalAgent(
        principal_id=ingress.delivery_principal_binding.principal_subject_id,
        agent_id=FIXTURE_AGENT,
    )
    seed = fixtures.ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
    authority = fixtures.ResolvedStructuredSubmissionAuthority(
        authenticated=authenticated,
        source_grant=fixtures.SourceScopeGrant(
            grant_id="fixture-source-grant",
            grant_version=1,
            source_scope=next(
                s
                for s in ingress.required_outcome_scopes.scopes
                if s.startswith("session:")
            ),
            authenticated=authenticated,
        ),
        fact_grant=fixtures.FactScopeGrant(
            grant_id="fixture-fact-grant",
            grant_version=1,
            fact_scope=f"task:{task_id}",
            authenticated=authenticated,
        ),
        catalog_visibility_grant=fixtures.CatalogOwnerVisibilityGrant(
            grant_id="fixture-catalog-grant",
            grant_version=1,
            catalog_scope=seed.catalog_scope,
            authenticated=authenticated,
            purpose="visibility_status",
        ),
        catalog=seed,
    )
    host_token = fixtures._host_ingress()

    class ExactIngressFixture:
        def resolve(self, presented, server_time):
            return ingress if presented is host_token else None

    authority_fixture = fixtures._FixedStructuredSubmissionAuthorityResolver()
    authority_fixture.expected = authority
    proposal = fixtures._bob_owner_proposal("employs")
    normalization, _ = fixtures._v3_normalization_host_builder(proposal=proposal)
    scoped_authority = InProcessScopedReadAuthority(
        now_provider=lambda: fixtures.TEST_NOW
    )
    plane = MemoryPlaneService(
        record_store=PublishedMemoryPlaneStore(
            administration, administration.memory_plane_store()
        )
    )
    service = fixtures.ProviderMemoryService(
        memory_plane=plane,
        now_provider=lambda: fixtures.TEST_NOW,
        host_bootstrap_capability=fixtures._built_in_local_capability(
            resolver=ExactIngressFixture(),
            structured_submission_authority_resolver=authority_fixture,
            predicate_id="employs",
        ),
        host_bootstrap_material_verifier=fixtures.DeterministicTestHostBootstrapMaterialVerifier(),
        source_normalization_host_bundle_builder=normalization,
        verified_capability_monitoring_authorities=(_signed_monitoring_authority(),),
        scoped_read_authority=scoped_authority,
    )
    prepared = service.load_retained_prepared_source(
        source_id=retained.source_id,
        source_digest=retained.source_digest,
        authenticated_host_ingress=host_token,
    )
    assert prepared is not None and prepared.sentence_spans
    artifact = b'{"structured":"Atlas owner is Bob."}'
    submission = StructuredFactSubmissionRequest(
        source_id=retained.source_id,
        source_digest=retained.source_digest,
        authority_request=fixtures.StructuredSubmissionAuthorityRequest(
            authenticated=authenticated,
            source_grant=authority.source_grant,
            fact_grant=authority.fact_grant,
            catalog_visibility_grant=authority.catalog_visibility_grant,
            expected_catalog_digest=seed.catalog_digest,
        ),
        exact_source_spans=(prepared.sentence_spans[0],),
        raw_proposal_artifact=artifact,
        raw_proposal_artifact_digest=sha256(artifact).hexdigest(),
        protocol_version="structured-fact-v1",
        parser_version="fixture-parser-v1",
        proposal=proposal,
        proposal_bytes=fixtures.encode_typed_value(proposal.model_dump(mode="python")),
    )
    result = service.submit_structured_fact(
        submission, authenticated_host_ingress=host_token
    )
    assert result.status == "committed" and result.operation_id
    assert (
        service.submit_structured_fact(
            submission, authenticated_host_ingress=host_token
        )
        == result
    )

    projections = tuple(
        record
        for record in plane.list_records()
        if record.content.get("runtime_context_projection_kind")
        == "bootstrap_v3_claim_assertion"
    )
    assert len(projections) == 1
    (projection,) = projections
    (binding_record,) = plane.list_records(
        source_kind="semantic_ingestion_structured_claim_catalog_binding"
    )
    binding = StructuredClaimCatalogBinding.model_validate(
        binding_record.content["binding"]
    )
    assert (
        binding.fact_scope == authority.fact_grant.fact_scope
        and binding.authenticated == authenticated
    )
    assert binding.catalog_digest == seed.catalog_digest
    assert binding.claim_assertion_id == projection.content["claim_assertion_id"]
    assert (
        binding.claim_record_digest
        == projection.content["claim_assertion_record_digest"]
    )
    assert projection.content.get("source_id") == retained.source_id
    assert (
        projection.domain is MemoryDomain.SEMANTIC
        and projection.status is CommitStatus.COMMITTED
    )
    assert projection.task_id == task_id
    handle = scoped_authority.provision(
        host_task_id=task_id,
        host_state_id=destination.session_id,
        rows=(
            ScopedNamespaceGrantRow(
                domain=projection.domain,
                task_id=projection.task_id,
                session_id=projection.session_id,
                user_id=projection.user_id,
                agent_id=projection.agent_id,
                execution_node_id=projection.execution_node_id,
                solver_run_id=projection.solver_run_id,
                allowed_record_ids=frozenset({projection.memory_id}),
            ),
        ),
        expires_at=fixtures.TEST_NOW + timedelta(minutes=1),
        structured_fact_read_authorities=(
            fixtures.StructuredFactReadAuthority(
                authenticated=authenticated,
                fact_grant=authority.fact_grant,
                catalog_visibility_grant=authority.catalog_visibility_grant,
            ),
        ),
    )
    request = fixtures.ScopedContextRequest(
        host_task_id=task_id,
        host_state_id=destination.session_id,
        declared_complete_mandatory_set=True,
        mandatory_record_references=(),
        optional_query="Atlas owner",
        optional_domains=(MemoryDomain.SEMANTIC,),
        budget=fixtures.ScopedContextBudget(
            max_mandatory_items=2,
            max_optional_items=2,
            max_optional_omission_ids=2,
            max_rendered_utf8_bytes=4096,
        ),
        reference_time=datetime(2026, 1, 15, tzinfo=UTC),
    )
    response = service.retrieve_context(request, opaque_host_ingress=handle)
    assert tuple(item.record_id for item in response.optional_items) == (
        projection.memory_id,
    )
    wrong_recipient = request.model_copy(update={"host_state_id": "unknown-chat"})
    assert (
        service.retrieve_context(
            wrong_recipient, opaque_host_ingress=handle
        ).status.value
        == "denied"
    )
    service._semantic_atomic_store.revoke_structured_submission_grant(
        grant_kind="fact",
        grant_id=authority.fact_grant.grant_id,
        writer_binding=service._provider_ingestion._current_writer_binding(),
    )
    denied = service.retrieve_context(request, opaque_host_ingress=handle)
    assert denied.status.value == "denied" and not denied.optional_items


def prove_finite_read_scope() -> None:
    now = datetime.now(UTC)
    authority = InProcessScopedReadAuthority(now_provider=lambda: now)
    fact = CanonicalMemoryRecord(
        memory_id="decision:approved",
        domain=MemoryDomain.SEMANTIC,
        status=CommitStatus.COMMITTED,
        text="approved decision",
        task_id="shared-task",
        session_id="earlier-chat",
        agent_id="configured-agent",
        user_id="owner",
    )
    handle = authority.provision(
        host_task_id="shared-task",
        host_state_id="fresh-chat",
        expires_at=now + timedelta(seconds=30),
        rows=(
            ScopedNamespaceGrantRow(
                domain=fact.domain,
                task_id=fact.task_id,
                session_id=fact.session_id,
                agent_id=fact.agent_id,
                user_id=fact.user_id,
                allowed_record_ids=frozenset({fact.memory_id}),
            ),
        ),
    )
    grant = authority.resolve(handle, task_id="shared-task", state_id="fresh-chat")
    assert grant is not None
    assert record_is_in_scoped_read_grant(fact, grant)
    for update in (
        {"domain": MemoryDomain.TRANSCRIPT},
        {"memory_id": "decision:undelegated"},
        {"task_id": "another-task"},
        {"session_id": None},
        {"user_id": "another-user"},
        {"agent_id": "another-agent"},
        {"status": CommitStatus.CANDIDATE},
        {"visibility": MemoryRecordVisibility.INTERNAL_CONTROL},
    ):
        assert not record_is_in_scoped_read_grant(fact.model_copy(update=update), grant)
    assert (
        authority.resolve(handle, task_id="shared-task", state_id="wrong-recipient")
        is None
    )
    authority.revoke(handle)
    assert authority.authorize_release(grant) is None
    print(
        "scoped matcher: exact fresh recipient resolves one allowed committed semantic record only"
    )


if __name__ == "__main__":
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(
        payloads=release.payloads, enabled=True
    )
    prove_scope("pi", profile)
    prove_scope("openclaw", profile)
    prove_prospective_metadata("pi", profile)
    prove_prospective_metadata("openclaw", profile)
    prove_finite_read_scope()
