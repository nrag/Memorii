"""A scoped event must be independently supported inside its own clause."""

from memorii.core.semantic_ingestion.source_clause_capability import SourceClauseContextV1
from memorii.core.semantic_ingestion.source_clause_event_observation import observe_clause_event
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventRolePattern,
    EventStatePattern,
    SourceEventSelection,
)
from tests.unit.core.semantic_ingestion.test_source_clause_evidence import _case


def _values(**options):
    values = _case(**options)
    bundle = values["bundle"]
    marker = EventStatePattern(state="done", marker_lemmas=("repaired",), marker_pos=("VERB",), on_event_head=True)

    def lane(analysis):
        return EventLanePolicy(analyzer_manifest_digest=analysis.analyzer_manifest_digest,
            analyzer_fingerprint=analysis.analyzer_fingerprint, event_pos=("VERB",),
            allowed_dependencies=("nsubj", "obj", "root"), forbidden_lemmas=("if", "never", "not"),
            forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
            terminal_punctuation=(".",), roles=(EventRolePattern(role="actor", dependencies=("nsubj",)),
                EventRolePattern(role="target", dependencies=("obj",))), states=(marker,))

    chosen = values["selection"]
    selection = SourceEventSelection.create(capability_digest=chosen.capability_digest,
        source_id=chosen.source_id, source_digest=chosen.source_digest,
        preparation_fingerprint=chosen.preparation_fingerprint, segment_id=chosen.segment_id,
        language_route_digest=chosen.language_route_digest, stanza=lane(bundle.stanza.analysis),
        spacy=lane(bundle.spacy.analysis))
    clause = SourceClauseContextV1(selection=chosen, bundle=bundle, pack=values["pack"])
    return dict(source=values["source"], fact=values["fact"], proposal=values["proposal"],
        lane_results=values["lane_results"], clause_context=clause, selection=selection, bundle=bundle)


def test_positive_event_survives_unrelated_negative_or_reported_sibling():
    for options in ({}, {"sibling_negated": True}, {"sibling_report": True}):
        evidence = observe_clause_event(**_values(**options))
        assert evidence is not None
        event = evidence.observation
        assert (event.event.quote, event.assertion.quote, event.state.state) == ("repaired", "Lina repaired Orion", "done")
        assert {(role.role, role.participant.quote) for role in event.roles} == {("actor", "Lina"), ("target", "Orion")}


def test_negated_target_reversed_roles_or_foreign_raw_source_is_withheld():
    assert observe_clause_event(**_values(target_negated=True)) is None
    assert observe_clause_event(**_values(reverse=True)) is None
    values = _values()
    selection = values["selection"]
    values["selection"] = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}), "source_id": "foreign"})
    assert observe_clause_event(**values) is None


def test_ambiguous_or_one_sided_markers_do_not_invent_a_state():
    values = _values()
    selection = values["selection"]
    rival = EventStatePattern(state="planned", marker_lemmas=("repaired",), marker_pos=("VERB",), on_event_head=True)
    ambiguous = selection.stanza.model_copy(update={"states": (*selection.stanza.states, rival)})
    values["selection"] = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}), "stanza": ambiguous})
    result = observe_clause_event(**values)
    assert result is not None and result.observation.state is None

    values = _values()
    selection = values["selection"]
    values["selection"] = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}),
        "spacy": selection.spacy.model_copy(update={"states": ()})})
    result = observe_clause_event(**values)
    assert result is not None and result.observation.state is None


def test_event_policy_and_analyzer_identity_cannot_be_bypassed():
    values = _values()
    selection = values["selection"]
    bad_policy = selection.stanza.model_copy(update={"forbidden_lemmas": ("if", "never", "not", "repaired")})
    values["selection"] = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}), "stanza": bad_policy})
    assert observe_clause_event(**values) is None

    values = _values()
    selection = values["selection"]
    bad_lane = selection.stanza.model_copy(update={"analyzer_fingerprint": "a" * 64})
    values["selection"] = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}), "stanza": bad_lane})
    assert observe_clause_event(**values) is None


def test_mutating_policies_without_a_new_selection_digest_is_denied():
    values = _values()
    selected = values["selection"]
    changed = EventStatePattern(state="planned", marker_lemmas=("repaired",), marker_pos=("VERB",), on_event_head=True)
    values["selection"] = selected.model_copy(update={
        "stanza": selected.stanza.model_copy(update={"states": (changed,)}),
        "spacy": selected.spacy.model_copy(update={"states": (changed,)}),
    })
    assert values["selection"].selection_digest == selected.selection_digest
    assert observe_clause_event(**values) is None
