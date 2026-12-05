"""Opt-in source-local claim-slot policy for open relationship labels."""

from __future__ import annotations

from hashlib import sha256

from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
from memorii.core.memory_evolution.semantic_state import PredicateStateRule

# A structural policy selector, not a semantic relationship label.
_SOURCE_ATTRIBUTED_OPEN_PREDICATE = "urn:memorii:predicate-policy:source-attributed-open"
_SOURCE_ATTRIBUTED_OPEN_VALUE_POLICY = "memorii.source-attributed-open.value.v1"


def source_attributed_open_predicate_template() -> PredicateStateRule:
    """Describe an explicitly selected, source-attributed open predicate family."""
    body = {
        "predicate_id": _SOURCE_ATTRIBUTED_OPEN_PREDICATE,
        "cardinality": "multi",
        "conflict_behavior": "accumulate_distinct_values",
        "qualifier_partition_fields": ("source_id",),
        "value_identity_policy_id": _SOURCE_ATTRIBUTED_OPEN_VALUE_POLICY,
    }
    fingerprint = sha256(
        b"memorii.semantic-ingestion.source-attributed-open-predicate-template.v1\0"
        + encode_typed_value(body)
    ).hexdigest()
    return PredicateStateRule(**body, policy_fingerprint=fingerprint)


def bind_source_attributed_open_predicate(template: PredicateStateRule, predicate_id: str) -> PredicateStateRule:
    """Bind a sealed generic template to one source-derived predicate label.

    This specifies claim-slot behavior only. It does not establish that the
    proposed relationship is true, authorize a source, or publish a fact.
    """
    if template != source_attributed_open_predicate_template():
        raise ValueError("source-attributed open predicate template is invalid")
    if (
        not isinstance(predicate_id, str) or not predicate_id.strip() or len(predicate_id) > 256
        or predicate_id == _SOURCE_ATTRIBUTED_OPEN_PREDICATE
    ):
        raise ValueError("source-attributed predicate label is invalid")
    body = {"template_fingerprint": template.policy_fingerprint, "predicate_id": predicate_id}
    return PredicateStateRule(
        predicate_id=predicate_id,
        cardinality=template.cardinality,
        conflict_behavior=template.conflict_behavior,
        qualifier_partition_fields=template.qualifier_partition_fields,
        value_identity_policy_id=template.value_identity_policy_id,
        policy_fingerprint=sha256(
            b"memorii.semantic-ingestion.source-attributed-open-predicate-rule.v1\0"
            + encode_typed_value(body)
        ).hexdigest(),
    )


def is_source_attributed_open_predicate(rule: PredicateStateRule) -> bool:
    """Verify that a concrete rule was derived from the canonical template."""
    try:
        return rule == bind_source_attributed_open_predicate(source_attributed_open_predicate_template(), rule.predicate_id)
    except ValueError:
        return False


def uses_source_attributed_open_value_policy(rule: PredicateStateRule) -> bool:
    """Recognize the reserved policy family even when a rule was substituted."""
    return rule.value_identity_policy_id == _SOURCE_ATTRIBUTED_OPEN_VALUE_POLICY
