# Controlled cold-start slice and evidence bounds

From the extraction worktree, run the command with the project Python
3.12 environment. It uses the existing controlled SDK and direct class.
For each world and language it takes two exact messages from the new
historical source tables, runs the first against an empty typed reader,
and projects just that one qualified ADD and its own evidence into a
tiny experimental reader. The second sees this admitted version or a
new empty reader for the omitted variant. The witness uses the
existing calibration test scope and processing clock, and does not
implement the full authored time or run the rest of the business
history. There are no production fixtures or live provider calls.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=memorii:evals/source_extraction \
  python -W error - <<'WORLD_PREFIX_PROBE'
from dataclasses import replace
from pathlib import Path

from belief_extractor_eval_fixture import GraphFixture, SCOPE, class_under_test, message, ref
from belief_extractor_eval_notes import NOTES
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin, EntityReference, IdentityCoverage, IdentityMatch,
    PriorAssessment, PriorProposition, PropositionCoverage,
)
from test_belief_aware_extractor import _main, _schedule

history = Path("docs/design/belief_extractor_world_histories.md").read_text()
rows = {}
for line in history.splitlines():
    if line.startswith("| 2027-"):
        delivery, en, es, *_ = (field.strip() for field in line.split("|")[1:])
        assert delivery not in rows
        rows[delivery] = {"en": en, "es": es}


def cold():
    return GraphFixture(identities=lambda key: IdentityCoverage(key=key, status="complete"))


def carry_one(graph, first):
    """Publish one qualified class result only in this bounded diagnostic."""
    claim, = first.relationships
    assert claim.disposition == "add" and claim.qualification == "qualified"
    members = {
        item.span.quote: item for item in first.entities if item.disposition == "create"
    }
    canonical = {}
    identities = {}
    for stage, keys in graph.calls:
        if stage != "entities":
            continue
        for key in keys:
            item = members.get(key.name)
            if item is None:
                continue
            assert key.distinguishing_key and item.reference and item.evidence
            entity_id = f"learned:{key.distinguishing_key}"
            canonical[item.reference] = ref(entity_id)
            identities[key.distinguishing_key] = IdentityMatch(
                entity_id=entity_id, scope=SCOPE, matched_identifier=key.distinguishing_key,
                match_kind="identifier", verified=True, identity_evidence=item.evidence,
                existence=PriorAssessment(status="supported", evidence=item.evidence),
            )
    subject = canonical[claim.subject]
    value = canonical[claim.object] if isinstance(claim.object, EntityReference) else claim.object
    slot, anchor, candidate = (
        ("task_lead", value.entity_id, subject) if claim.predicate == "leads"
        else ("schedule", subject.entity_id, value)
    )
    assert claim.evidence and all(item.source_id == first.source.source_id for item in claim.evidence)
    prior = PriorProposition(
        proposition_id=f"learned:{slot}:{anchor}", version_id=f"version:{slot}:{anchor}",
        scope=SCOPE, subject_id=subject.entity_id, predicate=claim.predicate, object=value,
        interval=claim.interval, polarity=claim.polarity, evidence=claim.evidence,
        slot=slot, slot_anchor_id=anchor, slot_value=candidate,
    )

    def read_identity(key):
        match = identities.get(key.distinguishing_key)
        return IdentityCoverage(key=key, status="complete", matches=() if match is None else (match,))

    def read_claim(key):
        matches = (prior,) if key.slot == prior.slot and key.anchor_id == prior.slot_anchor_id else ()
        return PropositionCoverage(key=key, status="complete", propositions=matches)

    return GraphFixture(identities=read_identity, propositions=read_claim), prior


def check(base, company, authored_first, authored_later, note, emit):
    first_text = rows[authored_first][base.language]
    later_text = rows[authored_later][base.language]
    raw_first = emit(note, first_text)
    raw_later = emit(note, later_text)
    sut, _ = class_under_test(note, raw_first, raw_later, raw_later)
    initial_message = message(
        note, first_text, source_id=f"note:{company}-initial",
        origin=AttestedOrigin(origin_id=f"origin:{company}-initial", occurrence_id="observation:initial"),
    )
    check_message = message(
        note, later_text, source_id=f"note:{company}-check",
        origin=AttestedOrigin(origin_id=f"origin:{company}-check", occurrence_id="observation:check"),
    )
    initial_graph = cold()
    initial = sut.extract(initial_message, initial_graph)
    learned_graph, prior = carry_one(initial_graph, initial)
    repeat, = sut.extract(check_message, learned_graph).relationships
    without_first, = sut.extract(check_message, cold()).relationships
    assert repeat.disposition == "attach_evidence" and repeat.attachment_target.version_id == prior.version_id
    assert repeat.assessment.independent_support == 2
    assert {item.source_id for item in repeat.assessment.supporting} == {
        initial_message.source_id, check_message.source_id,
    }
    assert without_first.disposition == "add" and without_first.attachment_target is None
    print(base.language, company, "add / sourced attach / add with first omitted")


for base in NOTES:
    is_en = base.language == "en"
    check(
        base, "meridian", "2027-04-29, Maya, service log", "2027-05-05, Samir, independent roster check",
        replace(base, person="Nerea Solís", task="T-11"), _main,
    )
    check(
        base, "larkspur", "2027-05-03, Pilar, Cedar board", "2027-05-04, Mateo, independent floor check",
        replace(base, event="sample run" if is_en else "tirada de muestras"),
        lambda note, source: _schedule(note, source, literal="2027-05-05"),
    )
    check(
        base, "harborlight", "2027-05-21, Daniela, previous survey dispatch",
        "2027-05-26, Priya, independent survey roster check",
        replace(base, person="Rosa Vega", task="T-29"), _main,
    )
WORLD_PREFIX_PROBE
```

All six realizations returned **add / attach to the exact version with
two independent origins / add when the first message is omitted**.
The proof derives the target and evidence from actual outputs, with
only the two known comparison mappings in the witness. A later
implementation must verify the full typed consumer, distinct scopes,
ordered checkpoints, invalid branches and broader profile coverage.
The [prior controlled witness](../belief-business-worlds/controlled-probe.md)
records the eight exact extractor support-file hashes used by both
probes and the preserved incident comparison.
