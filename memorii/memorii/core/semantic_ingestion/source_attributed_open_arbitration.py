"""Source-bound arbitration policies for an explicitly selected open template."""

from __future__ import annotations

from collections.abc import Iterable

from memorii.core.memory_evolution.source_attributed_open_policy import (
    is_source_attributed_open_predicate,
    source_attributed_open_predicate_template,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativePlanningConstructionAuthorityV3,
    PredicateTemporalRule,
    PredicateTrustRule,
    SemanticArbitrationPolicyBundle,
    TemporalPolicySnapshot,
    TrustPolicySnapshot,
    contract_digest,
)
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapPlanningPolicyAuthority

_REVISION_MARKER = "@source-bound-open:"
_DOMAIN = b"memorii.semantic-ingestion.source-bound-open-arbitration.v1"


def open_source_arbitration_template(base: SemanticArbitrationPolicyBundle) -> SemanticArbitrationPolicyBundle:
    """Derive the current open trust/time template from its installed base policy."""
    marker = source_attributed_open_predicate_template().predicate_id
    trust_rule = base.trust_policy.rule_for("project_owner")
    temporal_rule = base.temporal_policy.rule_for("project_owner")
    return SemanticArbitrationPolicyBundle.create(
        trust_policy=TrustPolicySnapshot.create(
            policy_revision="memorii.source-attributed-open.trust.v2",
            system_effective_interval=base.trust_policy.system_effective_interval,
            rules=(PredicateTrustRule.model_validate(trust_rule.model_dump(mode="python") | {"predicate_id": marker}),),
        ),
        temporal_policy=TemporalPolicySnapshot.create(
            policy_revision="memorii.source-attributed-open.temporal.v2",
            system_effective_interval=base.temporal_policy.system_effective_interval,
            rules=(PredicateTemporalRule.model_validate(temporal_rule.model_dump(mode="python") | {"predicate_id": marker}),),
        ),
        arbitration_as_of=base.arbitration_as_of,
    )


def bind_open_source_arbitration(
    *,
    template_bundle: SemanticArbitrationPolicyBundle,
    planning_authority: BootstrapPlanningPolicyAuthority,
    source_id: str,
    source_digest: str,
    predicate_ids: Iterable[str],
) -> SemanticArbitrationPolicyBundle:
    """Bind host-sealed trust and time templates to exact source-local labels.

    This copies authority and time rules; it neither validates the model's
    proposed meanings nor authorizes a candidate for publication.
    """
    template = source_attributed_open_predicate_template()
    if planning_authority.predicate_state_rules != (template,):
        raise ValueError("open arbitration requires its selected planning template")
    if (
        not source_id or len(source_digest) != 64
        or any(char not in "0123456789abcdef" for char in source_digest)
    ):
        raise ValueError("open arbitration source identity is invalid")
    trust_rules, temporal_rules = template_bundle.trust_policy.rules, template_bundle.temporal_policy.rules
    if (
        len(trust_rules) != 1 or len(temporal_rules) != 1
        or trust_rules[0].predicate_id != template.predicate_id
        or temporal_rules[0].predicate_id != template.predicate_id
        or _REVISION_MARKER in template_bundle.trust_policy.policy_revision
        or _REVISION_MARKER in template_bundle.temporal_policy.policy_revision
    ):
        raise ValueError("open arbitration requires unmixed trust and temporal templates")
    labels = tuple(sorted(set(predicate_ids)))
    if not labels:
        raise ValueError("open arbitration requires a predicate")
    for label in labels:
        planning_authority.rule_for(label)
    binding = contract_digest(_DOMAIN, {
        "source_id": source_id, "source_digest": source_digest,
        "planning_authority_digest": planning_authority.authority_digest,
        "template_bundle_digest": template_bundle.bundle_digest, "predicate_ids": labels,
    })
    suffix = f"{_REVISION_MARKER}{planning_authority.authority_digest}:{binding}"
    trust = TrustPolicySnapshot.create(
        policy_revision=template_bundle.trust_policy.policy_revision + suffix,
        system_effective_interval=template_bundle.trust_policy.system_effective_interval,
        rules=tuple(sorted((trust_rules[0], *(PredicateTrustRule.model_validate(
            trust_rules[0].model_dump(mode="python") | {"predicate_id": label}
        ) for label in labels)), key=lambda rule: rule.predicate_id)),
    )
    temporal = TemporalPolicySnapshot.create(
        policy_revision=template_bundle.temporal_policy.policy_revision + suffix,
        system_effective_interval=template_bundle.temporal_policy.system_effective_interval,
        rules=tuple(sorted((temporal_rules[0], *(PredicateTemporalRule.model_validate(
            temporal_rules[0].model_dump(mode="python") | {"predicate_id": label}
        ) for label in labels)), key=lambda rule: rule.predicate_id)),
    )
    return SemanticArbitrationPolicyBundle.create(
        trust_policy=trust, temporal_policy=temporal, arbitration_as_of=template_bundle.arbitration_as_of,
    )


def validate_open_source_arbitration(
    *,
    bundle: SemanticArbitrationPolicyBundle,
    source_id: str,
    source_digest: str,
    planning_authority: BootstrapPlanningPolicyAuthority,
) -> None:
    """Reconstruct and verify a retained bound bundle against its source."""
    marker = source_attributed_open_predicate_template().predicate_id
    try:
        trust_revision, trust_suffix = bundle.trust_policy.policy_revision.rsplit(_REVISION_MARKER, 1)
        temporal_revision, temporal_suffix = bundle.temporal_policy.policy_revision.rsplit(_REVISION_MARKER, 1)
        trust_template, = (rule for rule in bundle.trust_policy.rules if rule.predicate_id == marker)
        temporal_template, = (rule for rule in bundle.temporal_policy.rules if rule.predicate_id == marker)
    except ValueError as exc:
        raise ValueError("open arbitration templates or binding are absent") from exc
    if trust_suffix != temporal_suffix:
        raise ValueError("open arbitration policy bindings disagree")
    labels = tuple(rule.predicate_id for rule in bundle.trust_policy.rules if rule.predicate_id != marker)
    if labels != tuple(rule.predicate_id for rule in bundle.temporal_policy.rules if rule.predicate_id != marker):
        raise ValueError("open arbitration predicate sets disagree")
    trust = TrustPolicySnapshot.create(
        policy_revision=trust_revision, system_effective_interval=bundle.trust_policy.system_effective_interval,
        rules=(trust_template,),
    )
    temporal = TemporalPolicySnapshot.create(
        policy_revision=temporal_revision, system_effective_interval=bundle.temporal_policy.system_effective_interval,
        rules=(temporal_template,),
    )
    template_bundle = SemanticArbitrationPolicyBundle.create(
        trust_policy=trust, temporal_policy=temporal, arbitration_as_of=bundle.arbitration_as_of,
    )
    expected = bind_open_source_arbitration(
        template_bundle=template_bundle, planning_authority=planning_authority,
        source_id=source_id, source_digest=source_digest, predicate_ids=labels,
    )
    if bundle != expected:
        raise ValueError("open arbitration differs from its source-bound templates")


def validate_open_native_planning_authority(authority: BootstrapNativePlanningConstructionAuthorityV3) -> None:
    """Reconstruct the selected template and source binding at a writer boundary."""
    if not is_source_attributed_open_predicate(authority.predicate_state_rule):
        raise ValueError("open native planning state rule is substituted")
    bundle = authority.arbitration_policy_bundle
    if bundle is None:
        raise ValueError("open native planning arbitration bundle is absent")
    body = {
        "predicate_registry_fingerprint": authority.predicate_registry_fingerprint,
        "predicate_state_rules": (source_attributed_open_predicate_template(),),
        "action_policy_fingerprint": authority.action_policy_fingerprint,
    }
    planning = BootstrapPlanningPolicyAuthority(
        **body,
        authority_digest=contract_digest(
            b"memorii.semantic-ingestion.bootstrap-planning-policy-authority.v3", body,
        ),
    )
    validate_open_source_arbitration(
        bundle=bundle, source_id=authority.source_id, source_digest=authority.source_digest,
        planning_authority=planning,
    )
    if (
        authority.predicate_state_rule != planning.rule_for(authority.predicate_trust_rule.predicate_id)
        or authority.predicate_trust_rule != bundle.trust_policy.rule_for(authority.predicate_trust_rule.predicate_id)
    ):
        raise ValueError("open native planning rule differs from source-bound authority")
