# Controlled feasibility witness for the authored business worlds

Run from the extraction worktree using the project Python 3.12
environment. This read-only test extracts exact authored EN and ES
messages via the existing direct class and controlled SDK. It supplies
typed predecessor states as diagnostic inputs. It tests class feasibility
for these source forms without implementing history replay, fixture
admission or a scorer. No provider credentials, live calls, Stanza models
or production writes are used.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=memorii:evals/source_extraction \
  python -W error - <<'WORLD_PROBE'
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from belief_extractor_eval_fixture import (
    EVENT, NOW, OLD_STAFF, REPORTER, SCOPE, STAFF, TASK, GraphFixture,
    class_under_test, evidence, identity_match, message, ref,
)
from belief_extractor_eval_notes import NOTES
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EffectiveInterval, IdentityCoverage, PriorProposition, PropositionCoverage, ScalarValue,
)
from test_belief_aware_extractor import _action, _correction, _lead_graph, _main, _prior_lead, _schedule

worlds = Path("docs/design/belief_extractor_worlds.md").read_text()
pairs = {}
for line in worlds.splitlines():
    if line.startswith("| 2027-"):
        delivery, en, es, *_ = (part.strip() for part in line.split("|")[1:])
        pairs[delivery] = {"en": en, "es": es}

for base in NOTES:
    language = base.language
    row = pairs["2027-05-21, Inez, role correction"][language]
    note = replace(base, person="Inez Valdés", correction=row)
    raw = _correction(note)
    sut, _ = class_under_test(note, raw, raw, raw)
    source = message(note, row)
    correction = [
        sut.extract(source, graph).relationships[0].disposition
        for graph in (_lead_graph(_prior_lead()), _lead_graph(_prior_lead(actor=REPORTER)), GraphFixture())
    ]
    assert correction == ["correct", "review", "review"], correction

    def identities(key):
        return IdentityCoverage(key=key, status="complete", matches=(
            (identity_match(EVENT, "L-8", known_type="event"),) if key.distinguishing_key == "L-8" else ()
        ))

    def schedule_graph(day):
        value = ScalarValue(kind="date", value=date(2027, 5, day))
        prior = PriorProposition(
            proposition_id="claim:press-date", version_id="version:press-date", scope=SCOPE,
            subject_id=EVENT, predicate="scheduled_for", object=value, polarity="positive",
            interval=EffectiveInterval.current(NOW - timedelta(days=1)), lifecycle="active",
            status="supported", evidence=(evidence("evidence:board"),), slot="schedule",
            slot_anchor_id=EVENT, slot_value=value,
        )
        return GraphFixture(identities=identities, propositions=lambda key: PropositionCoverage(
            key=key, status="complete", propositions=(prior,) if key.slot == "schedule" else (),
        ))

    row = pairs["2027-05-18, Mateo, independent floor check"][language]
    event = "carton run" if language == "en" else "tirada de estuches"
    note = replace(base, event=event, schedule=row)
    raw = _schedule(note)
    sut, _ = class_under_test(note, raw, raw, raw)
    source = message(note, row)
    schedules = [sut.extract(source, graph).relationships[0] for graph in (
        schedule_graph(19), schedule_graph(20), GraphFixture(identities=identities),
    )]
    dispositions = [item.disposition for item in schedules]
    assert dispositions == ["attach_evidence", "review", "add"], dispositions
    assert schedules[1].assessment.projected_status == "disputed"

    def role_graph(coverage):
        def identity(key):
            if key.distinguishing_key == "T-43":
                return IdentityCoverage(key=key, status="complete", matches=(
                    identity_match(TASK, "T-43", known_type="task"),
                ))
            if coverage == "missing":
                return None
            matches = (identity_match("person:local-alex", "E-41", known_type="person"),)
            return IdentityCoverage(key=key, status="complete", matches=matches if coverage == "linked" else ())
        return GraphFixture(identities=identity)

    row = pairs["2027-06-09, Daniela, survey handoff"][language]
    note = replace(base, person="Alex Rivera", task="T-43", lead=row)
    raw = _main(note)
    sut, _ = class_under_test(note, raw, raw, raw)
    source = message(note, row)
    roles = [sut.extract(source, role_graph(coverage)) for coverage in ("linked", "empty", "missing")]
    entities = [result.entities[0].disposition for result in roles]
    changes = [result.relationships[0].disposition for result in roles]
    assert entities == ["link", "create", "unresolved"], entities
    assert changes == ["add", "add", "review"], changes
    print(language, "Meridian", correction, "Larkspur", dispositions, "Harborlight", entities, changes)

    # These exact lines must provide anchors from complete empty reads, not a seeded cast.
    empty = lambda: GraphFixture(identities=lambda key: IdentityCoverage(key=key, status="complete"))
    for delivery, name, task, key, polarity in (
        ("2027-05-17, Maya, earlier visit roster", "Nerea Solís", "T-12", "E-17", "positive"),
        ("2027-05-17, Inez, dispatch intake check", "Jules Okafor", "T-14", "T-14", "negative"),
        ("2027-06-07, Daniela, survey intake check", "Brooks Lee", "T-43", "T-43", "negative"),
    ):
        row = pairs[delivery][language]
        note = replace(base, person=name, task=task, lead=row)
        sut, _ = class_under_test(note, _main(note, polarity=polarity))
        graph = empty()
        outcome = sut.extract(message(note, row), graph)
        assert (outcome.relationships[0].qualification, outcome.relationships[0].disposition) == ("qualified", "add")
        assert any(key == read_key.distinguishing_key for kind, values in graph.calls if kind == "entities" for read_key in values)
        assert all(item.disposition == "create" for item in outcome.entities)

    for delivery, name, event_en, event_es, asset_en, asset_es, asset_id, day, completed in (
        ("2027-05-20, Inez, dispatch plan", "Jules Okafor", "cable swap", "sustitución del cable", "projector", "proyector", "P-17", "2027-05-20", False),
        ("2027-05-20, Jules, field report", "Jules Okafor", "cable swap", "sustitución del cable", "projector", "proyector", "P-17", "2027-05-20", True),
        ("2027-05-17, Pilar, tentative work plan", "Mateo Cruz", "carton run", "tirada de estuches", "press", "equipo de impresión", "M-3", "2027-05-18", False),
        ("2027-05-18, Mateo, delayed previous-job report", "Mateo Cruz", "proof run", "tirada de prueba", "press", "equipo de impresión", "M-3", "2027-05-16", True),
    ):
        row = pairs[delivery][language]
        clause, boundary, _ = row.partition(". ")
        clause += "." if boundary else ""
        event = event_en if language == "en" else event_es
        asset = asset_en if language == "en" else asset_es
        note = replace(base, person=name, event=event, target=asset, completed=clause, planned=clause)
        raw = _action(note, completed=completed)
        raw["entities"][2]["occurrence"] = 1
        raw["entities"][3]["quote"] = day
        raw["action_states"][0]["roles"][1]["grounding_quotes"] = [f"{asset} {asset_id}"]
        raw["action_states"][0]["temporal_quotes"] = [day]
        sut, _ = class_under_test(note, raw)
        graph = empty()
        outcome = sut.extract(message(note, row), graph)
        state, = [item for item in outcome.relationships if item.predicate == "action_state"]
        assert (state.qualification, state.disposition, state.span.quote) == ("qualified", "add", clause), outcome
        assert any(item.span.quote == event and item.disposition == "create" for item in outcome.entities), outcome
        expected_key = "P-18" if name == "Jules Okafor" else "L-7" if completed else "L-8"
        assert any(expected_key == read_key.distinguishing_key for kind, values in graph.calls if kind == "entities" for read_key in values)

    # Evaluate the alternate case why, not only its shared review disposition.
    row = pairs["2027-05-21, Inez, role correction"][language]
    note = replace(base, person="Inez Valdés", correction=row)
    raw = _correction(note)
    sut, _ = class_under_test(note, raw, raw, raw)
    correction_effects = []
    for actor in (OLD_STAFF, REPORTER, None):
        graph = GraphFixture() if actor is None else _lead_graph(_prior_lead(actor=actor))
        def learned_identity(key):
            entity = {"E-17": OLD_STAFF, "T-14": TASK}.get(key.distinguishing_key)
            matches = () if entity is None else (identity_match(entity, key.distinguishing_key),)
            return IdentityCoverage(key=key, status="complete", matches=matches)
        graph.identities = learned_identity
        outcome = sut.extract(message(note, row), graph)
        reason = outcome.relationships[0].disposition
        if actor == OLD_STAFF:
            assert reason == "correct" and outcome.relationships[0].subject.kind == "local"
            assert outcome.entities[0].disposition == "create"
        else:
            assert reason == "review"
            assert any(item.reason == "correction_target_or_authority_unverified" for item in outcome.unresolved), outcome
        assert any(kind == "propositions" for kind, _ in graph.calls)
        correction_effects.append(reason)

    def check_later(note, raw, row, with_prior, other, expected, version):
        sut, _ = class_under_test(note, raw, raw)
        later = message(note, row, source_id="note:later")
        accepted = sut.extract(later, with_prior).relationships[0]
        alternate = sut.extract(later, other).relationships[0]
        assert accepted.disposition == "attach_evidence" and accepted.attachment_target.version_id == version
        assert alternate.disposition == expected

    row = pairs["2027-05-24, Maya, warranty lead check"][language]
    note = replace(base, person="Inez Valdés", lead=row)
    successor = _prior_lead(actor=STAFF).model_copy(update={"version_id": "version:admitted-successor"})
    check_later(note, _main(note), row, _lead_graph(successor), _lead_graph(_prior_lead()), "review", successor.version_id)

    row = pairs["2027-05-19, Pilar, artwork handoff board check"][language]
    note = replace(base, event="carton run" if language == "en" else "tirada de estuches", schedule=row)
    check_later(note, _schedule(note), row, schedule_graph(19), GraphFixture(identities=identities), "add", "version:press-date")

    row = pairs["2027-06-10, Rosa, inspection handoff verification"][language]
    note = replace(base, person="Alex Rivera", task="T-43", lead=row)
    alex = _prior_lead(actor="person:local-alex").model_copy(update={"version_id": "version:survey-lead"})
    old_denial = _prior_lead(actor="person:brooks", polarity="negative").model_copy(update={
        "proposition_id": "claim:brooks-denial", "version_id": "version:brooks-denial",
    })
    same = role_graph("linked")
    same.propositions = lambda key: PropositionCoverage(key=key, status="complete", propositions=(alex, old_denial))
    no_handoff = role_graph("linked")
    no_handoff.propositions = lambda key: PropositionCoverage(key=key, status="complete", propositions=(old_denial,))
    check_later(note, _main(note), row, same, no_handoff, "add", alex.version_id)
    print(language, "four exact qualified work rows, three exact bootstrap anchors,", correction_effects, "three distinct later attachment contrasts")
WORLD_PROBE
```

Both languages returned:

| World | Observed results |
| --- | --- |
| Meridian | Correct / review / review against matching / other / absent prior lead. |
| Larkspur | Attach evidence / disputed review / add against equivalent / competing / absent prior schedule. |
| Harborlight | Link / create / unresolved for linked / complete empty / missing scoped coverage. Relationship outputs add / add / review. |

The extended witness also establishes three bootstrap anchors and all
four authored planned/completed work forms (including L-8 and the
separate L-7) in both languages with complete empty reads. All three
later steps attach to the exact modeled versions. With the decisive
prior effect missing, Meridian goes to review and both other worlds
add the first corresponding fact. The Meridian correction supports an
unseeded grounded replacement and the alternate arms report the
target/authority qualification reason after a proposition read.

The observer scope and modeled predecessors are injected by the
existing test seam. This witness does not prove end-to-end reconstruction
of these predecessors, exact gold alignment, foreign tenant isolation
through a new fixture, temporal support for all narrative requests, or
Luna and Stanza quality. Source SHA-256 from the actual dirty checkout:

| File | SHA-256 |
| --- | --- |
| memorii/memorii/core/semantic_ingestion/belief_entity_extractor.py | e7ae00d8bca978a7ebd077e3236963b2559ed7704765874de6be58ab3b1517b1 |
| memorii/memorii/core/semantic_ingestion/belief_entity_contracts.py | e75475ba2d3f39db1ef25ec50927383f1cf1282c2cea431ebfee9fd9a4ddc872 |
| memorii/memorii/core/semantic_ingestion/belief_entity_reader.py | c9f0261e8f5227ebc066194499502a03937b1001bd868ff88db09a979f618f5d |
| memorii/memorii/core/semantic_ingestion/belief_entity_assessment.py | 9f971d157cfff6c065706e75dcc951ce8fc4b066d16dae50a5a181f388863428 |
| memorii/memorii/core/semantic_ingestion/belief_entity_qualification.py | 2f26c1ecdf607fcfd07b5b653f0c38a15ad5f39ead7686affc59598e7be4c739 |
| evals/source_extraction/belief_extractor_eval_fixture.py | 235ffd6a92c186226d0ad8b24a302590e2b96b38ef03670bb760700a68b7c62f |
| evals/source_extraction/belief_extractor_eval_notes.py | 1123877b3de81fd1834781175d9e2613e28492ad902f96d74cf2b6c7b1687c04 |
| evals/source_extraction/test_belief_aware_extractor.py | 429153b2b82fcdcd8f99f62ab30319b019d0a9548f85272787f92e3af9b85b58 |
