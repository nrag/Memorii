"""Build a standalone, blind human-grading page for one numeric jury split."""

import argparse
import json
import tempfile
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

BUNDLE = Path(__file__).resolve().parent / "belief_worlds"
TEMPLATE = BUNDLE / "jury_grading.html"
WORLD_DRAFTS = BUNDLE / "world_drafts"
FIXTURES = {
    "train": ("jury_joint_training.json", "jury_training_core.json"),
    "test": ("jury_joint_test.json",),
}


def digest(data):
    return sha256(data).hexdigest()


def grading_payload(split):
    pack = json.loads((BUNDLE / "jury_prompts_numeric_mistral.json").read_bytes())
    rubrics = {
        dimension: {key: rubric[key] for key in ("rubric", "anchors")}
        for dimension, rubric in pack["dimensions"].items()
    }
    fixtures = {}
    cases = []
    for name in FIXTURES[split]:
        data = (BUNDLE / name).read_bytes()
        fixtures[name] = digest(data)
        fixture = json.loads(data)
        joint = "scenarios" in fixture
        if joint and fixture["split"] != split:
            raise ValueError(f"{name} is assigned to a different split")
        for row in fixture["scenarios" if joint else "cases"]:
            dimensions = row["dimensions"] if joint else [row["dimension"]]
            if not dimensions or len(set(dimensions)) != len(dimensions) or set(dimensions) - rubrics.keys():
                raise ValueError(f"{name} contains an invalid dimension list")
            cases.append({
                "id": row["id"],
                "language": row["language"],
                "joint": joint,
                "evidence": [{key: note[key] for key in ("id", "text")} for note in row["evidence"]],
                "candidate": row["candidate"],
                "dimensions": {
                    dimension: f"{row['id']}/{dimension}" if joint else row["id"]
                    for dimension in dimensions
                },
            })
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("The split must contain unique cases")
    identity = {"split": split, "fixtures": fixtures, "rubrics": rubrics}
    return {
        **identity,
        "dataset_sha256": digest(json.dumps(identity, sort_keys=True).encode()),
        "cases": cases,
    }


def write_html(path, payload, *, template_path=TEMPLATE):
    template = template_path.read_text(encoding="utf-8")
    embedded = json.dumps(payload, ensure_ascii=False)
    for character, escape in (("<", r"\u003c"), (">", r"\u003e"), ("&", r"\u0026")):
        embedded = embedded.replace(character, escape)
    if template.count("__REVIEW_DATA__") != 1:
        raise ValueError("The template must have exactly one data slot")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(template.replace("__REVIEW_DATA__", embedded))
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def read_vineyard_graph(world):
    graph = json.loads((WORLD_DRAFTS / "vineyard_expected_graph.json").read_bytes())
    if graph["format_version"] != 1 or graph["case_id"] != world["case_id"]:
        raise ValueError("The Vineyard graph belongs to a different world draft")
    history = [row for chapter in world["chapters"] for row in chapter["messages"]]
    cut = graph["cut"]
    cursor = next((i for i, row in enumerate(history) if row["id"] == cut["before_source"]), 0)
    if not cursor or history[cursor - 1]["id"] != cut["after_source"] or history[cursor]["at"] != cut["as_of"]:
        raise ValueError("The Vineyard graph must end immediately before the incident question")
    visible = {row["id"]: row for row in history[:cursor]}
    if len({row["id"] for row in history}) != len(history):
        raise ValueError("World draft sources must have unique identifiers")
    cited = graph["evidence"]
    for identifier, reference in cited.items():
        note = visible.get(reference["source"], {})
        field = reference.get("field", "text")
        quote_text = reference["quote"]
        if field not in ("speaker", "text") or not quote_text.strip() or quote_text not in note.get(field, ""):
            raise ValueError(f"Graph citation {identifier} must match a visible source exactly")
    nodes = {row["id"] for row in graph["nodes"]}
    if len(nodes) != len(graph["nodes"]) or not set(graph["incident_nodes"]) <= nodes:
        raise ValueError("The Vineyard graph contains invalid entity identifiers")
    for group in ("nodes", "relationships", "facts", "beliefs", "unknowns"):
        for row in graph[group]:
            if not row["evidence"] or set(row["evidence"]) - cited.keys():
                raise ValueError(f"A record in {group} lacks a valid evidence reference")
            if group == "relationships" and ({row["from"], row["to"]} - nodes):
                raise ValueError("A relationship references an unknown entity")
            if group in ("facts", "beliefs", "unknowns") and row["subject"] not in nodes:
                raise ValueError(f"A record in {group} references an unknown entity")
    return graph


def grade_vineyard_draft(payload, draft, case):
    notes = [
        {**note, "chapter": chapter["title"]}
        for chapter in draft["chapters"] for note in chapter["messages"]
    ]
    if notes[-1]["id"] != draft["expected_graph"]["cut"]["before_source"]:
        raise ValueError("The Vineyard grading history must end with the incident question")
    old_dataset = payload["dataset_sha256"]
    case.update(
        evidence=notes,
        candidate=(WORLD_DRAFTS / "vineyard_candidate.txt").read_text(encoding="utf-8").strip(),
        world={key: draft[key] for key in ("lead", "business", "balance_sheet", "customers", "suppliers", "people")},
        situation={key: draft["incident"][key] for key in ("summary", "cut")},
    )
    case_sha = digest(json.dumps(case, sort_keys=True).encode())
    payload["fixtures"]["vineyard-expanded-review"] = case_sha
    payload["dataset_sha256"] = digest(f"{old_dataset}:{case_sha}".encode())
    payload["previous_dataset"] = {"sha256": old_dataset, "replaced_case": case["id"]}


def write_vineyard_draft(grading_path, payload, *, expanded=False):
    draft = json.loads((WORLD_DRAFTS / "vineyard_equipment_depot.json").read_bytes())
    case = next((row for row in payload["cases"] if row["id"] == draft["case_id"]), None)
    if case is None or case["language"] != draft["language"]:
        raise ValueError("The Vineyard draft must be linked from its training case")
    draft_path = grading_path.with_name(grading_path.stem + "-vineyard-world.html")
    draft["grading_page"] = quote(grading_path.name, safe="")
    draft["expected_graph"] = read_vineyard_graph(draft)
    write_html(draft_path, draft, template_path=WORLD_DRAFTS / "world_review.html")
    payload["world_draft"] = {"case_id": draft["case_id"], "href": quote(draft_path.name, safe="")}
    if expanded:
        grade_vineyard_draft(payload, draft, case)
    print(draft_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", default="train", choices=FIXTURES)
    parser.add_argument("--output", required=True, type=Path)
    vineyard = parser.add_mutually_exclusive_group()
    vineyard.add_argument("--include-vineyard-draft", action="store_true", help="link the training world review")
    vineyard.add_argument("--grade-expanded-vineyard", action="store_true", help="grade the expanded English Vineyard")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.suffix != ".html" or output in {TEMPLATE, WORLD_DRAFTS / "world_review.html"}:
        parser.error("--output must be a separate HTML file")
    has_vineyard_review = args.include_vineyard_draft or args.grade_expanded_vineyard
    if has_vineyard_review and args.split != "train":
        parser.error("The Vineyard draft is for the training page")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = grading_payload(args.split)
    if has_vineyard_review:
        write_vineyard_draft(output, payload, expanded=args.grade_expanded_vineyard)
    write_html(output, payload)
    dimensions = sum(len(case["dimensions"]) for case in payload["cases"])
    print(f"{output} ({len(payload['cases'])} cases, {dimensions} grades)")


if __name__ == "__main__":
    main()
