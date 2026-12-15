from __future__ import annotations

import json
from pathlib import Path

import pytest
from memorii.tools.identity_hygiene import scan_repository, scan_vineyard_report_identity

REPO_ROOT = Path(__file__).parents[4]
_COORDINATE_CASES = (
    ("M1", "M1Owner", "m1-owner", "m1_owner"),
    ("M2", "M2Owner", "m2-owner", "m2_owner"),
    ("M3", "M3Owner", "m3-owner", "m3_owner"),
    ("C2", "ScenarioC2Owner", "scenario-c2-owner", "scenario_c2_owner"),
    ("R22", "R22Owner", "r22-owner", "r22_owner"),
    ("SIA-R22", "SIA_R22_OWNER", "sia-r22-owner", "sia_r22_owner"),
)
# Node IDs are durable test-selection surfaces, so the corpus spellings get
# behavioral labels; the coordinate values themselves stay inside the corpus
# data where the rejection proof needs them.
_COORDINATE_CASE_IDS = (
    "milestone-numeral-first",
    "milestone-numeral-second",
    "milestone-numeral-third",
    "scenario-numeral-code",
    "requirement-numeral-bare",
    "requirement-numeral-prefixed",
)
_MUTATION_SURFACES = (
    "production_identifier",
    "test_identifier",
    "identity_fstring",
    "import_path",
    "imported_symbol",
    "import_alias",
    "runtime_diagnostic",
    "diagnostic_keyword",
    "assertion_diagnostic",
    "design_generator",
    "nested_repository_path",
    "structured_fixture",
    "bare_python_id",
    "bare_json_id",
    "bare_yaml_id",
    "yaml_config",
    "workflow_step_name",
    "workflow_job_key",
)


def _root(tmp_path: Path) -> tuple[Path, Path]:
    for relative in (
        "memorii/memorii",
        "memorii/tests",
        "docs/design",
        ".github/workflows",
        ".agents",
    ):
        (tmp_path / relative).mkdir(parents=True, exist_ok=True)
    allowlist = tmp_path / ".agents/identity_hygiene_allowlist.json"
    allowlist.write_text('{"exceptions":[],"version":1}\n', encoding="utf-8")
    return tmp_path, allowlist


def _write_mutation(
    root: Path,
    *,
    surface: str,
    identifier: str,
    value: str,
    module: str,
) -> str:
    if surface == "production_identifier":
        relative, content = "memorii/memorii/example.py", f"class {identifier}:\n    pass\n"
    elif surface == "test_identifier":
        relative, content = "memorii/tests/test_example.py", f"def test_{module}():\n    pass\n"
    elif surface == "identity_fstring":
        relative, content = "memorii/memorii/example.py", f'SCHEMA = f"{value}-{{suffix}}"\n'
    elif surface == "import_path":
        relative, content = "memorii/memorii/example.py", f"import memorii.{module}\n"
    elif surface == "imported_symbol":
        relative, content = "memorii/memorii/example.py", f"from memorii.clean import {identifier}\n"
    elif surface == "import_alias":
        relative, content = "memorii/memorii/example.py", f"import memorii.clean as {identifier}\n"
    elif surface == "runtime_diagnostic":
        relative, content = "memorii/memorii/example.py", f'raise ValueError("failed {value}")\n'
    elif surface == "diagnostic_keyword":
        relative, content = "memorii/memorii/example.py", f'logger.error(message="failed {value}")\n'
    elif surface == "assertion_diagnostic":
        relative, content = "memorii/memorii/example.py", f'assert ready, "failed {value}"\n'
    elif surface == "design_generator":
        relative, content = "docs/design/generate_example.py", f"class {identifier}:\n    pass\n"
    elif surface == "nested_repository_path":
        relative, content = f"memorii/tests/{value}/test_behavior.py", "pass\n"
    elif surface == "structured_fixture":
        relative, content = "memorii/tests/example.json", json.dumps({"release_id": value})
    elif surface == "bare_python_id":
        relative, content = "docs/design/generate_example.py", f'id = "{value}"\n'
    elif surface == "bare_json_id":
        relative, content = "docs/design/generated.json", json.dumps({"id": value})
    elif surface == "bare_yaml_id":
        relative, content = "docs/design/generated.yaml", f"id: {value}\n"
    elif surface == "yaml_config":
        relative, content = "memorii/tests/example.yaml", f"owner_id: {value}\n"
    elif surface == "workflow_step_name":
        relative = ".github/workflows/check.yml"
        content = f"jobs:\n  check:\n    steps:\n      - name: Verify {value}\n        run: true\n"
    elif surface == "workflow_job_key":
        relative, content = ".github/workflows/check.yml", f"jobs:\n  {value}:\n    runs-on: ubuntu-latest\n"
    else:  # pragma: no cover - the fixed matrix owns this closed set
        raise AssertionError(f"unknown surface: {surface}")
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return relative


def _write_allowlist(path: Path, entries: list[dict[str, str]]) -> None:
    path.write_text(
        json.dumps({"exceptions": entries, "version": 1}, separators=(",", ":"), sort_keys=True),
        encoding="utf-8",
    )


def test_repository_identity_hygiene_is_clean() -> None:
    assert scan_repository(
        REPO_ROOT,
        allowlist_path=REPO_ROOT / ".agents/identity_hygiene_allowlist.json",
    ) == ()


@pytest.mark.parametrize("surface", _MUTATION_SURFACES)
@pytest.mark.parametrize(
    ("coordinate", "identifier", "value", "module"),
    _COORDINATE_CASES,
    ids=_COORDINATE_CASE_IDS,
)
def test_fixed_coordinate_corpus_is_rejected_on_every_owned_surface(
    tmp_path: Path,
    surface: str,
    coordinate: str,
    identifier: str,
    value: str,
    module: str,
) -> None:
    del coordinate
    root, allowlist = _root(tmp_path)
    relative = _write_mutation(
        root,
        surface=surface,
        identifier=identifier,
        value=value,
        module=module,
    )

    violations = scan_repository(root, allowlist_path=allowlist)

    assert violations, f"{surface} accepted {identifier!r}/{value!r}"
    assert all(item.path == relative for item in violations)
    assert all("planning/evidence coordinate" in item.reason for item in violations)


def test_static_concatenation_cannot_hide_a_planning_coordinate(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    (root / "memorii/memorii/example.py").write_text(
        'SCHEMA = "memorii." + "m3." + "contract.v1"\n', encoding="utf-8"
    )

    violations = scan_repository(root, allowlist_path=allowlist)

    assert len(violations) == 1
    assert violations[0].value == "memorii.m3.contract.v1"


@pytest.mark.parametrize(
    "content",
    [
        'stage = "m3"\nSCHEMA = f"memorii.{stage}.contract.v1"\n',
        'from enum import StrEnum\nclass ContractKind(StrEnum):\n    CURRENT = "m3"\n',
        'message = "M3"\nraise DomainFailure(message)\n',
    ],
    ids=("interpolated-stage", "enum-member-value", "variable-bound-message"),
)
def test_alias_enum_and_custom_raise_cannot_hide_a_planning_coordinate(
    tmp_path: Path, content: str
) -> None:
    root, allowlist = _root(tmp_path)
    (root / "memorii/memorii/example.py").write_text(content, encoding="utf-8")

    violations = scan_repository(root, allowlist_path=allowlist)

    assert violations
    assert any("planning/evidence coordinate" in item.reason for item in violations)


@pytest.mark.parametrize(
    ("relative", "content"),
    [
        ("docs/design/generate_example.py", 'document = {"milestone": 2}\n'),
        ("docs/design/generated.json", '{"milestone":2}\n'),
        ("docs/design/generated.yaml", "milestone: 2\n"),
        ("docs/design/generate_example.py", 'document = {"phase": 2}\n'),
        ("docs/design/generated.json", '{"phase":2}\n'),
        ("docs/design/generated.yaml", "phase: 2\n"),
        ("docs/design/generate_example.py", 'document = {"review_round": 3}\n'),
        ("docs/design/generated.json", '{"review_round":3}\n'),
        ("docs/design/generated.yaml", "review_round: 3\n"),
        (
            "docs/design/generate_example.py",
            'milestone_number = 2\ndocument = {"milestone": milestone_number}\n',
        ),
        (
            "docs/design/generate_example.py",
            'phase_number = 2\ndocument = {"phase": phase_number}\n',
        ),
        (
            "docs/design/generate_example.py",
            'round_number = 3\ndocument = {"review_round": round_number}\n',
        ),
    ],
)
def test_numeric_planning_field_is_rejected(
    tmp_path: Path, relative: str, content: str
) -> None:
    root, allowlist = _root(tmp_path)
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

    violations = scan_repository(root, allowlist_path=allowlist)

    assert len(violations) == 1
    assert violations[0].path == relative
    assert "planning/evidence coordinate" in violations[0].reason


def test_behavioral_protocol_and_algorithm_names_pass(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    (root / "memorii/memorii/example.py").write_text(
        "from enum import StrEnum\n\n"
        "class DeliveryCoordinate:\n"
        "    pass\n\n"
        "class BM25Scorer:\n"
        "    pass\n\n"
        "class ExecutionNodeType(StrEnum):\n"
        '    MILESTONE = "MILESTONE"\n\n'
        'SCHEMA = "memorii.semantic-ingestion.contract-envelope.v1"\n',
        encoding="utf-8",
    )
    (root / "memorii/tests/example.json").write_text(
        json.dumps(
            {
                "format": "memorii.provider-envelope-capture.v4",
                "id": "external-source-123",
            }
        ),
        encoding="utf-8",
    )
    (root / ".github/workflows/check.yml").write_text(
        "jobs:\n  bm25-contracts:\n    name: Verify contract envelope v1\n",
        encoding="utf-8",
    )

    assert scan_repository(root, allowlist_path=allowlist) == ()


@pytest.mark.parametrize("coordinate,identifier,filename,module", _COORDINATE_CASES, ids=_COORDINATE_CASE_IDS)
def test_vineyard_python_rejects_planning_names_and_protocol_fields(
    tmp_path: Path, coordinate: str, identifier: str, filename: str, module: str,
) -> None:
    root, allowlist = _root(tmp_path)
    eval_root = root / "evals/source_extraction"
    worlds = eval_root / "belief_worlds"
    worlds.mkdir(parents=True)
    source = eval_root / "run_belief_world_evals.py"
    source.write_text(
        "from typing import Literal\n"
        "class ReportRow:\n"
        f"    expected_kind: Literal[{coordinate!r}]\n"
        f"    status: Literal[{coordinate!r}]\n"
        f"    section: Literal[{coordinate!r}]\n"
        f"normalized = {coordinate!r}\n"
        "payload = {normalized: 'evidence', 'reason': normalized, 'quote': normalized, "
        "'earliest_evidenced_stage': normalized, 'key': ('subject', normalized)}\n"
        f"build_report(schema_version={coordinate!r}, role={coordinate!r})\n"
        f"bind_row(requires=({coordinate!r},))\n"
        f"assert payload['predicate'] != {coordinate!r}\n"
        f"assert payload.get('proof') != {coordinate!r}\n",
        encoding="utf-8",
    )
    direct_paths = [
        worlds / name
        for name in ("producer.py", "replay.py", "replay_context.py", "vineyard.py", "incident_scoring.py",
                     "relationship_comparison.py", "guidance_comparison.py", "experiment_comparison.py",
                     "candidate_inputs.py", "candidate_replay.py", "extraction_coverage.py", "admission_audit.py",
                     "contextual_extraction.py", "type_comparison.py", "type_catalogue.py", "type_history.py",
                     "situation_comparison.py", "offline_comparison.py", "offline_schema.py",
                     "offline_evidence.py", "offline_alignment.py", "diagnostic_archive.py",
                     "diagnostic_history.py", "diagnostic_inputs.py", "diagnostic_requests.py",
                     "diagnostic_runner.py", "syntax_annotations.py", "syntax_comparison.py",
                     "model_comparison.py", "extraction_openrouter.py", "population_trial.py", "population_graph.py",
                     "population_evidence.py", "population_replay.py", "population_binding.py", "population_pair.py",
                     "population_verification.py", "population_semantics.py", "population_diagnostics.py",
                     "relationship_completion.py", "completion_comparison.py",
                     "object_comparison.py", "object_population.py", "object_archive.py", "object_trial.py")
    ] + [
        eval_root / name for name in (
            "test_incident_scoring.py", "test_source_statement_evidence.py", "test_guidance_comparison.py",
            "test_guidance_dispatch.py", "test_relationship_guidance.py", "test_relationship_prompts.py",
            "test_experiment_candidates.py", "test_experiment_dispatch.py", "test_experiment_comparison.py",
            "test_candidate_replay.py", "test_pair_dispatch.py", "test_pair_comparison.py",
            "test_extraction_coverage.py", "test_admission_audit.py", "test_contextual_extraction.py",
            "test_semantic_typing.py", "test_type_comparison.py", "test_type_catalogue.py", "test_type_history.py",
            "test_situation_comparison.py",
            "test_offline_comparison.py",
            "test_direct_diagnostics.py",
            "test_syntax_comparison.py",
            "test_model_comparison.py",
            "test_schema_population.py",
            "test_population_evidence.py",
            "test_population_replay.py",
            "test_population_binding.py",
            "test_population_pair.py",
            "test_population_verification.py",
            "test_population_semantics.py",
            "test_relationship_completion.py",
            "test_mention_grouping.py",
            "test_object_population.py",
        )
    ]
    for path in direct_paths:
        path.write_text(f"def {identifier}():\n    pass\n", encoding="utf-8")
    evidence_contract = root / "memorii/memorii/core/semantic_ingestion/belief_entity_contracts.py"
    evidence_contract.parent.mkdir(parents=True)
    evidence_contract.write_text(
        "from typing import Literal\n"
        f"SourceStatementKind = Literal['release_status', {coordinate!r}]\n"
        f"SourceEvidenceRoleName = Literal['booking_key', {coordinate!r}]\n"
        f"SourceSpeechAct = Literal['denied', {coordinate!r}]\n",
        encoding="utf-8",
    )
    renamed = worlds / f"vineyard_{filename}.py"
    renamed.touch()
    outside = eval_root / "run_other_experiment.py"
    outside.write_text(f"def {module}():\n    pass\n", encoding="utf-8")
    findings = scan_repository(root, allowlist_path=allowlist)

    assert {item.path for item in findings} == {
        path.relative_to(root).as_posix() for path in [source, *direct_paths, renamed, evidence_contract]
    }
    runner_findings = [item for item in findings if item.path == source.relative_to(root).as_posix()]
    assert {item.value for item in runner_findings} == {coordinate}
    assert {item.location.split(":")[2] for item in runner_findings if item.location.startswith("python:field:")} == {
        "expected_kind", "status", "section", "reason", "earliest_evidenced_stage", "schema_version", "role",
        "requires", "predicate", "proof",
    }
    assert sum(item.location.startswith("python:identifier:") for item in runner_findings) == 1
    contract_findings = [item for item in findings if item.path == evidence_contract.relative_to(root).as_posix()]
    assert {item.value for item in contract_findings} == {coordinate}
    assert {item.location.split(":")[2] for item in contract_findings} == {
        "SourceStatementKind", "SourceEvidenceRoleName", "SourceSpeechAct",
    }
    assert [(item.location, item.value) for item in findings if item.path == renamed.relative_to(root).as_posix()] == [
        ("path", renamed.relative_to(root).as_posix()),
    ]


@pytest.mark.parametrize("coordinate", [case[0] for case in _COORDINATE_CASES], ids=_COORDINATE_CASE_IDS)
def test_vineyard_expectations_check_maps_and_typed_roles(tmp_path: Path, coordinate: str) -> None:
    root, allowlist = _root(tmp_path)
    path = root / "evals/source_extraction/belief_worlds/world_drafts/vineyard_graph_expectations.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({
            "schema_version": coordinate,
            "evidence": {
                coordinate: {"kind": "signed_release"},
                "release_condition": {
                    "kind": coordinate,
                    "actor": coordinate,
                    "source": coordinate,
                    "modality": coordinate,
                    "quotes": [coordinate],
                    "roles": {
                        coordinate: "label",
                        "literal": coordinate,
                        "authority_label": coordinate,
                        "booking_key": coordinate,
                        "asset_key": coordinate,
                        "card_key": coordinate,
                        "polarity": coordinate,
                    },
                },
            },
            "booking_issuer_namespace": coordinate,
            "question_source": coordinate,
            "signed_source": coordinate,
            "forward": {"origin": coordinate, "delivery": coordinate, "wrapper": coordinate},
            "release": {"booking_key": coordinate, "card_key": coordinate, "booked_party": coordinate},
            "retained_entities": [coordinate],
            "retained_facts": [["E-42", coordinate]],
            "release_effects": [coordinate],
            "graph_effects": [coordinate],
            "deferred_unknown_subjects": [coordinate],
            "row_evidence": [{
                "section": coordinate, "key": [coordinate, f"human predicate {coordinate}"], "requires": [coordinate],
            }],
        }),
        encoding="utf-8",
    )
    findings = scan_repository(root, allowlist_path=allowlist)

    assert {item.value for item in findings} == {coordinate}
    assert {item.path for item in findings} == {path.relative_to(root).as_posix()}
    assert {item.location for item in findings} == {
        f"structured-key:$.evidence.{coordinate}",
        f"structured-key:$.evidence.release_condition.roles.{coordinate}",
        *(f"structured:$.evidence.release_condition.{field}" for field in ("kind", "actor", "source", "modality")),
        *(
            f"structured:$.evidence.release_condition.roles.{field}"
            for field in ("authority_label", "booking_key", "asset_key", "card_key", "polarity")
        ),
        "structured:$.schema_version",
        "structured:$.booking_issuer_namespace",
        "structured:$.question_source",
        "structured:$.signed_source",
        "structured:$.forward.origin",
        "structured:$.forward.delivery",
        "structured:$.release.booking_key",
        "structured:$.release.card_key",
        "structured:$.retained_entities[0]",
        "structured:$.retained_facts[0][1]",
        "structured:$.release_effects[0]",
        "structured:$.graph_effects[0]",
        "structured:$.deferred_unknown_subjects[0]",
        "structured:$.row_evidence[0].section",
        "structured:$.row_evidence[0].requires[0]",
    }


@pytest.mark.parametrize("coordinate", [case[0] for case in _COORDINATE_CASES], ids=_COORDINATE_CASE_IDS)
def test_vineyard_serialized_report_checks_protocol_fields(coordinate: str) -> None:
    report = {
        "report_version": coordinate,
        "world": "vineyard",
        "opening": {
            "evidence": [{
                "interpretation": coordinate,
                "statement": {"kind": coordinate, "proof": coordinate, "literal": coordinate},
                "spans": [{"quote": coordinate}],
            }],
            "graph": {"propositions": [{"predicate": coordinate, "reason": coordinate}]},
        },
        "construction": {
            "evidence": {coordinate: {"status": coordinate}},
            "opening": {"facts": {"rows": [{
                "support": coordinate, "representation": coordinate, "earliest_evidenced_stage": coordinate,
                "section": coordinate, "requires": [coordinate], "key": ["B-23", coordinate],
                "terminal_reason": coordinate, "verdict": coordinate, "view": coordinate,
            }]}},
        },
    }
    findings = scan_vineyard_report_identity(json.loads(json.dumps(report)))

    assert {item.value for item in findings} == {coordinate}
    assert {item.location for item in findings} == {
        "structured:$.report_version",
        "structured:$.opening.evidence[0].interpretation",
        "structured:$.opening.evidence[0].statement.kind",
        "structured:$.opening.evidence[0].statement.proof",
        "structured:$.opening.graph.propositions[0].predicate",
        "structured:$.opening.graph.propositions[0].reason",
        f"structured-key:$.construction.evidence.{coordinate}",
        f"structured:$.construction.evidence.{coordinate}.status",
        "structured:$.construction.opening.facts.rows[0].requires[0]",
        *(
            f"structured:$.construction.opening.facts.rows[0].{field}"
            for field in (
                "support", "representation", "earliest_evidenced_stage", "section", "terminal_reason", "verdict", "view",
            )
        ),
    }


@pytest.mark.parametrize("coordinate", [case[0] for case in _COORDINATE_CASES], ids=_COORDINATE_CASE_IDS)
def test_reconstruction_identities_distinguish_proof_roles_from_open_text(tmp_path: Path, coordinate: str) -> None:
    root, allowlist = _root(tmp_path)
    fixture = root / "evals/source_extraction/belief_worlds/world_drafts/vineyard_reconstruction_expectations.json"
    fixture.parent.mkdir(parents=True)
    fixture.write_text(json.dumps({
        "schema_version": 1,
        "rows": [{"family": coordinate, "components": [{"kind": coordinate, "literal": coordinate}]}],
    }), encoding="utf-8")
    findings = scan_repository(root, allowlist_path=allowlist)
    assert {item.location for item in findings} == {
        "structured:$.rows[0].family", "structured:$.rows[0].components[0].kind",
    }

    report = {
        "report_version": 2,
        "reconstruction": {"schema_version": 1, "rows": [{"strict_verdict": coordinate}]},
        "opening": {"evidence": [{
            "business_statement": {"kind": coordinate, "roles": [{"role": coordinate, "span": {"quote": coordinate}}]},
        }]},
    }
    assert {item.location for item in scan_vineyard_report_identity(report)} == {
        "structured:$.reconstruction.rows[0].strict_verdict",
        "structured:$.opening.evidence[0].business_statement.kind",
        "structured:$.opening.evidence[0].business_statement.roles[0].role",
    }


def test_vineyard_identity_retains_business_keys_versions_and_open_text(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    relative = Path("evals/source_extraction/belief_worlds/world_drafts/vineyard_graph_expectations.json")
    fixture = root / relative
    fixture.parent.mkdir(parents=True)
    fixture.write_bytes((REPO_ROOT / relative).read_bytes())
    report = {
        "report_version": 2,
        "schema": "memorii.vineyard-report.v2",
        "card_key": "JC-411",
        "booking_key": "B-23",
        "name": "BM25",
        "reason": "exact_source_verified",
        "literal": "A customer cited the M1 project label.",
        "spans": [{"quote": "A pasted SIA-R22 comment."}],
    }
    # The selected supplement is protocol. Other authored inputs are open data.
    fixture.with_name("vineyard_equipment_depot.json").write_text(
        json.dumps({"kind": _COORDINATE_CASES[0][0]}), encoding="utf-8",
    )

    assert scan_repository(root, allowlist_path=allowlist) == ()
    assert scan_vineyard_report_identity(report) == ()


def test_catalog_read_protocol_identities_reject_planning_coordinates(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    declaration = root / "memorii/memorii/core/semantic_ingestion/catalog_inspection.py"
    relative_declaration = declaration.relative_to(root).as_posix()
    contract = (REPO_ROOT / relative_declaration).read_text(encoding="utf-8")
    declaration.parent.mkdir(parents=True)
    caller = root / "memorii/tests/test_catalog_read.py"
    fixtures = root / "memorii/tests/fixtures/semantic_ingestion"
    fixtures.mkdir(parents=True)
    for coordinate, _, _, _ in _COORDINATE_CASES:
        mutant = contract
        for original, replacement in (
            ('kind: Literal["name"]', f"kind: Literal[{coordinate!r}]"),
            ('value_type: Literal["LocalDate",', f"value_type: Literal[{coordinate!r},"),
            ('MATCHED = "matched"', f"MATCHED = {coordinate!r}"),
            ('FORWARD_ONLY = "forward_only"', f"FORWARD_ONLY = {coordinate!r}"),
            ('CURRENT = "current"', f"CURRENT = {coordinate!r}"),
        ):
            assert mutant.count(original) == 1
            mutant = mutant.replace(original, replacement)
        declaration.write_text(
            mutant + f"\n_LiteralEndpoint(value_type={coordinate!r})\n",
            encoding="utf-8",
        )
        descriptor = {
            "read_direction": coordinate,
            "read_form": coordinate,
            "object_endpoint": {"kind": "literal", "value_type": coordinate},
        }
        response = {"status": coordinate, "relations": [descriptor]}
        caller.write_text(
            "from memorii.core.semantic_ingestion.catalog_inspection import (\n"
            "    CatalogRelationDescriptor, CatalogRelationInspectionRequest,\n"
            "    CatalogRelationInspectionResponse as InspectionResult, StructuredRecallDiagnosisResponse,\n"
            ")\n"
            f"CatalogRelationInspectionRequest({{'kind': {coordinate!r}, 'name': 'bill due date'}})\n"
            f"CatalogRelationDescriptor(read_form={coordinate!r}, read_direction={coordinate!r})\n"
            f"InspectionResult.model_validate({response!r})\n"
            f"StructuredRecallDiagnosisResponse(root={{'status': {coordinate!r}}})\n"
            f"assert host.inspect_catalog_relation(request).model_dump() == {response!r}\n"
            f"assert host.diagnose_structured_recall(request).status == {coordinate!r}\n",
            encoding="utf-8",
        )
        fixture = fixtures / "catalog_relation_inspection_response.json"
        fixture.write_text(json.dumps(response), encoding="utf-8")
        status_fixture = fixtures / "structured_recall_diagnosis_response.yaml"
        status_fixture.write_text(f"status: {coordinate}\n", encoding="utf-8")

        by_path: dict[str, list[str]] = {
            path.relative_to(root).as_posix(): [] for path in (declaration, caller, fixture, status_fixture)
        }
        for violation in scan_repository(root, allowlist_path=allowlist):
            assert violation.value == coordinate
            by_path[violation.path].append(violation.location)

        assert [line.split(":")[2] for line in by_path[relative_declaration]] == [
            "CURRENT", "FORWARD_ONLY", "MATCHED", "kind", "value_type", "value_type"
        ]
        caller_fields = [line.split(":")[2] for line in by_path[caller.relative_to(root).as_posix()]]
        assert sorted(caller_fields) == sorted(
            ["kind", "status", "status", "status", "status"]
            + ["read_direction", "read_form"] * 3
            + ["value_type"] * 2
        )
        assert set(by_path[fixture.relative_to(root).as_posix()]) == {
            "structured:$.status",
            "structured:$.relations[0].read_direction",
            "structured:$.relations[0].read_form",
            "structured:$.relations[0].object_endpoint.value_type",
        }
        assert by_path[status_fixture.relative_to(root).as_posix()] == ["structured:$.status"]


def test_catalog_read_lookup_and_opaque_id_data_are_allowed(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    fixtures = root / "memorii/tests/fixtures/semantic_ingestion"
    fixtures.mkdir(parents=True)
    caller = root / "memorii/tests/test_catalog_read.py"
    for coordinate, _, _, _ in _COORDINATE_CASES:
        lookup = {"kind": "name", "name": coordinate}
        recall = {"kind": "exact", "predicate_id": "obligation_due_on", "subject_entity_id": coordinate}
        descriptor = {
            "read_direction": "forward_only",
            "read_form": "current",
            "definition": coordinate,
            "object_endpoint": {"kind": "literal", "value_type": "LocalDate"},
        }
        caller.write_text(
            "from memorii.core.semantic_ingestion import catalog_inspection as catalog\n"
            f"catalog.CatalogRelationInspectionRequest.model_validate({lookup!r})\n"
            f"catalog.StructuredRecallDiagnosisRequest.model_validate({recall!r})\n"
            f"host.inspect_catalog_relation({lookup!r})\n"
            f"host.diagnose_structured_recall(request={recall!r})\n"
            f"catalog.CatalogRelationDescriptor.model_validate({descriptor!r})\n"
            f"payload = {{'status': {coordinate!r}, 'read_form': {coordinate!r}, 'value_type': {coordinate!r}}}\n",
            encoding="utf-8",
        )
        (fixtures / "catalog_relation_inspection_request.yaml").write_text(
            f"kind: name\nname: {coordinate}\n", encoding="utf-8"
        )
        (fixtures / "structured_recall_diagnosis_request.json").write_text(
            json.dumps(recall), encoding="utf-8"
        )
        (fixtures / "catalog_relation_descriptor.json").write_text(json.dumps(descriptor), encoding="utf-8")

        assert scan_repository(root, allowlist_path=allowlist) == ()


def test_retired_requirement_coordinates_are_rejected_in_durable_markdown_identities(
    tmp_path: Path,
) -> None:
    root, allowlist = _root(tmp_path)
    (root / "docs/design/identity_examples.md").write_text(
        "\n".join(
            (
                "| retired | replacement |",
                "| --- | --- |",
                "| `semantic-ingestion-r03` | `current-contract` |",
                "| `semantic-ingestion-r13` | `current-contract` |",
                "| `pytest-sia-r03-v1` | `current-test` |",
                "| `pytest-sia-r13-v1` | `current-test` |",
                "| `bm25-contract-v1` | `current-algorithm` |",
                "| `memorii.semantic-ingestion.contract-envelope.v1` | `current-protocol` |",
            )
        )
        + "\n",
        encoding="utf-8",
    )

    violations = scan_repository(root, allowlist_path=allowlist)

    assert {item.value for item in violations} == {
        "semantic-ingestion-r03",
        "semantic-ingestion-r13",
        "pytest-sia-r03-v1",
        "pytest-sia-r13-v1",
    }
    assert all("durable Markdown identity" in item.reason for item in violations)


def test_positive_compatibility_identity_is_backed_by_a_real_retained_fixture() -> None:
    manifest_path = (
        REPO_ROOT
        / "memorii/tests/fixtures/semantic_ingestion/provider_compatibility/capture_manifest.json"
    )
    proof_test = REPO_ROOT / "memorii/tests/unit/core/semantic_ingestion/test_provider_compatibility.py"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["format"] == "memorii.provider-envelope-capture.v4"
    assert proof_test.is_file()
    assert 'manifest["format"] == "memorii.provider-envelope-capture.v4"' in proof_test.read_text(
        encoding="utf-8"
    )


def test_requirement_coordinate_is_allowed_only_in_exact_registry_metadata(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    requirement = "SIA-" + "R22"
    registry = root / "docs/design/semantic_ingestion/traceability_registry/registry-v1.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(
        json.dumps(
            {
                "heading_defaults": [{"require" + "ments": [requirement]}],
                "requirement_bindings": [{"requirement_" + "id": requirement}],
                "structural_rules": [{"selector_" + "values": [requirement]}],
                "test_evidence_groups": [
                    {"selected_tests": [{"test_" + "id": "SIA-T-" + "R22-ACCEPTANCE"}]}
                ],
            }
        ),
        encoding="utf-8",
    )
    assert scan_repository(root, allowlist_path=allowlist) == ()

    registry.write_text(json.dumps({"fixture_" + "id": requirement}), encoding="utf-8")
    violations = scan_repository(root, allowlist_path=allowlist)
    assert len(violations) == 1
    assert violations[0].value == requirement


def test_graph_selector_requirements_are_allowed_only_in_exact_traceability_field(
    tmp_path: Path,
) -> None:
    root, allowlist = _root(tmp_path)
    manifest = root / "memorii/tests/ci/bootstrap-graph-transaction-boundary.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    requirement = "GTC-" + "R19"
    manifest.write_text(
        json.dumps({"rows": [{"requirement_" + "ids": [requirement]}]}),
        encoding="utf-8",
    )
    assert scan_repository(root, allowlist_path=allowlist) == ()

    manifest.write_text(
        json.dumps({"rows": [{"node_" + "id": requirement}]}),
        encoding="utf-8",
    )
    violations = scan_repository(root, allowlist_path=allowlist)
    assert len(violations) == 1
    assert violations[0].value == requirement


def test_python_traceability_exception_requires_exact_registry_proof(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    registry = root / "docs/design/semantic_ingestion/traceability_registry/registry-v1.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    source = root / "memorii/tests/test_traceability.py"
    source.write_text(
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        'UnitRequirementMapping(requirement_id="SIA-'
        + 'R22")\n',
        encoding="utf-8",
    )
    violation = scan_repository(root, allowlist_path=allowlist)[0]
    entry = {
        "classification": "typed_traceability_metadata",
        "location": violation.location,
        "path": violation.path,
        "proof": "docs/design/semantic_ingestion/traceability_registry/registry-v1.json",
        "rationale": "The value populates an exact typed requirement-binding field.",
        "value": violation.value,
    }
    _write_allowlist(allowlist, [entry])
    for invalid_proof in (
        {},
        {"fixture_" + "id": "SIA-" + "R22"},
        {"requirement_bindings": [{"requirement_" + "id": "SIA-" + "R21"}]},
    ):
        registry.write_text(json.dumps(invalid_proof), encoding="utf-8")
        with pytest.raises(ValueError, match="does not bind the exact permitted field and value"):
            scan_repository(root, allowlist_path=allowlist)

    registry.write_text(
        json.dumps({"requirement_bindings": [{"requirement_" + "id": "SIA-" + "R22"}]}),
        encoding="utf-8",
    )
    assert scan_repository(root, allowlist_path=allowlist) == ()

    entry["proof"] = "docs/design/missing-registry.json"
    _write_allowlist(allowlist, [entry])
    with pytest.raises(ValueError, match="existing repository artifact"):
        scan_repository(root, allowlist_path=allowlist)


@pytest.mark.parametrize(
    "source_text",
    [
        'requirement_id = "SIA-' + 'R22"\n',
        'helper(requirement_id="SIA-' + 'R22")\n',
        'def fake_mapping(*, requirement_id: str):\n    return requirement_id\n\n'
        'fake_mapping(requirement_id="SIA-' + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "def UnitRequirementMapping(*, requirement_id: str):\n    return requirement_id\n\n"
        'UnitRequirementMapping(requirement_id="SIA-' + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "UnitRequirementMapping = lambda **values: values\n"
        'UnitRequirementMapping(requirement_id="SIA-' + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "def wrapper(UnitRequirementMapping):\n"
        '    return UnitRequirementMapping(requirement_id="SIA-'
        + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "def wrapper():\n"
        "    from fake_module import UnitRequirementMapping\n"
        '    return UnitRequirementMapping(requirement_id="SIA-'
        + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "def wrapper():\n"
        "    import fake_module as UnitRequirementMapping\n"
        '    return UnitRequirementMapping(requirement_id="SIA-'
        + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "def wrapper():\n"
        "    from fake_module import *\n"
        '    return UnitRequirementMapping(requirement_id="SIA-'
        + 'R22")\n',
        "import memorii.tools.semantic_ingestion_traceability as trace\n"
        "trace.UnitRequirementMapping = lambda **values: values\n"
        'trace.UnitRequirementMapping(requirement_id="SIA-' + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        'globals()["UnitRequirementMapping"] = lambda **values: values\n'
        'UnitRequirementMapping(requirement_id="SIA-' + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "match object():\n"
        "    case UnitRequirementMapping:\n"
        "        pass\n"
        'UnitRequirementMapping(requirement_id="SIA-' + 'R22")\n',
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        "import builtins\n"
        'builtins.globals()["UnitRequirementMapping"] = lambda **values: values\n'
        'UnitRequirementMapping(requirement_id="SIA-' + 'R22")\n',
    ],
    ids=(
        "plain-assignment",
        "unqualified-helper",
        "local-mapping-def",
        "constructor-shadow-def",
        "constructor-lambda-rebind",
        "parameter-shadow",
        "nested-import-binding",
        "import-alias-shadow",
        "star-import-shadow",
        "module-attribute-rebind",
        "globals-item-rebind",
        "match-capture-shadow",
        "builtins-globals-item-rebind",
    ),
)
def test_traceability_exception_requires_a_typed_keyword_call(
    tmp_path: Path, source_text: str
) -> None:
    root, allowlist = _root(tmp_path)
    registry = root / "docs/design/semantic_ingestion/traceability_registry/registry-v1.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(
        json.dumps({"requirement_bindings": [{"requirement_" + "id": "SIA-" + "R22"}]}),
        encoding="utf-8",
    )
    source = root / "memorii/tests/test_traceability.py"
    source.write_text(source_text, encoding="utf-8")
    violation = scan_repository(root, allowlist_path=allowlist)[0]
    _write_allowlist(
        allowlist,
        [
            {
                "classification": "typed_traceability_metadata",
                "location": violation.location,
                "path": violation.path,
                "proof": "docs/design/semantic_ingestion/traceability_registry/registry-v1.json",
                "rationale": "Attempted typed traceability exception.",
                "value": violation.value,
            }
        ],
    )

    with pytest.raises(ValueError, match="not an exact typed call field"):
        scan_repository(root, allowlist_path=allowlist)


def test_traceability_exception_requires_the_exact_keyword_column(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    registry = root / "docs/design/semantic_ingestion/traceability_registry/registry-v1.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(
        json.dumps({"requirement_bindings": [{"requirement_" + "id": "SIA-" + "R22"}]}),
        encoding="utf-8",
    )
    source = root / "memorii/tests/test_traceability.py"
    source.write_text(
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        'UnitRequirementMapping(requirement_id="SIA-R22"); helper(requirement_id="SIA-R22")\n',
        encoding="utf-8",
    )
    violations = scan_repository(root, allowlist_path=allowlist)
    helper_violation = max(violations, key=lambda item: int(item.location.rsplit(":", 1)[1]))
    _write_allowlist(
        allowlist,
        [
            {
                "classification": "typed_traceability_metadata",
                "location": helper_violation.location,
                "path": helper_violation.path,
                "proof": "docs/design/semantic_ingestion/traceability_registry/registry-v1.json",
                "rationale": "Attempted same-line traceability exception.",
                "value": helper_violation.value,
            }
        ],
    )

    with pytest.raises(ValueError, match="not an exact typed call field"):
        scan_repository(root, allowlist_path=allowlist)


def test_positional_traceability_coordinate_is_rejected(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    (root / "memorii/tests/test_traceability.py").write_text(
        'binding("SIA-' + 'R22")\n', encoding="utf-8"
    )

    violations = scan_repository(root, allowlist_path=allowlist)

    assert len(violations) == 1
    assert "explicit typed field" in violations[0].reason


def test_traceability_exception_rejects_field_and_value_type_mismatch(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    registry = root / "docs/design/semantic_ingestion/traceability_registry/registry-v1.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(
        json.dumps({"requirement_bindings": [{"requirement_" + "id": "SIA-" + "R22"}]}),
        encoding="utf-8",
    )
    source = root / "memorii/tests/test_traceability.py"
    source.write_text(
        "from memorii.tools.semantic_ingestion_traceability import UnitRequirementMapping\n"
        'UnitRequirementMapping(test_id="SIA-'
        + 'R22")\n',
        encoding="utf-8",
    )
    violation = scan_repository(root, allowlist_path=allowlist)[0]
    _write_allowlist(
        allowlist,
        [
            {
                "classification": "typed_traceability_metadata",
                "location": violation.location,
                "path": violation.path,
                "proof": "docs/design/semantic_ingestion/traceability_registry/registry-v1.json",
                "rationale": "Attempted mismatched traceability exception.",
                "value": violation.value,
            }
        ],
    )

    with pytest.raises(ValueError, match="test traceability field must contain an SIA-T value"):
        scan_repository(root, allowlist_path=allowlist)


def test_shipped_compatibility_exception_is_exact_and_stale_entries_fail(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    proof = root / ".agents/compatibility_proof.json"
    proof_test = root / "memorii/tests/test_compatibility_reader.py"
    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        'def test_compatibility_reader():\n    assert read_outcome("unrelated-format-v1")\n',
        encoding="utf-8",
    )
    source = root / "memorii/memorii/example.py"
    source.write_text('SCHEMA = "memorii.' + 'm2.legacy.v1"\n', encoding="utf-8")
    violation = scan_repository(root, allowlist_path=allowlist)[0]
    _write_allowlist(
        allowlist,
        [
            {
                "classification": "shipped_migration_identity",
                "location": violation.location,
                "path": violation.path,
                "proof": ".agents/compatibility_proof.json",
                "rationale": "A shipped reader must retain this exact source format.",
                "value": violation.value,
            }
        ],
    )
    proof.write_text(
        json.dumps(
            {
                    "proof_test": "memorii/tests/test_compatibility_reader.py::test_compatibility_reader",
                    "source_" + "format": "unrelated-format-v1",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="does not contain the exact retained identity"):
        scan_repository(root, allowlist_path=allowlist)

    proof.write_text(
        json.dumps(
            {
                "proof_test": "memorii/tests/test_compatibility_reader.py",
                "source_" + "format": "memorii." + "m2.legacy.v1",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must name its exact reader or fixture test"):
        scan_repository(root, allowlist_path=allowlist)

    proof.write_text(
        json.dumps(
            {
                    "proof_test": "memorii/tests/test_compatibility_reader.py::test_compatibility_reader",
                    "source_" + "format": "memorii." + "m2.legacy.v1",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        'def test_compatibility_reader():\n'
        '    retained = "memorii.'
        + 'm2.legacy.v1"\n'
        "    assert True\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "def read(value):\n    return value\n\n"
        'def test_compatibility_reader():\n    assert read("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "import tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader as legacy_reader\n\n"
        "legacy_reader.read_outcome = lambda value: value\n\n"
        "def test_compatibility_reader():\n"
        '    assert legacy_reader.read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n"
        "import builtins\n\n"
        'builtins.globals()["read_outcome"] = lambda value: value\n\n'
        "def test_compatibility_reader():\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        "def test_compatibility_reader():\n"
        "    match object():\n"
        "        case read_outcome:\n"
        "            pass\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        'globals()["read_outcome"] = lambda value: value\n\n'
        "def test_compatibility_reader():\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        "def test_compatibility_reader():\n"
        "    from fake_module import *\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        "def test_compatibility_reader():\n"
        "    import fake_module as read_outcome\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        "def test_compatibility_reader():\n"
        "    from fake_module import read_outcome\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        "def test_compatibility_reader(read_outcome=lambda value: value):\n"
        '    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        "def read_outcome(value):\n    return value\n\n"
        'def test_compatibility_reader():\n    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="proof test does not bind"):
        scan_repository(root, allowlist_path=allowlist)

    proof_test.write_text(
        "from tests.fixtures.semantic_ingestion.provider_compatibility.legacy_reader import read_outcome\n\n"
        'def test_compatibility_reader():\n    assert read_outcome("memorii.'
        + 'm2.legacy.v1")\n',
        encoding="utf-8",
    )
    assert scan_repository(root, allowlist_path=allowlist) == ()

    source.write_text('SCHEMA = "memorii.semantic.current.v1"\n', encoding="utf-8")
    stale = scan_repository(root, allowlist_path=allowlist)
    assert len(stale) == 1
    assert stale[0].reason == "stale identity allowlist entry"


def test_legacy_exception_requires_a_named_test_with_rejection_assertion(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    source = root / "memorii/tests/test_legacy_codec.py"
    source.write_text(
        "import pytest\n\n"
        "def decode(*, schema):\n"
        "    raise ValueError(schema)\n\n"
        "def test_legacy_schema_is_rejected():\n"
        "    with pytest.raises(ValueError):\n"
        '        decode(schema="memorii.m2.legacy.v1")\n',
        encoding="utf-8",
    )
    violation = scan_repository(root, allowlist_path=allowlist)[0]
    entry = {
        "classification": "legacy_rejection_vector",
        "location": violation.location,
        "path": violation.path,
        "proof": "memorii/tests/test_legacy_codec.py::test_legacy_schema_is_rejected",
        "rationale": "The bytes exist only to prove fail-closed rejection.",
        "value": violation.value,
    }
    _write_allowlist(allowlist, [entry])
    assert scan_repository(root, allowlist_path=allowlist) == ()

    source.write_text(
        "import pytest\n\n"
        "def decode(*, schema):\n"
        "    raise ValueError(schema)\n\n"
        "def test_legacy_schema_is_rejected():\n"
        "    with pytest.raises(ValueError):\n"
        '        decode(schema="current-schema-v1")\n'
        '        schema = "memorii.m2.legacy.v1"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="exact rejecting test proof"):
        scan_repository(root, allowlist_path=allowlist)


def test_allowlist_rejects_broad_or_untyped_exceptions(tmp_path: Path) -> None:
    root, allowlist = _root(tmp_path)
    _write_allowlist(
        allowlist,
        [
            {
                "classification": "temporary_debt",
                "location": "*",
                "path": "memorii/tests/*",
                "proof": "docs/design/none.md",
                "rationale": "broad exception",
                "value": "M3",
            }
        ],
    )

    with pytest.raises(ValueError, match="invalid classification"):
        scan_repository(root, allowlist_path=allowlist)
