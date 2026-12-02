"""Protected host for the installed governed certification replicate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from memorii.core.memory_evolution.observation_activation_target import (
        DeploymentConfiguration,
        DeploymentVerificationReceipt,
    )
    from memorii.tools.live_certification_publisher import (
        PreparedLiveCertificationPublisher,
    )


def authority(
    configuration: object, measured_configuration: DeploymentConfiguration, receipt: DeploymentVerificationReceipt, *,
    extraction_model: str, extraction_model_release_sha256: str,
) -> PreparedLiveCertificationPublisher:
    """Use the launcher-pinned module as the only source of machine inputs."""
    from memorii.tools.live_certification_publisher import (
        build_live_certification_publisher,
    )

    module = sys.modules.get("deployment_configuration")
    load_config = getattr(module, "live_certification", None)
    if getattr(module, "configuration", None) is not configuration or not callable(load_config):
        raise TypeError("live_certification_machine_configuration_required")
    return build_live_certification_publisher(
        load_config(measured_configuration, receipt), configuration=measured_configuration,
        receipt=receipt, extraction_model=extraction_model,
        extraction_model_release_sha256=extraction_model_release_sha256,
    )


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
    parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
    parser.add_argument("--source-checkout", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--expected-wheel-sha256", required=True)
    parser.add_argument("--expected-execution-identity-sha256", required=True)
    parser.add_argument("--extraction-model", required=True)
    parser.add_argument("--extraction-model-release-sha256", required=True)
    source, replicate_argv = parser.parse_known_args(argv)

    from memorii.core.benchmark.reproducibility import verify_live_installation_source
    from memorii.core.memory_evolution.observation_activation_preparation import (
        deployment_configuration_from_bootstrap,
        deployment_verification_receipt_from_bootstrap,
    )
    from memorii.tools.live_certification_policy import main as installed_main

    import memorii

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
    publisher = authority(
        configuration, measured_configuration, receipt, extraction_model=source.extraction_model,
        extraction_model_release_sha256=source.extraction_model_release_sha256,
    )
    if publisher.execution_identity.digest() != source.expected_execution_identity_sha256:
        raise ValueError("live_certification_production_execution_identity_mismatch")
    return installed_main(
        replicate_argv, live_runtime=publisher.runtime, live_installation_source=installation_source,
        governed_execution_identity=publisher.execution_identity,
    )
