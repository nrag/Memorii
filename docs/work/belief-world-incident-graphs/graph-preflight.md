# Opening graph authoring preflight

Run from the extraction checkout with project Python 3.12. This
stdlib-only witness verifies the frozen JSON structure, source hashes,
adjacent opening cuts, exact quoted spans, copy order, local reference
integrity and rubric bindings. It also checks that a small demonstration
of an allowlisted view is invariant to mutations of hidden annotations.
It has no production caller, scope issuer, provider, public entrypoint,
actual replay scorer or decision engine. The final typed adapter has
separate authority and lifecycle requirements.

```sh
python -W error - <<'GRAPH_VALIDATION'
from collections import Counter
from copy import deepcopy
from datetime import date
import hashlib
import json
from pathlib import Path
import re

root = Path("evals/source_extraction/belief_worlds")
catalogs = {"cold_history": Path("docs/design/belief_extractor_world_histories.md"),
            "world_catalog": Path("docs/design/belief_extractor_worlds.md")}
companies = {"Meridian Exhibit Services": "meridian", "Larkspur Packaging Studio": "larkspur",
             "Harborlight Home Retrofit": "harborlight"}
locales = ("en", "es")
rows = {}
for kind, path in catalogs.items():
    world = None
    cursors = Counter()
    for line in path.read_text().splitlines():
        if line.startswith("## "):
            world = companies.get(line[3:])
        if world and line.startswith("| 2027-"):
            label, en, es, _ = (cell.strip() for cell in line.split("|")[1:-1])
            cursors[world] += 1
            assert (world, label) not in rows
            rows[world, label] = (kind, cursors[world], {"en": en, "es": es})


def fields(record, required, optional=()):
    assert set(required) <= record.keys() <= set(required) | set(optional), record


def unique_json(pairs):
    result = dict(pairs)
    assert len(result) == len(pairs), pairs
    return result


def read(filename):
    return json.loads((root / filename).read_text(), object_pairs_hook=unique_json)


def cite(lookups, evidence):
    assert evidence
    for item in evidence:
        fields(item, ("source", "span"))
        _, _, text = lookups[item["source"]]
        if item["span"] == "whole_message":
            continue
        assert set(item["span"]) == set(locales)
        for language, picker in item["span"].items():
            fields(picker, ("start", "end", "quote"))
            assert type(picker["start"]) == type(picker["end"]) == int
            assert 0 <= picker["start"] < picker["end"] <= len(text[language])
            assert text[language][picker["start"]:picker["end"]] == picker["quote"]


def check(graph):
    fields(graph, ("format_version", "world", "split", "scope", "checkpoint", "sources", "entities", "claims", "withheld"))
    world = graph["world"]
    assert world in companies.values() and graph["scope"] == f"workspace:{world}"
    assert graph["format_version"] == 1 and graph["split"] == "development"
    fields(graph["checkpoint"], ("through_delivery", "before_delivery", "effective_at"))
    assert graph["checkpoint"]["effective_at"] == "first_incident_observed_at"
    cut_kind, cut_index, _ = rows[world, graph["checkpoint"]["through_delivery"]]
    trigger_kind, trigger_index, _ = rows[world, graph["checkpoint"]["before_delivery"]]
    assert cut_kind == trigger_kind == "world_catalog" and cut_index + 1 == trigger_index
    lookups = {}
    for alias, source in graph["sources"].items():
        fields(source, ("catalog", "delivery", "sha256"), ("upstream_ref",))
        assert re.fullmatch(r"[a-z][a-z0-9-]+", alias)
        catalog, cursor, words = rows[world, source["delivery"]]
        assert catalog == source["catalog"] and (catalog == "cold_history" or cursor <= cut_index)
        assert set(words) == set(source["sha256"]) == set(locales)
        assert all(hashlib.sha256(value.encode()).hexdigest() == source["sha256"][lang]
                   for lang, value in words.items())
        lookups[alias] = catalog, cursor, words
    for alias, source in graph["sources"].items():
        if "upstream_ref" not in source:
            continue
        first = source["upstream_ref"]
        prior_kind, prior_pos, prior_text = lookups[first]
        this_kind, this_pos, this_text = lookups[alias]
        assert (prior_kind == "cold_history", -prior_pos) > (this_kind == "cold_history", -this_pos)
        assert all(prior_text[lang] in this_text[lang] for lang in locales)
        assert "upstream_ref" not in graph["sources"][first]

    entities = {item["id"]: item for item in graph["entities"]}
    assert len(entities) == len(graph["entities"])
    external = set()
    for item in entities.values():
        fields(item, ("id", "kind", "name", "evidence"), ("external_key",))
        assert re.fullmatch(r"[a-z][a-z0-9-]*", item["id"])
        cite(lookups, item["evidence"])
        key = item.get("external_key")
        if key:
            fields(key, ("value", "evidence"))
            assert key["value"] not in external
            external.add(key["value"])
            cite(lookups, key["evidence"])
            assert all(any(key["value"] in lookups[evidence["source"]][2][lang]
                           for evidence in key["evidence"]) for lang in locales)
    assert external.isdisjoint({"E-92", "T-89"})
    assert "E-28" not in external if world == "meridian" else True
    if world == "harborlight" and "external_key" in entities["alex"]:
        assert entities["alex"]["external_key"]["value"] == "E-41"

    claims = {row["id"]: row for row in graph["claims"]}
    assert len(claims) == len(graph["claims"])
    for row in claims.values():
        fields(row, ("id", "subject", "predicate", "object", "state", "basis", "modality",
                     "polarity", "trial", "belief", "evidence", "effective_time"), ("context",))
        assert re.fullmatch(r"[a-z][a-z0-9-]*", row["id"])
        assert re.fullmatch(r"[a-z][a-z0-9_]*", row["predicate"])
        assert row["subject"] in entities
        assert row["state"] in {"current", "historical", "context_only"}
        assert row["basis"] in {"direct", "reported", "derived"}
        assert row["modality"] in {"asserted", "planned", "reported", "tentative"}
        assert row["polarity"] in {"negative", "positive"}
        assert row["trial"] in {"eligible", "qualification_only", "gap", "context_only"}
        assert (row["state"] == "context_only") == (row["trial"] == "context_only")
        assert row["belief"] in ({"insufficient"} if row["state"] == "context_only" else {"supported", "disputed"})
        if "entity" in row["object"]:
            fields(row["object"], ("entity",))
            assert row["object"]["entity"] in entities
        else:
            fields(row["object"], ("type", "value"))
            value, kind = row["object"]["value"], row["object"]["type"]
            assert type(value) is {"text": str, "date": str, "boolean": bool, "integer": int}[kind]
            if kind == "date":
                assert date.fromisoformat(value).isoformat() == value
        cite(lookups, row["evidence"])
        time = row["effective_time"]
        if time["kind"] == "calendar_day":
            fields(time, ("kind", "day"))
            assert date.fromisoformat(time["day"]).isoformat() == time["day"]
            assert all(any(time["day"] in lookups[item["source"]][2][locale] for item in row["evidence"])
                       for locale in locales)
        elif time["kind"] == "observed_interval":
            fields(time, ("kind", "from_source", "until_source"))
            start = lookups[time["from_source"]]
            stop = lookups[time["until_source"]] if time["until_source"] else None
            if stop:
                assert (start[0] == "world_catalog", start[1]) < (stop[0] == "world_catalog", stop[1])
        else:
            fields(time, ("kind",))
            assert time["kind"] == "unknown"
    for row in graph["withheld"]:
        if row["kind"] == "external_key":
            fields(row, ("kind", "entity", "key", "reason"))
            assert entities[row["entity"]].get("external_key", {}).get("value") != row["key"]
            continue
        assert row["kind"] == "claim"
        fields(row, ("kind", "match", "reason"))
        pattern = row["match"]
        fields(pattern, ("predicate", "polarity", "state"), ("subject", "object", "belief"))
        assert pattern["polarity"] == "positive" and pattern["state"] == "current"
        assert pattern.get("subject") in (None, *entities)
        assert pattern.get("object", {}).get("entity") in (None, *entities)
        assert not any(all(cl.get(field) == value for field, value in pattern.items()) for cl in claims.values()), pattern
    return entities, claims, lookups


graphs = {world: read(f"{world}.opening.json") for world in companies.values()}
requests = read("incident-requests.json")
rubrics = read("incident-rubrics.json")
for bucket in (requests, rubrics):
    fields(bucket, ("format_version", "cases"))
    assert bucket["format_version"] == 1 and len(bucket["cases"]) == 3
assert {row["world"] for row in requests["cases"]} == set(graphs)
assert {row["id"] for row in requests["cases"]} == {row["id"] for row in rubrics["cases"]}

for question, rubric in zip(requests["cases"], rubrics["cases"], strict=True):
    fields(question, ("id", "world", "trigger_delivery", "question"))
    fields(rubric, ("id", "required", "forbidden", "dependency"))
    graph = graphs[question["world"]]
    entities, claims, lookups = check(graph)
    if question["world"] == "harborlight":
        assert entities["alex"]["external_key"]["value"] == "E-41"
    assert question["id"] == rubric["id"]
    assert question["trigger_delivery"] == graph["checkpoint"]["before_delivery"]
    assert set(question["question"]) == set(locales)
    fields(rubric["dependency"], ("remove_claims", "remove_sources", "expected"),
           ("also_remove_external_key_from", "remove_entities"))
    assert set(rubric["dependency"]["remove_claims"]) <= claims.keys()
    assert set(rubric["dependency"].get("also_remove_external_key_from", ())) <= entities.keys()
    dependency = rubric["dependency"]
    removed_sources = set(dependency["remove_sources"])
    assert removed_sources <= lookups.keys()
    removed_entities = set(dependency.get("remove_entities", ()))
    assert removed_entities <= entities.keys()
    ablated = deepcopy(graph)
    for source in removed_sources:
        del ablated["sources"][source]
    ablated["entities"] = [node for node in ablated["entities"] if node["id"] not in removed_entities]
    ablated["claims"] = [claim for claim in ablated["claims"] if claim["id"] not in dependency["remove_claims"]]
    for node in ablated["entities"]:
        if node["id"] in dependency.get("also_remove_external_key_from", ()):
            del node["external_key"]
    check(ablated)
    for need in rubric["required"]:
        fields(need, ("item", "claims", "trigger"))
        assert set(need["claims"]) <= claims.keys()
        assert type(need["trigger"]) is bool
    _, _, incident = rows[question["world"], question["trigger_delivery"]]
    for locale in locales:
        def elementary_projection(graph):
            # A field allowlist witness, not the eventual grant-bound runtime adapter.
            entity_refs = {node["id"]: f"entity:{i}" for i, node in enumerate(graph["entities"])}
            source_refs = {source: f"source:{i}" for i, source in enumerate(graph["sources"])}
            def public_citations(evidence):
                result = []
                for item in evidence:
                    source, span = item["source"], item["span"]
                    quote = lookups[source][2][locale] if span == "whole_message" else span[locale]["quote"]
                    result.append({"source": source_refs[source], "quote": quote})
                return result

            public_entities = []
            for node in graph["entities"]:
                item = {"name": node["name"], "ref": entity_refs[node["id"]],
                        "citations": public_citations(node["evidence"])}
                if "external_key" in node:
                    key = node["external_key"]
                    item["external_key"] = {"value": key["value"], "citations": public_citations(key["evidence"])}
                public_entities.append(item)
            observed = []
            for row in graph["claims"]:
                value = row["object"]
                observed.append({
                    "subject": entity_refs[row["subject"]], "predicate": row["predicate"],
                    "value": entity_refs[value["entity"]] if "entity" in value else value,
                    "status": "context" if row["state"] == "context_only" else "reference_observation",
                    "state": row["state"], "basis": row["basis"], "modality": row["modality"],
                    "polarity": row["polarity"], "citations": public_citations(row["evidence"]),
                })
            return question["question"][locale], incident[locale], public_entities, observed

        public_view = elementary_projection(graph)
        mutated = deepcopy(graph)
        mutated["split"] = "changed-private-split"
        mutated["withheld"][0]["reason"] = "changed-private-label"
        mutated["claims"][0]["context"] = "changed-private-commentary"
        assert elementary_projection(mutated) == public_view
        hidden_bytes = json.dumps(elementary_projection(ablated)[2:], ensure_ascii=False)
        for source in removed_sources:
            assert lookups[source][2][locale] not in hidden_bytes
        if question["world"] == "harborlight":
            assert "T-32" not in hidden_bytes and "E-41" not in hidden_bytes
            assert "Alex Rivera" in hidden_bytes and "E-41" in incident[locale]
    print(question["world"], len(entities), len(claims), len(lookups),
          f"withheld={len(graph['withheld'])} decision={question['id']}")

def reject(world, change):
    fixture = deepcopy(graphs[world])
    change(fixture)
    try:
        check(fixture)
    except (AssertionError, KeyError):
        return
    raise AssertionError(f"{world}: invalid graph accepted")

reject("meridian", lambda g: g.update(scope="workspace:marshline"))
reject("larkspur", lambda g: g["claims"][0].update(object={"entity": "absent-node"}))
def insert_postcut(graph):
    forbidden = graph["checkpoint"]["before_delivery"]
    sha = {lang: hashlib.sha256(text.encode()).hexdigest()
           for lang, text in rows[graph["world"], forbidden][2].items()}
    graph["sources"]["first-incident"] = {"delivery": forbidden, "catalog": "world_catalog", "sha256": sha}

reject("harborlight", insert_postcut)
reject("meridian", lambda g: next(iter(g["sources"].values()))["sha256"].update(es="0"*64))
reject("meridian", lambda g: g["claims"][0]["evidence"][0].update(
    span={"en": {"start": 0, "end": 2, "quote": "xx"},
          "es": {"start": 0, "end": 2, "quote": "xx"}}))
reject("larkspur", lambda g: g["claims"][0].update(trial="force_admit"))
reject("harborlight", lambda g: next(row for row in g["claims"] if row["id"] == "w4-brooks-denial").update(polarity="positive"))
reject("larkspur", lambda g: next(row for row in g["claims"] if row["id"] == "launch-plan").update(
    object={"type": "text", "value": "completed"}))
print("Rejected eight mutations, including exact-hash post-cut evidence, premature T-43 lead and false L-8 completion.")
GRAPH_VALIDATION
```

Expected results are 16/40/6 Meridian entity nodes, propositions and
withheld checks, 19/48/5 Larkspur, and 19/49/8 Harborlight. All three
runtime request locators must be the first excluded message. The
witness counts 27, 27 and 29 source selectors. Eight mutations reject wrong scope, dangling identities, exact-hash
post-cut evidence, changed language text, invalid spans, force-admission,
false T-43 leadership and false L-8 completion. All three ablations
remove the declared source bytes from the sample projection, including
entity and external-key citations, while retaining the incident text.
