"""Protected host for the installed directory checkpoint diagnostic.

Select this module with the observation activation launcher's --host option.
Provisioning appends a frozen `authority` input to the reviewed host source
before the launcher SHA-256 pin is selected.
"""

from __future__ import annotations

import sys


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
        raise ValueError("directory_checkpoint_protected_deployment_required")
    if not argv or argv[0] != "prove-directory-checkpoint":
        raise ValueError("directory_checkpoint_command_required")
    # The provisioned callable is selected by the host source pin. CLI arguments
    # reach the installed parser separately and cannot provide the trust input.
    build_authority = globals().get("authority")
    if not callable(build_authority):
        raise TypeError("directory_checkpoint_protected_authority_required")

    from memorii.core.benchmark.directory_checkpoint import (
        DirectoryCheckpointRuntimeInputs,
    )
    from memorii.core.memory_evolution.observation_activation_configuration import (
        ObservationActivationTargetConfiguration,
    )
    from memorii.core.memory_evolution.observation_activation_preparation import (
        deployment_configuration_from_bootstrap,
        deployment_verification_receipt_from_bootstrap,
    )
    from memorii.tools.live_certification_policy import main as installed_main

    measured_configuration = deployment_configuration_from_bootstrap(configuration)
    receipt = deployment_verification_receipt_from_bootstrap(facts)
    protected_inputs = build_authority(measured_configuration, receipt)
    if type(protected_inputs) is not DirectoryCheckpointRuntimeInputs:
        raise ValueError("directory_checkpoint_protected_authority_invalid")
    target = protected_inputs.capability.observation_activation_target_configuration
    wheel = next(row for row in receipt.distributions if row.normalized_name == "memorii")
    if (
        type(target) is not ObservationActivationTargetConfiguration
        or target.deployment_configuration != measured_configuration
        or target.deployment_verification_receipt != receipt
        or protected_inputs.authority.verified_wheel_sha256 != wheel.wheel_sha256
    ):
        raise ValueError("directory_checkpoint_protected_deployment_mismatch")
    return installed_main(argv, directory_checkpoint=protected_inputs)
