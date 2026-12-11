"""Validated graph demonstrations for direct Luna comparisons."""

import json
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import (
    fewshot_graph_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
)

_EXAMPLES = Path(__file__).with_name("luna_few_shot_examples.json")
_TRAINING_DIR = Path(__file__).with_name("event-integrity-v1")
_RELATIONSHIP_TRAINING = _TRAINING_DIR / "relationship-demonstrations.training.json"
_STANDING_TRAINING = _TRAINING_DIR / "standing-relationship-demonstrations.training.json"
_CONTEXTUAL_TYPE_TRAINING = _TRAINING_DIR / "contextual-entity-demonstrations.training.json"
_PLANNED_GRAPH_TRAINING = _TRAINING_DIR / "planned-assignment-demonstrations.training.json"
_ENGLISH_ASSIGNMENT_EDITS = _TRAINING_DIR / "english-assignment-edits.training.json"
_TYPE_SPECIFICITY_TRAINING = _TRAINING_DIR / "type-specificity-demonstrations.training.json"
_UNCERTAIN_EVENT_TRAINING = _TRAINING_DIR / "uncertain-event-demonstrations.training.json"
_PAIR_INDICES = (2, 3, 4, 5)


def _validated_example_messages(entry, index):
    source = entry["source"]
    answer = json.dumps(entry["graph"], ensure_ascii=False, separators=(",", ":"))
    proposal, rejected = fewshot_graph_candidate(answer, source=source)
    digest = sha256(source.encode("utf-8")).hexdigest()
    candidate = create_stanza_only_candidate(
        source_id=f"few-shot-example-{index}", source_digest=digest, source_text=source,
        source_start=0, source_end=len(source), language=entry["language"], selection_digest=digest,
        origin="luna", proposal=proposal,
    )
    if rejected or candidate.rejected_members:
        raise ValueError(f"unbound few-shot demonstration at pair {index}: {rejected or candidate.rejected_members}")
    return {"role": "user", "content": source}, {"role": "assistant", "content": answer}


def candidate_examples(original):
    """Substitute two English and two Spanish pairs after validating their source spans."""
    if len(original) < 12 or len(original) % 2:
        raise ValueError("the selected baseline lacks the expected demonstration pairs")
    entries = json.loads(_EXAMPLES.read_text(encoding="utf-8"))
    if len(entries) != len(_PAIR_INDICES) or [item["language"] for item in entries] != ["en", "es", "en", "es"]:
        raise ValueError("the candidate demonstration inventory is not balanced")
    messages = list(original)
    for index, item in zip(_PAIR_INDICES, entries, strict=True):
        messages[index * 2:index * 2 + 2] = _validated_example_messages(item, index)
    return tuple(messages)


def relationship_examples(original):
    """Append source-bound EN/ES training pairs to the complete span baseline."""
    return _append_training_pairs(original, _RELATIONSHIP_TRAINING, pairs=4)


def standing_relationship_examples(original):
    """Append standing, completed, and uncertain-action contrasts."""
    return _append_training_pairs(original, _STANDING_TRAINING, pairs=2)


def contextual_entity_examples(original):
    """Append paired source-grounded typing contrasts."""
    return _append_training_pairs(original, _CONTEXTUAL_TYPE_TRAINING, pairs=2)


def planned_assignment_examples(original):
    """Append bilingual whole-graph examples of confirmed assignments."""
    return _append_training_pairs(original, _PLANNED_GRAPH_TRAINING, pairs=2)


def english_assignment_example_variants(planned):
    """Make two independent one-example edits to the planned assignment demonstrations."""
    entries = json.loads(_PLANNED_GRAPH_TRAINING.read_bytes())
    edits = json.loads(_ENGLISH_ASSIGNMENT_EDITS.read_bytes())
    citation = edits["schedule_citation"]
    training_entry, = [entry for entry in entries if entry["training_case_id"] == citation["training_case_id"]]
    scheduled, = [edge for edge in training_entry["graph"]["relationships"] if edge["predicate"] == "scheduled_for"]
    shorter = citation["evidence"]
    if shorter == scheduled["evidence"] or shorter not in scheduled["evidence"] or scheduled["anchor"] not in shorter:
        raise ValueError("the edited schedule citation must shorten existing evidence and preserve its anchor")
    citation_index = _english_training_index(planned, training_entry)
    scheduled["evidence"] = shorter
    citation_examples = _replace_example(planned, training_entry, citation_index)

    acceptance = edits["accepted_responsibility"]
    replaced, = [entry for entry in entries if entry["training_case_id"] == acceptance["replaces_training_case_id"]]
    acceptance_index = _english_training_index(planned, replaced)
    if acceptance["split"] != "training" or acceptance["language"] != "en" or any(
        message["role"] == "user" and message["content"] == acceptance["source"] for message in planned
    ):
        raise ValueError("accepted responsibility requires a distinct English training example")
    return citation_examples, _replace_example(planned, acceptance, acceptance_index)


def _english_training_index(messages, entry):
    if entry["split"] != "training" or entry["language"] != "en":
        raise ValueError("only English training examples can be replaced")
    index, = [index for index, message in enumerate(messages[::2]) if message["content"] == entry["source"]]
    return index


def _replace_example(messages, entry, index):
    start = index * 2
    return (*messages[:start], *_validated_example_messages(entry, index), *messages[start + 2:])


def type_specificity_examples(original):
    """Append bilingual contrasts on which details belong in an entity type."""
    return _append_training_pairs(original, _TYPE_SPECIFICITY_TRAINING, pairs=2)


def uncertain_event_examples(original):
    """Append bilingual contrasts between grounded events and mere possibilities."""
    return _append_training_pairs(original, _UNCERTAIN_EVENT_TRAINING, pairs=2)


def _append_training_pairs(original, path, *, pairs):
    entries = json.loads(path.read_bytes())
    groups = []
    languages = []
    sources = {message["content"] for message in original if message["role"] == "user"}
    for entry in entries:
        if entry["split"] != "training" or not entry["group"] or entry["source"] in sources:
            raise ValueError("relationship demonstrations require distinct training sources and named groups")
        sources.add(entry["source"])
        groups.append(entry["group"])
        languages.append(entry["language"])
    if (len(set(groups)) != pairs or groups[::2] != groups[1::2]
            or languages != ["en", "es"] * pairs):
        raise ValueError(f"{path.name} requires {pairs} distinct EN/ES training pairs")
    messages = list(original)
    for index, entry in enumerate(entries, len(original) // 2):
        messages.extend(_validated_example_messages(entry, index))
    return tuple(messages)
