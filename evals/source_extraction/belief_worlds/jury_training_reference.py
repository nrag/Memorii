"""Compare numeric judge grades with an independently reviewed training reference."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .jury import SCORE_COLUMNS, read_object, score_columns
from .jury_inputs import DIMENSIONS

MIN_AGREEMENT = 4.5
_CRITICAL_MAX_SCORE = 1


class ReferenceGrade(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    case_id: Annotated[str, Field(min_length=1)]
    expected_score: Annotated[int, Field(ge=0, le=5)]
    rationale: Annotated[str, Field(min_length=1)]
    critical: bool

    @model_validator(mode="after")
    def _critical_grade(self):
        if self.critical and self.expected_score > _CRITICAL_MAX_SCORE:
            raise ValueError("A critical failure needs a reference score of 0 or 1")
        return self


class TrainingReference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format_version: Literal[1]
    training_cases_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    labels: Annotated[list[ReferenceGrade], Field(min_length=1)]


def load_reference(
    path: Path, training_sha: str, case_ids: set[str],
) -> tuple[dict[str, ReferenceGrade], str]:
    data, fingerprint = read_object(path)
    reference = TrainingReference.model_validate(data)
    labels = {label.case_id: label for label in reference.labels}
    if reference.training_cases_sha256 != training_sha:
        raise ValueError("Numeric labels belong to a different fixture")
    if len(labels) != len(reference.labels) or labels.keys() != case_ids:
        raise ValueError("Numeric labels must cover each fixture case exactly once")
    return labels, fingerprint


def _metrics(counts: Counter[str]) -> dict:
    agreement = 5 - counts["absolute_error"] / counts["scored"] if counts["scored"] else None
    return {
        "planned": counts["planned"],
        "scored": counts["scored"],
        "agreement": agreement,
        "critical_errors": counts["critical_errors"],
        "passes": (
            counts["scored"] == counts["planned"]
            and agreement is not None
            and agreement >= MIN_AGREEMENT
            and counts["critical_errors"] == 0
        ),
    }


def training_agreement(results: list[dict], labels: dict[str, ReferenceGrade]) -> dict:
    pooled: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    by_language: dict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    critical_errors = []
    for row in results:
        dimension = row["dimension"]
        label = labels[row["id"]]
        row["reference_score"] = label.expected_score
        row["reference_rationale"] = label.rationale
        for vote in row["votes"]:
            model = vote["model"]
            score = vote.get("score") if vote["status"] == "valid" else None
            counts = Counter(planned=1)
            if score is not None:
                counts["scored"] = 1
                counts["absolute_error"] = abs(score - label.expected_score)
            if label.critical and score is not None and score > _CRITICAL_MAX_SCORE:
                counts["critical_errors"] = 1
                critical_errors.append({
                    "case_id": row["id"], "dimension": dimension, "language": row["language"],
                    "model": model, "expected_score": label.expected_score, "score": score,
                })
            pooled[dimension, model].update(counts)
            by_language[dimension, row["language"], model].update(counts)

    per_model = [
        {"dimension": dimension, "model": model, **_metrics(counts)}
        for (dimension, model), counts in sorted(pooled.items())
    ]
    per_language = [
        {"dimension": dimension, "language": language, "model": model, **_metrics(counts)}
        for (dimension, language, model), counts in sorted(by_language.items())
    ]
    table = []
    columns = score_columns(model for _, model in pooled)
    for dimension in DIMENSIONS:
        dimension_metrics = [row for row in per_model if row["dimension"] == dimension]
        if not dimension_metrics:
            continue
        entry = {"dimension": dimension, **dict.fromkeys(columns)}
        for row in dimension_metrics:
            entry[SCORE_COLUMNS[row["model"].partition("/")[0]]] = row["agreement"]
        table.append(entry)
    return {
        "agreement_table": table,
        "agreement_by_model": per_model,
        "agreement_by_language": per_language,
        "critical_grading_errors": critical_errors,
        "training_gate": {
            "minimum_agreement": MIN_AGREEMENT,
            "requires_all_grades": True,
            "passed": bool(per_language) and all(row["passes"] for row in (*per_model, *per_language)),
        },
    }
