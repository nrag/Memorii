"""Evaluation-only source-first entity typing guidance for the Luna prompt."""

from memorii.core.prompts.registry import (
    RegisteredPromptContract,
    prompt_registration_digest,
)

SOURCE_TYPE_GUIDANCE = (
    "For entities, choose the most specific type the source explicitly supports for that occurrence. "
    "Express it as a concise English snake_case label. The listed entity types are examples. "
    "Use a broader entity type when the source supports only a broader category. "
    "For relationships and action states, prefer an established label when the meaning fits. "
    "Use a concise snake_case label for a distinct, supported relationship or state outside the examples below."
)
MENTION_QUOTE_GUIDANCE = (
    "For a named or coded referent, quote just its exact name or identifier. "
    "Use surrounding descriptive words to choose its type. Include those words in the quote only "
    "when they belong to the name or identifier. For an unnamed referent, quote the exact source words "
    "that identify it."
)
_BASELINE_LABEL_GUIDANCE = (
    "Prefer an established label when the meaning fits. "
    "Use a concise snake_case label for a distinct, supported concept outside the examples below."
)
_BASELINE_QUOTE_GUIDANCE = (
    "Copy its exact identifying words, omitting a type word or article unless it belongs to the name.",
    "Copy its exact identifying words, omitting a generic type word or article unless it belongs to the identity.",
)


def typing_contract(contract: RegisteredPromptContract) -> RegisteredPromptContract:
    """Replace the type and mention quote guidance in the selected baseline."""
    original = contract.system_template
    quote_rules = [rule for rule in _BASELINE_QUOTE_GUIDANCE if rule in original]
    if original.count(_BASELINE_LABEL_GUIDANCE) != 1 or len(quote_rules) != 1:
        raise ValueError("selected system prompt lacks unique entity type and mention quote guidance")
    quote_rule, = quote_rules
    if original.count(quote_rule) != 1:
        raise ValueError("selected system prompt repeats its mention quote guidance")
    candidate = (original.replace(_BASELINE_LABEL_GUIDANCE, SOURCE_TYPE_GUIDANCE, 1)
                 .replace(quote_rule, MENTION_QUOTE_GUIDANCE, 1))
    updated = contract.model_copy(update={"system_template": candidate})
    digest = prompt_registration_digest(updated, updated.runtime_registration)
    return updated.model_copy(update={"registration_digest": digest})
