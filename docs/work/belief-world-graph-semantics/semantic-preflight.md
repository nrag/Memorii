# Opening graph semantic preflight

Run from the extraction worktree using the project Python 3.12.
This is a deterministic authoring witness. It verifies the source and
request byte identities and reuses the exact historical structural
preflight with the single additive fixture modality `conditional`.
The literal semantic checks pin representative corrections and
negative examples. Independent review assesses entailment and
completeness against the bilingual source text. No model, storage
or production execution is involved.

```sh
python -W error - <<'SEMANTIC_PREFLIGHT'
import re
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

previous = Path("docs/work/belief-world-incident-graphs/graph-preflight.md")
baseline = previous.read_bytes()
assert sha256(baseline).hexdigest() == "f0845a7ffff7583815e9443f03843687390c6b9aa11bfe34f37e2d7d393323cd"
recipe, = re.findall(r"^python -W error - <<'GRAPH_VALIDATION'\n(.*?)\nGRAPH_VALIDATION$", baseline.decode(), re.M | re.S)
previous_modalities = '{"asserted", "planned", "reported", "tentative"}'
assert recipe.count(previous_modalities) == 1
recipe = recipe.replace(previous_modalities, '{"asserted", "planned", "reported", "tentative", "conditional"}')
probe = {}
exec(compile(recipe, str(previous), "exec"), probe)
graphs = probe["graphs"]
rows = probe["rows"]

expected = {"meridian": (19, 80, 38), "larkspur": (24, 81, 37), "harborlight": (19, 90, 36)}
for world, fixture in graphs.items():
    links = {(source["catalog"], source["delivery"]) for source in fixture["sources"].values()}
    cursor = rows[world, fixture["checkpoint"]["through_delivery"]][1]
    prefix = {(kind, label) for (owner, label), (kind, idx, _) in rows.items()
              if world == owner and (kind == "cold_history" or idx <= cursor)}
    assert links == prefix, world
    assert (len(fixture["entities"]), len(fixture["claims"]), len(links)) == expected[world], world
    assert sum(row["predicate"] == "owns" for row in fixture["claims"]) == 1
    assert sum(row["predicate"] == "member_of_team" for row in fixture["claims"]) == 5
    assert not any(row["predicate"] == "employee_count" for row in fixture["claims"])
    used = set()
    for row in fixture["entities"] + fixture["claims"]:
        ev = row["evidence"] + row.get("external_key", {}).get("evidence", [])
        used.update(item["source"] for item in ev)
    assert used == set(fixture["sources"])
    print(f"{world}: all {len(prefix)} opening deliveries referenced; five scoped team relationships")

def find(fixture, claim):
    return next(row for row in fixture["claims"] if row["id"] == claim)

def semantics(fixture):
    world = fixture["world"]
    g = lambda claim: find(fixture, claim)
    sources = fixture["sources"]
    for row in fixture["entities"] + fixture["claims"]:
        assert len({json.dumps(cite, sort_keys=True) for cite in row["evidence"]}) == len(row["evidence"]), row["id"]

    def expect(claim, *, predicate=None, contains=None, basis=None, modality=None, state=None, polarity=None, deliver=None):
        actual = g(claim)
        for field, expected_value in (("predicate", predicate), ("basis", basis), ("modality", modality),
                                      ("state", state), ("polarity", polarity)):
            if expected_value is not None:
                assert actual[field] == expected_value, (claim, field, actual[field])
        if contains is not None:
            assert contains in actual["object"]["value"], (claim, contains)
        if deliver is not None:
            assert any(sources[ev["source"]]["delivery"] == deliver for ev in actual["evidence"]), claim

    if world == "meridian":
        names = {n["id"]: n["name"] for n in fixture["entities"]}
        assert names["prior-roster"] == "Task T-11" and names["previous-visit"] == "Task T-12"
        expect("dome-projector", basis="derived", state="historical")
        assert g("dome-projector")["subject"] == "sensor-check"
        expect("adler-access-exclusion", predicate="evening_access_approval_applies_to", polarity="negative")
        expect("business-goal", contains="This quarter")
        expect("rio-reopening", basis="reported", modality="planned")
        assert len(g("sensor-accepted")["evidence"]) == 1
        expect("sensor-accepted", deliver="2027-05-06, Rio site desk, acceptance email")
        expect("sensor-acceptance-recap", basis="reported", state="historical")
        expect("rio-fresh-written-access", predicate="requires_fresh_written_access_per_visit",
               deliver="2027-05-13, Inez, next-shift ticket")
        assert g("rio-fresh-written-access")["subject"] == "inez" and g("rio-fresh-written-access")["object"] == {"entity":"rio"}
        expect("rio-service-checklist", predicate="reports_rio_ticket_records", basis="reported")
        expect("flicker-date-promise-gate", contains="confirmed access window")
        expect("flicker-ticket-evidence", contains="Photo and readings")
        expect("sensor-review-if-files", modality="conditional", state="historical")
        expect("sensor-invoice-open", state="historical")
        assert g("sensor-invoice-open")["effective_time"]["until_source"] == "samir-billing-log"
        expect("adler-visit-part-change", polarity="negative", state="historical")
        expect("adler-test-thursday-report", basis="reported", state="historical")
        expect("adler-test-acceptance-request", basis="reported", state="historical")
        expect("jules-channel", contains="only when blocked")
    elif world == "larkspur":
        setup = g("sample-setup")["object"]["value"]
        assert "signed the setup check" in setup and "she had not inspected" in setup and "First sheet signed" not in setup
        expect("business-problem", contains="Make the launch")
        expect("june-retain-old-proof", predicate="traceability_option", modality="tentative")
        expect("launch-intake-press", predicate="press_allocation_in_intake", modality="asserted")
        expect("launch-request", predicate="reported_customer_need_by", basis="reported", modality="reported")
        expect("pilar-criterion", contains="publish the booked press date")
        expect("lena-quick-questions", predicate="available_channel")
        expect("lena-signoff-artifact", contains="annotated proof")
        expect("sample-pickup-offer", modality="tentative", state="historical")
        expect("sample-pickup-confirmation", contains="14:00", basis="reported")
        assert g("sample-pickup-collector")["object"] == {"entity":"ana"}
        expect("launch-earlier-pickup-unknown", state="historical")
        expect("cedar-contact-pending-at-handoff", basis="reported", state="historical")
        assert g("cedar-contact-pending-at-handoff")["subject"] == "cedar"
        expect("june-proof-production-hold", modality="conditional", state="historical")
        expect("june-version-mismatch-stop", contains="sheet named June-v1 and the file named June-v2")
        expect("art-hold-pickup-gate", contains="pickup is not promised early")
        expect("older-press-availability-estimate", state="context_only")
    else:
        expect("business-problem", contains="occupied homes")
        assert "resident access" not in g("business-problem")["object"]["value"]
        expect("willow-constraint", contains="Willow Court")
        expect("permit-desk-authority", predicate="issues_application_receipts_on_filing")
        expect("priya-c6-receipt-logged", predicate="recorded_filing_receipt")
        clock = g("c6-access")["object"]["value"]
        assert "Thursday at nine" in clock and "09:00" not in clock and g("c6-access")["effective_time"]["kind"] == "unknown"
        expect("c6-access", basis="reported", state="historical")
        expect("c6-pending-tuesday-offer", modality="tentative", state="historical")
        expect("c6-permit-no-occupancy", polarity="negative")
        expect("c6-permit-no-inspection-result", polarity="negative")
        assert g("c6-open-handover-on-brooks-list")["object"] == {"entity":"brooks"}
        expect("w4-survey-first", contains="W-4 first")
        expect("w9-separate-door-list", predicate="planned_access_roster", modality="planned")
        expect("w4-manager-access", predicate="may_confirm_access_windows_for")
        expect("w9-manager-access", predicate="may_confirm_access_windows_for")
        expect("alex-c6-photos-logged", predicate="reported_ticket_evidence", basis="reported", contains="photos are in the ticket")
        expect("w9-text-is-not-visit-acceptance", predicate="accepted_new_visit_date_in_preference_update",
               polarity="negative", state="historical")
        expect("w4-inspection-result-in-folder", polarity="negative", state="historical")
        expect("w9-inspection-result-in-folder", polarity="negative", state="historical")
        expect("alex-did-not-accept-w9-date", predicate="has_accepted_visit_date", polarity="negative")
        expect("willow-crew-hold-gate", contains="Daniela's confirmation")
        expect("willow-permit-scope-escalation", modality="conditional")
        expect("scheduled-inspection-is-not-clearance", polarity="negative")
        expect("willow-ordered-stages", contains="Survey, access")

for fixture in graphs.values():
    semantics(fixture)

def reject(world, mutation):
    graph = deepcopy(graphs[world])
    mutation(graph)
    try:
        semantics(graph)
    except (AssertionError, StopIteration):
        return
    raise AssertionError(f"{world} semantic regression accepted")

reject("meridian", lambda fixture: find(fixture,"rio-reopening").update(basis="direct"))
reject("meridian", lambda fixture: find(fixture,"sensor-accepted")["evidence"].append(
    {"source":"samir-billing-log","span":"whole_message"}))
reject("meridian", lambda fixture: fixture["claims"].remove(find(fixture,"rio-fresh-written-access")))
reject("larkspur", lambda fixture: find(fixture,"sample-setup")["object"].update(
    value="First sheet signed against Cedar-v2"))
reject("larkspur", lambda fixture: find(fixture,"cedar-contact-pending-at-handoff").update(subject="launch-batch"))
reject("harborlight", lambda fixture: find(fixture,"c6-access")["object"].update(
    value="Tenant accepted Thursday at 09:00"))
reject("harborlight", lambda fixture: find(fixture,"alex-did-not-accept-w9-date").update(polarity="positive"))
reject("meridian", lambda fixture: find(fixture,"rio-fresh-written-access").update(subject="rio"))
reject("meridian", lambda fixture: find(fixture,"adler-test-thursday-report").update(state="current"))
reject("larkspur", lambda fixture: find(fixture,"june-retain-old-proof").update(modality="asserted"))
reject("larkspur", lambda fixture: find(fixture,"zoe-on-team")["evidence"].append(find(fixture,"zoe-on-team")["evidence"][0]))
reject("harborlight", lambda fixture: find(fixture,"w9-separate-door-list").update(modality="asserted"))
reject("harborlight", lambda fixture: find(fixture,"w4-manager-access").update(predicate="confirms_access_windows_for"))
reject("harborlight", lambda fixture: find(fixture,"alex-c6-photos-logged").update(basis="direct"))
reject("harborlight", lambda fixture: find(fixture,"alex-did-not-accept-w9-date").update(predicate="has_accepted_visit"))
assert sha256(Path("docs/design/belief_extractor_world_histories.md").read_bytes()).hexdigest() == "b56eccfbdf1c8158afef33aa70ea59a5957123bc65c3e1696d068188858c11ca"
assert sha256(Path("docs/design/belief_extractor_worlds.md").read_bytes()).hexdigest() == "1b4ac6bb40ccd5cdd6c04b4db1788e33884e8d874f27f73876e9fa7787344fc7"
assert sha256(Path("evals/source_extraction/belief_worlds/incident-requests.json").read_bytes()).hexdigest() == "c43044c705e60a815d2a4775aeadf9fb0a2a1be04d8946ad23c8d74701ca13c6"
print("Rejected all fifteen semantic mutations; source histories, catalog and decision requests have their original hashes.")
SEMANTIC_PREFLIGHT
```

| World | Entity nodes | Claims | Opening delivery pairs referenced |
| --- | ---: | ---: | ---: |
| Meridian | 19 | 80 | 38 |
| Larkspur | 24 | 81 | 37 |
| Harborlight | 19 | 90 | 36 |
| Total | 62 | 251 | 111 |

Nineteen withheld matchers are preserved. The inherited eight
structural mutations cover normalization, scope, false temporal visibility,
dangling inputs and the closing projection. Fifteen semantic mutations check the audited exact claims and related
cases. They cover report attribution, historical state, evidence origin and
duplication, missing access and who requires it, signature artifact, batch
identity, traceability option, time precision, office capacity, planned
access list, recorded photos and explicit date denial.
