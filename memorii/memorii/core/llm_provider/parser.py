from __future__ import annotations

import json
from dataclasses import dataclass

from jsonschema import ValidationError, validate

from memorii.core.llm_provider.models import LLMStructuredResponse


@dataclass(frozen=True)
class StructuredWireAssessment:
    valid_json: bool
    schema_valid: bool
    parsed_json: dict[str, object] | None
    error: str | None


def assess_structured_wire(raw_text: str, *, output_schema: dict[str, object]) -> StructuredWireAssessment:
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return StructuredWireAssessment(False, False, None, "Response was not valid JSON.")

    if not isinstance(parsed, dict):
        return StructuredWireAssessment(True, False, None, "Response JSON must be an object.")

    try:
        validate(instance=parsed, schema=output_schema)
    except ValidationError:
        return StructuredWireAssessment(True, False, parsed, "Response failed schema validation.")
    return StructuredWireAssessment(True, True, parsed, None)


def parse_structured_response(
    *,
    response: LLMStructuredResponse,
    output_schema: dict[str, object],
) -> LLMStructuredResponse:
    assessment = assess_structured_wire(response.raw_text, output_schema=output_schema)
    return response.model_copy(update={
        "valid_json": assessment.valid_json and assessment.parsed_json is not None,
        "schema_valid": assessment.schema_valid,
        "parsed_json": assessment.parsed_json,
        "error": assessment.error,
    })
