"""An evaluation-only permutation of the selected one-call system prompt."""

from memorii.core.prompts.registry import prompt_registration_digest

_PERSONAS = "## Persona types\n"
_GROUNDING = "## Grounding, scope, and event state\n"
_EXAMPLES = "## Positive and negative examples\n"
_INSTRUCTION = "Return only the required structured response."


def reorder_contract(contract):
    """Move the existing grounding section and output instruction without rewriting them."""
    original = contract.system_template
    if not original.startswith("## Goal\n") or any(original.count(part) != 1 for part in (
        _PERSONAS, _GROUNDING, _EXAMPLES, _INSTRUCTION,
    )):
        raise ValueError("selected system prompt lacks the expected unique sections")
    persona_start = original.index(_PERSONAS)
    grounding_start = original.index(_GROUNDING)
    examples_start = original.index(_EXAMPLES)
    if not persona_start < grounding_start < examples_start or _INSTRUCTION not in original[:persona_start]:
        raise ValueError("selected system prompt section ordering is unsupported")
    goal = original[:persona_start].replace(_INSTRUCTION + " ", "", 1)
    if goal == original[:persona_start]:
        raise ValueError("selected system prompt output instruction is not in the expected form")
    candidate = (goal + original[grounding_start:examples_start] + original[persona_start:grounding_start]
                 + original[examples_start:].rstrip("\n") + "\n\n" + _INSTRUCTION)
    if original.endswith("\n"):
        candidate += "\n"
    reordered = contract.model_copy(update={"system_template": candidate})
    digest = prompt_registration_digest(reordered, reordered.runtime_registration)
    return reordered.model_copy(update={"registration_digest": digest})
