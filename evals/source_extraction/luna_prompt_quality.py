"""Isolate typing and directed relationship guidance over the same Luna draft."""

import json

from luna_entity_typing import SOURCE_TYPE_GUIDANCE
from luna_few_shot import (
    contextual_entity_examples,
    english_assignment_example_variants,
    planned_assignment_examples,
    relationship_examples,
    standing_relationship_examples,
    type_specificity_examples,
    uncertain_event_examples,
)

from memorii.core.prompts.registry import RegisteredPromptContract, prompt_registration_digest

WORKFLOW = "compare-prompt-quality"
VARIANTS = ("specific-types", "relationship-semantics")
REPORT_NAMES = {
    "original": "direct-prompt-quality-original.json",
    "specific-types": "direct-prompt-quality-typing.json",
    "relationship-semantics": "direct-prompt-quality-relationships.json",
    WORKFLOW: "direct-prompt-quality.json",
}
CLOSURE_WORKFLOW = "compare-relationship-closure"
CLOSURE_VARIANT = "grounded-relationships"
COORDINATION_WORKFLOW = "compare-coordinated-extraction"
COORDINATION_VARIANT = "coordinated-events-and-types"
EVENT_INTEGRITY_WORKFLOW = "compare-event-integrity"
EVENT_INTEGRITY_VARIANT = "event-state-and-evidence"
EVENT_SPAN_WORKFLOW = "compare-event-spans"
EVENT_SPAN_VARIANT = "event-span-refinement"
EVENT_EVIDENCE_WORKFLOW = "compare-event-evidence"
EVENT_EVIDENCE_VARIANT = "completion-and-target-evidence"
TARGET_CITATION_WORKFLOW = "compare-target-citations"
TARGET_CITATION_VARIANT = "target-citation-only"
TARGET_EVIDENCE_WORKFLOW = "compare-target-evidence"
TARGET_EVIDENCE_VARIANT = "target-evidence-sentence"
RELATIONSHIP_EXAMPLES_WORKFLOW = "compare-relationship-examples"
RELATIONSHIP_EXAMPLES_VARIANT = "relationship-demonstrations"
RELATIONSHIP_FOLLOWUP_WORKFLOW = "compare-event-anchors-and-standing"
EVENT_ANCHOR_VARIANT = "repeated-event-anchors"
STANDING_RELATIONSHIP_VARIANT = "standing-relationship-examples"
REPEATED_EVENT_BINDING_WORKFLOW = "compare-repeated-event-binding"
REPEATED_EVENT_BINDING_VARIANT = "event-specific-anchors"
ASSIGNMENT_TYPING_WORKFLOW = "compare-assignment-and-typing"
FUTURE_ASSIGNMENT_VARIANT = "future-assignment-rule"
CONTEXTUAL_TYPING_VARIANT = "contextual-entity-types"
PLANNED_GRAPH_TYPING_WORKFLOW = "compare-planned-graphs-and-type-specificity"
PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW = "compare-planned-assignments"
ENGLISH_ASSIGNMENT_EDITS_WORKFLOW = "compare-english-assignment-edits"
UNCERTAIN_EVENT_WORKFLOW = "compare-uncertain-events"
UNCERTAIN_EVENT_VARIANT = "uncertain-event-examples"
UNCERTAIN_EVENT_DEMONSTRATIONS_SHA256 = "93fcdc01f69e79aa57cd40e9428c58477a697d3d34d502248aaec97263fe0318"
SCHEDULE_CITATION_VARIANT = "short-schedule-citation"
ACCEPTED_RESPONSIBILITY_VARIANT = "accepted-responsibility"
PLANNED_GRAPH_VARIANT = "planned-assignment-graphs"
PLANNED_GRAPH_DEMONSTRATIONS_SHA256 = "8374a0d581d42a1766116482e6184d0645745c5e6fca2485505b5cf9500e4307"
TYPE_SPECIFICITY_VARIANT = "type-specificity-examples"
STANDING_ONE_CALL_WORKFLOW = "standing-one-call"
STANDING_PROMPT_ASSETS = {
    "prompt_ref": "luna_graph_extraction:v1",
    "prompt_registration_digest": "fe3f3a3867c17d611bd999c135f8e327aaed59e34754c4c69f5b402e21380212",
    "system_prompt_sha256": "59c9ff6e327334c1b21a2d68d772f9276b2edc24ffc31a0a670a8deb12fea0aa",
    "output_schema_sha256": "8e4a67e7ba9a3d498e030c0933485d7442d27346f096dae135419b00ee74e810",
    "demonstration_messages_sha256": "23c22444bf0708b392287a098b2c5a5ca7a4565e35043071730eeba7be744883",
}
SPAN_CONTROL_WORKFLOWS = (TARGET_CITATION_WORKFLOW, TARGET_EVIDENCE_WORKFLOW, RELATIONSHIP_EXAMPLES_WORKFLOW,
                          RELATIONSHIP_FOLLOWUP_WORKFLOW, REPEATED_EVENT_BINDING_WORKFLOW, ASSIGNMENT_TYPING_WORKFLOW,
                          PLANNED_GRAPH_TYPING_WORKFLOW, PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW,
                          ENGLISH_ASSIGNMENT_EDITS_WORKFLOW, UNCERTAIN_EVENT_WORKFLOW)
EVENT_EVALUATION_WORKFLOWS = (EVENT_INTEGRITY_WORKFLOW, EVENT_SPAN_WORKFLOW, EVENT_EVIDENCE_WORKFLOW,
                             *SPAN_CONTROL_WORKFLOWS)
COMPARISON_VARIANTS = {
    WORKFLOW: VARIANTS, CLOSURE_WORKFLOW: (CLOSURE_VARIANT,), COORDINATION_WORKFLOW: (COORDINATION_VARIANT,),
    EVENT_INTEGRITY_WORKFLOW: (EVENT_INTEGRITY_VARIANT,),
    EVENT_SPAN_WORKFLOW: (EVENT_SPAN_VARIANT,),
    EVENT_EVIDENCE_WORKFLOW: (EVENT_EVIDENCE_VARIANT,),
    TARGET_CITATION_WORKFLOW: (TARGET_CITATION_VARIANT,),
    TARGET_EVIDENCE_WORKFLOW: (TARGET_EVIDENCE_VARIANT,),
    RELATIONSHIP_EXAMPLES_WORKFLOW: (RELATIONSHIP_EXAMPLES_VARIANT,),
    RELATIONSHIP_FOLLOWUP_WORKFLOW: (EVENT_ANCHOR_VARIANT, STANDING_RELATIONSHIP_VARIANT),
    REPEATED_EVENT_BINDING_WORKFLOW: (REPEATED_EVENT_BINDING_VARIANT,),
    ASSIGNMENT_TYPING_WORKFLOW: (FUTURE_ASSIGNMENT_VARIANT, CONTEXTUAL_TYPING_VARIANT),
    PLANNED_GRAPH_TYPING_WORKFLOW: (PLANNED_GRAPH_VARIANT, TYPE_SPECIFICITY_VARIANT),
    PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW: (PLANNED_GRAPH_VARIANT,),
    ENGLISH_ASSIGNMENT_EDITS_WORKFLOW: (PLANNED_GRAPH_VARIANT, SCHEDULE_CITATION_VARIANT, ACCEPTED_RESPONSIBILITY_VARIANT),
    UNCERTAIN_EVENT_WORKFLOW: (UNCERTAIN_EVENT_VARIANT,),
}
COMPARISON_REPORTS = {
    WORKFLOW: REPORT_NAMES,
    CLOSURE_WORKFLOW: {
        "original": "direct-relationship-closure-original.json",
        CLOSURE_VARIANT: "direct-relationship-closure-candidate.json",
        CLOSURE_WORKFLOW: "direct-relationship-closure.json",
    },
    COORDINATION_WORKFLOW: {
        "original": "direct-coordinated-extraction-original.json",
        COORDINATION_VARIANT: "direct-coordinated-extraction-candidate.json",
        COORDINATION_WORKFLOW: "direct-coordinated-extraction.json",
    },
    EVENT_INTEGRITY_WORKFLOW: {
        "original": "direct-event-integrity-original.json",
        EVENT_INTEGRITY_VARIANT: "direct-event-integrity-candidate.json",
        EVENT_INTEGRITY_WORKFLOW: "direct-event-integrity.json",
    },
    EVENT_SPAN_WORKFLOW: {
        "original": "direct-event-spans-original.json",
        EVENT_SPAN_VARIANT: "direct-event-spans-candidate.json",
        EVENT_SPAN_WORKFLOW: "direct-event-spans.json",
    },
    EVENT_EVIDENCE_WORKFLOW: {
        "original": "direct-event-evidence-original.json",
        EVENT_EVIDENCE_VARIANT: "direct-event-evidence-candidate.json",
        EVENT_EVIDENCE_WORKFLOW: "direct-event-evidence.json",
    },
    TARGET_CITATION_WORKFLOW: {
        "original": "direct-target-citations-original.json",
        TARGET_CITATION_VARIANT: "direct-target-citations-candidate.json",
        TARGET_CITATION_WORKFLOW: "direct-target-citations.json",
    },
    TARGET_EVIDENCE_WORKFLOW: {
        "original": "direct-target-evidence-original.json",
        TARGET_EVIDENCE_VARIANT: "direct-target-evidence-candidate.json",
        TARGET_EVIDENCE_WORKFLOW: "direct-target-evidence.json",
    },
    RELATIONSHIP_EXAMPLES_WORKFLOW: {
        "original": "direct-relationship-examples-original.json",
        RELATIONSHIP_EXAMPLES_VARIANT: "direct-relationship-examples-candidate.json",
        RELATIONSHIP_EXAMPLES_WORKFLOW: "direct-relationship-examples.json",
    },
    RELATIONSHIP_FOLLOWUP_WORKFLOW: {
        "original": "direct-event-anchors-and-standing-original.json",
        EVENT_ANCHOR_VARIANT: "direct-event-anchors-and-standing-anchors.json",
        STANDING_RELATIONSHIP_VARIANT: "direct-event-anchors-and-standing-standing.json",
        RELATIONSHIP_FOLLOWUP_WORKFLOW: "direct-event-anchors-and-standing.json",
    },
    REPEATED_EVENT_BINDING_WORKFLOW: {
        "original": "direct-repeated-event-binding-original.json",
        REPEATED_EVENT_BINDING_VARIANT: "direct-repeated-event-binding-candidate.json",
        REPEATED_EVENT_BINDING_WORKFLOW: "direct-repeated-event-binding.json",
    },
    ASSIGNMENT_TYPING_WORKFLOW: {
        "original": "direct-assignment-and-typing-original.json",
        FUTURE_ASSIGNMENT_VARIANT: "direct-assignment-and-typing-assignment.json",
        CONTEXTUAL_TYPING_VARIANT: "direct-assignment-and-typing-typing.json",
        ASSIGNMENT_TYPING_WORKFLOW: "direct-assignment-and-typing.json",
    },
    PLANNED_GRAPH_TYPING_WORKFLOW: {
        "original": "direct-planned-graphs-and-type-specificity-original.json",
        PLANNED_GRAPH_VARIANT: "direct-planned-graphs-and-type-specificity-assignment.json",
        TYPE_SPECIFICITY_VARIANT: "direct-planned-graphs-and-type-specificity-typing.json",
        PLANNED_GRAPH_TYPING_WORKFLOW: "direct-planned-graphs-and-type-specificity.json",
    },
    PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW: {
        "original": "direct-planned-assignments-original.json",
        PLANNED_GRAPH_VARIANT: "direct-planned-assignments-candidate.json",
        PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW: "direct-planned-assignments.json",
    },
    ENGLISH_ASSIGNMENT_EDITS_WORKFLOW: {
        "original": "direct-english-assignment-edits-original.json",
        PLANNED_GRAPH_VARIANT: "direct-english-assignment-edits-planned.json",
        SCHEDULE_CITATION_VARIANT: "direct-english-assignment-edits-citation.json",
        ACCEPTED_RESPONSIBILITY_VARIANT: "direct-english-assignment-edits-acceptance.json",
        ENGLISH_ASSIGNMENT_EDITS_WORKFLOW: "direct-english-assignment-edits.json",
    },
    UNCERTAIN_EVENT_WORKFLOW: {
        "original": "direct-uncertain-events-original.json",
        UNCERTAIN_EVENT_VARIANT: "direct-uncertain-events-candidate.json",
        UNCERTAIN_EVENT_WORKFLOW: "direct-uncertain-events.json",
    },
}

_TYPE_CONTRAST = (
    " Choose the type from what the source calls the referent in its own phrase or a linked description. "
    "A head noun, apposition, or noun next to an identifier can supply the type. "
    "A task the referent performs does not establish a narrower type by itself. "
    "For 'Lumen, the pottery kiln', use kiln for Lumen. For 'asset Lumen dried the clay', use asset. "
    "Para 'Quilla, el panel de auditoría', use panel for Quilla. Para 'grupo Quilla revisó el registro', use group. "
    "Choose a concise English name for the source-supported category. Unfamiliar categories may have new labels."
)
_LOCATION_EXAMPLE = "- located_at - located entity -> place."
_RELATIONSHIPS = (
    "- located_at - entity -> site or point of location.\n"
    "- located_in - contained entity -> enclosing place, space, or area. "
    "A pottery wheel inside a studio is located_in that studio. "
    "A van at a loading entrance is located_at that entrance.\n"
    "- based_on - derivative -> source it is based on, regardless of the order of the mentions. "
    "If a routing policy is the basis for an intake checklist, emit checklist -> based_on -> routing policy. "
    "En 'la guía deriva del reglamento' y 'el reglamento sirvió de base para la guía', "
    "la guía is the subject and el reglamento is the object of based_on. "
    "For other established relationships, check the endpoint roles against the definition before emitting the edge."
)
_RELATIONSHIP_CONTRAST = (
    "\n- departs_from - departing entity -> explicit origin. Use located_at for presence at a place, "
    "and preserve the movement relationship when the source says an entity leaves that place. "
    "A troupe leaving a rehearsal hall departs_from the hall. 'La compañía está en la sala' is located_at.\n"
    "- distributed_by - product or publication -> distributor. In 'a reseller distributes a journal' "
    "and 'a journal is distributed by a reseller', use the journal as subject.\n"
    "- signed_by - signed item -> signer. Use that direction for both 'Inez signed the form' "
    "and 'el formulario fue firmado por Inez'. For a denial or quotation, preserve the same direction, "
    "negative polarity where applicable, its commitment, and the attributed speaker.\n"
    "For a distinct meaning without a matching example, use a specific open label and consistent roles. "
    "For instance, a catalog entry indexing a field recording supports indexes, with the entry as subject. "
    "Keep the label specific to what the predicate anchor establishes."
)
_REFERENCE_RULE = "If a reference cannot be grounded, leave the relationship out."
_EVENT_CLOSURE = (
    "Build the entities array first in the same response. For a source-supported event used as a relationship "
    "endpoint, emit an event entity with its own ID and a verbatim, bound event mention. Use this ID on every "
    "edge for that event. An action_states record does not declare an entity ID. Keep separate source events "
    "separate even if they have the same actor. For 'Mina aimed the lamp Q7', emit the actor (1), target (2), "
    "and event 'aimed the lamp Q7' (3) before emitting 3 -> performed_by -> 1 and 3 -> target -> 2. "
    "En 'Noé alineó el telescopio H5', 'alineó el telescopio H5' is the event endpoint for both relationships. "
    "For a merely conditional or offered action, keep the existing limits on event assertions. "
    "Before returning the JSON, check that every subject_id, object_id, non-null attributed_to_id, and each "
    "action role mention ID resolves to a concrete row in entities with the required source evidence. If a required "
    "row is missing, add it only when its exact mention is supported. Otherwise omit the member that references it."
)
_COORDINATED_EVENTS = (
    "\nFor coordinated clauses, check each action separately. For each source-established action, identify its own "
    "event phrase, actor, affected object, and state. Reuse an earlier actor or object only when the source shares "
    "it across the clauses. Use a new actor or object if the next clause supplies one. Emit one event entity per "
    "supported action. Attach performed_by for an explicit actor and target for each independently identifiable "
    "object actually acted on. Keep the identifier as the object mention and use a verbatim phrase for the "
    "individual action. If the shared object follows another coordinated verb, use the local event phrase "
    "and cite the contiguous source across both endpoints and the anchor. When a clause is conditional, "
    "denied, or merely proposed, preserve that scope for that clause. "
    "An adjacent completed action does not make it completed.\n"
    "In 'Rae unlocked shutter SH-2 and cleaned filter FL-9', the separate events are 'unlocked shutter SH-2' "
    "and 'cleaned filter FL-9'. Each has Rae as performer. Their targets are SH-2 (shutter) and FL-9 (filter), "
    "respectively. In 'Elena conservó el mural M7 y Tomás catalogó el mosaico Z8', Elena performed the first "
    "action on M7 and Tomás the second on Z8. If the second clause instead says 'Tomás catalogará el mosaico Z8 "
    "si recibe permiso', only the first action is established as completed."
)
_BROAD_TYPE_RULE = "Use a broader entity type when the source supports only a broader category."
_SOURCE_TYPE_EVIDENCE = (
    " For a named or coded thing, find the noun or description that explicitly says what that thing is, even "
    "when the noun is outside the mention quote. Use that category. Broad labels like document or work_item "
    "are appropriate when the source only establishes that broad category. Keep a physical object distinct "
    "from the job performed on it. 'Registro D8' supports register for D8, while 'el documento D8 se adjuntó "
    "al registro' only establishes document for D8. An unfamiliar explicit category can use a new label."
)
_SHARED_TARGET_RULE = (
    "If the shared object follows another coordinated verb, use the local event phrase "
    "and cite the contiguous source across both endpoints and the anchor."
)
_SHARED_TARGET_REPAIR = (
    "When another action intervenes before a shared target, the first event mention is the verb and any local "
    "words needed to identify that action. A verb alone is enough if it uniquely identifies the event. Copy it "
    "exactly from the source and reuse the target's existing entity ID. Do not append the distant target to "
    "the event mention. For the target relationship, quote the contiguous source from the event through the "
    "shared target, including any intervening words. Apply this distinction to all languages."
)
_EVENT_SPAN_REFINEMENT = (
    "Choose each event mention independently of its relationship or state evidence. Start with the action verb "
    "and its required particles or reflexive words. For a local identifying object or complement, keep its full "
    "contiguous phrase in the event mention, including the name or identifier. End the mention there. Keep "
    "separate time, manner, and duration phrases in the supporting evidence when they qualify the assertion. "
    "When a target is shared across coordinated actions and another action intervenes, keep the earlier event "
    "mention local to its own verb and required words. The event whose own verb and object are together keeps "
    "its object phrase. Reuse the same target entity ID on both edges. Each target edge cites one contiguous "
    "source span containing its event, anchor, and target, including the intervening words where needed. "
    "Use that same event mention for its state. Apply these boundaries in every language."
)
_TARGET_CITATION_REPAIR = (
    " For a target relationship, first try the event entity's own quote. Use it when it contains the full target "
    "mention and predicate anchor, uniquely identifies the source occurrence, and preserves the assertion's "
    "meaning. When those elements extend beyond the event mention, extend only to the necessary source words, "
    "through intervening coordination if the target is shared. Keep any words needed for negation, modality, "
    "attribution, or temporal scope. Leave out the actor, introductory conjunction, and adjacent clauses when "
    "the target evidence stands on its own. Choose evidence for performed_by separately so it contains the actor."
)
_TARGET_CITATION_ONLY_RULE = (
    " Choose the target citation after identifying the event and target. Reuse the event's verbatim quote when "
    "it already contains the full target mention and predicate anchor, uniquely binds the selected occurrence, "
    "and preserves the meaning. Otherwise, quote the shortest contiguous source span that covers them. Keep "
    "intervening words for a shared target and any context needed for scope or attribution. Keep the event "
    "mention, endpoints, and completion state as already selected."
)
_RELATIONSHIP_EVIDENCE_TRIM_RULE = "Trim unrelated text only after confirming the span covers every required part."
_REPEATED_EVENT_ANCHOR_RULE = (
    " When an established event's verb occurs more than once in the chosen evidence, extend the anchor verbatim "
    "with adjacent words from that same event until it identifies exactly one occurrence in that evidence. "
    "Do this for relationship anchors and state anchors that use the event verb. Keep the selected event mention, "
    "participants, and scope. If the occurrence is still ambiguous, omit that member."
)
_RELATIONSHIP_ANCHOR_UNIQUENESS = (
    "It must occur exactly once as a substring within the evidence, including any occurrences within other words."
)
_REPEATED_RELATIONSHIP_ANCHOR = (
    " If the verb of the linked event repeats within evidence, use that event's full verbatim mention for anchor "
    "when it occurs exactly once in evidence."
)
_STATE_ANCHOR_UNIQUENESS = (
    "Use a contiguous, verbatim state citation that occurs exactly once in the observation and contains exactly "
    "one occurrence of the full event mention and the exact state anchor."
)
_FUTURE_ASSIGNMENT_RULE = (
    "Give a separately confirmed future action its own planned state even when the note also describes a "
    "historical occurrence."
)
_REPEATED_STATE_ANCHOR = (
    " When the event verb is the state cue and repeats within state_evidence or assertion_quote, use the full "
    "verbatim event mention for state_anchor or state_anchor_quote when it occurs exactly once in that citation."
)
_TARGET_EVIDENCE_SENTENCE = (
    " For a target edge, use the selected event quote as evidence when it contains the target mention and "
    "predicate anchor, uniquely identifies the source occurrence, and preserves scope, or use the shortest "
    "contiguous source span covering all required evidence when the event quote alone is insufficient."
)
_DENIAL_RULE = (
    "For a concrete denial or attributed claim that the observation explicitly reports, preserve its polarity, "
    "commitment, and stated attribution."
)
_DENIAL_REPAIR = (
    "For each explicitly denied relationship, keep the predicate and endpoint roles it would have if affirmed. "
    "Set polarity to negative and preserve its commitment and any stated speaker. Include the negating words "
    "in the verbatim evidence. When a completed action and a denial appear together, evaluate each separately. "
    "A denial can support a negative edge between named participants even when the denied action has no event "
    "record or completion state. Silence, a question, and a mere condition do not establish a denial. "
    "Preserve the expressed commitment and speaker for affirmative attributed claims as well."
)
_STATE_RULE = (
    "Use action_states for a separately evidenced transition or structured role binding. Represent the same event state once."
)
_STATE_REPAIR = (
    "For an ordinary completed event, use the state fields on its event entity. Do not repeat that completion "
    "in action_states, under just the verb, or on the target entity or its identifier. A shorter quote does not "
    "describe another event. Use action_states for a distinct, separately evidenced transition or a required "
    "structured role binding. When that record already carries the state for the same event, leave the entity "
    "state unset (none with null evidence fields). Before returning, check that each grounded event occurrence "
    "and state are emitted once across both locations, while keeping genuinely distinct events and transitions."
)
_COMPLETION_BINDING_REPAIR = (
    " Bind each completion to the exact occurrence of its event entity's full mention. When using entity "
    "state, set completed only on that event entity. The "
    "state_anchor is the exact predicate or completion cue. The state_evidence must quote the complete event "
    "mention and that cue at the selected occurrence, even when the target evidence uses a different span. "
    "For a separate action_states record, use the same full event mention as action_anchor_quote and preserve "
    "the required state evidence. For a named event, use the words or identifier that name the event itself."
)


def _with_system(contract: RegisteredPromptContract, system: str) -> RegisteredPromptContract:
    updated = contract.model_copy(update={"system_template": system})
    digest = prompt_registration_digest(updated, updated.runtime_registration)
    return updated.model_copy(update={"registration_digest": digest})


def _containment_example(examples):
    directed_examples = list(examples)
    sources = [index for index, message in enumerate(examples) if message["role"] == "user"
               and message["content"] == "Faro, la biblioteca, está en el edificio Marea."]
    if len(sources) != 1:
        raise ValueError("The expected Spanish containment demonstration is missing or ambiguous")
    index = sources[0] + 1
    answer = examples[index]
    graph = json.loads(answer["content"])
    if answer["role"] != "assistant" or [edge["predicate"] for edge in graph["relationships"]] != ["located_at"]:
        raise ValueError("The expected Spanish containment demonstration has changed")
    graph["relationships"][0]["predicate"] = "located_in"
    directed_examples[index] = {**answer, "content": json.dumps(graph, ensure_ascii=False, separators=(",", ":"))}
    return tuple(directed_examples)


def relationship_closure_baseline(contract: RegisteredPromptContract, examples: tuple[dict[str, str], ...]):
    original = contract.system_template
    if original.count(_LOCATION_EXAMPLE) != 1 or original.count(_REFERENCE_RULE) != 1:
        raise ValueError("The source-first Luna baseline no longer has the expected relationship rules")
    refined = original.replace(_LOCATION_EXAMPLE, _RELATIONSHIPS + _RELATIONSHIP_CONTRAST, 1)
    refined = refined.replace(_REFERENCE_RULE, _EVENT_CLOSURE, 1)
    return _with_system(contract, refined), _containment_example(examples)


def coordinated_extraction_prompt(contract: RegisteredPromptContract) -> RegisteredPromptContract:
    original = contract.system_template
    if original.count(_EVENT_CLOSURE) != 1 or original.count(_BROAD_TYPE_RULE) != 1:
        raise ValueError("The refined relationship baseline no longer has the expected event and type rules")
    coordinated = original.replace(_EVENT_CLOSURE, _EVENT_CLOSURE + _COORDINATED_EVENTS, 1)
    coordinated = coordinated.replace(_BROAD_TYPE_RULE, _BROAD_TYPE_RULE + _SOURCE_TYPE_EVIDENCE, 1)
    return _with_system(contract, coordinated)


def variants(contract: RegisteredPromptContract, examples: tuple[dict[str, str], ...], *, workflow: str = WORKFLOW):
    """Build candidate prompt assets over the selected comparison control."""
    original = contract.system_template
    if workflow == UNCERTAIN_EVENT_WORKFLOW:
        return {UNCERTAIN_EVENT_VARIANT: (contract, uncertain_event_examples(examples))}
    if workflow == RELATIONSHIP_EXAMPLES_WORKFLOW:
        return {RELATIONSHIP_EXAMPLES_VARIANT: (contract, relationship_examples(examples))}
    if workflow == RELATIONSHIP_FOLLOWUP_WORKFLOW:
        anchor = _RELATIONSHIP_EVIDENCE_TRIM_RULE
        if original.count(anchor) != 1:
            raise ValueError("The relationship baseline no longer has the expected evidence insertion point")
        revised = original.replace(anchor, anchor + _REPEATED_EVENT_ANCHOR_RULE, 1)
        return {EVENT_ANCHOR_VARIANT: (_with_system(contract, revised), examples),
                STANDING_RELATIONSHIP_VARIANT: (contract, standing_relationship_examples(examples))}
    if workflow == REPEATED_EVENT_BINDING_WORKFLOW:
        revised = original
        for anchor, addition in (
            (_RELATIONSHIP_ANCHOR_UNIQUENESS, _REPEATED_RELATIONSHIP_ANCHOR),
            (_STATE_ANCHOR_UNIQUENESS, _REPEATED_STATE_ANCHOR),
        ):
            if original.count(anchor) != 1:
                raise ValueError("The standing baseline no longer has the expected anchor guidance")
            revised = revised.replace(anchor, anchor + addition, 1)
        return {REPEATED_EVENT_BINDING_VARIANT: (_with_system(contract, revised), examples)}
    if workflow == ASSIGNMENT_TYPING_WORKFLOW:
        anchor = _STATE_ANCHOR_UNIQUENESS
        if original.count(anchor) != 1:
            raise ValueError("The standing baseline no longer has the expected state guidance")
        revised = original.replace(anchor, f"{_FUTURE_ASSIGNMENT_RULE} {anchor}", 1)
        return {FUTURE_ASSIGNMENT_VARIANT: (_with_system(contract, revised), examples),
                CONTEXTUAL_TYPING_VARIANT: (contract, contextual_entity_examples(examples))}
    if workflow == ENGLISH_ASSIGNMENT_EDITS_WORKFLOW:
        planned = planned_assignment_examples(examples)
        citation, acceptance = english_assignment_example_variants(planned)
        return {PLANNED_GRAPH_VARIANT: (contract, planned),
                SCHEDULE_CITATION_VARIANT: (contract, citation),
                ACCEPTED_RESPONSIBILITY_VARIANT: (contract, acceptance)}
    if workflow in (PLANNED_GRAPH_TYPING_WORKFLOW, PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW):
        candidates = {PLANNED_GRAPH_VARIANT: (contract, planned_assignment_examples(examples))}
        if workflow == PLANNED_GRAPH_TYPING_WORKFLOW:
            candidates[TYPE_SPECIFICITY_VARIANT] = (contract, type_specificity_examples(examples))
        return candidates
    if workflow in SPAN_CONTROL_WORKFLOWS:
        anchor, addition = ((_RELATIONSHIP_EVIDENCE_TRIM_RULE, _TARGET_EVIDENCE_SENTENCE)
                            if workflow == TARGET_EVIDENCE_WORKFLOW else (_EVENT_SPAN_REFINEMENT, _TARGET_CITATION_ONLY_RULE))
        if original.count(anchor) != 1:
            raise ValueError("The span baseline no longer has the expected citation insertion point")
        revised = original.replace(anchor, anchor + addition, 1)
        variant, = COMPARISON_VARIANTS[workflow]
        return {variant: (_with_system(contract, revised), examples)}
    if workflow in EVENT_EVALUATION_WORKFLOWS:
        span_rule = _SHARED_TARGET_REPAIR if workflow == EVENT_INTEGRITY_WORKFLOW else _EVENT_SPAN_REFINEMENT
        state_rule = _STATE_REPAIR
        if workflow == EVENT_EVIDENCE_WORKFLOW:
            span_rule += _TARGET_CITATION_REPAIR
            state_rule += _COMPLETION_BINDING_REPAIR
        corrected = original
        for previous, replacement in (
            (_SHARED_TARGET_RULE, span_rule), (_DENIAL_RULE, _DENIAL_REPAIR), (_STATE_RULE, state_rule),
        ):
            if corrected.count(previous) != 1:
                raise ValueError("The coordinated baseline no longer has the expected evidence and state rules")
            corrected = corrected.replace(previous, replacement, 1)
        variant, = COMPARISON_VARIANTS[workflow]
        return {variant: (_with_system(contract, corrected), examples)}
    if workflow == COORDINATION_WORKFLOW:
        return {COORDINATION_VARIANT: (coordinated_extraction_prompt(contract), examples)}
    if workflow == CLOSURE_WORKFLOW:
        return {CLOSURE_VARIANT: relationship_closure_baseline(contract, examples)}
    if original.count(SOURCE_TYPE_GUIDANCE) != 1 or original.count(_LOCATION_EXAMPLE) != 1:
        raise ValueError("The source-first Luna baseline no longer has the expected guidance")

    directed_examples = _containment_example(examples)
    specific = _with_system(contract, original.replace(SOURCE_TYPE_GUIDANCE, SOURCE_TYPE_GUIDANCE + _TYPE_CONTRAST, 1))
    directed = _with_system(contract, original.replace(_LOCATION_EXAMPLE, _RELATIONSHIPS, 1))
    return {"specific-types": (specific, examples), "relationship-semantics": (directed, directed_examples)}
