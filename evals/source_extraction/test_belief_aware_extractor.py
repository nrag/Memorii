"""Direct-class evals for each seam and the complete read-only prototype."""

from datetime import date, timedelta

import pytest
from belief_extractor_eval_fixture import (
    ASSET,
    EVENT,
    NOW,
    OLD_STAFF,
    ORIGIN,
    REPORTER,
    SCOPE,
    STAFF,
    TASK,
    GraphFixture,
    class_under_test,
    evidence,
    identity_match,
    message,
    ref,
)
from belief_extractor_eval_notes import NOTES, SCHEDULE_DAY, entity, envelope, nested_relation, relation
from in_memory_belief_graph import InMemoryBeliefGraph

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    EffectiveInterval,
    EntityProposal,
    IdentityCoverage,
    IdentityRead,
    PriorAssessment,
    PriorProposition,
    PropositionCoverage,
    PropositionKey,
    ProviderDispatchBounds,
    ReadContext,
    ResolvedRelationship,
    ResolvedStage,
    ScalarValue,
    SourceDiagnostics,
    SourceEntity,
    SourceRelationship,
    SourceSpan,
    SourceStage,
)


@pytest.fixture(params=NOTES, ids=lambda note: note.language)
def note(request):
    return request.param


def _main(note, text=None, *, inverse=False, polarity="positive", extra_entities=(), extra_edges=()):
    text = note.lead if text is None else text
    actor, task = ((2, 1) if inverse else (1, 2))
    edge = relation(
        "has_lead" if inverse else "leads", actor, task, text,
        note.inverse_anchor if inverse else note.lead_anchor, polarity=polarity,
    )
    return envelope(
        (entity(1, note.person, "person"), entity(2, note.task, "task"), *extra_entities),
        (edge, *extra_edges),
    )


def _schedule(note, text=None, *, literal=SCHEDULE_DAY, predicate="scheduled_for"):
    text = note.schedule if text is None else text
    return envelope(
        (entity(1, note.event, "event"), entity(2, literal, "time_expression")),
        (relation(predicate, 1, 2, text, note.schedule_anchor),),
    )


def _correction(note):
    text = note.correction
    return envelope(
        (entity(1, note.person, "person"), entity(2, note.prior_person, "person"), entity(3, note.task, "task")),
        corrections=({
            "id": "lead-correction", "assertion_quote": text, "anchor_quote": note.replacement_anchor,
            "corrected": nested_relation("lead-before", "leads", 2, 3, text, note.replacement_anchor),
            "replacement": nested_relation("lead-after", "leads", 1, 3, text, note.replacement_anchor),
        },),
    )


def _withdrawal(note):
    text = note.withdrawal
    return envelope(
        (entity(1, note.person, "person"), entity(2, note.task, "task")),
        retractions=({
            "id": "lead-withdrawal", "assertion_quote": text, "anchor_quote": note.withdrawal_anchor,
            "retracted": nested_relation("lead-withdrawn", "leads", 1, 2, text, note.lead_anchor),
        },),
    )


def _action(note, *, completed):
    text = note.completed if completed else note.planned
    anchor = note.completion_anchor if completed else note.plan_anchor
    occurrence_day = "2027-05-16" if completed else "2027-05-18"
    return envelope(
        (
            entity(1, note.person, "person"), entity(2, note.event, "event"),
            entity(3, note.target, "equipment", occurrence=2), entity(4, occurrence_day, "time_expression"),
        ),
        actions=({
            "id": "inspection-state", "logical_action_id": "event:inspection-candidate",
            "action_anchor_quote": note.event, "assertion_quote": text,
            "state_label": "completed" if completed else "planned", "state_anchor_quote": anchor,
            "roles": [
                {"label": "performer", "endpoint_kind": "actor", "mention_ids": ["1"],
                 "grounding_quotes": [note.person]},
                {"label": "work_target", "endpoint_kind": "object", "mention_ids": ["3"],
                 "grounding_quotes": [f"{note.target} K-3"]},
            ],
            "temporal_quotes": [occurrence_day],
        },),
    )


def _prior_lead(*, actor=OLD_STAFF, lifecycle="active", prior_evidence=None, polarity="positive",
                start=NOW - timedelta(days=3)):
    return PriorProposition(
        proposition_id="claim:lead", version_id="version:17", scope=SCOPE,
        subject_id=actor, predicate="leads", object=ref(TASK), polarity=polarity,
        interval=EffectiveInterval.current(start), lifecycle=lifecycle, status="supported",
        evidence=(prior_evidence or evidence("evidence:lead"),),
        slot="task_lead", slot_anchor_id=TASK, slot_value=ref(actor),
    )


def _lead_graph(prior):
    return GraphFixture(
        propositions=lambda key: PropositionCoverage(
            key=key, status="complete", propositions=(prior,) if key.slot == "task_lead" else (),
        ),
    )


def _calls(control, label):
    return [value for action, value in control.events if action == label]


def _assert_span(span, text, quote):
    assert span.quote == quote
    assert text[span.start:span.end] == quote
    assert span.end - span.start == len(quote)


def test_same_message_proposes_changes_against_different_in_memory_graphs(note):
    raw = _main(note)
    sut, _ = class_under_test(note, raw, raw, raw, _correction(note))
    source = message(note)
    match = _prior_lead(actor=STAFF)
    competitor = _prior_lead()
    identities = (identity_match(STAFF, "E-28"), identity_match(OLD_STAFF, "E-17"), identity_match(TASK, "T-14"))
    empty = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW)
    existing, conflicting = (
        InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW, known_at=NOW - timedelta(days=1),
                            identities=identities, propositions=(prior,))
        for prior in (match, competitor)
    )

    added = sut.extract(source, empty)
    attached = sut.extract(source, existing)
    disputed = sut.extract(source, conflicting)
    new, = added.relationships
    same, = attached.relationships
    other, = disputed.relationships

    assert {item.disposition for item in added.entities} == {"create"}
    assert {item.disposition for item in attached.entities} == {"link"}
    assert new.disposition == "add"
    assert (same.disposition, same.subject, same.object) == ("attach_evidence", ref(STAFF), ref(TASK))
    assert same.attachment_target is not None and same.attachment_target.version_id == match.version_id
    assert other.disposition == "review" and other.assessment.projected_status == "disputed"
    assert new.span == same.span == other.span
    corrected = sut.extract(message(note, note.correction, source_id="note:explicit-correction"), conflicting)
    correction, = (item for item in corrected.relationships if item.disposition == "correct")
    assert correction.correction_target is not None
    assert correction.correction_target.version_id == competitor.version_id
    snapshot = existing.open_snapshot(scope=SCOPE, as_of=source.observed_at)
    row, = existing.read_propositions(
        snapshot=snapshot, keys=(PropositionKey(anchor_id=TASK, slot="task_lead"),),
    ).rows
    assert row.propositions == (match,)
    still_old, = conflicting.read_propositions(
        snapshot=conflicting.open_snapshot(scope=SCOPE, as_of=source.observed_at),
        keys=(PropositionKey(anchor_id=TASK, slot="task_lead"),),
    ).rows
    assert still_old.propositions == (competitor,)


def test_in_memory_graph_rejects_cross_scope_and_matches_an_empty_read():
    known_at = NOW
    graph = InMemoryBeliefGraph(scope=SCOPE, clock=lambda: NOW, known_at=known_at,
                                identities=(identity_match(STAFF, "E-28"),))
    with pytest.raises(OSError, match="cut_unavailable"):
        graph.open_snapshot(scope="different-workspace", as_of=NOW)
    with pytest.raises(OSError, match="cut_unavailable"):
        graph.open_snapshot(scope=SCOPE, as_of=NOW - timedelta(seconds=1))
    original = graph.open_snapshot(scope=SCOPE, as_of=NOW)
    newest = graph.open_snapshot(scope=SCOPE, as_of=NOW)
    with pytest.raises(OSError, match="snapshot_unavailable"):
        graph.read_propositions(snapshot=original, keys=())
    row, = graph.read_propositions(
        snapshot=newest, keys=(PropositionKey(anchor_id=TASK, slot="task_lead"),),
    ).rows
    assert row.status == "complete" and row.propositions == ()


def test_source_stage_exact_mentions_open_labels_and_mixed_rejection(note):
    raw = _main(
        note,
        extra_entities=(entity(3, note.person, "out-of-domain:role", occurrence=2),),
        extra_edges=(relation("custom-role-7", 1, 2, note.lead, note.lead_anchor),),
    )
    sut, control = class_under_test(note, raw)
    stage = sut.extract_source(message(note))
    assert stage.outcome == "partial"
    assert _calls(control, "sdk") == [note.lead] and _calls(control, "stanza") == []
    assert [(row.proposed_type, row.span.quote) for row in stage.entities] == [
        ("person", note.person), ("task", note.task),
    ]
    for member in stage.entities:
        _assert_span(member.span, note.lead, member.span.quote)
    assert [(row.predicate, row.qualification) for row in stage.relationships] == [
        ("leads", "qualified"), ("custom-role-7", "unverified"),
    ]
    assert any(row.member_id == "entity:3" for row in (*stage.source_diagnostics.members, *stage.unresolved))


@pytest.mark.parametrize("claimed", ("positive", "negative"))
def test_source_stage_checks_quoted_polarity(note, claimed):
    sut, _ = class_under_test(note, _main(note, note.denial, polarity=claimed))
    stage = sut.extract_source(message(note, note.denial))
    claims = [row for row in stage.relationships if row.qualification == "qualified"]
    assert [row.polarity for row in claims] == (["negative"] if claimed == "negative" else [])
    if claims:
        _assert_span(claims[0].span, note.denial, note.denial)
    else:
        assert stage.outcome == "partial" and stage.unresolved


def test_source_stage_wrong_direction_cannot_be_qualified(note):
    raw = _main(note)
    raw["relationships"][0].update(subject_id=2, object_id=1)
    sut, _ = class_under_test(note, raw)
    result = sut.extract_source(message(note))
    assert not any(row.qualification == "qualified" for row in result.relationships)
    assert result.outcome == "partial"


@pytest.mark.parametrize(
    "scenario,outcome,expect_bounds,stanza_calls",
    [
        ("abstain", "source_only", (1, 1), 0),
        ("all-invalid", "partial", (1, 1), 0),
        ("malformed", "unavailable", (1, 1), 0),
        ("missing-credentials", "unavailable", (0, 0), 0),
        ("forbidden-source", "unavailable", (0, 0), 0),
        ("wrong-digest", "unavailable", (0, 0), 0),
        ("revoked-after-failure", "unavailable", (1, 1), 0),
        ("indeterminate", "unavailable", (1, 2), 0),
        ("empty-fallback", "source_only", (3, 3), 1),
        ("unavailable-fallback", "unavailable", (3, 3), 0),
        ("fallback", "complete", (3, 3), 1),
    ],
)
def test_source_stage_dispatch_outcomes(note, scenario, outcome, expect_bounds, stanza_calls):
    raw = {
        "abstain": [envelope()],
        "all-invalid": [envelope((entity(1, "invented actor", "person"),))],
        "malformed": ["malformed"],
        "missing-credentials": [],
        "forbidden-source": [],
        "wrong-digest": [],
        "revoked-after-failure": ["failed"],
        "indeterminate": ["failed", "in_progress"],
        "empty-fallback": ["failed"] * 3,
        "unavailable-fallback": ["failed"] * 3,
        "fallback": ["failed"] * 3,
    }[scenario]
    sut, control = class_under_test(
        note, *raw, credentials=scenario != "missing-credentials",
        authorized=scenario != "forbidden-source",
        revoke_after=1 if scenario == "revoked-after-failure" else None,
        empty_analyzer=scenario == "empty-fallback",
    )
    source = message(note)
    if scenario == "wrong-digest":
        source = source.model_copy(update={"digest": "0" * 64})
    if scenario == "unavailable-fallback":
        source = source.model_copy(update={"language": "und"})
    stage = sut.extract_source(source)
    assert stage.outcome == outcome
    assert (stage.provider_dispatch_bounds.lower, stage.provider_dispatch_bounds.upper) == expect_bounds
    assert len(_calls(control, "sdk")) == expect_bounds[1]
    assert len(_calls(control, "stanza")) == stanza_calls
    if scenario == "all-invalid":
        assert tuple(stage.entities) == () and any(item.member_id == "entity:1" for item in stage.source_diagnostics.members)
    if scenario == "fallback":
        assert [item.span.quote for item in stage.entities] == [note.person]
        assert [kind for kind, _ in control.events if kind in {"sdk", "stanza"}] == [
            "sdk", "sdk", "sdk", "stanza",
        ]
    if scenario == "revoked-after-failure":
        kinds = [kind for kind, _ in control.events]
        assert kinds == ["permit", "sdk", "permit"]
        assert [(item.outcome, item.dispatched) for item in stage.source_diagnostics.dispatches] == [
            ("retryable_failure", True), ("denied", False),
        ]


@pytest.mark.parametrize("predicate", ("scheduled_for", "scheduled_occurrence"))
def test_source_stage_exact_calendar_argument_before_reader(note, predicate):
    sut, _ = class_under_test(note, _schedule(note, predicate=predicate))
    source = sut.extract_source(message(note, note.schedule))
    relationship, = source.relationships
    assert relationship.qualification == "qualified"
    typed_day = ScalarValue(kind="date", value=date(2027, 5, 19))
    _assert_span(relationship.span, note.schedule, note.schedule)
    if predicate == "scheduled_occurrence":
        assert relationship.interval == EffectiveInterval.calendar_day(date(2027, 5, 19))
        assert any(member.literal == typed_day for member in source.entities)
    else:
        assert relationship.object == typed_day


@pytest.mark.parametrize("iso", (False, True))
def test_source_stage_does_not_guess_unqualified_calendar_date(note, iso):
    text = note.schedule.replace(SCHEDULE_DAY, "2027-02-29") if iso else note.relative
    value = "2027-02-29" if iso else ("tomorrow" if note.language == "en" else "mañana")
    sut, _ = class_under_test(note, _schedule(note, text, literal=value))
    source = sut.extract_source(message(note, text))
    assert source.outcome == "partial"
    assert not any(isinstance(row.object, ScalarValue) for row in source.relationships)


def test_reader_stage_separate_identity_existence_and_type(note):
    sut, _ = class_under_test(note, _main(note))
    source = sut.extract_source(message(note))
    for independently_typed in (False, True):
        def identity(key, independently_typed=independently_typed):
            if key.distinguishing_key == "E-28":
                match = identity_match(STAFF, "E-28", known_type="person" if independently_typed else None)
            else:
                match = identity_match(TASK, "T-14", known_type="task")
            return IdentityCoverage(key=key, status="complete", matches=(match,))
        graph = GraphFixture(identities=identity)
        resolved = sut.resolve(source, graph)
        first, _ = resolved.entities
        assert first.identity == "linked" and first.reference == ref(STAFF)
        assert first.existence.status == "supported"
        assert first.type_assessment.status == ("supported" if independently_typed else "insufficient")
        assert _evidence_ids(first.identity_evidence) == {"identity:person:inez"}
        assert _evidence_ids(first.existence.evidence) == {"exists:person:inez"}
        assert _evidence_ids(first.type_assessment.evidence) == (
            {"type:person:inez"} if independently_typed else set()
        )
        lookup = graph.calls[1][1]
        assert {key.distinguishing_key for key in lookup} == {"E-28", "T-14"}


@pytest.mark.parametrize("inverse", (False, True))
def test_reader_stage_slot_anchor_is_canonical_and_omits_candidate_value(note, inverse):
    raw = _main(note, note.inverse, inverse=True) if inverse else _main(note)
    sut, _ = class_under_test(note, raw)
    source = sut.extract_source(message(note, note.inverse if inverse else note.lead))
    graph = _lead_graph(_prior_lead())
    resolved = sut.resolve(source, graph)
    key, = graph.calls[-1][1]
    assert (key.anchor_id, key.slot, key.value, key.interval) == (
        TASK, "task_lead", None, EffectiveInterval.current(NOW),
    )
    relationship, = resolved.relationships
    assert (relationship.subject, relationship.object) == (
        (ref(TASK), ref(STAFF)) if inverse else (ref(STAFF), ref(TASK))
    )


def _evidence_ids(refs):
    return {item.evidence_id for item in refs}


def test_reader_stage_missing_key_does_not_withhold_an_independent_sibling(note):
    second_text = note.lead.replace("T-14", "T-77").replace("E-28", "E-77").replace(note.person, "Cleo Silva")
    text = f"{note.lead} {second_text}"
    raw = _main(
        note,
        extra_entities=(entity(3, "Cleo Silva", "person"), entity(4, "T-77", "task")),
        extra_edges=(relation("leads", 3, 4, second_text, note.lead_anchor),),
    )
    def entities(key):
        identities = {"E-28": STAFF, "E-77": "person:cleo", "T-14": TASK, "T-77": "task:witness"}
        identity = identities[key.distinguishing_key]
        match = identity_match(identity, key.distinguishing_key)
        return IdentityCoverage(key=key, status="complete", matches=(match,))

    def only_one_key(key):
        return PropositionCoverage(key=key, status="complete") if key.anchor_id == TASK else None

    sut, _ = class_under_test(note, raw)
    source = sut.extract_source(message(note, text))
    graph = GraphFixture(identities=entities, propositions=only_one_key)
    resolved = sut.resolve(source, graph)
    assert {key.anchor_id for key in graph.calls[-1][1]} == {TASK, "task:witness"}
    result = sut.assess(resolved)
    assert [(row.disposition, row.assessment.projected_status) for row in result.relationships] == [
        ("add", "supported"), ("review", "insufficient"),
    ]
    assert result.outcome == "partial"


@pytest.mark.parametrize("failure", ("foreign-scope", "wrong-token", "expired"))
def test_reader_stage_rejects_tainted_or_expired_view(note, failure):
    def props(key):
        nonlocal moments
        if failure == "expired":
            moments = NOW + timedelta(days=1)
        return PropositionCoverage(key=key, status="complete", propositions=(_prior_lead(actor="opaque:secret"),))

    moments = NOW
    sut, _ = class_under_test(note, _main(note), clock=lambda: moments)
    graph = GraphFixture(
        propositions=props, reply_scope="workspace:other" if failure == "foreign-scope" else SCOPE,
        reply_token="snapshot:wrong" if failure == "wrong-token" else "snapshot:73",
    )
    source = sut.extract_source(message(note))
    result = sut.assess(sut.resolve(source, graph))
    assert result.outcome == "partial" and "opaque:secret" not in repr(result)
    assert result.relationships[0].disposition == "review"
    if failure == "expired":
        assert all(row.identity != "linked" for row in result.entities)


@pytest.mark.parametrize("lifecycle", ("active", "invalidated", "retracted"))
def test_belief_stage_lifecycle_with_same_origin_interval_and_prior_version(note, lifecycle):
    sut, _ = class_under_test(note, _main(note))
    source = sut.extract_source(message(note))
    resolved = sut.resolve(source, _lead_graph(_prior_lead(lifecycle=lifecycle)))
    result = sut.assess(resolved)
    claim, = result.relationships
    _assert_span(claim.span, note.lead, note.lead)
    assert claim.assessment.projected_status == ("disputed" if lifecycle == "active" else "supported")
    assert claim.assessment.independent_support == 1
    assert claim.assessment.independent_oppose == (1 if lifecycle == "active" else 0)
    assert _evidence_ids(claim.assessment.opposing) == ({"evidence:lead"} if lifecycle == "active" else set())
    assert _evidence_ids(claim.assessment.contextual) >= ({"evidence:lead"} if lifecycle != "active" else set())
    assert [(row.proposition_id, row.version_id) for row in claim.compared] == [("claim:lead", "version:17")]
    assert claim.disposition == ("review" if lifecycle == "active" else "add")


@pytest.mark.parametrize("origin_is_distinct", (False, True))
def test_belief_stage_copies_cannot_add_independent_origins(note, origin_is_distinct):
    sut, _ = class_under_test(note, _main(note))
    source = sut.extract_source(message(note))
    recorded = evidence("evidence:lead") if origin_is_distinct else evidence("evidence:lead", origin=ORIGIN)
    resolved = sut.resolve(source, _lead_graph(_prior_lead(actor=STAFF, prior_evidence=recorded)))
    claim, = sut.assess(resolved).relationships
    assert (claim.assessment.prior_status, claim.assessment.projected_status) == ("supported", "supported")
    assert claim.assessment.independent_support == (2 if origin_is_distinct else 1)
    assert claim.assessment.independent_oppose == 0
    assert claim.disposition == "attach_evidence"
    assert _evidence_ids(claim.assessment.supporting) <= _evidence_ids(claim.evidence) | {"evidence:lead"}


@pytest.mark.parametrize("upstream", (False, True))
def test_belief_stage_attributed_claim_uses_attested_upstream_after_binding(note, upstream):
    raw = envelope(
        (entity(1, note.person, "person"), entity(2, note.task, "task"), entity(3, note.reporter, "person")),
        (relation(
            "leads", 1, 2, note.reported, note.lead_anchor, commitment="reported", attribution=3,
        ),),
    )
    sut, _ = class_under_test(note, raw)
    origin = AttestedOrigin(
        origin_id="origin:field-reporter", occurrence_id="report:17",
        actor_id=REPORTER, source_class="staff",
    ) if upstream else None
    source = sut.extract_source(message(note, note.reported, actor="user:forwarder", origin=origin))
    claim, = sut.assess(sut.resolve(source, GraphFixture())).relationships
    assert claim.basis == "attributed" and claim.attributed_to == ref(REPORTER)
    _assert_span(claim.attribution_span, note.reported, note.reporter)
    _assert_span(claim.span, note.reported, note.reported)
    assert claim.assessment.projected_status == ("supported" if upstream else "insufficient")
    assert claim.assessment.independent_support == int(upstream)
    assert claim.disposition == ("add" if upstream else "review")


@pytest.mark.parametrize("authorized", (False, True))
def test_belief_stage_only_authorized_explicit_correction_targets_prior_version(note, authorized):
    sut, _ = class_under_test(note, _correction(note))
    actor = "user:coordinator" if authorized else "user:observer"
    source = sut.extract_source(message(note, note.correction, actor=actor))
    result = sut.assess(sut.resolve(source, _lead_graph(_prior_lead())))
    target, = [claim for claim in result.relationships if claim.subject == ref(STAFF)]
    assert target.disposition == ("correct" if authorized else "review")
    if authorized:
        assert (target.correction_target.proposition_id, target.correction_target.version_id) == (
            "claim:lead", "version:17",
        )
    else:
        assert target.correction_target is None
    assert all(row.subject != ref(OLD_STAFF) or row.disposition == "review" for row in result.relationships)


@pytest.mark.parametrize("completed", (False, True))
def test_belief_stage_one_hop_requires_completed_work_and_bound_same_occurrence(note, completed):
    text = note.completed if completed else note.planned
    sut, _ = class_under_test(note, _action(note, completed=completed))
    source = sut.extract_source(message(note, text))
    resolved = sut.resolve(source, GraphFixture())
    result = sut.assess(resolved)
    inferred = [row for row in result.relationships if row.basis == "inferred"]
    if not completed:
        assert not inferred
        assert any(row.predicate == "action_state" for row in result.relationships)
        return
    claim, = inferred
    assert (claim.subject, claim.predicate, claim.object, claim.disposition) == (
        ref(STAFF), "has_worked_on", ref(ASSET), "review",
    )
    assert claim.inference.rule == "completed_occurrence_work_target"
    premises = {row.member_id: row for row in result.relationships if row.basis != "inferred"}
    assert {premises[key].predicate for key in claim.inference.premise_ids} == {
        "action_state", "performed_by", "work_target",
    }
    assert all(item.span is not None for item in claim.inference.evidence)


def test_prototype_path_en_es_back_to_back_claims_with_real_class(note):
    raw = [
        _main(note), _main(note, note.inverse, inverse=True),
        _main(note, note.denial, polarity="negative"),
        _correction(note), _withdrawal(note), _schedule(note),
    ]
    sut, control = class_under_test(note, *raw)
    texts = (note.lead, note.inverse, note.denial, note.correction, note.withdrawal, note.schedule)
    expected = ("add", "review", "review", "correct", "review", "review")
    schedule_prior = PriorProposition(
        proposition_id="claim:schedule", version_id="version:old-schedule", scope=SCOPE, subject_id=EVENT,
        predicate="scheduled_for", object=ScalarValue(kind="date", value=date(2027, 5, 20)),
        polarity="positive", interval=EffectiveInterval.current(NOW - timedelta(days=1)),
        evidence=(evidence("evidence:schedule"),), slot="schedule", slot_anchor_id=EVENT,
        slot_value=ScalarValue(kind="date", value=date(2027, 5, 20)),
    )
    results = []
    for position, text in enumerate(texts):
        if position == 0:
            graph = GraphFixture()
        elif position == 5:
            graph = GraphFixture(
                propositions=lambda key: PropositionCoverage(key=key, status="complete", propositions=(schedule_prior,)),
            )
        else:
            prior = _prior_lead(actor=STAFF if position == 2 else OLD_STAFF)
            graph = _lead_graph(prior)
        result = sut.extract(message(note, text, source_id=f"note:sequence-{position}"), graph)
        results.append(result)
        relation = next(row for row in result.relationships if row.span.quote == text and row.subject != ref(OLD_STAFF))
        assert relation.disposition == expected[position]
        _assert_span(relation.span, text, text)
        assert (result.provider_dispatch_bounds.lower, result.provider_dispatch_bounds.upper) == (1, 1)
        assert result.read_context.snapshot.token == "snapshot:73"
    assert _calls(control, "sdk") == list(texts) and _calls(control, "stanza") == []
    assert results[0].outcome == results[1].outcome == "complete"
    assert results[1].relationships[0].assessment.projected_status == "disputed"
    assert results[2].relationships[0].polarity == "negative"
    assert not any(row.correction_target for row in results[4].relationships)
    scheduled, = results[5].relationships
    assert scheduled.object == ScalarValue(kind="date", value=date(2027, 5, 19))
    assert scheduled.assessment.projected_status == "disputed"
    assert _evidence_ids(scheduled.assessment.opposing) == {"evidence:schedule"}


@pytest.mark.parametrize("mode", ("new-value", "new-anchor", "no-distinguishing-key"))
def test_reader_stage_canonical_and_prospective_local_anchors(note, mode):
    def identity(key):
        if (mode, key.distinguishing_key) in {("new-value", "E-28"), ("new-anchor", "T-14")}:
            matches = ()
        elif mode == "no-distinguishing-key" and key.name == note.person:
            matches = (identity_match(STAFF, key.name, formal_name=key.name),)
        else:
            identity = STAFF if key.name == note.person else TASK
            matches = (identity_match(identity, key.distinguishing_key),)
        return IdentityCoverage(key=key, status="complete", matches=matches)

    if mode == "no-distinguishing-key":
        sut, _ = class_under_test(note)
        labeled = _labeled_source(note)
        person, task = labeled.entities
        source = labeled.model_copy(update={
            "entities": (person.model_copy(update={"distinguishing_key": None}), task),
        })
    else:
        sut, _ = class_under_test(note, _main(note))
        source = sut.extract_source(message(note))
    graph = GraphFixture(
        identities=identity,
        propositions=lambda key: PropositionCoverage(key=key, status="complete", propositions=(_prior_lead(),)),
    )
    result = sut.assess(sut.resolve(source, graph))
    claim, = result.relationships
    if mode == "new-value":
        assert claim.subject.kind == "local" and claim.object == ref(TASK)
        assert claim.assessment.projected_status == "disputed"
        key, = graph.calls[-1][1]
        assert key.slot == "task_lead" and key.anchor_id == TASK and key.value is None
    elif mode == "new-anchor":
        assert claim.subject == ref(STAFF) and claim.object.kind == "local"
        assert claim.disposition == "add" and claim.assessment.projected_status == "supported"
        assert not any(call == "propositions" for call, _ in graph.calls)
    else:
        assert claim.subject.kind == "local" and claim.disposition == "review"
        assert result.entities[0].identity == "unresolved"


def test_belief_stage_rejects_ineligible_same_name_origin_and_temporal_miss(note):
    prior = _prior_lead().model_copy(update={
        "interval": EffectiveInterval(
            precision="timestamp", start=NOW - timedelta(days=3), end=NOW - timedelta(days=1),
        ),
    })
    sut, _ = class_under_test(note, _main(note), _main(note))
    stage = sut.extract_source(message(note))
    claim, = sut.assess(sut.resolve(stage, _lead_graph(prior))).relationships
    assert claim.assessment.projected_status == "supported" and claim.assessment.independent_oppose == 0
    assert _evidence_ids(claim.assessment.contextual) >= {"evidence:lead"}
    stage = sut.extract_source(message(note, origin=None))
    claim, = sut.assess(sut.resolve(stage, GraphFixture())).relationships
    assert claim.assessment.projected_status == "insufficient" and claim.disposition == "review"


class FixtureConsumer:
    """Checks handoff preconditions and records only test-local observations."""

    def __init__(self, token, target):
        self.token = token
        self.target = target
        self.seen = set()

    def take_correction(self, result):
        correction, = [row for row in result.relationships if row.disposition == "correct"]
        source_version = result.source.source_id, result.source.revision, result.source.digest
        if (
            result.source.scope != SCOPE or result.read_context.snapshot.token != self.token
            or correction.correction_target is None or correction.correction_target.version_id != self.target
            or source_version in self.seen
        ):
            return False
        self.seen.add(source_version)
        return True


def test_prototype_path_correction_handoff_is_versioned_and_source_bound(note):
    sut, _ = class_under_test(note, _correction(note))
    result = sut.extract(message(note, note.correction), _lead_graph(_prior_lead()))
    assert FixtureConsumer("snapshot:74", "version:17").take_correction(result) is False
    assert FixtureConsumer("snapshot:73", "version:18").take_correction(result) is False
    consumer = FixtureConsumer("snapshot:73", "version:17")
    assert consumer.take_correction(result)
    assert consumer.take_correction(result) is False


def _labeled_source(note):
    def span(quote):
        start = note.lead.index(quote)
        return SourceSpan(start=start, end=start + len(quote), quote=quote)

    return SourceStage(
        message=message(note), outcome="complete", source_diagnostics=SourceDiagnostics(),
        provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0),
        entities=(
            SourceEntity(member_id="lead", span=span(note.person), proposed_type="person", distinguishing_key="E-28"),
            SourceEntity(member_id="task", span=span(note.task), proposed_type="task", distinguishing_key="T-14"),
        ),
        relationships=(SourceRelationship(
            member_id="lead-edge", span=span(note.lead), subject_member_id="lead", predicate="leads", object="task",
            qualification="qualified", reason="labeled semantics", interval=EffectiveInterval.current(NOW),
            slot="task_lead", slot_anchor="object",
        ),),
    )


def test_reader_stage_can_take_independently_labeled_source_candidates(note):
    sut, control = class_under_test(note)
    graph = GraphFixture()
    resolved = sut.resolve(_labeled_source(note), graph)
    candidate, = resolved.relationships
    assert candidate.endpoints_qualified and candidate.comparison_status == "complete"
    assert (candidate.subject, candidate.object) == (ref(STAFF), ref(TASK))
    assert candidate.comparison_key == PropositionKey(
        anchor_id=TASK, slot="task_lead", interval=EffectiveInterval.current(NOW),
    )
    assert not control.events


def test_belief_stage_can_take_independently_labeled_resolved_claims(note):
    sut, control = class_under_test(note)
    source = _labeled_source(note)
    claim, = source.relationships
    labeled = ResolvedStage(
        source=source,
        read_context=ReadContext(
            scope=SCOPE, status="complete", snapshot=GraphFixture().open_snapshot(scope=SCOPE, as_of=NOW),
        ),
        entities=tuple(
            EntityProposal(
                member_id=entity.member_id, span=entity.span, proposed_type=entity.proposed_type,
                reference=ref(entity_id), identity="linked", disposition="link",
                existence=PriorAssessment(status="insufficient"), type_assessment=PriorAssessment(status="insufficient"),
            )
            for entity, entity_id in zip(source.entities, (STAFF, TASK), strict=True)
        ),
        relationships=(ResolvedRelationship(
            source=claim, subject=ref(STAFF), object=ref(TASK), endpoints_qualified=True,
            comparison_key=PropositionKey(anchor_id=TASK, slot="task_lead", interval=EffectiveInterval.current(NOW)),
            comparison_status="complete", prior=(_prior_lead(),),
        ),),
    )
    assessed, = sut.assess(labeled).relationships
    assert assessed.disposition == "review"
    assert assessed.assessment.projected_status == "disputed"
    assert _evidence_ids(assessed.assessment.opposing) == {"evidence:lead"}
    assert len(assessed.assessment.supporting) == 1
    assert not control.events


def test_reader_stage_validates_nested_scope_even_on_reconstructed_reply(note):
    class TaintedGraph(GraphFixture):
        def resolve_entities(self, *, snapshot, keys):
            supplied = identity_match(STAFF, "E-28").model_dump()
            supplied["identity_evidence"][0]["scope"] = "workspace:foreign"
            supplied["identity_evidence"][0]["evidence_id"] = "protected:foreign-source"
            complete = IdentityCoverage.model_construct(key=keys[0], status="complete", matches=(supplied,))
            return IdentityRead.model_construct(scope=SCOPE, token=snapshot.token, rows=(complete,))

    sut, _ = class_under_test(note)
    resolved = sut.resolve(_labeled_source(note), TaintedGraph())
    assert resolved.read_context.status == "unavailable"
    assert "protected:foreign-source" not in repr(resolved)
    assert all(row.identity == "unresolved" for row in resolved.entities)


def test_belief_stage_exact_source_version_replay_is_review_only(note):
    source = message(note)
    recorded = evidence(
        "evidence:prior-copy", source_id=source.source_id, actor=source.actor_id, origin=source.origin,
    ).model_copy(update={"digest": source.digest})
    sut, _ = class_under_test(note, _main(note))
    stage = sut.extract_source(source)
    resolved = sut.resolve(stage, _lead_graph(_prior_lead(actor=STAFF, prior_evidence=recorded)))
    claim, = sut.assess(resolved).relationships
    assert claim.assessment.projected_status == "supported"
    assert claim.assessment.independent_support == 1
    assert claim.disposition == "review"


def test_belief_stage_distinct_occurrences_from_one_origin_are_not_independent_origins(note):
    later_observation = AttestedOrigin(origin_id=ORIGIN.origin_id, occurrence_id="observation:follow-up")
    recorded = evidence("evidence:lead", origin=later_observation)
    sut, _ = class_under_test(note, _main(note))
    stage = sut.extract_source(message(note))
    claim, = sut.assess(sut.resolve(stage, _lead_graph(_prior_lead(actor=STAFF, prior_evidence=recorded)))).relationships
    assert claim.assessment.independent_support == 1
    assert len(claim.assessment.supporting) == 2


def test_belief_stage_does_not_attach_assertion_to_hypothetical_prior(note):
    earlier = _prior_lead(actor=STAFF).model_copy(update={"modality": "hypothetical"})
    sut, _ = class_under_test(note, _main(note))
    stage = sut.extract_source(message(note))
    claim, = sut.assess(sut.resolve(stage, _lead_graph(earlier))).relationships
    assert claim.assessment.projected_status == "supported"
    assert claim.disposition == "add"
    assert _evidence_ids(claim.assessment.contextual) == {"evidence:lead"}


@pytest.mark.parametrize("field", ("model", "digest"))
def test_source_stage_rejects_mismatched_egress_permit(note, field):
    sut, control = class_under_test(note, permit_mismatch=field)
    result = sut.extract_source(message(note))
    assert result.outcome == "unavailable"
    assert (result.provider_dispatch_bounds.lower, result.provider_dispatch_bounds.upper) == (0, 0)
    assert result.source_diagnostics.reason == "provider_egress_denied"
    assert [kind for kind, _ in control.events] == ["permit"]


def test_prototype_path_completed_action_and_planned_control(note):
    sut, control = class_under_test(note, _action(note, completed=True), _action(note, completed=False))
    observed = sut.extract(message(note, note.completed), GraphFixture())
    planned = sut.extract(message(note, note.planned, source_id="note:planned"), GraphFixture())
    assert _calls(control, "sdk") == [note.completed, note.planned]
    assert [row.predicate for row in observed.relationships if row.basis == "inferred"] == ["has_worked_on"]
    assert not any(row.basis == "inferred" for row in planned.relationships)
    inferred = next(row for row in observed.relationships if row.basis == "inferred")
    assert (inferred.subject, inferred.object, inferred.disposition) == (ref(STAFF), ref(ASSET), "review")
    _assert_span(inferred.span, note.completed, note.completed)


def test_prototype_path_confirmed_failures_use_local_fallback_once(note):
    sut, control = class_under_test(note, "failed", "failed", "failed")
    graph = GraphFixture()
    result = sut.extract(message(note), graph)
    assert result.source_diagnostics.origin == "stanza"
    assert (result.provider_dispatch_bounds.lower, result.provider_dispatch_bounds.upper) == (3, 3)
    assert _calls(control, "stanza") == [note.language]
    person, = result.entities
    _assert_span(person.span, note.lead, note.person)
    assert person.identity == "unresolved" and person.reference.kind == "local"
    assert result.relationships == ()


def test_prototype_path_denied_source_has_no_provider_or_graph_reads(note):
    sut, control = class_under_test(note, authorized=False)
    graph = GraphFixture()
    result = sut.extract(message(note), graph)
    assert result.outcome == "unavailable"
    assert result.entities == result.relationships == ()
    assert graph.calls == control.events == []


def test_reader_stage_calendar_value_does_not_verify_the_provider_type(note):
    raw = _schedule(note)
    raw["entities"][1]["type"] = "machine"
    sut, _ = class_under_test(note, raw)
    source = sut.extract_source(message(note, note.schedule))
    result = sut.assess(sut.resolve(source, GraphFixture()))
    calendar, = [row for row in result.entities if row.literal is not None]
    assert calendar.literal == ScalarValue(kind="date", value=date(2027, 5, 19))
    assert calendar.proposed_type == "machine"
    assert calendar.existence.status == "supported" and calendar.type_assessment.status == "insufficient"


@pytest.mark.parametrize("shape", ("unrelated-value", "wrong-orientation", "inverse-verified"))
def test_reader_stage_prior_slot_metadata_must_bind_actual_roles(note, shape):
    if shape == "unrelated-value":
        prior = _prior_lead().model_copy(update={"slot_value": ref(STAFF)})
    elif shape == "wrong-orientation":
        prior = _prior_lead().model_copy(update={"subject_id": TASK, "object": ref(STAFF), "slot_value": ref(STAFF)})
    else:
        prior = _prior_lead().model_copy(update={"subject_id": TASK, "predicate": "has_lead", "object": ref(OLD_STAFF)})
    sut, _ = class_under_test(note, _main(note))
    stage = sut.extract_source(message(note))
    resolved = sut.resolve(stage, _lead_graph(prior))
    claim, = sut.assess(resolved).relationships
    if shape == "inverse-verified":
        assert claim.assessment.projected_status == "disputed"
        assert _evidence_ids(claim.assessment.opposing) == {"evidence:lead"}
    else:
        assert resolved.relationships[0].comparison_status == "incomplete"
        assert (claim.assessment.projected_status, claim.disposition) == ("insufficient", "review")
        assert claim.compared == () and claim.assessment.opposing == ()


def test_belief_stage_attachment_names_exact_prior_among_contextual_competitors(note):
    existing = _prior_lead(actor=STAFF)
    contextual = _prior_lead(prior_evidence=evidence("evidence:visitor", source_class="guest")).model_copy(update={
        "proposition_id": "claim:contextual", "version_id": "version:contextual",
    })
    graph = GraphFixture(propositions=lambda key: PropositionCoverage(
        key=key, status="complete", propositions=(existing, contextual),
    ))
    sut, _ = class_under_test(note, _main(note))
    source = sut.extract_source(message(note))
    claim, = sut.assess(sut.resolve(source, graph)).relationships
    assert claim.disposition == "attach_evidence"
    assert {item.proposition_id for item in claim.compared} == {"claim:lead", "claim:contextual"}
    assert (claim.attachment_target.proposition_id, claim.attachment_target.version_id) == (
        "claim:lead", "version:17",
    )
    assert _evidence_ids(claim.assessment.contextual) == {"evidence:visitor"}


@pytest.mark.parametrize("same_interval", (False, True))
def test_belief_stage_uses_graph_premises_only_for_the_same_occurrence_time(note, same_interval):
    sut, _ = class_under_test(note, _action(note, completed=True))
    analyzed = sut.extract_source(message(note, note.completed))
    state, = [row for row in analyzed.relationships if row.predicate == "action_state"]
    labeled = analyzed.model_copy(update={"relationships": (state,)})

    def read(key):
        if key.predicate not in {"performed_by", "work_target"}:
            return PropositionCoverage(key=key, status="complete")
        value = ref(STAFF if key.predicate == "performed_by" else ASSET)
        day = 16 if same_interval or key.predicate == "performed_by" else 20
        prior = PriorProposition(
            proposition_id=f"claim:{key.predicate}", version_id="version:recorded", scope=SCOPE,
            subject_id=EVENT, predicate=key.predicate, object=value, polarity="positive",
            interval=EffectiveInterval.calendar_day(date(2027, 5, day)),
            evidence=(evidence(f"evidence:{key.predicate}"),),
        )
        return PropositionCoverage(key=key, status="complete", propositions=(prior,))

    result = sut.assess(sut.resolve(labeled, GraphFixture(propositions=read)))
    derived = [row for row in result.relationships if row.basis == "inferred"]
    if same_interval:
        claim, = derived
        assert set(claim.inference.premise_ids) == {
            state.member_id, "claim:performed_by", "claim:work_target",
        }
        assert _evidence_ids(claim.inference.evidence) >= {"evidence:performed_by", "evidence:work_target"}
    else:
        assert not derived
        assert any(item.reason == "inference_premise_time_mismatch" for item in result.unresolved)


def test_prototype_path_does_not_infer_from_disputed_performer(note):
    def read(key):
        if key.predicate != "performed_by":
            return PropositionCoverage(key=key, status="complete")
        prior = PriorProposition(
            proposition_id="claim:performer-denial", version_id="version:1", scope=SCOPE,
            subject_id=EVENT, predicate="performed_by", object=ref(STAFF), polarity="negative",
            interval=EffectiveInterval.calendar_day(date(2027, 5, 16)),
            evidence=(evidence("evidence:performer-denial"),),
        )
        return PropositionCoverage(key=key, status="complete", propositions=(prior,))

    sut, _ = class_under_test(note, _action(note, completed=True))
    result = sut.extract(message(note, note.completed), GraphFixture(propositions=read))
    performer, = [row for row in result.relationships if row.predicate == "performed_by"]
    assert performer.assessment.projected_status == "disputed"
    assert _evidence_ids(performer.assessment.opposing) == {"evidence:performer-denial"}
    assert all(row.basis != "inferred" for row in result.relationships)
