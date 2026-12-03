from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import (
    CurrentBootstrapV3InstalledLanes,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import (
    CurrentBootstrapV3MaterializationError,
    CurrentBootstrapV3RequestMaterializer,
)
from memorii.core.semantic_ingestion.project_assertions_profile import (
    load_project_assertions_bundle,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def _source():
    text = "Mars Venus 001 project owner is Ada."
    return build_bootstrap_freeform_prepared_source(
        source_id="source:current-v3",
        source_digest=sha256(text.encode("utf-8")).hexdigest(),
        source_text=text,
    )


def _materializer() -> CurrentBootstrapV3RequestMaterializer:
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    return CurrentBootstrapV3RequestMaterializer(resource_policy=policy)


def test_materializes_closed_current_v3_request_and_lanes() -> None:
    material = _materializer().materialize(source=_source())

    request = material.runtime_authority.proposal_requests[0]
    assert tuple(item.predicate_id for item in request.predicate_catalog.predicates) == (
        "project_deadline", "project_owner", "project_status",
    )
    assert material.linguistic_request(request, "stanza").analyzer_manifest == material.stanza_manifest
    assert material.linguistic_request(request, "spacy").analyzer_manifest == material.spacy_manifest
    assert material.predicate_request(request).predicate_event_manifest == material.predicate_manifest
    assert material.temporal_request(request).resolver_manifest == material.temporal_manifest


def test_default_catalog_materialization_composes_seed_and_corpus_predicates() -> None:
    material = _materializer().materialize(source=_source(), default_catalog=True)
    request = material.runtime_authority.proposal_requests[0]

    predicates = {item.predicate_id: item for item in request.predicate_catalog.predicates}
    assert len(predicates) == 56
    assert {"project_deadline", "project_owner", "project_status", "member_of"}.issubset(predicates)
    assert predicates["work_item_due_on"].object_literal_type == "local_date"
    assert predicates["obligation_amount"].object_literal_type == "money"


def test_learned_mentors_materialization_extends_the_complete_parent_catalog() -> None:
    material = _materializer().materialize(source=_source(), learned_mentors=True)
    predicates = {item.predicate_id: item for item in material.runtime_authority.proposal_requests[0].predicate_catalog.predicates}

    assert len(predicates) == 57
    assert {"project_deadline", "project_owner", "project_status", "reports_to", "mentors"}.issubset(predicates)
    assert predicates["mentors"].subject_value_kind == "entity"
    assert predicates["mentors"].object_value_kind == "entity"
    with pytest.raises(CurrentBootstrapV3MaterializationError, match="ambiguous"):
        _materializer().materialize(source=_source(), default_catalog=True, learned_mentors=True)


def test_job_shadowing_keeps_the_published_predicate_schema_and_complete_parent() -> None:
    materializer = _materializer()
    parent = materializer.materialize(source=_source(), default_catalog=True)
    candidate = materializer.materialize(source=_source(), learned_relation_id="job_shadows")
    parent_catalog = parent.runtime_authority.proposal_requests[0].predicate_catalog
    candidate_catalog = candidate.runtime_authority.proposal_requests[0].predicate_catalog
    assert candidate_catalog.catalog_schema_fingerprint == parent_catalog.catalog_schema_fingerprint
    additional, = set(candidate_catalog.predicates) - set(parent_catalog.predicates)
    assert additional.predicate_id == "job_shadows"
    assert additional.subject_value_kind == additional.object_value_kind == "entity"
    assert additional.supported_commitments == ("asserted",)


def test_rejects_source_without_current_bootstrap_freeform_routes() -> None:
    source = _source()
    route = source.segment_language_routes.routes[0]
    source = source.model_copy(
        update={
            "segment_language_routes": source.segment_language_routes.model_copy(
                update={"routes": ()}
            )
        }
    )

    with pytest.raises(CurrentBootstrapV3MaterializationError, match="freeform route"):
        _materializer().materialize(source=source)

    assert route.segment_id


def test_installed_lanes_bind_generated_manifests_and_reject_substitution() -> None:
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=_source())
    lanes = CurrentBootstrapV3InstalledLanes(resource_policy=policy)
    request = material.runtime_authority.proposal_requests[0]
    stanza_request = material.linguistic_request(request, "stanza")

    analysis = lanes.stanza(stanza_request)

    assert analysis.analyzer_manifest_digest == lanes.stanza_manifest.manifest_digest
    with pytest.raises(ValueError, match="substituted"):
        lanes.stanza(stanza_request.model_copy(update={"analyzer_manifest": lanes.spacy_manifest}))
