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
WORKFLOW_KINDS = {
    "instruction", "request", "procedure", "rule", "preference",
    "conditional_commitment", "conditional_offer",
}
TASK_STATUSES = {"requested", "assigned", "planned", "scheduled", "pending", "conditional_offer", "completed"}
TASK_DETAILS = ("trigger", "target_time", "reason", "assignee")
TASK_ENTITY_REFS = {"delivery_ref": "delivery", "finding_ref": "observation"}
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


def _reference_type(visible_entities, reference):
    return visible_entities.get(reference.get("source_id"), {}).get(reference.get("entity_id"))


def read_vineyard_extraction_labels(draft, *, world_drafts=WORLD_DRAFTS):
    label_bytes = (world_drafts / "vineyard_extraction_labels.json").read_bytes()
    labels = json.loads(label_bytes)
    if (labels["format_version"], labels["case_id"], labels["language"]) != (
        2, draft["case_id"], draft["language"],
    ):
        raise ValueError("Vineyard extraction labels belong to a different fixture")

    history = [
        {**row, "group": chapter["title"], "phase": "Opening history"}
        for chapter in draft["chapters"] for row in chapter["messages"]
    ]
    cut = history[-1]
    signed = json.loads((world_drafts / "vineyard_release_branch.json").read_bytes())
    if cut["id"] != draft["expected_graph"]["cut"]["before_source"] or cut["at"] != signed["at"]:
        raise ValueError("Vineyard extraction branches must share the incident cutoff")
    cut["phase"] = "Dispatch question branch"
    history.append({**signed, "group": cut["group"], "phase": "Signed release branch"})
    source_ids = [row["id"] for row in history]
    if len(source_ids) != 27 or len(set(source_ids)) != len(source_ids):
        raise ValueError("Vineyard must supply 25 opening messages and two branch messages")
    if [row["id"] for row in labels["messages"]] != source_ids:
        raise ValueError("Vineyard extraction labels must cover each source in delivery order")

    merged = []
    visible_entities = {}
    visible_checklists = {}
    for source, tagged in zip(history, labels["messages"]):
        source_id = source["id"]
        text = source["text"]
        if tagged["text_sha256"] != digest(text.encode()):
            raise ValueError(f"{source['id']} changed after extraction tagging")
        entities = tagged["expected"]["entities"]
        relationships = tagged["expected"]["relationships"]
        properties = tagged["expected"].get("properties", [])
        checklist_findings = tagged["expected"].get("checklist_findings", [])
        schema = tagged.get("schema", {})
        record_types = schema.get("types", [])
        fields = schema.get("fields", [])
        field_links = schema.get("relationships", [])
        workflow = tagged.get("workflow", [])
        tasks = tagged.get("tasks", [])
        work = [*workflow, *tasks]
        if not entities or not (relationships or properties or work):
            raise ValueError(f"{source['id']} is missing extraction labels")
        mentions = {entity["id"]: entity["mention"] for entity in entities}
        if len(mentions) != len(entities):
            raise ValueError(f"{source['id']} contains duplicate entity IDs")
        # The two endings share the opening history and cannot cite one another.
        if source_id == signed["id"]:
            visible_entities.pop(cut["id"], None)
            visible_checklists.pop(cut["id"], None)
        entity_types = {entity["id"]: entity["type"] for entity in entities}
        visible_entities[source_id] = entity_types
        checklist_fields = {
            (field.get("type_id"), field["name"]): field for field in fields if field["value_type"] == "checklist"
        }
        visible_checklists[source_id] = checklist_fields
        spans = [*mentions.values(), *(label["evidence"] for label in [*relationships, *properties, *work])]
        steps = [step for item in work for step in item.get("steps", [])]
        spans.extend(label["evidence"] for label in [*record_types, *field_links, *steps]
                     if "evidence" in label)
        spans.extend(span for field in fields for span in field.get("evidence", []))
        spans.extend(task[key]["evidence"] for task in tasks for key in TASK_DETAILS if key in task)
        spans.extend(link["evidence"] for link in checklist_findings)
        spans.extend(link["ticket"]["evidence"] for link in checklist_findings if "ticket" in link)
        for span in spans:
            if not (0 <= span["start"] < span["end"] <= len(text)) or (
                text[span["start"]:span["end"]] != span["text"]
            ):
                raise ValueError(f"{source['id']} contains an inexact extraction span")
        for edge in relationships:
            proof = edge["evidence"]
            for key in ("subject_id", "object_id"):
                endpoint = mentions.get(edge[key])
                if endpoint is None or not (proof["start"] <= endpoint["start"] < endpoint["end"] <= proof["end"]):
                    raise ValueError(f"{source['id']} contains an unsupported extraction endpoint")
        for label in [*relationships, *properties, *work]:
            if "attributed_to_id" in label and label["attributed_to_id"] not in mentions:
                raise ValueError(f"{source['id']} contains an unknown attribution")
        for step in workflow:
            if step["kind"] not in WORKFLOW_KINDS or not step["action"].strip():
                raise ValueError(f"{source['id']} contains an invalid workflow step")
        for step in steps:
            if not step["action"].strip() or ("evidence" not in step and step.get("inferred") is not True):
                raise ValueError(f"{source['id']} contains an ordered step without a basis")
        tasks_by_id = {task["id"]: task for task in tasks}
        if len(tasks_by_id) != len(tasks) or "" in tasks_by_id:
            raise ValueError(f"{source['id']} contains invalid task IDs")
        for task in tasks:
            if task["status"] not in TASK_STATUSES or not task["action"].strip():
                raise ValueError(f"{source['id']} contains an invalid task")
            if "assignee_id" in task and "assignee" in task:
                raise ValueError(f"{source['id']} contains two task assignees")
            if any(task[key] not in mentions for key in ("assignee_id", "recipient_id") if key in task):
                raise ValueError(f"{source['id']} contains a task with an unknown participant")
            if any(not task[key]["text"].strip() for key in TASK_DETAILS if key in task):
                raise ValueError(f"{source['id']} contains an empty task detail")
            for key, expected_type in TASK_ENTITY_REFS.items():
                if key not in task:
                    continue
                if _reference_type(visible_entities, task[key]) != expected_type:
                    raise ValueError(f"{source_id} contains a task with an invalid {key} in its visible history")
        for link in checklist_findings:
            delivery = link["delivery"]
            if _reference_type(visible_entities, delivery) != "delivery":
                raise ValueError(f"{source_id} contains a checklist link to an unknown delivery")
            if ("delivery", link["field"]) not in visible_checklists[delivery["source_id"]]:
                raise ValueError(f"{source_id} contains a checklist link to an unknown delivery field")
            if _reference_type(visible_entities, link["finding"]) != "observation":
                raise ValueError(f"{source_id} contains a checklist link to an unknown finding")
            if "ticket" in link and _reference_type(visible_entities, link["ticket"]) != "issue_ticket":
                raise ValueError(f"{source_id} contains a finding link to an unknown issue ticket")
        for prop in properties:
            value = prop["value"]
            subject_type = entity_types.get(prop["subject_id"])
            if subject_type is None:
                raise ValueError(f"{source['id']} contains a property for an unknown entity")
            if prop.get("value_type") == "checklist":
                field = checklist_fields.get((subject_type, prop["predicate"]))
                if field is None:
                    raise ValueError(f"{source['id']} contains a checklist outside its entity schema")
                if field.get("declared") or field.get("inferred", False) != prop.get("inferred", False):
                    raise ValueError(f"{source['id']} contains a checklist without a matching stage annotation")
                if not isinstance(value, list) or not value or any(not isinstance(task_id, str) for task_id in value):
                    raise ValueError(f"{source['id']} contains an invalid checklist value")
                if len(set(value)) != len(value) or set(value) - tasks_by_id.keys():
                    raise ValueError(f"{source['id']} contains a checklist with duplicate or unknown tasks")
                for task_id in value:
                    reference = tasks_by_id[task_id].get("delivery_ref", {})
                    if (reference.get("source_id"), reference.get("entity_id")) != (source_id, prop["subject_id"]):
                        raise ValueError(f"{source['id']} contains a checklist task for a different delivery instance")
            elif "value_type" in prop or type(value) not in (int, str, bool) or (
                isinstance(value, str) and not value.strip()
            ):
                raise ValueError(f"{source['id']} contains an invalid property value")
        type_ids = {record["id"] for record in record_types}
        type_names = {record["name"] for record in record_types}
        if len(type_ids) != len(record_types) or len(type_names) != len(record_types):
            raise ValueError(f"{source['id']} contains duplicate schema types")
        for record in record_types:
            if not record["id"] or not record["name"] or "evidence" not in record:
                raise ValueError(f"{source['id']} contains an unsupported schema type")
        field_ids = {(field.get("type_id"), field["name"]) for field in fields}
        if len(field_ids) != len(fields):
            raise ValueError(f"{source['id']} contains duplicate fields for a schema type")
        for field in fields:
            if "entity_id" in field or field.get("type_id") not in type_ids:
                raise ValueError(f"{source['id']} contains a field without a schema type")
            if not field["name"] or not field["value_type"] or "value" in field:
                raise ValueError(f"{source['id']} contains an invalid schema field")
            if field.get("declared") is True:
                if "evidence" in field or field.get("inferred") is True:
                    raise ValueError(f"{source['id']} contains an invalid schema declaration")
            elif not field.get("evidence") and field.get("inferred") is not True:
                raise ValueError(f"{source['id']} contains a schema field without a basis")
        for link in field_links:
            target = link["object"]
            if "subject_id" in link or "entity_id" in target:
                raise ValueError(f"{source['id']} contains an instance in a schema relationship")
            if link.get("subject_type_id") not in type_ids or (target.get("type_id"), target["field"]) not in field_ids:
                raise ValueError(f"{source['id']} contains a relationship to an unknown schema field")
            if "evidence" not in link and link.get("inferred") is not True:
                raise ValueError(f"{source['id']} contains a field relationship without a basis")
        row_digest = digest(json.dumps(tagged, sort_keys=True).encode())
        merged.append({**source, **tagged, "labels_sha256": row_digest})
    return {
        "sha256": digest(label_bytes),
        "messages": merged,
        "previous_review": labels.get("previous_review"),
    }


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
    draft["extraction_review"] = read_vineyard_extraction_labels(draft)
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
