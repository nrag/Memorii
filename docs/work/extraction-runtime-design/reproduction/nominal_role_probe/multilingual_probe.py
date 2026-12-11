"""Inspect derivational links and noun lexical classes, never inferring roles."""
from __future__ import annotations

import json
from zipfile import ZipFile


def data(path, corpus):
    result = {}
    for raw in corpus.read(path).decode().splitlines():
        if not raw or not raw[0].isdigit():
            continue
        head, gloss = raw.split("|", 1)
        fields = head.split()
        offset, lexfile, pos, count = fields[:4]
        count = int(count, 16)
        words = tuple(fields[4 + 2 * i].replace("_", " ") for i in range(count))
        start = 4 + 2 * count
        pointer_count = int(fields[start])
        pointers = tuple(tuple(fields[start + 1 + i * 4:start + 5 + i * 4]) for i in range(pointer_count))
        result[(pos, offset)] = {"lexfile": lexfile, "words": words, "pointers": pointers, "gloss": gloss.strip()}
    return result


def language_index(path, corpus):
    index = {}
    for row in corpus.read(path).decode().splitlines():
        if row.startswith("#"):
            continue
        columns = row.split("\t")
        if len(columns) < 3 or not columns[1].endswith("lemma"):
            continue
        key, _kind, lemma = columns[:3]
        offset, pos = key.split("-")
        index.setdefault(lemma.casefold(), set()).add((pos, offset))
    return index


def evidence(source, target, language, lexicon, synsets):
    if language == "en":
        source_senses = {key for key, row in synsets.items() if key[0] == "v" and source in row["words"]}
        target_senses = {key for key, row in synsets.items() if key[0] == "n" and target in row["words"]}
    else:
        source_senses = {key for key in lexicon.get(source, set()) if key[0] == "v"}
        target_senses = {key for key in lexicon.get(target, set()) if key[0] == "n"}
    links = []
    for sense in sorted(source_senses):
        row = synsets.get(sense)
        if not row:
            continue
        for symbol, offset, pos, positions in row["pointers"]:
            target_key = (pos, offset)
            if symbol != "+" or target_key not in target_senses:
                continue
            source_pos, target_pos = int(positions[:2], 16), int(positions[2:], 16)
            if language == "en" and source_pos and row["words"][source_pos - 1] != source:
                continue
            target_row = synsets[target_key]
            if language == "en" and target_pos and target_row["words"][target_pos - 1] != target:
                continue
            links.append({"verb_synset": sense[1], "noun_synset": offset,
                          "english_verb": row["words"][source_pos - 1] if source_pos else None,
                          "english_noun": target_row["words"][target_pos - 1] if target_pos else None,
                          "noun_lexfile": target_row["lexfile"],
                          "verb_gloss": row["gloss"], "noun_gloss": target_row["gloss"]})
    return {"language": language, "verb": source, "noun": target,
            "verb_sense_count": len(source_senses), "noun_sense_count": len(target_senses), "links": links}


def main():
    with ZipFile("/data/wordnet.zip") as wn, ZipFile("/data/omw-1.4.zip") as omw:
        synsets = data("wordnet/data.noun", wn) | data("wordnet/data.verb", wn)
        indexes = {"en": {}, "es": language_index("omw-1.4/mcr/wn-data-spa.tab", omw),
                   "fr": language_index("omw-1.4/fra/wn-data-fra.tab", omw)}
    probes = [
        ("en", "operate", "operator"), ("en", "own", "owner"),
        ("en", "operate", "operation"), ("en", "employ", "employee"),
        ("en", "employ", "employer"), ("en", "inspect", "repairer"),
        ("en", "repair", "inspector"), ("en", "leave", "joiner"),
        ("es", "operar", "operador"), ("es", "poseer", "propietario"),
        ("es", "operar", "operación"), ("es", "emplear", "empleado"),
        ("es", "inspeccionar", "reparador"), ("es", "salir", "integrante"),
        ("fr", "opérer", "opérateur"), ("fr", "posséder", "propriétaire"),
        ("fr", "opérer", "opération"), ("fr", "employer", "employé"),
        ("fr", "inspecter", "réparateur"), ("fr", "quitter", "membre"),
    ]
    rows = [evidence(verb, noun, lang, indexes[lang], synsets) for lang, verb, noun in probes]
    print(json.dumps({"rows": rows, "limitations": [
        "noun.person denotes a person concept, not necessarily the source verb's agent",
        "derivational links do not identify argument order or select a word sense",
        "cross-language links bridge synsets and can join different lexical senses",
        "missing translations are unknown, not negatives",
    ]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
