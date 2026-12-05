"""Check starter vocabulary coverage against the existing design ledgers.

This checks data shape and traceability only. It does not validate translations,
authorize catalog entries, or assert that extraction works.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VOCABULARY = Path(__file__).with_name("persona-starter-v1.json")
ONTOLOGY = ROOT / "docs/design/learned_ontology.md"
LEDGER = ROOT / "docs/design/learned_ontology_base_catalog.md"
JOBS = Path(__file__).with_name("persona-jobs-v1.json")
CONTRASTS = Path(__file__).with_name("contrast-cases-v1.json")
ORIGINAL_CORPUS = ROOT / "evals/source_extraction/labels.jsonl"
PERSONAS = ROOT / "docs/design/long_running_release_evaluation.md"
EXPLICIT_PERSONA_IDS = {
    "customer_service", "technical_program_manager", "human_resources", "marketer",
    "sales_account_executive", "customer_success_manager", "executive_assistant", "chief_of_staff",
}


def catalog_relations() -> dict[str, tuple[str, str, tuple[str, ...]]]:
    section = LEDGER.read_text(encoding="utf-8").split("## Relation ledger", 1)[1].split(
        "## Catalog construction", 1
    )[0]
    result = {}
    for line in section.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        identifier = cells[0].strip("`")
        if len(cells) != 7 or identifier in result:
            raise ValueError("catalog relation ledger contains an unexpected row")
        result[identifier] = (cells[1], cells[5], tuple(sorted(cells[6].split(","))))
    return result


def catalog_entity_ids() -> set[str]:
    section = ONTOLOGY.read_text(encoding="utf-8").split(
        "The default catalog has at least the following twenty reusable entity types.", 1
    )[1].split("`Animal` is not an `Asset`", 1)[0]
    return set(re.findall(r"^\|\s*\d+\s*\|\s*`([^`]+)`\s*\|", section, re.MULTILINE))


def catalog_subtype_parents() -> dict[str, str]:
    section = LEDGER.read_text(encoding="utf-8").split("**Scope classes.**", 1)[0]
    return dict(re.findall(r"^\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|", section, re.MULTILINE))


def documented_personas() -> set[str]:
    section = PERSONAS.read_text(encoding="utf-8").split("## Persona coverage", 1)[1].split(
        "Start sizing", 1
    )[0]
    return {line.split("|")[1].strip() for line in section.splitlines()
            if line.startswith("| ") and not line.startswith(("| Persona ", "| ---"))}


def documented_organizational_personas() -> set[str]:
    section = ONTOLOGY.read_text(encoding="utf-8").split(
        "The following twenty personas are a **coverage set**", 1
    )[1].split("The default catalog has at least", 1)[0]
    return set(re.findall(r"^\|\s*\d+\s*\|\s*([^|]+?)\s*\|", section, re.MULTILINE))


def checked_unique(items: list[dict], field: str) -> dict[str, dict]:
    values = {}
    for item in items:
        identifier = item.get(field)
        if not isinstance(identifier, str) or not identifier or identifier in values:
            raise ValueError(f"missing or duplicate {field}")
        hints = item.get("candidate_lexemes")
        if not isinstance(hints, dict) or set(hints) != {"en", "es"}:
            raise ValueError(f"{identifier}: English and Spanish hints must be separate")
        for language, terms in hints.items():
            if (not isinstance(terms, list) or not terms or any(not isinstance(term, str) or not term.strip()
                    for term in terms) or len(set(terms)) != len(terms)):
                raise ValueError(f"{identifier}: invalid or duplicate {language} hints")
        if not isinstance(item.get("ambiguity_note"), str) or not item["ambiguity_note"].strip():
            raise ValueError(f"{identifier}: an ambiguity note is required")
        values[identifier] = item
    return values


def main() -> None:
    data = json.loads(VOCABULARY.read_text(encoding="utf-8"))
    if data.get("status") != "experimental_unvalidated":
        raise ValueError("starter vocabulary must remain marked experimental")
    entities = checked_unique(data["entity_types"], "source_id")
    subtypes = checked_unique(data["entity_subtypes"], "source_id")
    relations = checked_unique(data["relations"], "source_id")
    proposed = checked_unique(data["proposed_extensions"], "suggestion_id")
    proposed_entities = checked_unique(data["proposed_entity_types"]["items"], "suggestion_id")
    qualifiers = checked_unique(data["qualifier_hints"]["items"], "hint_id")
    if set(entities) != catalog_entity_ids():
        raise ValueError("starter entity roots do not match the ontology design")
    if {identifier: item["parent_id"] for identifier, item in subtypes.items()} != catalog_subtype_parents():
        raise ValueError("starter subtype parents do not match the catalog design")
    ledger = catalog_relations()
    if set(relations) != set(ledger):
        raise ValueError("starter relations do not match the catalog design ledger")
    for identifier, (direction, meaning, coverage) in ledger.items():
        item = relations[identifier]
        if (item["direction"], item["meaning"], tuple(sorted(item["coverage_codes"]))) != (
            direction, meaning, coverage
        ):
            raise ValueError(f"{identifier}: catalog direction, meaning or coverage differs")
    if any(item.get("status") != "unapproved_suggestion_not_catalog_id" for item in proposed.values()):
        raise ValueError("proposed additions must remain distinct from catalog IDs")
    jobs = json.loads(JOBS.read_text(encoding="utf-8"))
    if jobs.get("status") != "experimental_unvalidated" or jobs.get("vocabulary") != VOCABULARY.name:
        raise ValueError("persona job crosswalk must bind the experimental starter vocabulary")
    rows = jobs["jobs"]
    identifiers = {item["persona_id"] for item in rows}
    if len(identifiers) != len(rows):
        raise ValueError("persona job identifiers must be unique")
    if len({item["persona"] for item in rows}) != len(rows) or not documented_personas().issubset({
        item["persona"] for item in rows
    }):
        raise ValueError("persona jobs do not cover the documented persona set")
    if not EXPLICIT_PERSONA_IDS.issubset(identifiers):
        raise ValueError("persona jobs do not cover all explicitly requested roles")
    organizational = {persona for item in rows for persona in item.get("catalog_personas", [])}
    if organizational != documented_organizational_personas():
        raise ValueError("persona jobs do not exactly cover the documented organizational persona set")
    for item in rows:
        if (not item["job"].strip() or not item["entity_types"]
                or (not item["semantic_relations"] and not item["other_memory"])
                or not set(item["entity_types"]).issubset(entities)
                or not set(item["semantic_relations"]).issubset(relations)
                or not set(item["proposed_extensions"]).issubset(proposed)):
            raise ValueError(f"{item['persona_id']}: missing job or unknown vocabulary reference")
        endpoint_types = set(item["entity_types"]) | set(item.get("value_types", []))
        for relation_id in item["semantic_relations"]:
            direction = relations[relation_id]["direction"]
            for side in direction.split("->"):
                alternatives = set(re.findall(r"\b[A-Z][A-Za-z0-9]*\b", side))
                if not alternatives or alternatives.isdisjoint(endpoint_types):
                    raise ValueError(f"{item['persona_id']}: missing endpoint type for {relation_id}")
    home = {code for item in rows for code in item.get("home_journeys", [])}
    if home != {f"H{i}" for i in range(1, 11)}:
        raise ValueError("home journeys must cover H1 through H10 exactly")
    contrasts = json.loads(CONTRASTS.read_text(encoding="utf-8"))
    if contrasts.get("status") != "author_examples_not_holdout":
        raise ValueError("contrast examples must not claim independent holdout status")
    original_sources = {json.loads(line)["text"] for line in ORIGINAL_CORPUS.read_text(encoding="utf-8").splitlines()
                        if line.strip()}
    cases = contrasts["cases"]
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("contrast case identifiers must be unique")
    for case in cases:
        source = case["source"]
        if (not source or source in original_sources or case["language"] not in {"en", "es"}
                or case["persona_id"] not in identifiers or not case["contrast"].strip()):
            raise ValueError(f"{case['id']}: invalid or non-independent design example")
        for edge in case["expected"]:
            if edge["relation"] not in relations and edge.get("catalog_status") != "unknown_open_label":
                raise ValueError(f"{case['id']}: unsupported relation is not marked open")
            if not all(edge[field] in source and edge[field] in edge["evidence"] for field in ("subject", "object")):
                raise ValueError(f"{case['id']}: relation endpoints are not in source evidence")
            if edge["evidence"] not in source:
                raise ValueError(f"{case['id']}: relation evidence is not an exact source quote")
        state = case.get("expected_state")
        if state and any(state[field] not in source for field in ("subject", "cue")):
            raise ValueError(f"{case['id']}: state evidence is not in the source")
    print(f"Validated {len(entities)} catalog roots, {len(subtypes)} subtypes, {len(relations)} relation rows and "
          f"{len(proposed)} proposed extensions across {len(rows)} persona jobs, {len(home)} home journeys and "
          f"{len(cases)} author examples. {len(proposed_entities)} proposed types and {len(qualifiers)} qualifier "
          "families remain unvalidated linguistic hints.")


if __name__ == "__main__":
    main()
