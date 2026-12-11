"""Aggregate numeric jury grades by dimension and model."""

from __future__ import annotations

from collections import Counter, defaultdict

from .jury import SCORE_COLUMNS, score_columns
from .jury_inputs import DIMENSIONS

_LABELS = {
    "material_coverage": "Material coverage",
    "identity_resolution": "Identity resolution",
    "relationship_semantics": "Relationship semantics",
    "temporal_commitments": "Temporal commitments",
    "citation_faithfulness": "Citation faithfulness",
    "contradiction_uncertainty": "Contradiction and uncertainty",
    "incremental_updates": "Incremental updates",
    "incident_decision": "Incident decision quality",
}
_JUDGE_NAMES = {"haiku": "Haiku", "gemini": "Gemini", "mistral": "Mistral", "deepseek": "DeepSeek"}


def numeric_summary(results: list[dict], models: list[str]) -> dict:
    dimensions = {row["dimension"] for row in results}
    columns = score_columns(models)
    counts: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for row in results:
        for vote in row["votes"]:
            group = counts[row["dimension"], vote["model"]]
            group["planned"] += 1
            status = vote["status"]
            if status != "valid":
                group[status] += 1
            elif vote["score"] is None:
                group["abstained"] += 1
            else:
                group["scored"] += 1
                group["total"] += vote["score"]

    table = []
    coverage = []
    for dimension in DIMENSIONS:
        if dimension not in dimensions:
            continue
        entry: dict[str, str | float | None] = {"dimension": dimension, **dict.fromkeys(columns)}
        for model in models:
            group = counts[dimension, model]
            column = SCORE_COLUMNS[model.partition("/")[0]]
            entry[column] = group["total"] / group["scored"] if group["scored"] else None
            coverage.append({
                "dimension": dimension, "model": model,
                **{key: group[key] for key in ("planned", "scored", "abstained", "invalid", "unavailable")},
            })
        table.append(entry)
    return {"score_table": table, "score_coverage": coverage}


def markdown_table(table: list[dict]) -> str:
    columns = ("haiku", "gemini", "mistral" if table and "mistral" in table[0] else "deepseek")
    lines = ["| dimension | " + " | ".join(columns) + " |", "| --- | ---: | ---: | ---: |"]
    for row in table:
        cells = ["—" if row[column] is None else f"{row[column]:.2f}" for column in columns]
        lines.append("| " + " | ".join([_LABELS[row["dimension"]], *cells]) + " |")
    return "\n".join(lines)


def case_score_table(results: list[dict]) -> list[dict]:
    tests = {}
    for result in results:
        test = result.get("test_id") or result["id"]
        row = tests.setdefault(test, {"test": test, **dict.fromkeys(DIMENSIONS)})
        dimension = result["dimension"]
        if row[dimension] is not None:
            raise ValueError(f"Duplicate jury dimension {dimension} for test {test}")
        grades = {}
        for vote in result["votes"]:
            judge = SCORE_COLUMNS[vote["model"].partition("/")[0]]
            if vote["status"] == "valid":
                grades[judge] = vote["score"] if vote["score"] is not None else "abstain"
            else:
                grades[judge] = "429" if vote.get("error") == "http_429" else vote["status"]
        row[dimension] = grades
    return list(tests.values())


def markdown_case_table(table: list[dict]) -> str:
    headers = ("Test", *(_LABELS[dimension] for dimension in DIMENSIONS))
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in table:
        test = " ".join(row["test"].split()).replace("|", "\\|")
        cells = [test]
        for dimension in DIMENSIONS:
            grades = row[dimension]
            cells.append(" · ".join(f"{name} {grades[judge]}" for judge, name in _JUDGE_NAMES.items()
                                    if judge in grades) if grades else "—")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
