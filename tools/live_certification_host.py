"""Protected host for the installed governed certification replicate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main(configuration: object, facts: object, *, argv: list[str] | None = None) -> int:
    from observation_activation_bootstrap import (  # type: ignore[import-not-found]
        DeploymentConfiguration,
        DeploymentVerificationFacts,
        deployment_configuration_identity,
    )

    if (
        not sys.flags.isolated
        or not sys.flags.no_site
        or sys.pycache_prefix is None
        or type(configuration) is not DeploymentConfiguration
        or type(facts) is not DeploymentVerificationFacts
        or deployment_configuration_identity(configuration) != facts.configuration_identity_digest
    ):
        raise ValueError("live_certification_protected_deployment_required")
    if not argv or argv[0] != "run-replicate":
        raise ValueError("live_certification_replicate_command_required")
    build_authority = globals().get("authority")
    if not callable(build_authority):
        raise TypeError("live_certification_production_authority_required")

    parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
    parser.add_argument("--source-checkout", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--expected-wheel-sha256", required=True)
    parser.add_argument("--expected-execution-identity-sha256", required=True)
    parser.add_argument("--extraction-model", required=True)
    parser.add_argument("--extraction-model-release-sha256", required=True)
    source, replicate_argv = parser.parse_known_args(argv)

    import memorii
    from memorii.core.benchmark.governed_execution_evidence import (
        governed_execution_identity,
    )
    from memorii.core.benchmark.reproducibility import verify_live_installation_source
    from memorii.core.memory_evolution.observation_activation_configuration import (
        ObservationActivationTargetConfiguration,
        VerifiedObservationActivationTarget,
        resolve_verified_observation_activation_target,
    )
    from memorii.core.memory_evolution.observation_activation_preparation import (
        deployment_configuration_from_bootstrap,
        deployment_verification_receipt_from_bootstrap,
    )
    from memorii.core.memory_evolution.typed_value_registry_configuration import (
        verify_configured_typed_value_registry_history,
    )
    from memorii.core.semantic_ingestion.capability import (
        BuiltInLocalHostSemanticIngestionCapability,
    )
    from memorii.core.semantic_ingestion.production_authority import (
        verified_production_authority_inputs,
    )
    from memorii.tools.live_certification_policy import LiveCertificationRuntimeInputs
    from memorii.tools.live_certification_policy import main as installed_main

    measured_configuration = deployment_configuration_from_bootstrap(configuration)
    receipt = deployment_verification_receipt_from_bootstrap(facts)
    wheel = next((row for row in receipt.distributions if row.normalized_name == "memorii"), None)
    if wheel is None or wheel.wheel_sha256 != source.expected_wheel_sha256:
        raise ValueError("live_certification_configured_wheel_mismatch")
    if memorii.__file__ is None:
        raise ValueError("live_certification_installed_package_unavailable")
    installation_source = verify_live_installation_source(
        checkout=source.source_checkout,
        expected_revision=source.source_revision,
        installed_package=Path(memorii.__file__).parent,
        measured_wheel_sha256=wheel.wheel_sha256,
    )
    inputs = build_authority(
        measured_configuration, receipt, extraction_model=source.extraction_model,
        extraction_model_release_sha256=source.extraction_model_release_sha256,
    )
    if type(inputs) is not LiveCertificationRuntimeInputs:
        raise ValueError("live_certification_production_authority_invalid")
    capability, material, _ = verified_production_authority_inputs(inputs.authority)
    ownership = material.ownership_intake_authority
    if (
        ownership is None
        or ownership.extraction_model != source.extraction_model
        or ownership.extraction_model_release_sha256 != source.extraction_model_release_sha256
    ):
        raise ValueError("live_certification_authorized_extraction_model_mismatch")
    if not isinstance(capability, BuiltInLocalHostSemanticIngestionCapability):
        raise TypeError("live_certification_observation_capability_unavailable")
    target = capability.observation_activation_target_configuration
    registry = capability.typed_value_registry_configuration
    if (
        type(target) is not ObservationActivationTargetConfiguration
        or target.deployment_configuration != measured_configuration
        or target.deployment_verification_receipt != receipt
        or registry is None
    ):
        raise ValueError("live_certification_protected_deployment_mismatch")
    history = verify_configured_typed_value_registry_history(registry)
    selected = resolve_verified_observation_activation_target(target, history)
    if type(selected) is not VerifiedObservationActivationTarget or selected.manifest.memorii_wheel_sha256 != wheel.wheel_sha256:
        raise ValueError("live_certification_signed_wheel_mismatch")
    execution_identity = governed_execution_identity(inputs.authority, selected)
    if execution_identity.digest() != source.expected_execution_identity_sha256:
        raise ValueError("live_certification_production_execution_identity_mismatch")
    return installed_main(
        replicate_argv, live_runtime=inputs, live_installation_source=installation_source,
        governed_execution_identity=execution_identity,
    )
