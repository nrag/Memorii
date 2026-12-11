"""Data-driven lexical + source-only role evidence; never promotes a fact."""
import json
from pathlib import Path
from zipfile import ZipFile

from multilingual_probe import data, language_index
from nomlex_probe import fields, parse, roles


def lexicon_role(language, lemma, target, wn, omw, entries):
    sources = ({key for key, row in wn.items() if key[0] == "v" and lemma in row["words"]}
               if language == "en" else {key for key in omw.get(lemma, set()) if key[0] == "v"})
    matches = []
    for key in sorted(sources):
        source = wn.get(key)
        if source is None:
            continue
        for symbol, target_offset, target_pos, positions in source["pointers"]:
            if symbol != "+" or target_pos != "n":
                continue
            destination = wn.get((target_pos, target_offset))
            if destination is None:
                continue
            from_index, to_index = int(positions[:2], 16), int(positions[2:], 16)
            if from_index == 0 or to_index == 0:
                continue
            english_verb = source["words"][from_index - 1]
            english_noun = destination["words"][to_index - 1]
            if english_noun != target or language == "en" and english_verb != lemma:
                continue
            for entry in entries.get((english_verb, english_noun), ()):
                matches.append({"verb_synset": key[1], "noun_synset": target_offset,
                                "english_verb": english_verb, "english_noun": english_noun,
                                "roles": roles(entry), "features": entry.get(":FEATURES", [])})
    role_set = {role for match in matches for role in match["roles"]}
    return {"source_senses": len(sources), "matches": matches,
            "unique_role": next(iter(role_set)) if len(role_set) == 1 else None}


def main():
    with ZipFile("/data/wordnet.zip") as corpus, ZipFile("/data/omw-1.4.zip") as multilingual:
        wn = data("wordnet/data.noun", corpus) | data("wordnet/data.verb", corpus)
        indexes = {"en": {}, "es": language_index("omw-1.4/mcr/wn-data-spa.tab", multilingual)}
    entries = {}
    for entry in parse(Path("/data/NOMLEX-plus-clean.1.0").read_text()):
        if not isinstance(entry, list) or not entry or entry[0] != "NOM":
            continue
        row = fields(entry)
        if isinstance(row.get(":VERB"), str) and isinstance(row.get(":ORTH"), str):
            entries.setdefault((row[":VERB"], row[":ORTH"]), []).append(row)
    role_rows = {row["id"]: row for row in map(json.loads, Path("/srl/results.jsonl").read_text().splitlines())
                 if "id" in row}
    parsed_rows = {row["id"]: row for row in map(json.loads, Path("/srl/spacy-results.jsonl").read_text().splitlines())}
    cases = [
        ("en_operate", "operator", "service", "team", "correct"),
        ("en_operate", "operator", "team", "service", "reversed"),
        ("es_operate", "operator", "servicio", "equipo", "correct"),
        ("es_operate", "operator", "equipo", "servicio", "reversed"),
        ("es_operate_negated", "operator", "servicio", "equipo", "negated"),
        ("es_operate_reported", "operator", "servicio", "equipo", "reported"),
        ("en_owns", "owner", "Orion", "Lina", "correct"),
        ("es_owns", "owner", "Orion", "Lina", "correct"),
        ("en_employ", "employer", "Lina", "Orion", "correct"),
        ("en_employ", "employer", "Orion", "Lina", "reversed"),
        ("en_employ", "employee", "Orion", "Lina", "correct"),
        ("en_employ", "employee", "Lina", "Orion", "reversed"),
        ("es_reverse", "employee", "Orion", "Lina", "correct"),
        ("en_inspect", "repairer", "Orion", "Lina", "wrong_verb"),
        ("es_negated", "repairer", "Orion", "Lina", "negated"),
        ("es_reported", "repairer", "Orion", "Lina", "reported"),
    ]
    output = []
    for case_id, label, subject, obj, case_kind in cases:
        parser = parsed_rows[case_id]
        roots = [token for token in parser["tokens"] if token["dep"].casefold() == "root"]
        root = roots[0] if len(roots) == 1 else None
        observed = {kind: [token for token in parser["tokens"]
                           if token["dep"].casefold() in dependencies]
                    for kind, dependencies in (("SUBJECT", {"nsubj"}), ("OBJECT", {"obj", "dobj"}))}
        srl_tokens = role_rows[case_id]["tokens"]
        def agreement(parser_token, suffix):
            return any(token["tag"].endswith(suffix)
                       and token["start"] < parser_token["end"] and parser_token["start"] < token["end"]
                       for token in srl_tokens)
        independently_supported = (len(observed["SUBJECT"]) == len(observed["OBJECT"]) == 1
                                   and agreement(observed["SUBJECT"][0], "arg0|agt")
                                   and agreement(observed["OBJECT"][0], "arg1|pat"))
        lexical = None if root is None else lexicon_role(case_id[:2], root["lemma"].casefold(), label,
                                                          wn, indexes[case_id[:2]], entries)
        result = "unresolved"
        if lexical is not None and lexical["unique_role"] in ("SUBJECT", "OBJECT") and independently_supported:
            nominal = lexical["unique_role"]
            other = "OBJECT" if nominal == "SUBJECT" else "SUBJECT"
            role_head = observed[nominal][0]["text"].casefold()
            other_head = observed[other][0]["text"].casefold()
            result = "role_aligned" if role_head == obj.casefold() and other_head == subject.casefold() else "role_reversed"
        output.append({"case": case_id, "source": parser["text"], "label": label, "candidate_subject": subject,
                       "candidate_object": obj, "kind": case_kind, "parser_root": root,
                       "source_roles_agree": independently_supported, "lexical": lexical,
                       "role_comparison": result, "active_decision": "unresolved_scope_and_sense"})
    print(json.dumps({"cases": output, "limitations": [
        "No scope, reporting, source sense disambiguation or synonym equivalence was certified.",
        "Candidate labels and expected roles were annotations for this feasibility probe only.",
        "Only source words were sent to the independent SRL and parser models.",
        "Parser and role token spans here are heads, not fully expanded entity spans.",
    ]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
